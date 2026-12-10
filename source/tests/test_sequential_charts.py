"""Core SFC scan execution through a mixed-language L5X project."""
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine

SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'LanguageLab.L5X'
CHART = 'mainprogram/cycle'


class SequentialChartTests(unittest.TestCase):
    def engine(self, edit=None):
        if edit is None:
            return Engine(Project(SAMPLE))
        root = ET.parse(SAMPLE).getroot()
        controller = root.find('Controller')
        chart = controller.find('.//SFCContent')
        edit(controller, chart)
        work = self.enterContext(tempfile.TemporaryDirectory())
        path = Path(work) / 'LanguageLab.L5X'
        ET.ElementTree(root).write(path, encoding='utf-8')
        return Engine(Project(path))

    def checked(self, edit=None):
        engine = self.engine(edit)
        self.assertEqual(engine.blockers, [])
        return engine

    def active(self, engine):
        return engine.sequential_charts.active(engine.project.routines[CHART])

    def test_all_four_languages_run_through_the_scheduled_program(self):
        engine = self.checked()
        memory = engine.memory
        self.assertEqual({routine.kind for routine in engine.project.routines.values()},
                         {'RLL', 'ST', 'FBD', 'SFC'})
        engine.step(10)
        self.assertTrue(memory.read('Waiting.X'))
        self.assertFalse(memory.read('StartPermissive'))
        self.assertEqual(self.active(engine), '0')

        memory.write('StartRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('StartPermissive'))
        self.assertFalse(memory.read('Waiting.X'))
        self.assertTrue(memory.read('Working.X'))
        self.assertEqual(memory.read('WorkScans'), 0)
        self.assertEqual(self.active(engine), '2')

        for elapsed in (0, 10, 20):
            engine.step(10)
            self.assertTrue(memory.read('Running'))
            self.assertTrue(memory.read('RunAction.Q'))
            self.assertEqual(memory.read('Working.T'), elapsed)
        self.assertEqual(memory.read('WorkScans'), 3)
        engine.step(10)
        self.assertTrue(memory.read('Working.DN'))
        self.assertFalse(memory.read('RunAction.Q'))
        self.assertFalse(memory.read('Running'))
        self.assertTrue(memory.read('Finished'))
        self.assertEqual(memory.read('WorkScans'), 3)
        self.assertEqual(self.active(engine), '5')
        engine.step(10)
        self.assertEqual(memory.read('WorkScans'), 3)
        self.assertTrue(memory.read('Complete.X'))

    def test_run_entry_uses_configured_restart_position(self):
        for setting, expected in (('InitialStep', '0'), ('MostRecent', '2')):
            with self.subTest(restart=setting):
                engine = self.checked(lambda controller, _: controller.set('SFCRestartPosition', setting))
                engine.memory.write('StartRequest', True)
                engine.step(10)
                self.assertEqual(self.active(engine), '2')
                engine.enter_run()
                self.assertEqual(self.active(engine), expected)

    def test_transition_and_status_roll_back_with_a_later_rung_fault(self):
        def add_fault(controller, _):
            ladder = controller.find(".//Routine[@Name='MainRoutine']/RLLContent")
            rung = ET.SubElement(ladder, 'Rung', Number='4', Type='N')
            ET.SubElement(rung, 'Text').text = 'XIC(Working.X)CPT(WorkScans,1/WorkScans);'

        engine = self.checked(add_fault)
        engine.memory.write('StartRequest', True)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertEqual(self.active(engine), '0')
        self.assertEqual(engine.scan_count, 0)
        self.assertTrue(engine.memory.read('Waiting.X'))
        self.assertFalse(engine.memory.read('Working.X'))
        self.assertFalse(engine.memory.read('StartPermissive'))
        self.assertEqual(engine.memory.read('WorkScans'), 0)
        self.assertFalse(engine.memory.read('RunAction.A'))
        engine.memory.write('WorkScans', 1)
        engine.step(10)
        self.assertEqual(self.active(engine), '2')

    def test_transition_can_loop_back_with_one_transition_per_invocation(self):
        def loop(_, chart):
            chart.remove(chart.find('Stop'))
            chart.find("DirectedLink[@FromID='10']").set('ToID', '0')
            chart.find(".//Transition[@ID='4']//Line").text = 'TRUE;'

        engine = self.checked(loop)
        engine.memory.write('StartRequest', True)
        for expected in ('2', '0', '2'):
            engine.step(10)
            self.assertEqual(self.active(engine), expected)

    def test_default_selection_uses_x_order_and_stops_at_the_first_true_transition(self):
        def later_fault(_, chart):
            branches = chart.find("Branch[@BranchFlow='Diverge']")
            branches[:] = list(reversed(branches))
            chart.find(".//Transition[@ID='1']//Line").text = '1 / WorkScans > 0;'

        engine = self.checked(later_fault)
        memory = engine.memory
        memory.write('StartRequest', True)
        memory.write('BypassWork', True)
        engine.step(10)
        self.assertEqual(self.active(engine), '5')
        transitions = [(item['number'], item['power']) for item in engine.trace if item.get('language') == 'SFC']
        self.assertEqual(transitions, [('9', True)])
        self.assertTrue(memory.read('Finished'))
        self.assertFalse(memory.read('Working.X'))
        self.assertEqual(memory.read('WorkScans'), 0)

    def test_default_selection_waits_when_both_conditions_are_false(self):
        engine = self.checked()
        engine.memory.write('BypassWork', True)
        engine.step(10)
        self.assertEqual(self.active(engine), '0')
        transitions = [(item['number'], item['power']) for item in engine.trace if item.get('language') == 'SFC']
        self.assertEqual(transitions, [('9', False), ('1', False)])

    def test_blocks_unimplemented_graphs_and_invalid_transition_types(self):
        def branch(_, chart):
            chart.find("Branch[@BranchFlow='Diverge']").set('BranchType', 'Simultaneous')

        def numeric(_, chart):
            chart.find('.//Condition/STContent/Line').text = '12;'

        def execution(controller, _):
            controller.set('SFCExecutionControl', 'UntilFalse')

        def unconnected(_, chart):
            chart.remove(chart.find("DirectedLink[@FromID='8']"))

        def custom_priority(_, chart):
            chart.find("Branch[@BranchFlow='Diverge']").set('Priority', 'UserDefined')

        cases = ((branch, 'Branch'), (numeric, 'requires BOOL'), (execution, 'CurrentActive'),
                 (unconnected, 'unconnected'), (custom_priority, 'default-priority'))
        for edit, problem in cases:
            with self.subTest(edit=edit.__name__):
                engine = self.engine(edit)
                self.assertTrue(any(problem in message for message in engine.blockers), engine.blockers)
