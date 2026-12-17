"""Common finite REAL math, documented negative roots and scan rollback."""
import copy
import math
import unittest
from pathlib import Path
from xml.etree import ElementTree as E

import test_bit_transfer as fixtures
from logixlab.model import ModelError, Project
from logixlab.runtime import Engine
from logixlab.real_math import INSTRUCTIONS


class RealMathTests(unittest.TestCase):
    setUp = fixtures.BitTransferTests.setUp
    checked = fixtures.BitTransferTests.checked

    def engine(self, rungs, *, types=('REAL','REAL','REAL'), values=(0.5,2.0,7.0), mutate=None):
        return fixtures.BitTransferTests.engine(self,rungs,types=types,values=values,mutate=mutate)

    def st(self,text,**kwargs):
        def change(root):
            routine=root.find('./Controller/Programs/Program/Routines/Routine')
            routine.set('Type','ST');routine.remove(routine.find('RLLContent'))
            E.SubElement(E.SubElement(routine,'STContent'),'Line',Number='0').text=text
        return self.engine([],mutate=change,**kwargs)

    def test_each_unary_instruction_with_known_reference_values(self):
        cases=(('SQR',9,3),('LN',1,0),('LOG',100,2),('DEG',0,0),('RAD',180,math.pi),
               ('SIN',0,0),('COS',0,1),('TAN',0,0),('ASN',1,math.pi/2),
               ('ACS',-1,math.pi),('ATN',1,math.pi/4))
        for name,value,expected in cases:
            with self.subTest(name=name):
                e=self.checked([f'{name}(Source,Dest);'],values=(value,2,7));e.step()
                self.assertAlmostEqual(e.memory.read('Dest'),expected,places=6)
                self.assertEqual(e.memory.read('Source'),float(value))

    def test_atan2_preserves_quadrant_in_ladder_and_shared_expressions(self):
        ladder = self.checked(
            ['ATAN2(Source,Mask,Dest);', 'CMP(ATAN2(Source,Mask)>2.0)OTE(RunLatch);',
             'CPT(Dest,ABS(ATAN2(-Source,Mask)));'],
            types=('LREAL', 'DINT', 'LREAL'), values=(1, -1, 7),
        )
        structured = self.st('Dest := ATAN2(Source, Mask);',
                             types=('LREAL', 'DINT', 'LREAL'), values=(1, -1, 7))
        for engine in (ladder, structured):
            self.assertEqual(engine.blockers, [])
            engine.step()
            self.assertEqual(engine.memory.read('Dest'), 3 * math.pi / 4)
        self.assertTrue(ladder.memory.read('RunLatch'))

    def test_atan2_obeys_rung_power_and_validates_both_operands(self):
        engine = self.checked(['XIC(StartPB)ATAN2(Source,Mask,Dest);'])
        engine.memory.values['mask'] = None
        engine.step()
        self.assertEqual(engine.memory.read('Dest'), 7)
        engine.memory.write('StartPB', True)
        with self.assertRaisesRegex(ModelError, 'Unknown'):
            engine.step()
        self.assertEqual(engine.memory.read('Dest'), 7)
        self.assertEqual(engine.scan_count, 1)
        self.assertTrue(self.engine(['ATAN2(Source,Mask,Dest);'], types=('REAL', 'REAL', 'DINT')).blockers)
        for expr in ('ATAN2(Source)', 'ATAN2(Source, Mask, 1)', 'ATAN2(Source, TRUE)'):
            with self.subTest(expr=expr):
                self.assertTrue(self.st('Dest := '+expr+';').blockers)

    def test_atan2_promotes_wide_integer_arguments_in_st(self):
        engine = self.st('Dest := ATAN2(Source, Mask);',
                         types=('LINT', 'DINT', 'REAL'), values=(1 << 40, 0, 0))
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertAlmostEqual(engine.memory.read('Dest'), math.pi / 2, places=6)

    def test_square_root_uses_absolute_value_for_all_supported_source_types(self):
        for dtype in ('SINT','INT','DINT','REAL'):
            e=self.checked(['SQR(Source,Dest);'],types=(dtype,'REAL','REAL'),values=(-16,2,7))
            e.step();self.assertEqual(e.memory.read('Dest'),4.0)
        e=self.checked(['SQR(Source,Dest);'],types=('DINT','REAL','REAL'),values=(-2147483648,2,7))
        e.step();self.assertEqual(e.memory.read('Dest'),46340.94921875)

    def test_negative_root_cpt_and_st_functions_share_documented_rule(self):
        e=self.checked(['CPT(Dest,SQR(-16.0));']);e.step();self.assertEqual(e.memory.read('Dest'),4.0)
        e=self.st('Dest:=SQRT(-25.0);');self.assertEqual(e.blockers,[])
        e.step();self.assertEqual(e.memory.read('Dest'),5.0)

    def test_power_supports_negative_integral_and_fractional_positive_cases(self):
        for base,exponent,expected in ((2,3,8),(2,-3,0.125),(-2,3,-8),(-2,4,16),(9,0.5,3),(0,0,1),(0,2,0)):
            e=self.checked(['XPY(Source,Mask,Dest);'],values=(base,exponent,7));e.step()
            self.assertEqual(e.memory.read('Dest'),float(expected))

    def test_angles_and_inverse_trig_are_radians(self):
        e=self.checked(['RAD(30.0,Dest);','SIN(Dest,Mask);']);e.step()
        self.assertAlmostEqual(e.memory.read('Mask'),0.5,places=6)
        e=self.checked(['ASN(0.5,Dest);','DEG(Dest,Mask);']);e.step()
        self.assertAlmostEqual(e.memory.read('Mask'),30.0,places=5)
        for name,source,expected in (('ACS',1,0),('ASN',-1,-math.pi/2),('ATN',-1,-math.pi/4)):
            e=self.checked([f'{name}(Source,Dest);'],values=(source,2,7));e.step()
            self.assertAlmostEqual(e.memory.read('Dest'),expected,places=6)

    def test_sources_and_results_are_rounded_to_float32(self):
        e=self.checked(['XPY(Source,1.0,Dest);'],types=('DINT','REAL','REAL'),values=(16777217,2,7))
        e.step();self.assertEqual(e.memory.read('Dest'),16777216.0)
        e=self.checked(['SQR(2.0,Dest);']);e.step()
        self.assertEqual(e.memory.read('Dest'),1.4142135381698608)

    def test_representable_immediates_and_narrow_integer_sources(self):
        for source in ('16.0','16','16#10','8#20','2#10000'):
            e=self.checked([f'SQR({source},Dest);']);e.step();self.assertEqual(e.memory.read('Dest'),4.0)
        for dtype in ('SINT','INT','DINT'):
            e=self.checked(['XPY(Source,Mask,Dest);'],types=(dtype,dtype,'REAL'),values=(2,3,7))
            e.step();self.assertEqual(e.memory.read('Dest'),8.0)

    def test_domain_and_overflow_failures_roll_back_prior_writes_and_scheduler(self):
        for text in ('LN(0.0,Dest);','LOG(-1.0,Dest);',
                     'XPY(-2.0,0.5,Dest);','XPY(0.0,-1.0,Dest);','XPY(2.0,128.0,Dest);','DEG(3.0e38,Dest);'):
            e=self.checked(['MOV(23,Mask);',text]);before=copy.deepcopy(e.memory.values)
            with self.assertRaises(ModelError):e.step()
            self.assertEqual(e.memory.values,before,text)
            self.assertEqual((e.scan_count,e.time_ms),(0,0))
            self.assertEqual(e.scheduler_description()['tasks'][0]['executions'],0)

    def test_prescan_and_false_rungs_retain_results_without_reading_unknown_sources(self):
        for name in INSTRUCTIONS:
            args='Source,Mask,Dest' if name in ('XPY', 'ATAN2') else 'Source,Dest'
            e=self.checked([f'AFI(){name}({args});'])
            self.assertEqual(e.memory.read('Dest'),7.0)
            e.memory.values['source']=e.memory.values['mask']=None;e.step()
            self.assertEqual(e.memory.read('Dest'),7.0)

    def test_full_results_establish_unknown_destination_and_preserve_rung_power(self):
        for name in INSTRUCTIONS:
            args='Source,Mask,Dest' if name in ('XPY', 'ATAN2') else 'Source,Dest'
            e=self.checked([f'{name}({args})OTE(RunLatch);']);e.memory.values['dest']=None;e.step()
            self.assertIsInstance(e.memory.read('Dest'),float);self.assertTrue(e.memory.read('RunLatch'))

    def test_unknown_or_nonfinite_sources_roll_back(self):
        for value in (None,float('nan'),float('inf'),-float('inf')):
            e=self.checked(['LN(Source,Dest);']);e.memory.values['source']=value
            with self.assertRaises(ModelError):e.step()
            self.assertEqual(e.memory.read('Dest'),7.0)

    def test_inverse_trig_exceptional_tags_and_rung_continuation(self):
        for dtype in ('REAL', 'LREAL'):
            for name in ('ASN', 'ACS', 'ATN'):
                with self.subTest(dtype=dtype, name=name):
                    e = self.checked([f'{name}(Source,Dest)OTE(RunLatch);'], types=(dtype, 'REAL', dtype))
                    for source in (-math.inf, math.inf, math.nan):
                        e.memory.write_floating_exception('Source', source)
                        e.step()
                        value = e.memory.read('Dest')
                        if name == 'ATN' and math.isinf(source):
                            self.assertAlmostEqual(value, math.copysign(math.pi / 2, source), places=6)
                        else:
                            self.assertTrue(math.isnan(value))
                        self.assertTrue(e.memory.read('RunLatch'))

    def test_inverse_trig_nan_to_signed_and_unsigned_destinations(self):
        e = self.checked(['ASN(2.0,Dest)OTE(RunLatch);', 'XIC(S:MINOR)OTE(MotorRunning);'],
                         types=('REAL', 'REAL', 'DINT'))
        e.step()
        self.assertEqual(e.memory.read('Dest'), 0)
        self.assertTrue(e.memory.read('RunLatch'))
        self.assertFalse(e.memory.read('MotorRunning'))

        e = self.checked(['MOV(99,SpeedCommand);', 'ACS(-2.0,Dest);'], types=('REAL', 'REAL', 'UDINT'))
        before = copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError, 'ACS nonfinite result'):
            e.step()
        self.assertEqual(e.memory.values, before)
        self.assertEqual(e.scan_count, 0)

    def test_exceptional_root_angle_and_circular_trig_tag_inputs(self):
        operations = {
            'SQR': (math.inf, math.inf),
            'DEG': (-math.inf, math.inf),
            'RAD': (-math.inf, math.inf),
            'SIN': (math.nan, math.nan),
            'COS': (math.nan, math.nan),
            'TAN': (math.nan, math.nan),
        }
        for dtype in ('REAL', 'LREAL'):
            for name, (negative, positive) in operations.items():
                with self.subTest(dtype=dtype, name=name):
                    e = self.checked([f'{name}(Source,Dest)OTE(RunLatch);'], types=(dtype, 'REAL', dtype))
                    e.memory.values['dest'] = None
                    for source, expected in ((-math.inf, negative), (math.inf, positive), (math.nan, math.nan)):
                        e.memory.write_floating_exception('Source', source)
                        e.step()
                        result = e.memory.read('Dest')
                        if math.isnan(expected):
                            self.assertTrue(math.isnan(result))
                        else:
                            self.assertEqual(result, expected)
                        self.assertTrue(e.memory.read('RunLatch'))

    def test_exceptional_angle_destination_limits_minor_status_and_unsigned_rollback(self):
        def enable_reporting(root):
            root.find('Controller').set('ReportMinorOverflow', 'true')

        e = self.checked(['DEG(Source,Dest)OTE(RunLatch);', 'XIC(S:MINOR)OTE(MotorRunning);'],
                         types=('LREAL', 'REAL', 'LINT'), mutate=enable_reporting)
        for source, expected, minor in ((-math.inf, -2**63, True),
                                        (math.inf, 2**63 - 1, True), (math.nan, 0, False)):
            e.memory.write_floating_exception('Source', source)
            e.step()
            self.assertEqual(e.memory.read('Dest'), expected)
            self.assertTrue(e.memory.read('RunLatch'))
            self.assertEqual(e.memory.read('MotorRunning'), minor)

        e = self.checked(['MOV(99,SpeedCommand);', 'SIN(Source,Dest);'], types=('REAL', 'REAL', 'UDINT'))
        e.memory.write_floating_exception('Source', math.inf)
        before = copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError, 'SIN nonfinite result'):
            e.step()
        self.assertEqual(e.memory.values, before)
        self.assertEqual(e.scan_count, 0)

    def test_in_place_result_captures_source(self):
        e=self.checked(['SQR(Source,Source);'],values=(-16,2,7));e.step()
        self.assertEqual(e.memory.read('Source'),4.0)
        e=self.checked(['XPY(Source,Mask,Source);'],values=(2,3,7));e.step()
        self.assertEqual(e.memory.read('Source'),8.0)

    def test_power_covers_exceptional_bases_and_exponents(self):
        cases = (
            (math.nan, 0.0, 1.0),
            (1.0, math.nan, 1.0),
            (math.nan, 2.0, math.nan),
            (2.0, math.nan, math.nan),
            (0.5, math.inf, 0.0),
            (2.0, math.inf, math.inf),
            (0.0, -math.inf, math.inf),
            (-math.inf, 3.0, -math.inf),
            (-math.inf, 2.0, math.inf),
            (-math.inf, -3.0, -0.0),
        )
        for dtype in ('REAL', 'LREAL'):
            e = self.checked(['XPY(Source,Mask,Dest)OTE(RunLatch);'], types=(dtype,) * 3)
            for base, exponent, expected in cases:
                with self.subTest(dtype=dtype, base=base, exponent=exponent):
                    for ref, value in (('Source', base), ('Mask', exponent)):
                        if math.isfinite(value):
                            e.memory.write(ref, value)
                        else:
                            e.memory.write_floating_exception(ref, value)
                    e.step()
                    result = e.memory.read('Dest')
                    if math.isnan(expected):
                        self.assertTrue(math.isnan(result))
                    else:
                        self.assertEqual(result, expected)
                        self.assertEqual(math.copysign(1, result), math.copysign(1, expected))
                    self.assertTrue(e.memory.read('RunLatch'))

    def test_exceptional_power_preserves_destination_and_negative_base_checks(self):
        def enable_reporting(root):
            root.find('Controller').set('ReportMinorOverflow', 'true')

        e = self.checked(['XPY(Source,Mask,Dest);', 'XIC(S:MINOR)OTE(MotorRunning);'],
                         types=('LREAL', 'REAL', 'LINT'), values=(2, 3, 7), mutate=enable_reporting)
        e.memory.write_floating_exception('Source', -math.inf)
        e.step()
        self.assertEqual(e.memory.read('Dest'), -2**63)
        self.assertTrue(e.memory.read('MotorRunning'))
        e.memory.write('Mask', 0.5)
        before = copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError, 'XPY outside the finite LREAL'):
            e.step()
        self.assertEqual(e.memory.values, before)

        e = self.checked(['MOV(99,SpeedCommand);', 'XPY(Source,Mask,Dest);'],
                         types=('REAL', 'LREAL', 'ULINT'), values=(2, 2, 7))
        e.memory.write_floating_exception('Mask', math.inf)
        before = copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError, 'XPY nonfinite result'):
            e.step()
        self.assertEqual(e.memory.values, before)
        e.memory.write_floating_exception('Mask', -math.inf)
        e.step()
        self.assertEqual(e.memory.read('Dest'), 0)

    def test_constant_sources_allowed_and_constant_destinations_rejected(self):
        def source(root):root.find('./Controller/Tags/Tag[@Name="Source"]').set('Constant','true')
        e=self.checked(['SQR(Source,Dest);'],mutate=source);e.step()
        def dest(root):root.find('./Controller/Tags/Tag[@Name="Dest"]').set('Constant','true')
        self.assertTrue(self.engine(['SQR(Source,Dest);'],mutate=dest).blockers)

    def test_unqualified_types_immediates_arities_and_mnemonics_block(self):
        self.assertTrue(self.engine(['SQR(Source,Dest);'],types=('BOOL','REAL','REAL'),values=(0,2,7)).blockers)
        for dtype in ('LINT','USINT','UINT','UDINT','ULINT','LREAL'):
            e=self.checked(['SQR(Source,Dest);'],types=(dtype,'REAL','REAL'),values=(4,2,7));e.step();self.assertEqual(e.memory.read('Dest'),2)
        self.assertTrue(self.engine(['SQR(Source,Dest);'],types=('REAL','REAL','BOOL'),values=(0.5,2,0)).blockers)
        for text in ('SQR(TRUE,Dest);','SQR(2147483648,Dest);','SQR(16#1_0000_0000,Dest);',
                     'SQR(1e40,Dest);','SQR(1e309,Dest);','SQR(Source);','XPY(Source,Dest);',
                     'SQRT(Source,Dest);','EXPT(Source,Mask,Dest);','ACOS(Source,Dest);'):
            self.assertTrue(self.engine([text]).blockers,text)

    def test_st_uses_expression_functions_not_ladder_call_forms(self):
        for text in ('SQR(Source,Dest);','LN(Source,Dest);','SIN(Source,Dest);','XPY(Source,Mask,Dest);'):
            self.assertTrue(self.st(text).blockers)
        e=self.st('Dest:=SQRT(-16.0)+SIN(0.0)+ACOS(1.0)+(2.0**3.0);')
        self.assertEqual(e.blockers,[]);e.step();self.assertEqual(e.memory.read('Dest'),12.0)

    def test_scalar_array_alias_member_and_indirect_access(self):
        def tags(root):
            c=root.find('Controller');members=E.SubElement(E.SubElement(c.find('DataTypes'),'DataType',Name='Packet',Family='NoFamily',Class='User'),'Members')
            E.SubElement(members,'Member',Name='Value',DataType='REAL',Dimension='0')
            tags=c.find('Tags');array=E.SubElement(E.SubElement(E.SubElement(tags,'Tag',Name='Values',DataType='REAL',Dimensions='2',TagType='Base'),'Data',Format='Decorated'),'Array',DataType='REAL',Dimensions='2')
            for i,value in enumerate((-16,999)):E.SubElement(array,'Element',Index=f'[{i}]',Value=str(value))
            struct=E.SubElement(E.SubElement(E.SubElement(tags,'Tag',Name='Packet1',DataType='Packet',TagType='Base'),'Data',Format='Decorated'),'Structure',DataType='Packet')
            E.SubElement(struct,'DataValueMember',Name='Value',DataType='REAL',Value='0')
            E.SubElement(tags,'Tag',Name='AliasValue',TagType='Alias',DataType='REAL',AliasFor='Packet1.Value')
        e=self.checked(['SQR(Values[Source],AliasValue);'],types=('DINT','REAL','REAL'),values=(0,2,7),mutate=tags)
        e.step();self.assertEqual(e.memory.read('Packet1.Value'),4.0);self.assertEqual(e.memory.read('Values[1]'),999.0)
        self.assertTrue(self.engine(['SQR(Values,Dest);'],mutate=tags).blockers)
        self.assertTrue(self.engine(['SQR(Source,Values);'],mutate=tags).blockers)

    def test_nested_aoi_input_and_output_bindings(self):
        import test_addons as aoi
        f=aoi.AddOnTests();f.setUp();self.addCleanup(f.doCleanups)
        f.body('LabScale')[0].find('Text').text='SQR(Raw,Scaled)XPY(Scaled,Gain,Result);'
        e=f.engine();self.assertEqual(e.blockers,[]);e.memory.write('RawValue',-16.0);e.step()
        self.assertEqual(e.memory.read('NestedScale.Core.Scaled'),4.0)
        self.assertEqual(e.memory.read('ScaledValue'),16.0)

    def test_late_fault_rolls_back_math_and_expression_outputs(self):
        e=self.checked(['SQR(Source,Dest);','CPT(Mask,SQRT(-25.0));','CPT(SpeedCommand,1/0);'])
        before=copy.deepcopy(e.memory.values)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(e.memory.values,before)

    def test_profile_and_report_expose_remaining_forms(self):
        def old(root):root.find('Controller').set('ProcessorType','1756-L75')
        self.assertTrue(self.engine(['SQR(Source,Dest);'],mutate=old).blockers)
        e=self.checked(['SQR(Source,Dest);']);report=e.report()['real_math']
        self.assertEqual(set(report['instructions']), INSTRUCTIONS)
        self.assertEqual(report['destination'], 'SINT/INT/DINT/REAL')
        self.assertEqual(report['atan2']['destinations'], ['REAL', 'LREAL'])
        self.assertFalse(report['native_math_status']);self.assertFalse(report['native_fault_classification'])


    def test_bundled_math_lab_roots_and_all_new_instruction_families(self):
        from logixlab.server import SAMPLES
        self.assertIn('MathLab',SAMPLES)
        e=Engine(Project(Path(__file__).resolve().parents[1]/'samples/MathLab.L5X'))
        self.assertEqual(e.blockers,[]);e.step()
        for name,value in dict(Root=4.0,CptRoot=4.0,StRoot=4.0,Log10=2.0,Powered=8.0,
                               RoundTrip=30.0,Sine=0.5,AllOK=True).items():
            self.assertEqual(e.memory.read(name),value,name)
        self.assertEqual(e.memory.read('Radians'),e.memory.read('StAngle'))
        self.assertAlmostEqual(e.memory.read('Cosine'),0.8660254,places=6)
        self.assertAlmostEqual(e.memory.read('ArcCosine'),1.04719755,places=6)


if __name__=='__main__':unittest.main()
