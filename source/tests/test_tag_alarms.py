"""Tests for imported tag-based conditions and their simulated release boundaries."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine
import test_sfc_action_instructions


SAMPLE = Path(__file__).resolve().parents[1] / 'samples/TagAlarmLab.L5X'


class TagAlarmTests(unittest.TestCase):
    def engine(self, edit=None, *, check=True, **kwargs):
        path = SAMPLE
        if edit is not None:
            document = ET.parse(SAMPLE)
            edit(document.find('Controller'))
            path = Path(self.enterContext(tempfile.TemporaryDirectory())) / SAMPLE.name
            document.write(path, encoding='utf-8')
        engine = Engine(Project(path), **kwargs)
        if check:
            self.assertEqual(engine.blockers, [])
        return engine

    @staticmethod
    def state(engine, name='SignalHigh', *, owner=None):
        return next(row for row in engine.tag_alarms.state()
                    if row['name'] == name and (owner is None or row['owner'] == owner))

    def test_pickup_release_and_active_low_bit(self):
        engine = self.engine()
        engine.memory.write('TestSignal', True)
        engine.step(499)
        self.assertIsNone(self.state(engine)['sampled_at_ms'])
        engine.step(1)
        self.assertFalse(self.state(engine)['in_alarm'])
        self.assertEqual(self.state(engine)['sampled_at_ms'], 500)
        engine.step(500)
        active = self.state(engine)
        self.assertTrue(active['in_alarm'])
        self.assertTrue(active['acked'])
        self.assertEqual(active['alarm_count'], 1)
        self.assertEqual(active['changed_at_ms'], 1000)
        engine.memory.write('TestSignal', False)
        engine.memory.write('StatusWord', 0)
        engine.step(500)
        self.assertTrue(self.state(engine)['in_alarm'])
        self.assertTrue(self.state(engine, 'BitNotSet')['in_alarm'])
        self.assertFalse(self.state(engine, 'BitNotSet')['acked'])
        engine.step(500)
        self.assertFalse(self.state(engine)['in_alarm'])
        self.assertEqual(self.state(engine)['changed_at_ms'], 2000)

    def test_ladder_and_st_read_the_last_published_alarm_sample(self):
        engine = self.engine()
        engine.memory.write('StatusWord', 0)
        engine.step(500)
        self.assertFalse(engine.memory.read('BitAlarmActive'))
        self.assertEqual(engine.memory.read('BitAlarmActivations'), 0)
        self.assertEqual(engine.memory.read('UnackedAlarmCount'), 0)
        engine.step(1)
        self.assertTrue(engine.memory.read('BitAlarmActive'))
        self.assertEqual(engine.memory.read('BitAlarmActivations'), 1)
        self.assertEqual(engine.memory.read('UnackedAlarmCount'), 1)
        self.assertTrue(engine.memory.read('AlarmNeedsAttention'))
        self.assertEqual(engine.memory.read('BitAlarmNextCount'), 2)
        engine.memory.write('AcknowledgeAlarms', True)
        engine.step(499)
        engine.step(1)
        self.assertEqual(engine.memory.read('UnackedAlarmCount'), 0)
        self.assertFalse(engine.memory.read('AlarmNeedsAttention'))
        self.assertTrue(engine.memory.read('BitAlarmActive'))

    def test_ladder_and_st_tune_a_level_alarm_before_its_next_sample(self):
        engine = self.engine()
        engine.memory.write('TestLevel', 77)
        engine.step(500)
        self.assertEqual(engine.memory.read('ActiveHighLimit'), 80)
        self.assertFalse(self.state(engine, 'LevelHigh')['in_alarm'])
        engine.memory.write('ApplyAlarmTune', True)
        engine.step(500)
        self.assertEqual(engine.memory.read('ActiveHighLimit'), 75)
        self.assertEqual(self.state(engine, 'LevelHigh')['changed_at_ms'], 1000)
        engine.memory.write('ApplyAlarmTune', False)
        engine.enter_run()
        engine.step(500)
        self.assertEqual(engine.memory.read('ActiveHighLimit'), 75)

    def test_highest_severity_name_and_type_follow_the_last_alarm_sample(self):
        from logixlab.alarm_operands import read, write

        engine = self.engine()

        def selection():
            return engine.memory.string('TopAlarmName'), engine.memory.string('TopAlarmType')

        self.assertEqual(selection(), ('', ''))
        engine.memory.write('StatusWord', 0)
        engine.memory.write('PumpStation.Backup.Pressure', 96)
        engine.step(500)
        self.assertEqual(selection(), ('', ''))
        engine.step(1)
        self.assertEqual(selection(), ('BitNotSet', 'TRIP'))

        write(engine, 'PumpStation.Backup.@Alarms.PressureHigh.Severity', '', 1200)
        engine.step(499)
        self.assertEqual(selection(), ('BitNotSet', 'TRIP'))
        engine.step(1)
        self.assertEqual(selection(), ('PressureHigh', 'HI'))
        write(engine, 'PumpStation.Backup.@Alarms.PressureHigh.ProgSuppress', '', True)
        engine.step(499)
        engine.step(1)
        self.assertEqual(selection(), ('BitNotSet', 'TRIP'))
        self.assertEqual(read(engine, 'PumpStation.@AlarmSet.HighestSeverityAlarmName', ''),
                         ('STRING', ''))

        engine.memory.write('StatusWord', 4)
        engine.step(499)
        engine.step(1)
        self.assertEqual(selection(), ('', ''))

    def test_highest_severity_respects_membership_and_st_compares_strings(self):
        def edit(controller):
            condition = controller.find(".//AlarmCondition[@Name='BitNotSet']")
            condition.set('GroupRollupExcluded', 'true')
            content = controller.find(".//Routine[@Name='ResetCounts']/STContent")
            ET.SubElement(content, 'Line', Number=str(len(content))).text = (
                "AlarmNeedsAttention := ::THIS.@AlarmSet.HighestSeverityAlarmName = 'PressureHigh';")

        engine = self.engine(edit)
        engine.memory.write('StatusWord', 0)
        engine.memory.write('PumpStation.Backup.Pressure', 96)
        engine.memory.write('PumpRunSignal', True)
        engine.step(500)
        engine.step(1)
        # Both inherited alarms have severity 500. The earlier member wins.
        self.assertTrue(self.state(engine, 'PumpRunning')['in_alarm'])
        self.assertTrue(self.state(engine, 'BitNotSet')['in_alarm'])
        self.assertEqual(engine.memory.string('TopAlarmName'), 'PressureHigh')
        self.assertTrue(engine.memory.read('AlarmNeedsAttention'))

    def test_fbd_iref_latches_alarm_state_and_oref_queues_acknowledgment(self):
        engine = self.engine()
        for tag in ('UseAlarmFbd', 'PumpRunSignal'):
            engine.memory.write(tag, True)
        engine.step(500)
        self.assertFalse(engine.memory.read('FbdPumpNeedsAttention'))
        engine.memory.write('AcknowledgePumpFromFbd', True)
        engine.step(10)
        self.assertTrue(engine.memory.read('FbdPumpNeedsAttention'))
        self.assertEqual(engine.memory.read('FbdUnackedAlarmCount'), 1)
        self.assertFalse(self.state(engine, 'PumpRunning')['acked'])
        engine.step(490)
        self.assertTrue(self.state(engine, 'PumpRunning')['acked'])
        self.assertTrue(engine.memory.read('FbdPumpNeedsAttention'))
        engine.step(1)
        self.assertFalse(engine.memory.read('FbdPumpNeedsAttention'))
        self.assertEqual(engine.memory.read('FbdUnackedAlarmCount'), 0)

    def test_fbd_publishes_alarm_tuning_after_latching_irefs(self):
        def edit(controller):
            sheet = controller.find(".//Routine[@Name='AlarmSignals']/FBDContent/Sheet")
            operands = ('TestLevel.@Alarms.LevelHigh.Limit', 'ActiveHighLimit',
                        'RequestedHighLimit', 'TestLevel.@Alarms.LevelHigh.Limit')
            for ident, operand in enumerate(operands, 1):
                sheet.find(f"*[@ID='{ident}']").set('Operand', operand)
            ladder = controller.find(".//Routine[@Name='MainRoutine']/RLLContent")
            ladder.remove(ladder.find("Rung[@Number='7']"))

        engine = self.engine(edit)
        engine.memory.write('UseAlarmFbd', True)
        engine.step(500)
        self.assertEqual(engine.memory.read('ActiveHighLimit'), 80)
        engine.step(1)
        self.assertEqual(engine.memory.read('ActiveHighLimit'), 75)

    def test_live_ack_required_and_latched_follow_alarm_evaluation(self):
        from logixlab.alarm_operands import read

        engine = self.engine()
        engine.memory.write('ApplyBitAlarmMode', True)
        engine.memory.write('LatchBitAlarm', True)
        engine.memory.write('StatusWord', 0)
        engine.step(500)
        engine.memory.write('StatusWord', 4)
        engine.memory.write('BitAlarmAutoAck', True)
        engine.step(1)

        alarm = 'StatusWord.@Alarms.BitNotSet'
        self.assertEqual(read(engine, f'{alarm}.Latched', ''), ('BOOL', True))
        self.assertEqual(read(engine, f'{alarm}.AckRequired', ''), ('BOOL', False))
        self.assertFalse(self.state(engine, 'BitNotSet')['acked'])
        with patch.object(engine, 'wall_time', return_value=123456):
            engine.step(499)
        self.assertTrue(self.state(engine, 'BitNotSet')['in_alarm'])
        self.assertTrue(self.state(engine, 'BitNotSet')['acked'])
        self.assertEqual(read(engine, f'{alarm}.AckTime', ''), ('LINT', 123456))
        engine.step(1)
        self.assertEqual(engine.memory.read('UnackedAlarmCount'), 0)

        engine.memory.write('BitAlarmAutoAck', False)
        engine.step(499)
        self.assertTrue(self.state(engine, 'BitNotSet')['acked'])
        engine.memory.write('LatchBitAlarm', False)
        engine.step(500)
        self.assertFalse(self.state(engine, 'BitNotSet')['in_alarm'])
        engine.memory.write('StatusWord', 0)
        engine.step(500)
        self.assertTrue(self.state(engine, 'BitNotSet')['in_alarm'])
        self.assertFalse(self.state(engine, 'BitNotSet')['acked'])

    def test_fbd_boolean_alarm_setting_writes_affect_only_target(self):
        def edit(controller):
            sheet = controller.find(".//Routine[@Name='AlarmSignals']/FBDContent/Sheet")
            sheet.find("ORef[@ID='6']").set('Operand', 'PumpMonitor.@Alarms.PumpRunning.AckRequired')

        engine = self.engine(edit)
        for tag in ('UseAlarmFbd', 'PumpRunSignal', 'AcknowledgePumpFromFbd'):
            engine.memory.write(tag, True)
        engine.memory.write('StatusWord', 0)
        engine.step(500)
        self.assertFalse(self.state(engine, 'PumpRunning')['acked'])
        engine.memory.write('AcknowledgePumpFromFbd', False)
        engine.step(500)
        self.assertTrue(self.state(engine, 'PumpRunning')['acked'])
        self.assertFalse(self.state(engine, 'BitNotSet')['acked'])

    def test_ladder_changes_digital_trip_polarity_at_the_next_alarm_sample(self):
        from logixlab.alarm_operands import read

        engine = self.engine()
        operand = 'StatusWord.@Alarms.BitNotSet.Condition'
        self.assertEqual(read(engine, operand, ''), ('BOOL', False))
        self.assertEqual(read(engine, 'TestSignal.@Alarms.SignalHigh.Condition', ''), ('BOOL', True))
        engine.step(500)
        self.assertFalse(self.state(engine, 'BitNotSet')['in_alarm'])
        engine.memory.write('BitAlarmTripHigh', True)
        engine.memory.write('ApplyBitAlarmMode', True)
        engine.step(1)
        self.assertEqual(read(engine, operand, ''), ('BOOL', True))
        self.assertFalse(self.state(engine, 'BitNotSet')['in_alarm'])
        engine.step(499)
        self.assertTrue(self.state(engine, 'BitNotSet')['in_alarm'])
        engine.memory.write('BitAlarmTripHigh', False)
        engine.step(500)
        self.assertFalse(self.state(engine, 'BitNotSet')['in_alarm'])

    def test_st_and_fbd_can_change_independent_digital_trip_polarities(self):
        def edit(controller):
            content = controller.find(".//Routine[@Name='ResetCounts']/STContent")
            ET.SubElement(content, 'Line', Number=str(len(content))).text = (
                'TestSignal.@Alarms.SignalHigh.Condition := FALSE;')
            sheet = controller.find(".//Routine[@Name='AlarmSignals']/FBDContent/Sheet")
            sheet.find("ORef[@ID='6']").set('Operand', 'PumpMonitor.@Alarms.PumpRunning.Condition')

        engine = self.engine(edit)
        engine.memory.write('UseAlarmFbd', True)
        engine.step(500)
        self.assertFalse(self.state(engine)['in_alarm'])
        self.assertTrue(self.state(engine, 'PumpRunning')['in_alarm'])
        engine.step(500)
        self.assertTrue(self.state(engine)['in_alarm'])
        self.assertTrue(self.state(engine, 'PumpRunning')['in_alarm'])
        self.assertFalse(self.state(engine, 'BitNotSet')['in_alarm'])

    def test_fbd_rejects_duplicate_alarm_destinations_and_read_only_outputs(self):
        for target, diagnostic in (
            ('PUMPMONITOR.@Alarms.PumpRunning.PROGACK', 'FBD ORef overlap'),
            ('PumpMonitor.@Alarms.PumpRunning.InAlarm', 'read-only'),
        ):
            with self.subTest(target=target):
                def edit(controller):
                    sheet = controller.find(".//Routine[@Name='AlarmSignals']/FBDContent/Sheet")
                    sheet.find("ORef[@ID='2']").set('Operand', target)

                engine = self.engine(edit, check=False)
                self.assertIn(diagnostic, ' '.join(engine.blockers))

    def test_alarm_setting_rolls_back_when_a_later_rung_faults(self):
        from logixlab.alarm_operands import read

        def edit(controller):
            content = controller.find("./Programs/Program/Routines/Routine[@Name='MainRoutine']/RLLContent")
            rung = ET.SubElement(content, 'Rung', Number='9', Type='N')
            ET.SubElement(rung, 'Text').text = 'XIC(ApplyAlarmTune)CPT(BitAlarmActivations,1/0);'

        engine = self.engine(edit)
        engine.memory.write('ApplyAlarmTune', True)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(500)
        self.assertEqual(read(engine, 'TestLevel.@Alarms.LevelHigh.Limit', '')[1], 80)
        self.assertEqual(read(engine, 'TestLevel.@Alarms.LevelHigh.OnDelay', '')[1], 500)
        self.assertIsNone(self.state(engine, 'LevelHigh')['sampled_at_ms'])

    def test_alarm_settings_reject_negative_delays(self):
        from logixlab.alarm_operands import read, write

        engine = self.engine()
        for setting, saved in (('OnDelay', 500), ('OffDelay', 500)):
            with self.subTest(setting=setting):
                ref = f'TestLevel.@Alarms.LevelHigh.{setting}'
                with self.assertRaisesRegex(ModelError, 'nonnegative'):
                    write(engine, ref, '', -1)
                self.assertEqual(read(engine, ref, '')[1], saved)

    def test_structured_text_tunes_only_one_nested_instance(self):
        def edit(controller):
            content = controller.find(".//Routine[@Name='ResetCounts']/STContent")
            ET.SubElement(content, 'Line', Number=str(len(content))).text = 'PumpStation.Backup.@Alarms.PressureHigh.Limit := 85;'
            ET.SubElement(content, 'Line', Number=str(len(content))).text = 'PumpStation.Backup.@Alarms.PressureHigh.Deadband := 4;'
            ET.SubElement(content, 'Line', Number=str(len(content))).text = 'PumpStation.Backup.@Alarms.PressureHigh.OffDelay := 500;'

        engine = self.engine(edit)
        backup = 'PumpStation.Backup'
        engine.memory.write(f'{backup}.Pressure', 90)
        engine.step(500)
        self.assertTrue(self.state(engine, 'PressureHigh', owner=backup)['in_alarm'])
        self.assertFalse(self.state(engine, 'PressureHigh', owner='PumpStation.Primary')['in_alarm'])
        engine.memory.write(f'{backup}.Pressure', 82)
        engine.step(1000)
        self.assertTrue(self.state(engine, 'PressureHigh', owner=backup)['in_alarm'])
        engine.memory.write(f'{backup}.Pressure', 81)
        engine.step(500)
        self.assertTrue(self.state(engine, 'PressureHigh', owner=backup)['in_alarm'])
        engine.step(500)
        self.assertFalse(self.state(engine, 'PressureHigh', owner=backup)['in_alarm'])

    def test_set_reads_respect_rollup_exclusion_independently_of_aso(self):
        def edit(controller):
            condition = controller.find(".//AlarmCondition[@Name='BitNotSet']")
            condition.set('GroupRollupExcluded', 'true')
            controller.find(".//MemberAlarmDefinition[@Name='PumpRunning']").set('GroupOperExcluded', 'true')

        engine = self.engine(edit)
        engine.memory.write('StatusWord', 0)
        engine.memory.write('PumpRunSignal', True)
        engine.step(500)
        engine.step(1)
        self.assertEqual(engine.memory.read('UnackedAlarmCount'), 1)
        engine.memory.write('AcknowledgeAlarms', True)
        engine.step(499)
        engine.step(1)
        self.assertTrue(self.state(engine, 'BitNotSet')['acked'])
        self.assertFalse(self.state(engine, 'PumpRunning')['acked'])
        self.assertEqual(engine.memory.read('UnackedAlarmCount'), 1)

    def test_aoi_reads_its_own_nested_alarm_status(self):
        def edit(controller):
            definition = controller.find(".//AddOnInstructionDefinition[@Name='LabPumpWatch']")
            ET.SubElement(definition.find('LocalTags'), 'LocalTag', Name='SeenAlarm', DataType='BOOL')
            content = definition.find('.//STContent')
            ET.SubElement(content, 'Line', Number='3').text = 'SeenAlarm := THIS.@Alarms.PumpRunning.InAlarm AND RunSignal;'
            tags = controller.find('Tags')
            standby = deepcopy(tags.find("Tag[@Name='PumpMonitor']"))
            standby.set('Name', 'StandbyMonitor')
            tags.append(standby)
            content = controller.find('.//RLLContent')
            rung = ET.SubElement(content, 'Rung', Number='3', Type='N')
            ET.SubElement(rung, 'Text').text = 'LabPumpWatch(StandbyMonitor,0,0);'

        engine = self.engine(edit)
        engine.memory.write('PumpRunSignal', True)
        engine.step(500)
        engine.step(1)
        self.assertTrue(engine.memory.read('PumpMonitor.SeenAlarm'))
        self.assertFalse(engine.memory.read('StandbyMonitor.SeenAlarm'))

    def test_invalid_alarm_operands_report_type_and_access_errors(self):
        for text, reason in (
            ('XIC(StatusWord.@Alarms.BitNotSet.AlarmCount);', 'requires a BOOL'),
            ('XIC(StatusWord.@Alarms.Unknown.InAlarm);', 'No modeled tag-based alarm'),
            ('OTE(StatusWord.@Alarms.BitNotSet.InAlarm);', 'read-only'),
            ('MOV(StatusWord.@Alarms.BitNotSet.InAlarm,BitAlarmActivations);', 'requires a numeric'),
            ('MOV(::THIS.@AlarmSet.HighestSeverityAlarmName,BitAlarmActivations);',
             'requires a scalar LEN/DATA string tag'),
            ('OTE(TestLevel.@Alarms.LevelHigh.Condition);', 'requires a digital TRIP alarm'),
        ):
            with self.subTest(text=text):
                def edit(controller):
                    controller.find('.//Rung/Text').text = text
                engine = self.engine(edit, check=False)
                self.assertIn(reason, ' '.join(engine.blockers))

    def test_ladder_program_acknowledge_is_one_alarm_and_one_rising_edge(self):
        from logixlab.alarm_operands import read

        def edit(controller):
            controller.find(".//AlarmCondition[@Name='BitNotSet']").set('GroupOperExcluded', 'true')

        engine = self.engine(edit)
        engine.memory.write('StatusWord', 0)
        engine.memory.write('PumpRunSignal', True)
        engine.step(500)
        engine.memory.write('AcknowledgeBitAlarm', True)
        engine.step(10)
        self.assertTrue(read(engine, 'StatusWord.@Alarms.BitNotSet.ProgAck', '')[1])
        self.assertFalse(self.state(engine, 'BitNotSet')['acked'])
        engine.memory.write('AcknowledgeBitAlarm', False)
        engine.step(10)
        self.assertFalse(read(engine, 'StatusWord.@Alarms.BitNotSet.ProgAck', '')[1])
        engine.step(480)
        self.assertTrue(self.state(engine, 'BitNotSet')['acked'])
        self.assertFalse(self.state(engine, 'PumpRunning')['acked'])
        engine.memory.write('AcknowledgeBitAlarm', True)
        engine.memory.write('StatusWord', 4)
        engine.step(500)
        engine.memory.write('StatusWord', 0)
        engine.step(500)
        self.assertFalse(self.state(engine, 'BitNotSet')['acked'])
        engine.memory.write('AcknowledgeBitAlarm', False)
        engine.step(500)
        engine.memory.write('AcknowledgeBitAlarm', True)
        engine.step(500)
        self.assertTrue(self.state(engine, 'BitNotSet')['acked'])

    def test_st_program_enable_and_unsuppress_win_over_opposite_commands(self):
        def edit(controller):
            content = controller.find(".//Routine[@Name='ResetCounts']/STContent")
            for number, (command, value) in enumerate((
                ('ProgEnable', 'PumpRunSignal'), ('ProgDisable', 'TRUE'),
                ('ProgUnsuppress', 'PumpRunSignal'), ('ProgSuppress', 'TRUE'),
            ), len(content)):
                ET.SubElement(content, 'Line', Number=str(number)).text = (
                    f'StatusWord.@Alarms.BitNotSet.{command} := {value};')
            controller.find("./Programs/Program/Routines/Routine[@Name='MainRoutine']/RLLContent/Rung/Text").text = (
                'XIC(AcknowledgeAlarms)ASO(StatusWord.@AlarmSet,AcknowledgeControl,3);')

        engine = self.engine(edit)
        engine.memory.write('StatusWord', 0)
        engine.step(500)
        self.assertTrue(self.state(engine, 'BitNotSet')['disabled'])
        self.assertTrue(self.state(engine, 'BitNotSet')['suppressed'])
        engine.memory.write('PumpRunSignal', True)
        engine.memory.write('AcknowledgeAlarms', True)
        engine.step(500)
        alarm = self.state(engine, 'BitNotSet')
        self.assertTrue(alarm['in_alarm'])
        self.assertFalse(alarm['disabled'])
        self.assertFalse(alarm['suppressed'])

    def test_latched_program_command_coils_and_reset_use_the_existing_alarm_state(self):
        def edit(controller):
            controller.find(".//AlarmCondition[@Name='BitNotSet']").set('Latched', 'true')
            main = controller.find("./Programs/Program/Routines/Routine[@Name='MainRoutine']/RLLContent")
            for number, text in enumerate((
                'XIC(PumpRunSignal)OTL(StatusWord.@Alarms.BitNotSet.ProgReset);',
                'XIC(PumpAcknowledge)OTU(StatusWord.@Alarms.BitNotSet.ProgReset);',
            ), 9):
                ET.SubElement(ET.SubElement(main, 'Rung', Number=str(number), Type='N'), 'Text').text = text

        engine = self.engine(edit)
        engine.memory.write('StatusWord', 0)
        engine.step(500)
        engine.memory.write('PumpRunSignal', True)
        engine.step(500)
        engine.memory.write('PumpRunSignal', False)
        engine.memory.write('StatusWord', 4)
        engine.step(500)
        self.assertTrue(self.state(engine, 'BitNotSet')['in_alarm'])
        engine.memory.write('PumpAcknowledge', True)
        engine.step(500)
        engine.memory.write('PumpAcknowledge', False)
        engine.memory.write('PumpRunSignal', True)
        engine.step(500)
        self.assertFalse(self.state(engine, 'BitNotSet')['in_alarm'])

    def test_program_acknowledge_bit_and_pending_edge_roll_back_together(self):
        from logixlab.alarm_operands import read

        def edit(controller):
            main = controller.find("./Programs/Program/Routines/Routine[@Name='MainRoutine']/RLLContent")
            rung = ET.SubElement(main, 'Rung', Number='9', Type='N')
            ET.SubElement(rung, 'Text').text = 'XIC(AcknowledgeBitAlarm)CPT(BitAlarmActivations,1/0);'

        engine = self.engine(edit)
        engine.memory.write('StatusWord', 0)
        engine.step(500)
        engine.memory.write('AcknowledgeBitAlarm', True)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertFalse(read(engine, 'StatusWord.@Alarms.BitNotSet.ProgAck', '')[1])
        engine.memory.write('AcknowledgeBitAlarm', False)
        engine.step(500)
        self.assertFalse(self.state(engine, 'BitNotSet')['acked'])

    def test_periodic_logic_precedes_coincident_sample(self):
        def edit(controller):
            task = controller.find('Tasks/Task')
            task.attrib.update(Type='PERIODIC', Rate='500')
            controller.find('.//Rung/Text').text = 'OTE(TestSignal);'
            # Read a program-local tag with the same name as a controller tag.
            tag = controller.find("Tags/Tag[@Name='TestSignal']")
            controller.find('Tags').remove(tag)
            controller.find('Programs/Program/Tags').append(tag)

        engine = self.engine(edit)
        engine.step(500)
        self.assertEqual(self.state(engine)['owner'], 'Program:MainProgram.TestSignal')
        self.assertTrue(self.state(engine)['input'])
        engine.step(500)
        self.assertTrue(self.state(engine)['in_alarm'])

    def test_failed_later_scan_rolls_back_boundary_samples(self):
        def edit(controller):
            controller.find('.//Rung/Text').text = 'CPT(StatusWord,1/0);'
            task = controller.find('Tasks/Task')
            task.attrib.update(Type='PERIODIC', Rate='1500')

        engine = self.engine(edit)
        engine.memory.write('TestSignal', True)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(1500)
        self.assertEqual(engine.time_ms, 0)
        self.assertIsNone(self.state(engine)['sampled_at_ms'])
        self.assertEqual(self.state(engine)['alarm_count'], 0)
        self.assertFalse(engine.tag_alarms.history)

    def test_reports_unsupported_and_skips_unused_or_harness(self):
        def edit(controller):
            alarm = controller.find('.//AlarmCondition')
            alarm.set('Used', 'false')
            other = controller.findall('.//AlarmCondition')[1]
            other.set('ConditionType', 'ROC_POS')
            routine = controller.find("./Programs/Program/Routines/Routine[@Name='MainRoutine']/RLLContent")
            for rung in routine.findall("Rung"):
                if 'StatusWord.@Alarms.' in rung.findtext('Text', ''):
                    routine.remove(rung)
            st = controller.find(".//Routine[@Name='ResetCounts']/STContent")
            for line in st.findall('Line'):
                if line.get('Number') in ('7', '8', '10', '11', '12', '13', '14', '15'):
                    st.remove(line)
            for index, line in enumerate(st):
                line.set('Number', str(index))

        engine = self.engine(edit)
        engine.step(1000)
        self.assertFalse(self.state(engine)['used'])
        self.assertIsNone(self.state(engine)['sampled_at_ms'])
        report = engine.report()['tag_based_alarms']
        self.assertEqual(report['evaluated'], 13)
        self.assertEqual(report['unsupported'][0]['name'], 'BitNotSet')
        def plain_routine(controller):
            content = controller.find("./Programs/Program/Routines/Routine[@Name='MainRoutine']/RLLContent")
            content.clear()
            ET.SubElement(ET.SubElement(content, 'Rung', Number='0', Type='N'), 'Text').text = 'NOP();'

        harness = self.engine(plain_routine, mode='routine', routine='MainProgram/MainRoutine')
        harness.step(1000)
        self.assertIsNone(self.state(harness)['sampled_at_ms'])

    def test_udt_instances_use_independent_state_and_saved_limits(self):
        engine = self.engine()
        self.assertEqual(engine.project.tag_alarm_issues, ())
        feed, standby = 'FeedPump', 'Program:MainProgram.StandbyPump'
        engine.memory.write(f'{feed}.Pressure', 90)
        engine.memory.write(f'{standby}.Pressure', 90)
        engine.step(500)
        self.assertTrue(self.state(engine, 'PressureHigh', owner=feed)['in_alarm'])
        self.assertFalse(self.state(engine, 'PressureHigh', owner=standby)['in_alarm'])
        engine.memory.write(f'{standby}.Pressure', 96)
        engine.step(500)
        self.assertEqual(self.state(engine, 'PressureHigh', owner=standby)['changed_at_ms'], 1000)
        engine.memory.write(f'{feed}.Pressure', 10)
        engine.step(500)
        optional = self.state(engine, 'PressureLow', owner=feed)
        self.assertFalse(optional['used'])
        self.assertIsNone(optional['sampled_at_ms'])
        self.assertTrue(self.state(engine, 'PressureHigh', owner=standby)['in_alarm'])

    def test_aoi_alarm_samples_instruction_output_and_responds_to_aso(self):
        engine = self.engine()
        engine.memory.write('PumpRunSignal', True)
        engine.step(500)
        self.assertTrue(engine.memory.read('PumpMonitor.Running'))
        alarm = self.state(engine, 'PumpRunning', owner='PumpMonitor')
        self.assertTrue(alarm['in_alarm'])
        self.assertFalse(alarm['acked'])
        engine.memory.write('AcknowledgeAlarms', True)
        engine.step(500)
        self.assertTrue(self.state(engine, 'PumpRunning', owner='PumpMonitor')['acked'])

    def test_inherited_participation_and_fixed_definition_fields(self):
        def edit(controller):
            definition = controller.find(".//MemberAlarmDefinition[@Name='PressureHigh']")
            definition.set('Input', 'LabPumpStatus.Pressure')
            tag = controller.find(".//Tag[@Name='StandbyPump']")
            tag.find('.//AlarmCondition').attrib.update(Input='StandbyPump.BadMember', Used='false')
            ET.SubElement(tag.find('AlarmConditions'), 'AlarmCondition',
                          Name='PressureLow', AlarmConditionDefinition='pressurelow', Used='true')

        engine = self.engine(edit)
        self.assertEqual(engine.project.tag_alarm_issues, ())
        standby = 'Program:MainProgram.StandbyPump'
        self.assertTrue(self.state(engine, 'PressureHigh', owner=standby)['used'])
        engine.memory.write(f'{standby}.Pressure', 10)
        engine.step(500)
        self.assertTrue(self.state(engine, 'PressureLow', owner=standby)['in_alarm'])
        self.assertIsNone(self.state(engine, 'PressureLow', owner='FeedPump')['sampled_at_ms'])

    def test_bad_inherited_records_report_their_owner_and_keep_other_alarms(self):
        def edit(controller):
            tag = controller.find(".//Tag[@Name='StandbyPump']")
            node = tag.find('.//AlarmCondition')
            node.set('AlarmConditionDefinition', 'UnknownDefinition')
            node.set('Name', 'UnresolvedLink')
            definitions = controller.find(".//DataTypeAlarmDefinition[@Name='LabPumpStatus']")
            definitions.append(deepcopy(definitions[0]))
            ET.SubElement(definitions, 'MemberAlarmDefinition', Name='BadMember', Input='.Missing',
                          Required='true', ConditionType='TRIP', Expression='Input = 1')
            ET.SubElement(controller.find('Tags'), 'Tag', Name='FeedAlias', AliasFor='FeedPump',
                          DataType='LabPumpStatus', TagType='Alias')
            array_tag = ET.SubElement(controller.find('Tags'), 'Tag', Name='FeedArray', DataType='LabPumpStatus',
                                      TagType='Base', Dimensions='1')
            data = ET.SubElement(array_tag, 'Data', Format='Decorated')
            array = ET.SubElement(data, 'Array', DataType='LabPumpStatus', Dimensions='1')
            element = ET.SubElement(array, 'Element', Index='[0]')
            element.append(deepcopy(controller.find(".//Tag[@Name='FeedPump']/Data/Structure")))

        engine = self.engine(edit)
        issues = {(row['owner'], row['name']): row['reason'] for row in engine.project.tag_alarm_issues}
        self.assertIn('Ambiguous', issues['FeedPump', 'PressureHigh'])
        self.assertIn('Unknown member', issues['FeedPump', 'BadMember'])
        self.assertIn('does not match', issues['MainProgram/StandbyPump', 'UnresolvedLink'])
        self.assertIn('Ambiguous', issues['FeedArray[0]', 'PressureHigh'])
        self.assertFalse(any(row['owner'] == 'FeedAlias' for row in engine.tag_alarms.state()))
        engine.memory.write('PumpRunSignal', True)
        engine.step(500)
        self.assertTrue(self.state(engine, 'PumpRunning')['in_alarm'])

    def test_array_instances_use_independent_limits_and_indexed_alarm_sets(self):
        def edit(controller):
            controller.find('.//Rung/Text').text = (
                'XIC(AcknowledgeAlarms)ASO(PumpBank[01].@AlarmSet,AcknowledgeControl,0);')
            controller.find(".//Routine[@Name='ResetCounts']/STContent/Line").text = (
                'ASO(PumpBank.@AlarmSet,ResetCountControl,7);')

        engine = self.engine(edit)
        first, second = ('PumpBank[0]', 'PumpBank[1]')
        for owner in (first, second):
            engine.memory.write(f'{owner}.Pressure', 90)
        engine.step(500)
        self.assertTrue(self.state(engine, 'PressureHigh', owner=first)['in_alarm'])
        self.assertFalse(self.state(engine, 'PressureHigh', owner=second)['in_alarm'])
        engine.memory.write(f'{second}.Pressure', 96)
        engine.step(500)
        self.assertEqual(self.state(engine, 'PressureHigh', owner=second)['changed_at_ms'], 1000)
        engine.memory.write('AcknowledgeAlarms', True)
        engine.step(500)
        self.assertFalse(self.state(engine, 'PressureHigh', owner=first)['acked'])
        self.assertTrue(self.state(engine, 'PressureHigh', owner=second)['acked'])
        engine.memory.write('ResetCountControl.EnableIn', True)
        engine.step(500)
        for owner in (first, second):
            self.assertEqual(self.state(engine, 'PressureHigh', owner=owner)['alarm_count'], 0)

    def test_multidimensional_alarms_rebase_target_and_reject_bad_instance_address(self):
        def edit(controller):
            bank = controller.find("./Tags/Tag[@Name='PumpBank']")
            array = bank.find('Data/Array')
            for node in (bank, array):
                node.set('Dimensions', '1 2')
            for index, node in enumerate(array):
                node.set('Index', f'[0,{index}]')
            bank.find('AlarmConditions/AlarmCondition').set('Input', 'PumpBank[1,0].Pressure')
            member = controller.find("./DataTypes/DataType[@Name='LabPumpStatus']/Members")
            ET.SubElement(member, 'Member', Name='Setpoint', DataType='REAL', Dimension='0', Hidden='false')
            for structure in bank.findall('.//Structure'):
                ET.SubElement(structure, 'DataValueMember', Name='Setpoint', DataType='REAL', Value='50')
            definition = controller.find(".//DataTypeAlarmDefinition[@Name='LabPumpStatus']")
            ET.SubElement(definition, 'MemberAlarmDefinition', Name='Drift', Input='.Pressure',
                          ConditionType='DEV_HI', TargetTag='.Setpoint', Limit='5', Required='true',
                          Expression='Input >= TargetTag + Limit')

        engine = self.engine(edit)
        first, second = ('PumpBank[0,0]', 'PumpBank[0,1]')
        issues = {(row['owner'], row['name']): row['reason'] for row in engine.project.tag_alarm_issues}
        self.assertIn('bounds', issues['PumpBank', 'PressureHigh'])
        for owner in (first, second):
            engine.memory.write(f'{owner}.Pressure', 85)
        engine.memory.write(f'{first}.Setpoint', 90)
        engine.step(500)
        self.assertFalse(self.state(engine, 'Drift', owner=first)['in_alarm'])
        self.assertTrue(self.state(engine, 'Drift', owner=second)['in_alarm'])
        self.assertTrue(self.state(engine, 'PressureHigh', owner=second)['in_alarm'])

    def test_aoi_array_alarms_sample_the_called_instance(self):
        def edit(controller):
            tag = controller.find("./Tags/Tag[@Name='PumpMonitor']")
            tag.set('Dimensions', '2')
            data = tag.find('Data')
            structure = data.find('Structure')
            data.remove(structure)
            array = ET.SubElement(data, 'Array', DataType='LabPumpWatch', Dimensions='2')
            for index in range(2):
                ET.SubElement(array, 'Element', Index=f'[{index}]').append(deepcopy(structure))
            controller.find(".//Rung[@Number='2']/Text").text = (
                'LabPumpWatch(PumpMonitor[1],PumpRunSignal,PumpAcknowledge);')
            sheet = controller.find(".//Routine[@Name='AlarmSignals']/FBDContent/Sheet")
            for node in (sheet.find("IRef[@ID='1']"), sheet.find("ORef[@ID='6']")):
                node.set('Operand', node.get('Operand').replace('PumpMonitor.', 'PumpMonitor[1].'))

        engine = self.engine(edit)
        engine.memory.write('PumpRunSignal', True)
        engine.step(500)
        self.assertFalse(self.state(engine, 'PumpRunning', owner='PumpMonitor[0]')['in_alarm'])
        self.assertTrue(self.state(engine, 'PumpRunning', owner='PumpMonitor[1]')['in_alarm'])

    def test_nested_udt_alarms_keep_instance_settings_and_target_one_owner(self):
        def edit(controller):
            controller.find('.//Rung/Text').text = (
                'XIC(AcknowledgeAlarms)ASO(PumpStation.Primary.@AlarmSet,AcknowledgeControl,0);')

        engine = self.engine(edit)
        primary, backup = 'PumpStation.Primary', 'PumpStation.Backup'
        for owner in (primary, backup):
            engine.memory.write(f'{owner}.Pressure', 90)
        engine.step(500)
        self.assertTrue(self.state(engine, 'PressureHigh', owner=primary)['in_alarm'])
        self.assertFalse(self.state(engine, 'PressureHigh', owner=backup)['in_alarm'])
        engine.memory.write(f'{backup}.Pressure', 96)
        engine.step(500)
        engine.memory.write('AcknowledgeAlarms', True)
        engine.step(500)
        self.assertTrue(self.state(engine, 'PressureHigh', owner=primary)['acked'])
        self.assertFalse(self.state(engine, 'PressureHigh', owner=backup)['acked'])

    def test_nested_aoi_alarm_and_ladder_aso_address_a_child_record(self):
        def edit(controller):
            aois = controller.find('AddOnInstructionDefinitions')
            wrapper = deepcopy(aois[0])
            wrapper.set('Name', 'LabPumpWrapper')
            ET.SubElement(wrapper.find('LocalTags'), 'LocalTag', Name='Child', DataType='LabPumpWatch')
            logic = wrapper.find(".//Routine[@Name='Logic']")
            logic.set('Type', 'RLL')
            logic.remove(logic.find('STContent'))
            content = ET.SubElement(logic, 'RLLContent')
            for index, text in enumerate(('LabPumpWatch(Child,RunSignal,0);',
                                          'XIC(AckSignal)ASO(Child.@AlarmSet,AckControl,0);')):
                ET.SubElement(ET.SubElement(content, 'Rung', Number=str(index), Type='N'), 'Text').text = text
            aois.append(wrapper)
            tag = controller.find("./Tags/Tag[@Name='PumpMonitor']")
            tag.set('DataType', 'LabPumpWrapper')
            tag.find('Data/Structure').set('DataType', 'LabPumpWrapper')
            controller.find(".//Rung[@Number='2']/Text").text = (
                'LabPumpWrapper(PumpMonitor,PumpRunSignal,PumpAcknowledge);')
            sheet = controller.find(".//Routine[@Name='AlarmSignals']/FBDContent/Sheet")
            for node in (sheet.find("IRef[@ID='1']"), sheet.find("ORef[@ID='6']")):
                node.set('Operand', node.get('Operand').replace('PumpMonitor.', 'PumpMonitor.Child.'))

        engine = self.engine(edit)
        self.assertEqual(engine.project.tag_alarm_issues, ())
        engine.memory.write('PumpRunSignal', True)
        engine.step(500)
        self.assertTrue(self.state(engine, 'PumpRunning', owner='PumpMonitor.Child')['in_alarm'])
        self.assertFalse(self.state(engine, 'PumpRunning', owner='PumpMonitor.Child')['acked'])
        engine.memory.write('PumpAcknowledge', True)
        engine.step(500)
        self.assertTrue(self.state(engine, 'PumpRunning', owner='PumpMonitor.Child')['acked'])

    def test_containing_alarm_set_operations_include_nested_alarms(self):
        def edit(controller):
            controller.find('.//Rung/Text').text = (
                'XIC(AcknowledgeAlarms)ASO(PumpStation.@AlarmSet,AcknowledgeControl,0);')

        engine = self.engine(edit)
        owners = 'PumpStation.Primary', 'PumpStation.Backup'
        for owner in (*owners, 'FeedPump'):
            engine.memory.write(f'{owner}.Pressure', 96)
        engine.step(500)
        engine.memory.write('AcknowledgeAlarms', True)
        engine.step(500)
        for owner in owners:
            self.assertTrue(self.state(engine, 'PressureHigh', owner=owner)['acked'])
        self.assertFalse(self.state(engine, 'PressureHigh', owner='FeedPump')['acked'])

    def test_aso_inside_aoi_has_instance_local_edges_and_queues(self):
        def edit(controller):
            tags = controller.find('Tags')
            standby = deepcopy(tags.find("Tag[@Name='PumpMonitor']"))
            standby.set('Name', 'StandbyMonitor')
            tags.append(standby)
            ladder = controller.find('.//RLLContent')
            rung = ET.SubElement(ladder, 'Rung', Number='3', Type='N')
            ET.SubElement(rung, 'Text').text = 'LabPumpWatch(StandbyMonitor,PumpRunSignal,0);'

        engine = self.engine(edit)
        engine.memory.write('PumpRunSignal', True)
        engine.step(500)
        engine.memory.write('PumpAcknowledge', True)
        engine.step(10)
        for owner in ('PumpMonitor', 'StandbyMonitor'):
            self.assertFalse(self.state(engine, 'PumpRunning', owner=owner)['acked'])
        self.assertTrue(engine.memory.read('PumpMonitor.AckControl.LastState'))
        self.assertFalse(engine.memory.read('StandbyMonitor.AckControl.LastState'))
        engine.step(490)
        self.assertTrue(self.state(engine, 'PumpRunning', owner='PumpMonitor')['acked'])
        self.assertFalse(self.state(engine, 'PumpRunning', owner='StandbyMonitor')['acked'])
        engine.memory.write('PumpRunSignal', False)
        engine.step(500)
        engine.memory.write('PumpRunSignal', True)
        engine.step(500)
        self.assertFalse(self.state(engine, 'PumpRunning', owner='PumpMonitor')['acked'])

    def test_nested_array_alarm_sets_use_the_full_member_path(self):
        def edit(controller):
            member = controller.find("./DataTypes/DataType[@Name='LabPumpStation']/Members/Member[@Name='Backup']")
            member.set('Dimension', '2')
            station = controller.find("./Tags/Tag[@Name='PumpStation']")
            station.find('AlarmConditions/AlarmCondition').set('Input', 'PumpStation.Backup[01].Pressure')
            structure = station.find('Data/Structure')
            backup = structure.find("StructureMember[@Name='Backup']")
            structure.remove(backup)
            array = ET.SubElement(structure, 'ArrayMember', Name='Backup', DataType='LabPumpStatus', Dimensions='2')
            for index in range(2):
                element = ET.SubElement(array, 'Element', Index=f'[{index}]')
                record = ET.SubElement(element, 'Structure', DataType='LabPumpStatus')
                record.append(deepcopy(backup[0]))
            controller.find('.//Rung/Text').text = (
                'XIC(AcknowledgeAlarms)ASO(PumpStation.Backup.@AlarmSet,AcknowledgeControl,0);')

        engine = self.engine(edit)
        self.assertEqual(engine.project.tag_alarm_issues, ())
        primary, first, second = 'PumpStation.Primary', 'PumpStation.Backup[0]', 'PumpStation.Backup[1]'
        for owner in (primary, first, second):
            engine.memory.write(f'{owner}.Pressure', 90)
        engine.step(500)
        self.assertTrue(self.state(engine, 'PressureHigh', owner=first)['in_alarm'])
        self.assertFalse(self.state(engine, 'PressureHigh', owner=second)['in_alarm'])
        engine.memory.write(f'{second}.Pressure', 96)
        engine.step(500)
        engine.memory.write('AcknowledgeAlarms', True)
        engine.step(500)
        self.assertTrue(self.state(engine, 'PressureHigh', owner=first)['acked'])
        self.assertTrue(self.state(engine, 'PressureHigh', owner=second)['acked'])
        self.assertFalse(self.state(engine, 'PressureHigh', owner=primary)['acked'])

    def test_unknown_input_restarts_delay_at_next_known_sample(self):
        engine = self.engine()
        engine.memory.write('TestSignal', True)
        engine.step(500)
        engine.memory.values['testsignal'] = None
        engine.step(500)
        self.assertIsNone(self.state(engine)['input'])
        engine.memory.write('TestSignal', True)
        engine.step(500)
        self.assertFalse(self.state(engine)['in_alarm'])
        engine.step(500)
        self.assertTrue(self.state(engine)['in_alarm'])

    def test_large_advance_samples_each_release_and_keeps_latched_alarm(self):
        def edit(controller):
            controller.find('.//AlarmCondition').set('Latched', 'true')

        engine = self.engine(edit)
        engine.memory.write('TestSignal', True)
        engine.step(1499)
        self.assertEqual(self.state(engine)['changed_at_ms'], 1000)
        engine.memory.write('TestSignal', False)
        engine.step(1501)
        self.assertTrue(self.state(engine)['in_alarm'])
        self.assertEqual(self.state(engine)['sampled_at_ms'], 3000)

    def test_ladder_acknowledge_and_st_count_reset_wait_for_next_sample(self):
        engine = self.engine()
        memory = engine.memory
        memory.write('StatusWord', 0)
        engine.step(500)
        self.assertFalse(self.state(engine, 'BitNotSet')['acked'])
        self.assertEqual(self.state(engine, 'BitNotSet')['alarm_count'], 1)
        memory.write('AcknowledgeAlarms', True)
        memory.write('ResetCountControl.EnableIn', True)
        engine.step(10)
        self.assertTrue(memory.read('AcknowledgeControl.EnableOut'))
        self.assertTrue(memory.read('ResetCountControl.EnableOut'))
        self.assertFalse(self.state(engine, 'BitNotSet')['acked'])
        self.assertEqual(self.state(engine, 'BitNotSet')['alarm_count'], 1)
        engine.step(490)
        self.assertTrue(self.state(engine, 'BitNotSet')['acked'])
        self.assertEqual(self.state(engine, 'BitNotSet')['alarm_count'], 0)
        memory.write('StatusWord', 4)
        engine.step(500)
        memory.write('StatusWord', 0)
        engine.step(500)
        self.assertFalse(self.state(engine, 'BitNotSet')['acked'])
        self.assertEqual(self.state(engine, 'BitNotSet')['alarm_count'], 1)

    def test_program_membership_and_excluded_condition(self):
        def edit(controller, excluded):
            program = controller.find('./Programs/Program')
            tag = controller.find("./Tags/Tag[@Name='StatusWord']")
            controller.find('Tags').remove(tag)
            program.find('Tags').append(tag)
            tag.find('.//AlarmCondition').set('GroupOperExcluded', str(excluded).lower())
            program.find('.//STContent/Line').text = r'ASO(\THIS.@AlarmSet,ResetCountControl,3);'
            controller.find('.//Rung/Text').text = 'XIC(AcknowledgeAlarms)ASO(TestSignal.@AlarmSet,AcknowledgeControl,3);'

        for excluded in (False, True):
            with self.subTest(excluded=excluded):
                engine = self.engine(lambda root: edit(root, excluded))
                memory = engine.memory
                memory.write('Program:MainProgram.StatusWord', 0)
                memory.write('TestSignal', True)
                memory.write('ResetCountControl.EnableIn', True)
                engine.step(1000)
                self.assertTrue(self.state(engine)['in_alarm'])
                self.assertEqual(self.state(engine, 'BitNotSet')['in_alarm'], excluded)
                self.assertEqual(self.state(engine, 'BitNotSet')['disabled'], not excluded)
                memory.write('AcknowledgeAlarms', True)
                engine.step(500)
                self.assertTrue(self.state(engine)['disabled'])
                self.assertEqual(self.state(engine, 'BitNotSet')['disabled'], not excluded)

    def test_last_queued_enable_and_suppression_operations_win(self):
        def configure(controller, first, last):
            controller.find('.//Rung/Text').text = (
                f'XIC(AcknowledgeAlarms)ASO(StatusWord.@AlarmSet,AcknowledgeControl,{first});')
            controller.find(".//Routine[@Name='ResetCounts']/STContent/Line").text = (
                f'ASO(StatusWord.@AlarmSet,ResetCountControl,{last});')

        for first, last, status in ((2, 3, 'disabled'), (3, 2, 'disabled'),
                                    (5, 6, 'suppressed'), (6, 5, 'suppressed')):
            with self.subTest(first=first, last=last):
                engine = self.engine(lambda root: configure(root, first, last))
                engine.memory.write('AcknowledgeAlarms', True)
                engine.memory.write('ResetCountControl.EnableIn', True)
                engine.step(500)
                self.assertEqual(self.state(engine, 'BitNotSet')[status], last in (3, 5))

    def test_reset_latched_alarm_requires_normal_input(self):
        def edit(controller):
            controller.find('.//AlarmCondition').set('Latched', 'true')
            controller.find('.//Rung/Text').text = (
                'XIC(AcknowledgeAlarms)ASO(TestSignal.@AlarmSet,AcknowledgeControl,1);')

        engine = self.engine(edit)
        memory = engine.memory
        memory.write('TestSignal', True)
        engine.step(1000)
        memory.write('AcknowledgeAlarms', True)
        engine.step(500)
        self.assertTrue(self.state(engine)['in_alarm'])
        memory.write('TestSignal', False)
        memory.write('AcknowledgeAlarms', False)
        engine.step(500)
        self.assertTrue(self.state(engine)['in_alarm'])
        memory.write('AcknowledgeAlarms', True)
        engine.step(500)
        self.assertFalse(self.state(engine)['in_alarm'])
        self.assertEqual(self.state(engine)['changed_at_ms'], 2500)

    def test_queued_request_and_edge_roll_back_when_a_later_rung_faults(self):
        def edit(controller):
            controller.find('.//Rung[@Number="1"]/Text').text = (
                'XIC(AcknowledgeAlarms)CPT(StatusWord,1/0);')

        engine = self.engine(edit)
        memory = engine.memory
        memory.write('StatusWord', 0)
        engine.step(500)
        memory.write('AcknowledgeAlarms', True)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(100)
        self.assertFalse(memory.read('AcknowledgeControl.LastState'))
        memory.write('AcknowledgeAlarms', False)
        engine.step(500)
        self.assertFalse(self.state(engine, 'BitNotSet')['acked'])

    def test_unsupported_operation_is_visible(self):
        def edit(controller):
            controller.find('.//Rung/Text').text = 'ASO(::THIS.@AlarmSet,AcknowledgeControl,8);'

        engine = self.engine(edit, check=False)
        self.assertIn('ASO operation requires an immediate decimal 0..7', ' '.join(engine.blockers))

    def test_shelf_tracks_active_state_and_expires_on_alarm_clock(self):
        engine = self.engine()
        engine.tag_alarms.request_shelve('StatusWord', 'BitNotSet')
        engine.memory.write('StatusWord', 0)
        engine.step(500)
        shelved = self.state(engine, 'BitNotSet')
        self.assertEqual(shelved['shelved_until_ms'], 60_500)
        self.assertTrue(shelved['in_alarm'])
        self.assertTrue(shelved['acked'])
        self.assertFalse(shelved['shelve_pending'])
        engine.step(59_999)
        self.assertEqual(self.state(engine, 'BitNotSet')['shelved_until_ms'], 60_500)
        engine.step(1)
        expired = self.state(engine, 'BitNotSet')
        self.assertIsNone(expired['shelved_until_ms'])
        self.assertTrue(expired['in_alarm'])
        self.assertFalse(expired['acked'])
        self.assertEqual(expired['alarm_count'], 1)

    def test_operator_requests_are_readable_until_the_next_alarm_sample(self):
        from logixlab.alarm_operands import read, write

        engine = self.engine()
        owner, name = 'StatusWord', 'BitNotSet'
        engine.memory.write(owner, 0)
        engine.step(500)
        self.assertFalse(self.state(engine, name)['acked'])
        engine.tag_alarms.request_operator(owner, name, 'OperAck')
        engine.tag_alarms.request_operator(owner, name, 'AlarmCountReset')
        ack = f'{owner}.@Alarms.{name}.OperAck'
        self.assertEqual(read(engine, ack, ''), ('BOOL', True))
        with self.assertRaisesRegex(ModelError, 'read-only'):
            write(engine, ack, '', True)
        engine.step(499)
        self.assertFalse(self.state(engine, name)['acked'])
        engine.step(1)
        self.assertTrue(self.state(engine, name)['acked'])
        self.assertEqual(self.state(engine, name)['alarm_count'], 0)
        self.assertEqual(read(engine, ack, ''), ('BOOL', False))
        self.assertEqual(self.state(engine, name)['operator_pending'], [])

    def test_operator_enable_and_unshelve_follow_shared_alarm_precedence(self):
        engine = self.engine()
        owner, name = 'StatusWord', 'BitNotSet'
        engine.tag_alarms.request_shelve(owner, name)
        engine.tag_alarms.request_operator(owner, name, 'OperUnshelve')
        engine.tag_alarms.request_operator(owner, name, 'OperEnable')
        engine.tag_alarms.request_operator(owner, name, 'OperDisable')
        engine.step(500)
        state = self.state(engine, name)
        self.assertIsNone(state['shelved_until_ms'])
        self.assertFalse(state['disabled'])
        self.assertFalse(state['shelve_pending'])
        self.assertEqual(state['operator_pending'], [])

    def test_alarm_history_records_committed_changes_in_sample_order(self):
        engine = self.engine()
        engine.memory.write('StatusWord', 0)
        engine.step(500)
        engine.tag_alarms.request_operator('StatusWord', 'BitNotSet', 'OperAck')
        engine.step(500)
        engine.step(500)
        engine.memory.write('StatusWord', 4)
        engine.step(500)
        history = [event for event in engine.tag_alarms.history if event['name'] == 'BitNotSet']
        self.assertEqual([(event['ms'], event['changes'], event['input']) for event in history], [
            (500, ['In alarm', 'Unacknowledged'], False),
            (1000, ['Acknowledged'], False),
            (2000, ['Returned to normal'], True),
        ])
        self.assertEqual(history[0]['severity'], 700)
        self.assertEqual(history[0]['input_tag'], 'StatusWord.2')
        self.assertIs(history[0]['trip_value'], False)

    def test_alarm_history_preserves_deviation_sample_and_effective_severity(self):
        from logixlab.alarm_operands import write

        engine = self.engine()
        write(engine, 'DeviationInput.@Alarms.DeviationHigh.Severity', '', 1300)
        engine.memory.write('DeviationTarget', 45)
        engine.step(500)
        engine.step(500)
        event = next(row for row in engine.tag_alarms.history
                     if row['name'] == 'DeviationHigh' and 'In alarm' in row['changes'])
        engine.memory.write('DeviationInput', 51)
        write(engine, 'DeviationInput.@Alarms.DeviationHigh.Severity', '', 200)
        self.assertEqual((event['input'], event['target'], event['severity']), (50, 45, 1000))
        self.assertEqual(event['target_tag'], 'DeviationTarget')
        self.assertEqual(event['limit'], 5)

    def test_alarm_history_captures_associated_values_without_changing_evaluation(self):
        def edit(controller):
            alarm = controller.find(".//AlarmCondition[@Name='BitNotSet']")
            alarm.attrib.update(AssocTag2='TopAlarmName', AssocTag3='BitAlarmDetectedAt',
                                AssocTag4='PumpBank[StatusWord].Pressure')
            alarm.find(".//Text[@Lang='en-US']").text = (
                '/*S:0 %ConditionName*/ /*S:0 %Tag2*/ /*N:22 %Tag3 ZEROFILL DP:1*/ '
                '/*N:3 %Tag4 NOFILL DP:0*/ /*S:5 %Tag2*/'
            )
            main = controller.find(".//Routine[@Name='MainRoutine']/RLLContent")
            for number in ('13', '16'):
                main.remove(main.find(f"Rung[@Number='{number}']"))

        engine = self.engine(edit)
        engine.memory.write('StatusWord', 0)
        engine.memory.write_string('TopAlarmName', 'Batch 42')
        exact_value = (1 << 53) + 3
        engine.memory.write('BitAlarmDetectedAt', exact_value)
        engine.step(500)
        engine.memory.write_string('TopAlarmName', 'Batch 43')
        engine.tag_alarms.request_operator('StatusWord', 'BitNotSet', 'OperAck')
        engine.step(500)

        activation, acknowledgment = [event for event in engine.tag_alarms.history if event['name'] == 'BitNotSet']
        tags = activation['associated_tags']
        self.assertEqual([(row['slot'], row['type'], row['value']) for row in tags],
                         [(1, 'DINT', 0), (2, 'STRING', 'Batch 42'), (3, 'LINT', str(exact_value)), (4, None, None)])
        self.assertIn('fixed', tags[3]['problem'])
        self.assertEqual(acknowledgment['associated_tags'][1]['value'], 'Batch 43')
        self.assertEqual(activation['messages'][0]['rendered_text'],
                         'TRIP Batch 42 00009007199254740995.0 *** /*S:5 %Tag2*/')
        self.assertIn('Batch 43', acknowledgment['messages'][0]['rendered_text'])
        self.assertTrue(self.state(engine, 'BitNotSet')['in_alarm'])

    def test_alarm_definition_associated_tag_uses_its_nested_instance(self):
        def edit(controller):
            definition = controller.find(".//MemberAlarmDefinition[@Name='PressureHigh']")
            definition.set('AssocTag3', 'LabPumpStatus.Pressure')

        engine = self.engine(edit)
        engine.memory.write('PumpStation.Primary.Pressure', 85)
        engine.memory.write('PumpStation.Backup.Pressure', 96)
        engine.step(500)
        events = {event['owner']: event for event in engine.tag_alarms.history if event['name'] == 'PressureHigh'}
        for instance, pressure in (('Primary', 85), ('Backup', 96)):
            owner = f'PumpStation.{instance}'
            self.assertEqual(events[owner]['associated_tags'],
                             [{'slot': 3, 'tag': f'{owner}.Pressure', 'type': 'REAL', 'value': pressure}])

    def test_snapshot_preserves_alarm_history_and_pending_state_after_reset(self):
        from logixlab.server import Application

        app = Application(self.enterContext(tempfile.TemporaryDirectory()))
        self.addCleanup(app.close)
        app.command('demo', {'sample': 'TagAlarmLab'})
        app.command('write', {'tag': 'StatusWord', 'value': 0})
        app.command('step', {'dt': 500})
        app.command('tag-alarm-command', {
            'project_generation': app.generation, 'owner': 'StatusWord',
            'name': 'BitNotSet', 'command': 'OperAck',
        })
        exported = app.command('snapshot', {})
        current = app.state()
        self.assertEqual(exported['tag_alarm_history'], current['tag_alarm_history'])
        self.assertEqual(exported['tag_based_alarms'], current['tag_based_alarms'])
        app.command('reset', {})
        self.assertEqual(app.command('snapshot', {})['tag_alarm_history'], [])
        self.assertEqual(exported['tag_alarm_history'][0]['changes'], ['In alarm', 'Unacknowledged'])
        alarm = next(row for row in exported['tag_based_alarms'] if row['name'] == 'BitNotSet')
        self.assertEqual(alarm['operator_pending'], ['operack'])
        self.assertEqual(alarm['alarm_class'], 'Equipment')
        self.assertEqual(alarm['hmi_group'], 'Conveyor')
        self.assertEqual([entry['language'] for entry in alarm['messages']], ['en-US', 'es-ES'])
        messages = exported['tag_alarm_history'][0]['messages']
        self.assertEqual(messages[0]['text'], alarm['messages'][0]['text'])
        self.assertEqual(messages[0]['rendered_text'], 'Conveyor ready input is 0. Level was 50.0.')
        self.assertEqual(messages[1], alarm['messages'][1])

    def test_inherited_alarm_uses_saved_instance_metadata_when_present(self):
        def edit(controller):
            instance = controller.find("./Tags/Tag[@Name='PumpStation']/AlarmConditions/AlarmCondition")
            config = ET.SubElement(instance, 'AlarmConfig')
            ET.SubElement(config, 'AlarmClass').text = 'Standby'
            messages = ET.SubElement(config, 'Messages')
            message = ET.SubElement(messages, 'Message', Type='CAM')
            ET.SubElement(message, 'Text', Lang='fr-FR').text = 'Pompe de secours'

        engine = self.engine(edit)
        engine.memory.write('PumpStation.Primary.Pressure', 85)
        engine.memory.write('PumpStation.Backup.Pressure', 96)
        engine.step(500)
        events = {event['owner']: event for event in engine.tag_alarms.history if event['name'] == 'PressureHigh'}
        self.assertEqual(events['PumpStation.Primary']['alarm_class'], 'Process')
        backup = events['PumpStation.Backup']
        self.assertEqual(backup['alarm_class'], 'Standby')
        self.assertEqual(backup['hmi_group'], 'Pumps')
        self.assertEqual(backup['messages'], [{'language': 'fr-FR', 'text': 'Pompe de secours'}])

    def test_st_unshelve_beats_same_boundary_shelve_and_retains_pending_ack(self):
        engine = self.engine()
        engine.memory.write('StatusWord', 0)
        engine.tag_alarms.request_shelve('statusword', 'bitnotset')
        engine.step(500)
        engine.tag_alarms.request_shelve('StatusWord', 'BitNotSet')
        engine.memory.write('UnshelveControl.EnableIn', True)
        engine.step(10)
        self.assertEqual(self.state(engine, 'BitNotSet')['shelved_until_ms'], 60_500)
        engine.step(490)
        state = self.state(engine, 'BitNotSet')
        self.assertIsNone(state['shelved_until_ms'])
        self.assertFalse(state['shelve_pending'])
        self.assertTrue(state['in_alarm'])
        self.assertFalse(state['acked'])

    def test_reshelve_clamps_duration_and_prescan_preserves_state(self):
        def edit(controller):
            condition = controller.find(".//AlarmCondition[@Name='BitNotSet']")
            condition.set('ShelveDuration', '8')
            condition.set('MaxShelveDuration', '2')

        engine = self.engine(edit)
        engine.tag_alarms.request_shelve('StatusWord', 'BitNotSet')
        engine.step(500)
        self.assertEqual(self.state(engine, 'BitNotSet')['shelved_until_ms'], 120_500)
        engine.tag_alarms.request_shelve('StatusWord', 'BitNotSet')
        engine.enter_run()
        self.assertEqual(self.state(engine, 'BitNotSet')['shelved_until_ms'], 120_500)
        self.assertTrue(self.state(engine, 'BitNotSet')['shelve_pending'])
        engine.step(500)
        self.assertEqual(self.state(engine, 'BitNotSet')['shelved_until_ms'], 121_000)

    def test_failed_advance_restores_an_operator_shelf_request(self):
        def edit(controller):
            controller.find('.//Rung/Text').text = 'CPT(StatusWord,1/0);'

        engine = self.engine(edit)
        engine.tag_alarms.request_shelve('StatusWord', 'BitNotSet')
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(1500)
        state = self.state(engine, 'BitNotSet')
        self.assertTrue(state['shelve_pending'])
        self.assertIsNone(state['shelved_until_ms'])
        self.assertEqual(engine.time_ms, 0)

    def test_live_shelf_duration_and_maximum_apply_on_reshelve(self):
        from logixlab.alarm_operands import read

        engine = self.engine()
        engine.tag_alarms.request_shelve('StatusWord', 'BitNotSet')
        engine.step(500)
        engine.memory.write('ApplyBitAlarmShelf', True)
        engine.step(500)
        alarm = 'StatusWord.@Alarms.BitNotSet'
        self.assertEqual(read(engine, f'{alarm}.ShelveDuration', ''), ('DINT', 4))
        self.assertEqual(read(engine, f'{alarm}.MaxShelveDuration', ''), ('DINT', 2))
        self.assertEqual(self.state(engine, 'BitNotSet')['shelve_minutes'], 2)
        self.assertEqual(self.state(engine, 'BitNotSet')['shelved_until_ms'], 60_500)

        engine.tag_alarms.request_shelve('StatusWord', 'BitNotSet')
        engine.step(500)
        self.assertEqual(self.state(engine, 'BitNotSet')['shelved_until_ms'], 121_500)
        engine.tag_alarms.request_shelve('StatusWord', 'BitNotSet')
        engine.memory.write('BitAlarmMaxShelfMinutes', 3)
        engine.step(500)
        self.assertEqual(self.state(engine, 'BitNotSet')['shelved_until_ms'], 182_000)

    def test_shelf_setting_can_enable_requests_and_disable_a_queued_shelf(self):
        from logixlab.alarm_operands import write

        engine = self.engine()
        owner, name = 'TestSignal', 'SignalHigh'
        with self.assertRaisesRegex(ModelError, 'configured duration'):
            engine.tag_alarms.request_shelve(owner, name)
        write(engine, f'{owner}.@Alarms.{name}.ShelveDuration', '', 5)
        write(engine, f'{owner}.@Alarms.{name}.MaxShelveDuration', '', 2)
        self.assertEqual(self.state(engine)['shelve_minutes'], 2)
        engine.tag_alarms.request_shelve(owner, name)
        write(engine, f'{owner}.@Alarms.{name}.MaxShelveDuration', '', 0)
        engine.step(500)
        self.assertIsNone(self.state(engine)['shelved_until_ms'])
        self.assertFalse(self.state(engine)['shelve_pending'])
        with self.assertRaisesRegex(ModelError, 'nonnegative'):
            write(engine, f'{owner}.@Alarms.{name}.ShelveDuration', '', -1)

    def test_sfc_postscan_clears_control_and_preserves_queued_request(self):
        def edit(root, body):
            source = ET.parse(SAMPLE).find('Controller/Tags')
            target = root.find('Controller/Tags')
            for name in ('StatusWord', 'AcknowledgeControl'):
                target.append(deepcopy(source.find(f"Tag[@Name='{name}']")))
            ET.SubElement(body, 'Line', Number=str(len(body))).text = (
                'ASO(StatusWord.@AlarmSet,AcknowledgeControl,0);')

        engine = test_sfc_action_instructions.ActionInstructionTests.lab(self, edit)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('StatusWord', 0)
        engine.step(500)
        self.assertFalse(self.state(engine, 'BitNotSet')['acked'])
        memory.write('AcknowledgeControl.EnableIn', True)
        engine.step(10)
        self.assertTrue(memory.read('AcknowledgeControl.LastState'))
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('AcknowledgeControl.EnableIn'))
        self.assertFalse(memory.read('AcknowledgeControl.EnableOut'))
        self.assertFalse(memory.read('AcknowledgeControl.LastState'))
        self.assertFalse(self.state(engine, 'BitNotSet')['acked'])
        engine.step(480)
        self.assertTrue(self.state(engine, 'BitNotSet')['acked'])

    def test_sfc_transition_combines_alarm_state_and_a_sequence_permissive(self):
        def edit(root, _):
            source = ET.parse(SAMPLE).find("Controller/Tags/Tag[@Name='StatusWord']")
            root.find('Controller/Tags').append(deepcopy(source))
            transition = root.find('.//Transition/Condition/STContent/Line')
            transition.text = 'StatusWord.@Alarms.BitNotSet.InAlarm AND FinishRequest;'

        engine = test_sfc_action_instructions.ActionInstructionTests.lab(self, edit)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('StatusWord', 0)
        engine.step(500)
        self.assertFalse(engine.memory.read('Complete.X'))
        engine.step(10)
        self.assertFalse(engine.memory.read('Complete.X'))
        engine.memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(engine.memory.read('Complete.X'))

    def test_alarm_timestamps_keep_first_detection_and_exact_lint_reads(self):
        from logixlab.alarm_operands import read

        engine = self.engine()
        def alarm_time(owner, name, field):
            return read(engine, f'{owner}.@Alarms.{name}.{field}', '')[1]

        base = (1 << 53) + 17
        engine.memory.write('StatusWord', 0)
        engine.memory.write('TestSignal', True)
        with patch.object(engine, 'wall_time', return_value=base):
            engine.step(500)
        self.assertEqual(alarm_time('TestSignal', 'SignalHigh', 'InAlarmTime'), 0)
        self.assertEqual(engine.memory.read('BitAlarmDetectedAt'), 0)
        engine.memory.write('AcknowledgeBitAlarm', True)
        with patch.object(engine, 'wall_time', return_value=base + 1000):
            engine.step(500)
            engine.step(1)
        self.assertEqual(alarm_time('TestSignal', 'SignalHigh', 'InAlarmTime'), base)
        self.assertEqual(alarm_time('TestSignal', 'SignalHigh', 'AckTime'), base)
        self.assertEqual(engine.memory.read('BitAlarmDetectedAt'), base)
        self.assertEqual(engine.memory.read('BitAlarmAcknowledgedAt'), base + 1000)
        engine.memory.write('StatusWord', 4)
        engine.memory.write('ResetCountControl.EnableIn', True)
        with patch.object(engine, 'wall_time', return_value=base + 2000):
            engine.step(499)
        self.assertEqual(alarm_time('StatusWord', 'BitNotSet', 'RetToNormalTime'), base + 2000)
        self.assertEqual(alarm_time('StatusWord', 'BitNotSet', 'AlarmCountResetTime'), base + 2000)

    def test_shelf_timestamps_record_schedule_and_early_unshelve(self):
        from logixlab.alarm_operands import read

        engine = self.engine()
        engine.tag_alarms.request_shelve('StatusWord', 'BitNotSet')
        with patch.object(engine, 'wall_time', return_value=1000):
            engine.step(500)
        self.assertEqual(read(engine, 'StatusWord.@Alarms.BitNotSet.ShelveTime', '')[1], 1000)
        self.assertEqual(read(engine, 'StatusWord.@Alarms.BitNotSet.UnShelveTime', '')[1], 60_001_000)
        engine.memory.write('UnshelveControl.EnableIn', True)
        with patch.object(engine, 'wall_time', return_value=3000):
            engine.step(500)
        self.assertEqual(read(engine, 'StatusWord.@Alarms.BitNotSet.UnShelveTime', '')[1], 3000)

    def test_alarm_timestamps_roll_back_if_a_later_release_faults(self):
        from logixlab.alarm_operands import read

        def edit(controller):
            controller.find('Tasks/Task').attrib.update(Type='PERIODIC', Rate='1500')
            controller.find('.//Rung/Text').text = 'CPT(StatusWord,1/0);'

        engine = self.engine(edit)
        engine.memory.write('StatusWord', 0)
        with patch.object(engine.tag_alarms, 'timestamp', return_value=1234) as stamp:
            with self.assertRaisesRegex(ModelError, 'zero'):
                engine.step(1500)
        stamp.assert_called_once()
        self.assertEqual(read(engine, 'StatusWord.@Alarms.BitNotSet.InAlarmTime', '')[1], 0)
        self.assertIsNone(self.state(engine, 'BitNotSet')['sampled_at_ms'])

    def test_complex_alarm_expression_is_rejected_with_a_specific_diagnostic(self):
        def edit(controller):
            content = controller.find(".//Routine[@Name='ResetCounts']/STContent")
            content.find("Line[@Number='7']").text = (
                'BitAlarmNextCount := StatusWord.@Alarms.BitNotSet.AlarmCount + '
                '::THIS.@AlarmSet.DisabledCount + 1;')

        engine = self.engine(edit, check=False)
        self.assertIn('single Structured Text operator', ' '.join(engine.blockers))

    def test_strict_pickup_and_high_deadband_with_on_and_off_delays(self):
        engine = self.engine()
        memory = engine.memory
        memory.write('TestLevel', 80)
        engine.step(1000)
        self.assertFalse(self.state(engine, 'LevelHigh')['in_alarm'])
        memory.write('TestLevel', 81)
        engine.step(500)
        self.assertFalse(self.state(engine, 'LevelHigh')['in_alarm'])
        engine.step(500)
        self.assertTrue(self.state(engine, 'LevelHigh')['in_alarm'])
        self.assertEqual(self.state(engine, 'LevelHigh')['changed_at_ms'], 2000)
        memory.write('TestLevel', 79)
        engine.step(1000)
        self.assertTrue(self.state(engine, 'LevelHigh')['in_alarm'])
        memory.write('TestLevel', 78)
        engine.step(500)
        self.assertTrue(self.state(engine, 'LevelHigh')['in_alarm'])
        engine.step(500)
        self.assertFalse(self.state(engine, 'LevelHigh')['in_alarm'])
        self.assertEqual(self.state(engine, 'LevelHigh')['changed_at_ms'], 4000)

    def test_inclusive_low_deadband_and_alarm_set_acknowledge(self):
        engine = self.engine()
        memory = engine.memory
        memory.write('TestLevel', 20)
        engine.step(500)
        self.assertTrue(self.state(engine, 'LevelLow')['in_alarm'])
        self.assertFalse(self.state(engine, 'LevelLow')['acked'])
        memory.write('AcknowledgeAlarms', True)
        memory.write('TestLevel', 22)
        engine.step(500)
        self.assertTrue(self.state(engine, 'LevelLow')['in_alarm'])
        self.assertTrue(self.state(engine, 'LevelLow')['acked'])
        memory.write('TestLevel', 22.25)
        engine.step(500)
        self.assertFalse(self.state(engine, 'LevelLow')['in_alarm'])

    def test_integer_sample_keeps_low_bit_and_publishes_exact_input(self):
        def edit(controller):
            tag = controller.find("./Tags/Tag[@Name='TestLevel']")
            tag.set('DataType', 'DINT')
            tag.find('.//DataValue').attrib.update(DataType='DINT', Value='16777216')
            tag.find('.//AlarmCondition').set('Limit', '16777216')

        engine = self.engine(edit)
        engine.memory.write('TestLevel', 16777217)
        engine.step(1000)
        alarm = self.state(engine, 'LevelHigh')
        self.assertEqual(alarm['input'], 16777217)
        self.assertTrue(alarm['in_alarm'])

    def test_invalid_level_configuration_does_not_hide_valid_alarms(self):
        def edit(controller):
            levels = controller.find("./Tags/Tag[@Name='TestLevel']/AlarmConditions")
            levels[0].set('Limit', '1e50')
            levels[1].set('Deadband', '-1')
            program = controller.find("./Programs/Program")
            ladder = program.find("Routines/Routine[@Name='MainRoutine']/RLLContent")
            for number in ('6', '7'):
                ladder.remove(ladder.find(f"Rung[@Number='{number}']"))
            text = program.find("Routines/Routine[@Name='ResetCounts']/STContent")
            for line in list(text)[3:]:
                text.remove(line)

        engine = self.engine(edit)
        self.assertEqual(engine.report()['tag_based_alarms']['evaluated'], 14)
        issues = {row['name']: row['reason'] for row in engine.project.tag_alarm_issues}
        self.assertIn('finite REAL', issues['LevelHigh'])
        engine.memory.write('TestLevel', 19)
        engine.step(500)
        low = self.state(engine, 'LevelLow')
        self.assertEqual(low['status'], 17)
        self.assertTrue(low['in_alarm'])

    def test_nonfinite_analog_sample_restarts_unfinished_delay(self):
        engine = self.engine()
        engine.memory.write('TestLevel', 82)
        engine.step(500)
        engine.memory.values['testlevel'] = float('nan')
        engine.step(500)
        self.assertIsNone(self.state(engine, 'LevelHigh')['input'])
        engine.memory.write('TestLevel', 82)
        engine.step(500)
        self.assertFalse(self.state(engine, 'LevelHigh')['in_alarm'])
        engine.step(500)
        self.assertTrue(self.state(engine, 'LevelHigh')['in_alarm'])

    def test_deviation_follows_live_target_with_independent_delays(self):
        engine = self.engine()
        memory = engine.memory
        memory.write('DeviationTarget', 45)
        engine.step(500)
        self.assertFalse(self.state(engine, 'DeviationHigh')['in_alarm'])
        engine.step(500)
        high = self.state(engine, 'DeviationHigh')
        self.assertTrue(high['in_alarm'])
        self.assertEqual((high['input'], high['target']), (50, 45))
        memory.write('DeviationTarget', 46)
        engine.step(500)
        self.assertTrue(self.state(engine, 'DeviationHigh')['in_alarm'])
        memory.write('DeviationTarget', 55)
        engine.step(500)
        self.assertTrue(self.state(engine, 'DeviationHigh')['in_alarm'])
        self.assertTrue(self.state(engine, 'DeviationLow')['in_alarm'])
        engine.step(500)
        self.assertFalse(self.state(engine, 'DeviationHigh')['in_alarm'])
        memory.write('DeviationTarget', 54)
        engine.step(500)
        self.assertTrue(self.state(engine, 'DeviationLow')['in_alarm'])
        memory.write('DeviationTarget', 53)
        engine.step(500)
        self.assertFalse(self.state(engine, 'DeviationLow')['in_alarm'])

    def test_unknown_target_cancels_pending_deviation(self):
        engine = self.engine()
        engine.memory.write('DeviationTarget', 44)
        engine.step(500)
        engine.memory.values['deviationtarget'] = None
        engine.step(500)
        current = self.state(engine, 'DeviationHigh')
        self.assertEqual(current['input'], 50)
        self.assertIsNone(current['target'])
        engine.memory.write('DeviationTarget', 44)
        engine.step(500)
        self.assertFalse(self.state(engine, 'DeviationHigh')['in_alarm'])
        engine.step(500)
        self.assertTrue(self.state(engine, 'DeviationHigh')['in_alarm'])

    def test_deviation_rejects_invalid_targets_without_blocking_other_alarms(self):
        for bad_target in ('UnknownTag', 'TestSignal', 'StatusWord[OtherIndex]'):
            with self.subTest(target=bad_target):
                def edit(controller):
                    alarm = controller.find(".//AlarmCondition[@Name='DeviationHigh']")
                    alarm.set('TargetTag', bad_target)

                engine = self.engine(edit)
                self.assertEqual(engine.report()['tag_based_alarms']['evaluated'], 14)
                issues = engine.project.tag_alarm_issues
                self.assertEqual([row['name'] for row in issues], ['DeviationHigh'])
                self.assertIn('TargetTag', issues[0]['reason'])

    def test_program_deviation_reads_local_target_before_controller_tag(self):
        def edit(controller):
            tags = controller.find('Tags')
            local = controller.find('Programs/Program/Tags')
            monitored = tags.find("Tag[@Name='DeviationInput']")
            tags.remove(monitored)
            local.append(monitored)
            target = deepcopy(tags.find("Tag[@Name='DeviationTarget']"))
            target.find('.//DataValue').set('Value', '45.0')
            local.append(target)

        engine = self.engine(edit)
        engine.step(1000)
        high = self.state(engine, 'DeviationHigh')
        self.assertEqual(high['owner'], 'Program:MainProgram.DeviationInput')
        self.assertEqual(high['target'], 45)
        self.assertTrue(high['in_alarm'])
        self.assertEqual(engine.memory.read('DeviationTarget'), 50)

    def test_rate_needs_two_samples_and_trips_at_inclusive_signed_limits(self):
        engine = self.engine()
        engine.step(500)
        first = self.state(engine, 'FastRise')
        self.assertIsNone(first['rate'])
        self.assertFalse(first['in_alarm'])
        engine.memory.write('RateInput', 55)
        engine.step(500)
        self.assertEqual(self.state(engine, 'FastRise')['rate'], 10)
        self.assertTrue(self.state(engine, 'FastRise')['in_alarm'])
        self.assertFalse(self.state(engine, 'FastFall')['in_alarm'])
        engine.memory.write('RateInput', 50)
        engine.step(500)
        self.assertEqual(self.state(engine, 'FastFall')['rate'], -10)
        self.assertFalse(self.state(engine, 'FastRise')['in_alarm'])
        self.assertTrue(self.state(engine, 'FastFall')['in_alarm'])
        engine.step(500)
        self.assertEqual(self.state(engine, 'FastFall')['rate'], 0)
        self.assertFalse(self.state(engine, 'FastFall')['in_alarm'])

    def test_invalid_sample_discards_rate_baseline_and_cancels_pending_delay(self):
        def edit(controller):
            alarm = controller.find(".//AlarmCondition[@Name='FastRise']")
            alarm.set('DelayOn', '500')

        engine = self.engine(edit)
        engine.step(500)
        engine.memory.write('RateInput', 55)
        engine.step(500)
        self.assertEqual(self.state(engine, 'FastRise')['rate'], 10)
        self.assertFalse(self.state(engine, 'FastRise')['in_alarm'])
        engine.memory.values['rateinput'] = None
        engine.step(500)
        self.assertIsNone(self.state(engine, 'FastRise')['rate'])
        engine.memory.write('RateInput', 80)
        engine.step(500)
        self.assertIsNone(self.state(engine, 'FastRise')['rate'])
        engine.memory.write('RateInput', 85)
        engine.step(500)
        self.assertFalse(self.state(engine, 'FastRise')['in_alarm'])
        engine.memory.write('RateInput', 90)
        engine.step(500)
        self.assertTrue(self.state(engine, 'FastRise')['in_alarm'])

    def test_rate_uses_each_release_inside_one_advance_and_supports_aso(self):
        def edit(controller):
            task = controller.find('Tasks/Task')
            task.attrib.update(Type='PERIODIC', Rate='250')
            controller.find('.//Rung/Text').text = 'ADD(RateInput,3.0,RateInput);'
            ET.SubElement(controller.find('Tasks'), 'Task', Name='Secondary', Type='CONTINUOUS',
                          Priority='10', Class='Standard', InhibitTask='false')

        engine = self.engine(edit)
        engine.step(1500)
        rise = self.state(engine, 'FastRise')
        self.assertEqual(rise['rate'], 12)
        self.assertEqual(rise['changed_at_ms'], 1000)
        self.assertEqual(rise['input'], 68)
        engine.memory.write('ResetCountControl.EnableIn', True)
        engine.step(500)
        self.assertEqual(self.state(engine, 'FastRise')['alarm_count'], 0)
        self.assertTrue(self.state(engine, 'FastRise')['in_alarm'])

    def test_rate_limit_profiles_and_signed_fall_import(self):
        def edit(controller):
            rise = controller.find(".//AlarmCondition[@Name='FastRise']")
            rise.set('Limit', '-1.0')
            fall = controller.find(".//AlarmCondition[@Name='FastFall']")
            fall.set('Limit', '-10.0')

        engine = self.engine(edit)
        self.assertEqual(engine.project.tag_alarm_issues, ())
        engine.step(500)
        self.assertEqual(self.state(engine, 'FastRise')['status'], 9)
        engine.memory.write('RateInput', 45)
        engine.step(500)
        self.assertTrue(self.state(engine, 'FastFall')['in_alarm'])

    def test_live_input_fault_and_severity_diagnostics_do_not_disable_alarm(self):
        from logixlab.alarm_operands import read, write

        engine = self.engine()
        ref = 'StatusWord.@Alarms.BitNotSet.'
        engine.memory.write('StatusWord', 0)
        engine.memory.write('BitAlarmInputBad', True)
        write(engine, ref + 'Severity', '', 1001)
        engine.step(500)
        condition = self.state(engine, 'BitNotSet')
        self.assertTrue(condition['in_alarm'])
        self.assertEqual(condition['effective_severity'], 1000)
        self.assertTrue(read(engine, ref + 'AlarmFault', '')[1])
        self.assertTrue(read(engine, ref + 'InFaulted', '')[1])
        self.assertTrue(read(engine, ref + 'SeverityInv', '')[1])
        engine.step(1)
        self.assertEqual(engine.memory.read('BitAlarmStatus'), 7)
        write(engine, ref + 'Severity', '', 500)
        engine.memory.write('BitAlarmInputBad', False)
        engine.step(499)
        self.assertEqual(read(engine, ref + 'Status', '')[1], 0)
        self.assertTrue(self.state(engine, 'BitNotSet')['in_alarm'])

    def test_rate_overflow_status_clears_after_a_finite_rate_sample(self):
        engine = self.engine()
        engine.memory.write('RateInput', -3e38)
        engine.step(500)
        engine.memory.write('RateInput', 3e38)
        engine.step(500)
        self.assertEqual(self.state(engine, 'FastRise')['status'], 33)
        self.assertIsNone(self.state(engine, 'FastRise')['rate'])
        engine.step(500)
        self.assertEqual(self.state(engine, 'FastRise')['status'], 0)
        self.assertEqual(self.state(engine, 'FastRise')['rate'], 0)
        history = [event for event in engine.tag_alarms.history if event['name'] == 'FastRise']
        self.assertEqual([(row['status_before'], row['status'], row['changes']) for row in history], [
            (0, 33, ['Overflow']),
            (33, 0, ['Overflow cleared']),
        ])

    def test_alarm_history_tracks_individual_faults_while_alarm_stays_active(self):
        from logixlab.alarm_operands import write

        engine = self.engine()
        engine.memory.write('StatusWord', 0)
        engine.step(500)
        engine.memory.write('BitAlarmInputBad', True)
        engine.step(500)
        self.assertEqual(self.state(engine, 'BitNotSet')['diagnostics'], ['Input fault'])
        engine.step(500)
        write(engine, 'StatusWord.@Alarms.BitNotSet.Severity', '', 1001)
        engine.memory.write('BitAlarmInputBad', False)
        engine.step(500)
        write(engine, 'StatusWord.@Alarms.BitNotSet.Severity', '', 700)
        engine.step(500)
        self.assertTrue(self.state(engine, 'BitNotSet')['in_alarm'])
        self.assertEqual(self.state(engine, 'BitNotSet')['diagnostics'], [])

        history = [event for event in engine.tag_alarms.history if event['name'] == 'BitNotSet'][1:]
        self.assertEqual([(row['ms'], row['status_before'], row['status'], row['changes']) for row in history], [
            (1000, 0, 3, ['Input fault']),
            (2000, 3, 5, ['Input fault cleared', 'Invalid severity']),
            (2500, 5, 0, ['Invalid severity cleared']),
        ])

    def test_disable_and_enable_require_a_fresh_rate_baseline(self):
        def edit(controller):
            controller.find('.//Rung/Text').text = (
                'XIC(AcknowledgeAlarms)ASO(RateInput.@AlarmSet,AcknowledgeControl,3);')
            controller.find(".//Routine[@Name='ResetCounts']/STContent/Line").text = (
                'ASO(RateInput.@AlarmSet,ResetCountControl,2);')

        engine = self.engine(edit)
        memory = engine.memory
        engine.step(500)
        memory.write('RateInput', 55)
        engine.step(500)
        self.assertTrue(self.state(engine, 'FastRise')['in_alarm'])
        memory.write('AcknowledgeAlarms', True)
        engine.step(500)
        self.assertTrue(self.state(engine, 'FastRise')['disabled'])
        self.assertIsNone(self.state(engine, 'FastRise')['rate'])
        memory.write('ResetCountControl.EnableIn', True)
        memory.write('RateInput', 90)
        engine.step(500)
        self.assertFalse(self.state(engine, 'FastRise')['disabled'])
        self.assertIsNone(self.state(engine, 'FastRise')['rate'])
        self.assertFalse(self.state(engine, 'FastRise')['in_alarm'])
        memory.write('RateInput', 95)
        engine.step(500)
        self.assertTrue(self.state(engine, 'FastRise')['in_alarm'])
