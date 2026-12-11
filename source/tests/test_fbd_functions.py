"""Exercise tagless FBD function nodes through L5X admission and scanning."""

import operator
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'FBDFunctionLab.L5X'
LOGIC_SAMPLE = SAMPLE.with_name('FBDLogicFunctionLab.L5X')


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
                                 ('ADD_F', {'type': 'REAL', 'value': 3.5}),
                                 ('GEQ_F', {'type': 'BOOL', 'value': False})])
        self.assertEqual(engine.project.instruction_counts['ADD_F'], 1)
        graph = engine.project.routines['mainprogram/batchmath'].diagram
        self.assertTrue(all('operand' not in node for node in graph['nodes'] if node['kind'] == 'Function'))
        engine.memory.write('RawCount', 19)
        engine.step(10)
        self.assertIs(engine.memory.read('AtTarget'), True)

    def test_integer_arithmetic_reuses_operand_order_and_truncation(self):
        for name, result in (('ADD_F', -9), ('SUB_F', -17), ('MUL_F', -52), ('DIV_F', -3), ('MOD_F', -1)):
            def edit(_, first, second):
                first.find('Function').set('Type', name)
                first.find('IRef[@ID="1"]').set('Operand', '-13')
                first.find('IRef[@ID="2"]').set('Operand', '4')
            with self.subTest(name=name):
                engine = self.lab(edit)
                self.assertEqual(engine.blockers, [])
                engine.step(10)
                self.assertEqual(engine.memory.read('Batches'), result)

    def test_unary_function_uses_single_pins_and_dint_result(self):
        for name, raw, expected in (('ABS_F', 13, 13), ('ABS_F', -13, 13), ('NEG_F', 13, -13)):
            def edit(_, first, second):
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

    def test_comparisons_use_promoted_sources_and_bool_outputs(self):
        expected = {'EQU_F': False, 'NEQ_F': True, 'LES_F': True,
                    'LEQ_F': True, 'GRT_F': False, 'GEQ_F': False}
        for name, result in expected.items():
            with self.subTest(name=name):
                engine = self.lab(lambda root, first, second: second.find('Function[@ID="11"]').set('Type', name))
                self.assertEqual(engine.blockers, [])
                engine.step(10)
                self.assertIs(engine.memory.read('AtTarget'), result)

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

    def test_boolean_and_word_pins_require_the_expected_type(self):
        for tag, invalid, expected in (('1', '0.0', 'AND_F requires DINT'),
                                       ('3', '0.0', 'MEQ_F requires DINT'),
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
        def edit(_, first, second):
            second.find('Function[@ID="10"]').set('Type', 'DIV_F')
        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        before = engine.trace
        engine.memory.write('UnitsPerBatch', 3)
        engine.memory.write('Calibration', 0.0)
        with self.assertRaisesRegex(ModelError, 'DIV_F zero divisor'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('Batches'), 3)
        self.assertEqual(engine.memory.read('AdjustedBatches'), 6.0)
        self.assertEqual(engine.trace, before)

    def test_overflow_is_not_replaced_with_a_value(self):
        def edit(_, first, second):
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
                ('requires DINT or REAL inputs', lambda s: s.find('IRef[@ID="2"]').set('Operand', 'TRUE')),
                ('matching scalar types', lambda s: s.find('IRef[@ID="2"]').set('Operand', '2.0')),
                ('Invalid FBD destination pin', lambda s: s.find('Wire[@FromID="2"]').set('ToParam', 'EnableIn')),
                ('feedback requires a block', lambda s: setattr(s.find('Wire[@FromID="2"]'), 'tag', 'FeedbackWire')),
                ('Unsupported FBD Function attributes', lambda s: s.find('Function').set('Operand', 'BackingTag')),
        ):
            with self.subTest(expected=expected):
                engine = self.lab(lambda root, first, second: mutate(first))
                self.assertIn(expected, str(engine.blockers))
                self.assertEqual(engine.prescan_count, 0)
