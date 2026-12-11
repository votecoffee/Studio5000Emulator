import copy
from pathlib import Path
import tempfile
import unittest

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'RampSoakLab.L5X'


class RampSoakTests(unittest.TestCase):
    def lab(self):
        engine = Engine(Project(SAMPLE))
        self.assertEqual(engine.blockers, [])
        return engine

    def assert_both(self, engine, **fields):
        for prefix in ('ST', 'Graph'):
            for key, expected in fields.items():
                self.assertEqual(engine.memory.read(prefix + key), expected, (prefix, key))

    def test_time_profile_finishes_and_requires_a_new_auto_request(self):
        engine = self.lab()
        engine.step(250)
        self.assert_both(engine, Out=0, Auto=True, SoakTimeLeft=0.125)
        for expected in (30, 60, 60, 60, 40, 20, 20):
            engine.step(3750)
            self.assert_both(engine, Out=expected)
        self.assert_both(engine, CurrentSeg=1, SoakTimeLeft=0, Hold=True)
        engine.step(3750)
        self.assert_both(engine, Out=20, Hold=True)
        engine.memory.write('RunProfile', False)
        engine.step(250)
        engine.memory.write('RunProfile', True)
        engine.step(250)
        self.assert_both(engine, Out=20, Auto=True, CurrentSeg=0)
        engine.step(3750)
        self.assert_both(engine, Out=40, CurrentSeg=0)

    def test_rate_basis_and_cyclic_wrap(self):
        engine = self.lab()
        for name, value in {'TimeBased': False, 'Ramps[0]': 480, 'Ramps[1]': 320,
                            'RepeatProfile': True}.items():
            engine.memory.write(name, value)
        engine.step(250)
        for expected in (30, 60, 60, 60, 40, 20, 20):
            engine.step(3750)
            self.assert_both(engine, Out=expected)
        self.assert_both(engine, CurrentSeg=0, Auto=True, Hold=False)
        engine.step(3750)
        self.assert_both(engine, Out=50)

    def test_feedback_holds_ramp_and_restarts_soak_timer(self):
        engine = self.lab()
        engine.memory.write('CheckRampFeedback', True)
        engine.memory.write('CheckSoakFeedback', True)
        engine.memory.write('ProcessValue', 10)
        engine.step(250)
        engine.step(3750)
        self.assert_both(engine, Out=0, GuarRampOn=True)
        engine.memory.write('ProcessValue', 0)
        engine.step(7500)
        self.assert_both(engine, Out=60, GuarRampOn=False)
        engine.step(3750)
        self.assert_both(engine, SoakTimeLeft=0.125, GuarSoakOn=True)
        engine.memory.write('ProcessValue', 60)
        engine.step(3750)
        self.assert_both(engine, SoakTimeLeft=0.0625, GuarSoakOn=False)
        engine.memory.write('ProcessValue', 70)
        engine.step(3750)
        self.assert_both(engine, SoakTimeLeft=0.125, GuarSoakOn=True)

    def test_program_hold_resumes_without_charging_held_time(self):
        engine = self.lab()
        engine.step(250)
        engine.step(3750)
        engine.memory.write('HoldProfile', True)
        engine.step(15000)
        self.assert_both(engine, Out=30, Hold=True)
        engine.memory.write('HoldProfile', False)
        engine.step(3750)
        self.assert_both(engine, Out=30, Auto=True)
        engine.step(3750)
        self.assert_both(engine, Out=45, Auto=True)

    def test_operator_manual_controls_and_initialize_request(self):
        engine = self.lab()
        engine.memory.write('ProgramControl', False)
        engine.step(250)
        for prefix in ('ST', 'Graph'):
            for name, value in {'CurrentSegOper': 1, 'OutOper': 15, 'SoakTimeOper': 0.25}.items():
                engine.memory.write(f'{prefix}State.{name}', value)
        engine.step(250)
        self.assert_both(engine, Out=15, CurrentSeg=1, SoakTimeLeft=0.25,
                         Manual=True, ProgOper=False)
        for prefix in ('ST', 'Graph'):
            engine.memory.write(f'{prefix}State.Initialize', True)
        engine.step(250)
        self.assert_both(engine, Out=15, CurrentSeg=0, SoakTimeLeft=0.125, Manual=True)
        for prefix in ('ST', 'Graph'):
            engine.memory.write(f'{prefix}State.OperAutoReq', True)
        engine.step(250)
        self.assert_both(engine, Out=15, Auto=True)
        self.assertFalse(engine.memory.read('GraphState.OperAutoReq'))

    def test_pressed_auto_and_fault_recovery(self):
        engine = self.lab()
        engine.step(250)
        engine.memory.write('ProcessFault', True)
        engine.step(3750)
        self.assert_both(engine, Out=0, Hold=True, Status=3)
        engine.memory.write('ProcessFault', False)
        engine.memory.write('Ramps[0]', -1)
        engine.step(3750)
        self.assert_both(engine, Out=0, Hold=True, Status=513)
        engine.memory.write('SegmentCount', 3)
        engine.step(3750)
        self.assert_both(engine, Out=0, Hold=True, Status=5)
        self.assertTrue(engine.memory.read('STState.NumberOfSegsInv'))
        engine.memory.write('SegmentCount', 2)
        engine.memory.write('Ramps[0]', 0.125)
        engine.step(250)
        engine.step(3750)
        self.assert_both(engine, Out=30, Status=0, Auto=True)

    def test_disabled_hold_and_rollback(self):
        engine = self.lab()
        engine.step(250)
        engine.memory.write('GraphEnable', False)
        engine.step(3750)
        self.assertEqual(engine.memory.read('STOut'), 30)
        self.assertEqual(engine.memory.read('GraphOut'), 0)
        self.assertFalse(engine.memory.read('GraphEnabled'))
        engine.memory.write('GraphEnable', True)
        engine.memory.write('FaultDivisor', 0)
        before = copy.deepcopy((engine.memory.values, engine.time_ms, engine.last_timer))
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(3750)
        self.assertEqual((engine.memory.values, engine.time_ms, engine.last_timer), before)
        engine.memory.write('FaultDivisor', 1)
        engine.step(3750)
        self.assert_both(engine, Out=60, Enabled=True)

    def test_reports_and_required_pins(self):
        engine = self.lab()
        report = engine.report()
        self.assertEqual(report['st_ramp_soak']['languages'], ['ST', 'FBD'])
        self.assertFalse(report['st_ramp_soak']['native_runtime_parity'])
        self.assertEqual(report['function_blocks']['blocks']['ramp_soak']['arrays'],
                         ['RampValue', 'SoakValue', 'SoakTime'])
        self.assertEqual(engine.memory.resolve('GraphState.SoakTimeLeft')[2], 'REAL')
        self.assertEqual(engine.memory.resolve('GraphState.RampValueInv')[2], 'BOOL')

        with tempfile.TemporaryDirectory() as folder:
            invalid = Path(folder) / SAMPLE.name
            l5x = SAMPLE.read_text('utf-8').replace('<Array Name="SoakTime" Operand="Soaks" />', '')
            invalid.write_text(l5x, encoding='utf-8')
            blocked = Engine(Project(invalid))
            self.assertTrue(any('RMPS requires SoakTime' in reason for reason in blocked.blockers))
