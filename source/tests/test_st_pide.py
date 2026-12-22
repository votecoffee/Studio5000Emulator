import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine
from test_st_timers import combine_records, logic


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'EnhancedPIDLab.L5X'


class EnhancedPIDTests(unittest.TestCase):
    def lab(self):
        engine = Engine(Project(SAMPLE))
        self.assertEqual(engine.blockers, [])
        return engine

    def write_both(self, engine, **fields):
        for prefix in ('ST', 'Graph'):
            for key, value in fields.items():
                engine.memory.write(f'{prefix}State.{key}', value)

    def assert_both(self, engine, **fields):
        for prefix in ('ST', 'Graph'):
            for key, expected in fields.items():
                self.assertAlmostEqual(engine.memory.read(f'{prefix}State.{key}'), expected, places=5,
                                       msg=f'{prefix}State.{key}')

    def test_for_guard_protects_both_status_words_and_preserves_timestamp_input(self):
        for field in ('Status1', 'Status2'):
            with self.subTest(field=field), TemporaryDirectory() as folder:
                root = ET.parse(SAMPLE).getroot()
                combine_records(root, 'Controllers', ('STState', 'STState'))
                logic(root.find('.//Routine[@Name="Main"]'), [
                    f'FOR Controllers[Choice].{field} := 0 TO 2 DO PIDE(Controllers[0]); END_FOR;',
                    'FOR Controllers[Choice-1].RTSTimeStamp := 0 TO 2 DO PIDE(Controllers[0]); END_FOR;',
                ])
                path = Path(folder) / SAMPLE.name
                ET.ElementTree(root).write(path, encoding='utf-8', xml_declaration=True)
                engine = Engine(Project(path))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                before = copy.deepcopy((memory.values, engine.last_timer, engine.time_ms))
                with self.assertRaisesRegex(ModelError, 'FOR body cannot write an active counter'):
                    engine.step()
                self.assertEqual((memory.values, engine.last_timer, engine.time_ms), before)
                self.assertEqual(engine.scan_count, 0)

                memory.write('Choice', 1)
                engine.step()
                self.assertEqual(memory.read(f'Controllers[1].{field}'), 3)
                self.assertEqual(memory.read('Controllers[0].RTSTimeStamp'), 3)
                self.assertTrue(engine.last_timer)

    def test_velocity_proportional_saturation_and_unwind(self):
        engine = self.lab()
        engine.step(1000)
        self.assert_both(engine, CV=30, CVInitializing=True)
        engine.step(1000)
        self.assert_both(engine, CV=30, CVInitializing=False)
        for pv, cv, alarm in ((35, 40, False), (0, 80, True), (5, 70, False)):
            engine.memory.write('ProcessValue', pv)
            engine.step(1000)
            self.assert_both(engine, CV=cv, CVEU=cv, CVHAlarm=alarm, WindupHOut=alarm)

    def test_independent_integral_and_dependent_time_constant(self):
        for dependent, gain, increase in ((False, 6, 1), (True, 0.5, 2 / 3)):
            with self.subTest(dependent=dependent):
                engine = self.lab()
                self.write_both(engine, DependIndepend=dependent, TimingMode=1, OversampleDT=1)
                engine.memory.write('Integral', gain)
                engine.step(1000)
                engine.step(1000)
                self.assert_both(engine, CV=30 + increase, DeltaT=1)
                engine.step(1000)
                self.assert_both(engine, CV=30 + 2 * increase, DeltaT=1)

    def test_derivative_on_pv_and_feedforward_delta(self):
        engine = self.lab()
        engine.memory.write('Proportion', 0)
        engine.memory.write('Derivative', 0.125)
        engine.step(1000)
        engine.step(1000)
        engine.memory.write('Setpoint', 55)
        engine.step(1000)
        self.assert_both(engine, CV=30)
        engine.memory.write('ProcessValue', 38)
        engine.step(1000)
        self.assert_both(engine, CV=45)
        self.write_both(engine, FF=4)
        engine.step(1000)
        self.assert_both(engine, CV=34)
        engine.step(1000)
        self.assert_both(engine, CV=34)

    def test_manual_initialization_and_cascade_ratio(self):
        engine = self.lab()
        self.write_both(engine, CVEUMin=10, CVEUMax=210, ManualAfterInit=True)
        engine.memory.write('InitialOutput', 70)
        engine.step(1000)
        self.assert_both(engine, CV=30, CVEU=70, Manual=True, CVInitializing=True)
        engine.memory.write('ManualRequest', True)
        engine.memory.write('ManualOutput', 25)
        engine.step(1000)
        self.assert_both(engine, CV=25, CVEU=60, Manual=True)
        engine.memory.write('ManualRequest', False)
        engine.memory.write('Automatic', False)
        self.write_both(engine, AllowCasRat=True, ProgCasRatReq=True, UseRatio=True, RatioProg=2,
                        RatioHLimit=3, SPCascade=35)
        engine.step(1000)
        self.assert_both(engine, CasRat=True, SP=70, Ratio=2, InitPrimary=False, CV=25)

    def test_rate_limit_windup_and_status_words(self):
        engine = self.lab()
        engine.step(1000)
        engine.step(1000)
        engine.memory.write('OutputRateLimit', 2)
        engine.memory.write('ProcessValue', 35)
        engine.step(1000)
        self.assert_both(engine, CV=32, CVROCAlarm=True)
        self.write_both(engine, WindupHIn=True)
        engine.memory.write('ProcessValue', 30)
        engine.step(1000)
        self.assert_both(engine, CV=32, CVROCAlarm=False)
        self.write_both(engine, PVFault=True, TimingMode=1, OversampleDT=-1)
        engine.step(1000)
        self.assert_both(engine, Status1=3, Status2=-(1 << 31), Manual=True)
        self.assertTrue(engine.memory.read('STState.PVFaulted'))
        self.assertTrue(engine.memory.read('GraphState.DeltaTInv'))
        self.assertEqual(engine.memory.resolve('GraphState.DeltaTInv')[2], 'BOOL')

    def test_disabled_graph_and_later_fault_restore_state(self):
        engine = self.lab()
        engine.step(1000)
        engine.step(1000)
        engine.memory.write('GraphEnable', False)
        engine.memory.write('ProcessValue', 35)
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
        engine.memory.write('FaultDivisor', 1)
        engine.step(1000)
        self.assert_both(engine, CV=40, EnableOut=True)

    def test_reports_and_unqualified_features(self):
        engine = self.lab()
        report = engine.report()
        self.assertEqual(report['st_pide']['languages'], ['ST', 'FBD'])
        self.assertFalse(report['st_pide']['native_runtime_parity'])
        aliases = report['function_blocks']['blocks']['status_aliases']['PID_ENHANCED']
        self.assertEqual(aliases['PGainInv'], 'Status1.22')
        self.assertEqual(aliases['DeltaTInv'], 'Status2.31')
        for field, value in (('AtuneAcquire', True), ('TimingMode', 2), ('DSmoothing', True)):
            with self.subTest(field=field):
                active = self.lab()
                active.memory.write('STState.' + field, value)
                with self.assertRaisesRegex(ModelError, 'remain unqualified'):
                    active.step(1000)
