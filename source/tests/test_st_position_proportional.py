import copy
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine
from test_st_timers import combine_records, logic
from xml.etree import ElementTree as ET


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'PositionProportionalLab.L5X'


class PositionProportionalTests(unittest.TestCase):
    def lab(self):
        engine = Engine(Project(SAMPLE))
        self.assertEqual(engine.blockers, [])
        return engine

    def assert_both(self, engine, **fields):
        for prefix in ('ST', 'Graph'):
            for name, value in fields.items():
                self.assertEqual(engine.memory.read(prefix + name), value, (prefix, name))

    def test_status_collision_preserves_position_pulse_state(self):
        with TemporaryDirectory() as folder:
            root = ET.parse(SAMPLE).getroot()
            combine_records(root, 'Positioners', ('STState', 'STState'))
            logic(root.find('.//Routine[@Name="Main"]'), [
                'FOR Positioners[Choice].Status := 0 TO 2 DO POSP(Positioners[0]); END_FOR;',
            ])
            path = Path(folder) / SAMPLE.name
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
            self.assertEqual(memory.read('Positioners[1].Status'), 3)
            self.assertTrue(engine.last_timer)

    def test_pulse_sample_and_reversal_happen_at_cycle_edges(self):
        engine = self.lab()
        engine.step(250)
        self.assert_both(engine, Open=False, Close=False, OpenTime=0, CloseTime=0)
        engine.step(1000)
        self.assert_both(engine, Open=True, Close=False, OpenTime=0.5, CloseTime=0)
        engine.memory.write('Setpoint', 10)
        engine.step(250)
        self.assert_both(engine, Open=False, Close=False, OpenTime=0.5, CloseTime=0)
        engine.step(750)
        self.assert_both(engine, Open=False, Close=True, OpenTime=0, CloseTime=0.125)
        engine.step(125)
        self.assert_both(engine, Open=False, Close=False, CloseTime=0.125)

    def test_limit_feedback_cuts_pulse_without_restarting_within_cycle(self):
        engine = self.lab()
        engine.step(250)
        engine.step(1000)
        engine.memory.write('OpenLimit', True)
        engine.step(100)
        self.assert_both(engine, Open=False, OpenTime=0.5)
        engine.memory.write('OpenLimit', False)
        engine.step(100)
        self.assert_both(engine, Open=False, OpenTime=0.5)
        engine.step(800)
        self.assert_both(engine, Open=True)
        engine.memory.write('ActualPosition', 60)
        engine.step(250)
        self.assert_both(engine, Open=False, Close=False)

    def test_deadtime_only_when_starting_or_after_a_nonfull_same_direction_pulse(self):
        engine = self.lab()
        engine.memory.write('Deadtime', 0.25)
        engine.memory.write('Setpoint', 80)
        engine.step(250)
        engine.step(1000)
        self.assert_both(engine, Open=True, OpenTime=1)
        engine.step(1000)
        self.assert_both(engine, Open=True, OpenTime=0.75)
        engine.memory.write('Setpoint', 30)
        engine.memory.write('MinimumPulse', 0.5)
        engine.step(1000)
        self.assert_both(engine, Open=False, OpenTime=0)
        engine.memory.write('MinimumPulse', 0)
        engine.memory.write('MaximumPulse', 0.25)
        engine.step(1000)
        self.assert_both(engine, Open=True, OpenTime=0.25, Status=0)

    def test_bounds_and_engineering_units(self):
        engine = self.lab()
        new_values = {'PositionMin': 20, 'PositionMax': 100, 'Setpoint': 120,
                      'ActualPosition': 0, 'OpenRate': -1, 'CloseRate': -1,
                      'MaximumPulse': 2, 'MinimumPulse': 2, 'Deadtime': 2}
        for name, value in new_values.items():
            engine.memory.write(name, value)
        engine.step(250)
        engine.step(1000)
        self.assert_both(engine, Open=False, Close=False, PositionPercent=-25, SPPercent=125, Status=509)
        self.assertIs(engine.memory.read('GraphState.SPPercentInv'), True)
        self.assertEqual(engine.memory.resolve('STState.PositionPctInv')[2], 'BOOL')
        engine.memory.write('PositionMax', 20)
        engine.step(250)
        self.assertTrue(engine.memory.read('STState.PositionSpanInv'))
        self.assert_both(engine, Open=False, Close=False)
        engine.memory.write('CycleSeconds', 0)
        engine.step(250)
        self.assert_both(engine, OpenTime=0, CloseTime=0)
        self.assertFalse(engine.memory.read('STState.CycleTimeInv'))

    def test_disabled_graph_holds_and_failed_advance_rolls_back_cycle(self):
        engine = self.lab()
        engine.step(250)
        engine.step(1000)
        engine.memory.write('GraphEnable', False)
        engine.step(500)
        self.assertFalse(engine.memory.read('STOpen'))
        self.assertTrue(engine.memory.read('GraphOpen'))
        self.assertFalse(engine.memory.read('GraphEnabled'))
        engine.memory.write('GraphEnable', True)
        engine.memory.write('FaultDivisor', 0)
        before = copy.deepcopy((engine.memory.values, engine.last_timer, engine.time_ms))
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(500)
        self.assertEqual((engine.memory.values, engine.last_timer, engine.time_ms), before)
        engine.memory.write('FaultDivisor', 1)
        engine.step(250)
        self.assert_both(engine, Open=False, Close=False, Enabled=True)
        engine.step(250)
        self.assert_both(engine, Open=True)

    def test_reports_and_pins(self):
        engine = self.lab()
        report = engine.report()
        self.assertEqual(report['st_position_proportional']['languages'], ['ST', 'FBD'])
        self.assertFalse(report['st_position_proportional']['native_runtime_parity'])
        self.assertEqual(report['function_blocks']['blocks']['position_proportional']['instructions'], ['POSP'])
        self.assertEqual(engine.memory.resolve('GraphState.CloseTime')[2], 'REAL')
        self.assertEqual(engine.memory.resolve('GraphState.OpenedFB')[2], 'BOOL')
