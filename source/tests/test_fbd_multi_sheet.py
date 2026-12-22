"""FBD worksheet signal routing and validation through project admission."""
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as E

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'FBDMultiSheetLab.L5X'
ROUTINE = 'mainprogram/processsignal'


class MultiSheetTests(unittest.TestCase):
    def engine(self, mutate=None):
        if mutate is None:
            return Engine(Project(SAMPLE))
        root = E.parse(SAMPLE)
        content = root.find('.//FBDContent')
        mutate(content)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'sheets.L5X'
            root.write(path, encoding='utf-8', xml_declaration=True)
            return Engine(Project(path))

    def test_fanout_from_later_sheet_executes_in_dependency_order(self):
        engine = self.engine()
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('MirroredValue'), 12)
        self.assertEqual(engine.memory.read('AdjustedValue'), 13)
        self.assertEqual(engine.memory.read('PreviousAdjustedValue'), 0)
        self.assertEqual(engine.memory.read('AdjustedDelta'), 13)
        self.assertEqual([item['number'] for item in engine.trace], ['30', '10', '34', '52', '72'])
        engine.memory.write('RawValue', -4)
        engine.memory.write('Offset', 0.5)
        engine.step(10)
        self.assertEqual(engine.memory.read('MirroredValue'), -8)
        self.assertEqual(engine.memory.read('AdjustedValue'), -7.5)
        self.assertEqual(engine.memory.read('PreviousAdjustedValue'), 13)
        self.assertEqual(engine.memory.read('Delta.SourceB'), 13)
        self.assertEqual(engine.memory.read('AdjustedDelta'), -20.5)
        graph = engine.project.routines[ROUTINE].diagram
        self.assertEqual([sheet['number'] for sheet in graph['sheets']], [1, 2, 3, 4])
        self.assertEqual(graph['sheets'][0]['description'], 'Use the shared signal')
        self.assertEqual([wire['target'] for wire in graph['wires'] if wire['source'] == 30], [10, 12])
        self.assertEqual([note['id'] for note in graph['sheets'][1]['notes']], [36, 37])
        self.assertEqual(graph['sheets'][1]['attachments'], [{'source': 36, 'target': 31}])
        self.assertFalse({36, 37}.intersection(graph['order']))

    def test_reused_ids_case_insensitive_names_and_unnamed_reference_pins(self):
        def mutate(content):
            left, right = content[:2]
            right.find('Block').set('ID', '10')
            right.find('Attachment').set('ToID', '10')
            for wire in right.findall('Wire'):
                for key in ('FromID', 'ToID'):
                    if wire.get(key) == '30':
                        wire.set(key, '10')
            del right.find('Wire[@ToID="31"]').attrib['ToParam']
            del left.find('Wire[@FromID="13"]').attrib['FromParam']
            left.find('ICon').set('Name', 'sCALed')
        engine = self.engine(mutate)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        graph = engine.project.routines[ROUTINE].diagram
        producer = next(node['id'] for node in graph['sheets'][1]['nodes'] if node['kind'] == 'Block')
        self.assertNotEqual(producer, 10)
        self.assertEqual(graph['sheets'][1]['attachments'], [{'source': 36, 'target': producer}])
        order = [item['number'] for item in engine.trace]
        self.assertEqual([item for item in order if item not in ('52', '72')], [str(producer), '10', '34'])
        self.assertIn('52', order)
        self.assertIn('72', order)
        self.assertEqual(engine.memory.read('AdjustedValue'), 13)

    def test_connector_relay_and_blank_sheet(self):
        def relay(content):
            left = content[0]
            left.find('ICon').set('Name', 'Relayed')
            middle = E.Element('Sheet', Number='5')
            E.SubElement(middle, 'ICon', ID='13', Name='Scaled')
            E.SubElement(middle, 'OCon', ID='31', Name='Relayed')
            E.SubElement(middle, 'Wire', FromID='13', ToID='31')
            content.insert(1, middle)
            E.SubElement(content, 'Sheet', Number='6')
        engine = self.engine(relay)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('AdjustedValue'), 13)
        self.assertEqual([item['number'] for item in engine.trace], ['30', '10', '34', '52', '72'])

    def test_text_boxes_can_annotate_an_otherwise_empty_sheet(self):
        def add_notes(content):
            sheet = E.SubElement(content, 'Sheet', Number='5')
            E.SubElement(sheet, 'TextBox', ID='36', X='12', Y='34', Width='0').text = 'Line 1\nLine <2>'

        engine = self.engine(add_notes)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        sheet = engine.project.routines[ROUTINE].diagram['sheets'][-1]
        self.assertEqual(sheet['notes'], [{'id': 36, 'x': 12, 'y': 34, 'text': 'Line 1\nLine <2>'}])
        self.assertEqual(sheet['nodes'], [])
        self.assertEqual(engine.memory.read('AdjustedValue'), 13)

    def test_invalid_text_box_ids_attachments_and_signal_wires_block(self):
        def invalid(content, case):
            sheet = content[1]
            if case == 'duplicate':
                sheet.find('TextBox').set('ID', '31')
            elif case == 'attachment':
                sheet.find('Attachment').set('ToID', '11')
            else:
                sheet.find('Wire[@ToID="35"]').set('FromID', '37')

        for case, message in (
            ('duplicate', 'Duplicate FBD element ID'),
            ('attachment', 'drawing element on the same sheet'),
            ('wire', 'missing element on its sheet'),
        ):
            with self.subTest(case=case):
                self.assertIn(message, ' '.join(self.engine(lambda content: invalid(content, case)).blockers))

    def test_failed_scan_keeps_the_shared_tag_at_its_entry_value(self):
        engine = self.engine()
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        engine.memory.write('RawValue', 1e38)
        engine.memory.write('Offset', 2e38)
        with self.assertRaises(ModelError):
            engine.step(10)
        self.assertEqual(engine.memory.read('AdjustedValue'), 13)
        self.assertEqual(engine.memory.read('PreviousAdjustedValue'), 0)
        engine.memory.write('RawValue', 4)
        engine.memory.write('Offset', 1)
        engine.step(10)
        self.assertEqual(engine.memory.read('AdjustedValue'), 9)
        self.assertEqual(engine.memory.read('PreviousAdjustedValue'), 13)
        self.assertEqual(engine.memory.read('AdjustedDelta'), -4)

    def test_reference_moves_keep_time_precision_and_legacy_ticks(self):
        def add_literal(content):
            sheet = content.find('Sheet[@Number="3"]')
            sheet.find('IRef[@ID="41"]').set('Operand', 'LDT#2026-01-01-00:00:00.000_000_001')

        engine = self.engine(add_literal)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('TimestampTicks'), 1_767_225_600_000_000_001)
        self.assertEqual(engine.memory.read('CycleDelayNs', allow_time=True), 25_001_000)
        engine.memory.write('CycleDelay', 'T#-2ms_1us')
        engine.step(10)
        self.assertEqual(engine.memory.read('CycleDelayNs', allow_time=True), -2_001_000)

    def test_numeric_wires_convert_at_the_block_and_output_destination(self):
        engine = self.engine()
        self.assertEqual(engine.blockers, [])
        for source, result in ((2, 2), (3, 4), (-3, -2), (-4, -4)):
            with self.subTest(source=source):
                engine.memory.write('OffsetCounts', source)
                engine.step(10)
                self.assertEqual(engine.memory.read('RoundInput.SourceA'), float(source))
                self.assertEqual(engine.memory.read('RoundInput.Dest'), source + 0.5)
                self.assertEqual(engine.memory.read('RoundedValue'), result)

    def test_indexed_input_uses_live_index_and_recovers_after_bounds_error(self):
        def use_expression(content):
            sheet = content.find('Sheet[@Number="4"]')
            sheet.find('IRef[@ID="51"]').set('Operand', 'OffsetLookup[LookupIndex + 1]')

        engine = self.engine(use_expression)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('RoundInput.SourceB'), 1.5)
        self.assertEqual(engine.memory.read('RoundedValue'), 4)
        engine.memory.write('LookupIndex', 2)
        with self.assertRaisesRegex(ModelError, 'Array index outside bounds'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('RoundInput.SourceB'), 1.5)
        self.assertEqual(engine.memory.read('RoundedValue'), 4)
        engine.memory.write('LookupIndex', 1)
        engine.step(10)
        self.assertEqual(engine.memory.read('RoundInput.SourceB'), -1.5)
        self.assertEqual(engine.memory.read('RoundedValue'), 0)

    def test_indexed_input_validates_subscript_type_before_run(self):
        def use_real_index(content):
            sheet = content.find('Sheet[@Number="4"]')
            sheet.find('IRef[@ID="51"]').set('Operand', 'OffsetLookup[RawValue]')

        engine = self.engine(use_real_index)
        self.assertTrue(engine.blockers)
        self.assertIn('index', ' '.join(engine.blockers).lower())
        self.assertEqual(engine.scan_count, 0)

    def test_indexed_input_does_not_require_an_in_range_saved_index(self):
        def use_initially_out_of_range_expression(content):
            sheet = content.find('Sheet[@Number="4"]')
            sheet.find('IRef[@ID="51"]').set('Operand', 'OffsetLookup[LookupIndex - 1]')

        engine = self.engine(use_initially_out_of_range_expression)
        self.assertEqual(engine.blockers, [])
        with self.assertRaisesRegex(ModelError, 'Array index outside bounds'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 0)
        engine.memory.write('LookupIndex', 3)
        engine.step(10)
        self.assertEqual(engine.memory.read('RoundInput.SourceB'), -1.5)

    def test_indexed_output_writes_one_slot_and_recovers_after_bounds_error(self):
        engine = self.engine()
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('RoundedBySlot'), [2, -1, -1])
        engine.memory.write('OutputIndex', 3)
        engine.memory.write('OffsetCounts', 5)
        with self.assertRaisesRegex(ModelError, 'Array index outside bounds'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('RoundInput.Dest'), 2.5)
        self.assertEqual(engine.memory.read('RoundedBySlot'), [2, -1, -1])
        engine.memory.write('OutputIndex', 2)
        engine.step(10)
        self.assertEqual(engine.memory.read('RoundedBySlot'), [2, -1, 6])

    def test_typed_constant_output_indices_are_fixed_and_checked_for_overlap(self):
        def use_fixed_output(content):
            sheet = content.find('Sheet[@Number="4"]')
            sheet.find('ORef[@ID="54"]').set('Operand', 'RoundedBySlot[16#1U]')

        engine = self.engine(use_fixed_output)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('RoundedBySlot'), [-1, 2, -1])

        def duplicate_output(content):
            use_fixed_output(content)
            sheet = content.find('Sheet[@Number="4"]')
            sheet.find('ORef[@ID="53"]').set('Operand', 'RoundedBySlot[1L]')

        self.assertIn('FBD ORef overlap', str(self.engine(duplicate_output).blockers))

    def test_indexed_and_fixed_outputs_with_same_element_fault_before_publication(self):
        def add_fixed_output(content):
            sheet = content.find('Sheet[@Number="4"]')
            E.SubElement(sheet, 'ORef', ID='57', Operand='RoundedBySlot[1]')
            E.SubElement(sheet, 'Wire', FromID='52', FromParam='Dest', ToID='57')

        engine = self.engine(add_fixed_output)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('OutputIndex', 1)
        with self.assertRaisesRegex(ModelError, r'FBD ORef overlap at RoundedBySlot\[1\]'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 0)
        self.assertEqual(engine.memory.read('RoundedValue'), 0)
        self.assertEqual(engine.memory.read('RoundedBySlot'), [-1, -1, -1])
        engine.memory.write('OutputIndex', 2)
        engine.step(10)
        self.assertEqual(engine.memory.read('RoundedBySlot'), [-1, 2, 2])

    def test_output_batch_resolves_indices_before_writing_any_output(self):
        def write_index_first(content):
            sheet = content.find('Sheet[@Number="4"]')
            sheet.find('ORef[@ID="53"]').set('Operand', 'OutputIndex')

        engine = self.engine(write_index_first)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('OutputIndex'), 2)
        self.assertEqual(engine.memory.read('RoundedBySlot'), [2, -1, -1])
        engine.step(10)
        self.assertEqual(engine.memory.read('RoundedBySlot'), [2, -1, 2])

    def test_indexed_output_reads_the_index_after_blocks_finish(self):
        def use_block_result_as_index(content):
            sheet = content.find('Sheet[@Number="4"]')
            sheet.find('ORef[@ID="54"]').set('Operand', 'RoundedBySlot[WordNot.Dest + 256]')

        engine = self.engine(use_block_result_as_index)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('RoundedBySlot'), [2, -1, -1])
        engine.memory.write('SignedByte', -2)
        engine.memory.write('OffsetCounts', 3)
        engine.step(10)
        self.assertEqual(engine.memory.read('RoundedBySlot'), [2, 4, -1])

    def test_named_connector_keeps_real_signal_for_independent_receivers(self):
        def add_output(content):
            first = content[0]
            E.SubElement(first, 'ORef', ID='60', Operand='OffsetCounts')
            E.SubElement(first, 'Wire', FromID='14', ToID='60')

        engine = self.engine(add_output)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('RawValue', 1.25)
        engine.step(10)
        self.assertEqual(engine.memory.read('MirroredValue'), 2.5)
        self.assertEqual(engine.memory.read('OffsetCounts'), 2)
        self.assertEqual(engine.memory.read('AdjustedValue'), 3.5)

    def test_signed_wire_preserves_its_value_or_bits_at_each_receiver(self):
        engine = self.engine()
        self.assertEqual(engine.blockers, [])
        for source, pattern in ((-1, 255), (-128, 128), (127, 127)):
            with self.subTest(source=source):
                engine.memory.write('SignedByte', source)
                engine.step(10)
                self.assertEqual(engine.memory.read('WidenedCount'), source)
                self.assertEqual(engine.memory.read('WordNot.Source'), pattern)
                self.assertEqual(engine.memory.read('InvertedPattern'), ~pattern)

    def test_out_of_range_integer_wire_rolls_back_before_retry(self):
        def add_narrow_output(content):
            sheet = content.find('Sheet[@Number="4"]')
            E.SubElement(sheet, 'ORef', ID='74', Operand='SignedByte')
            E.SubElement(sheet, 'Wire', FromID='50', ToID='74')

        engine = self.engine(add_narrow_output)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('SignedByte'), 2)
        engine.memory.write('OffsetCounts', 128)
        with self.assertRaisesRegex(ModelError, 'FBD wire to SignedByte: SINT overflow'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('WordNot.Source'), 255)
        self.assertEqual(engine.memory.read('RoundedValue'), 2)
        self.assertEqual(engine.memory.read('SignedByte'), 2)
        engine.memory.write('OffsetCounts', -128)
        engine.step(10)
        self.assertEqual(engine.memory.read('SignedByte'), -128)
        self.assertEqual(engine.memory.read('WidenedCount'), 2)

    def test_lreal_to_real_rounds_before_running_the_block(self):
        def change_types(content):
            sheet = content.find('Sheet[@Number="4"]')
            sheet.find('IRef[@ID="50"]').set('Operand', '1.0000000000000002L')

        engine = self.engine(change_types)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('RoundInput.SourceA'), 1.0)
        self.assertEqual(engine.memory.read('RoundInput.Dest'), 1.5)

    def test_numeric_wire_range_failure_rolls_back_blocks_and_outputs(self):
        engine = self.engine()
        engine.step(10)
        engine.memory.write('RawValue', 8.0)
        engine.memory.write('OffsetCounts', 2147483647)
        with self.assertRaisesRegex(ModelError, 'FBD wire to RoundedValue: DINT overflow'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('AdjustedValue'), 13.0)
        self.assertEqual(engine.memory.read('RoundInput.Dest'), 2.5)
        self.assertEqual(engine.memory.read('RoundedValue'), 2)

    def test_inexact_time_reference_move_rolls_back_the_scan(self):
        def narrow(content):
            sheet = content.find('Sheet[@Number="3"]')
            sheet.find('IRef[@ID="43"]').set('Operand', 'LT#1us_1ns')
            sheet.find('ORef[@ID="44"]').set('Operand', 'CycleDelay')

        engine = self.engine(narrow)
        self.assertEqual(engine.blockers, [])
        with self.assertRaisesRegex(ModelError, 'would discard fractional ticks'):
            engine.step(10)
        self.assertEqual(engine.memory.read('TimestampTicks'), 0)
        self.assertEqual(engine.memory.read('AdjustedValue'), 0)
        self.assertEqual(engine.memory.read('CycleDelay', allow_time=True), 25001)

    def test_time_reference_move_rejects_mixed_date_and_duration(self):
        def mismatch(content):
            content.find('Sheet[@Number="3"]/IRef[@ID="41"]').set('Operand', 'CycleDelay')

        self.assertIn('matching scalar types', ' '.join(self.engine(mismatch).blockers))

    def test_invalid_connections_are_blocked(self):
        def bad_name(left, right):
            left.find('ICon').set('Name', 'Other')

        def duplicates(left, right):
            E.SubElement(left, 'OCon', ID='40', Name='sCALed')
            E.SubElement(left, 'Wire', FromID='10', FromParam='Dest', ToID='40')

        def cross_sheet(left, right):
            left.find('Wire').set('FromID', '30')

        def missing_driver(left, right):
            right.remove(right.find('Wire[@ToID="31"]'))

        def mismatched_type(left, right):
            left.find('Wire').set('ToParam', 'EnableIn')

        def block_cycle(left, right):
            E.SubElement(left, 'OCon', ID='40', Name='Return')
            E.SubElement(left, 'Wire', FromID='10', FromParam='Dest', ToID='40')
            next(node for node in right if node.get('ID') == '21').tag = 'ICon'
            node = right.find('ICon')
            del node.attrib['Operand']
            node.set('Name', 'Return')

        def connector_cycle(left, right):
            E.SubElement(right, 'ICon', ID='40', Name='Scaled')
            wire = right.find('Wire[@ToID="31"]')
            wire.set('FromID', '40')
            wire.set('FromParam', 'In')

        for edit, expected in (
            (bad_name, 'Unmatched FBD connector'), (duplicates, 'Duplicate FBD OCon'),
            (cross_sheet, 'missing element on its sheet'), (missing_driver, 'OCon requires'),
            (mismatched_type, 'matching scalar types'), (block_cycle, 'Cyclic FBD wires'),
            (connector_cycle, 'Cyclic FBD connector path'),
        ):
            with self.subTest(edit=edit.__name__):
                engine = self.engine(lambda content: edit(*content[:2]))
                self.assertIn(expected, ' '.join(engine.blockers))
                with self.assertRaises(ModelError):
                    engine.step(10)


if __name__ == '__main__':
    unittest.main()
