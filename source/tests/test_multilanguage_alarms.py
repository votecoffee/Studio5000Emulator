"""Run the same alarm records through their ST and FBD instruction forms."""
from copy import deepcopy
import unittest
from xml.etree import ElementTree as ET

from logixlab.model import ModelError
import test_ladder_alarm
import test_sfc_action_instructions


def main(controller, language):
    routine = controller.find('.//Routine[@Name="MainRoutine"]')
    routine.remove(routine.find('RLLContent'))
    routine.set('Type', language)
    return routine


def structured(controller, digital='ALMD(SignalAlarm,Healthy,0,0,0,0);'):
    content = ET.SubElement(main(controller, 'ST'), 'STContent')
    for number, code in enumerate((digital, 'ALMA(PressureAlarm,Pressure,AckAnalog,0,0);')):
        ET.SubElement(content, 'Line', Number=str(number)).text = code


def diagram(controller):
    content = ET.SubElement(main(controller, 'FBD'), 'FBDContent')
    sheet = ET.SubElement(content, 'Sheet', Number='1')
    for identity, source in (('1', 'Healthy'), ('2', 'Pressure'), ('3', 'AnalogRun')):
        ET.SubElement(sheet, 'IRef', ID=identity, Operand=source)
    ET.SubElement(sheet, 'Block', ID='4', Operand='SignalAlarm', Type='ALMD', VisiblePins='In InAlarm EnableIn EnableOut')
    ET.SubElement(sheet, 'Block', ID='5', Operand='PressureAlarm', Type='ALMA', VisiblePins='In HInAlarm EnableIn EnableOut')
    ET.SubElement(sheet, 'ORef', ID='6', Operand='Trip')
    ET.SubElement(sheet, 'ORef', ID='7', Operand='ResetAlarm')
    for source, output, dest, pin in (
        ('1', 'In', '4', 'In'), ('2', 'In', '5', 'In'),
        ('3', 'In', '4', 'EnableIn'), ('3', 'In', '5', 'EnableIn'),
        ('4', 'InAlarm', '6', 'Out'), ('5', 'HInAlarm', '7', 'Out'),
    ):
        ET.SubElement(sheet, 'Wire', FromID=source, FromParam=output, ToID=dest, ToParam=pin)


class MultilanguageAlarmTests(unittest.TestCase):
    setUp = test_ladder_alarm.LadderAlarmTests.setUp
    engine = test_ladder_alarm.LadderAlarmTests.engine

    def test_st_input_and_enable_are_distinct(self):
        engine = self.engine(structured)
        memory = engine.memory
        memory.write('Healthy', False)
        memory.write('Pressure', 85)
        for _ in range(3):
            engine.step()
        self.assertFalse(memory.read('SignalAlarm.In'))
        self.assertTrue(memory.read('SignalAlarm.EnableOut'))
        self.assertTrue(memory.read('SignalAlarm.InAlarm'))
        self.assertTrue(memory.read('PressureAlarm.HInAlarmUnack'))
        memory.write('Healthy', True)
        memory.write('AckAnalog', True)
        engine.step()
        self.assertFalse(memory.read('SignalAlarm.InAlarm'))
        self.assertFalse(memory.read('PressureAlarm.HInAlarmUnack'))
        self.assertTrue(memory.read('PressureAlarm.HInAlarm'))

    def test_fbd_retains_status_when_disabled_and_resumes_from_live_input(self):
        engine = self.engine(diagram)
        memory = engine.memory
        memory.write('Healthy', False)
        memory.write('Pressure', 85)
        memory.write('AnalogRun', True)
        for _ in range(3):
            engine.step()
        self.assertTrue(memory.read('Trip'))
        self.assertTrue(memory.read('ResetAlarm'))
        memory.write('AnalogRun', False)
        memory.values['pressure'] = None
        engine.step()
        self.assertFalse(memory.read('PressureAlarm.EnableOut'))
        self.assertFalse(memory.read('SignalAlarm.EnableOut'))
        self.assertTrue(memory.read('Trip'))
        self.assertTrue(memory.read('ResetAlarm'))
        memory.write('AnalogRun', True)
        memory.write('Healthy', True)
        with self.assertRaisesRegex(ModelError, 'Unknown initial byte/value'):
            engine.step()
        self.assertTrue(memory.read('SignalAlarm.InAlarm'))
        self.assertEqual(engine.scan_count, 4)
        memory.write('Pressure', 50)
        engine.step()
        self.assertFalse(memory.read('Trip'))
        self.assertFalse(memory.read('ResetAlarm'))

    def test_st_rejects_ladder_arity(self):
        engine = self.engine(lambda root: structured(root, 'ALMD(SignalAlarm,0,0,0,0);'), check=False)
        self.assertIn('ST ALMD requires six operands including In', str(engine.blockers))

    def test_sfc_st_action_resets_enable_out_without_clearing_alarm_state(self):
        def edit(root, body):
            fixture = ET.parse(test_ladder_alarm.SAMPLE).find('./Controller/Tags/Tag[@Name="SignalAlarm"]')
            root.find('Controller/Tags').append(deepcopy(fixture))
            ET.SubElement(body, 'Line', Number=str(len(body))).text = 'ALMD(SignalAlarm,0,0,0,0,0);'

        engine = test_sfc_action_instructions.ActionInstructionTests.lab(self, edit)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        memory = engine.memory
        self.assertTrue(memory.read('SignalAlarm.EnableOut'))
        self.assertTrue(memory.read('SignalAlarm.InAlarm'))
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('SignalAlarm.EnableOut'))
        self.assertTrue(memory.read('SignalAlarm.InAlarm'))
