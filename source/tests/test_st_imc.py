import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine
from test_st_timers import combine_records, logic


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'InternalModelControlLab.L5X'


class InternalModelControlTests(unittest.TestCase):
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
            for name, expected in fields.items():
                self.assertAlmostEqual(engine.memory.read(f'{prefix}State.{name}'), expected,
                                       places=5, msg=f'{prefix}State.{name}')

    def test_advanced_controllers_guard_live_status_without_blocking_retained_autotune(self):
        cases = (
            ('IMC', SAMPLE, 'Status2', 'AtuneStatus'),
            ('CC', SAMPLE.with_name('CoordinatedControlLab.L5X'), 'Status3CV3', 'AtuneCV3Status'),
            ('MMC', SAMPLE.with_name('MultivariableControlLab.L5X'), 'Status3CV3', 'AtuneCV3PV2Status'),
        )
        for instruction, sample, status, retained in cases:
            with self.subTest(instruction=instruction), TemporaryDirectory() as folder:
                root = ET.parse(sample).getroot()
                combine_records(root, 'Units', ('STState', 'STState'))
                logic(root.find('.//Routine[@Name="Main"]'), [
                    f'FOR Units[Choice].{status} := 0 TO 2 DO {instruction}(Units[0]); END_FOR;',
                    f'FOR Units[Choice-1].{retained} := 0 TO 2 DO {instruction}(Units[0]); END_FOR;',
                ])
                path = Path(folder) / sample.name
                ET.ElementTree(root).write(path, encoding='utf-8', xml_declaration=True)
                engine = Engine(Project(path))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                before = copy.deepcopy((memory.values, engine.last_timer))
                with self.assertRaisesRegex(ModelError, 'FOR body cannot write an active counter'):
                    engine.step()
                self.assertEqual((memory.values, engine.last_timer), before)
                self.assertEqual(engine.scan_count, 0)

                memory.write('Choice', 1)
                engine.step()
                self.assertEqual(memory.read(f'Units[1].{status}'), 3)
                self.assertEqual(memory.read(f'Units[0].{retained}'), 3)
                self.assertTrue(engine.last_timer)

    def test_model_prediction_and_measured_disturbance(self):
        engine = self.lab()
        for pv, cv, initial in ((30, 30, True), (30, 40, False), (40, 50, False),
                                (50, 50, False), (45, 52.5, False)):
            engine.memory.write('ProcessValue', pv)
            engine.step(1000)
            self.assert_both(engine, CV=cv, CVEU=cv, CVInitializing=initial)

    def test_transport_delay_retains_older_model_prediction(self):
        engine = self.lab()
        engine.memory.write('ProcessDeadtime', 2)
        for pv, cv in ((30, 30), (30, 40), (30, 50), (40, 50)):
            engine.memory.write('ProcessValue', pv)
            engine.step(1000)
            self.assert_both(engine, CV=cv, Status1=0)

    def test_filter_and_inverse_model_with_nonzero_lag(self):
        engine = self.lab()
        engine.memory.write('ProcessTimeConstant', 0.25)
        engine.step(1000)
        engine.step(1000)
        self.assert_both(engine, CV=45, DeltaCV=15)

    def test_directional_rate_and_negative_gain(self):
        engine = self.lab()
        engine.memory.write('ProcessGain', -1)
        engine.memory.write('FallRateLimit', 2)
        engine.memory.write('RiseRateLimit', 3)
        engine.step(1000)
        engine.step(1000)
        self.assert_both(engine, CV=28, DeltaCV=-2, CVROCNegAlarm=1.0, CVROCPosAlarm=False)
        engine.memory.write('Setpoint', 5)
        engine.step(1000)
        self.assert_both(engine, CV=31, DeltaCV=3, CVROCPosAlarm=True, CVROCNegAlarm=0.0)
        self.assertEqual(engine.memory.resolve('GraphState.CVROCNegAlarm')[2], 'REAL')

    def test_manual_to_auto_and_cv_fault_recovery_initialize(self):
        engine = self.lab()
        engine.step(1000)
        engine.memory.write('ManualRequest', True)
        engine.memory.write('ManualOutput', 22)
        engine.step(1000)
        self.assert_both(engine, CV=22, Manual=True)
        engine.memory.write('ManualRequest', False)
        engine.step(1000)
        self.assert_both(engine, CV=22, Auto=True)
        self.write_both(engine, CVFault=True)
        engine.step(1000)
        self.assert_both(engine, CV=22, Manual=True, Status1=5)
        self.write_both(engine, CVFault=False)
        engine.step(1000)
        self.assert_both(engine, CV=30, CVInitializing=True, Status1=0)

    def test_invalid_delay_and_timing_status_aliases(self):
        engine = self.lab()
        engine.step(1000)
        engine.memory.write('ProcessDeadtime', 300)
        engine.step(1000)
        self.assert_both(engine, CV=30, Manual=True, Status1=1 | (1 << 20))
        self.assertTrue(engine.memory.read('STState.SampleTimeTooSmall'))
        self.write_both(engine, TimingMode=1, OversampleDT=-1)
        engine.step(1000)
        self.assert_both(engine, Manual=True, Status2=-(1 << 31))
        self.assertTrue(engine.memory.read('GraphState.DeltaTInv'))

    def test_disabled_hold_and_failed_advance_preserve_the_model(self):
        engine = self.lab()
        engine.step(1000)
        engine.memory.write('GraphEnable', False)
        engine.step(1000)
        self.assertEqual(engine.memory.read('STCV'), 40)
        self.assertEqual(engine.memory.read('GraphCV'), 30)
        self.assertFalse(engine.memory.read('GraphEnabled'))
        engine.memory.write('GraphEnable', True)
        engine.memory.write('FaultDivisor', 0)
        before = copy.deepcopy((engine.memory.values, engine.time_ms, engine.last_timer))
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(1000)
        self.assertEqual((engine.memory.values, engine.time_ms, engine.last_timer), before)

    def test_report_and_unqualified_modes(self):
        engine = self.lab()
        report = engine.report()
        self.assertEqual(report['st_imc']['languages'], ['ST', 'FBD'])
        self.assertFalse(report['st_imc']['native_runtime_parity'])
        aliases = report['function_blocks']['blocks']['status_aliases']['IMC']
        self.assertEqual(aliases['SampleTimeTooSmall'], 'Status1.20')
        for field, value in (('ProcessType', 1), ('TimingMode', 2), ('AtuneStart', True)):
            with self.subTest(field=field):
                variant = self.lab()
                variant.memory.write('STState.' + field, value)
                with self.assertRaisesRegex(ModelError, 'remain unqualified'):
                    variant.step(1000)
