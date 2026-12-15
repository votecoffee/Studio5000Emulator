"""Offline HMIBC records and press/release behavior in three routine languages."""
import unittest
from xml.etree import ElementTree as ET

from logixlab.model import ModelError
import test_runtime


def add_button(root, name, **parameters):
    tag = ET.SubElement(root.find('./Controller/Tags'), 'Tag', Name=name, TagType='Base', DataType='HMIBC')
    data = ET.SubElement(tag, 'Data', Format='HMIBC')
    ET.SubElement(data, 'HMIBCParameters', {'EnableIn': 'false', 'ProgFB': 'false'} | parameters)


def mixed_routines(root):
    for name in ('LadderButton', 'TextButton', 'BlockButton'):
        add_button(root, name)
    routines = root.find('./Controller/Programs/Program/Routines')
    text = ET.SubElement(routines, 'Routine', Name='ReadText', Type='ST')
    line = ET.SubElement(ET.SubElement(text, 'STContent'), 'Line', Number='0')
    line.text = 'IF StartPB THEN HMIBC(TextButton); END_IF;'
    fbd = ET.SubElement(routines, 'Routine', Name='ReadBlock', Type='FBD')
    sheet = ET.SubElement(ET.SubElement(fbd, 'FBDContent'), 'Sheet', Number='1')
    ET.SubElement(sheet, 'IRef', ID='1', Operand='StartPB')
    ET.SubElement(sheet, 'Block', ID='2', Operand='BlockButton', Type='HMIBC', VisiblePins='EnableIn Out')
    ET.SubElement(sheet, 'ORef', ID='3', Operand='MotorRunning')
    ET.SubElement(sheet, 'Wire', FromID='1', FromParam='In', ToID='2', ToParam='EnableIn')
    ET.SubElement(sheet, 'Wire', FromID='2', FromParam='Out', ToID='3', ToParam='Out')


class HMIButtonTests(unittest.TestCase):
    setUp = test_runtime.RuntimeTests.setUp
    engine = test_runtime.RuntimeTests.engine

    def test_press_hold_release_and_disable_across_three_languages(self):
        engine = self.engine(['XIC(StartPB)HMIBC(LadderButton)OTE(RunLatch);',
                              'JSR(ReadText,0);', 'JSR(ReadBlock,0);'], mutate=mixed_routines)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        buttons = ('LadderButton', 'TextButton', 'BlockButton')
        for button in buttons:
            memory.write(button + '.ButtonState', True)
            memory.write(button + '.ProgFB', True)
        memory.write('StartPB', True)
        for _ in range(2):
            engine.step()
            self.assertTrue(all(memory.read(button + '.Out') for button in buttons))
            self.assertTrue(memory.read('RunLatch'))
            self.assertTrue(memory.read('MotorRunning'))
        memory.write('StartPB', False)
        engine.step()
        self.assertFalse(memory.read('RunLatch'))
        self.assertFalse(memory.read('MotorRunning'))
        self.assertTrue(memory.read('TextButton.Out'))
        self.assertTrue(all(memory.read(button + '.ProgFB') for button in buttons))
        memory.write('StartPB', True)
        for button in buttons:
            memory.write(button + '.ButtonState', False)
        engine.step()
        self.assertFalse(any(memory.read(button + '.Out') for button in buttons))

    def test_disabled_ladder_skips_omitted_state_and_enabled_ladder_rolls_back(self):
        engine = self.engine(['MOV(42,SpeedCommand);', 'XIC(StartPB)HMIBC(Button)OTE(RunLatch);'],
                             mutate=lambda root: add_button(root, 'Button'))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.values['button']['ButtonState'] = None
        engine.step()
        self.assertFalse(memory.read('RunLatch'))
        memory.write('StartPB', True)
        memory.write('SpeedCommand', 7)
        with self.assertRaisesRegex(ModelError, 'ButtonState is unknown'):
            engine.step()
        self.assertEqual(memory.read('SpeedCommand'), 7)
        self.assertEqual(engine.scan_count, 1)

    def test_rejects_non_hmibc_operands(self):
        self.assertIn('writable scalar HMIBC', str(self.engine(['HMIBC(StartPB)OTE(RunLatch);']).blockers))

    def test_imports_documented_attributes_and_rejects_an_invalid_boolean(self):
        def native_data(root):
            add_button(root, 'Button', EnableIn='true', ProgFB='true', BitIndex='14', TerminalCount='2')
            add_button(root, 'Malformed', ProgFB='invalid')

        engine = self.engine(['HMIBC(Button)OTE(RunLatch);'], mutate=native_data)
        self.assertEqual(engine.project.initial['button'],
                         dict(EnableIn=True, EnableOut=False, ButtonState=False, ProgFB=True, Out=False))
        self.assertIn('ProgFB requires a saved true or false', engine.project.tags['malformed'].problem)
