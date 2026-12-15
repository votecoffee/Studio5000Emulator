"""Tests for imported TRIP conditions and their simulated release boundaries."""
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


SAMPLE = Path(__file__).resolve().parents[1] / 'samples/TagAlarmLab.L5X'


class TagAlarmTests(unittest.TestCase):
    def engine(self, edit=None, **kwargs):
        path = SAMPLE
        if edit is not None:
            document = ET.parse(SAMPLE)
            edit(document.find('Controller'))
            path = Path(self.enterContext(tempfile.TemporaryDirectory())) / SAMPLE.name
            document.write(path, encoding='utf-8')
        engine = Engine(Project(path), **kwargs)
        self.assertEqual(engine.blockers, [])
        return engine

    @staticmethod
    def state(engine, name='SignalHigh'):
        return next(row for row in engine.tag_alarms.state() if row['name'] == name)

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

    def test_reports_unsupported_and_skips_unused_or_harness(self):
        def edit(controller):
            alarm = controller.find('.//AlarmCondition')
            alarm.set('Used', 'false')
            other = controller.findall('.//AlarmCondition')[1]
            other.set('ConditionType', 'HI')

        engine = self.engine(edit)
        engine.step(1000)
        self.assertFalse(self.state(engine)['used'])
        self.assertIsNone(self.state(engine)['sampled_at_ms'])
        report = engine.report()['tag_based_alarms']
        self.assertEqual(report['evaluated'], 0)
        self.assertEqual(report['unsupported'][0]['name'], 'BitNotSet')
        harness = self.engine(mode='routine', routine='MainProgram/MainRoutine')
        harness.step(1000)
        self.assertIsNone(self.state(harness)['sampled_at_ms'])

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
