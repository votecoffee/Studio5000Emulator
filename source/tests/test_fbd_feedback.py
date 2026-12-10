"""Feedback samples and current-value dependencies through project scans."""
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as E

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'FBDFeedbackLab.L5X'


class FeedbackTests(unittest.TestCase):
    def engine(self, mutate=None):
        if mutate is None:
            return Engine(Project(SAMPLE))
        root = E.parse(SAMPLE)
        content = root.find('.//FBDContent')
        mutate(root, content, content[0])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'feedback.L5X'
            root.write(path, encoding='utf-8', xml_declaration=True)
            return Engine(Project(path))

    def test_seed_recurrence_and_skipped_call(self):
        engine = self.engine()
        self.assertEqual(engine.blockers, [])
        for expected in (12, 14):
            engine.step()
            self.assertEqual(engine.memory.read('Accumulated'), expected)
            self.assertEqual(engine.memory.read('Adder.SourceA'), expected - 2)
            self.assertEqual([item['detail'] for item in engine.trace if item.get('language') == 'FBD'], ['ADD', 'SUB'])
        engine.memory.write('ExecuteGraph', False)
        engine.step()
        self.assertEqual(engine.memory.read('Accumulated'), 14)
        engine.memory.write('ExecuteGraph', True)
        engine.enter_run()
        engine.step()
        self.assertEqual(engine.memory.read('Accumulated'), 16)

    def test_delay_uses_entry_value_even_when_source_runs_first(self):
        def acyclic(_root, _content, sheet):
            wire = sheet.find('Wire[@FromID="20"]')
            wire.set('FromID', '1')
            wire.set('FromParam', 'In')
        engine = self.engine(acyclic)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual([item['detail'] for item in engine.trace if item.get('language') == 'FBD'], ['SUB', 'ADD'])
        self.assertEqual(engine.memory.read('Correction.Dest'), 2)
        self.assertEqual(engine.memory.read('Adder.Dest'), 13)
        engine.step()
        self.assertEqual(engine.memory.read('Adder.Dest'), 5)

    def test_plain_self_wire_and_cross_sheet_feedback(self):
        def self_wire(_root, _content, sheet):
            wire = sheet.find('FeedbackWire')
            wire.tag = 'Wire'
            wire.set('FromID', '20')
        engine = self.engine(self_wire)
        self.assertEqual(engine.blockers, [])
        for expected in (2, 5):
            engine.step()
            self.assertEqual(engine.memory.read('Accumulated'), expected)

        def cross_sheet(_root, content, first):
            second = E.SubElement(content, 'Sheet', Number='2')
            for node in (first.find('Block[@ID="10"]'), first.find('IRef[@ID="2"]'),
                         first.find('ORef'), first.find('Wire[@FromID="2"]'), first.find('Wire[@ToID="30"]')):
                first.remove(node)
                second.append(node)
            current = first.find('Wire[@FromID="20"]')
            current.set('ToID', '41')
            current.set('ToParam', 'Out')
            first.find('FeedbackWire').set('FromID', '42')
            first.find('FeedbackWire').set('FromParam', 'In')
            E.SubElement(first, 'OCon', ID='41', Name='Added')
            E.SubElement(first, 'ICon', ID='42', Name='Carry')
            E.SubElement(second, 'ICon', ID='43', Name='Added')
            E.SubElement(second, 'OCon', ID='44', Name='Carry')
            E.SubElement(second, 'Wire', FromID='43', ToID='10', ToParam='SourceA')
            E.SubElement(second, 'Wire', FromID='10', FromParam='Dest', ToID='44')
        engine = self.engine(cross_sheet)
        self.assertEqual(engine.blockers, [])
        for expected in (12, 14):
            engine.step()
            self.assertEqual(engine.memory.read('Accumulated'), expected)

    def test_failed_advance_leaves_carry_pin_and_output_unchanged(self):
        def late_fault(root, _content, _sheet):
            parent = root.find('.//RLLContent')
            E.SubElement(E.SubElement(parent, 'Rung', Number='1', Type='N'), 'Text').text = 'CPT(Accumulated,1/(Trim-1));'
        engine = self.engine(late_fault)
        self.assertEqual(engine.blockers, [])
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.read('Correction.Dest'), 10)
        self.assertEqual(engine.memory.read('Adder.Dest'), 0)
        self.assertEqual(engine.memory.read('Accumulated'), 0)

    def test_feedback_keeps_type_and_dependency_validation(self):
        for edit, expected in (
            ({'tag': 'Wire'}, 'Cyclic FBD wires'),
            ({'FromID': '1', 'FromParam': 'In'}, 'feedback requires a block output'),
            ({'ToParam': 'EnableIn'}, 'matching scalar types'),
            ({'ToParam': 'SourceB'}, 'Multiple FBD wires'),
        ):
            def mutate(_root, _content, sheet):
                wire = sheet.find('FeedbackWire')
                if 'tag' in edit:
                    wire.tag = edit['tag']
                else:
                    wire.attrib.update(edit)
            with self.subTest(edit=edit):
                self.assertIn(expected, ' '.join(self.engine(mutate).blockers))


if __name__ == '__main__':
    unittest.main()
