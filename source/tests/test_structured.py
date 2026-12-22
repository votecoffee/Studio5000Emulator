import copy
import math
import unittest
from pathlib import Path
from xml.etree import ElementTree as E
import test_runtime as fixtures
from logixlab.model import Project,ModelError
from logixlab.runtime import Engine
from logixlab.structured import Parser
from logixlab.server import Application


class StructuredTests(unittest.TestCase):
    def setUp(self):
        fixtures.RuntimeTests.setUp(self)
        self.root=E.parse(Path(__file__).resolve().parents[1]/'samples/TextLab.L5X').getroot()

    def text(self,source,name='MainRoutine'):
        content=self.root.find(f'./Controller/Programs/Program/Routines/Routine[@Name="{name}"]/STContent');content.clear()
        for i,line in enumerate(source.split('\n')):E.SubElement(content,'Line',Number=str(i)).text=line

    def engine(self,source=None):
        if source is not None:self.text(source)
        path=Path(self.tmp.name)/'fixture.L5X';E.ElementTree(self.root).write(path,encoding='utf-8',xml_declaration=True)
        return Engine(Project(path))

    def scalar_tags(self, dtype, **values):
        tags = self.root.find('./Controller/Tags')
        for name, value in values.items():
            tag = E.SubElement(tags, 'Tag', Name=name, TagType='Base', DataType=dtype)
            E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'DataValue',
                         DataType=dtype, Value=str(value))

    def test_direct_floating_assignments_forward_exceptions_without_enabling_arithmetic(self):
        self.scalar_tags('REAL', RawSignal=0, NarrowSignal=0)
        self.scalar_tags('LREAL', WideSignal=0, Calculated=0)
        engine = self.engine(
            'WideSignal := (RawSignal); NarrowSignal := WideSignal; '
            'IF Done THEN Calculated := WideSignal + 1.0L; END_IF;'
        )
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('Done', False)
        for value in (math.inf, -math.inf, math.nan):
            memory.write_floating_exception('RawSignal', value)
            engine.step()
            for name in ('WideSignal', 'NarrowSignal'):
                actual = memory.read(name)
                if math.isnan(value):
                    self.assertTrue(math.isnan(actual), name)
                else:
                    self.assertEqual(actual, value, name)

        memory.write_floating_exception('RawSignal', math.inf)
        memory.write('Done', True)
        with self.assertRaisesRegex(ModelError, 'Nonfinite LREAL'):
            engine.step()
        self.assertEqual(engine.scan_count, 3)
        self.assertTrue(math.isnan(memory.read('WideSignal')))
        self.assertEqual(memory.read('Calculated'), 0)

    def test_nonfinite_integer_assignment_reports_destination_and_rolls_back(self):
        self.scalar_tags('REAL', RawSignal=0)
        engine = self.engine('State := 7; Sum := RawSignal;')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('State', 4)
        memory.write('Sum', 5)
        for value in (math.inf, -math.inf, math.nan):
            with self.subTest(value=value):
                memory.write_floating_exception('RawSignal', value)
                with self.assertRaisesRegex(ModelError, 'Nonfinite REAL cannot be stored in DINT'):
                    engine.step()
                self.assertEqual((memory.read('State'), memory.read('Sum'), engine.scan_count), (4, 5, 0))
        memory.write('RawSignal', 2.5)
        engine.step()
        self.assertEqual((memory.read('State'), memory.read('Sum')), (7, 2))

    def test_trunc_assignment_reports_nonfinite_source_and_integer_destination(self):
        for mnemonic, dtype in (('TRUNC', 'REAL'), ('TRN', 'LREAL')):
            with self.subTest(mnemonic=mnemonic, dtype=dtype):
                self.setUp()
                self.scalar_tags(dtype, RawSignal=0)
                engine = self.engine(f'State:=7; Sum:={mnemonic}(RawSignal);')
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                for value in (math.nan, math.inf, -math.inf):
                    memory.write_floating_exception('RawSignal', value)
                    diagnostic = f'{mnemonic}: Nonfinite {dtype} cannot be stored in DINT'
                    with self.assertRaisesRegex(ModelError, diagnostic):
                        engine.step()
                    self.assertEqual((memory.read('State'), memory.read('Sum'), engine.scan_count), (0, 0, 0))
                memory.write('RawSignal', -2.75)
                engine.step()
                self.assertEqual((memory.read('State'), memory.read('Sum')), (7, -2))

    def test_wide_for_counters_preserve_exact_bounds_and_signed_decrements(self):
        self.scalar_tags('LINT', SignedIndex=0, StartAt=9007199254740993)
        self.scalar_tags('ULINT', UnsignedIndex=0, High=9223372036854775810)
        engine = self.engine(
            'FOR SignedIndex := StartAt TO StartAt + 2L DO State := State + 1; END_FOR; '
            'FOR UnsignedIndex := High TO High - 2UL BY -1 DO Sum := Sum + 1; END_FOR;'
        )
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('SignedIndex'), 9007199254740996)
        self.assertEqual(engine.memory.read('UnsignedIndex'), 9223372036854775807)
        self.assertEqual(engine.memory.read('State'), 3)
        self.assertEqual(engine.memory.read('Sum'), 3)

    def test_wide_for_counter_overflow_rolls_back_body_writes(self):
        self.scalar_tags('ULINT', Counter=17, Last=18446744073709551615)
        engine = self.engine('FOR Counter := Last TO Last DO State := 7; END_FOR;')
        self.assertEqual(engine.blockers, [])
        with self.assertRaisesRegex(ModelError, 'ULINT overflow'):
            engine.step()
        self.assertEqual(engine.scan_count, 0)
        self.assertEqual(engine.memory.read('Counter'), 17)
        self.assertEqual(engine.memory.read('State'), 0)

    def test_real_wide_expressions_use_binary32_and_yield_to_lreal(self):
        self.scalar_tags('LINT', IntegerSource=16777217)
        self.scalar_tags('REAL', Threshold=16777216, Loss=0, LiteralLoss=0)
        self.scalar_tags('LREAL', DoubleDifference=0)
        e = self.engine(
            'Loss:=(IntegerSource+1L)-16777216L; LiteralLoss:=16777217U-16777216.0; '
            'Done:=IntegerSource=Threshold; State:=2UL+0.5; '
            'DoubleDifference:=IntegerSource-Threshold+0.0L;')
        self.assertEqual(e.blockers, [])
        e.step()
        self.assertEqual(e.memory.read('Loss'), 0.0)
        self.assertEqual(e.memory.read('LiteralLoss'), 0.0)
        self.assertIs(e.memory.read('Done'), True)
        self.assertEqual(e.memory.read('State'), 2)
        self.assertEqual(e.memory.read('DoubleDifference'), 1.0)

    def test_narrow_bitwise_operands_zero_extend_in_dint_expressions(self):
        self.scalar_tags('SINT', ByteMask=-1)
        self.scalar_tags('INT', WordMask=-32768)
        self.scalar_tags('DINT', Combined=0, Toggled=0, Complement=0, SignedSum=0, Computed=0)
        engine = self.engine(
            'Combined := ByteMask OR WordMask; Toggled := Combined XOR ByteMask; '
            'Complement := NOT ByteMask; SignedSum := ByteMask + WordMask; '
            'Computed := (ByteMask - 1) AND 65535; '
            'CASE Toggled AND WordMask OF 32768: State := 7; ELSE State := -1; END_CASE;'
        )
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(
            [engine.memory.read(name) for name in ('Combined', 'Toggled', 'Complement', 'SignedSum', 'Computed', 'State')],
            [33023, 32768, -256, -32769, 65534, 7],
        )

    def test_narrow_bitwise_rejects_real_operands(self):
        self.scalar_tags('SINT', ByteMask=-1)
        self.scalar_tags('REAL', RealMask=1)
        engine = self.engine('IF FALSE THEN State := ByteMask AND RealMask; END_IF;')
        self.assertTrue(any('bitwise expressions require integer operands' in item for item in engine.blockers),
                        engine.blockers)

    def test_boolean_condition_keeps_real_arithmetic_and_integer_mask_separate(self):
        self.scalar_tags('REAL', Speed=1.25)
        engine = self.engine('Done := NOT (((Selector AND 3) <> 1) OR (Speed * 2.0 <= 2.0));')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Selector', 5)
        engine.step()
        self.assertTrue(engine.memory.read('Done'))
        engine.memory.write('Selector', 6)
        engine.step()
        self.assertFalse(engine.memory.read('Done'))

    def test_wide_integer_operands_select_real_for_transcendental_functions(self):
        self.scalar_tags('ULINT', Count=100)
        self.scalar_tags('LINT', Quadrant=1)
        self.scalar_tags('REAL', LogValue=0, ArcValue=0)
        engine = self.engine(
            'LogValue := LOG(Count); ArcValue := ASIN(Quadrant); '
            'Done := Enable AND (LOG(Count) = 2);'
        )
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Enable', True)
        engine.step()
        self.assertEqual(engine.memory.read('LogValue'), 2.0)
        self.assertAlmostEqual(engine.memory.read('ArcValue'), 1.5707963267948966)
        self.assertTrue(engine.memory.read('Done'))

        engine.memory.write('Enable', False)
        engine.memory.write('Count', 0)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'REAL expression arithmetic domain/range failure'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        self.assertEqual(engine.scan_count, 1)

    def test_boolean_condition_keeps_exact_lint_alongside_real_and_lreal(self):
        self.scalar_tags('LINT', LargeCount=9007199254740993)
        self.scalar_tags('REAL', Speed=1.25)
        self.scalar_tags('LREAL', Fine=1.0000000000000002)
        engine = self.engine(
            'Done := (LargeCount > 9007199254740992L) AND (Speed * 2.0 = 2.5) '
            'AND (Fine > 1.0L);'
        )
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertTrue(engine.memory.read('Done'))
        engine.memory.write('LargeCount', 9007199254740992)
        engine.step()
        self.assertFalse(engine.memory.read('Done'))

    def test_boolean_comparison_does_not_hide_integer_fault_after_false_real_test(self):
        self.scalar_tags('REAL', Speed=0.0)
        engine = self.engine('State := 42; Done := (Speed > 1.0) AND (10 / Selector > 2);')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('State', 7)
        engine.memory.write('Selector', 0)
        with self.assertRaisesRegex(ModelError, 'divide by zero'):
            engine.step()
        self.assertEqual(engine.memory.read('State'), 7)
        self.assertEqual(engine.scan_count, 0)

    def test_real_wide_integer_conversion_avoids_double_rounding_at_midpoint(self):
        self.scalar_tags('ULINT', IntegerSource=0)
        self.scalar_tags('REAL', Rounded=0)
        e = self.engine('Rounded:=IntegerSource;')
        self.assertEqual(e.blockers, [])
        low = 1 << 63
        midpoint = low + (1 << 39)
        for source, expected in ((midpoint-1, low), (midpoint, low), (midpoint+1, low+(1 << 40))):
            e.memory.write('IntegerSource', source)
            e.step()
            self.assertEqual(e.memory.read('Rounded'), expected)

    def test_real_wide_calc_overflow_has_line_context_and_rolls_back(self):
        self.scalar_tags('ULINT', IntegerSource=(1 << 64)-1)
        self.scalar_tags('REAL', LargeFactor=1e30, Rounded=3)
        e = self.engine('State:=17;\nIF Enable THEN Rounded:=IntegerSource*LargeFactor; END_IF;')
        self.assertEqual(e.blockers, [])
        e.memory.write('Enable', False)
        e.step()
        self.assertEqual(e.memory.read('Rounded'), 3.0)
        e.memory.write('Enable', True)
        e.memory.write('State', 99)
        before = copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError, 'ST line 2: .*REAL expression arithmetic domain/range failure'):
            e.step()
        self.assertEqual(e.memory.values, before)

    def test_lreal_binary64_assignments_conditions_and_explicit_literal_precision(self):
        self.scalar_tags('LREAL', Binary64=1.0000000000000002, Delta=0, Promoted=0, Root=0)
        e = self.engine(
            'Delta := Binary64 - 1.0L; Promoted := 1.0000000000000002; '
            'Done := TRUE AND Binary64 > Promoted; '
            'IF Done AND NOT (Binary64=1e0L) THEN Root:=SQRT(9.0L); END_IF;')
        self.assertEqual(e.blockers, [])
        e.step()
        self.assertEqual(e.memory.read('Delta'), 2**-52)
        self.assertEqual(e.memory.read('Promoted'), 1.0)
        self.assertEqual(e.memory.read('Root'), 3.0)
        self.assertIs(e.memory.read('Done'), True)

    def test_floating_relations_accept_nan_and_signed_infinity(self):
        self.scalar_tags('REAL', Single=0)
        self.scalar_tags('LREAL', Double=0)
        self.scalar_tags('ULINT', Wide=1 << 63)
        self.scalar_tags('BOOL', RealRelation=0, WideRealRelation=0, DoubleRelation=0)
        engine = self.engine(
            'RealRelation := (Single <> Single) AND NOT (Single = Single); '
            'WideRealRelation := NOT (Single < Wide) AND NOT (Wide >= Single); '
            'DoubleRelation := (Double <= Double) AND (Double > Wide); '
            'IF Double > 0.0L THEN State := 11; ELSIF Double < 0.0L THEN State := 22; END_IF;'
        )
        self.assertEqual(engine.blockers, [])
        engine.memory.values.update(single=float('nan'), double=float('inf'))
        engine.step()
        self.assertTrue(engine.memory.read('RealRelation'))
        self.assertTrue(engine.memory.read('WideRealRelation'))
        self.assertTrue(engine.memory.read('DoubleRelation'))
        self.assertEqual(engine.memory.read('State'), 11)

        engine.memory.values.update(single=float('-inf'), double=float('-inf'))
        engine.step()
        self.assertFalse(engine.memory.read('RealRelation'))
        self.assertFalse(engine.memory.read('WideRealRelation'))
        self.assertFalse(engine.memory.read('DoubleRelation'))
        self.assertEqual(engine.memory.read('State'), 22)

    def test_arithmetic_inside_floating_relation_rejects_nonfinite_input(self):
        self.scalar_tags('REAL', Single=0)
        self.scalar_tags('LREAL', Double=0)
        for dtype, name in (('REAL', 'Single'), ('LREAL', 'Double')):
            with self.subTest(dtype=dtype):
                engine = self.engine(f'State := 17; Done := ({name} + 0) > 0;')
                self.assertEqual(engine.blockers, [])
                engine.memory.write('State', 5)
                engine.memory.values[name.lower()] = float('inf')
                with self.assertRaisesRegex(ModelError, f'Nonfinite {dtype}'):
                    engine.step()
                self.assertEqual(engine.memory.read('State'), 5)
                self.assertEqual(engine.scan_count, 0)

    def test_lreal_mixed_tags_preserve_stored_real_and_convert_integer_values(self):
        self.scalar_tags('LREAL', Delta=0)
        tags = self.root.find('./Controller/Tags')
        tag = E.SubElement(tags, 'Tag', Name='RoundedReal', TagType='Base', DataType='REAL')
        E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'DataValue',
                     DataType='REAL', Value='16777217')
        e = self.engine(
            'State:=16777217; Delta:=State-RoundedReal+16#1L; '
            'Done:=State>RoundedReal+0.0L;')
        self.assertEqual(e.blockers, [])
        e.step()
        self.assertEqual(e.memory.read('RoundedReal'), 16777216.0)
        self.assertEqual(e.memory.read('Delta'), 2.0)
        self.assertIs(e.memory.read('Done'), True)

    def test_lreal_typed_integer_sources_round_only_after_declared_range_checks(self):
        self.scalar_tags('LREAL', Rounded=0, SignedMinimum=0, UnsignedMaximum=0)
        e = self.engine(
            'Rounded:=9007199254740993L; SignedMinimum:=-9223372036854775808L; '
            'UnsignedMaximum:=16#FFFF_FFFF_FFFF_FFFFUL; '
            'Done:=9007199254740993L<>9007199254740992L; '
            'Truth:=Rounded=9007199254740992L;')
        self.assertEqual(e.blockers, [])
        e.step()
        self.assertEqual(e.memory.read('Rounded'), 9007199254740992.0)
        self.assertEqual(e.memory.read('SignedMinimum'), float(-(1 << 63)))
        self.assertEqual(e.memory.read('UnsignedMaximum'), float(1 << 64))
        self.assertIs(e.memory.read('Done'), True)
        self.assertIs(e.memory.read('Truth'), True)

    def test_lreal_runtime_faults_roll_back_prior_assignments_and_skip_unreached_branch(self):
        self.scalar_tags('LREAL', Binary64=1e308, Delta=42)
        for expression, message in (
            ('Binary64/0.0L', 'divide by zero'),
            ('Binary64*2.0L', 'Nonfinite LREAL'),
            ('LN(-1.0L)', 'domain/range'),
        ):
            with self.subTest(expression=expression):
                e = self.engine('State:=17; IF Enable THEN Delta:='+expression+'; END_IF;')
                self.assertEqual(e.blockers, [])
                e.memory.write('Enable', False)
                e.step()
                self.assertEqual(e.memory.read('Delta'), 42)
                e.memory.write('Enable', True)
                e.memory.write('State', 99)
                before = copy.deepcopy(e.memory.values)
                with self.assertRaisesRegex(ModelError, message):
                    e.step()
                self.assertEqual(e.memory.values, before)

    def test_lreal_rejects_nonfinite_literals_and_unqualified_types_in_false_branches(self):
        self.scalar_tags('LREAL', Binary64=1.0, Delta=0)
        for statement in (
            'Delta:=1e309L;', 'Delta:=1e309;', 'Delta:=18446744073709551616UL;',
            'Delta:=9223372036854775808L;', 'Done:=Binary64;', 'Delta:=Binary64+Enable;',
            'Delta:=Binary64 AND Binary64;', 'Delta:=Binary64>0.0L;',
        ):
            with self.subTest(statement=statement):
                self.assertTrue(self.engine('IF FALSE THEN '+statement+' END_IF;').blockers)

    def test_lreal_assignment_rounds_each_integer_destination_after_evaluation(self):
        self.scalar_tags('LREAL', Binary64=3.5)
        self.scalar_tags('REAL', RealOutput=0)
        dtypes = ('SINT', 'INT', 'DINT', 'LINT', 'USINT', 'UINT', 'UDINT', 'ULINT')
        targets = ['Result'+dtype for dtype in dtypes]
        for dtype, target in zip(dtypes, targets):
            self.scalar_tags(dtype, **{target: 0})
        expression = ' '.join(f'{target}:=Binary64-1.0L;' for target in targets)
        e = self.engine(expression + ' State:=16777217.0L; RealOutput:=16777217.0L;')
        self.assertEqual(e.blockers, [])
        for source, expected in ((3.5, 2), (4.5, 4), (0.5, 0)):
            e.memory.write('Binary64', source)
            e.step()
            for target in targets:
                self.assertEqual(e.memory.read(target), expected, target)
            self.assertEqual(e.memory.read('State'), 16777217)
            self.assertEqual(e.memory.read('RealOutput'), 16777216.0)

    def test_lreal_final_storage_overflow_has_line_and_rolls_back(self):
        self.scalar_tags('LREAL', Binary64=1e100)
        self.scalar_tags('REAL', RealOutput=19)
        self.scalar_tags('ULINT', UnsignedOutput=17)
        for assignment, message in (
            ('RealOutput:=Binary64;', 'finite REAL range'),
            ('State:=2147483647.5L;', 'DINT overflow'),
            ('UnsignedOutput:=18446744073709551615UL+0.0L;', 'ULINT overflow'),
        ):
            with self.subTest(assignment=assignment):
                e = self.engine('ScanTotal:=17;\nIF Enable THEN '+assignment+' END_IF;')
                self.assertEqual(e.blockers, [])
                e.memory.write('Enable', False)
                e.step()
                e.memory.write('Enable', True)
                e.memory.write('ScanTotal', 33)
                before = copy.deepcopy(e.memory.values)
                with self.assertRaisesRegex(ModelError, 'ST line 2: .*'+message):
                    e.step()
                self.assertEqual(e.memory.values, before)
                self.assertEqual(e.scan_count, 1)

    def test_text_lab_full_scan_and_prescan(self):
        e=self.engine();self.assertEqual(e.blockers,[])
        self.assertEqual(e.memory.read('ClearedOnRun'),0);self.assertEqual(e.memory.read('ScanTotal'),0)
        self.assertEqual(e.memory.read('Accumulator.Count'),0)
        for _ in range(3):e.step()
        expected={'ScanTotal':3,'ClearedOnRun':17,'Sum':30,'Values':[0,3,6,9,12],'Scaled':61,'CaseResult':20,
                  'WhileCount':3,'RepeatCount':2,'SearchResult':3,'AOITotal':6,'Packed':15,'Done':True,'Truth':True}
        for ref,value in expected.items():self.assertEqual(e.memory.read(ref),value,ref)
        self.assertEqual(e.memory.string('Message'),'SCAN 3');self.assertEqual(e.memory.string('Shadow'),'SCAN 3')

    def time_tag(self, name, dtype, value=None, *, elements=None):
        tags = self.root.find('./Controller/Tags')
        tag = E.SubElement(tags, 'Tag', Name=name, TagType='Base', DataType=dtype)
        data = E.SubElement(tag, 'Data', Format='Decorated')
        if elements is None:
            E.SubElement(data, 'DataValue', DataType=dtype, Value=str(value))
        else:
            tag.set('Dimensions', str(len(elements)))
            array = E.SubElement(data, 'Array', DataType=dtype, Dimensions=str(len(elements)))
            for index, item in enumerate(elements):
                if item is not None:
                    E.SubElement(array, 'Element', Index=f'[{index}]', Value=str(item))

    def test_temporal_assignments_copy_exact_types_and_literal_ticks(self):
        expected = {}
        lines = []
        for dtype, source, ticks in (
            ('TIME32', 'T32#-1ms_2us', -1002),
            ('TIME', 'T#1s_3us', 1000003),
            ('LTIME', 'LT#1s_1ns', 1000000001),
            ('DT', 'DT#1970-01-01-05:30:00.000_001(UTC+05:30)', 1),
            ('LDT', 'LDT#2020-10-25-11:05:20.123_456_789', 1603623920123456789),
        ):
            formal, result = 'Source' + dtype, 'Result' + dtype
            self.time_tag(formal, dtype, 0)
            self.time_tag(result, dtype, 0)
            lines.extend([f'{formal}:={source};', f'{result}:={formal};'])
            expected[formal] = expected[result] = ticks

        e = self.engine('\n'.join(lines))
        self.assertEqual(e.blockers, [])
        e.step()
        for name, ticks in expected.items():
            self.assertEqual(e.memory.read(name, allow_time=True), ticks)

    def test_temporal_assignment_resolves_indirect_alias_only_in_reached_branch(self):
        ticks = 1603623920123456789
        self.time_tag('SavedTimes', 'LDT', elements=(None, ticks))
        self.time_tag('ResultTimes', 'LDT', elements=(None, 777))
        tags = self.root.find('./Controller/Tags')
        E.SubElement(tags, 'Tag', Name='TimeView', TagType='Alias', AliasFor='SavedTimes')
        e = self.engine('IF Enable THEN ResultTimes[BitIndex]:=TimeView[Selector]; END_IF;')
        self.assertEqual(e.blockers, [])
        e.memory.write('Enable', False)
        e.memory.write('Selector', 99)
        e.memory.write('BitIndex', 99)
        e.step()
        self.assertEqual(e.memory.read('ResultTimes', allow_time=True), [None, 777])
        e.memory.write('Enable', True)
        before = copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):
            e.step()
        self.assertEqual(e.memory.values, before)
        e.memory.write('Selector', 0)
        e.memory.write('BitIndex', 1)
        e.step()
        self.assertEqual(e.memory.read('ResultTimes', allow_time=True), [None, None])
        e.memory.write('Selector', 1)
        e.step()
        self.assertEqual(e.memory.read('ResultTimes', allow_time=True), [None, ticks])

    def test_legacy_timestamps_in_st_assignments_and_relations_use_exact_nanoseconds(self):
        self.time_tag('Coarse', 'DT', 1)
        self.time_tag('Readback', 'DT', 0)
        self.time_tag('Fine', 'LDT', 0)
        self.time_tag('Elapsed', 'LTIME', 0)
        self.scalar_tags('LINT', Raw=1000, NextRaw=0, CopyRaw=0, SignedCounter=-5)
        e = self.engine(
            'Fine:=Raw+LT#1ns; NextRaw:=Coarse+LT#1ns; CopyRaw:=Coarse; '
            'Readback:=Raw; Elapsed:=Fine-Raw; Done:=Raw<Fine; '
            'IF Raw=Coarse THEN State:=7; END_IF; SignedCounter:=SignedCounter-1L;')
        self.assertEqual(e.blockers, [])
        e.step()
        for name, expected in (('Fine', 1001), ('NextRaw', 1001), ('CopyRaw', 1000),
                               ('Readback', 1), ('Elapsed', 1), ('SignedCounter', -6),
                               ('Done', True), ('State', 7)):
            self.assertEqual(e.memory.read(name, allow_time=True), expected, name)

    def test_st_legacy_timestamp_faults_restore_indexed_writes_and_allow_retry(self):
        self.time_tag('SavedTimes', 'DT', elements=(None, 3))
        self.time_tag('RawInputs', 'LINT', elements=(None, 3000))
        self.time_tag('RawOutputs', 'LINT', elements=(91, 99))
        self.time_tag('Fine', 'LDT', 77)
        tags = self.root.find('./Controller/Tags')
        E.SubElement(tags, 'Tag', Name='RawView', TagType='Alias', AliasFor='RawInputs')
        e = self.engine('IF Enable THEN RawOutputs[BitIndex]:=SavedTimes[Selector]+LT#1ns; '
                        'Fine:=RawView[Selector]+LT#1ns; END_IF;')
        self.assertEqual(e.blockers, [])
        memory = e.memory
        memory.write('Enable', False)
        memory.write('Selector', 99)
        memory.write('BitIndex', 1)
        e.step()
        self.assertEqual(memory.read('RawOutputs'), [91, 99])
        memory.write('Enable', True)
        for index, ticks, reason in ((99, None, 'outside bounds'), (0, None, 'Unknown.*RawView'),
                                     (0, -1, 'LDT requires exact ticks')):
            with self.subTest(index=index, ticks=ticks):
                memory.write('Selector', index)
                if ticks is not None:
                    memory.write('RawInputs[0]', ticks)
                before = copy.deepcopy((memory.values, e.scan_count, e.time_ms))
                with self.assertRaisesRegex(ModelError, reason):
                    e.step()
                self.assertEqual((memory.values, e.scan_count, e.time_ms), before)

        memory.write('RawInputs[0]', 1000)
        e.step()
        self.assertEqual(memory.read('RawOutputs'), [91, None])
        self.assertEqual(memory.read('Fine', allow_time=True), 1001)
        memory.write('Selector', 1)
        e.step()
        self.assertEqual(memory.read('RawOutputs'), [91, 3001])

    def test_st_legacy_timestamp_assignment_enforces_result_family_and_precision(self):
        self.time_tag('Coarse', 'DT', 1)
        self.time_tag('Delay', 'LTIME', 10)
        self.scalar_tags('LINT', Raw=1001)
        for statement in ('Delay:=Raw;', 'Raw:=Coarse-Coarse;', 'Raw:=Delay;'):
            with self.subTest(statement=statement):
                e = self.engine(f'IF FALSE THEN {statement} END_IF;')
                self.assertTrue(e.blockers)

        for statement, diagnostic in (
            ('Coarse:=Raw;', 'fractional ticks'),
            ('Raw:=DT#1970-01-01-00:00:00-LT#1ns;', 'LDT requires exact ticks'),
        ):
            with self.subTest(statement=statement):
                e = self.engine(f'State:=7; {statement}')
                self.assertEqual(e.blockers, [])
                before = copy.deepcopy(e.memory.values)
                with self.assertRaisesRegex(ModelError, diagnostic):
                    e.step()
                self.assertEqual(e.memory.values, before)

    def test_temporal_nonretentive_assignment_and_late_fault_rollback(self):
        self.time_tag('Stamp', 'LDT', 777)
        e = self.engine(
            'IF FALSE THEN Stamp [:=] LDT#1970-01-01-00:00:00.000_000_001; END_IF; '
            'Stamp:=LDT#2020-10-25-11:05:20.123_456_789; State:=1/0;')
        self.assertEqual(e.blockers, [])
        self.assertEqual(e.memory.read('Stamp', allow_time=True), 0)
        with self.assertRaisesRegex(ModelError, 'zero'):
            e.step()
        self.assertEqual(e.memory.read('Stamp', allow_time=True), 0)
        self.assertEqual(e.scan_count, 0)

    def test_temporal_assignment_converts_exact_ticks_within_each_family(self):
        self.time_tag('Start', 'DT', 1767225600000001)
        self.time_tag('Stamp', 'LDT', 0)
        self.time_tag('Backdated', 'DT', 0)
        self.time_tag('NarrowDelay', 'TIME32', -1002)
        self.time_tag('MicroDelay', 'TIME', 0)
        self.time_tag('NanoDelay', 'LTIME', 0)
        self.time_tag('SelectedDelays', 'TIME32', elements=(11, None, 77))
        e = self.engine(
            'Stamp:=Start; Backdated:=Stamp; '
            'MicroDelay:=NarrowDelay; NanoDelay:=MicroDelay; '
            'SelectedDelays[Selector]:=NanoDelay; '
            'NanoDelay:=T32#-1ms_3us;')
        self.assertEqual(e.blockers, [])
        e.memory.write('Selector', 1)
        e.step()
        expected = {
            'Stamp': 1767225600000001000,
            'Backdated': 1767225600000001,
            'MicroDelay': -1002,
            'NanoDelay': -1003000,
            'SelectedDelays': [11, -1002, 77],
        }
        for ref, value in expected.items():
            self.assertEqual(e.memory.read(ref, allow_time=True), value, ref)

    def test_temporal_assignment_faults_only_when_conversion_is_reached(self):
        self.time_tag('Clock', 'DT', 12)
        self.time_tag('FineDelay', 'LTIME', -1001)
        self.time_tag('CoarseDelay', 'TIME', 34)
        self.time_tag('NarrowDelay', 'TIME32', 56)
        for assignment, message in (
            ('CoarseDelay:=FineDelay;', 'fractional ticks'),
            ('Clock:=LDT#1970-01-01-00:00:00.000_000_001;', 'fractional ticks'),
            ('NarrowDelay:=T#2147483648us;', 'TIME32 requires exact ticks in range'),
        ):
            with self.subTest(assignment=assignment):
                e = self.engine(f'State:=7; IF Enable THEN {assignment} END_IF;')
                self.assertEqual(e.blockers, [])
                e.memory.write('Enable', False)
                e.step()
                self.assertEqual(e.memory.read('State'), 7)
                e.memory.write('State', 5)
                e.memory.write('Enable', True)
                before = copy.deepcopy(e.memory.values)
                with self.assertRaisesRegex(ModelError, message):
                    e.step()
                self.assertEqual(e.memory.values, before)
                self.assertEqual(e.scan_count, 1)

    def test_temporal_assignment_rejects_cross_family_sources_and_whole_arrays(self):
        self.time_tag('Stamp', 'LDT', 0)
        self.time_tag('Delay', 'TIME', 0)
        self.time_tag('Times', 'LDT', elements=(0, 0))
        for statement, message in (
            ('Stamp:=Delay;', 'source from the same time/date family'),
            ('Delay:=Stamp;', 'source from the same time/date family'),
            ('Stamp:=State;', 'source from the same time/date family'),
            ('Stamp:=1;', 'requires a temporal tag or typed literal'),
            ('Times:=Stamp;', 'requires a scalar destination'),
            ('Stamp:=Times;', 'requires one scalar element'),
        ):
            with self.subTest(statement=statement):
                e = self.engine('IF FALSE THEN ' + statement + ' END_IF;')
                self.assertIn(message, str(e.blockers))

    def test_temporal_arithmetic_keeps_exact_mixed_precision_ticks(self):
        self.time_tag('Clock', 'DT', 1)
        self.time_tag('Delay', 'TIME', 1)
        self.time_tag('FineDelay', 'LTIME', 0)
        self.time_tag('Elapsed', 'LTIME', 0)
        self.time_tag('Times', 'LDT', elements=(None, None))
        self.time_tag('Backdated', 'DT', 0)
        e = self.engine(
            'FineDelay:=Delay+LT#1ns; '
            'Times[0]:=Clock+FineDelay; '
            'Times[1]:=FineDelay+LDT#1970-01-01-00:00:00.000_001_000; '
            'Elapsed:=Clock-Times[0]; '
            'FineDelay:=Delay-FineDelay; '
            'Backdated:=Times[1]-LT#1us_1ns;')
        self.assertEqual(e.blockers, [])
        e.step()
        for ref, ticks in (('FineDelay', -1), ('Elapsed', -1001), ('Times', [2001, 2001]), ('Backdated', 1)):
            self.assertEqual(e.memory.read(ref, allow_time=True), ticks, ref)

    def test_st_single_duration_signs_keep_exact_ticks(self):
        self.time_tag('Delay', 'TIME32', -2147483647)
        self.time_tag('Fine', 'LTIME', 0)
        self.time_tag('Coarse', 'TIME', 0)
        self.time_tag('NegativeLiteral', 'LTIME', 0)
        self.time_tag('PositiveLiteral', 'TIME32', 0)
        e = self.engine('Fine:=-Delay; Coarse:=+Delay; NegativeLiteral:=-LT#1ns; '
                        'PositiveLiteral:=-T32#-1us;')
        self.assertEqual(e.blockers, [])
        e.step()
        for ref, ticks in (('Fine', 2147483647000), ('Coarse', -2147483647),
                           ('NegativeLiteral', -1), ('PositiveLiteral', 1)):
            self.assertEqual(e.memory.read(ref, allow_time=True), ticks)

    def test_st_omitted_duration_sign_is_lazy_and_rolls_back_on_a_later_fault(self):
        self.time_tag('Delays', 'TIME32', elements=(None, 4))
        self.time_tag('Signs', 'LTIME', elements=(77, 99))
        self.scalar_tags('DINT', Limit=1)
        e = self.engine('IF Enable THEN Signs[BitIndex]:=-Delays[Selector]; State:=100/Limit; END_IF;')
        self.assertEqual(e.blockers, [])
        memory = e.memory
        memory.write('Enable', False)
        memory.write('Selector', 99)
        memory.write('BitIndex', 1)
        memory.write('Limit', 0)
        e.step()
        self.assertEqual(memory.read('Signs', allow_time=True), [77, 99])
        memory.write('Enable', True)
        for index, diagnostic in ((99, 'outside bounds'), (0, 'zero')):
            with self.subTest(index=index):
                memory.write('Selector', index)
                before = copy.deepcopy((memory.values, e.scan_count, e.time_ms))
                with self.assertRaisesRegex(ModelError, diagnostic):
                    e.step()
                self.assertEqual((memory.values, e.scan_count, e.time_ms), before)

        memory.write('Limit', 4)
        e.step()
        self.assertEqual(memory.read('Signs', allow_time=True), [77, None])
        memory.write('Selector', 1)
        e.step()
        self.assertEqual(memory.read('Signs', allow_time=True), [77, -4000])

    def test_st_duration_sign_checks_exact_narrowing_and_rejects_dates_and_compound_forms(self):
        self.time_tag('Saved', 'LTIME', elements=(None, 1, 2000))
        self.time_tag('Coarse', 'TIME32', 77)
        self.time_tag('Stamp', 'DT', 0)
        e = self.engine('Coarse:=-Saved[Selector];')
        self.assertEqual(e.blockers, [])
        for index, diagnostic in ((0, 'Unknown.*Saved'), (1, 'fractional ticks')):
            with self.subTest(index=index):
                e.memory.write('Selector', index)
                with self.assertRaisesRegex(ModelError, diagnostic):
                    e.step()
                self.assertEqual(e.memory.read('Coarse', allow_time=True), 77)
        e.memory.write('Selector', 2)
        e.step()
        self.assertEqual(e.memory.read('Coarse', allow_time=True), -2)

        for statement in ('Stamp:=-Stamp;', 'Coarse:=-(Saved[0]+LT#1ns);', 'Coarse:=-(-Saved[0]);'):
            with self.subTest(statement=statement):
                e = self.engine('IF FALSE THEN ' + statement + ' END_IF;')
                self.assertTrue(e.blockers)

    def test_temporal_arithmetic_defers_faults_and_restores_earlier_writes(self):
        self.time_tag('Coarse', 'TIME', 7)
        self.time_tag('Narrow', 'TIME32', 8)
        self.time_tag('Stamp', 'LDT', 9)
        for assignment, message in (
            ('Coarse:=T#1us+LT#1ns;', 'fractional ticks'),
            ('Narrow:=T32#2147483647us+T32#1us;', 'TIME32 requires exact ticks in range'),
            ('Stamp:=LDT#1970-01-01-00:00:00-LT#1ns;', 'LDT requires exact ticks in range'),
        ):
            with self.subTest(assignment=assignment):
                e = self.engine(f'State:=7; IF Enable THEN {assignment} END_IF;')
                self.assertEqual(e.blockers, [])
                e.memory.write('Enable', False)
                e.step()
                self.assertEqual(e.memory.read('State'), 7)
                e.memory.write('State', 5)
                e.memory.write('Enable', True)
                before = copy.deepcopy(e.memory.values)
                with self.assertRaisesRegex(ModelError, message):
                    e.step()
                self.assertEqual(e.memory.values, before)
                self.assertEqual(e.scan_count, 1)

    def test_temporal_arithmetic_rejects_unsupported_shapes_and_result_families(self):
        self.time_tag('Clock', 'DT', 1)
        self.time_tag('Delay', 'TIME', 1)
        for assignment, message in (
            ('Clock:=Clock+Clock;', 'Temporal arithmetic supports'),
            ('Delay:=Delay-Clock;', 'Temporal arithmetic supports'),
            ('Delay:=Clock+Delay;', 'result family must match'),
            ('Delay:=(Delay+Delay)-Delay;', 'one + or - operation'),
            ('Delay:=Delay+1;', 'one + or - operation'),
        ):
            with self.subTest(assignment=assignment):
                e = self.engine(f'IF FALSE THEN {assignment} END_IF;')
                self.assertIn(message, str(e.blockers))

    def test_temporal_relations_distinguish_adjacent_nanoseconds(self):
        self.time_tag('Stamp', 'LDT', 1603623920123456789)
        for operation, expected in (('=', False), ('<>', True), ('<', True),
                                    ('<=', True), ('>', False), ('>=', False)):
            with self.subTest(operation=operation):
                e = self.engine(f'Done:=Stamp {operation} LDT#2020-10-25-11:05:20.123_456_790;')
                self.assertEqual(e.blockers, [])
                e.step()
                self.assertIs(e.memory.read('Done'), expected)

    def test_temporal_tag_families_compare_across_precisions_in_if_and_while(self):
        self.time_tag('Delay', 'TIME32', -1002)
        self.time_tag('Stamp', 'LDT', 1001)
        self.time_tag('CoarseStamp', 'DT', 1)
        e = self.engine(
            'IF Delay=LT#-1ms_2us THEN State:=7; END_IF; '
            'WhileCount:=0; WHILE Stamp>CoarseStamp DO '
            'WhileCount:=WhileCount+1; Stamp:=LDT#1970-01-01-00:00:00.000_001_000; END_WHILE;')
        self.assertEqual(e.blockers, [])
        e.step()
        self.assertEqual(e.memory.read('State'), 7)
        self.assertEqual(e.memory.read('WhileCount'), 1)
        self.assertEqual(e.memory.read('Stamp', allow_time=True), 1000)

    def test_temporal_if_skips_unreached_indices_and_rolls_back_unknown_reads(self):
        self.time_tag('Times', 'LDT', elements=(None, 2))
        e = self.engine(
            'State:=7; IF Enable THEN '
            'IF Times[Selector]>LDT#1970-01-01-00:00:00.000_000_001 THEN State:=12; END_IF; '
            'END_IF;')
        self.assertEqual(e.blockers, [])
        e.memory.write('Enable', False)
        e.memory.write('Selector', 99)
        e.step()
        self.assertEqual(e.memory.read('State'), 7)
        e.memory.write('Enable', True)
        e.memory.write('Selector', 0)
        e.memory.write('State', 5)
        before = copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError, 'Unknown initial byte/value'):
            e.step()
        self.assertEqual(e.memory.values, before)
        e.memory.write('Selector', 1)
        e.step()
        self.assertEqual(e.memory.read('State'), 12)

    def test_temporal_relations_compose_with_booleans_and_partial_strings(self):
        self.time_tag('Delay', 'LTIME', 1001)
        self.time_tag('Stamp', 'LDT', 1603623920123456789)
        engine = self.engine(
            "Done := Enable AND Message > 'Z' AND Delay > T#1us "
            "AND NOT (Stamp >= LDT#2020-10-25-11:05:20.123_456_790) AND TRUE;"
        )
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('Enable', True)
        memory.write_string('Message', 'Za')
        memory.values['message']['DATA'][1] = None
        engine.step()
        self.assertTrue(memory.read('Done'))
        memory.write('Delay', 1000)
        engine.step()
        self.assertFalse(memory.read('Done'))

    def test_composed_temporal_condition_requires_eager_operands_and_rolls_back(self):
        self.time_tag('Delay', 'LTIME', 1001)
        engine = self.engine(
            "State := 42; IF FALSE AND Delay > T#1us AND Message = 'Za' THEN State := 9; END_IF;"
        )
        self.assertEqual(engine.blockers, [])
        engine.memory.write('State', 7)
        engine.memory.write_string('Message', 'Za')
        engine.memory.values['message']['DATA'][1] = None
        with self.assertRaisesRegex(ModelError, 'unknown active DATA'):
            engine.step()
        self.assertEqual(engine.memory.read('State'), 7)

    def test_temporal_conditions_compose_with_independent_numeric_relations(self):
        self.time_tag('Delay', 'LTIME', 1001)
        self.time_tag('StartStamp', 'DT', 1)
        self.scalar_tags('LINT', LargeCount=9007199254740993, RawStamp=1000, SignedCount=-1)
        self.scalar_tags('REAL', Speed=1.25)
        engine = self.engine(
            "Done := (Delay > T#1us) AND (LargeCount > 9007199254740992L) "
            "AND (StartStamp = RawStamp) AND (SignedCount < 0) "
            "AND (Speed * 2.0 = 2.5) AND ((Selector AND 3) = 1) AND (Message <> 'Idle');"
        )
        self.assertEqual(engine.blockers, [])
        engine.memory.write_string('Message', 'Run')
        engine.memory.write('Selector', 5)
        engine.step()
        self.assertTrue(engine.memory.read('Done'))
        engine.memory.write('LargeCount', 9007199254740992)
        engine.step()
        self.assertFalse(engine.memory.read('Done'))

    def test_temporal_and_numeric_relations_still_evaluate_both_sides(self):
        self.time_tag('Delay', 'LTIME', 0)
        engine = self.engine('State := 42; Done := (Delay > T#1us) AND (10 / Selector > 1);')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('State', 7)
        engine.memory.write('Selector', 0)
        with self.assertRaisesRegex(ModelError, 'divide by zero'):
            engine.step()
        self.assertEqual(engine.scan_count, 0)
        self.assertEqual(engine.memory.read('State'), 7)
        engine.memory.write('Selector', 2)
        engine.step()
        self.assertFalse(engine.memory.read('Done'))
        self.assertEqual(engine.memory.read('State'), 42)

    def test_temporal_comparisons_require_direct_operands_and_matching_families(self):
        self.time_tag('Stamp', 'LDT', 1)
        self.time_tag('Delay', 'TIME', 0)
        for condition in ('Stamp>Delay', 'Stamp=1', 'Stamp+Delay>Stamp', '-Delay=Delay',
                          'Stamp=Message', '(Stamp>Stamp) OR Delay', '(Stamp=Stamp) AND Selector'):
            with self.subTest(condition=condition):
                e = self.engine(f'IF FALSE THEN IF {condition} THEN State:=1; END_IF; END_IF;')
                self.assertTrue(e.blockers)

    def test_if_elsif_else_select_first_true_branch(self):
        source='IF Selector=1 THEN State:=1; ELSIF Selector>0 THEN State:=2; ELSIF Selector=3 THEN State:=3; ELSE State:=-1; END_IF;'
        e=self.engine(source);self.assertEqual(e.blockers,[])
        for selector,result in ((1,1),(3,2),(-1,-1)):
            e.memory.write('Selector',selector);e.step();self.assertEqual(e.memory.read('State'),result)

    def test_false_st_branch_is_not_false_scanned(self):
        e=self.engine('IF Enable THEN State:=7; END_IF;');e.step();e.memory.write('Enable',False);e.step()
        self.assertEqual(e.memory.read('State'),7)

    def test_unreached_faulting_branch_does_not_evaluate(self):
        e=self.engine('IF Enable THEN State:=4; ELSE State:=1.0/0.0; END_IF;');self.assertEqual(e.blockers,[]);e.step()
        self.assertEqual(e.memory.read('State'),4)

    def test_unknown_instruction_in_false_branch_still_blocks(self):
        self.assertTrue(self.engine('IF FALSE THEN SECRET(State); END_IF;').blockers)

    def test_st_rejects_ladder_only_instruction_forms(self):
        for text in ('OTE(Done);','TON(Accumulator,?,?);','MOV(1,State);','CMP(State=1);'):
            with self.subTest(text=text):self.assertTrue(self.engine(text).blockers)

    def test_nonretentive_assignment_resets_even_in_false_branch(self):
        e=self.engine('IF FALSE THEN ClearedOnRun [:=] 7; END_IF;');self.assertEqual(e.blockers,[])
        self.assertEqual(e.memory.read('ClearedOnRun'),0);e.memory.write('ClearedOnRun',9);e.step()
        self.assertEqual(e.memory.read('ClearedOnRun'),9)

    def test_ordinary_assignment_retains_imported_value_until_executed(self):
        e=self.engine('IF FALSE THEN ClearedOnRun:=7; END_IF;');self.assertEqual(e.memory.read('ClearedOnRun'),99)

    def test_tnd_ends_the_routine_from_a_loop_and_prescan_still_visits_following_lines(self):
        engine = self.engine(
            'State:=1;\n'
            'FOR Index:=0 TO 2 DO\n'
            '  IF Index=1 AND Enable THEN\n'
            '    TND();\n'
            '  END_IF;\n'
            '  State:=State+1;\n'
            'END_FOR;\n'
            'ClearedOnRun [:=] 12;')
        self.assertEqual(engine.blockers, [])
        self.assertEqual(engine.memory.read('ClearedOnRun'), 0)

        engine.memory.write('Enable', True)
        engine.step()
        self.assertEqual(engine.memory.read('State'), 2)
        self.assertEqual(engine.memory.read('Index'), 1)
        self.assertEqual(engine.memory.read('ClearedOnRun'), 0)
        terminal = engine.trace[-1]
        self.assertEqual((terminal['number'], terminal['detail']), ('3', 'temporary end'))

        engine.memory.write('Enable', False)
        engine.step()
        self.assertEqual(engine.memory.read('State'), 4)
        self.assertEqual(engine.memory.read('Index'), 3)
        self.assertEqual(engine.memory.read('ClearedOnRun'), 12)
        self.assertFalse(any(row.get('detail') == 'temporary end' for row in engine.trace))

    def test_tnd_rejects_operands_during_preflight_even_when_unreached(self):
        engine = self.engine('IF FALSE THEN TND(State); END_IF;')
        self.assertTrue(any('TND' in blocker and 'operand' in blocker for blocker in engine.blockers))

    def test_for_positive_negative_zero_iterations_and_terminal_counter(self):
        for start,end,step,total,index in ((0,4,1,10,5),(4,0,-2,6,-2),(4,0,1,0,4),(0,4,-1,0,0)):
            with self.subTest(start=start,end=end,step=step):
                e=self.engine(f'Sum:=0; FOR Index:={start} TO {end} BY {step} DO Sum:=Sum+Index; END_FOR;')
                self.assertEqual(e.blockers,[]);e.step();self.assertEqual(e.memory.read('Sum'),total);self.assertEqual(e.memory.read('Index'),index)

    def test_for_exit_leaves_counter_at_exit_value(self):
        e=self.engine('Sum:=0; FOR Index:=0 TO 9 DO IF Index=3 THEN EXIT; END_IF; Sum:=Sum+Index; END_FOR;')
        e.step();self.assertEqual(e.memory.read('Sum'),3);self.assertEqual(e.memory.read('Index'),3)

    def test_exit_affects_nearest_nested_loop(self):
        e=self.engine('Sum:=0; FOR Index:=0 TO 1 DO FOR BitIndex:=0 TO 5 DO Sum:=Sum+1; EXIT; END_FOR; Sum:=Sum+10; END_FOR;')
        e.step();self.assertEqual(e.memory.read('Sum'),22)

    def test_for_zero_step_rolls_back(self):
        e=self.engine('State:=9; FOR Index:=0 TO 4 BY Step DO Sum:=Sum+1; END_FOR;');e.memory.write('Step',0)
        before=copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError,'zero'):e.step()
        self.assertEqual(e.memory.values,before);self.assertEqual(e.time_ms,0)

    def test_for_rejects_real_bounds_or_counter(self):
        self.assertTrue(self.engine('FOR Index:=0 TO 2.0 DO Sum:=1; END_FOR;').blockers)
        self.assertTrue(self.engine('FOR Done:=0 TO 2 DO Sum:=1; END_FOR;').blockers)

    def test_for_mutating_bounds_and_aggregate_counter_are_blocked(self):
        for source in ('FOR Index:=0 TO Step DO Step:=Step+1; END_FOR;',
                       'FOR Index:=0 TO Index+3 DO Sum:=1; END_FOR;',
                       'FOR Values:=0 TO 2 DO Sum:=1; END_FOR;'):
            with self.subTest(source=source):self.assertTrue(self.engine(source).blockers)

    def test_for_rejects_fixed_counter_writes_from_assignments_and_nested_loops(self):
        tags = self.root.find('./Controller/Tags')
        E.SubElement(tags, 'Tag', Name='CounterAlias', TagType='Alias', AliasFor='Index')
        for statement in ('Index:=1;', 'CounterAlias:=1;', 'Index.0:=1;',
                          'FOR CounterAlias:=0 TO 1 DO END_FOR;'):
            with self.subTest(statement=statement):
                engine = self.engine(f'FOR Index:=0 TO 2 DO IF FALSE THEN {statement} END_IF; END_FOR;')
                self.assertIn('FOR body cannot write its active counter', str(engine.blockers))

    def test_for_protects_selected_counter_against_live_assignment_or_nested_loop(self):
        for statement in ('Values[Step]:=99;', 'Values[Step].0:=1;',
                          'FOR Values[Step]:=10 TO 11 DO END_FOR;'):
            with self.subTest(statement=statement):
                engine = self.engine(
                    f'State:=7; FOR Values[Selector]:=0 TO 2 DO {statement} END_FOR;'
                )
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('Selector', 0)
                memory.write('Step', 0)
                before = copy.deepcopy(memory.values)
                with self.assertRaisesRegex(ModelError, 'FOR body cannot write an active counter'):
                    engine.step()
                self.assertEqual(memory.values, before)
                self.assertEqual(engine.scan_count, 0)
                memory.write('Step', 1)
                engine.step()
                self.assertEqual(memory.read('Values[0]'), 3)
                self.assertEqual(memory.read('State'), 7)

    def test_for_checks_fixed_typed_counter_writes_at_load(self):
        engine = self.engine('FOR Values[1L]:=0 TO 2 DO Values[16#1U]:=9; END_FOR;')
        self.assertIn('FOR body cannot write its active counter', str(engine.blockers))
        engine = self.engine('FOR Values[1L]:=0 TO 2 DO Values[16#2U]:=9; END_FOR;')
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('Values[2]'), 9)

    def test_for_guards_indexed_scalar_instruction_destinations(self):
        for instruction in ('SIZE(Values,0,Values[Step]);', 'SWPB(State,REVERSE,Values[Step]);'):
            with self.subTest(instruction=instruction):
                engine = self.engine(
                    f'State:=7; FOR Values[Selector]:=0 TO 2 DO {instruction} END_FOR;'
                )
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('Selector', 0)
                memory.write('Step', 0)
                before = copy.deepcopy(memory.values)
                with self.assertRaisesRegex(ModelError, 'FOR body cannot write an active counter'):
                    engine.step()
                self.assertEqual(memory.values, before)
                self.assertEqual(engine.scan_count, 0)
                memory.write('Step', 1)
                engine.step()
                self.assertEqual(memory.read('Values[0]'), 3)
                self.assertEqual(memory.read('Values[1]'), 5 if instruction.startswith('SIZE') else 0x07000000)

    def test_for_checks_all_cells_in_a_live_fill_window(self):
        engine = self.engine(
            'State := 7; FOR Values[Selector] := 0 TO 2 DO '
            'FLL(19, Values[0], Step); END_FOR;'
        )
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('Selector', 1)
        memory.write('Step', 2)
        before = copy.deepcopy(memory.values)
        with self.assertRaisesRegex(ModelError, 'FOR body cannot write an active counter'):
            engine.step()
        self.assertEqual(memory.values, before)
        self.assertEqual(engine.scan_count, 0)

        memory.write('Step', 0)
        engine.step()
        self.assertEqual(memory.read('Values[0]'), 0)
        self.assertEqual(memory.read('Values[1]'), 3)

        memory.write('Step', 1)
        engine.step()
        self.assertEqual(memory.read('Values[0]'), 19)
        self.assertEqual(memory.read('Values[1]'), 3)

    def test_for_checks_clipped_live_copy_windows(self):
        for instruction in ('COP', 'CPS'):
            with self.subTest(instruction=instruction):
                engine = self.engine(
                    'State := 7; FOR Values[Selector] := 0 TO 2 DO '
                    f'{instruction}(Values[BitIndex], Values[0], Step); END_FOR;'
                )
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('Selector', 1)
                memory.write('BitIndex', 3)
                memory.write('Values[3]', 19)
                memory.write('Values[4]', 23)
                memory.write('Step', 2)
                before = copy.deepcopy(memory.values)
                with self.assertRaisesRegex(ModelError, 'FOR body cannot write an active counter'):
                    engine.step()
                self.assertEqual(memory.values, before)
                self.assertEqual(engine.scan_count, 0)

                memory.write('Step', 0)
                engine.step()
                self.assertEqual(memory.read('Values[0]'), 0)

                memory.write('Step', 2)
                memory.write('BitIndex', 4)
                engine.step()
                self.assertEqual(memory.read('Values[0]'), 23)
                self.assertEqual(memory.read('Values[1]'), 3)

    def test_for_guards_an_aoi_inout_at_its_selected_address(self):
        self.root.find('./Controller/Tags/Tag[@Name="BitIndex"]/Data/DataValue').set('Value', '1')
        definition = self.root.find('./Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition')
        E.SubElement(definition.find('Parameters'), 'Parameter', Name='SelectedValue',
                     DataType='DINT', Usage='InOut', Required='true', Visible='true')
        logic = definition.find('./Routines/Routine[@Name="Logic"]/STContent')
        logic.clear()
        E.SubElement(logic, 'Line', Number='0').text = 'SelectedValue := 19;'
        engine = self.engine(
            'State := 7; FOR Values[Selector] := 0 TO 2 DO '
            'BitIndex := Step; '
            'LabSTAccumulator(Accumulator,Step,AOITotal,Values[BitIndex]); END_FOR;'
        )
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('Selector', 0)
        memory.write('Step', 0)
        before = copy.deepcopy(memory.values)
        with self.assertRaisesRegex(ModelError, 'FOR body cannot write an active counter'):
            engine.step()
        self.assertEqual(memory.values, before)
        self.assertEqual(engine.scan_count, 0)

        memory.write('Step', 1)
        engine.step()
        self.assertEqual(memory.read('Values[0]'), 3)
        self.assertEqual(memory.read('Values[1]'), 19)

    def test_for_guards_aoi_output_after_a_callee_reselects_its_destination(self):
        self.root.find('./Controller/Tags/Tag[@Name="BitIndex"]/Data/DataValue').set('Value', '1')
        definition = self.root.find('./Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition')
        E.SubElement(definition.find('Parameters'), 'Parameter', Name='OutputIndex',
                     DataType='DINT', Usage='InOut', Required='true', Visible='true')
        logic = definition.find('./Routines/Routine[@Name="Logic"]/STContent')
        logic.clear()
        E.SubElement(logic, 'Line', Number='0').text = 'Total := 19; OutputIndex := Step;'
        engine = self.engine(
            'State := 7; FOR Values[Selector] := 0 TO 2 DO '
            'LabSTAccumulator(Accumulator,Step,Values[BitIndex],BitIndex); END_FOR;'
        )
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('Selector', 0)
        memory.write('BitIndex', 1)
        memory.write('Step', 0)
        before = copy.deepcopy(memory.values)
        with self.assertRaisesRegex(ModelError, 'FOR body cannot write an active counter'):
            engine.step()
        self.assertEqual(memory.values, before)
        self.assertEqual(engine.scan_count, 0)

        memory.write('Step', 2)
        engine.step()
        self.assertEqual(memory.read('Values[0]'), 3)
        self.assertEqual(memory.read('Values[1]'), 0)
        self.assertEqual(memory.read('Values[2]'), 19)
        self.assertEqual(memory.read('BitIndex'), 2)

    def test_for_guards_aoi_instance_input_and_structured_body_writes(self):
        from test_st_timers import combine_records

        combine_records(self.root, 'Accumulators', ('Accumulator', 'Accumulator'))
        for field in ('Step', 'Total'):
            with self.subTest(field=field):
                engine = self.engine(
                    f'State := 7; FOR Accumulators[Choice].{field} := 0 TO 2 DO '
                    'LabSTAccumulator(Accumulators[0],19,AOITotal); END_FOR;'
                )
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                before = copy.deepcopy(memory.values)
                with self.assertRaisesRegex(ModelError, 'FOR body cannot write an active counter'):
                    engine.step()
                self.assertEqual(memory.values, before)
                self.assertEqual(engine.scan_count, 0)

                memory.write('Choice', 1)
                engine.step()
                self.assertEqual(memory.read(f'Accumulators[1].{field}'), 3)
                self.assertEqual(memory.read('Accumulators[0].Step'), 19)
                self.assertEqual(memory.read('AOITotal'), 57)

    def test_for_aoi_accepts_read_only_counter_and_unbound_nullable_argument(self):
        definition = self.root.find('./Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition')
        parameters = definition.find('Parameters')
        required = dict(DataType='DINT', Usage='InOut', Required='true', Visible='true')
        readonly = E.SubElement(parameters, 'Parameter', Name='CurrentIndex', Constant='true', **required)
        optional = E.SubElement(parameters, 'Parameter', Name='OptionalSlot', CanBeNull='true', **required)
        logic = definition.find('./Routines/Routine[@Name="Logic"]/STContent')
        logic.clear()
        E.SubElement(logic, 'Line', Number='0').text = 'Total := CurrentIndex;'
        source = ('FOR Index := 0 TO 2 DO '
                  'LabSTAccumulator(Accumulator,Step,AOITotal,Index,0); END_FOR;')
        engine = self.engine(source)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('AOITotal'), 2)
        self.assertEqual(engine.memory.read('Index'), 3)

        readonly.set('Constant', 'false')
        self.assertIn('FOR body cannot write its active counter', str(self.engine(source).blockers))
        readonly.set('Constant', 'true')
        optional.set('CanBeNull', 'false')
        self.assertIn('requires CanBeNull', str(self.engine(source).blockers))

    def test_for_counter_guard_allows_reselection_to_an_independent_cell(self):
        engine = self.engine(
            'Sum:=0; FOR Values[Selector]:=0 TO 2 DO '
            'Selector:=1; Values[Selector]:=99; Sum:=Sum+Values[0]; END_FOR;'
        )
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Selector', 0)
        engine.step()
        self.assertEqual(engine.memory.read('Values[0]'), 3)
        self.assertEqual(engine.memory.read('Values[1]'), 99)
        self.assertEqual(engine.memory.read('Sum'), 3)

    def test_for_indirect_counter_keeps_its_selected_cell_when_selector_changes(self):
        tags = self.root.find('./Controller/Tags')
        E.SubElement(tags, 'Tag', Name='Counters', TagType='Alias', AliasFor='Values')
        engine = self.engine(
            'Sum:=0; FOR Counters[Selector]:=0 TO 4 BY Step DO '
            'Sum:=Sum+Values[1]; Selector:=99; END_FOR;')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Selector', 1)
        engine.memory.write('Values[3]', 77)
        engine.step()
        self.assertEqual(engine.memory.read('Selector'), 99)
        self.assertEqual(engine.memory.read('Sum'), 6)
        self.assertEqual(engine.memory.read('Values'), [0, 6, 0, 77, 0])

    def test_for_indirect_counter_checks_live_overlap_with_bound_before_initializing(self):
        engine = self.engine(
            'FOR Values[Selector]:=0 TO Values[2] BY Step DO Sum:=Sum+1; END_FOR;')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Selector', 1)
        engine.memory.write('Values[2]', 4)
        engine.step()
        self.assertEqual(engine.memory.read('Values'), [0, 6, 4, 0, 0])

        engine.memory.write('Selector', 2)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'FOR bounds/step cannot depend on its counter'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        self.assertEqual(engine.scan_count, 1)

    def test_for_indirect_counter_resolves_bounds_only_in_reached_loops(self):
        source = ('State:=7; IF Enable THEN FOR Values[Selector]:=0 TO 2 DO '
                  'Sum:=Sum+1; END_FOR; END_IF;')
        engine = self.engine(source)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Enable', False)
        engine.memory.write('Selector', 99)
        engine.step()
        self.assertEqual(engine.memory.read('State'), 7)

        engine.memory.write('State', 9)
        engine.memory.write('Enable', True)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'Array index outside bounds'):
            engine.step()
        self.assertEqual(engine.memory.values, before)

        self.root.find('Controller').set('MajorRev', '34')
        self.assertTrue(self.engine(source).blockers)

    def test_for_indirect_limit_and_increment_support_selectors_and_aliases(self):
        tags = self.root.find('./Controller/Tags')
        E.SubElement(tags, 'Tag', Name='Bounds', TagType='Alias', AliasFor='Values')
        engine = self.engine(
            'Sum:=0; FOR Index:=4 TO Bounds[Selector] BY Values[Selector+1] DO '
            'Sum:=Sum+Index; END_FOR;')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Selector', 1)
        engine.memory.write('Values[1]', 0)
        engine.memory.write('Values[2]', -2)
        engine.step()
        self.assertEqual(engine.memory.read('Sum'), 6)
        self.assertEqual(engine.memory.read('Index'), -2)

    def test_for_indirect_bounds_protect_subscript_dependencies_and_candidate_cells(self):
        for body in ('Selector:=2;', 'Values[4]:=2;'):
            with self.subTest(body=body):
                engine = self.engine(f'FOR Index:=0 TO Values[Selector] DO {body} END_FOR;')
                self.assertIn('FOR body cannot modify tags', str(engine.blockers))
        engine = self.engine('FOR Index:=0 TO Values[Values[Index]] DO Sum:=Sum+1; END_FOR;')
        self.assertIn('FOR bounds/step cannot depend on its counter', str(engine.blockers))

    def test_for_aliased_limit_protects_the_selector_in_its_declaring_scope(self):
        tags = self.root.find('./Controller/Tags')
        E.SubElement(tags, 'Tag', Name='SelectedLimit', TagType='Alias', AliasFor='Values[Selector]')
        E.SubElement(tags, 'Tag', Name='LimitView', TagType='Alias', AliasFor='SelectedLimit')
        E.SubElement(tags, 'Tag', Name='SelectedSelector', TagType='Alias', AliasFor='Selector')
        program = self.root.find('./Controller/Programs/Program')
        locals_xml = program.find('Tags')
        if locals_xml is None:
            locals_xml = E.SubElement(program, 'Tags')
        locals_xml.append(copy.deepcopy(tags.find('Tag[@Name="Selector"]')))
        for source, message in (
            ('FOR Index:=0 TO LimitView DO SelectedSelector:=2; END_FOR;', 'FOR body cannot modify tags'),
            ('FOR SelectedSelector:=0 TO LimitView DO Sum:=Sum+1; END_FOR;', 'FOR bounds/step cannot depend'),
        ):
            with self.subTest(source=source):
                # A controller-scoped alias selects the controller Selector
                # even when MainProgram defines a tag with the same name.
                self.assertIn(message, str(self.engine(source).blockers))

        engine = self.engine('FOR Index:=0 TO LimitView DO Selector:=99; Sum:=Sum+1; END_FOR;')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Selector', 1)
        engine.memory.write('Values[1]', 2)
        engine.step()
        self.assertEqual(engine.memory.read('Sum'), 3)
        self.assertEqual(engine.memory.read('Program:MainProgram.Selector'), 99)
        self.assertEqual(engine.memory.read('Selector'), 1)

    def test_for_rechecks_aliased_limit_when_jsr_changes_its_selected_cell(self):
        tags = self.root.find('./Controller/Tags')
        E.SubElement(tags, 'Tag', Name='LimitView', TagType='Alias', AliasFor='Values[Selector]')
        self.text('SBR(AdjustInput); Selector:=0; RET(AdjustInput);', 'TextAdjust')
        engine = self.engine(
            'FOR Values[0]:=0 TO LimitView DO JSR(TextAdjust,1,0,Scaled); END_FOR;'
        )
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Selector', 1)
        engine.memory.write('Values[1]', 0)
        engine.instruction_limit = 100
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'FOR bounds/step cannot depend on its counter'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        self.assertEqual(engine.scan_count, 0)

    def test_for_indirect_limit_checks_overlap_and_skips_unreached_indices(self):
        engine = self.engine(
            'IF Enable THEN FOR Values[0]:=0 TO Values[Selector] DO '
            'Sum:=Sum+1; END_FOR; END_IF;')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Enable', False)
        engine.memory.write('Selector', 99)
        engine.step()
        engine.memory.write('Enable', True)
        engine.memory.write('Selector', 1)
        engine.memory.write('Values[1]', 1)
        engine.step()
        self.assertEqual(engine.memory.read('Values[0]'), 2)
        engine.memory.write('Selector', 0)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'FOR bounds/step cannot depend on its counter'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        self.assertEqual(engine.scan_count, 2)

    def test_for_jsr_rolls_back_a_write_to_the_selected_indirect_limit(self):
        engine = self.engine(
            'FOR Index:=0 TO Values[Selector] DO JSR(LadderScale,1,Index,Values[1]); END_FOR;')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Selector', 1)
        engine.memory.write('Values[1]', 4)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'JSR changed an active FOR limit or increment'):
            engine.step()
        self.assertEqual(engine.memory.values, before)

    def test_for_read_only_tag_bound_is_supported(self):
        e=self.engine('Sum:=0; FOR Index:=0 TO Step DO Sum:=Sum+Index; END_FOR;');self.assertEqual(e.blockers,[]);e.step()
        self.assertEqual(e.memory.read('Sum'),3)

    def test_for_with_tag_limit_and_increment_calls_ladder_with_nested_st(self):
        project = self.engine(
            'Sum:=0; FOR Index:=0 TO Selector+1 BY Step DO '
            'JSR(LadderScale,1,Index,Scaled); Sum:=Sum+Scaled; END_FOR;')
        harness = Engine(project.project, 'routine', 'MainProgram/MainRoutine')
        for engine in (project, harness):
            with self.subTest(mode=engine.mode):
                self.assertEqual(engine.blockers, [])
                engine.memory.write('Selector', 3)
                engine.memory.write('Step', 2)
                engine.step()
                self.assertEqual(engine.memory.read('Sum'), 15)
                self.assertEqual(engine.memory.read('Index'), 6)
                self.assertEqual(engine.memory.read('Scaled'), 9)

    def test_for_jsr_rejects_return_to_limit_and_rolls_back_all_writes(self):
        engine = self.engine(
            'State:=7; FOR Index:=0 TO Step DO JSR(LadderScale,1,Index,Step); END_FOR;')
        self.assertEqual(engine.blockers, [])
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'JSR changed an active FOR limit or increment'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        self.assertEqual(engine.scan_count, 0)

    def test_for_jsr_rejects_return_to_the_counter_and_recovers_when_call_is_skipped(self):
        engine = self.engine(
            'State:=7; Sum:=0; FOR Index:=0 TO 2 DO '
            'IF Enable THEN JSR(LadderScale,1,Index,Index); END_IF; '
            'Sum:=Sum+Index; END_FOR;'
        )
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Enable', True)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'JSR changed an active FOR counter'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        self.assertEqual(engine.scan_count, 0)
        self.assertEqual(engine.calls.stack, [])
        engine.memory.write('Enable', False)
        engine.step()
        self.assertEqual(engine.memory.read('Index'), 3)
        self.assertEqual(engine.memory.read('Sum'), 3)

    def test_for_jsr_rejects_same_value_return_to_the_captured_counter(self):
        self.text('SBR(AdjustInput); Selector := 1; RET(AdjustInput);', 'TextAdjust')
        engine = self.engine(
            'FOR Values[0] := 0 TO 2 DO '
            'JSR(TextAdjust,1,Values[0],Values[Selector]); END_FOR;'
        )
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('Selector', 0)
        before = copy.deepcopy(memory.values)
        with self.assertRaisesRegex(ModelError, 'active FOR counter through a RET write'):
            engine.step()
        self.assertEqual(memory.values, before)
        self.assertEqual(engine.scan_count, 0)
        self.assertEqual(engine.calls.stack, [])

        memory.write('Selector', 1)
        engine.step()
        self.assertEqual(memory.read('Values[0]'), 3)
        self.assertEqual(memory.read('Values[1]'), 2)

    def test_nested_sbr_rejects_same_value_copy_to_a_live_for_counter(self):
        self.root.find('.//Routine[@Name="LadderScale"]/RLLContent/Rung[@Number="1"]/Text').text = 'MOV(FormalSum,ScaleWork);'
        self.text('SBR(Values[Selector]); RET(Values[Selector]);', 'TextAdjust')
        engine = self.engine(
            'FOR Values[0] := 0 TO 2 DO '
            'JSR(LadderScale,1,Values[0],Scaled); END_FOR;'
        )
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('Selector', 0)
        before = copy.deepcopy(memory.values)
        with self.assertRaisesRegex(ModelError, 'active FOR counter through a SBR write'):
            engine.step()
        self.assertEqual(memory.values, before)
        self.assertEqual(engine.scan_count, 0)
        self.assertEqual(engine.calls.stack, [])

        memory.write('Selector', 1)
        engine.step()
        self.assertEqual(memory.read('Values[0]'), 3)
        self.assertEqual(memory.read('Values[1]'), 2)

    def test_nested_st_rejects_same_value_writes_to_the_outer_counter(self):
        for write in ('Values[Selector] := Values[Selector];',
                      'FLL(Values[Selector],Values[Selector],1);'):
            with self.subTest(write=write):
                self.text(f'SBR(AdjustInput); {write} RET(AdjustInput);', 'TextAdjust')
                engine = self.engine(
                    'FOR Values[0] := 0 TO 2 DO JSR(LadderScale,1,7,Scaled); END_FOR;'
                )
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('Selector', 0)
                before = copy.deepcopy(memory.values)
                with self.assertRaisesRegex(ModelError, 'active FOR counter through a Structured Text write'):
                    engine.step()
                self.assertEqual(memory.values, before)
                self.assertEqual(engine.scan_count, 0)

                memory.write('Selector', 1)
                engine.step()
                self.assertEqual(memory.read('Values[0]'), 3)

    def test_nested_jsr_protects_the_outer_counter_cell_after_selector_changes(self):
        tags = self.root.find('./Controller/Tags')
        E.SubElement(tags, 'Tag', Name='FirstCounter', TagType='Alias', AliasFor='Values[0]')
        self.text('SBR(AdjustInput); Selector:=1; FirstCounter:=99; RET(AdjustInput);', 'TextAdjust')
        engine = self.engine(
            'FOR Values[Selector]:=0 TO 2 DO FOR BitIndex:=0 TO 0 DO '
            'JSR(LadderScale,1,7,Scaled); END_FOR; END_FOR;'
        )
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Selector', 0)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'JSR changed an active FOR counter'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        self.assertEqual(engine.scan_count, 0)

    def test_for_jsr_can_change_the_selector_and_a_different_array_element(self):
        self.text('SBR(AdjustInput); Selector:=1; Values[1]:=99; RET(AdjustInput);', 'TextAdjust')
        engine = self.engine(
            'Sum:=0; FOR Values[Selector]:=0 TO 2 DO '
            'JSR(LadderScale,1,7,Scaled); Sum:=Sum+Values[0]; END_FOR;'
        )
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Selector', 0)
        engine.step()
        self.assertEqual(engine.memory.read('Values[0]'), 3)
        self.assertEqual(engine.memory.read('Values[1]'), 99)
        self.assertEqual(engine.memory.read('Sum'), 3)

    def test_nested_for_jsr_protects_outer_increment_from_alias_write(self):
        tags = self.root.find('./Controller/Tags')
        E.SubElement(tags, 'Tag', Name='StepAlias', TagType='Alias', AliasFor='Step')
        self.text('SBR(AdjustInput); StepAlias:=StepAlias+1; RET(AdjustInput);', 'TextAdjust')
        engine = self.engine(
            'FOR Index:=0 TO Selector BY Step DO FOR BitIndex:=0 TO 0 DO '
            'IF Enable THEN JSR(LadderScale,1,Index,Scaled); END_IF; END_FOR; END_FOR;')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Selector', 4)
        engine.memory.write('Step', 2)
        engine.memory.write('Enable', False)
        engine.step()
        self.assertEqual(engine.memory.read('Index'), 6)
        engine.memory.write('Enable', True)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'JSR changed an active FOR limit or increment'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        self.assertEqual(engine.scan_count, 1)

    def test_while_can_execute_zero_times_repeat_executes_once(self):
        e=self.engine('Sum:=0; WHILE FALSE DO Sum:=100; END_WHILE; REPEAT Sum:=Sum+1; UNTIL TRUE END_REPEAT;')
        e.step();self.assertEqual(e.memory.read('Sum'),1)

    def test_while_and_repeat_exit(self):
        for loop in ('WHILE TRUE DO Sum:=Sum+1; EXIT; END_WHILE;','REPEAT Sum:=Sum+1; EXIT; UNTIL FALSE END_REPEAT;'):
            e=self.engine('Sum:=0;'+loop);e.step();self.assertEqual(e.memory.read('Sum'),1)

    def test_empty_infinite_loops_hit_budget_and_rollback(self):
        for text in ('State:=7; WHILE TRUE DO END_WHILE;','State:=7; REPEAT UNTIL FALSE END_REPEAT;'):
            e=self.engine(text);e.instruction_limit=30
            with self.assertRaisesRegex(ModelError,'budget'):e.step()
            self.assertEqual(e.memory.read('State'),0);self.assertEqual(e.scan_count,0)

    def test_exit_outside_loop_is_blocked(self):self.assertTrue(self.engine('IF TRUE THEN EXIT; END_IF;').blockers)

    def test_case_single_list_range_else_and_no_fallthrough(self):
        e=self.engine('CASE Selector OF 1,2: State:=10; 3..5: State:=20; 4: State:=99; ELSE State:=-1; END_CASE;')
        self.assertEqual(e.blockers,[])
        for selector,state in ((1,10),(4,20),(9,-1)):
            e.memory.write('Selector',selector);e.step();self.assertEqual(e.memory.read('State'),state)

    def test_case_without_match_retains_value(self):
        e=self.engine('CASE Selector OF 9: State:=4; END_CASE;');e.memory.write('State',8);e.step();self.assertEqual(e.memory.read('State'),8)

    def test_case_direct_real_and_lreal_exceptional_values_take_else(self):
        self.scalar_tags('REAL', Single=0)
        self.scalar_tags('LREAL', Double=0)
        engine = self.engine(
            'CASE Single OF -1.0..1.0: State := 10; ELSE State := 20; END_CASE; '
            'CASE Double OF -1.0L..1.0L: Sum := 30; END_CASE;'
        )
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual((engine.memory.read('State'), engine.memory.read('Sum')), (10, 30))
        for value in (float('nan'), float('inf'), float('-inf')):
            with self.subTest(value=value):
                engine.memory.values.update(single=value, double=value)
                engine.memory.write('Sum', 70)
                engine.step()
                self.assertEqual((engine.memory.read('State'), engine.memory.read('Sum')), (20, 70))

    def test_case_float_arithmetic_and_missing_selector_still_fault_atomically(self):
        self.scalar_tags('REAL', Reading=0)
        for expression, reading, error in (('Reading + 0.0', float('inf'), 'Nonfinite REAL'),
                                           ('Reading', None, 'Unknown.*Reading')):
            with self.subTest(expression=expression):
                engine = self.engine(f'State := 9; CASE {expression} OF 1.0: Sum := 10; ELSE Sum := 42; END_CASE;')
                self.assertEqual(engine.blockers, [])
                engine.memory.values['reading'] = reading
                engine.memory.write('State', 5)
                with self.assertRaisesRegex(ModelError, error):
                    engine.step()
                self.assertEqual(engine.memory.read('State'), 5)
                self.assertEqual(engine.scan_count, 0)

    def test_case_rejects_bool_dynamic_and_descending_selectors(self):
        for text in ('CASE TRUE OF 1: State:=1; END_CASE;','CASE Selector OF Step: State:=1; END_CASE;','CASE Selector OF 5..1: State:=1; END_CASE;'):
            with self.subTest(text=text):self.assertTrue(self.engine(text).blockers)

    def test_st_precedence_relations_before_and_and_equality(self):
        e=self.engine('Done := 1<2 AND 3=3 OR FALSE; State:=2**3**2; Truth:=NOT FALSE AND TRUE;');e.step()
        self.assertTrue(e.memory.read('Done'));self.assertTrue(e.memory.read('Truth'));self.assertEqual(e.memory.read('State'),64)

    def test_st_function_names_and_real_rounding(self):
        e=self.engine('State:=TRUNC(-3.9); Sum:=SQRT(9.0)+ABS(-2); Done:=ACOS(1.0)=0.0;');e.step()
        self.assertEqual(e.memory.read('State'),-3);self.assertEqual(e.memory.read('Sum'),5);self.assertTrue(e.memory.read('Done'))

    def test_numeric_integer_limits_and_negative_modulo(self):
        e=self.engine('State := -2147483648; Sum := -7 MOD 3;');e.step()
        self.assertEqual(e.memory.read('State'),-2147483648);self.assertEqual(e.memory.read('Sum'),-1)

    def test_narrow_integer_division_and_wide_assignment_use_their_profiles(self):
        e=self.engine('State:=7/2;');self.assertEqual(e.blockers,[]);e.step();self.assertEqual(e.memory.read('State'),3)
        t=self.root.find('./Controller/Tags/Tag[@Name="State"]');t.set('DataType','LINT');t.find('Data/DataValue').set('DataType','LINT')
        e=self.engine('State:=1;');self.assertEqual(e.blockers,[]);e.step();self.assertEqual(e.memory.read('State'),1)

    def test_bool_assignment_accepts_bool_or_0_1_only(self):
        for text in ('Done:=TRUE;','Done:=1;','Done:=FALSE;','Done:=0;'):
            self.assertEqual(self.engine(text).blockers,[])
        for text in ('Done:=2;','Done:=1.0;','Done:=Step;','State:=Enable;','IF 1 THEN State:=1; END_IF;'):
            with self.subTest(text=text):self.assertTrue(self.engine(text).blockers)

    def test_three_comment_forms_and_case_insensitivity(self):
        e=self.engine("// hello\nsTaTe:=4; (* ignored State:=99; *)\n/*ignored*/ sUm:=state+2;")
        e.step();self.assertEqual(e.memory.read('Sum'),6)

    def test_strings_literal_escapes_comparison_and_copy(self):
        e=self.engine("Message:='A$27B$$C$0A'; Shadow:=Message; Done:=Shadow='A$27B$$C$0A';")
        self.assertEqual(e.blockers,[]);e.step();self.assertEqual(e.memory.string('Message'),"A'B$C\n");self.assertTrue(e.memory.read('Done'))
        e.memory.write('Message.DATA[1]',90);self.assertEqual(e.memory.string('Shadow'),"A'B$C\n")

    def test_string_relations_use_saved_lengths_and_decisive_bytes(self):
        engine = self.engine(
            "Done := Message <> Shadow AND 'Z' < Message AND Message > 'Z' "
            "AND Message <> 'X' AND 'a' < '$FF';"
        )
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write_string('Message', 'Za')
        memory.write_string('Shadow', 'Zb')
        memory.values['shadow']['DATA'][0] = None
        engine.step()
        self.assertTrue(memory.read('Done'))

        memory.values['message']['DATA'][1] = None
        memory.write_string('Shadow', 'Z')
        engine.step()
        self.assertTrue(memory.read('Done'))

    def test_string_conditions_share_wide_integer_and_floating_profiles(self):
        for dtype, number, numeric_condition in (
            ('LINT', 9007199254740993, 'Reading > 9007199254740992L'),
            ('LINT', 16777217, 'Reading + 0.0 = 16777216.0'),
            ('LREAL', 16777217, 'Reading > 16777216.0L'),
        ):
            with self.subTest(numeric_condition=numeric_condition):
                self.root = E.parse(Path(__file__).resolve().parents[1] / 'samples/TextLab.L5X').getroot()
                self.scalar_tags(dtype, Reading=number)
                engine = self.engine(
                    f"IF {numeric_condition} AND Message <> Shadow THEN State := 42; END_IF; "
                    f"Done := 'Z' < Message AND ({numeric_condition});"
                )
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write_string('Message', 'Za')
                memory.write_string('Shadow', 'Z')
                memory.values['message']['DATA'][1] = None
                engine.step()
                self.assertEqual(memory.read('State'), 42)
                self.assertTrue(memory.read('Done'))

    def test_wide_numeric_string_conditions_reject_category_mismatches(self):
        self.scalar_tags('LINT', WideValue=1)
        self.scalar_tags('LREAL', DoubleValue=1)
        for operand in ('WideValue', 'DoubleValue'):
            for text in (f'Done := Message = {operand};', f"State := 'X' + {operand};"):
                with self.subTest(text=text):
                    self.assertTrue(self.engine(text).blockers)

    def test_indeterminate_st_string_comparison_rolls_back_when_reached(self):
        engine = self.engine(
            "State := State + 1; IF Enable THEN Done := FALSE AND (Message = 'Za'); END_IF;"
        )
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('State', 0)
        memory.write('Enable', False)
        memory.write_string('Message', 'Za')
        memory.values['message']['DATA'][1] = None
        engine.step()
        memory.write('Enable', True)
        with self.assertRaisesRegex(ModelError, 'unknown active DATA'):
            engine.step()
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(memory.read('State'), 1)
        memory.write('Message.DATA[1]', ord('a'))
        engine.step()
        self.assertEqual(memory.read('State'), 2)
        self.assertFalse(memory.read('Done'))

    def test_comment_markers_inside_strings_are_data(self):
        e=self.engine("Message:='// (* /* '; ");e.step();self.assertEqual(e.memory.string('Message'),'// (* /* ')

    def test_same_type_string_assignment_copies_partial_record_independently(self):
        engine = self.engine("Shadow := Message; Message.DATA[0] := 88;")
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write_string('Message', 'abc')
        memory.write('Message.DATA[20]', 42)
        memory.values['message']['DATA'][1] = None
        engine.step()
        copied = memory.read('Shadow')
        self.assertEqual(copied['LEN'], 3)
        self.assertEqual(copied['DATA'][:3], [97, None, 99])
        self.assertEqual(copied['DATA'][20], 42)
        self.assertEqual(memory.read('Message.DATA[0]'), 88)

    def test_same_type_string_assignment_preserves_omitted_length(self):
        engine = self.engine('Shadow := Message;')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write_string('Message', 'abc')
        memory.values['message']['LEN'] = None
        engine.step()
        self.assertEqual(memory.read('Shadow'), memory.read('Message'))
        self.assertIsNone(memory.read('Shadow')['LEN'])
        memory.write('Message.LEN', 83)
        with self.assertRaisesRegex(ModelError, 'exceeds DATA capacity'):
            engine.step()
        self.assertEqual(engine.scan_count, 1)
        self.assertIsNone(memory.read('Shadow')['LEN'])

    def test_empty_string_and_nonretentive_string(self):
        e=self.engine("Prefix [:=] ''; Message:='';");self.assertEqual(e.memory.string('Prefix'),'');e.step();self.assertEqual(e.memory.string('Message'),'')

    def test_string_bounds_and_wrongly_typed_assignments_are_blocked(self):
        for text in ("Message:='"+'a'*83+"';",'Message:=1;','State:=Message;','Values:=1;'):
            with self.subTest(text=text):self.assertTrue(self.engine(text).blockers)

    def test_malformed_source_is_blocked(self):
        for text in ('IF Enable THEN State:=1;','WHILE Enable DO State:=1;','State:=;', 'State:=2#2;',
                     '(* unclosed','/* unclosed',"Message:='unclosed;", "Message:='line\nbreak';",'State:=__import__(os);'):
            with self.subTest(text=text):self.assertTrue(self.engine(text).blockers)

    def test_indirect_array_bounds_checked_at_runtime_after_loop_initialization(self):
        e=self.engine('FOR Index:=0 TO 4 DO Values[Index]:=Index; END_FOR;');self.assertEqual(e.blockers,[]);e.step()
        self.assertEqual(e.memory.read('Values'),[0,1,2,3,4])
        e=self.engine('State:=8; Values[Index]:=1;');self.assertEqual(e.blockers,[])
        with self.assertRaisesRegex(ModelError,'bounds'):e.step()
        self.assertEqual(e.memory.read('State'),0)

    def test_indirect_bits_validate_width_and_preserve_other_bits(self):
        e=self.engine('Packed:=16#80; FOR BitIndex:=0 TO 3 DO Packed.[BitIndex]:=1; END_FOR;');e.step();self.assertEqual(e.memory.read('Packed'),143)
        e=self.engine('Packed.[BitIndex]:=1;');self.assertEqual(e.blockers,[])
        with self.assertRaisesRegex(ModelError,'bit selection'):e.step()

    def test_unknown_initial_data_is_read_only_when_reached(self):
        array=self.root.find('./Controller/Tags/Tag[@Name="Values"]/Data/Array');array.remove(array[-1])
        e=self.engine('IF FALSE THEN State:=Values[4]; END_IF;');self.assertEqual(e.blockers,[]);e.step()
        e=self.engine('Sum:=99; State:=Values[4];');self.assertEqual(e.blockers,[])
        with self.assertRaisesRegex(ModelError,'Unknown'):e.step()
        self.assertEqual(e.memory.read('Sum'),0)

    def test_constant_assignment_is_blocked_even_unreached(self):
        self.root.find('./Controller/Tags/Tag[@Name="State"]').set('Constant','true')
        self.assertTrue(self.engine('IF FALSE THEN State:=1; END_IF;').blockers)

    def test_st_aoi_not_invoked_in_false_branch_retains_state_and_input(self):
        e=self.engine();e.step();e.memory.write('Enable',False);e.memory.write('Step',9);e.step()
        self.assertEqual(e.memory.read('AOITotal'),2);self.assertEqual(e.memory.read('Accumulator.Step'),2)
        self.assertEqual(e.memory.read('Accumulator.Count'),2)

    def test_rll_false_call_executes_st_aoi_false_routine(self):
        r=self.root.find('./Controller/Programs/Program/Routines/Routine[@Name="MainRoutine"]');r.clear();r.set('Name','MainRoutine');r.set('Type','RLL')
        rung=E.SubElement(E.SubElement(r,'RLLContent'),'Rung',Number='0',Type='N');E.SubElement(rung,'Text').text='AFI()LabSTAccumulator(Accumulator,Step,AOITotal);'
        e=self.engine();self.assertEqual(e.blockers,[]);e.step();self.assertEqual(e.memory.read('AOITotal'),-1)

    def test_st_aoi_hidden_defaults_remain_unknown_without_prescan(self):
        self.root.find('./Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition').set('ExecutePrescan','false')
        e=self.engine();self.assertEqual(e.blockers,[])
        with self.assertRaisesRegex(ModelError,'Unknown'):e.step()
        self.assertEqual(e.memory.read('ScanTotal'),0)

    def nested_aoi_array_loop(self, limit, body='Total := Total + 1;'):
        controller = self.root.find('Controller')
        record = E.SubElement(controller.find('DataTypes'), 'DataType', Name='WorkRow')
        members = E.SubElement(record, 'Members')
        for name in ('Cursor', 'Limit'):
            E.SubElement(members, 'Member', Name=name, DataType='DINT', Dimension='0')
        tags = controller.find('Tags')
        rows = E.SubElement(tags, 'Tag', Name='Rows', TagType='Base', DataType='WorkRow', Dimensions='2')
        data = E.SubElement(rows, 'Data', Format='Decorated')
        array = E.SubElement(data, 'Array', DataType='WorkRow', Dimensions='2')
        for index, limit_value in enumerate((4, 5)):
            elem = E.SubElement(array, 'Element', Index=f'[{index}]')
            fields = E.SubElement(elem, 'Structure', DataType='WorkRow')
            E.SubElement(fields, 'DataValueMember', Name='Cursor', DataType='DINT', Value='0')
            E.SubElement(fields, 'DataValueMember', Name='Limit', DataType='DINT', Value=str(limit_value))

        definitions = controller.find('AddOnInstructionDefinitions')
        inner = definitions[0]
        parameters = inner.find('Parameters')
        E.SubElement(parameters, 'Parameter', Name='Work', DataType='WorkRow', Dimensions='2',
                     Usage='InOut', Required='true', Visible='true')
        logic = inner.find('./Routines/Routine[@Name="Logic"]/STContent')
        logic.clear()
        for number, code in enumerate((
            'Total := 0;',
            f'FOR Work[Step].Cursor := 0 TO {limit} DO',
            body,
            'END_FOR;',
        )):
            E.SubElement(logic, 'Line', Number=str(number)).text = code

        outer = copy.deepcopy(inner)
        outer.attrib.update(Name='LabArrayWrapper', ExecutePrescan='false', ExecuteEnableInFalse='false')
        outer.find('LocalTags').clear()
        E.SubElement(outer.find('LocalTags'), 'LocalTag', Name='Core', DataType='LabSTAccumulator')
        outer.find('Routines').clear()
        routine = E.SubElement(outer.find('Routines'), 'Routine', Name='Logic', Type='ST')
        content = E.SubElement(routine, 'STContent')
        E.SubElement(content, 'Line', Number='0').text = 'LabSTAccumulator(Core,Step,Total,Work);'
        definitions.append(outer)
        wrapper = copy.deepcopy(tags.find("Tag[@Name='Accumulator']"))
        wrapper.attrib.update(Name='Wrapper', DataType='LabArrayWrapper')
        saved = wrapper.find('Data/Structure')
        core = copy.deepcopy(saved)
        core.tag = 'StructureMember'
        core.set('Name', 'Core')
        saved.set('DataType', 'LabArrayWrapper')
        saved.append(core)
        tags.append(wrapper)

        routines = controller.find('./Programs/Program/Routines')
        program_main = routines.find('Routine[@Name="MainRoutine"]')
        program_main.set('Name', 'TextMain')
        self.text('LabArrayWrapper(Wrapper,Selector,AOITotal,Rows);', 'TextMain')
        main = E.SubElement(routines, 'Routine', Name='MainRoutine', Type='RLL')
        content = E.SubElement(main, 'RLLContent')
        for number, code in enumerate(('JSR(TextMain,0);', 'MOV(AOITotal,State);')):
            rung = E.SubElement(content, 'Rung', Number=str(number), Type='N')
            E.SubElement(rung, 'Text').text = code
        controller.find('./Tasks/Task').attrib.update(Type='PERIODIC', Rate='10')
        self.root.find('./Controller/Tags/Tag[@Name="Selector"]/Data/DataValue').set('Value', '1')

    def test_indexed_for_counter_in_nested_st_aoi_commits_through_periodic_ladder(self):
        self.nested_aoi_array_loop(limit='Work[Step].Limit')
        engine = self.engine()
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('Rows'), [{'Cursor': 0, 'Limit': 4}, {'Cursor': 6, 'Limit': 5}])
        self.assertEqual(engine.memory.read('State'), 6)
        engine.memory.write('Selector', 0)
        engine.step(10)
        self.assertEqual(engine.memory.read('Rows[0].Cursor'), 5)
        self.assertTrue(any(entry.get('context') == 'Wrapper.Core' for entry in engine.trace))

    def test_indexed_for_counter_in_nested_st_aoi_rolls_back_on_live_overlap_or_bounds(self):
        self.nested_aoi_array_loop(limit='Work[0].Cursor')
        engine = self.engine()
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Rows[0].Cursor', 2)
        engine.step(10)
        self.assertEqual(engine.memory.read('State'), 3)
        for selector, message in ((0, 'FOR bounds/step cannot depend on its counter'),
                                  (2, 'Array index outside bounds')):
            with self.subTest(selector=selector):
                engine.memory.write('Selector', selector)
                before = copy.deepcopy(engine.memory.values)
                with self.assertRaisesRegex(ModelError, message):
                    engine.step(10)
                self.assertEqual(engine.memory.values, before)
                self.assertEqual(engine.scan_count, 1)

    def test_nested_st_aoi_for_protects_indirect_limit_selector(self):
        self.nested_aoi_array_loop(limit='Work[Step].Limit', body='Step := 0;')
        self.assertIn('FOR body cannot modify tags used by its bounds/step', str(self.engine().blockers))

    def test_nested_st_aoi_for_writes_a_different_member_of_the_indexed_record(self):
        self.nested_aoi_array_loop(
            limit='Work[Step].Limit',
            body='Work[Step].Result := Work[Step].Cursor * 2; Total := Work[Step].Result;',
        )
        controller = self.root.find('Controller')
        E.SubElement(controller.find('./DataTypes/DataType/Members'), 'Member',
                     Name='Result', DataType='DINT', Dimension='0')
        for row in controller.findall('./Tags/Tag[@Name="Rows"]/Data/Array/Element/Structure'):
            E.SubElement(row, 'DataValueMember', Name='Result', DataType='DINT', Value='99')
        engine = self.engine()
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('State'), 10)
        self.assertEqual(engine.memory.read('Rows[0].Result'), 99)
        self.assertEqual(engine.memory.read('Rows[1].Result'), 10)
        self.assertEqual(engine.memory.read('Rows[1].Limit'), 5)

    def test_nested_st_aoi_for_blocks_an_indexed_write_to_a_fixed_limit_member(self):
        self.nested_aoi_array_loop(limit='Work[1].Limit', body='Work[Step].Limit := 0;')
        self.assertIn('FOR body cannot modify tags used by its bounds/step', str(self.engine().blockers))

    def test_trace_preserves_st_line_and_instance_context(self):
        e=self.engine();e.step();st=[t for t in e.trace if t.get('language')=='ST']
        self.assertTrue(any(t['routine']=='MainProgram/MainRoutine' and t['statement']=='for' for t in st))
        self.assertTrue(any(t['routine']=='AOI:LabSTAccumulator/Logic' and t['context']=='Accumulator' for t in st))

    def test_native_xml_line_wrappers_preserve_trace_and_call_numbers(self):
        for line in self.root.findall('.//STContent/Line'):line.text='\n'+(line.text or '')+'\n'
        e=self.engine();self.assertEqual(e.blockers,[]);e.step()
        main=e.project.routines['mainprogram/mainroutine']
        self.assertEqual(main.lines[5]['text'],'    Values[Index] := Index * 3;')
        self.assertTrue(any(r['number']=='37' and r['nodes'][0].name=='JSR' for r in main.rungs))
        self.assertTrue(any(t['routine']==main.key and t['number']=='1' and t.get('detail')=='ScanTotal = 1' for t in e.trace))
        self.assertTrue(any(t['routine']=='AOI:LabSTAccumulator/Logic' and t['number']=='0' and t['context']=='Accumulator' for t in e.trace))

    def test_embedded_multiline_content_in_numbered_line_blocks(self):
        self.text('State:=1;')
        self.root.find('.//Programs/Program/Routines/Routine/STContent/Line').text='State:=1;\nState:=2;'
        self.assertTrue(self.engine().blockers)

    def test_application_exports_st_source_and_traces(self):
        app=Application(self.tmp.name);state=app.command('demo',{'sample':'TextLab'});self.assertEqual(state['blockers'],[])
        routine=next(r for r in state['routines'] if r['key']=='MainProgram/MainRoutine')
        self.assertEqual(routine['kind'],'ST');self.assertEqual(routine['lines'][0]['number'],'0')
        self.assertIn('Text Lab',routine['lines'][0]['text'])
        state=app.command('step',{'count':3});self.assertEqual(state['scan'],3)
        self.assertTrue(any(t.get('language')=='ST' for t in state['trace']))
        self.assertTrue(app.command('report',{})['structured_text']['constructs']['for'])

    def test_nonsequential_st_lines_and_missing_source_block(self):
        r=self.root.find('./Controller/Programs/Program/Routines/Routine[@Name="MainRoutine"]')
        r.find('STContent/Line').set('Number','9');self.assertTrue(self.engine().blockers)
        r.remove(r.find('STContent'));self.assertTrue(self.engine().blockers)

    def test_st_sbr_must_be_first_statement_and_main_ret_blocks(self):
        self.text('State:=1; SBR(AdjustInput); RET(AdjustOutput);','TextAdjust')
        self.assertTrue(self.engine().blockers)
        self.assertTrue(self.engine('RET();').blockers)

    def test_arithmetic_fault_restores_prior_st_aoi_and_call_writes(self):
        e=self.engine('LabSTAccumulator(Accumulator,Step,AOITotal); JSR(LadderScale,1,Step,Scaled); State:=1.0/0.0;')
        before=copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError,'zero'):e.step()
        self.assertEqual(e.memory.values,before);self.assertEqual(e.calls.stack,[]);self.assertEqual(e.time_ms,0)


if __name__=='__main__':unittest.main()
