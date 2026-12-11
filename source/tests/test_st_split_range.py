import copy
from pathlib import Path
import unittest

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'SplitRangeLab.L5X'


class SplitRangeTests(unittest.TestCase):
    def lab(self):
        engine = Engine(Project(SAMPLE))
        self.assertEqual(engine.blockers, [])
        return engine

    def outputs(self, engine, prefix):
        return tuple(engine.memory.read(prefix + name) for name in
                     ('Heat', 'Cool', 'HeatPercent', 'CoolPercent'))

    def assert_both(self, engine, heat, cool, heat_percent, cool_percent):
        for prefix in ('ST', 'Graph'):
            self.assertEqual(self.outputs(engine, prefix), (heat, cool, heat_percent, cool_percent))

    def test_first_scan_shared_pulse_edges_and_wrap(self):
        engine = self.lab()
        engine.step(250)
        self.assert_both(engine, False, False, 0, 0)
        for heat_on in (True, True, False, True):
            engine.step(250)
            self.assert_both(engine, heat_on, False, 50, 0)
        engine.memory.write('Demand', 25)
        engine.step(250)
        self.assert_both(engine, False, True, 0, 50)
        engine.memory.write('Demand', 50)
        engine.step(750)
        self.assert_both(engine, False, False, 0, 0)

    def test_minimum_cutoff_and_maximum_cap_are_independent(self):
        engine = self.lab()
        for name, value in {'HeatMaxSeconds': 0.25, 'HeatMinSeconds': 0.125,
                            'CoolMaxSeconds': 0.75, 'CoolMinSeconds': 0.25,
                            'CoolStartDemand': 100, 'Demand': 75}.items():
            engine.memory.write(name, value)
        engine.step(125)
        engine.step(125)
        self.assert_both(engine, True, True, 25, 25)
        engine.memory.write('Demand', 55)
        engine.step(125)
        self.assert_both(engine, False, True, 0, 45)

    def test_configuration_flags_and_valid_zero_cycle(self):
        engine = self.lab()
        for name, value in {'HeatMaxSeconds': 2, 'HeatMinSeconds': 1.5,
                            'CoolMaxSeconds': -1, 'CoolMinSeconds': -1,
                            'HeatFullDemand': 50, 'Demand': 25}.items():
            engine.memory.write(name, value)
        engine.step(250)
        engine.step(250)
        self.assert_both(engine, False, True, 0, 50)
        self.assertEqual(engine.memory.read('STStatus'), 125)
        self.assertEqual(engine.memory.read('GraphStatus'), 125)
        self.assertTrue(engine.memory.read('GraphState.HeatSpanInv'))
        self.assertEqual(engine.memory.resolve('STState.MaxCoolTimeInv')[2], 'BOOL')
        for name in ('HeatMaxSeconds', 'HeatMinSeconds', 'CoolMaxSeconds', 'CoolMinSeconds'):
            engine.memory.write(name, 0)
        engine.memory.write('HeatFullDemand', 100)
        engine.memory.write('CycleSeconds', -1)
        engine.step(250)
        self.assert_both(engine, False, False, 0, 0)
        self.assertEqual(engine.memory.read('STStatus'), 3)
        engine.memory.write('CycleSeconds', 0)
        engine.step(250)
        self.assertEqual(engine.memory.read('GraphStatus'), 0)
        engine.memory.write('CycleSeconds', 1)
        engine.memory.write('CoolMaxSeconds', 1)
        engine.step(250)
        self.assert_both(engine, False, True, 0, 50)

    def test_disabled_graph_holds_outputs_and_catches_up_its_clock(self):
        engine = self.lab()
        engine.step(250)
        engine.step(250)
        self.assert_both(engine, True, False, 50, 0)
        engine.memory.write('GraphEnable', False)
        engine.step(500)
        self.assertEqual(self.outputs(engine, 'ST'), (False, False, 50, 0))
        self.assertEqual(self.outputs(engine, 'Graph'), (True, False, 50, 0))
        self.assertIs(engine.memory.read('GraphEnabled'), False)
        engine.memory.write('GraphEnable', True)
        engine.step(125)
        self.assert_both(engine, False, False, 50, 0)
        self.assertIs(engine.memory.read('GraphEnabled'), True)

    def test_later_fault_rolls_back_phase_and_outputs(self):
        engine = self.lab()
        engine.step(250)
        engine.step(250)
        engine.memory.write('FaultDivisor', 0)
        before = copy.deepcopy((engine.memory.values, engine.last_timer, engine.time_ms))
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(500)
        self.assertEqual((engine.memory.values, engine.last_timer, engine.time_ms), before)
        engine.memory.write('FaultDivisor', 1)
        engine.step(250)
        self.assert_both(engine, True, False, 50, 0)

    def test_reports_shared_profile_and_typed_pins(self):
        engine = self.lab()
        report = engine.report()
        self.assertEqual(report['st_split_range']['languages'], ['ST', 'FBD'])
        self.assertFalse(report['st_split_range']['native_runtime_parity'])
        self.assertEqual(report['function_blocks']['blocks']['split_range']['instructions'], ['SRTP'])
        self.assertEqual(engine.memory.resolve('GraphState.HeatTimePercent')[2], 'REAL')
        self.assertEqual(engine.memory.resolve('GraphState.CoolOut')[2], 'BOOL')
