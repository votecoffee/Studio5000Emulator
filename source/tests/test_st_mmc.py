import copy
from pathlib import Path
import unittest

from logixlab.model import ModelError, Project
from logixlab.process_allocation import allocate
from logixlab.runtime import Engine


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'MultivariableControlLab.L5X'


class MultivariableControlTests(unittest.TestCase):
    def lab(self):
        engine = Engine(Project(SAMPLE))
        self.assertEqual(engine.blockers, [])
        return engine

    def write_both(self, engine, **fields):
        for prefix in ('ST', 'Graph'):
            for name, value in fields.items():
                engine.memory.write(f'{prefix}State.{name}', value)

    def assert_both(self, engine, **fields):
        for prefix in ('ST', 'Graph'):
            for name, value in fields.items():
                self.assertAlmostEqual(engine.memory.read(f'{prefix}State.{name}'), value, places=5,
                                       msg=f'{prefix}State.{name}')

    def test_coupled_demands_and_target_in_both_languages(self):
        engine = self.lab()
        engine.step(1000)
        self.assert_both(engine, CV1=10, CV2=10, CV3=4, CV1Initializing=True)
        engine.step(1000)
        # Target CV3=8. The two model equations then solve to CV1=26 and CV2=24.
        self.assert_both(engine, CV1=26, CV2=24, CV3=8, CV1Auto=True, CV2Auto=True, CV3Auto=True, Status1=0)
        engine.memory.write('FirstProcessValue', 42)
        engine.memory.write('SecondProcessValue', 39)
        engine.step(1000)
        # Corrections of 1.5 and 2 PV units solve to CV increments 4/3 and 10/3.
        self.assert_both(engine, CV1=82/3, CV2=82/3, CV3=8)

    def test_limit_trades_third_target_for_both_process_demands(self):
        engine = self.lab()
        engine.step(1000)
        engine.step(1000)
        engine.memory.write('FirstHighLimit', 14)
        engine.step(1000)
        self.assert_both(engine, CV1=14, CV2=38, CV3=68)

    def test_independent_transport_changes_the_predicted_demand(self):
        engine = self.lab()
        self.write_both(engine, CV1PV1ModelDT=2)
        engine.step(1000)
        engine.step(1000)
        engine.memory.write('FirstHighLimit', 14)
        engine.step(1000)
        self.assert_both(engine, CV1=14, CV2=146/3, CV3=76/3)

    def test_single_fault_keeps_healthy_loop_running(self):
        engine = self.lab()
        engine.step(1000)
        self.write_both(engine, PV2Fault=True)
        engine.step(1000)
        self.assert_both(engine, CV1=33, CV2=10, CV3=8, CV1Auto=True, Status1=5)
        self.assertTrue(engine.memory.read('STState.PV2Faulted'))

    def test_manual_and_faulted_advance(self):
        engine = self.lab()
        engine.step(1000)
        engine.step(1000)
        engine.memory.write('FirstAuto', False)
        self.write_both(engine, ProgCV1ManualReq=True, CV1Prog=22)
        engine.step(1000)
        self.assert_both(engine, CV1=22, CV1Manual=True)
        engine.memory.write('FaultDivisor', 0)
        before = copy.deepcopy((engine.memory.values, engine.time_ms, engine.last_timer))
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(1000)
        self.assertEqual((engine.memory.values, engine.time_ms, engine.last_timer), before)

    def test_disabled_hold_and_native_status_offsets(self):
        engine = self.lab()
        engine.step(1000)
        engine.memory.write('GraphEnable', False)
        engine.step(1000)
        self.assertEqual(engine.memory.read('STCV1'), 26)
        self.assertEqual(engine.memory.read('GraphCV1'), 10)
        self.assertFalse(engine.memory.read('GraphEnabled'))
        aliases = engine.report()['function_blocks']['blocks']['status_aliases']['MMC']
        self.assertEqual(aliases['CV1PV2ModelDTInv'], 'Status3CV1.14')
        self.assertEqual(aliases['PV2Faulted'], 'Status1.2')
        self.assertFalse(engine.report()['st_mmc']['native_runtime_parity'])

    def test_invalid_configuration_and_unsupported_modes(self):
        for pin, value, error in (('PV1Act1stCV', 2, 'once'), ('TargetCV', 0, 'TargetCV'),
                                  ('ProcessType', 1, 'remain unqualified'), ('TimingMode', 2, 'remain unqualified'),
                                  ('AtuneCV2PV1UseModel', True, 'remain unqualified')):
            with self.subTest(pin=pin):
                engine = self.lab()
                engine.memory.write('STState.' + pin, value)
                with self.assertRaisesRegex(ModelError, error):
                    engine.step(1000)

    def test_infeasible_lower_priority_demands_and_fixed_channels(self):
        goals = [((1, 1, 0), 20), ((1, 0, 0), 0)]
        bounds = [(0, 10), (0, 10), (5, 5)]
        result = allocate(goals, bounds, (0, 2), (5, 5, 5), (0, 1, 2))
        self.assertEqual(result, (10, 10, 5))

    def test_signed_and_dependent_gain_rows(self):
        goals = [((1, -1, 0), 3), ((2, -2, 0), 0)]
        result = allocate(goals, [(0, 10)] * 3, (2, 7), (0, 0, 0), (0, 1, 2))
        self.assertEqual(result, (3, 0, 7))
