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
        self.assertEqual([item['number'] for item in engine.trace], ['30', '10', '34'])
        engine.memory.write('RawValue', -4)
        engine.memory.write('Offset', 0.5)
        engine.step(10)
        self.assertEqual(engine.memory.read('MirroredValue'), -8)
        self.assertEqual(engine.memory.read('AdjustedValue'), -7.5)
        self.assertEqual(engine.memory.read('PreviousAdjustedValue'), 13)
        self.assertEqual(engine.memory.read('Delta.SourceB'), 13)
        self.assertEqual(engine.memory.read('AdjustedDelta'), -20.5)
        graph = engine.project.routines[ROUTINE].diagram
        self.assertEqual([sheet['number'] for sheet in graph['sheets']], [1, 2])
        self.assertEqual(graph['sheets'][0]['description'], 'Use the shared signal')
        self.assertEqual([wire['target'] for wire in graph['wires'] if wire['source'] == 30], [10, 12])

    def test_reused_ids_case_insensitive_names_and_unnamed_reference_pins(self):
        def mutate(content):
            left, right = content
            right.find('Block').set('ID', '10')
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
        self.assertEqual([item['number'] for item in engine.trace], [str(producer), '10', '34'])
        self.assertEqual(engine.memory.read('AdjustedValue'), 13)

    def test_connector_relay_and_blank_sheet(self):
        def relay(content):
            left, _ = content
            left.find('ICon').set('Name', 'Relayed')
            middle = E.Element('Sheet', Number='3')
            E.SubElement(middle, 'ICon', ID='13', Name='Scaled')
            E.SubElement(middle, 'OCon', ID='31', Name='Relayed')
            E.SubElement(middle, 'Wire', FromID='13', ToID='31')
            content.insert(1, middle)
            E.SubElement(content, 'Sheet', Number='4')
        engine = self.engine(relay)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('AdjustedValue'), 13)
        self.assertEqual([item['number'] for item in engine.trace], ['30', '10', '34'])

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
                engine = self.engine(lambda content: edit(*content))
                self.assertIn(expected, ' '.join(engine.blockers))
                with self.assertRaises(ModelError):
                    engine.step(10)


if __name__ == '__main__':
    unittest.main()
