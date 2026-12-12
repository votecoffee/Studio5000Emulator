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
            self.assertEqual(engine.memory.read('PreviousCorrection'), expected - 2)
            self.assertEqual(engine.memory.read('LatchedCorrection'), expected - 2)
            trace = [item for item in engine.trace if item.get('language') == 'FBD']
            self.assertEqual([item['detail'] for item in trace], ['ADD', 'SUB', 'ADD_F'])
            self.assertEqual(trace[-1]['pin_samples']['SourceA'], {'type': 'REAL', 'value': expected - 2})
        engine.memory.write('ExecuteGraph', False)
        engine.step()
        self.assertEqual(engine.memory.read('Accumulated'), 14)
        self.assertEqual(engine.memory.read('PreviousCorrection'), 12)
        self.assertEqual(engine.memory.read('LatchedCorrection'), 12)
        engine.memory.write('ExecuteGraph', True)
        engine.enter_run()
        engine.step()
        self.assertEqual(engine.memory.read('Accumulated'), 16)
        self.assertEqual(engine.memory.read('PreviousCorrection'), 14)
        self.assertEqual(engine.memory.read('LatchedCorrection'), 14)

    def test_delay_uses_entry_value_even_when_source_runs_first(self):
        def acyclic(_root, _content, sheet):
            wire = sheet.find('Wire[@FromID="20"]')
            wire.set('FromID', '1')
            wire.set('FromParam', 'In')
        engine = self.engine(acyclic)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual([item['detail'] for item in engine.trace if item.get('language') == 'FBD'],
                         ['SUB', 'ADD', 'ADD_F'])
        self.assertEqual(engine.memory.read('Correction.Dest'), 2)
        self.assertEqual(engine.memory.read('Adder.Dest'), 13)
        self.assertEqual(engine.memory.read('PreviousCorrection'), 10)
        self.assertEqual(engine.memory.read('LatchedCorrection'), 10)
        engine.step()
        self.assertEqual(engine.memory.read('Adder.Dest'), 5)
        self.assertEqual(engine.memory.read('PreviousCorrection'), 2)
        self.assertEqual(engine.memory.read('LatchedCorrection'), 2)

    def test_iref_alias_reads_backing_member_at_each_routine_entry(self):
        def add_alias_and_second_call(root, content, _sheet):
            E.SubElement(root.find('./Controller/Tags'), 'Tag', Name='SavedCorrection',
                         TagType='Alias', AliasFor='Correction.Dest')
            content[1].find('IRef[@ID="55"]').set('Operand', 'SavedCorrection')
            rungs = root.find('.//RLLContent')
            E.SubElement(E.SubElement(rungs, 'Rung', Number='1', Type='N'),
                         'Text').text = 'XIC(ExecuteGraph)JSR(UpdateTotal,0);'

        engine = self.engine(add_alias_and_second_call)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('LatchedCorrection'), 12)
        self.assertEqual(engine.memory.read('Accumulated'), 14)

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
            second = E.SubElement(content, 'Sheet', Number='3')
            for node in (first.find('Block[@ID="10"]'), first.find('IRef[@ID="2"]'),
                         first.find('ORef'), first.find('OCon'), first.find('Wire[@FromID="2"]'),
                         first.find('Wire[@ToID="30"]'), first.find('Wire[@ToID="31"]')):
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
        self.assertEqual(engine.memory.read('PreviousCorrection'), 0)
        self.assertEqual(engine.memory.read('LatchedCorrection'), 0)
        engine.memory.write('Trim', 2)
        engine.step()
        self.assertEqual(engine.memory.read('PreviousCorrection'), 10)
        self.assertEqual(engine.memory.read('LatchedCorrection'), 10)

    def test_feedback_can_break_a_cycle_through_a_tagless_function(self):
        def place_function_in_loop(_root, content, sheet):
            sheet.remove(sheet.find('OCon'))
            sheet.remove(sheet.find('Wire[@ToID="31"]'))
            sheet.remove(sheet.find('FeedbackWire'))
            function_sheet = content[1]
            delayed = function_sheet.find('FeedbackWire')
            function_input = function_sheet.find('Wire[@FromID="51"]')
            function_output = function_sheet.find('Wire[@FromID="52"]')
            sheet.append(function_sheet.find('Function'))
            sheet.append(function_sheet.find('IRef'))
            sheet.append(function_input)
            delayed.set('FromID', '10')
            delayed.set('FromParam', 'Dest')
            sheet.append(delayed)
            function_output.attrib.update(ToID='20', ToParam='SourceA')
            sheet.append(function_output)
            content.remove(function_sheet)

        engine = self.engine(place_function_in_loop)
        self.assertEqual(engine.blockers, [])
        for value in (12, 14):
            engine.step()
            self.assertEqual(engine.memory.read('Accumulated'), value)
            self.assertEqual([row['detail'] for row in engine.trace if row.get('language') == 'FBD'],
                             ['ADD_F', 'ADD', 'SUB'])

    def test_tagless_function_output_cannot_supply_feedback(self):
        def use_tagless_producer(_root, content, _sheet):
            content[1].find('Wire[@FromID="52"]').tag = 'FeedbackWire'
            output = content[1].find('ORef')
            output.tag = 'Block'
            output.set('Type', 'ADD')
            output.set('Operand', 'Adder')
            content[1].find('FeedbackWire[@FromID="52"]').set('ToParam', 'SourceA')

        self.assertIn('feedback requires a block output', ' '.join(self.engine(use_tagless_producer).blockers))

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

    def test_feedback_on_every_wire_in_a_two_block_loop_blocks_execution(self):
        def mark_forward_wire(_root, _content, sheet):
            sheet.find('Wire[@FromID="20"][@ToID="10"]').tag = 'FeedbackWire'

        engine = self.engine(mark_forward_wire)
        message = 'FBD feedback loop marks every wire Assume Data Available'
        self.assertIn(message, ' '.join(engine.blockers))
        with self.assertRaisesRegex(ModelError, 'Execution blocked'):
            engine.step()
        self.assertEqual(engine.scan_count, 0)

    def test_feedback_only_cycle_is_rejected_across_a_named_connector(self):
        def form_cycle(root, content, first):
            tags = root.find('./Controller/Tags')
            spare = E.fromstring(E.tostring(tags.find('Tag[@Name="Adder"]')))
            spare.set('Name', 'Spare')
            tags.append(spare)
            forward = first.find('Wire[@FromID="20"][@ToID="10"]')
            forward.tag = 'FeedbackWire'
            forward.attrib.update(FromID='37', FromParam='In')
            E.SubElement(first, 'ICon', ID='37', Name='ThirdResult')
            # Route Adder through a third block, then back to Correction.
            second = content[1]
            second.remove(second.find('Function'))
            second.find('IRef[@ID="51"]').set('Operand', 'Trim')
            E.SubElement(second, 'Block', ID='52', Type='ADD', Operand='Spare')
            second.find('Wire[@ToID="53"]').set('FromParam', 'Dest')
            E.SubElement(second, 'OCon', ID='54', Name='ThirdResult')
            E.SubElement(second, 'Wire', FromID='52', FromParam='Dest', ToID='54')
            # Feed the third block from Adder through another named connector.
            first.remove(first.find('Wire[@ToID="31"]'))
            E.SubElement(first, 'Wire', FromID='20', FromParam='Dest', ToID='31')

        blockers = ' '.join(self.engine(form_cycle).blockers)
        self.assertRegex(blockers, r'FBD feedback loop marks every wire Assume Data Available .*52')

        def keep_forward_wire(root, content, first):
            form_cycle(root, content, first)
            first.find('FeedbackWire[@FromID="37"]').tag = 'Wire'

        engine = self.engine(keep_forward_wire)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('Accumulated'), 0)
        self.assertEqual(engine.memory.read('PreviousCorrection'), 1)


if __name__ == '__main__':
    unittest.main()
