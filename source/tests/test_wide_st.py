"""Wide ST exact values, declared types and transactional execution boundaries."""
import copy
import unittest
from pathlib import Path
from xml.etree import ElementTree as E

import test_integer_math as fixtures
from logixlab.model import ModelError,Project
from logixlab.runtime import Engine


class WideStructuredTests(unittest.TestCase):
    setUp=fixtures.IntegerMathTests.setUp

    def engine(self,source, dtype='LINT', a=7,b=3,dest=0,*,types=None,processor='1756-L85E',revision='35',mutate=None):
        root=E.parse(Path(__file__).resolve().parents[1]/'samples/ConveyorDemo.L5X').getroot();c=root.find('Controller')
        c.set('ProcessorType',processor);c.set('MajorRev',revision)
        for name,value,kind in zip(('WideA','WideB','WideDest','Result'),(a,b,dest,0),(*(types or (dtype,)*3),'BOOL')):
            tag=E.SubElement(c.find('Tags'),'Tag',Name=name,TagType='Base',DataType=kind)
            E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType=kind,Value=str(value))
        routine=c.find('./Programs/Program/Routines/Routine');routine.remove(routine.find('RLLContent'));routine.set('Type','ST')
        content=E.SubElement(routine,'STContent')
        for i,line in enumerate(source.split('\n')):E.SubElement(content,'Line',Number=str(i)).text=line
        if mutate:mutate(root)
        path=Path(self.tmp.name)/'wide-st.L5X';E.ElementTree(root).write(path,encoding='utf-8',xml_declaration=True)
        return Engine(Project(path))

    def checked(self,*args,**kwargs):
        e=self.engine(*args,**kwargs);self.assertEqual(e.blockers,[]);return e

    def test_basic_arithmetic_all_declared_wide_types(self):
        for dtype in ('LINT','USINT','UINT','UDINT','ULINT'):
            for operator,a,b,expected in (('+',200,3,203),('-',200,3,197),('*',40,6,240),('/',7,2,3),('MOD',7,3,1)):
                with self.subTest(dtype=dtype,operator=operator):
                    e=self.checked(f'WideDest:=WideA {operator} WideB;',dtype,a,b);e.step();self.assertEqual(e.memory.read('WideDest'),expected)

    def test_large_values_are_exact_above_float_and_browser_integer_ranges(self):
        for dtype in ('LINT','ULINT'):
            e=self.checked('WideDest:=WideA+WideB;',dtype,9007199254740993,2);e.step()
            self.assertEqual(e.memory.read('WideDest'),9007199254740995)
            self.assertEqual(next(row['value'] for row in e.memory.leaves() if row['name']=='WideDest'),'9007199254740995')
        e=self.checked('WideDest:=WideA+WideB;','ULINT',18446744073709551614,1);e.step()
        self.assertEqual(e.memory.read('WideDest'),18446744073709551615)

    def test_signed_quotients_and_remainders_do_not_use_float_rounding(self):
        for a,b,quotient,remainder in ((-7,3,-2,-1),(7,-3,-2,1),(-7,-3,2,-1),(-9223372036854775808,3,-3074457345618258602,-2)):
            for operator,expected in (('/',quotient),('MOD',remainder)):
                e=self.checked(f'WideDest:=WideA {operator} WideB;',a=a,b=b);e.step();self.assertEqual(e.memory.read('WideDest'),expected)
        e=self.checked('WideDest:=WideA/WideB;','ULINT',18446744073709551615,3);e.step()
        self.assertEqual(e.memory.read('WideDest'),6148914691236517205)

    def test_exact_relations_do_not_collapse_adjacent_large_values(self):
        for dtype in ('LINT','ULINT'):
            for operator,expected in (('=',False),('<>',True),('<',True),('<=',True),('>',False),('>=',False)):
                e=self.checked(f'Result:=WideA {operator} WideB;',dtype,9007199254740992,9007199254740993);e.step()
                self.assertEqual(e.memory.read('Result'),expected)

    def test_literal_assignment_uses_the_declared_destination_context(self):
        for dtype in ('LINT','USINT','UINT','UDINT','ULINT'):
            e=self.checked('WideDest:=1+2*3;',dtype);e.step();self.assertEqual(e.memory.read('WideDest'),7)
        e=self.checked('WideDest:=-2147483648;');e.step();self.assertEqual(e.memory.read('WideDest'),-2147483648)

    def test_signed_negate_absolute_and_unary_plus(self):
        for expr,expected in (('-WideA',9),('ABS(WideA)',9),('+WideA',-9)):
            e=self.checked('WideDest:='+expr+';',a=-9);e.step();self.assertEqual(e.memory.read('WideDest'),expected)

    def test_bitwise_not_and_binary_operators_use_declared_width(self):
        for dtype,bits in (('LINT',64),('USINT',8),('UINT',16),('UDINT',32),('ULINT',64)):
            e=self.checked('WideDest:=NOT WideA;',dtype,0);e.step()
            self.assertEqual(e.memory.read('WideDest'),-1 if dtype=='LINT' else (1<<bits)-1)
            for operator,expected in (('AND',0),('OR',15),('XOR',15)):
                e=self.checked(f'WideDest:=WideA {operator} WideB;',dtype,10,5);e.step();self.assertEqual(e.memory.read('WideDest'),expected)
        e=self.checked('WideDest:=WideA XOR 1;',a=-9223372036854775808);e.step()
        self.assertEqual(e.memory.read('WideDest'),-9223372036854775807)

    def test_binary_bitwise_operations_zero_extend_mixed_width_tags(self):
        high = 1 << 60
        for operator, left, right, expected in (
                ('OR', high, -1, high | 255),
                ('XOR', high | 170, -1, high | 85),
                ('AND', high | 170, -1, 170)):
            with self.subTest(operator=operator):
                engine = self.checked(
                    f'WideDest := WideA {operator} WideB; '
                    f'Result := ((WideA {operator} WideB) = WideDest) AND (WideA + WideB < WideA);',
                    types=('LINT', 'SINT', 'LINT'), a=left, b=right,
                )
                engine.step()
                self.assertEqual(engine.memory.read('WideDest'), expected)
                self.assertTrue(engine.memory.read('Result'))

        engine = self.checked('WideDest := (WideA OR WideB) XOR WideB;',
                              types=('ULINT', 'UDINT', 'ULINT'), a=1 << 63, b=(1 << 32) - 1)
        engine.step()
        self.assertEqual(engine.memory.read('WideDest'), 1 << 63)

    def test_mixed_width_bitwise_keeps_unknown_operands_lazy_until_reached(self):
        engine = self.checked('IF StartPB THEN WideDest := WideA OR WideB; END_IF;',
                              types=('LINT', 'DINT', 'LINT'), a=1 << 40, dest=9)
        memory = engine.memory
        memory.values['wideb'] = None
        engine.step()
        self.assertEqual(memory.read('WideDest'), 9)
        memory.write('StartPB', True)
        with self.assertRaisesRegex(ModelError, 'Unknown'):
            engine.step()
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(memory.read('WideDest'), 9)
        memory.write('WideB', -1)
        engine.step()
        self.assertEqual(memory.read('WideDest'), (1 << 40) | ((1 << 32) - 1))

    def test_bool_logic_and_wide_relations_can_control_if_and_assign_bool(self):
        e=self.checked('Result:=(WideA+1=WideB) AND StartPB; IF NOT Result OR (WideA<WideB) THEN WideDest:=WideA+WideB; END_IF;',a=8,b=9)
        e.step();self.assertFalse(e.memory.read('Result'));self.assertEqual(e.memory.read('WideDest'),17)
        e.memory.write('StartPB',True);e.step();self.assertTrue(e.memory.read('Result'))

    def test_precedence_and_parentheses_follow_existing_st_grammar(self):
        for expr,expected in (('WideA+WideB*2',13),('(WideA+WideB)*2',20),('NOT WideA AND WideB',0)):
            e=self.checked('WideDest:='+expr+';',a=7,b=3);e.step();self.assertEqual(e.memory.read('WideDest'),expected)

    def test_while_and_repeat_use_wide_conditions_and_share_the_budget(self):
        e=self.checked('WideDest:=0; WHILE WideDest<WideB DO WideDest:=WideDest+1; END_WHILE; REPEAT WideDest:=WideDest-1; UNTIL WideDest=0 END_REPEAT;',b=3)
        e.step();self.assertEqual(e.memory.read('WideDest'),0)
        e=self.checked('WHILE WideA>0 DO WideDest:=WideDest+1; END_WHILE;');e.instruction_limit=20
        before=copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError,'budget'):e.step()
        self.assertEqual(e.memory.values,before)

    def test_skipped_branch_does_not_evaluate_division_by_zero(self):
        e=self.checked('IF StartPB THEN WideDest:=WideA/WideB; END_IF;',b=0,dest=13);e.step()
        self.assertEqual(e.memory.read('WideDest'),13)
        e.memory.write('StartPB',True);before=copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError,'divide by zero'):e.step()
        self.assertEqual(e.memory.values,before)

    def test_overflow_underflow_and_intermediate_overflow_roll_back_the_whole_advance(self):
        cases=(('LINT','WideA+WideB',9223372036854775807,1),('ULINT','WideA+WideB',18446744073709551615,1),
               ('USINT','WideA-WideB',0,1),('LINT','WideA/WideB',-9223372036854775808,-1),
               ('LINT','ABS(WideA)',-9223372036854775808,1),('LINT','(WideA+WideB)-WideB',9223372036854775807,1))
        for dtype,expr,a,b in cases:
            e=self.checked('SpeedCommand:=99; WideDest:='+expr+';',dtype,a,b,13);before=copy.deepcopy(e.memory.values);schedule=e.scheduler_description()
            with self.assertRaisesRegex(ModelError,'overflow'):e.step()
            self.assertEqual(e.memory.values,before);self.assertEqual(e.scheduler_description(),schedule);self.assertEqual((e.scan_count,e.time_ms),(0,0))

    def test_reached_unknown_sources_fault_but_unknown_destinations_can_be_established(self):
        e=self.checked('WideDest:=WideA+WideB;');e.memory.values['widedest']=None;e.step();self.assertEqual(e.memory.read('WideDest'),10)
        e.memory.values['widea']=None;before=copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError,'Unknown'):e.step()
        self.assertEqual(e.memory.values,before)

    def test_range_preserving_mixed_types_keep_exact_values_and_compose_conditions(self):
        engine = self.checked(
            'IF WideA > WideB AND StartPB THEN WideDest := WideA + WideB - 1L; END_IF; '
            'Result := (WideA > WideB) AND (WideB < 0);',
            types=('LINT', 'DINT', 'LINT'), a=9007199254740993, b=-2,
        )
        engine.memory.write('StartPB', True)
        engine.step()
        self.assertEqual(engine.memory.read('WideDest'), 9007199254740990)
        self.assertTrue(engine.memory.read('Result'))

        engine = self.checked('WideDest := WideA + WideB;', types=('ULINT', 'UDINT', 'ULINT'),
                              a=(1 << 64) - 4, b=3)
        engine.step()
        self.assertEqual(engine.memory.read('WideDest'), (1 << 64) - 1)
        engine.memory.write('WideB', 4)
        with self.assertRaisesRegex(ModelError, 'ULINT overflow'):
            engine.step()
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('WideDest'), (1 << 64) - 1)

    def test_integer_assignment_checks_result_in_destination_range(self):
        engine = self.checked('IF StartPB THEN WideDest := WideA + WideB; END_IF;',
                              types=('LINT', 'DINT', 'SINT'), a=120, b=7, dest=11)
        engine.memory.write('WideB', 8)
        engine.step()
        self.assertEqual(engine.memory.read('WideDest'), 11)
        engine.memory.write('StartPB', True)
        with self.assertRaisesRegex(ModelError, 'SINT overflow'):
            engine.step()
        self.assertEqual(engine.memory.read('WideDest'), 11)
        self.assertEqual(engine.scan_count, 1)
        engine.memory.write('WideB', 7)
        engine.step()
        self.assertEqual(engine.memory.read('WideDest'), 127)

        engine = self.checked('WideDest := WideA;', types=('LINT', 'LINT', 'ULINT'), a=-1, dest=9)
        with self.assertRaisesRegex(ModelError, 'ULINT overflow'):
            engine.step()
        self.assertEqual(engine.memory.read('WideDest'), 9)

    def test_wide_destination_keeps_the_expression_calculation_width(self):
        engine = self.checked('WideDest := WideA + WideB;', types=('DINT', 'DINT', 'LINT'),
                              a=2147483647, b=0)
        engine.step()
        self.assertEqual(engine.memory.read('WideDest'), 2147483647)
        engine.memory.write('WideB', 1)
        with self.assertRaisesRegex(ModelError, 'DINT overflow'):
            engine.step()
        self.assertEqual(engine.memory.read('WideDest'), 2147483647)

        engine = self.checked('WideDest := NOT WideA;', types=('USINT', 'USINT', 'LINT'), a=0)
        engine.step()
        self.assertEqual(engine.memory.read('WideDest'), 255)

    def test_mixed_type_range_and_width_guards_apply_in_unreached_branches(self):
        types = ('LINT', 'ULINT', 'LINT')
        self.assertTrue(self.engine('IF FALSE THEN WideDest:=WideA+WideB; END_IF;',types=types).blockers)
        for expr in ('WideA OR (NOT WideB)', 'WideA + (WideB + 1)', 'WideA + WideB + 1UL'):
            engine = self.engine(f'IF FALSE THEN WideDest := {expr}; END_IF;', types=('LINT', 'DINT', 'LINT'))
            self.assertTrue(engine.blockers, expr)
        for source in ('WideDest:=TRUE;','WideDest:=WideA+StartPB;', 'Result:=WideA;'):
            self.assertTrue(self.engine(source).blockers,source)

    def test_malformed_and_untyped_out_of_dint_immediates_remain_unqualified(self):
        for expr in ('2147483648','9007199254740993','1LU','WideA+2147483648'):
            self.assertTrue(self.engine('WideDest:='+expr+';').blockers,expr)
        for expr in ('-1','WideA+(-1)'):
            self.assertTrue(self.engine('WideDest:='+expr+';',dtype='ULINT').blockers,expr)

    def test_power_accepts_exact_homogeneous_integer_operands(self):
        for dtype, base, exponent, expected in (
            ('USINT', 2, 7, 128),
            ('UINT', 2, 15, 32768),
            ('UDINT', 2, 31, 2147483648),
            ('LINT', -2, 63, -(1 << 63)),
            ('ULINT', 3, 40, 12157665459056928801),
            ('LINT', 0, 0, 1),
        ):
            with self.subTest(dtype=dtype, base=base, exponent=exponent):
                e = self.checked('WideDest:=WideA**WideB; Result:=WideA**WideB=WideDest;', dtype, base, exponent)
                e.step()
                self.assertEqual(e.memory.read('WideDest'), expected)
                self.assertIs(e.memory.read('Result'), True)
        e = self.checked('WideDest:=2L**3L**2L;')
        e.step()
        self.assertEqual(e.memory.read('WideDest'), 64)
        e = self.checked('WideDest:=2L**(3L**2L);')
        e.step()
        self.assertEqual(e.memory.read('WideDest'), 512)

    def test_power_range_and_overflow_faults_only_on_reached_expression(self):
        for exponent, message in ((-1, 'exponent must be in 0..63'),
                                  (64, 'exponent must be in 0..63'),
                                  (63, 'LINT overflow')):
            with self.subTest(exponent=exponent):
                e = self.checked('WideDest:=7; IF StartPB THEN WideDest:=WideA**WideB; END_IF;',
                                 a=2, b=exponent, dest=99)
                e.memory.write('StartPB', False)
                e.step()
                self.assertEqual(e.memory.read('WideDest'), 7)
                e.memory.write('StartPB', True)
                e.memory.write('WideDest', 42)
                before = copy.deepcopy(e.memory.values)
                with self.assertRaisesRegex(ModelError, message):
                    e.step()
                self.assertEqual(e.memory.values, before)

    def test_power_requires_matching_types_and_integer_operands(self):
        for source in ('WideDest:=WideA**2UL;', 'WideDest:=WideA**StartPB;'):
            self.assertTrue(self.engine(source).blockers, source)

    def test_square_root_accepts_all_wide_types_and_signed_magnitudes(self):
        for dtype, operand, expected in (
            ('USINT', 255, 16),
            ('UINT', 65535, 256),
            ('UDINT', 4294967295, 65536),
            ('LINT', -(1 << 63), 3037000500),
            ('ULINT', (1 << 64) - 1, 4294967296),
        ):
            with self.subTest(dtype=dtype):
                e = self.checked('WideDest:=SQRT(WideA); Result:=SQR(WideA)=WideDest;', dtype, operand)
                e.step()
                self.assertEqual(e.memory.read('WideDest'), expected)
                self.assertIs(e.memory.read('Result'), True)

    def test_square_root_resolves_adjacent_rounding_threshold_values_exactly(self):
        e = self.checked('WideDest:=SQRT(16000000004000000000UL+WideB);', 'ULINT', b=0)
        for offset, expected in ((0, 4000000000), (1, 4000000001)):
            e.memory.write('WideB', offset)
            e.step()
            self.assertEqual(e.memory.read('WideDest'), expected)

    def test_square_root_checks_intermediate_overflow_and_rolls_back_only_when_reached(self):
        e = self.checked('WideDest:=7; IF StartPB THEN WideDest:=SQR(WideA+WideB); END_IF;',
                         'ULINT', a=(1 << 64) - 1, b=1)
        e.memory.write('StartPB', False)
        e.step()
        self.assertEqual(e.memory.read('WideDest'), 7)
        e.memory.write('StartPB', True)
        e.memory.write('WideDest', 42)
        before = copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError, 'ULINT overflow'):
            e.step()
        self.assertEqual(e.memory.values, before)

    def test_trunc_preserves_wide_integer_values_in_assignments_and_case(self):
        for dtype, value, expected in (
                ('LINT', '-9223372036854775808L', -(1 << 63)),
                ('ULINT', '18446744073709551615UL', (1 << 64) - 1)):
            with self.subTest(dtype=dtype):
                engine = self.checked(
                    f'WideDest := TRUNC(WideA); '
                    f'CASE TRUNC({value}) OF {value}: Result := TRUE; '
                    'ELSE Result := FALSE; END_CASE;',
                    dtype, a=expected,
                )
                engine.step()
                self.assertEqual(engine.memory.read('WideDest'), expected)
                self.assertTrue(engine.memory.read('Result'))

    def test_trunc_checks_required_integer_operands_and_destination_range(self):
        engine = self.checked('IF StartPB THEN WideDest := TRUNC(WideA); END_IF;',
                              types=('ULINT', 'ULINT', 'DINT'), a=1 << 63, dest=99)
        engine.memory.write('StartPB', False)
        engine.step()
        engine.memory.write('StartPB', True)
        with self.assertRaisesRegex(ModelError, 'DINT overflow'):
            engine.step()
        self.assertEqual(engine.memory.read('WideDest'), 99)
        self.assertEqual(engine.scan_count, 1)

        engine.memory.values['widea'] = None
        with self.assertRaisesRegex(ModelError, 'Unknown.*WideA'):
            engine.step()
        self.assertEqual(engine.memory.read('WideDest'), 99)
        self.assertEqual(engine.scan_count, 1)
        engine.memory.write('WideA', 7)
        engine.step()
        self.assertEqual(engine.memory.read('WideDest'), 7)

    def test_invalid_function_operands_and_numeric_bool_comparisons_are_rejected(self):
        for source in ('WideDest:=SQRT(StartPB);','WideDest:=TRUNC(StartPB);','Result:=WideA=StartPB;'):
            self.assertTrue(self.engine(source).blockers,source)

    def test_wide_expression_can_read_a_sample_selected_by_wide_index(self):
        def add_samples(root):
            tags = root.find('./Controller/Tags')
            tag = E.SubElement(tags, 'Tag', Name='WideSamples', DataType='LINT', Dimensions='2')
            data = E.SubElement(tag, 'Data', Format='Decorated')
            array = E.SubElement(data, 'Array', DataType='LINT', Dimensions='2')
            E.SubElement(array, 'Element', Index='[0]', Value='7')
            E.SubElement(array, 'Element', Index='[1]', Value='19')

        engine = self.checked('WideDest:=WideSamples[WideA-1];', a=2, mutate=add_samples)
        engine.step()
        self.assertEqual(engine.memory.read('WideDest'), 19)

    def test_other_controller_and_firmware_profiles_are_rejected(self):
        for kwargs in (dict(processor='1756-L75'),dict(revision='34'),dict(processor='5069-L340ERM')):
            self.assertTrue(self.engine('WideDest:=WideA+1;',**kwargs).blockers)
            self.assertTrue(self.engine('WideDest:=WideA;', types=('DINT', 'DINT', 'LINT'), **kwargs).blockers)

    def test_aliases_and_program_local_wide_tags_preserve_exact_types(self):
        def tags(root):
            E.SubElement(root.find('./Controller/Tags'),'Tag',Name='AliasA',TagType='Alias',DataType='LINT',AliasFor='WideA')
            tag=E.SubElement(root.find('./Controller/Programs/Program/Tags'),'Tag',Name='LocalWide',TagType='Base',DataType='LINT')
            E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType='LINT',Value='0')
        e=self.checked('LocalWide:=AliasA+WideB; WideDest:=LocalWide;',a=9007199254740993,b=2,mutate=tags);e.step()
        self.assertEqual(e.memory.read('WideDest'),9007199254740995)

    def test_aoi_st_input_output_and_inout_bindings_use_exact_wide_values(self):
        def aoi(root):
            sample=E.parse(Path(__file__).resolve().parents[1]/'samples/AOILab.L5X').getroot()
            definition=copy.deepcopy(sample.find('./Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition'))
            for node in definition.iter():
                if node.get('DataType')=='DINT':node.set('DataType','LINT')
            logic=definition.find('./Routines/Routine[@Name="Logic"]');logic.remove(logic.find('RLLContent'));logic.set('Type','ST')
            E.SubElement(E.SubElement(logic,'STContent'),'Line',Number='0').text='Count:=Count+Step; Total:=Count; Shared:=Shared+Step; EnableOut:=Count<Limit;'
            root.find('./Controller/AddOnInstructionDefinitions').append(definition)
            tag=E.SubElement(root.find('./Controller/Tags'),'Tag',Name='Instance',TagType='Base',DataType='LabAccumulator')
            obj=E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'Structure',DataType='LabAccumulator')
            for name,dtype,value in (('EnableIn','BOOL',0),('EnableOut','BOOL',0),('Step','LINT',0),('Total','LINT',0),('Limit','LINT',100)):
                E.SubElement(obj,'DataValueMember',Name=name,DataType=dtype,Value=str(value))
        e=self.checked('LabAccumulator(Instance,WideB,WideDest,WideA);',a=9007199254740993,b=2,mutate=aoi);e.step();e.step()
        self.assertEqual(e.memory.read('WideDest'),4);self.assertEqual(e.memory.read('WideA'),9007199254740997)
        self.assertEqual(e.memory.frames['@AOI:instance']['shared'],('WideA',''))
        self.assertEqual(e.calls.stack,[]);self.assertIsNone(e._executing_task)

    def test_report_qualifies_profile_and_native_boundaries(self):
        row=self.checked('WideDest:=WideA+WideB;').report()['wide_st_execution']
        self.assertTrue(row['available']);self.assertTrue(row['mixed_numeric_types']);self.assertFalse(row['native_runtime_parity'])

    def test_eager_boolean_operands_do_not_hide_a_required_fault(self):
        e=self.checked('IF FALSE AND (WideA/WideB>0) THEN WideDest:=1; END_IF;',b=0)
        before=copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError,'divide by zero'):e.step()
        self.assertEqual(e.memory.values,before)

    def test_nonretentive_wide_assignment_prescan_resets_without_evaluating_source(self):
        e=self.checked('IF FALSE THEN WideDest [:=] WideA; END_IF;',dest=99)
        self.assertEqual(e.memory.read('WideDest'),0);e.memory.write('WideDest',42);e.step();self.assertEqual(e.memory.read('WideDest'),42)
        e.enter_run();self.assertEqual(e.memory.read('WideDest'),0)

    def test_typed_jsr_sbr_ret_carries_exact_values_through_st(self):
        def sub(root):
            program=root.find('./Controller/Programs/Program')
            tag=E.SubElement(program.find('Tags'),'Tag',Name='LocalWide',TagType='Base',DataType='LINT')
            E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType='LINT',Value='0')
            routine=E.SubElement(program.find('Routines'),'Routine',Name='Sub',Type='ST')
            E.SubElement(E.SubElement(routine,'STContent'),'Line',Number='0').text='SBR(LocalWide); LocalWide:=LocalWide+1; RET(LocalWide);'
        e=self.checked('JSR(Sub,1,WideA,WideDest);',a=9007199254740993,mutate=sub);e.step()
        self.assertEqual(e.memory.read('WideDest'),9007199254740994);self.assertEqual(e.memory.read('WideA'),9007199254740993)
        self.assertEqual(e.calls.stack,[])

    def test_udt_selected_array_destination_retains_neighboring_guard(self):
        def member(root):
            c=root.find('Controller');members=E.SubElement(E.SubElement(c.find('DataTypes'),'DataType',Name='Packet',Family='NoFamily',Class='User'),'Members')
            E.SubElement(members,'Member',Name='Values',DataType='LINT',Dimension='2');E.SubElement(members,'Member',Name='Guard',DataType='LINT',Dimension='0')
            obj=E.SubElement(E.SubElement(E.SubElement(c.find('Tags'),'Tag',Name='Packet1',DataType='Packet',TagType='Base'),'Data',Format='Decorated'),'Structure',DataType='Packet')
            array=E.SubElement(obj,'ArrayMember',Name='Values',DataType='LINT',Dimensions='2')
            for i,value in enumerate((0,17)):E.SubElement(array,'Element',Index=f'[{i}]',Value=str(value))
            E.SubElement(obj,'DataValueMember',Name='Guard',DataType='LINT',Value='9223372036854775807')
        e=self.checked('Packet1.Values[SpeedCommand]:=WideA+WideB; WideDest:=Packet1.Values[0];',a=9007199254740993,b=2,mutate=member);e.step()
        self.assertEqual(e.memory.read('WideDest'),9007199254740995);self.assertEqual(e.memory.read('Packet1.Values'),[9007199254740995,17])
        self.assertEqual(e.memory.read('Packet1.Guard'),9223372036854775807)

    def test_bundled_integer_lab_compares_rll_st_and_recovers_after_late_st_fault(self):
        e=Engine(Project(Path(__file__).resolve().parents[1]/'samples/IntegerLab.L5X'));self.assertEqual(e.blockers,[])
        e.step();self.assertTrue(e.memory.read('StAllMatches'))
        for name in ('SignedSum','SignedQuotient','SignedRemainder','UnsignedSum','UnsignedComplement','ByteSum','WordSum','DwordSum'):
            self.assertEqual(e.memory.read('St'+name),e.memory.read(name),name)
        e.memory.write('StDelta',3);e.step();self.assertFalse(e.memory.read('StAllMatches'))
        e.memory.write('StDelta',2);e.memory.write('StDivisor',0);before=copy.deepcopy(e.memory.values);schedule=e.scheduler_description()
        with self.assertRaisesRegex(ModelError,'divide by zero'):e.step()
        self.assertEqual(e.memory.values,before);self.assertEqual(e.scheduler_description(),schedule)
        e.memory.write('StDivisor',3);e.step();self.assertTrue(e.memory.read('StAllMatches'))


if __name__=='__main__':unittest.main()
