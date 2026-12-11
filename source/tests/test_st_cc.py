import copy
from pathlib import Path
import unittest

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'CoordinatedControlLab.L5X'


class CoordinatedControlTests(unittest.TestCase):
    def lab(self):
        engine = Engine(Project(SAMPLE))
        self.assertEqual(engine.blockers, [])
        return engine

    def write_both(self, engine, **fields):
        for prefix in ('ST', 'Graph'):
            for pin, value in fields.items():
                engine.memory.write(f'{prefix}State.{pin}', value)

    def assert_both(self, engine, **fields):
        for prefix in ('ST', 'Graph'):
            for pin, value in fields.items():
                self.assertAlmostEqual(engine.memory.read(f'{prefix}State.{pin}'), value, places=5,
                                       msg=f'{prefix}State.{pin}')

    def test_manual_feedforward_target_and_active_output(self):
        engine = self.lab()
        engine.step(1000)
        self.assert_both(engine, CV1=10, CV2=0, CV3=20, CV3Initializing=True)
        engine.step(1000)
        self.assert_both(engine, CV1=10, CV2=10, CV3=25, CV1Manual=True, CV2Auto=True, CV3Auto=True)
        engine.memory.write('ProcessValue', 45)
        engine.memory.write('FeedforwardOutput', 15)
        engine.step(1000)
        # At dt=2*RespTC the Tustin filter averages the previous demand 30 and current demand 25.
        self.assert_both(engine, CV1=15, CV2=10, CV3=27.5)

    def test_active_limit_shifts_capacity_to_next_output(self):
        engine = self.lab()
        engine.step(1000)
        engine.step(1000)
        engine.memory.write('ThirdHighLimit', 24)
        engine.memory.write('ProcessValue', 45)
        engine.step(1000)
        self.assert_both(engine, CV1=10, CV2=16, CV3=24, CV3HAlarm=True, CV3WindupHOut=True)

    def test_action_order_selects_a_different_active_output(self):
        engine = self.lab()
        self.write_both(engine, Act1stCV=2, Act2ndCV=3, Act3rdCV=1, CV3Target=15)
        engine.step(1000)
        engine.step(1000)
        self.assert_both(engine, CV1=10, CV2=12.5, CV3=15)

    def test_two_plant_delays_can_produce_different_correction(self):
        engine = self.lab()
        self.write_both(engine, CV2ModelDT=2)
        engine.step(1000)
        engine.step(1000)
        self.assert_both(engine, CV2=10, CV3=25)
        engine.memory.write('ProcessValue', 35)
        engine.step(1000)
        # The delayed CV2 contribution is still zero, so both demand samples are 30.
        self.assert_both(engine, CV2=10, CV3=30)

    def test_disabled_output_and_rollback(self):
        engine = self.lab()
        engine.step(1000)
        engine.step(1000)
        engine.memory.write('GraphEnable', False)
        engine.memory.write('FeedforwardOutput', 17)
        engine.step(1000)
        self.assertEqual(engine.memory.read('STCV1'), 17)
        self.assertEqual(engine.memory.read('GraphCV1'), 10)
        self.assertFalse(engine.memory.read('GraphEnabled'))
        engine.memory.write('GraphEnable', True)
        engine.memory.write('FaultDivisor', 0)
        before = copy.deepcopy((engine.memory.values, engine.time_ms, engine.last_timer))
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(1000)
        self.assertEqual((engine.memory.values, engine.time_ms, engine.last_timer), before)

    def test_fault_is_diagnostic_and_removes_output_from_auto(self):
        engine = self.lab()
        engine.step(1000)
        self.write_both(engine, CV3Fault=True)
        engine.step(1000)
        self.assert_both(engine, CV3=0, CV3Manual=True, Status1=1, Status3CV3=1)
        self.assertTrue(engine.memory.read('GraphState.CV3Faulted'))

    def test_report_and_unsupported_inputs(self):
        engine = self.lab()
        report = engine.report()
        self.assertEqual(report['st_cc']['languages'], ['ST', 'FBD'])
        self.assertFalse(report['st_cc']['native_runtime_parity'])
        self.assertEqual(report['function_blocks']['blocks']['status_aliases']['CC']['CV3Faulted'],
                         'Status3CV3.0')
        for key, value, error in (('ProcessType', 1, 'remain unqualified'),
                                  ('TimingMode', 2, 'remain unqualified'),
                                  ('AtuneCV3Start', True, 'remain unqualified'),
                                  ('Act1stCV', 2, 'once')):
            with self.subTest(key=key):
                variant = self.lab()
                variant.memory.write('STState.' + key, value)
                with self.assertRaisesRegex(ModelError, error):
                    variant.step(1000)
