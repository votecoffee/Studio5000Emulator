"""Exercise tagless FBD function nodes through L5X admission and scanning."""

import math
import operator
import struct
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'FBDFunctionLab.L5X'
LOGIC_SAMPLE = SAMPLE.with_name('FBDLogicFunctionLab.L5X')
ADVANCED_SAMPLE = SAMPLE.with_name('FBDAdvancedFunctionLab.L5X')


class FBDFunctionTests(unittest.TestCase):
    def lab(self, edit=None, *, sample=SAMPLE):
        if edit is None:
            return Engine(Project(sample))
        root = ET.parse(sample)
        edit(root, *root.findall('.//FBDContent/Sheet'))
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / sample.name
        root.write(path, encoding='utf-8', xml_declaration=True)
        return Engine(Project(path))

    def test_cross_sheet_promotion_and_pin_trace(self):
        engine = self.lab()
        self.assertEqual(engine.blockers, [])
        self.assertEqual(engine.trace, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('Batches'), 3)
        self.assertEqual(engine.memory.read('AdjustedBatches'), 3.5)
        self.assertIs(engine.memory.read('AtTarget'), False)
        calls = [(visit['detail'], visit['pin_samples']['Dest']) for visit in engine.trace]
        self.assertEqual(calls, [('DIV_F', {'type': 'DINT', 'value': 3}),
                                 ('GRT_F', {'type': 'BOOL', 'value': True}),
                                 ('ADD_F', {'type': 'ULINT', 'value': '9007199254740994'}),
                                 ('ADD_F', {'type': 'REAL', 'value': 3.5}),
                                 ('GEQ_F', {'type': 'BOOL', 'value': False})])
        self.assertEqual(engine.project.instruction_counts['ADD_F'], 2)
        graph = engine.project.routines['mainprogram/batchmath'].diagram
        self.assertTrue(all('operand' not in node for node in graph['nodes'] if node['kind'] == 'Function'))
        engine.memory.write('RawCount', 19)
        engine.step(10)
        self.assertIs(engine.memory.read('AtTarget'), True)

    def test_tagless_comparisons_accept_nan_and_infinity_on_wide_input(self):
        for name, expected in (
                ('EQU_F', (False, False, False)),
                ('NEQ_F', (True, True, True)),
                ('GRT_F', (False, True, False)),
                ('GEQ_F', (False, True, False)),
                ('LES_F', (False, False, True)),
                ('LEQ_F', (False, False, True))):
            def edit(root, sheet):
                tag = ET.SubElement(root.find('Controller/Tags'), 'Tag',
                                    Name='WideInput', TagType='Base', DataType='LREAL')
                ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                              'DataValue', DataType='LREAL', Value='0')
                sheet.find('Function[@ID="10"]').set('Type', name)
                sheet.find('IRef[@ID="1"]').set('Operand', 'WideInput')
                sheet.find('IRef[@ID="2"]').set('Operand', '1.0')
                sheet.remove(sheet.find('Wire[@FromID="10"]'))
                sheet.find('Wire[@FromID="11"]').set('FromID', '10')
                for wire in sheet.findall('Wire'):
                    if wire.get('ToID') == '11':
                        sheet.remove(wire)
                sheet.remove(sheet.find('Function[@ID="11"]'))

            with self.subTest(name=name):
                engine = self.lab(edit, sample=LOGIC_SAMPLE)
                self.assertEqual(engine.blockers, [])
                key, parts, _ = engine.memory.resolve('WideInput')
                for value, result in zip((math.nan, math.inf, -math.inf), expected, strict=True):
                    engine.memory.store(key, parts, value)
                    engine.step(10)
                    visit = next(row for row in engine.trace if row['number'] == '10')
                    self.assertEqual(visit['pin_samples']['Dest'], {'type': 'BOOL', 'value': result})

    def test_integer_arithmetic_reuses_operand_order_and_truncation(self):
        for name, result in (('ADD_F', -9), ('SUB_F', -17), ('MUL_F', -52), ('DIV_F', -3), ('MOD_F', -1)):
            def edit(_, first, *_sheets):
                first.find('Function').set('Type', name)
                first.find('IRef[@ID="1"]').set('Operand', '-13')
                first.find('IRef[@ID="2"]').set('Operand', '4')
            with self.subTest(name=name):
                engine = self.lab(edit)
                self.assertEqual(engine.blockers, [])
                engine.step(10)
                self.assertEqual(engine.memory.read('Batches'), result)

    def test_mod_function_zero_divisor_publishes_typed_zero_and_minor_fault(self):
        def edit(_, first, second, *_sheets):
            first.find('Function[@ID="10"]').set('Type', 'MOD_F')
            second.find('Function[@ID="10"]').set('Type', 'MOD_F')

        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('UnitsPerBatch', 0)
        engine.memory.write('Calibration', -0.0)
        engine.step(10)
        self.assertEqual(engine.memory.read('Batches'), 0)
        self.assertEqual(engine.memory.read('AdjustedBatches'), 0.0)
        self.assertEqual(engine._minor_fault_records['mainprogram'].code, 4)
        results = [row['pin_samples']['Dest'] for row in engine.trace if row.get('detail') == 'MOD_F']
        self.assertEqual(results, [{'type': 'DINT', 'value': 0}, {'type': 'REAL', 'value': 0.0}])

    def test_div_function_zero_divisor_preserves_typed_dividends(self):
        def edit(_, first, second, third):
            second.find('Function[@ID="10"]').set('Type', 'DIV_F')
            third.find('Function[@ID="35"]').set('Type', 'DIV_F')
            third.find('IRef[@ID="34"]').set('Operand', '0')

        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('UnitsPerBatch', 0)
        engine.memory.write('Calibration', -0.0)
        engine.step(10)
        self.assertEqual(engine.memory.read('Batches'), 13)
        self.assertEqual(engine.memory.read('AdjustedBatches'), 13.0)
        self.assertEqual(engine.memory.read('NextLifetimeCount'), 9007199254740993)
        self.assertIs(engine.memory.read('AtTarget'), True)
        self.assertEqual(engine._minor_fault_records['mainprogram'].code, 4)
        results = [row['pin_samples']['Dest'] for row in engine.trace if row.get('detail') == 'DIV_F']
        self.assertCountEqual(results, [{'type': 'DINT', 'value': 13},
                                        {'type': 'REAL', 'value': 13.0},
                                        {'type': 'ULINT', 'value': '9007199254740993'}])

    def test_unary_function_uses_single_pins_and_dint_result(self):
        for name, raw, expected in (('ABS_F', 13, 13), ('ABS_F', -13, 13), ('NEG_F', 13, -13)):
            def edit(_, first, *_sheets):
                first.find('Function').set('Type', name)
                first.remove(first.find('Wire[@FromID="2"]'))
                del first.find('Wire[@FromID="1"]').attrib['ToParam']
                del first.find('Wire[@ToID="20"]').attrib['FromParam']
            with self.subTest(name=name, raw=raw):
                engine = self.lab(edit)
                self.assertEqual(engine.blockers, [])
                engine.memory.write('RawCount', raw)
                engine.step(10)
                self.assertEqual(engine.memory.read('Batches'), expected)

    def test_arithmetic_promotion_preserves_wide_integer_and_binary64_results(self):
        for operation, left, right, dtype, expected in (
            ('SUB_F', '9007199254740993L', '9007199254740992L', 'LINT', 1),
            ('MUL_F', '3U', '7', 'UDINT', 21),
            ('DIV_F', '-9007199254740995L', '2', 'LINT', -4503599627370497),
            ('MOD_F', '-9007199254740995L', '2', 'LINT', -1),
            ('SUB_F', '1.0000000000000002L', '1.0', 'LREAL', 2 ** -52),
        ):
            def edit(root, _first, _second, wide):
                destination = root.find('.//Tag[@Name="NextLifetimeCount"]')
                destination.set('DataType', dtype)
                destination.find('./Data/DataValue').set('DataType', dtype)
                wide.find('Function[@ID="35"]').set('Type', operation)
                wide.find('IRef[@ID="34"]').set('Operand', right)
                ET.SubElement(wide, 'IRef', ID='37', Operand=left)
                wide.find('Wire[@ToID="35"][@ToParam="SourceA"]').set('FromID', '37')

            with self.subTest(operation=operation, dtype=dtype):
                engine = self.lab(edit)
                self.assertEqual(engine.blockers, [])
                engine.step(10)
                self.assertEqual(engine.memory.read('NextLifetimeCount'), expected)

    def test_wide_result_overflow_rolls_back_the_advance(self):
        engine = self.lab()
        engine.step(10)
        engine.memory.write('LifetimeCount', 2**64 - 1)
        engine.memory.write('RawCount', 19)
        with self.assertRaisesRegex(ModelError, 'ULINT overflow'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('Batches'), 3)
        self.assertEqual(engine.memory.read('NextLifetimeCount'), 9007199254740994)

    def test_unary_arithmetic_keeps_the_declared_fbd_result_type(self):
        for name, source_type, result_type, value, expected in (
            ('ABS_F', 'INT', 'INT', -13, 13),
            ('NEG_F', 'INT', 'DINT', -32768, 32768),
            ('NEG_F', 'LINT', 'LINT', 2**53 + 1, -2**53 - 1),
        ):
            def edit(root, first, calibration, _wide):
                for tag_name, dtype in (('RawCount', source_type), ('Batches', result_type)):
                    tag = root.find(f'.//Tag[@Name="{tag_name}"]')
                    tag.set('DataType', dtype)
                    tag.find('./Data/DataValue').set('DataType', dtype)
                # Read the test result on this sheet only; the downstream
                # calibration requires the original lab's DINT input.
                connector = first.find('OCon')
                first.remove(first.find(f'Wire[@ToID="{connector.get("ID")}"]'))
                first.remove(connector)
                root.find('.//FBDContent').remove(calibration)
                first.find('Function').set('Type', name)
                first.remove(first.find('IRef[@ID="2"]'))
                first.remove(first.find('Wire[@FromID="2"]'))
                first.find('Wire[@FromID="1"]').set('ToParam', 'Source')

            with self.subTest(name=name, source_type=source_type):
                engine = self.lab(edit)
                self.assertEqual(engine.blockers, [])
                engine.memory.write('RawCount', value)
                engine.step(10)
                self.assertEqual(engine.memory.read('Batches'), expected)

    def test_comparisons_use_promoted_sources_and_bool_outputs(self):
        expected = {'EQU_F': False, 'NEQ_F': True, 'LES_F': True,
                    'LEQ_F': True, 'GRT_F': False, 'GEQ_F': False}
        for name, result in expected.items():
            with self.subTest(name=name):
                engine = self.lab(lambda root, first, second, *_: second.find('Function[@ID="11"]').set('Type', name))
                self.assertEqual(engine.blockers, [])
                engine.step(10)
                self.assertIs(engine.memory.read('AtTarget'), result)

    def test_wide_integer_comparison_preserves_adjacent_values_and_pin_samples(self):
        engine = self.lab()
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertIs(engine.memory.read('BeyondLifetimeTarget'), True)
        visit = next(row for row in engine.trace if row['detail'] == 'GRT_F')
        self.assertEqual(visit['pin_samples']['SourceA'], {'type': 'ULINT', 'value': '9007199254740993'})
        self.assertEqual(visit['pin_samples']['SourceB'], {'type': 'LINT', 'value': '9007199254740992'})
        engine.memory.write('LifetimeCount', 2**53)
        engine.step(10)
        self.assertIs(engine.memory.read('BeyondLifetimeTarget'), False)
        engine.memory.write('LifetimeTarget', -1)
        with self.assertRaisesRegex(ModelError, 'ULINT overflow'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 2)
        self.assertIs(engine.memory.read('BeyondLifetimeTarget'), False)

    def test_comparison_overloads_narrow_and_binary64_inputs(self):
        for left, right, expected in (
            ('LifetimeCount', '1.0000000000000002L', True),
            ('LifetimeTarget', '9007199254740992.0L', False),
            ('NarrowCount', '-32769', True),
        ):
            def edit(root, _first, _second, wide):
                tags = root.find('./Controller/Tags')
                narrow = ET.SubElement(tags, 'Tag', Name='NarrowCount', TagType='Base', DataType='INT')
                ET.SubElement(ET.SubElement(narrow, 'Data', Format='Decorated'),
                              'DataValue', DataType='INT', Value='-32768')
                ET.SubElement(wide, 'IRef', ID='37', Operand=left)
                wide.find('Wire[@ToID="32"][@ToParam="SourceA"]').set('FromID', '37')
                wide.find('IRef[@ID="31"]').set('Operand', right)

            with self.subTest(left=left, right=right):
                engine = self.lab(edit)
                self.assertEqual(engine.blockers, [])
                engine.step(10)
                self.assertIs(engine.memory.read('BeyondLifetimeTarget'), expected)

    def test_wide_limit_reuses_inclusive_reversed_range(self):
        def edit(_, sheet):
            sheet.find('IRef[@ID="5"]').set('Operand', '9007199254740995L')
            sheet.find('IRef[@ID="6"]').set('Operand', '9007199254740994L')
            sheet.find('IRef[@ID="7"]').set('Operand', '9007199254740993L')

        engine = self.lab(edit, sample=LOGIC_SAMPLE)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        visit = next(row for row in engine.trace if row['detail'] == 'LIM_F')
        self.assertEqual(visit['pin_samples']['Dest'], {'type': 'BOOL', 'value': False})

    def test_tagless_limit_accepts_nan_and_signed_infinity_in_each_typed_pin(self):
        def edit(root, sheet):
            tags = root.find('./Controller/Tags')
            for ident, name, dtype, initial in (
                    ('5', 'LimitLow', 'REAL', '2'), ('7', 'LimitHigh', 'LREAL', '8')):
                tag = ET.SubElement(tags, 'Tag', Name=name, DataType=dtype, TagType='Base')
                ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                              'DataValue', DataType=dtype, Value=initial)
                sheet.find(f'IRef[@ID="{ident}"]').set('Operand', name)

        engine = self.lab(edit, sample=LOGIC_SAMPLE)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('StatusWord', 5)
        for ref, initial, infinite, matches in (
                ('LimitLow', 2, -math.inf, True),
                ('SampleValue', 5, math.inf, False),
                ('LimitHigh', 8, math.inf, True)):
            with self.subTest(ref=ref):
                key, parts, _ = engine.memory.resolve(ref)
                engine.memory.store(key, parts, math.nan)
                engine.step(10)
                self.assertFalse(engine.memory.read('Accepted'))
                engine.memory.store(key, parts, infinite)
                engine.step(10)
                self.assertIs(engine.memory.read('Accepted'), matches)
                engine.memory.write(ref, initial)

    def test_logic_sample_chains_word_limit_and_boolean_types(self):
        engine = self.lab(sample=LOGIC_SAMPLE)
        self.assertEqual(engine.blockers, [])
        for word, sample, inhibited, expected in (
                (5, 2.0, False, True), (5, 8.0, False, True), (1, 6.0, False, False),
                (5, 8.25, False, False), (5, 6.0, True, False), (5, 6.0, False, True)):
            with self.subTest(word=word, sample=sample, inhibited=inhibited):
                engine.memory.write('StatusWord', word)
                engine.memory.write('SampleValue', sample)
                engine.memory.write('Inhibit', inhibited)
                engine.step(10)
                self.assertIs(engine.memory.read('Accepted'), expected)
                visits = {visit['number']: visit['pin_samples'] for visit in engine.trace}
                self.assertEqual(visits['10']['Dest']['type'], 'DINT')
                self.assertEqual(visits['11']['Dest']['type'], 'BOOL')
                self.assertEqual(visits['15']['Out'], {'type': 'BOOL', 'value': expected})

    def test_each_boolean_gate_truth_table(self):
        for name, boolean in (('BAND_F', operator.and_), ('BOR_F', operator.or_), ('BXOR_F', operator.xor)):
            engine = self.lab(lambda root, sheet: sheet.find('Function[@ID="13"]').set('Type', name),
                              sample=LOGIC_SAMPLE)
            self.assertEqual(engine.blockers, [])
            for word, sample in ((0, 0.0), (0, 6.0), (4, 0.0), (4, 6.0)):
                with self.subTest(name=name, word=word, sample=sample):
                    engine.memory.write('StatusWord', word)
                    engine.memory.write('SampleValue', sample)
                    engine.step(10)
                    self.assertIs(engine.memory.read('Accepted'), boolean(word == 4, sample == 6.0))

    def test_bitwise_functions_preserve_signed_dint_patterns(self):
        for name, result in (('AND_F', 7), ('OR_F', -1), ('XOR_F', -8), ('NOT_F', 0)):
            def edit(_, sheet):
                sheet.find('Function[@ID="10"]').set('Type', name)
                if name == 'NOT_F':
                    sheet.remove(sheet.find('Wire[@FromID="2"]'))
                    sheet.find('Wire[@FromID="1"]').set('ToParam', 'Source')
            with self.subTest(name=name):
                engine = self.lab(edit, sample=LOGIC_SAMPLE)
                self.assertEqual(engine.blockers, [])
                engine.memory.write('StatusWord', -1)
                engine.step(10)
                visit = next(visit for visit in engine.trace if visit['number'] == '10')
                self.assertEqual(visit['pin_samples']['Dest'], {'type': 'DINT', 'value': result})

    def test_unsigned_and_mixed_width_bitwise_results(self):
        for name, expected in (
            ('AND_F', 0),
            ('OR_F', (1 << 63) + 255),
            ('XOR_F', (1 << 63) + 255),
            ('NOT_F', (1 << 63) - 1),
        ):
            def edit(_, sheet):
                sheet.find('Function[@ID="33"]').set('Type', name)
                if name == 'NOT_F':
                    sheet.remove(sheet.find('Wire[@FromID="31"]'))
                    sheet.find('Wire[@FromID="30"]').set('ToParam', 'Source')

            with self.subTest(name=name):
                engine = self.lab(edit, sample=LOGIC_SAMPLE)
                self.assertEqual(engine.blockers, [])
                engine.step(10)
                self.assertEqual(engine.memory.read('CombinedStatus'), expected)
                visit = next(row for row in engine.trace if row['number'] == '33')
                self.assertEqual(visit['pin_samples']['Dest'], {'type': 'ULINT', 'value': str(expected)})
                self.assertIs(engine.memory.read('HighStatusSet'), bool(expected & (1 << 63)))

    def test_floating_bitwise_functions_round_and_return_integer_patterns(self):
        cases = (
            ('AND_F', 'SampleValue', '7', 2.5, 'DINT', 2),
            ('OR_F', 'SampleValue', '16#0000_0001', 3.5, 'DINT', 5),
            ('XOR_F', 'WideFloat', 'SampleValue', 4294967296.5, 'LINT', '8589934591'),
            ('NOT_F', 'WideFloat', None, -2.5, 'LINT', '1'),
        )
        for name, source, other, value, dtype, expected in cases:
            def edit(root, sheet):
                tags = root.find('Controller/Tags')
                tag = ET.SubElement(tags, 'Tag', Name='WideFloat', DataType='LREAL', TagType='Base')
                ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                              'DataValue', DataType='LREAL', Value='0')
                sheet.find('Function[@ID="10"]').set('Type', name)
                sheet.find('IRef[@ID="1"]').set('Operand', source)
                if other is None:
                    sheet.remove(sheet.find('Wire[@FromID="2"]'))
                    sheet.find('Wire[@FromID="1"]').set('ToParam', 'Source')
                else:
                    sheet.find('IRef[@ID="2"]').set('Operand', other)

            with self.subTest(name=name):
                engine = self.lab(edit, sample=LOGIC_SAMPLE)
                self.assertEqual(engine.blockers, [])
                engine.memory.write('SampleValue', -1.0)
                engine.memory.write(source, value)
                engine.step(10)
                visit = next(row for row in engine.trace if row['number'] == '10')
                self.assertEqual(visit['pin_samples']['Dest'], {'type': dtype, 'value': expected})

    def test_floating_bitwise_input_range_fault_rolls_back_scan(self):
        def edit(_, sheet):
            sheet.find('IRef[@ID="1"]').set('Operand', 'SampleValue')

        engine = self.lab(edit, sample=LOGIC_SAMPLE)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        trace = engine.trace
        engine.memory.write('SampleValue', float(2**31))
        with self.assertRaisesRegex(ModelError, 'DINT overflow'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.trace, trace)

    def test_wide_masked_compare_zero_fills_narrow_operand(self):
        def edit(_, sheet):
            source = sheet.find('Wire[@ToID="35"][@ToParam="Source"]')
            source.set('FromID', '31')
            del source.attrib['FromParam']

        engine = self.lab(edit, sample=LOGIC_SAMPLE)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertIs(engine.memory.read('HighStatusSet'), False)

    def test_narrow_not_zero_extends_before_complementing(self):
        def edit(_, sheet):
            sheet.find('Function[@ID="10"]').set('Type', 'NOT_F')
            sheet.find('Wire[@FromID="1"]').set('FromID', '31')
            sheet.find('Wire[@ToID="10"][@ToParam="SourceA"]').set('ToParam', 'Source')
            sheet.remove(sheet.find('Wire[@FromID="2"]'))

        engine = self.lab(edit, sample=LOGIC_SAMPLE)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        visit = next(row for row in engine.trace if row['number'] == '10')
        self.assertEqual(visit['pin_samples']['Dest'], {'type': 'DINT', 'value': -256})

    def test_limit_reuses_reversed_limit_selection(self):
        def edit(_, sheet):
            sheet.find('IRef[@ID="5"]').set('Operand', '8')
            sheet.find('IRef[@ID="7"]').set('Operand', '2.0')
        engine = self.lab(edit, sample=LOGIC_SAMPLE)
        self.assertEqual(engine.blockers, [])
        for sample, expected in ((2.0, True), (6.0, False), (8.0, True)):
            engine.memory.write('SampleValue', sample)
            engine.step(10)
            self.assertIs(engine.memory.read('Accepted'), expected)

    def test_advanced_lab_keeps_real_lreal_and_lint_results(self):
        engine = self.lab(sample=ADVANCED_SAMPLE)
        self.assertEqual(engine.blockers, [])
        self.assertEqual(engine.trace, [])
        engine.memory.write('CounterSample', -5000000000.75)
        engine.step(10)
        self.assertEqual(engine.memory.read('SineValue'), 0.5)
        self.assertEqual(engine.memory.read('Root'), 4.0)
        self.assertEqual(engine.memory.read('WholeCounter'), -5000000000)
        self.assertEqual(engine.memory.read('WidePower'), 12157665459056928801)
        self.assertEqual(engine.memory.read('WideRoot'), 3486784401)
        trn = next(row for row in engine.trace if row['detail'] == 'TRN_F')
        self.assertEqual(trn['pin_samples']['Dest'], {'type': 'LINT', 'value': '-5000000000'})

    def test_tagless_truncation_reports_nonfinite_source_and_destination(self):
        engine = self.lab(sample=ADVANCED_SAMPLE)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('CounterSample', -4.75)
        engine.step(10)
        for value in (math.inf, -math.inf, math.nan):
            with self.subTest(value=value):
                engine.memory.write_floating_exception('CounterSample', value)
                with self.assertRaisesRegex(ModelError, 'FBD TRN_F Source: Nonfinite LREAL cannot be stored in LINT'):
                    engine.step(10)
                self.assertEqual(engine.memory.read('WholeCounter'), -4)
                self.assertEqual(engine.scan_count, 1)

    def test_advanced_unary_functions_keep_binary64_precision(self):
        for name, source, result in (
                ('LN_F', 1.0000000000000002, math.log(1.0000000000000002)),
                ('LOG_F', 1000, 3.0), ('DEG_F', math.pi, 180.0), ('RAD_F', 90, math.pi / 2),
                ('SIN_F', math.pi / 6, 0.5), ('COS_F', math.pi / 3, 0.5),
                ('TAN_F', math.pi / 4, 1.0), ('ASN_F', 0.5, math.pi / 6),
                ('ACS_F', 0.5, math.pi / 3), ('ATN_F', 1, math.pi / 4)):
            def edit(_, sheet):
                sheet.find('Function[@ID="12"]').set('Type', name)
                sheet.find('Wire[@ToID="12"]').set('ToParam', 'Source')
            with self.subTest(name=name):
                engine = self.lab(edit, sample=ADVANCED_SAMPLE)
                self.assertEqual(engine.blockers, [])
                engine.memory.write('Amplitude', source)
                engine.step(10)
                self.assertTrue(math.isclose(engine.memory.read('Root'), result, rel_tol=1e-14, abs_tol=0))
                visit = next(row for row in engine.trace if row['number'] == '12')
                self.assertEqual(visit['pin_samples']['Dest']['type'], 'LREAL')

    def test_atan2_reads_y_before_x_and_preserves_lreal(self):
        def edit(_, sheet):
            sheet.find('Function[@ID="12"]').set('Type', 'ATAN2_F')
            sheet.find('Wire[@ToID="12"]').set('ToParam', 'SourceY')
            ET.SubElement(sheet, 'IRef', ID='46', Operand='-1')
            ET.SubElement(sheet, 'Wire', FromID='46', ToID='12', ToParam='SourceX')

        engine = self.lab(edit, sample=ADVANCED_SAMPLE)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Amplitude', 1)
        engine.step()
        self.assertEqual(engine.memory.read('Root'), 3 * math.pi / 4)
        visit = next(row for row in engine.trace if row['number'] == '12')
        self.assertEqual(visit['pin_samples']['Dest']['type'], 'LREAL')

    def test_root_and_power_preserve_integer_results_and_exact_pin_samples(self):
        for name, source, exponent, source_type, dest_type, expected in (
                ('SQR_F', -3, None, 'DINT', 'DINT', 2),
                ('SQR_F', 65535, None, 'UINT', 'DINT', 256),
                ('SQR_F', 2**32 - 1, None, 'UDINT', 'UDINT', 65536),
                ('SQR_F', 2**64 - 1, None, 'ULINT', 'ULINT', 2**32),
                ('XPY_F', -2, 3, 'DINT', 'DINT', -8),
                ('XPY_F', 3, 39, 'LINT', 'LINT', 4052555153018976267)):
            def edit(root, sheet):
                for ref, dtype in (('Amplitude', source_type), ('Root', dest_type)):
                    tag = root.find(f'./Controller/Tags/Tag[@Name="{ref}"]')
                    tag.set('DataType', dtype)
                    stored = tag.find('./Data/DataValue')
                    stored.set('DataType', dtype)
                    stored.set('Value', '0')
                sheet.find('Function[@ID="12"]').set('Type', name)
                if exponent is not None:
                    ET.SubElement(sheet, 'IRef', ID='33', Operand=str(exponent))
                    ET.SubElement(sheet, 'Wire', FromID='33', ToID='12', ToParam='SourceB')
            with self.subTest(name=name, source_type=source_type):
                engine = self.lab(edit, sample=ADVANCED_SAMPLE)
                self.assertEqual(engine.blockers, [])
                engine.memory.write('Amplitude', source)
                engine.step(10)
                self.assertEqual(engine.memory.read('Root'), expected)
                visit = next(row for row in engine.trace if row['number'] == '12')
                display = str(expected) if dest_type in ('LINT', 'ULINT') else expected
                self.assertEqual(visit['pin_samples']['Dest'], {'type': dest_type, 'value': display})

    def test_advanced_real_function_rounds_ulint_input_directly_to_binary32(self):
        def edit(root, sheet):
            result = root.find('./Controller/Tags/Tag[@Name="Root"]')
            result.set('DataType', 'REAL')
            result.find('./Data/DataValue').set('DataType', 'REAL')
            sheet.find('Function[@ID="12"]').set('Type', 'SIN_F')
            sheet.find('IRef[@ID="2"]').set('Operand', f'{2**63 + 2**39 + 1}UL')
            sheet.find('Wire[@ToID="12"]').set('ToParam', 'Source')

        engine = self.lab(edit, sample=ADVANCED_SAMPLE)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        expected = math.sin(2**63 + 2**40)
        self.assertEqual(engine.memory.read('Root'), struct.unpack('<f', struct.pack('<f', expected))[0])

    def test_unsigned_power_overflow_rolls_back_the_advance(self):
        engine = self.lab(sample=ADVANCED_SAMPLE)
        engine.step(10)
        engine.memory.write('WideBase', 4)
        engine.memory.write('AngleDegrees', 90)
        with self.assertRaisesRegex(ModelError, 'ULINT overflow'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('SineValue'), 0.5)
        self.assertEqual(engine.memory.read('WidePower'), 3**40)
        self.assertEqual(engine.memory.read('WideRoot'), 3**20)

    def test_lint_result_can_feed_another_tagless_function(self):
        def edit(root, sheet):
            counter = sheet.find('Wire[@ToID="22"]')
            counter.set('ToID', '34')
            counter.set('ToParam', 'SourceA')
            ET.SubElement(sheet, 'Function', ID='34', Type='XPY_F')
            ET.SubElement(sheet, 'IRef', ID='35', Operand='2')
            ET.SubElement(sheet, 'Wire', FromID='35', ToID='34', ToParam='SourceB')
            ET.SubElement(sheet, 'Wire', FromID='34', FromParam='Dest', ToID='22')
        engine = self.lab(edit, sample=ADVANCED_SAMPLE)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('CounterSample', 2147483649.75)
        engine.step(10)
        self.assertEqual(engine.memory.read('WholeCounter'), 4611686022722355201)
        power = next(row for row in engine.trace if row['number'] == '34')
        self.assertEqual(power['pin_samples']['SourceA'], {'type': 'LINT', 'value': '2147483649'})
        self.assertEqual(power['pin_samples']['Dest'], {'type': 'LINT', 'value': '4611686022722355201'})

    def test_truncate_requires_float_source_and_supports_checked_output_narrowing(self):
        def dint_input(_, sheet):
            sheet.find('IRef[@ID="3"]').set('Operand', '1')

        def dint_output(root, _):
            tag = root.find('./Controller/Tags/Tag[@Name="WholeCounter"]')
            tag.set('DataType', 'DINT')
            tag.find('./Data/DataValue').set('DataType', 'DINT')

        engine = self.lab(dint_input, sample=ADVANCED_SAMPLE)
        self.assertIn('requires a REAL or LREAL input', str(engine.blockers))
        self.assertEqual(engine.prescan_count, 0)

        engine = self.lab(dint_output, sample=ADVANCED_SAMPLE)
        self.assertEqual(engine.blockers, [])
        with self.assertRaisesRegex(ModelError, 'FBD wire to WholeCounter: DINT overflow'):
            engine.step(10)
        self.assertEqual(engine.memory.read('WholeCounter'), 0)
        engine.memory.write('CounterSample', 123.75)
        engine.step(10)
        self.assertEqual(engine.memory.read('WholeCounter'), 123)
        truncate = next(row for row in engine.trace if row['number'] == '13')
        self.assertEqual(truncate['pin_samples']['Dest'], {'type': 'LINT', 'value': '123'})

    def test_domain_failure_and_wide_overflow_roll_back(self):
        def edit(_, sheet):
            sheet.find('Function[@ID="12"]').set('Type', 'LN_F')
            sheet.find('Wire[@ToID="12"]').set('ToParam', 'Source')
        for name, invalid, error in (
                ('Amplitude', -1.0, 'LN_F outside the finite LREAL'),
                ('CounterSample', float(2**63), 'LINT overflow')):
            with self.subTest(name=name):
                engine = self.lab(edit, sample=ADVANCED_SAMPLE)
                self.assertEqual(engine.blockers, [])
                engine.step(10)
                prior = engine.trace
                engine.memory.write('AngleDegrees', 90)
                engine.memory.write(name, invalid)
                with self.assertRaisesRegex(ModelError, error):
                    engine.step(10)
                self.assertEqual(engine.scan_count, 1)
                self.assertEqual(engine.memory.read('SineValue'), 0.5)
                self.assertEqual(engine.memory.read('WholeCounter'), 5000000000)
                self.assertEqual(engine.trace, prior)

    def test_boolean_and_word_pins_require_the_expected_type(self):
        for tag, invalid, expected in (('1', 'Inhibit', 'AND_F requires numeric'),
                                       ('3', '0.0', 'MEQ_F requires integer'),
                                       ('8', '0', 'BNOT_F requires BOOL')):
            def edit(_, sheet):
                sheet.find(f'IRef[@ID="{tag}"]').set('Operand', invalid)
            with self.subTest(tag=tag):
                engine = self.lab(edit, sample=LOGIC_SAMPLE)
                self.assertIn(expected, str(engine.blockers))
                self.assertEqual(engine.prescan_count, 0)

    def test_an_unknown_gate_input_rolls_back_instead_of_short_circuiting(self):
        def edit(root, sheet):
            tags = root.find('./Controller/Tags')
            tag = ET.SubElement(tags, 'Tag', Name='Requests', DataType='BOOL', Dimensions='2')
            data = ET.SubElement(tag, 'Data', Format='Decorated')
            entries = ET.SubElement(data, 'Array', DataType='BOOL', Dimensions='2')
            ET.SubElement(entries, 'Element', Index='[0]', Value='0')
            sheet.find('IRef[@ID="8"]').set('Operand', 'Requests[1]')
            # Leave the gate's right input unknown while the left input is false.
            sheet.remove(sheet.find('Wire[@ToID="14"]'))
            sheet.remove(sheet.find('Function[@ID="14"]'))
            wire = sheet.find('Wire[@FromID="14"]')
            wire.set('FromID', '8')
        engine = self.lab(edit, sample=LOGIC_SAMPLE)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('StatusWord', 0)
        with self.assertRaisesRegex(ModelError, 'BAND_F input is unknown'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 0)
        self.assertEqual(engine.trace, [])

    def test_late_failure_rolls_back_output_and_trace(self):
        def edit(_, first, second, *_sheets):
            second.find('Function[@ID="10"]').set('Type', 'MUL_F')
        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        before = engine.trace
        engine.memory.write('UnitsPerBatch', 3)
        engine.memory.write('Calibration', 3.4028234663852886e38)
        with self.assertRaisesRegex(ModelError, 'finite REAL range'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('Batches'), 3)
        self.assertEqual(engine.memory.read('AdjustedBatches'), 1.5)
        self.assertEqual(engine.trace, before)

    def test_overflow_is_not_replaced_with_a_value(self):
        def edit(_, first, *_sheets):
            first.find('Function').set('Type', 'ADD_F')
            first.find('IRef[@ID="1"]').set('Operand', '2147483647')
        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        with self.assertRaisesRegex(ModelError, 'DINT overflow'):
            engine.step(10)
        self.assertEqual(engine.memory.read('Batches'), 0)

    def test_invalid_tagless_graphs_block_before_prescan(self):
        for expected, mutate in (
                ('requires all input and output pins wired', lambda s: s.remove(s.find('Wire[@FromID="2"]'))),
                ('requires numeric inputs', lambda s: s.find('IRef[@ID="2"]').set('Operand', 'TRUE')),
                ('Invalid FBD destination pin', lambda s: s.find('Wire[@FromID="2"]').set('ToParam', 'EnableIn')),
                ('feedback requires a block', lambda s: setattr(s.find('Wire[@FromID="2"]'), 'tag', 'FeedbackWire')),
                ('Unsupported FBD Function attributes', lambda s: s.find('Function').set('Operand', 'BackingTag')),
        ):
            with self.subTest(expected=expected):
                engine = self.lab(lambda root, first, *_sheets: mutate(first))
                self.assertIn(expected, str(engine.blockers))
                self.assertEqual(engine.prescan_count, 0)
