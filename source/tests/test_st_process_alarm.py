import copy
from pathlib import Path
import unittest

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine
from logixlab.st_process_alarm import default


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'ProcessAlarmLab.L5X'


class ProcessAlarmTests(unittest.TestCase):
    def lab(self):
        engine = Engine(Project(SAMPLE))
        self.assertEqual(engine.blockers, [])
        return engine

    def assert_both(self, engine, **fields):
        for prefix in ('ST', 'Graph'):
            for key, expected in fields.items():
                self.assertEqual(engine.memory.read(prefix + key), expected, (prefix, key))

    def test_levels_latch_and_clear_at_each_deadband_edge(self):
        engine = self.lab()
        edges = (
            (90, True, True, False, False), (85, True, True, False, False),
            (84, False, True, False, False), (70, False, True, False, False),
            (69, False, False, False, False), (10, False, False, True, True),
            (15, False, False, True, True), (16, False, False, True, False),
            (30, False, False, True, False), (31, False, False, False, False),
        )
        for value, hh, high, low, ll in edges:
            engine.memory.write('ProcessValue', value)
            engine.step(10)
            self.assert_both(engine, HHAlarm=hh, HAlarm=high, LAlarm=low, LLAlarm=ll)

    def test_rate_sampling_sign_limits_and_new_baseline(self):
        engine = self.lab()
        engine.step(250)
        for value, dt, rate, rise, fall in (
                (70, 500, 0, False, False), (70, 500, 20, True, False),
                (50, 1000, -20, False, True), (50, 1000, 0, False, False)):
            engine.memory.write('ProcessValue', value)
            engine.step(dt)
            self.assert_both(engine, ROC=rate, ROCPosAlarm=rise, ROCNegAlarm=fall)
        engine.memory.write('SampleSeconds', 0.125)
        engine.memory.write('FallLimit', 0)
        engine.step(10)
        engine.memory.write('ProcessValue', 46)
        engine.step(125)
        self.assert_both(engine, ROC=-32, ROCPosAlarm=False, ROCNegAlarm=False)
        engine.memory.write('SampleSeconds', 0)
        engine.step(10)
        self.assert_both(engine, ROC=0, ROCPosAlarm=False, ROCNegAlarm=False, Status=0)

    def test_bad_settings_flag_status_without_freezing_level_alarms(self):
        engine = self.lab()
        engine.memory.write('ProcessValue', 95)
        engine.step(250)
        for name, value in {'LevelDeadband': -1, 'RiseLimit': -2, 'FallLimit': -2,
                            'SampleSeconds': 32768, 'ProcessValue': 74}.items():
            engine.memory.write(name, value)
        engine.step(250)
        self.assert_both(engine, HAlarm=False, HHAlarm=False, ROC=0, Status=31, Enabled=True)
        self.assertTrue(engine.memory.read('GraphState.ROCPeriodInv'))
        self.assertTrue(engine.memory.read('STState.InstructFault'))

    def test_rate_overflow_and_recovery(self):
        engine = self.lab()
        engine.memory.write('SampleSeconds', 0.125)
        engine.step(250)
        engine.memory.write('ProcessValue', 3e38)
        engine.step(125)
        self.assert_both(engine, ROC=0, Enabled=False, ROCPosAlarm=False, HHAlarm=True)
        engine.step(125)
        self.assert_both(engine, ROC=0, Enabled=True, ROCPosAlarm=False, HHAlarm=True)

    def test_disabled_graph_and_failed_advance_preserve_history(self):
        engine = self.lab()
        engine.step(250)
        engine.memory.write('GraphEnable', False)
        engine.memory.write('ProcessValue', 90)
        engine.step(1000)
        self.assertEqual(engine.memory.read('STROC'), 40)
        self.assertEqual(engine.memory.read('GraphROC'), 0)
        self.assertFalse(engine.memory.read('GraphHHAlarm'))
        self.assertFalse(engine.memory.read('GraphEnabled'))
        engine.memory.write('GraphEnable', True)
        engine.memory.write('FaultDivisor', 0)
        before = copy.deepcopy((engine.memory.values, engine.time_ms, engine.last_timer))
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(500)
        self.assertEqual((engine.memory.values, engine.time_ms, engine.last_timer), before)
        engine.memory.write('FaultDivisor', 1)
        engine.step(500)
        self.assertEqual(engine.memory.read('GraphROC'), 40)
        self.assertTrue(engine.memory.read('GraphHHAlarm'))
        self.assertTrue(engine.memory.read('GraphEnabled'))

    def test_report_types_and_defaults(self):
        engine = self.lab()
        profile = engine.report()['st_process_alarm']
        self.assertEqual(profile['languages'], ['ST', 'FBD'])
        self.assertFalse(profile['native_runtime_parity'])
        self.assertEqual(engine.report()['function_blocks']['blocks']['process_alarm']['instructions'], ['ALM'])
        self.assertEqual(engine.memory.resolve('STState.DeadbandInv')[2], 'BOOL')
        self.assertEqual(engine.memory.resolve('GraphState.ROC')[2], 'REAL')
        self.assertGreater(default()['HLimit'], 1e38)
        self.assertEqual(default()['LLLimit'], -default()['HHLimit'])
