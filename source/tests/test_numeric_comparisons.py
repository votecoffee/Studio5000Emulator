"""Lazy ladder comparison operands, masks, limits and scan rollback."""
import copy
from unittest.mock import patch
import unittest
from xml.etree import ElementTree as E

import test_bit_transfer as fixtures
from logixlab.model import ModelError


class NumericComparisonTests(unittest.TestCase):
    setUp = fixtures.BitTransferTests.setUp
    checked = fixtures.BitTransferTests.checked

    def engine(self, rungs=None, *, types=('DINT', 'DINT', 'DINT'), values=(7, 15, 7), mutate=None):
        def fields(root):
            tags = root.find('./Controller/Tags')
            tag = E.SubElement(tags, 'Tag', Name='Values', DataType=types[0], Dimensions='3', TagType='Base')
            E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'Array', DataType=types[0], Dimensions='3')
            tag = E.SubElement(tags, 'Tag', Name='Index', DataType='DINT', TagType='Base')
            E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'DataValue', DataType='DINT', Value='999')
            if mutate:mutate(root)
        return fixtures.BitTransferTests.engine(self, rungs or ['MEQ(Source,Mask,Dest)OTE(RunLatch);'],
                                               types=types, values=values, mutate=fields)

    @staticmethod
    def snapshot(e):
        bindings = (e.memory.frames, e.memory._resolved, e.addons.instances) if e.project.aois else None
        return copy.deepcopy((e.memory.values, bindings, e.time_ms, e.scan_count, e.trace, e.scheduler_description()))

    def test_all_six_relations_import_unknown_elements_and_read_only_when_enabled(self):
        for name, expected in (('EQU', True), ('NEQ', False), ('LES', False), ('LEQ', True), ('GRT', False), ('GEQ', True)):
            e = self.checked([f'XIC(StartPB){name}(Values[Index],7)OTE(RunLatch);'])
            e.memory.write('RunLatch', True);e.step();self.assertFalse(e.memory.read('RunLatch'))
            e.memory.write('StartPB', True);before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('Index', 0);before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'Unknown'):e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('Values[0]', 7);e.step();self.assertEqual(e.memory.read('RunLatch'), expected)

    def test_direct_relations_compare_same_omitted_cell_through_alias_and_live_index(self):
        def add_alias(root):
            E.SubElement(root.find('Controller/Tags'), 'Tag', Name='FirstValue',
                         TagType='Alias', AliasFor='Values[0]')

        cases = (('EQU', True, False), ('NEQ', False, True), ('LES', False, True),
                 ('LEQ', True, True), ('GRT', False, False), ('GEQ', True, False))
        for name, equal, increasing in cases:
            with self.subTest(instruction=name):
                e = self.checked(['MOV(77,SpeedCommand);',
                                  f'{name}(FirstValue,Values[Index])OTE(RunLatch);'],
                                 types=('ULINT', 'DINT', 'DINT'), mutate=add_alias)
                e.memory.write('Index', 0)
                e.memory.write('RunLatch', not equal)
                e.step()
                self.assertEqual(e.memory.read('RunLatch'), equal)
                self.assertEqual(e.memory.read('Values'), [None] * 3)

                for index, fault in ((1, 'Unknown.*FirstValue'), (3, 'outside bounds')):
                    with self.subTest(index=index):
                        e.memory.write('Index', index)
                        e.memory.write('SpeedCommand', 123)
                        before = self.snapshot(e)
                        with self.assertRaisesRegex(ModelError, fault):
                            e.step()
                        self.assertEqual(self.snapshot(e), before)

                e.memory.write('Index', 1)
                e.memory.write('Values[0]', (1 << 64) - 2)
                e.memory.write('Values[1]', (1 << 64) - 1)
                e.step()
                self.assertEqual(e.memory.read('RunLatch'), increasing)

    def test_direct_relations_decide_results_at_omitted_integer_range_boundaries(self):
        cases = (
            ('EQU(Values[0],128)', False), ('NEQ(128,Values[0])', True),
            ('LES(Values[0],128)', True), ('LES(127,Values[0])', False),
            ('LEQ(Values[0],127)', True), ('LEQ(128,Values[0])', False),
            ('GRT(Values[0],127)', False), ('GRT(128,Values[0])', True),
            ('GEQ(Values[0],-128)', True), ('GEQ(-129,Values[0])', False),
            ('LES(Values[0],128L)', True), ('NEQ(16#80L,Values[0])', True),
        )
        for call, expected in cases:
            with self.subTest(call=call):
                e = self.checked([call + 'OTE(RunLatch);'],
                                 types=('SINT', 'DINT', 'DINT'))
                e.memory.write('RunLatch', not expected)
                e.step()
                self.assertEqual(e.memory.read('RunLatch'), expected)
                self.assertEqual(e.memory.read('Values'), [None] * 3)

    def test_omitted_ranges_use_exact_unsigned_and_signed_64_bit_endpoints(self):
        for dtype, literal in (('ULINT', '16#FFFF_FFFF_FFFF_FFFFUL'),
                               ('LINT', '9223372036854775807L')):
            with self.subTest(dtype=dtype):
                e = self.checked([f'LEQ(Values[0],{literal})OTE(RunLatch);',
                                  f'LES({literal},Values[0])OTE(BatchComplete);'],
                                 types=(dtype,) * 3)
                e.step()
                self.assertTrue(e.memory.read('RunLatch'))
                self.assertFalse(e.memory.read('BatchComplete'))
                self.assertEqual(e.memory.read('Values'), [None] * 3)

    def test_fixed_relation_respects_live_addresses_and_ambiguous_comparisons_roll_back(self):
        e = self.checked(['MOV(77,SpeedCommand);',
                          'XIC(StartPB)LES(Values[Index],128)OTE(RunLatch);',
                          'XIC(StartPB)GRT(Values[Index],Dest)OTE(BatchComplete);'],
                         types=('SINT', 'DINT', 'DINT'), values=(0, 0, -129))
        e.step()
        self.assertFalse(e.memory.read('RunLatch'))
        e.memory.write('StartPB', True)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        e.memory.write('Index', 0)
        e.step()
        self.assertTrue(e.memory.read('RunLatch'))
        self.assertTrue(e.memory.read('BatchComplete'))

        e.memory.write('Dest', -128)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'Unknown.*Values'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        e.memory.write('Values[0]', -128)
        e.step()
        self.assertTrue(e.memory.read('RunLatch'))
        self.assertFalse(e.memory.read('BatchComplete'))

    def test_overlapping_equality_and_noninteger_or_missing_pairs_still_require_values(self):
        cases = (
            ('EQU(Values[0],127)', 'SINT'),
            ('NEQ(-128,Values[0])', 'SINT'),
            ('LES(Values[0],127.0)', 'SINT'),
            ('LEQ(Values[0],Values[1])', 'SINT'),
            ('LES(128.0,Values[0])', 'REAL'),
            ('LES(Values[0],Values[1])', 'LREAL'),
            ('EQU(Values[0],Values[0])', 'REAL'),
        )
        for call, dtype in cases:
            with self.subTest(call=call):
                e = self.checked([call + 'OTE(RunLatch);'], types=(dtype, 'DINT', 'DINT'))
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, 'Unknown.*Values'):
                    e.step()
                self.assertEqual(self.snapshot(e), before)

    def test_false_comparisons_do_not_sample_live_index_values(self):
        for text in ('EQU(Values[Index],7)', 'LIM(0,Values[Index],10)', 'MEQ(Values[Index],15,7)'):
            e = self.checked(['XIC(StartPB)' + text + 'OTE(RunLatch);'])
            reads = [];original = e.memory.read
            def observed(ref, scope=''):
                if not e.memory.structural:reads.append(ref)
                return original(ref, scope)
            with patch.object(e.memory, 'read', side_effect=observed):e.step()
            self.assertNotIn('Index', reads);self.assertNotIn('Values[Index]', reads)
            self.assertFalse(e.memory.structural)

    def test_prescan_skips_unknown_meq_and_lim_operands(self):
        e = self.checked(['MEQ(Values[Index],Mask,Dest)OTE(RunLatch);', 'LIM(0,Values[Index],10)OTE(BatchComplete);'])
        self.assertEqual(e.scan_count, 0);self.assertFalse(e.memory.read('RunLatch'))
        self.assertFalse(e.memory.read('BatchComplete'));self.assertEqual(e.memory.read('Values'), [None] * 3)

    def test_meq_each_unknown_operand_faults_only_when_reached(self):
        for position in range(3):
            args = ['7', '15', '7'];args[position] = 'Values[0]'
            e = self.checked(['XIC(StartPB)MEQ(' + ','.join(args) + ')OTE(RunLatch);']);e.step()
            e.memory.write('StartPB', True);before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'Unknown'):e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('Values[0]', 15 if position == 1 else 7);e.step();self.assertTrue(e.memory.read('RunLatch'))

    def test_zero_meq_mask_skips_values_after_checking_live_addresses(self):
        for text in ('MEQ(Values[Index],0,7)', 'MEQ(7,0,Values[Index])'):
            e = self.checked([text + 'OTE(RunLatch);'])
            before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'outside bounds'):
                e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('Index', 0)
            e.step()
            self.assertTrue(e.memory.read('RunLatch'))
            self.assertEqual(e.memory.read('Values'), [None] * 3)

    def test_meq_narrow_zero_fill_and_radix_patterns_are_preserved(self):
        for dtype, expected in (('SINT', 255), ('INT', 65535), ('DINT', 4294967295)):
            e = self.checked([f'MEQ(Source,16#FFFF_FFFF,16#{expected:X})OTE(RunLatch);'],
                             types=(dtype, 'DINT', 'DINT'), values=(-1, 0, 0));e.step()
            self.assertTrue(e.memory.read('RunLatch'));self.assertEqual(e.memory.read('Source'), -1)
        for mask in ('2#1111', '8#17', '16#F', '-1'):
            e = self.checked([f'MEQ(Source,{mask},Dest)OTE(RunLatch);']);e.step();self.assertTrue(e.memory.read('RunLatch'))

    def test_meq_wide_unknowns_and_exact_high_bits_for_all_five_types(self):
        for dtype, value in (('LINT', -9223372036854775808), ('ULINT', 1 << 63), ('USINT', 255), ('UINT', 65535), ('UDINT', 1 << 31)):
            e = self.checked(['XIC(StartPB)MEQ(Values[0],Mask,Dest)OTE(RunLatch);'],
                             types=(dtype,) * 3, values=(0, value, value));e.step()
            e.memory.write('StartPB', True);before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'Unknown'):e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('Values[0]', value);e.step();self.assertTrue(e.memory.read('RunLatch'))

    def test_lim_each_operand_is_lazy_and_required_when_true(self):
        for position in range(3):
            args = ['0', '5', '10'];args[position] = 'Values[0]'
            e = self.checked(['XIC(StartPB)LIM(' + ','.join(args) + ')OTE(RunLatch);']);e.step()
            e.memory.write('StartPB', True);before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'Unknown'):e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('Values[0]', (0, 5, 10)[position]);e.step();self.assertTrue(e.memory.read('RunLatch'))

    def test_lim_inclusive_reversed_equal_and_real_bounds(self):
        for low, high, rows in ((2, 8, ((1, False), (2, True), (5, True), (8, True), (9, False))),
                                (8, 2, ((1, True), (2, True), (5, False), (8, True), (9, True))),
                                (2, 2, ((1, False), (2, True), (3, False)))):
            for value, expected in rows:
                e = self.checked([f'LIM({low},Source,{high})OTE(RunLatch);'], values=(value, 0, 0));e.step()
                self.assertEqual(e.memory.read('RunLatch'), expected)
        e = self.checked(['LIM(2.0,Source,3.0)OTE(RunLatch);'], types=('REAL', 'DINT', 'DINT'), values=(2.5, 0, 0));e.step()
        self.assertTrue(e.memory.read('RunLatch'))

    def test_lim_can_classify_the_whole_range_of_an_omitted_integer_test(self):
        cases = (
            ('-128', '127', True), ('128', '255', False), ('-255', '-129', False),
            ('128', '-129', False), ('200', '127', True), ('-128', '-200', True),
            ('1', '0', True), ('128', '128', False),
        )
        for low, high, expected in cases:
            with self.subTest(low=low, high=high):
                e = self.checked([f'LIM({low},Values[0],{high})OTE(RunLatch);'],
                                 types=('SINT', 'DINT', 'DINT'))
                e.memory.write('RunLatch', not expected)
                e.step()
                self.assertEqual(e.memory.read('RunLatch'), expected)
                self.assertEqual(e.memory.read('Values'), [None] * 3)
        e = self.checked(['LIM(0UL,Values[0],16#FFFF_FFFF_FFFF_FFFFUL)OTE(RunLatch);'],
                         types=('ULINT',) * 3)
        e.step()
        self.assertTrue(e.memory.read('RunLatch'))

    def test_lim_ambiguous_ranges_require_the_test_and_roll_back(self):
        cases = (
            ('-1', '1', 0, True), ('1', '-1', 0, False),
            ('127', '127', 127, True), ('128', '-128', -128, True),
            ('-127.0', '127.0', -128, False),
        )
        for low, high, value, expected in cases:
            with self.subTest(low=low, high=high):
                e = self.checked(['MOV(77,SpeedCommand);',
                                  f'LIM({low},Values[0],{high})OTE(RunLatch);'],
                                 types=('SINT', 'DINT', 'DINT'))
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, 'Unknown.*Values'):
                    e.step()
                self.assertEqual(self.snapshot(e), before)
                e.memory.write('Values[0]', value)
                e.step()
                self.assertEqual(e.memory.read('RunLatch'), expected)

    def test_lim_matches_an_omitted_test_at_either_live_endpoint(self):
        def add_alias(root):
            E.SubElement(root.find('Controller/Tags'), 'Tag', Name='FirstValue',
                         TagType='Alias', AliasFor='Values[0]')

        for args in ('FirstValue,Values[Index],Values[Dest]',
                     'Values[Dest],Values[Index],FirstValue'):
            with self.subTest(args=args):
                e = self.checked(['MOV(77,SpeedCommand);',
                                  f'XIC(StartPB)LIM({args})OTE(RunLatch);'],
                                 types=('ULINT', 'DINT', 'DINT'), values=(0, 0, 2),
                                 mutate=add_alias)
                e.memory.write('Dest', 3)
                e.step()
                self.assertFalse(e.memory.read('RunLatch'))

                e.memory.write('StartPB', True)
                for index, dest, fault in ((0, 3, 'outside bounds'), (1, 2, 'Unknown')):
                    with self.subTest(index=index, dest=dest):
                        e.memory.write('Index', index)
                        e.memory.write('Dest', dest)
                        e.memory.write('SpeedCommand', 123)
                        before = self.snapshot(e)
                        with self.assertRaisesRegex(ModelError, fault):
                            e.step()
                        self.assertEqual(self.snapshot(e), before)

                e.memory.write('Index', 0)
                e.step()
                self.assertTrue(e.memory.read('RunLatch'))
                self.assertEqual(e.memory.read('Values'), [None] * 3)

                e.memory.write('Index', 1)
                for index, value in enumerate(((1 << 64) - 3, (1 << 64) - 2, (1 << 64) - 1)):
                    e.memory.write(f'Values[{index}]', value)
                e.step()
                self.assertEqual(e.memory.read('RunLatch'), args.startswith('FirstValue'))

    def test_lim_equal_omitted_limits_alone_do_not_determine_a_result(self):
        for dtype in ('DINT', 'REAL'):
            with self.subTest(dtype=dtype):
                args = 'Values[0],Source,Values[0]' if dtype == 'DINT' else 'Values[0],Values[0],Source'
                e = self.checked([f'LIM({args})OTE(RunLatch);'], types=(dtype,) * 3)
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, 'Unknown.*Values'):
                    e.step()
                self.assertEqual(self.snapshot(e), before)

    def test_lim_omitted_test_still_requires_live_addresses_and_known_limits(self):
        e = self.checked(['XIC(StartPB)LIM(-128,Values[0],Values[Index])OTE(RunLatch);'],
                         types=('SINT', 'DINT', 'DINT'))
        e.step()
        self.assertFalse(e.memory.read('RunLatch'))
        e.memory.write('StartPB', True)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        e.memory.write('Index', 1)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, r'Unknown.*Values\[0\]'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        e.memory.write('Values[1]', 127)
        e.step()
        self.assertTrue(e.memory.read('RunLatch'))
        self.assertEqual(e.memory.read('Values'), [None, 127, None])

    def test_lim_can_resolve_an_omitted_integer_limit(self):
        for operands, expected in (
            ('Values[0],200,300', True),
            ('Values[0],200,150', False),
            ('Values[0],128,-129', True),
            ('Values[0],128,128', True),
            ('150,200,Values[0]', True),
            ('150,140,Values[0]', False),
            ('-150,-140,Values[0]', True),
            ('-150,-151,Values[0]', False),
        ):
            with self.subTest(operands=operands):
                e = self.checked([f'LIM({operands})OTE(RunLatch);'], types=('SINT', 'DINT', 'DINT'))
                e.memory.write('RunLatch', not expected)
                e.step()
                self.assertEqual(e.memory.read('RunLatch'), expected)
                self.assertEqual(e.memory.read('Values'), [None] * 3)

    def test_lim_two_aliases_of_an_omitted_limit_can_rule_out_equality(self):
        def add_alias(root):
            E.SubElement(root.find('Controller/Tags'), 'Tag', Name='FirstValue',
                         TagType='Alias', AliasFor='Values[0]')

        e = self.checked(['LIM(Values[0],Dest,FirstValue)OTE(RunLatch);'],
                         types=('SINT', 'DINT', 'DINT'), values=(0, 0, 128), mutate=add_alias)
        e.memory.write('RunLatch', True)
        e.step()
        self.assertFalse(e.memory.read('RunLatch'))
        e.memory.write('Dest', 0)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'Unknown.*Values'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        e.memory.write('Values[0]', 0)
        e.step()
        self.assertTrue(e.memory.read('RunLatch'))

    def test_lim_omitted_limit_validates_its_live_index_and_later_fault_rollback(self):
        e = self.checked([
            'XIC(StartPB)LIM(Values[Index],128,128)OTE(RunLatch);',
            'CPT(SpeedCommand,100/Mask);',
        ], types=('SINT', 'DINT', 'DINT'), values=(0, 4, 0))
        memory = e.memory
        memory.write('Index', 99)
        e.step()
        self.assertFalse(memory.read('RunLatch'))
        memory.write('StartPB', True)
        for index, divisor, error in ((99, 4, 'outside bounds'), (0, 0, 'zero')):
            with self.subTest(index=index):
                memory.write('Index', index)
                memory.write('Mask', divisor)
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, error):
                    e.step()
                self.assertEqual(self.snapshot(e), before)
        memory.write('Mask', 4)
        e.step()
        self.assertTrue(memory.read('RunLatch'))
        self.assertIsNone(memory.read('Values')[0])
        memory.write('Values[0]', 127)
        e.step()
        self.assertTrue(memory.read('RunLatch'))

    def test_wide_relations_and_limits_preserve_adjacent_64_bit_values(self):
        for dtype in ('LINT', 'ULINT'):
            e = self.checked(['GRT(Source,Dest)OTE(RunLatch);', 'LIM(Dest,Source,Mask)OTE(BatchComplete);'],
                             types=(dtype,) * 3, values=(9007199254740993, 9007199254740994, 9007199254740992));e.step()
            self.assertTrue(e.memory.read('RunLatch'));self.assertTrue(e.memory.read('BatchComplete'))

    def test_known_nan_decides_direct_relations_and_lim_with_omitted_values(self):
        cases = [
            (f'{name}({args})', name == 'NEQ')
            for name in ('EQU', 'NEQ', 'LES', 'LEQ', 'GRT', 'GEQ')
            for args in ('Values[0],Source', 'Source,Values[0]')
        ] + [
            (f'LIM({args})', False) for args in
            ('Source,Values[0],Values[1]', 'Values[0],Source,Values[1]', 'Values[0],Values[1],Source')
        ]
        for dtype in ('REAL', 'LREAL'):
            for call, expected in cases:
                with self.subTest(dtype=dtype, call=call):
                    e = self.checked([f'{call}OTE(RunLatch);'], types=(dtype, 'DINT', 'DINT'))
                    e.memory.write('RunLatch', not expected)
                    e.memory.write_floating_exception('Source', float('nan'))
                    e.step()
                    self.assertEqual(e.memory.read('RunLatch'), expected)
                    self.assertEqual(e.memory.read('Values'), [None] * 3)

    def test_floating_omitted_values_require_nan_and_all_live_addresses(self):
        def add_omitted_indices(root):
            tags = root.find('./Controller/Tags')
            tag = E.SubElement(tags, 'Tag', Name='Indices', DataType='DINT', Dimensions='1', TagType='Base')
            E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'Array', DataType='DINT', Dimensions='1')

        e = self.checked([
            'XIC(StartPB)NEQ(Source,Values[Indices[0]])OTE(RunLatch);',
            'CPT(SpeedCommand,100/Mask);',
        ], types=('REAL', 'DINT', 'DINT'), values=(0, 4, 0), mutate=add_omitted_indices)
        memory = e.memory
        memory.write_floating_exception('Source', float('nan'))
        e.step()
        self.assertFalse(memory.read('RunLatch'))
        memory.write('StartPB', True)
        for index, error in ((None, 'Unknown.*Indices'), (99, 'outside bounds'), (0, 'zero')):
            with self.subTest(index=index):
                if index is not None:
                    memory.write('Indices[0]', index)
                memory.write('Mask', 0 if index == 0 else 4)
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, error):
                    e.step()
                self.assertEqual(self.snapshot(e), before)
        memory.write('Mask', 4)
        e.step()
        self.assertTrue(memory.read('RunLatch'))

        memory.write_floating_exception('Source', float('inf'))
        with self.assertRaisesRegex(ModelError, 'Unknown.*Values'):
            e.step()
        memory.write_floating_exception('Values[0]', float('inf'))
        e.step()
        self.assertFalse(memory.read('RunLatch'))

    def test_floating_relations_decide_results_from_omitted_integer_ranges(self):
        for suffix in ('', 'L'):
            zero, half, beyond_sint = (value + suffix for value in ('0.0', '0.5', '127.5'))
            for dtype, call, expected in (
                ('USINT', f'GEQ(Values[0],{zero})', True),
                ('UINT', f'LES(Values[0],{zero})', False),
                ('UDINT', f'LEQ({zero},Values[0])', True),
                ('ULINT', f'GRT({zero},Values[0])', False),
                ('SINT', f'LES(Values[0],{beyond_sint})', True),
                ('INT', f'NEQ({half},Values[0])', True),
                ('DINT', f'EQU(Values[0],{half})', False),
                ('LINT', f'NEQ({half},Values[0])', True),
            ):
                with self.subTest(precision=suffix or 'REAL', dtype=dtype, call=call):
                    e = self.checked([f'{call}OTE(RunLatch);'], types=(dtype, 'DINT', 'DINT'))
                    e.memory.write('RunLatch', not expected)
                    e.step()
                    self.assertIs(e.memory.read('RunLatch'), expected)
                    self.assertEqual(e.memory.read('Values'), [None] * 3)

    def test_floating_relations_use_rounded_integer_endpoints(self):
        for suffix in ('', 'L'):
            limit = '18446744073709551616.0' + suffix
            for name, result_at_max in (('LES', False), ('EQU', True), ('NEQ', False)):
                with self.subTest(precision=suffix or 'REAL', name=name):
                    e = self.checked([f'LEQ(Values[0],{limit})OTE(BatchComplete);',
                                      f'XIC(StartPB){name}(Values[0],{limit})OTE(RunLatch);'],
                                     types=('ULINT', 'DINT', 'DINT'))
                    e.step()
                    self.assertTrue(e.memory.read('BatchComplete'))
                    e.memory.write('StartPB', True)
                    before = self.snapshot(e)
                    with self.assertRaisesRegex(ModelError, 'Unknown.*Values'):
                        e.step()
                    self.assertEqual(self.snapshot(e), before)
                    e.memory.write('Values[0]', (1 << 64) - 1)
                    e.step()
                    self.assertIs(e.memory.read('RunLatch'), result_at_max)

    def test_floating_integer_range_keeps_bounds_and_late_fault_rollback(self):
        e = self.checked(['XIC(StartPB)GEQ(Values[Index],Mask)OTE(RunLatch);',
                          'CPT(SpeedCommand,100/Dest);'],
                         types=('UINT', 'LREAL', 'DINT'), values=(0, 0, 4))
        memory = e.memory
        e.step()
        self.assertFalse(memory.read('RunLatch'))
        memory.write('StartPB', True)
        for index, divisor, message in ((99, 4, 'outside bounds'), (0, 0, 'zero')):
            with self.subTest(index=index):
                memory.write('Index', index)
                memory.write('Dest', divisor)
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, message):
                    e.step()
                self.assertEqual(self.snapshot(e), before)
        memory.write('Dest', 4)
        e.step()
        self.assertTrue(memory.read('RunLatch'))
        memory.write('Mask', 1)
        with self.assertRaisesRegex(ModelError, 'Unknown.*Values'):
            e.step()
        memory.write('Values[0]', 0)
        e.step()
        self.assertFalse(memory.read('RunLatch'))

    def test_floating_lim_decides_normal_and_reversed_bounds_for_one_omitted_integer(self):
        cases = (
            (('-128.0', 'Values[0]', '127.0'), True),
            (('128.0', 'Values[0]', '-129.0'), False),
            (('0.25', 'Values[0]', '0.75'), False),
            (('0.75', 'Values[0]', '0.25'), True),
            (('Values[0]', '128.0', '129.0'), True),
            (('Values[0]', '128.0', '127.0'), False),
            (('Values[0]', '0.25', '0.75'), True),
            (('Values[0]', '0.75', '0.25'), False),
            (('128.0', '129.0', 'Values[0]'), True),
            (('128.0', '127.5', 'Values[0]'), False),
            (('0.25', '0.75', 'Values[0]'), True),
            (('0.75', '0.25', 'Values[0]'), False),
        )
        for suffix in ('', 'L'):
            for args, expected in cases:
                operands = ','.join(arg if arg.startswith('Values') else arg + suffix for arg in args)
                with self.subTest(operands=operands):
                    e = self.checked([f'LIM({operands})OTE(RunLatch);'], types=('SINT', 'DINT', 'DINT'))
                    e.memory.write('RunLatch', not expected)
                    e.step()
                    self.assertIs(e.memory.read('RunLatch'), expected)
                    self.assertEqual(e.memory.read('Values'), [None] * 3)

    def test_floating_lim_requires_value_at_a_rounded_wide_endpoint(self):
        for suffix in ('', 'L'):
            edge = '18446744073709551616.0' + suffix
            with self.subTest(precision=suffix or 'REAL'):
                e = self.checked([f'LIM({edge},Values[0],{edge})OTE(RunLatch);'],
                                 types=('ULINT', 'DINT', 'DINT'))
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, 'Unknown.*Values'):
                    e.step()
                self.assertEqual(self.snapshot(e), before)
                e.memory.write('Values[0]', (1 << 64) - 1)
                e.step()
                self.assertTrue(e.memory.read('RunLatch'))

    def test_floating_lim_checks_live_addresses_and_interior_values(self):
        e = self.checked(['XIC(StartPB)LIM(0.75L,Values[Index],Mask)OTE(RunLatch);',
                          'CPT(SpeedCommand,100/Dest);'],
                         types=('SINT', 'LREAL', 'DINT'), values=(0, 0.5, 4))
        memory = e.memory
        e.step()
        self.assertFalse(memory.read('RunLatch'))
        memory.write('StartPB', True)
        for index, divisor, message in ((99, 4, 'outside bounds'), (0, 0, 'zero')):
            with self.subTest(index=index):
                memory.write('Index', index)
                memory.write('Dest', divisor)
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, message):
                    e.step()
                self.assertEqual(self.snapshot(e), before)
        memory.write('Dest', 4)
        e.step()
        self.assertTrue(memory.read('RunLatch'))
        memory.write('Mask', -0.5)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'Unknown.*Values'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        memory.write('Values[0]', 0)
        e.step()
        self.assertFalse(memory.read('RunLatch'))

    def test_floating_lim_accepts_omitted_test_at_either_shared_endpoint(self):
        def add_alias(root):
            E.SubElement(root.find('./Controller/Tags'), 'Tag', Name='FirstValue',
                         TagType='Alias', AliasFor='Values[0]')

        e = self.checked([
            'XIC(StartPB)LIM(FirstValue,Values[Index],-2.0)OTE(RunLatch);',
            'XIC(StartPB)LIM(2.0L,Values[Index],FirstValue)OTE(BatchComplete);',
            'CPT(SpeedCommand,100/Mask);',
        ], types=('SINT', 'DINT', 'DINT'), values=(0, 4, 0), mutate=add_alias)
        memory = e.memory
        e.step()
        self.assertFalse(memory.read('RunLatch'))
        memory.write('StartPB', True)
        for index, divisor, message in ((99, 4, 'outside bounds'), (0, 0, 'zero'), (1, 4, 'Unknown')):
            with self.subTest(index=index):
                memory.write('Index', index)
                memory.write('Mask', divisor)
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, message):
                    e.step()
                self.assertEqual(self.snapshot(e), before)
        memory.write('Index', 0)
        e.step()
        self.assertTrue(memory.read('RunLatch'))
        self.assertTrue(memory.read('BatchComplete'))
        self.assertEqual(memory.read('Values'), [None] * 3)

    def test_floating_lim_shared_omitted_limits_use_promoted_equality(self):
        for dtype in ('REAL', 'LREAL'):
            with self.subTest(dtype=dtype):
                e = self.checked(['LIM(Values[0],Mask,Values[Index])OTE(RunLatch);'],
                                 types=('ULINT', dtype, 'DINT'), values=(0, 0.5, 0))
                memory = e.memory
                memory.write('Index', 0)
                memory.write('RunLatch', True)
                e.step()
                self.assertFalse(memory.read('RunLatch'))
                memory.write('Mask', 1 << 64)
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, 'Unknown'):
                    e.step()
                self.assertEqual(self.snapshot(e), before)
                memory.write('Values[0]', (1 << 64) - 1)
                e.step()
                self.assertTrue(memory.read('RunLatch'))

    def test_floating_lim_needs_values_for_distinct_cells_and_shared_floating_cells(self):
        for call, dtype in (('LIM(Values[0],128.0,Values[1])', 'SINT'),
                            ('LIM(Values[0],Values[0],0.0L)', 'REAL')):
            with self.subTest(call=call):
                e = self.checked([f'{call}OTE(RunLatch);'], types=(dtype, 'DINT', 'DINT'))
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, 'Unknown'):
                    e.step()
                self.assertEqual(self.snapshot(e), before)

    def test_program_local_alias_array_references(self):
        def alias(root):
            tags = root.find('./Controller/Programs/Program/Tags')
            E.SubElement(tags, 'Tag', Name='View', DataType='DINT', TagType='Alias', AliasFor='Values')
        e = self.checked(['XIC(StartPB)MEQ(View[Index],15,7)OTE(RunLatch);'], mutate=alias)
        e.step();e.memory.write('StartPB', True);e.memory.write('Index', 0);e.memory.write('Values[0]', 7)
        e.step();self.assertTrue(e.memory.read('RunLatch'))

    def test_comparison_operands_remain_read_only_and_downstream_contacts_work(self):
        def constant(root):root.find('./Controller/Tags/Tag[@Name="Source"]').set('Constant', 'true')
        e = self.checked(['MEQ(Source,Mask,Dest)GEQ(Source,Dest)LIM(0,Source,10)OTE(RunLatch);'], mutate=constant)
        before = tuple(e.memory.read(t) for t in ('Source', 'Mask', 'Dest'));e.step()
        self.assertTrue(e.memory.read('RunLatch'));self.assertEqual(tuple(e.memory.read(t) for t in ('Source', 'Mask', 'Dest')), before)
        e.memory.write('Dest', 8);e.step();self.assertFalse(e.memory.read('RunLatch'))

    def test_type_shape_bad_indices_and_wide_profile_rejection(self):
        for text in ('MEQ(TRUE,1,1)', 'MEQ(1.0,1,1)', 'MEQ(Values,1,1)', 'MEQ(16#100000000,1,1)',
                     'LIM(0,StartPB,10)', 'EQU(Values,7)', 'EQU(Values[999],7)'):
            self.assertTrue(self.engine(['AFI()' + text + 'OTE(RunLatch);']).blockers, text)
        for types in (('LINT', 'REAL', 'LINT'), ('USINT', 'BOOL', 'USINT')):
            self.assertTrue(self.engine(types=types).blockers)

    def test_later_unknown_comparison_rolls_back_prior_writes_coils_and_time(self):
        e = self.checked(['MOV(99,SpeedCommand);', 'MEQ(Source,Mask,Dest)OTE(RunLatch);', 'LIM(0,Values[0],10)OTE(BatchComplete);'])
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'Unknown'):e.step()
        self.assertEqual(self.snapshot(e), before)
        e.memory.write('Values[0]', 5);e.step();self.assertTrue(e.memory.read('BatchComplete'))

    def test_aoi_inout_local_comparisons_and_binding_rollback(self):
        import test_aoi_queues as queues
        fixture = queues.AOIQueueTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        def logic(root):
            queues.logic(root, ['MEQ(Buffer[Index],0,Stack[0])LIM(0,Stack[1],10)OTE(EnableOut);'])
            queues.logic(root, ['AFI()MEQ(Buffer[Index],0,Stack[0])LIM(0,Stack[1],10)OTE(EnableOut);'], name='EnableInFalse')
        e = fixture.checked(logic);e.step();e.memory.write('EnabledB', False);e.memory.write('IndexB', 999);e.step()
        e.memory.write('EnabledB', True);before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before)
        e.memory.write('IndexB', 2);e.step()

    def test_other_profiles_and_string_comparisons_keep_their_paths(self):
        def old(root):root.find('Controller').set('ProcessorType', '1756-L75')
        e = self.checked(mutate=old);e.step();self.assertTrue(e.memory.read('RunLatch'))
        self.assertFalse(e.report()['numeric_comparisons']['available'])
        report = self.checked().report()['numeric_comparisons']
        self.assertEqual(set(report['instructions']),
                         {'EQU','NEQ','LES','LEQ','GRT','GEQ','LIM','MEQ','ISNAN','ISINF'})
        self.assertFalse(report['native_runtime_parity'])
