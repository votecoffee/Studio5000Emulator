"""Numeric CASE selection across narrow, wide integer and floating selectors."""
import copy
import unittest
from pathlib import Path
from xml.etree import ElementTree as E

import test_structured as fixtures
from logixlab.model import ModelError,Project
from logixlab.runtime import Engine


class NumericCaseTests(unittest.TestCase):
    setUp=fixtures.StructuredTests.setUp
    text=fixtures.StructuredTests.text
    scalar_tags=fixtures.StructuredTests.scalar_tags

    def engine(self,source,value=0.0,dtype='REAL',mutate=None):
        tag=self.root.find('./Controller/Tags/Tag[@Name="Selector"]');tag.set('DataType',dtype)
        data=tag.find('Data/DataValue');data.set('DataType',dtype);data.set('Value',str(value))
        if mutate:mutate(self.root)
        return fixtures.StructuredTests.engine(self,source)

    def checked(self,*args,**kwargs):
        e=self.engine(*args,**kwargs);self.assertEqual(e.blockers,[]);return e

    def test_real_single_value_and_else(self):
        e=self.checked('CASE Selector OF 2.5: State:=10; ELSE State:=-1; END_CASE;',2.5);e.step();self.assertEqual(e.memory.read('State'),10)
        e.memory.write('Selector',2.75);e.step();self.assertEqual(e.memory.read('State'),-1)

    def test_real_range_includes_both_endpoints(self):
        e=self.checked('CASE Selector OF -1.25..2.5: State:=10; ELSE State:=-1; END_CASE;')
        for value,expected in ((-1.25,10),(2.5,10),(0,10),(-1.2501,-1),(2.5001,-1)):
            e.memory.write('Selector',value);e.step();self.assertEqual(e.memory.read('State'),expected,value)

    def test_lists_ranges_exponents_and_leading_decimal_points(self):
        e=self.checked('CASE Selector OF -.5, + 2.5E-1, 1e1..2E+1: State:=7; ELSE State:=-1; END_CASE;')
        for value,expected in ((-.5,7),(.25,7),(10,7),(15,7),(20,7),(9.99,-1)):
            e.memory.write('Selector',value);e.step();self.assertEqual(e.memory.read('State'),expected)

    def test_later_real_labels_are_detected_after_branch_bodies(self):
        e=self.checked('CASE Selector OF 0: State:=0; 1.5: State:=1; .25.. .5: State:=2; -2e0: State:=3; ELSE State:=-1; END_CASE;',-2)
        for value,expected in ((1.5,1),(.3,2),(-2,3)):
            e.memory.write('Selector',value);e.step();self.assertEqual(e.memory.read('State'),expected)

    def test_overlap_and_duplicates_use_first_branch_without_fallthrough(self):
        e=self.checked('CASE Selector OF 0.0..2.0: State:=State+1; 1.0,1.0..3.0: State:=99; ELSE State:=-1; END_CASE;',1)
        e.step();self.assertEqual(e.memory.read('State'),1)

    def test_empty_first_match_does_not_fall_through(self):
        e=self.checked('State:=7; CASE Selector OF 1.0: 1.0: State:=99; ELSE State:=-1; END_CASE;',1)
        e.step();self.assertEqual(e.memory.read('State'),7)

    def test_no_match_without_else_retains_prior_value(self):
        e=self.checked('CASE Selector OF 0.1..0.2: State:=7; END_CASE;',2.5)
        e.memory.write('State',88);e.step();self.assertEqual(e.memory.read('State'),88)

    def test_selector_is_evaluated_once_before_selected_body_changes_it(self):
        e=self.checked('CASE Selector OF 1.0: Selector:=2.0; State:=10; 2.0: State:=20; END_CASE;',1)
        e.step();self.assertEqual(e.memory.read('State'),10);self.assertEqual(e.memory.read('Selector'),2.0)
        e.step();self.assertEqual(e.memory.read('State'),20)

    def test_real_expression_and_integer_expression_keep_separate_profiles(self):
        for selector,label,expected in (('5/2','2',7),('5/2','2.5',-1),('5.0/2','2.5',7)):
            source=f'CASE {selector} OF {label}: State:=7; ELSE State:=-1; END_CASE;'
            if selector=='5/2' and label=='2.5':self.assertTrue(self.engine(source).blockers)
            else:
                e=self.checked(source);e.step();self.assertEqual(e.memory.read('State'),expected)

    def test_real_labels_round_to_float32_like_selector(self):
        e=self.checked('CASE Selector OF 0.1: State:=1; 0.2..0.3: State:=2; ELSE State:=-1; END_CASE;',.1)
        self.assertNotEqual(e.memory.read('Selector'),.1);e.step();self.assertEqual(e.memory.read('State'),1)
        e.memory.write('Selector',.3);e.step();self.assertEqual(e.memory.read('State'),2)

    def test_rounded_equal_labels_choose_first_and_no_epsilon_is_added(self):
        e=self.checked('CASE Selector OF 16777217.0: State:=1; 16777216.0: State:=2; ELSE State:=-1; END_CASE;',16777216)
        e.step();self.assertEqual(e.memory.read('State'),1)
        e=self.checked('CASE Selector OF 0.1: State:=1; ELSE State:=-1; END_CASE;',.10000001)
        e.step();self.assertEqual(e.memory.read('State'),-1)

    def test_finite_large_small_and_signed_zero_real_labels(self):
        for value,label in ((3e38,'3e38'),(-3e38,'-3e38'),(1e-40,'1e-40'),(-0.0,'0.0')):
            e=self.checked('CASE Selector OF '+label+': State:=7; ELSE State:=-1; END_CASE;',value)
            e.step();self.assertEqual(e.memory.read('State'),7)

    def test_integer_immediates_in_real_context_use_float32_not_dint_bounds(self):
        e=self.checked('CASE Selector OF 3000000000: State:=7; ELSE State:=-1; END_CASE;',3000000000)
        e.step();self.assertEqual(e.memory.read('State'),7)
        e=self.checked('CASE Selector OF +16#FF: State:=9; ELSE State:=-1; END_CASE;',255)
        e.step();self.assertEqual(e.memory.read('State'),9)

    def test_narrow_integer_case_remains_exact_with_signed_radix_ranges(self):
        for dtype,value in (('SINT',-128),('INT',-32768),('DINT',-2147483648)):
            e=self.checked('CASE Selector OF -2147483648..-1: State:=7; 0,+16#FF: State:=8; ELSE State:=-1; END_CASE;',value,dtype)
            e.step();self.assertEqual(e.memory.read('State'),7)
        e=self.checked('CASE Selector OF 2147483647: State:=9; END_CASE;',2147483647,'DINT')
        e.step();self.assertEqual(e.memory.read('State'),9)

    def test_grouped_radix_labels_decode_signed_dint_before_matching(self):
        source=('CASE Selector OF 16#8000 0000..8#377_7777_7777: State:=10; '
                '2#1111 1111,16#FFFF: State:=20; ELSE State:=-1; END_CASE;')
        for dtype in ('DINT','REAL','LREAL'):
            with self.subTest(dtype=dtype):
                e=self.checked(source,0,dtype)
                for value,expected in ((-2**31,10),(-1,10),(0,-1),(255,20),(65535,20)):
                    e.memory.write('Selector',value)
                    e.step()
                    self.assertEqual(e.memory.read('State'),expected)

    def test_case_radix_grouping_preserves_typed_labels_and_rejects_oversize_words(self):
        e=self.checked('CASE Selector OF 16#FFFF FFFF FFFF FFFFUL: State:=7; END_CASE;',
                       2**64-1,'ULINT')
        e.step()
        self.assertEqual(e.memory.read('State'),7)
        for label in ('16#1 0000 0000','-16#8000 0000','2#10 0020'):
            with self.subTest(label=label):
                source=f'IF FALSE THEN CASE Selector OF {label}: State:=1; END_CASE; END_IF;'
                self.assertTrue(self.engine(source,1,'DINT').blockers)

    def test_real_labels_do_not_promote_integer_selector(self):
        for label in ('1.0','1e0','1..2.0'):
            self.assertTrue(self.engine('CASE Selector OF '+label+': State:=1; END_CASE;',1,'DINT').blockers)

    def test_invalid_out_of_range_and_descending_labels_block_unreached_branches(self):
        for dtype,label in (('REAL','3.5e38'),('REAL','1e999'),('REAL','2.00000001..2.0'),('DINT','2147483648'),('DINT','-2147483649')):
            source='IF FALSE THEN CASE Selector OF '+label+': State:=1; END_CASE; END_IF;'
            self.assertTrue(self.engine(source,0,dtype).blockers,(dtype,label))

    def test_malformed_dynamic_and_non_numeric_labels_block(self):
        for label in ('Step','TRUE',"'1'",'1+2','1 2','1 .2','1e 2','1e','1.2.3','1,,2','1..','..1','1..2..3','1UL','nan','inf'):
            self.assertTrue(self.engine('CASE Selector OF '+label+': State:=1; END_CASE;').blockers,label)

    def test_non_numeric_selectors_and_mismatched_typed_labels_block(self):
        for source in ('CASE TRUE OF 1: State:=1; END_CASE;',"CASE 'a' OF 1: State:=1; END_CASE;",
                       'CASE Selector OF 1L: State:=1; END_CASE;'):
            self.assertTrue(self.engine(source).blockers,source)

    def test_exact_wide_range_list_and_first_match(self):
        e=self.checked('CASE Selector OF 9007199254740992UL: State:=10; '
                       '9007199254740993UL..9007199254740995UL, 16#FFFF_FFFF_FFFF_FFFFul: State:=20; '
                       '9007199254740995UL: State:=30; ELSE State:=-1; END_CASE;',2**53,'ULINT')
        for value,expected in ((2**53,10),(2**53+1,20),(2**53+2,20),(2**53+3,20),
                               (2**53+4,-1),(2**64-1,20)):
            with self.subTest(value=value):
                e.memory.write('Selector',value)
                e.step()
                self.assertEqual(e.memory.read('State'),expected)

    def test_wide_selector_expressions_and_all_wide_storage_bounds(self):
        for dtype,expr,label,value in (
            ('USINT','Selector','255',255),
            ('UINT','Selector','65535',65535),
            ('UDINT','Selector','4294967295u',2**32-1),
            ('LINT','Selector+1L','- 9223372036854775807L',-2**63),
            ('LINT','Selector','-9223372036854775808L',-2**63),
            ('LINT','Selector','16#FFFF_FFFF_FFFF_FFFFL',-1),
            ('ULINT','Selector','18446744073709551615UL',2**64-1),
            ('LINT','1L','1',0),
        ):
            with self.subTest(dtype=dtype,expr=expr,label=label):
                e=self.checked(f'CASE {expr} OF {label}: State:=7; ELSE State:=-1; END_CASE;',value,dtype)
                e.step()
                self.assertEqual(e.memory.read('State'),7)

    def test_invalid_wide_labels_and_selectors_block_even_when_skipped(self):
        for expr,label in (('Selector','1.0'),('Selector','2147483648'),('Selector','1L'),
                           ('Selector','-1UL'),('Selector','18446744073709551616UL'),
                           ('Selector','16#1_0000_0000_0000_0000UL'),('Selector','2UL..1UL'),
                           ('Selector','2#2UL'),('Selector','1..4U'),('Selector','9'*5000+'UL'),
                           ('Selector+0.5','1UL'),('Selector+0.0L','1UL'),
                           ('Selector+State','1UL'),('Selector=1UL','1')):
            with self.subTest(expr=expr,label=label):
                source=f'IF FALSE THEN CASE {expr} OF {label}: State:=1; END_CASE; END_IF;'
                self.assertTrue(self.engine(source,1,'ULINT').blockers)

    def test_wide_case_rejects_unqualified_controller_profile(self):
        def older_firmware(root):
            root.find('./Controller').set('MajorRev','34')
        self.assertTrue(self.engine('CASE Selector OF 1UL: State:=1; END_CASE;',
                                    1,'ULINT',mutate=older_firmware).blockers)

    def test_faulting_wide_selector_restores_prior_writes(self):
        source='State:=7; CASE Selector+1UL OF 0: Sum:=1; ELSE Sum:=2; END_CASE;'
        e=self.checked(source,2**64-1,'ULINT')
        before=copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError,'ULINT overflow'):
            e.step()
        self.assertEqual(e.memory.values,before)
        self.assertEqual((e.scan_count,e.time_ms),(0,0))
        e.memory.write('Selector',2**64-2)
        e.step()
        self.assertEqual(e.memory.read('Sum'),2)

    def test_mixed_integer_case_uses_exact_highest_range_and_matching_labels(self):
        for dtype,value,offset_type,offset,label in (
            ('LINT',2**53+2,'DINT',-1,'9007199254740993L'),
            ('UDINT',2**32-2,'UINT',1,'4294967295U'),
            ('DINT',-2**31,'USINT',255,'-2147483393'),
            ('ULINT',2**64-2,'UDINT',1,'16#FFFF_FFFF_FFFF_FFFFUL'),
        ):
            with self.subTest(dtype=dtype,offset_type=offset_type):
                tag='Offset'+dtype
                self.scalar_tags(offset_type,**{tag:offset})
                source=f'CASE Selector+{tag} OF {label}: State:=10; ELSE State:=-1; END_CASE;'
                e=self.checked(source,value,dtype)
                e.step()
                self.assertEqual(e.memory.read('State'),10)

    def test_mixed_integer_case_exact_root_and_typed_selector_constant(self):
        self.scalar_tags('INT',Offset=8)
        e=self.checked('CASE SQRT(Selector+Offset+1L) OF 5L: State:=10; ELSE State:=-1; END_CASE;',
                       16,'LINT')
        e.step()
        self.assertEqual(e.memory.read('State'),10)

    def test_case_bitwise_selector_uses_the_same_mixed_width_rules_as_assignment(self):
        self.scalar_tags('SINT', Mask=-1)
        self.scalar_tags('LINT', Masked=0)
        for operator, value, label in (
            ('OR', 1 << 53, '9007199254741247L'),
            ('XOR', (1 << 53) | 170, '9007199254741077L'),
            ('AND', (1 << 53) | 170, '170L'),
        ):
            with self.subTest(operator=operator):
                expr = f'Selector {operator} Mask'
                source = (f'Masked := {expr}; CASE {expr} OF {label}: State := 10; '
                          'ELSE State := -1; END_CASE;')
                engine = self.checked(source, value, 'LINT')
                engine.step()
                self.assertEqual(engine.memory.read('State'), 10)
                self.assertEqual(engine.memory.read('Masked'), int(label[:-1]))

    def test_case_bitwise_selector_defers_unknown_mask_until_the_branch_is_reached(self):
        self.scalar_tags('SINT', Mask=-1)
        source = ('State := State + 1; IF Enable THEN CASE Selector OR Mask OF '
                  '9007199254741247L: State := 10; END_CASE; END_IF;')
        engine = self.checked(source, 1 << 53, 'LINT')
        engine.memory.values['mask'] = None
        engine.memory.write('Enable', False)
        engine.memory.write('State', 0)
        engine.step()
        self.assertEqual(engine.memory.read('State'), 1)
        engine.memory.write('Enable', True)
        with self.assertRaisesRegex(ModelError, 'Unknown'):
            engine.step()
        self.assertEqual(engine.memory.read('State'), 1)
        self.assertEqual(engine.scan_count, 1)
        engine.memory.write('Mask', -1)
        engine.step()
        self.assertEqual(engine.memory.read('State'), 10)

    def test_mixed_integer_case_rejects_lossy_promotion_and_unqualified_subexpressions(self):
        self.scalar_tags('DINT',Offset=1)
        for dtype,expr,label in (
            ('ULINT','Selector+Offset','1UL'),
            ('LINT','Selector+(Offset*2)','1L'),
            ('LINT','Selector+Offset+1U','1L'),
            ('LINT','Selector+Offset','1U'),
            ('LINT','NOT (Selector AND Offset)','1L'),
            ('LINT','Selector=Offset','1L'),
        ):
            with self.subTest(dtype=dtype,expr=expr,label=label):
                source=f'IF FALSE THEN CASE {expr} OF {label}: State:=1; END_CASE; END_IF;'
                self.assertTrue(self.engine(source,1,dtype).blockers)

    def test_mixed_integer_case_checks_intermediates_and_rolls_back(self):
        self.scalar_tags('DINT',Offset=1)
        source='State:=7;\nCASE (Selector+Offset)-Offset OF 9223372036854775806L: Sum:=1; END_CASE;'
        e=self.checked(source,2**63-1,'LINT')
        before=copy.deepcopy(e.memory.values)
        schedule=e.scheduler_description()
        with self.assertRaisesRegex(ModelError,'ST line 2: LINT overflow'):
            e.step()
        self.assertEqual(e.memory.values,before)
        self.assertEqual(e.scheduler_description(),schedule)
        self.assertEqual((e.scan_count,e.time_ms),(0,0))
        e.memory.write('Selector',2**63-2)
        e.step()
        self.assertEqual(e.memory.read('Sum'),1)

    def test_mixed_real_case_rounds_ulint_directly_at_binary32_midpoint(self):
        low=1<<63
        midpoint=low+(1<<39)
        high=low+(1<<40)
        source=(f'CASE Selector+0.0 OF {low}.0: State:=10; {high}.0: State:=20; '
                'ELSE State:=-1; END_CASE;')
        e=self.checked(source,midpoint,'ULINT')
        for value,expected in ((midpoint-1,10),(midpoint,10),(midpoint+1,20),(0,-1)):
            with self.subTest(value=value):
                e.memory.write('Selector',value)
                e.step()
                self.assertEqual(e.memory.read('State'),expected)

    def test_mixed_real_case_from_real_tag_and_typed_integer_immediates(self):
        for immediate in ('16777217U','16#100_0001UL'):
            with self.subTest(immediate=immediate):
                source=f'CASE {immediate}-Selector OF 0.0: State:=3; ELSE State:=-1; END_CASE;'
                e=self.checked(source,16777216,'REAL')
                e.step()
                self.assertEqual(e.memory.read('State'),3)

    def test_mixed_real_case_requires_numeric_values_and_qualified_firmware(self):
        for selector in ('Selector+0.0=1.0','SIN(TRUE)','Selector+TRUE+0.0'):
            with self.subTest(selector=selector):
                source=f'IF FALSE THEN CASE {selector} OF 1: State:=1; END_CASE; END_IF;'
                self.assertTrue(self.engine(source,1,'ULINT').blockers)
        def older_firmware(root):
            root.find('./Controller').set('MajorRev','34')
        self.assertTrue(self.engine('CASE Selector+0.0 OF 1: State:=1; END_CASE;',
                                    1,'ULINT',mutate=older_firmware).blockers)

    def test_case_runs_shared_floating_functions_with_wide_integer_operands(self):
        self.scalar_tags('ULINT', Count=100)
        engine = self.checked(
            'CASE SIN(Selector) OF 0: State:=1; ELSE State:=2; END_CASE; '
            'CASE LOG(Count) OF 2: Sum:=3; ELSE Sum:=4; END_CASE;',
            0, 'ULINT',
        )
        engine.step()
        self.assertEqual(engine.memory.read('State'), 1)
        self.assertEqual(engine.memory.read('Sum'), 3)
        engine.memory.write('Selector', 1)
        engine.step()
        self.assertEqual(engine.memory.read('State'), 2)

        engine.memory.write('Selector', 0)
        engine.memory.write('Count', 0)
        with self.assertRaisesRegex(ModelError, 'REAL expression arithmetic domain/range failure'):
            engine.step()
        self.assertEqual(engine.scan_count, 2)
        self.assertEqual(engine.memory.read('State'), 2)
        self.assertEqual(engine.memory.read('Sum'), 3)

    def test_mixed_real_case_overflow_rolls_back_with_line_context(self):
        source='State:=7;\nCASE Selector*1e30 OF 0: Sum:=3; ELSE Sum:=2; END_CASE;'
        e=self.checked(source,2**64-1,'ULINT')
        before=copy.deepcopy(e.memory.values)
        schedule=e.scheduler_description()
        with self.assertRaisesRegex(ModelError,'ST line 2: REAL expression arithmetic domain/range failure'):
            e.step()
        self.assertEqual(e.memory.values,before)
        self.assertEqual(e.scheduler_description(),schedule)
        self.assertEqual((e.scan_count,e.time_ms),(0,0))
        e.memory.write('Selector',0)
        e.step()
        self.assertEqual(e.memory.read('Sum'),3)

    def test_lreal_case_keeps_adjacent_labels_and_first_match(self):
        expression=('CASE Selector OF 1.0L: State:=10; '
                    '1.0000000000000002L..1.0000000000000004L,1e300L: State:=20; '
                    '1.0000000000000004l: State:=30; ELSE State:=-1; END_CASE;')
        e=self.checked(expression,1,'LREAL')
        for value,expected in ((1.0,10),(1.0000000000000002,20),(1.0000000000000004,20),
                               (1.0000000000000007,-1),(1e300,20)):
            with self.subTest(value=value):
                e.memory.write('Selector',value)
                e.step()
                self.assertEqual(e.memory.read('State'),expected)

    def test_lreal_selector_preserves_declared_precision_of_mixed_operands(self):
        source=('CASE 16777217.0L-16777217.0+4294967295U-4294967295.0L OF '
                '1: State:=10; ELSE State:=-1; END_CASE;')
        e=self.checked(source)
        e.step()
        self.assertEqual(e.memory.read('State'),10)

    def test_lreal_case_uses_binary32_for_unsuffixed_fractional_labels(self):
        source='CASE Selector OF .1: State:=10; 0.1L: State:=20; -.25L: State:=30; ELSE State:=-1; END_CASE;'
        e=self.checked(source,0.1,'LREAL')
        for value,expected in ((0.1,20),(0.10000000149011612,10),(-0.25,30)):
            with self.subTest(value=value):
                e.memory.write('Selector',value)
                e.step()
                self.assertEqual(e.memory.read('State'),expected)

    def test_lreal_labels_in_invalid_profiles_or_ranges_block_even_when_skipped(self):
        for dtype,label in (('DINT','1.0L'),('REAL','1e0L'),('LINT','1.0L'),
                           ('LREAL','1L'),('LREAL','1e309L'),('LREAL','1e39'),
                           ('LREAL','2147483648'),('LREAL','0.1..0.1000000002L'),
                           ('LREAL','2.0L..1.0L')):
            with self.subTest(dtype=dtype,label=label):
                source=f'IF FALSE THEN CASE Selector OF {label}: State:=1; END_CASE; END_IF;'
                self.assertTrue(self.engine(source,1,dtype).blockers)

    def test_lreal_case_rejects_non_numeric_selector_or_unqualified_firmware(self):
        self.assertTrue(self.engine('CASE Selector=1.0L OF 1.0L: State:=1; END_CASE;',
                                    1,'LREAL').blockers)
        def older_firmware(root):
            root.find('./Controller').set('MajorRev','34')
        self.assertTrue(self.engine('CASE Selector OF 1.0L: State:=1; END_CASE;',
                                    1,'LREAL',mutate=older_firmware).blockers)

    def test_lreal_selector_fault_rolls_back_and_accepts_retry(self):
        source='State:=7; CASE 1e300L/Selector OF 1e300L: Sum:=3; ELSE Sum:=2; END_CASE;'
        e=self.checked(source,0,'LREAL')
        before=copy.deepcopy(e.memory.values)
        schedule=e.scheduler_description()
        with self.assertRaisesRegex(ModelError,'LREAL expression divide by zero'):
            e.step()
        self.assertEqual(e.memory.values,before)
        self.assertEqual(e.scheduler_description(),schedule)
        self.assertEqual((e.scan_count,e.time_ms),(0,0))
        e.memory.write('Selector',1)
        e.step()
        self.assertEqual(e.memory.read('Sum'),3)

    def test_nested_case_and_nearest_loop_exit(self):
        e=self.checked('State:=0; FOR Index:=0 TO 3 DO CASE Selector OF 1.0: CASE Index OF 1: EXIT; ELSE State:=State+1; END_CASE; ELSE State:=99; END_CASE; END_FOR;',1)
        e.step();self.assertEqual(e.memory.read('State'),1);self.assertEqual(e.memory.read('Index'),1)

    def test_skipped_faulting_bodies_do_not_evaluate(self):
        e=self.checked('CASE Selector OF 1.0: State:=1/0; ELSE State:=7; END_CASE;',2)
        e.step();self.assertEqual(e.memory.read('State'),7)

    def test_faulting_selector_or_selected_body_rolls_back_scan(self):
        for source in ('State:=7; CASE Selector/0.0 OF 1.0: Sum:=1; END_CASE;',
                       'State:=7; CASE Selector OF 1.0: Sum:=1/0; END_CASE;'):
            e=self.checked(source,1);before=copy.deepcopy(e.memory.values);schedule=e.scheduler_description()
            with self.assertRaisesRegex(ModelError,'zero'):e.step()
            self.assertEqual(e.memory.values,before);self.assertEqual(e.scheduler_description(),schedule);self.assertEqual((e.scan_count,e.time_ms),(0,0))

    def test_unknown_selector_faults_instead_of_taking_else(self):
        e=self.checked('State:=7; CASE Selector OF 1.0: Sum:=1; ELSE Sum:=2; END_CASE;')
        e.memory.values['selector']=None;before=copy.deepcopy(e.memory.values)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(e.memory.values,before)

    def test_omitted_integer_selector_uses_the_first_branch_covering_its_range(self):
        e = self.checked('CASE Selector OF -400..-200: State:=1; '
                         '0..127, -128..-1, 0: State:=7; '
                         '-128..127: State:=9; ELSE State:=-1; END_CASE;',
                         0, dtype='SINT')
        e.memory.values['selector'] = None
        e.step()
        self.assertEqual(e.memory.read('State'), 7)
        self.assertIsNone(e.memory.values['selector'])

        e = self.checked('CASE Selector OF -9223372036854775808L..9223372036854775807L: '
                         'State:=11; END_CASE;', 0, dtype='LINT')
        e.memory.values['selector'] = None
        e.step()
        self.assertEqual(e.memory.read('State'), 11)

    def test_omitted_selector_can_take_else_when_the_declared_range_misses_all_labels(self):
        for otherwise, expected in (('ELSE State:=7;', 7), ('', 31)):
            with self.subTest(otherwise=otherwise):
                e = self.checked(f'CASE Selector OF 128..200, -800: State:=1; {otherwise} END_CASE;',
                                 0, dtype='SINT')
                e.memory.values['selector'] = None
                e.memory.write('State', 31)
                e.step()
                self.assertEqual(e.memory.read('State'), expected)

    def test_omitted_case_still_faults_for_partial_matches_and_selector_arithmetic(self):
        for statement in (
            'CASE Selector OF 0: State:=1; -128..127: State:=2; END_CASE;',
            'CASE Selector OF -128..-1, 1..127: State:=1; END_CASE;',
            'CASE Selector+0 OF -128..127: State:=1; END_CASE;',
        ):
            with self.subTest(statement=statement):
                e = self.checked('State:=7; ' + statement, 0, dtype='SINT')
                e.memory.values['selector'] = None
                before = copy.deepcopy((e.memory.values, e.scan_count, e.time_ms))
                with self.assertRaisesRegex(ModelError, 'Unknown.*Selector'):
                    e.step()
                self.assertEqual((e.memory.values, e.scan_count, e.time_ms), before)

    def test_omitted_case_validates_a_live_index_before_the_body_and_rolls_back(self):
        fixtures.StructuredTests.time_tag(self, 'Choices', 'SINT', elements=(None, 5))
        self.scalar_tags('DINT', Divisor=1)
        E.SubElement(self.root.find('./Controller/Tags'), 'Tag', Name='ChoicesView',
                     TagType='Alias', AliasFor='Choices')
        e = self.checked('IF Enable THEN CASE ChoicesView[BitIndex] OF -128..127: State:=42; END_CASE; '
                         'Sum:=100/Divisor; END_IF;')
        memory = e.memory
        memory.write('Enable', False)
        memory.write('BitIndex', 99)
        e.step()
        memory.write('Enable', True)
        for index, divisor, error in ((99, 4, 'outside bounds'), (0, 0, 'zero')):
            with self.subTest(index=index):
                memory.write('BitIndex', index)
                memory.write('Divisor', divisor)
                before = copy.deepcopy((memory.values, e.scan_count, e.time_ms))
                with self.assertRaisesRegex(ModelError, error):
                    e.step()
                self.assertEqual((memory.values, e.scan_count, e.time_ms), before)

        memory.write('Divisor', 4)
        e.step()
        self.assertEqual(memory.read('State'), 42)
        self.assertEqual(memory.read('Sum'), 25)
        self.assertEqual(memory.read('Choices'), [None, 5])

    def test_nonretentive_case_assignment_prescan_remains_lexical(self):
        e=self.checked('CASE Selector OF 1.0: ClearedOnRun [:=] 7; END_CASE;',2)
        self.assertEqual(e.memory.read('ClearedOnRun'),0);e.step();self.assertEqual(e.memory.read('ClearedOnRun'),0)

    def test_real_aoi_parameter_binding_selects_branch(self):
        def mutate(root):
            parameter=root.find('./Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition/Parameters/Parameter[@Name="Step"]')
            parameter.set('DataType','REAL');parameter.find('DefaultData/DataValue').set('DataType','REAL')
            root.find('./Controller/Tags/Tag[@Name="Accumulator"]/Data/Structure/DataValueMember[@Name="Step"]').set('DataType','REAL')
            content=root.find('./Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition/Routines/Routine[@Name="Logic"]/STContent');content.clear()
            E.SubElement(content,'Line',Number='0').text='CASE Step OF 1.0..2.0: Total:=42; ELSE Total:=-42; END_CASE;'
        e=self.checked('LabSTAccumulator(Accumulator,Selector,AOITotal);',1.5,mutate=mutate)
        e.step();self.assertEqual(e.memory.read('AOITotal'),42);e.memory.write('Selector',3.0);e.step();self.assertEqual(e.memory.read('AOITotal'),-42)

    def test_case_report_exposes_profile_without_claiming_native_parity(self):
        report=self.checked('CASE Selector OF 1.0: State:=1; END_CASE;').report()['structured_text']
        self.assertIn('CASE (integer/REAL)',report['supported']);self.assertIn('ULINT',report['case']['numeric_types']);self.assertIn('REAL',report['case']['numeric_types'])
        self.assertIn('LREAL',report['case']['numeric_types'])
        self.assertFalse(report['case']['native_runtime_parity'])

    def test_bundled_text_lab_case_fault_rolls_back_prior_work_and_recovers(self):
        e=Engine(Project(Path(__file__).resolve().parents[1]/'samples/TextLab.L5X'));self.assertEqual(e.blockers,[]);e.step()
        self.assertEqual(e.memory.read('RealCaseResult'),20);self.assertEqual(e.memory.read('RealCaseVisits'),1)
        e.memory.write('RealCaseInput',1.0);e.step();self.assertEqual(e.memory.read('RealCaseResult'),10)
        e.memory.write('RealCaseDivisor',0);before=copy.deepcopy(e.memory.values);schedule=e.scheduler_description()
        with self.assertRaisesRegex(ModelError,'zero'):e.step()
        self.assertEqual(e.memory.values,before);self.assertEqual(e.scheduler_description(),schedule)
        self.assertEqual((e.scan_count,e.time_ms),(2,20))
        e.memory.write('RealCaseDivisor',1);e.step();self.assertEqual(e.memory.read('RealCaseVisits'),3)
        self.assertEqual(e.memory.read('ScanTotal'),3);self.assertEqual(e.memory.read('AOITotal'),6)


if __name__=='__main__':unittest.main()
