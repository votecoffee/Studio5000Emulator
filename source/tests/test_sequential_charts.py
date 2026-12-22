"""Core SFC scan execution through a mixed-language L5X project."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET

from logixlab.gsv_configuration import configure_module_connection
from logixlab.model import ModelError, Project
from logixlab.runtime import Engine

SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'LanguageLab.L5X'
PARALLEL_SAMPLE = SAMPLE.with_name('ParallelSFCLab.L5X')
JOIN_CHOICE_SAMPLE = SAMPLE.with_name('SFCJoinChoiceLab.L5X')
NESTED_SAMPLE = SAMPLE.with_name('NestedSFCLab.L5X')
CHAINED_GROUPS_SAMPLE = SAMPLE.with_name('SFCChainedGroupsLab.L5X')
LANE_CHOICE_SAMPLE = SAMPLE.with_name('SFCLaneChoiceLab.L5X')
PRIORITY_SAMPLE = SAMPLE.with_name('SFCPriorityLab.L5X')
STORED_SAMPLE = SAMPLE.with_name('SFCStoredActionLab.L5X')
PULSE_SAMPLE = SAMPLE.with_name('SFCPulseActionLab.L5X')
TIMED_SAMPLE = SAMPLE.with_name('SFCTimedActionLab.L5X')
PRESET_SAMPLE = SAMPLE.with_name('SFCComputedPresetLab.L5X')
CALL_SAMPLE = SAMPLE.with_name('SFCCallLab.L5X')
PAUSE_SAMPLE = SAMPLE.with_name('SFCPauseLab.L5X')
RESET_SAMPLE = SAMPLE.with_name('SFCResetLab.L5X')
LAST_SCAN_SAMPLE = SAMPLE.with_name('SFCLastScanLab.L5X')
AUTOMATIC_RESET_SAMPLE = SAMPLE.with_name('SFCAutomaticResetLab.L5X')
MIXED_POSTSCAN_SAMPLE = SAMPLE.with_name('SFCMixedPostscanLab.L5X')
NESTED_RESET_SAMPLE = SAMPLE.with_name('SFCNestedResetLab.L5X')
UNTIL_FALSE_SAMPLE = SAMPLE.with_name('SFCUntilFalseLab.L5X')
ALARM_SAMPLE = SAMPLE.with_name('SFCStepAlarmLab.L5X')
PARALLEL_STOPS_SAMPLE = SAMPLE.with_name('SFCParallelStopsLab.L5X')
NESTED_STOPS_SAMPLE = SAMPLE.with_name('SFCNestedStopsLab.L5X')
STORED_TIMED_SAMPLE = SAMPLE.with_name('SFCStoredTimedLab.L5X')
CHART = 'mainprogram/cycle'


class SequentialChartTests(unittest.TestCase):
    def engine(self, edit=None, *, sample=SAMPLE):
        if edit is None:
            return Engine(Project(sample))
        root = ET.parse(sample).getroot()
        controller = root.find('Controller')
        chart = controller.find('.//SFCContent')
        edit(controller, chart)
        work = self.enterContext(tempfile.TemporaryDirectory())
        path = Path(work) / 'LanguageLab.L5X'
        ET.ElementTree(root).write(path, encoding='utf-8')
        return Engine(Project(path))

    def checked(self, edit=None, *, sample=SAMPLE):
        engine = self.engine(edit, sample=sample)
        self.assertEqual(engine.blockers, [])
        return engine

    def active(self, engine):
        return engine.sequential_charts.active(engine.project.routines[CHART])

    @staticmethod
    def indexed_backing_steps(controller, chart, selector='16#1U'):
        tags = controller.find('Tags')
        steps = ET.SubElement(tags, 'Tag', Name='StepStates', TagType='Base',
                              DataType='SFC_STEP', Dimensions='2')
        array = ET.SubElement(ET.SubElement(steps, 'Data', Format='Decorated'), 'Array',
                              DataType='SFC_STEP', Dimensions='2')
        for index, name in enumerate(('Waiting', 'Working')):
            original = tags.find(f'Tag[@Name="{name}"]')
            ET.SubElement(array, 'Element', Index=f'[{index}]').append(deepcopy(original.find('Data/Structure')))
            tags.remove(original)
            ET.SubElement(tags, 'Tag', Name=name, TagType='Alias', AliasFor=f'StepStates[{index}]')
        chart.find('Step[@ID="0"]').set('Operand', 'StepStates[0L]')
        chart.find('Step[@ID="2"]').set('Operand', f'StepStates[{selector}]')

    def test_chart_advances_with_fixed_typed_backing_indices(self):
        engine = self.checked(self.indexed_backing_steps)
        memory = engine.memory
        memory.write('StartRequest', True)
        engine.step(10)
        engine.step(10)
        self.assertFalse(memory.read('StepStates[0].X'))
        self.assertTrue(memory.read('StepStates[1].X'))
        self.assertTrue(memory.read('Running'))

    def test_monitor_uses_resolved_state_addresses_and_retains_authored_operands(self):
        from logixlab.server import Application

        def edit(controller, chart):
            self.indexed_backing_steps(controller, chart)
            chart.find('.//Action[@ID="3"]').set('Operand', 'ActionView')
            ET.SubElement(controller.find('Tags'), 'Tag', Name='ActionView',
                          TagType='Alias', AliasFor='RunAction')

        engine = self.checked(edit)
        work = self.enterContext(tempfile.TemporaryDirectory())
        app = Application(work)
        app.engine = engine
        engine.memory.write('StartRequest', True)
        engine.step(10)
        engine.step(10)
        state = app.state()
        routine = next(item for item in state['routines'] if item['kind'] == 'SFC')
        step = routine['diagram']['nodes']['2']
        action = step['actions'][0]
        self.assertEqual((step['operand'], step['address']), ('StepStates[16#1U]', 'StepStates[1]'))
        self.assertEqual((action['operand'], action['address']), ('ActionView', 'RunAction'))
        values = {row['name']: row['value'] for row in state['tags']}
        self.assertTrue(values[step['address'] + '.X'])
        self.assertTrue(values[action['address'] + '.A'])

    @staticmethod
    def indexed_reset_target(controller, chart, target):
        SequentialChartTests.indexed_backing_steps(controller, chart)
        rung = controller.find('.//Routine[@Name="MainRoutine"]/RLLContent/Rung[@Number="0"]/Text')
        rung.text = f'SFR(Cycle,{target});'

    def test_sfr_matches_fixed_step_addresses_independent_of_spelling(self):
        for target in ('StepStates[1]', 'Working'):
            with self.subTest(target=target):
                engine = self.checked(lambda controller, chart: self.indexed_reset_target(controller, chart, target))
                engine.step(10)
                self.assertFalse(engine.memory.read('StepStates[0].X'))
                self.assertTrue(engine.memory.read('StepStates[1].X'))
                self.assertTrue(engine.memory.read('Running'))

    def test_sfr_rejects_a_live_index_hidden_in_an_alias(self):
        def edit(controller, chart):
            self.indexed_reset_target(controller, chart, 'MovingTarget')
            ET.SubElement(controller.find('Tags'), 'Tag', Name='MovingTarget', TagType='Alias',
                          AliasFor='StepStates[WorkScans]')

        self.assertIn('SFR target MovingTarget requires a fixed address', str(self.engine(edit).blockers))

    def test_chart_rejects_backing_alias_with_live_index(self):
        def edit(controller, chart):
            self.indexed_backing_steps(controller, chart, '1')
            ET.SubElement(controller.find('Tags'), 'Tag', Name='MovingStep', TagType='Alias',
                          AliasFor='StepStates[WorkScans]')
            chart.find('Step[@ID="2"]').set('Operand', 'MovingStep')

        self.assertIn('SFC backing tag MovingStep requires a fixed address', str(self.engine(edit).blockers))

    def test_chart_text_boxes_and_attachments_follow_drawing_ids(self):
        def edit(_, chart):
            for identity, text in (('50', 'Choose a path <before restarting>\nKeep the chart in view.'),
                                   ('51', 'Chart-wide note')):
                ET.SubElement(chart, 'TextBox', ID=identity, X='900', Y='35', Width='0').text = text
            for target in ('2', '3', '9', '6', '7'):
                ET.SubElement(chart, 'Attachment', FromID='50', ToID=target)

        engine = self.checked(edit)
        graph = engine.project.routines[CHART].diagram
        self.assertEqual(graph['notes'], [
            {'id': '50', 'text': 'Choose a path <before restarting>\nKeep the chart in view.', 'x': 900, 'y': 35},
            {'id': '51', 'text': 'Chart-wide note', 'x': 900, 'y': 35},
        ])
        self.assertEqual(graph['attachments'], [{'source': '50', 'target': target}
                                                for target in ('2', '3', '9', '6', '7')])
        self.assertEqual(graph['annotation_targets'], {'6': 'Branch', '7': 'Branch leg'})
        self.assertNotIn('50', graph['order'])
        engine.memory.write('StartRequest', True)
        engine.step(10)
        self.assertEqual(self.active(engine), '2')
        engine.step(10)
        self.assertEqual(engine.memory.read('WorkScans'), 1)

    def test_invalid_chart_attachment_and_duplicate_text_box(self):
        for identity, source, target, diagnostic in (
                ('50', '50', '999', 'requires a text box and a chart element'),
                ('50', '2', '3', 'requires a text box and a chart element'),
                ('50', '50', '50', 'requires a text box and a chart element'),
                ('3', '3', '2', 'Duplicate SFC element ID')):
            def edit(_, chart):
                ET.SubElement(chart, 'TextBox', ID=identity).text = 'Note'
                ET.SubElement(chart, 'Attachment', FromID=source, ToID=target)

            with self.subTest(identity=identity, source=source, target=target):
                self.assertIn(diagnostic, ' '.join(self.engine(edit).blockers))

    def test_parallel_stops_allow_sibling_actions_in_both_execution_modes(self):
        for mode in ('CurrentActive', 'UntilFalse'):
            with self.subTest(mode=mode):
                def execution(controller, _):
                    controller.set('SFCExecutionControl', mode)
                engine = self.checked(execution, sample=PARALLEL_STOPS_SAMPLE)
                memory = engine.memory
                routine = engine.project.routines['mainprogram/splitwork']
                self.assertEqual(routine.diagram['parallel']['1']['transition'], None)
                self.assertEqual(routine.diagram['convergences'], {})
                memory.write('StartRequest', True)
                memory.write('FastDoneRequest', True)
                engine.step(10)
                if mode == 'CurrentActive':
                    self.assertEqual(engine.sequential_charts.active_steps(routine), ('2', '3'))
                    engine.step(10)
                self.assertEqual(engine.sequential_charts.active_steps(routine), ('6', '3'))
                self.assertTrue(memory.read('FastComplete.X'))
                self.assertFalse(memory.read('FastPath.X'))
                self.assertTrue(memory.read('SlowPath.X'))
                self.assertEqual(memory.read('SlowScans'), 1)
                engine.step(10)
                self.assertEqual(memory.read('SlowScans'), 2)
                memory.write('SlowDoneRequest', True)
                engine.step(10)
                self.assertEqual(engine.sequential_charts.active_steps(routine), ('6', '7'))
                engine.step(10)
                self.assertEqual(memory.read('SlowScans'), 2)
                self.assertTrue(memory.read('FastComplete.X'))
                self.assertTrue(memory.read('SlowComplete.X'))

    def test_parallel_steps_share_a_nonstored_boolean_action(self):
        modes = ('DontScan', 'AutomaticReset', 'ProgrammaticReset')
        for last_scan, first in product(modes, ('Fast', 'Slow')):
            with self.subTest(last_scan=last_scan, first=first):
                def configure(controller, chart):
                    controller.set('SFCLastScan', last_scan)
                    chart.find(".//Action[@ID='22']").set('Operand', 'pathsrunning')

                engine = self.checked(configure, sample=PARALLEL_STOPS_SAMPLE)
                memory = engine.memory
                memory.write('StartRequest', True)
                engine.step(10)
                self.assertFalse(memory.read('PathsRunning.Q'))
                engine.step(10)
                self.assertEqual(memory.read('PathsRunning'), dict(A=True, Q=True, Count=1))

                second = 'Slow' if first == 'Fast' else 'Fast'
                memory.write(first + 'DoneRequest', True)
                engine.step(10)
                self.assertTrue(memory.read(first + 'Complete.X'))
                self.assertEqual(memory.read('PathsRunning'), dict(A=True, Q=True, Count=1))
                engine.step(10)
                self.assertEqual(memory.read('PathsRunning'), dict(A=True, Q=True, Count=1))

                memory.write(second + 'DoneRequest', True)
                engine.step(10)
                final = last_scan == 'ProgrammaticReset'
                self.assertEqual(memory.read('PathsRunning'), dict(A=final, Q=final, Count=1))
                engine.step(10)
                self.assertEqual(memory.read('PathsRunning'), dict(A=False, Q=False, Count=1))

    def test_shared_action_activation_rolls_back_with_a_later_action_fault(self):
        def configure(_, chart):
            chart.find(".//Action[@Operand='CountSlow']//Line").text = 'SlowScans := 1 / SlowScans;'

        engine = self.checked(configure, sample=PARALLEL_STOPS_SAMPLE)
        memory = engine.memory
        memory.write('StartRequest', True)
        engine.step(10)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertEqual(memory.read('PathsRunning'), dict(A=False, Q=False, Count=0))

        memory.write('SlowScans', 1)
        engine.step(10)
        self.assertEqual(memory.read('PathsRunning'), dict(A=True, Q=True, Count=1))

    def test_shared_action_rejects_other_qualifiers_or_a_text_body(self):
        for qualify in ('P1', 'S', 'ST'):
            with self.subTest(qualify=qualify):
                def configure(_, chart):
                    action = chart.find(".//Action[@ID='22']")
                    if qualify == 'ST':
                        action.set('IsBoolean', 'false')
                        content = ET.SubElement(ET.SubElement(action, 'Body'), 'STContent')
                        ET.SubElement(content, 'Line', Number='0').text = 'SlowScans := 0;'
                    else:
                        action.set('Qualifier', qualify)

                blockers = self.engine(configure, sample=PARALLEL_STOPS_SAMPLE).blockers
                self.assertIn('SFC backing tag PathsRunning is shared by multiple chart elements', ' '.join(blockers))

    def test_nested_stops_keep_inner_and_outer_siblings_running_until_reset(self):
        for mode in ('CurrentActive', 'UntilFalse'):
            with self.subTest(mode=mode):
                def configure(controller, _):
                    controller.set('SFCExecutionControl', mode)
                engine = self.checked(configure, sample=NESTED_STOPS_SAMPLE)
                memory = engine.memory
                routine = engine.project.routines['mainprogram/nestedstops']
                def active():
                    return engine.sequential_charts.active_steps(routine)
                memory.write('StartRequest', True)
                engine.step(10)
                if mode == 'CurrentActive':
                    self.assertEqual(active(), ('2', '3'))
                    engine.step(10)
                self.assertEqual(active(), ('34', '35', '3'))
                self.assertEqual(memory.read('Waiting.Count'), 1)
                for name in ('PrepareSplit', 'FastPath', 'InspectPath', 'SlowPath'):
                    self.assertEqual(memory.read(name + '.Count'), 1)
                inspect, slow = memory.read('InspectScans'), memory.read('SlowScans')
                memory.write('FastDoneRequest', True)
                engine.step(10)
                self.assertEqual(active(), ('6', '35', '3'))
                self.assertTrue(memory.read('FastComplete.X'))
                self.assertEqual(memory.read('InspectScans'), inspect + 1)
                self.assertEqual(memory.read('SlowScans'), slow + 1)
                memory.write('InspectDoneRequest', True)
                engine.step(10)
                self.assertEqual(active(), ('6', '38', '3'))
                self.assertTrue(memory.read('InspectComplete.X'))
                self.assertEqual(memory.read('InspectScans'), inspect + 1)
                self.assertEqual(memory.read('SlowScans'), slow + 2)
                self.assertEqual(memory.read('InspectPath.TMax'), memory.read('InspectPath.T'))
                self.assertGreater(memory.read('InspectPath.TMax'), 0)
                memory.write('SlowDoneRequest', True)
                engine.step(10)
                self.assertEqual(active(), ('6', '38', '7'))
                for name in ('FastComplete', 'InspectComplete', 'SlowComplete'):
                    self.assertTrue(memory.read(name + '.X'))
                    self.assertEqual(memory.read(name + '.Count'), 1)
                engine.step(10)
                memory.write('StartRequest', False)
                memory.write('ResetRequest', True)
                engine.step(10)
                self.assertEqual(active(), ('0',))
                for name in ('FastComplete', 'InspectComplete', 'SlowComplete'):
                    self.assertFalse(memory.read(name + '.X'))
                    self.assertEqual(memory.read(name + '.Count'), 1)
                self.assertEqual(memory.read('Waiting.Count'), 2)

    def test_sfc_diagnostics_persist_on_most_recent_run_entry_and_clear_on_initial(self):
        for mode in ('MostRecent', 'InitialStep'):
            with self.subTest(mode=mode):
                def configure(controller, _):
                    controller.set('SFCRestartPosition', mode)
                engine = self.checked(configure, sample=NESTED_STOPS_SAMPLE)
                memory = engine.memory
                engine.step(10)
                engine.step(10)
                memory.write('StartRequest', True)
                engine.step(10)
                engine.step(10)
                self.assertEqual(memory.read('Waiting.TMax'), 20)
                self.assertEqual(memory.read('InspectPath.Count'), 1)
                engine.enter_run()
                retain = mode == 'MostRecent'
                self.assertEqual(memory.read('Waiting.TMax'), 20 if retain else 0)
                self.assertEqual(memory.read('InspectPath.Count'), int(retain))
                memory.write('StartRequest', False)
                engine.step(10)
                self.assertEqual(memory.read('Waiting.Count'), 1)
                self.assertEqual(memory.read('InspectPath.Count'), int(retain))

    def test_sfc_diagnostics_roll_over_count_and_keep_the_longest_completed_time(self):
        engine = self.checked(sample=NESTED_STOPS_SAMPLE)
        memory = engine.memory
        memory.write('Waiting.Count', 0x7fffffff)
        memory.write('Waiting.TMax', 40)
        engine.step(10)
        self.assertEqual(memory.read('Waiting.Count'), 0)
        memory.write('StartRequest', True)
        engine.step(10)
        self.assertEqual(memory.read('Waiting.TMax'), 40)
        memory.write('StartRequest', False)
        memory.write('ResetRequest', True)
        engine.step(10)
        self.assertEqual(memory.read('Waiting.Count'), 1)
        self.assertEqual(memory.read('Waiting.TMax'), 40)

    def test_sfc_diagnostics_roll_back_with_a_failed_scan(self):
        def late_fault(controller, _):
            control = controller.find(".//Routine[@Name='MainRoutine']/RLLContent")
            rung = ET.SubElement(control, 'Rung', Number='2', Type='N')
            ET.SubElement(rung, 'Text').text = 'XIC(StartRequest)CPT(SlowScans,1/SlowScans);'
        engine = self.checked(late_fault, sample=NESTED_STOPS_SAMPLE)
        memory = engine.memory
        engine.step(10)
        memory.write('StartRequest', True)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertEqual(memory.read('Waiting.TMax'), 0)
        self.assertEqual(memory.read('PrepareSplit.Count'), 0)
        self.assertTrue(memory.read('Waiting.X'))
        memory.write('SlowScans', 1)
        engine.step(10)
        self.assertEqual(memory.read('Waiting.TMax'), 10)
        self.assertEqual(memory.read('PrepareSplit.Count'), 1)

    def test_nested_terminal_routes_cannot_share_a_stop_with_an_outer_sibling(self):
        def share_stop(_, chart):
            chart.remove(chart.find("Stop[@ID='7']"))
            chart.find("DirectedLink[@FromID='5']").set('ToID', '38')
        blockers = self.engine(share_stop, sample=NESTED_STOPS_SAMPLE).blockers
        self.assertIn('disjoint steps and one entry', ' '.join(blockers))

    def test_nested_terminal_route_can_compete_with_a_direct_stop(self):
        def alternate(controller, chart):
            tags = controller.find('Tags')
            tag = deepcopy(tags.find("Tag[@Name='InspectComplete']"))
            tag.set('Name', 'Skipped')
            tags.append(tag)
            chart.find("DirectedLink[@FromID='2']").set('ToID', '40')
            branch = ET.SubElement(chart, 'Branch', ID='40', BranchType='Selection',
                                   BranchFlow='Diverge', Priority='Default')
            ET.SubElement(branch, 'Leg', ID='41')
            ET.SubElement(branch, 'Leg', ID='42')
            bypass = ET.SubElement(chart, 'Transition', ID='43', X='20')
            condition = ET.SubElement(bypass, 'Condition')
            ET.SubElement(ET.SubElement(condition, 'STContent'), 'Line', Number='0').text = 'FastDoneRequest;'
            ET.SubElement(chart, 'Stop', ID='44', Operand='Skipped')
            for start, target in (('41', '43'), ('42', '30'), ('43', '44')):
                ET.SubElement(chart, 'DirectedLink', FromID=start, ToID=target)

        engine = self.checked(alternate, sample=NESTED_STOPS_SAMPLE)
        engine.memory.write('StartRequest', True)
        engine.memory.write('FastDoneRequest', True)
        engine.step(10)
        engine.step(10)
        self.assertTrue(engine.memory.read('Skipped.X'))
        self.assertFalse(engine.memory.read('FastPath.X'))
        self.assertTrue(engine.memory.read('SlowPath.X'))

    def test_nested_terminal_fork_can_bypass_an_outer_convergence(self):
        def alternate(controller, chart):
            tags = controller.find('Tags')
            tag = deepcopy(tags.find("Tag[@Name='PrepareSplit']"))
            tag.set('Name', 'JoinPath')
            tags.append(tag)
            chart.find("DirectedLink[@FromID='2']").set('ToID', '40')
            choice = ET.SubElement(chart, 'Branch', ID='40', BranchType='Selection',
                                   BranchFlow='Diverge', Priority='Default')
            ET.SubElement(choice, 'Leg', ID='41')
            ET.SubElement(choice, 'Leg', ID='42')
            alternate = ET.SubElement(chart, 'Transition', ID='43', X='20')
            condition = ET.SubElement(alternate, 'Condition')
            ET.SubElement(ET.SubElement(condition, 'STContent'), 'Line', Number='0').text = 'SlowDoneRequest;'
            ET.SubElement(chart, 'Step', ID='44', Operand='JoinPath')
            join = ET.SubElement(chart, 'Branch', ID='50', BranchType='Simultaneous',
                                 BranchFlow='Converge', Priority='Default')
            ET.SubElement(join, 'Leg', ID='51')
            ET.SubElement(join, 'Leg', ID='52')
            chart.find("DirectedLink[@FromID='3']").set('ToID', '52')
            for start, target in (('41', '43'), ('42', '30'), ('43', '44'), ('44', '51'), ('50', '5')):
                ET.SubElement(chart, 'DirectedLink', FromID=start, ToID=target)
        for join in (False, True):
            with self.subTest(join=join):
                engine = self.checked(alternate, sample=NESTED_STOPS_SAMPLE)
                memory = engine.memory
                memory.write('StartRequest', True)
                memory.write('SlowDoneRequest', join)
                memory.write('FastDoneRequest', True)
                memory.write('InspectDoneRequest', True)
                for _ in range(5):
                    engine.step(10)
                self.assertEqual(memory.read('SlowComplete.X'), join)
                self.assertEqual(memory.read('SlowPath.X'), not join)
                self.assertEqual(memory.read('FastComplete.X'), not join)
                self.assertEqual(memory.read('InspectComplete.X'), not join)
                if not join:
                    memory.write('SlowDoneRequest', True)
                    engine.step(10)
                    self.assertTrue(memory.read('SlowPath.X'))
                    self.assertFalse(memory.read('SlowComplete.X'))

    def test_sfr_restarts_a_terminal_group_and_clears_independent_stop_tags(self):
        def driver(controller, _):
            program = controller.find('.//Program')
            program.set('MainRoutineName', 'DriveReset')
            tags = controller.find('Tags')
            tag = ET.SubElement(tags, 'Tag', Name='ResetRequest', TagType='Base', DataType='BOOL')
            ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'), 'DataValue', DataType='BOOL', Value='0')
            routine = ET.SubElement(program.find('Routines'), 'Routine', Name='DriveReset', Type='RLL')
            content = ET.SubElement(routine, 'RLLContent')
            for index, text in enumerate(('XIC(ResetRequest)SFR(SplitWork,0);', 'JSR(SplitWork,0);')):
                ET.SubElement(ET.SubElement(content, 'Rung', Number=str(index), Type='N'), 'Text').text = text
        engine = self.checked(driver, sample=PARALLEL_STOPS_SAMPLE)
        memory = engine.memory
        memory.write('StartRequest', True)
        memory.write('FastDoneRequest', True)
        memory.write('SlowDoneRequest', True)
        engine.step(10)
        engine.step(10)
        self.assertTrue(memory.read('FastComplete.X'))
        self.assertTrue(memory.read('SlowComplete.X'))
        memory.write('StartRequest', False)
        memory.write('ResetRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Waiting.X'))
        self.assertFalse(memory.read('FastComplete.X'))
        self.assertFalse(memory.read('SlowComplete.X'))
        memory.write('ResetRequest', False)
        memory.write('StartRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('FastPath.X'))
        self.assertTrue(memory.read('SlowPath.X'))

    def test_stored_action_continues_after_all_parallel_paths_stop(self):
        def stored(_, chart):
            chart.find(".//Action[@Operand='CountSlow']").set('Qualifier', 'S')
        engine = self.checked(stored, sample=PARALLEL_STOPS_SAMPLE)
        memory = engine.memory
        memory.write('StartRequest', True)
        memory.write('FastDoneRequest', True)
        engine.step(10)
        engine.step(10)
        memory.write('SlowDoneRequest', True)
        engine.step(10)
        engine.step(10)
        self.assertTrue(memory.read('SlowComplete.X'))
        self.assertTrue(memory.read('CountSlow.A'))
        self.assertEqual(memory.read('SlowScans'), 3)

    def test_terminal_parallel_lane_can_select_between_two_stops(self):
        def add_selection(controller, chart):
            tags = controller.find('Tags')
            new_stop_tag = deepcopy(tags.find("Tag[@Name='FastComplete']"))
            new_stop_tag.set('Name', 'FastAlternate')
            tags.append(new_stop_tag)
            chart.find("DirectedLink[@FromID='2']").set('ToID', '30')
            branch = ET.SubElement(chart, 'Branch', ID='30', BranchType='Selection',
                                   BranchFlow='Diverge', Priority='Default')
            ET.SubElement(branch, 'Leg', ID='31')
            ET.SubElement(branch, 'Leg', ID='32')
            new_transition = ET.SubElement(chart, 'Transition', ID='8', X='200')
            condition = ET.SubElement(new_transition, 'Condition')
            ET.SubElement(ET.SubElement(condition, 'STContent'), 'Line', Number='0').text = 'TRUE;'
            ET.SubElement(chart, 'Stop', ID='9', Operand='FastAlternate')
            for start, target in (('31', '4'), ('32', '8'), ('8', '9')):
                ET.SubElement(chart, 'DirectedLink', FromID=start, ToID=target)
        for fast_done in (False, True):
            with self.subTest(fast_done=fast_done):
                engine = self.checked(add_selection, sample=PARALLEL_STOPS_SAMPLE)
                engine.memory.write('StartRequest', True)
                engine.memory.write('FastDoneRequest', fast_done)
                engine.step(10)
                engine.step(10)
                self.assertEqual(engine.memory.read('FastComplete.X'), fast_done)
                self.assertEqual(engine.memory.read('FastAlternate.X'), not fast_done)
                self.assertTrue(engine.memory.read('SlowPath.X'))

    def test_terminal_parallel_paths_cannot_share_a_stop(self):
        def share_stop(_, chart):
            chart.remove(chart.find("Stop[@ID='7']"))
            chart.find("DirectedLink[@FromID='5']").set('ToID', '6')
        self.assertIn('disjoint steps and one entry',
                      ' '.join(self.engine(share_stop, sample=PARALLEL_STOPS_SAMPLE).blockers))

    def test_step_time_alarms_latch_at_high_threshold_and_short_departure(self):
        engine = self.checked(sample=ALARM_SAMPLE)
        memory = engine.memory
        engine.step(10)
        self.assertEqual(memory.read('Work.LimitHigh'), 20)
        engine.step(10)
        self.assertFalse(memory.read('Work.AlarmHigh'))
        engine.step(10)
        self.assertEqual(memory.read('Work.T'), 20)
        self.assertTrue(memory.read('Work.AlarmHigh'))
        memory.write('Work.AlarmEn', False)
        memory.write('AdvanceRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Work.AlarmHigh'))
        self.assertTrue(memory.read('Inspect.X'))
        self.assertFalse(memory.read('Inspect.AlarmLow'))
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertTrue(memory.read('Inspect.AlarmLow'))
        memory.write('Work.AlarmHigh', False)
        engine.step(10)
        self.assertFalse(memory.read('Work.AlarmHigh'))
        self.assertTrue(memory.read('Inspect.AlarmLow'))

    def test_packed_status_is_shared_by_chart_ladder_st_and_monitor(self):
        engine = self.checked(sample=PAUSE_SAMPLE)
        memory = engine.memory
        memory.write('TimingWindow.Status.0', True)
        memory.write('DelayedAction.Status.1', True)
        engine.step(10)
        self.assertEqual(memory.read('StepStatusInAction'), -(1 << 30) + 1)
        self.assertFalse(memory.read('DelayedReady'))
        for _ in range(3):
            engine.step(10)
        self.assertTrue(memory.read('DelayedReady'))
        self.assertEqual(memory.read('DelayedAction.Status'), -(1 << 30) + 2)
        rows = {row['name']: row['value'] for row in memory.leaves()}
        self.assertIs(rows['DelayedAction.A'], True)
        self.assertIs(rows['DelayedAction.Q'], True)
        self.assertIs(rows['SampleResume.Q'], True)  # Legacy SFC_ACTION in the same project.
        self.assertNotIn('SampleResume.Status', rows)
        engine.step(10)
        self.assertFalse(memory.read('TimingWindow.X'))
        self.assertTrue(memory.read('TimingWindow.Status.27'))
        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('Complete.Status'), -(1 << 31))
        self.assertFalse(memory.read('DelayedReady'))
        self.assertEqual(memory.read('DelayedAction.Status'), 2)

    def test_packed_step_alarms_writes_and_rollback(self):
        def use_status(controller, chart):
            for record in controller.findall(".//Structure[@DataType='SFC_STEP']"):
                for member in list(record):
                    if member.get('DataType') == 'BOOL':
                        record.remove(member)
                ET.SubElement(record, 'DataValueMember', Name='Status', DataType='DINT', Value='33554433')
            transition = chart.find("Transition[@ID='3']/Condition/STContent/Line")
            transition.text = 'FinishRequest AND (100 / LimitExtraMs > 0);'

        engine = self.checked(use_status, sample=ALARM_SAMPLE)
        memory = engine.memory
        self.assertTrue(memory.read('Work.AlarmEn'))
        for _ in range(3):
            engine.step(10)
        self.assertTrue(memory.read('Work.Status.23'))
        memory.write('Work.Status.23', False)
        self.assertFalse(memory.read('Work.AlarmHigh'))
        memory.write('AdvanceRequest', True)
        engine.step(10)
        memory.write('FinishRequest', True)
        memory.write('LimitExtraMs', 0)
        before = memory.read('Inspect.Status')
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertEqual(memory.read('Inspect.Status'), before)
        self.assertFalse(memory.read('Inspect.AlarmLow'))
        memory.write('LimitExtraMs', 5)
        engine.step(10)
        self.assertEqual(memory.read('Inspect.Status'), (1 << 27) | (1 << 25) | (1 << 24) | 1)

    def test_packed_status_import_preserves_signed_bits_and_rejects_disagreement(self):
        def status(controller):
            return controller.find(".//Tag[@Name='Complete']/Data/Structure/DataValueMember[@Name='Status']")

        def hexadecimal(controller, _):
            status(controller).set('Value', '16#8000_0001')

        engine = self.checked(hexadecimal, sample=PAUSE_SAMPLE)
        self.assertEqual(engine.project.initial['complete']['Status'], -(1 << 31) + 1)
        self.assertEqual(engine.memory.read('Complete.Status'), 1)  # Prescan clears X.
        self.assertFalse(engine.memory.read('Complete.X'))

        def conflict(controller, chart):
            hexadecimal(controller, chart)
            ET.SubElement(controller.find(".//Tag[@Name='Complete']/Data/Structure"),
                          'DataValueMember', Name='X', DataType='BOOL', Value='0')

        bad = self.engine(conflict, sample=PAUSE_SAMPLE)
        self.assertIn('SFC_STOP X disagrees with Status.31', ' '.join(bad.blockers))

    def test_step_time_alarms_use_live_threshold_and_zero_disables_comparison(self):
        engine = self.checked(sample=ALARM_SAMPLE)
        memory = engine.memory
        memory.write('LimitExtraMs', -15)
        engine.step(10)
        engine.step(10)
        self.assertEqual(memory.read('Work.LimitHigh'), 0)
        self.assertFalse(memory.read('Work.AlarmHigh'))
        memory.write('LimitExtraMs', 5)
        engine.step(10)
        self.assertEqual(memory.read('Work.LimitHigh'), 20)
        self.assertTrue(memory.read('Work.AlarmHigh'))
        memory.write('AdvanceRequest', True)
        memory.write('Inspect.LimitLow', 0)
        engine.step(10)
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertFalse(memory.read('Inspect.AlarmLow'))

    def test_step_low_limit_expression_allows_departure_at_exact_threshold(self):
        def computed(_, chart):
            step = chart.find("Step[@Operand='Inspect']")
            step.set('LimitLowUsesExpression', 'Yes')
            limit = ET.SubElement(step, 'LimitLow')
            ET.SubElement(ET.SubElement(limit, 'STContent'), 'Line', Number='0').text = 'LimitBaseMs * 2;'
        engine = self.checked(computed, sample=ALARM_SAMPLE)
        memory = engine.memory
        memory.write('AdvanceRequest', True)
        for _ in range(4):
            engine.step(10)
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertEqual(memory.read('Inspect.T'), 30)
        self.assertEqual(memory.read('Inspect.LimitLow'), 30)
        self.assertFalse(memory.read('Inspect.AlarmLow'))

    def test_invalid_low_limit_expression_rolls_back_departure_and_recovers(self):
        def invalid(_, chart):
            step = chart.find("Step[@Operand='Inspect']")
            step.set('LimitLowUsesExpr', 'true')
            limit = ET.SubElement(step, 'LimitLow')
            ET.SubElement(ET.SubElement(limit, 'STContent'), 'Line', Number='0').text = '10 / LimitExtraMs;'
        engine = self.checked(invalid, sample=ALARM_SAMPLE)
        memory = engine.memory
        memory.write('AdvanceRequest', True)
        engine.step(10)
        memory.write('FinishRequest', True)
        memory.write('LimitExtraMs', 0)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertTrue(memory.read('Inspect.X'))
        self.assertFalse(memory.read('Inspect.AlarmLow'))
        self.assertFalse(memory.read('Complete.X'))
        memory.write('LimitExtraMs', 5)
        engine.step(10)
        self.assertEqual(memory.read('Inspect.LimitLow'), 2)
        self.assertTrue(memory.read('Inspect.AlarmLow'))
        self.assertTrue(memory.read('Complete.X'))

    def test_step_limit_expression_requires_numeric_type_and_backing_alarm_fields(self):
        def boolean(_, chart):
            chart.find('Step/LimitHigh/STContent/Line').text = 'FinishRequest;'
        self.assertIn('high limit expression requires a numeric result',
                      ' '.join(self.engine(boolean, sample=ALARM_SAMPLE).blockers))
        def missing_fields(controller, _):
            for structure in controller.findall(".//Structure[@DataType='SFC_STEP']"):
                structure.remove(structure.find("./DataValueMember[@Name='AlarmEn']"))
        self.assertIn('LimitHigh expression requires AlarmEn, AlarmHigh and LimitHigh',
                      ' '.join(self.engine(missing_fields, sample=ALARM_SAMPLE).blockers))

    def test_until_false_crosses_two_steps_then_waits_once_at_false_transition(self):
        engine = self.checked(sample=UNTIL_FALSE_SAMPLE)
        memory = engine.memory
        memory.write('StartRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('AwaitRelease.X'))
        self.assertEqual(memory.read('AwaitRelease.T'), 0)
        self.assertEqual(memory.read('SetupScans'), 1)
        self.assertEqual(memory.read('WaitScans'), 1)
        transitions = [item for item in engine.trace if item['language'] == 'SFC']
        self.assertEqual([(item['number'], item['power'], item['release_ms']) for item in transitions],
                         [('1', True, 10), ('3', True, 10), ('5', False, 10)])
        engine.step(10)
        self.assertEqual(memory.read('AwaitRelease.T'), 10)
        self.assertEqual(memory.read('WaitScans'), 2)
        memory.write('ReleaseRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('WaitScans'), 2)

    def test_until_false_joins_parallel_paths_without_rescanning_waiting_sibling(self):
        def configure(controller, _):
            controller.set('SFCExecutionControl', 'UntilFalse')
        engine = self.checked(configure, sample=PARALLEL_SAMPLE)
        memory = engine.memory
        routine = engine.project.routines['mainprogram/parallel']
        memory.write('StartRequest', True)
        memory.write('Release', True)
        for right in (1, 2):
            engine.step(10)
            self.assertEqual(engine.sequential_charts.active_steps(routine), ('2', '5'))
            self.assertEqual(memory.read('RightPasses'), right)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('LeftPasses'), 1)
        self.assertEqual(memory.read('RightPasses'), 3)

    def test_until_false_stops_at_next_step_when_an_action_requests_pause(self):
        def configure(controller, chart):
            body = chart.find('.//Action/Body/STContent')
            ET.SubElement(body, 'Line', Number='1').text = 'JSR(HoldChart,0);'
            routines = controller.find('.//Routines')
            routine = ET.SubElement(routines, 'Routine', Name='HoldChart', Type='ST')
            ET.SubElement(ET.SubElement(routine, 'STContent'), 'Line', Number='0').text = 'SFP(Initialize,1);'
        engine = self.checked(configure, sample=UNTIL_FALSE_SAMPLE)
        engine.memory.write('StartRequest', True)
        engine.step(10)
        self.assertTrue(engine.memory.read('AwaitRelease.X'))
        self.assertEqual(engine.memory.read('WaitScans'), 0)
        chart = engine.project.routines['mainprogram/initialize']
        self.assertTrue(engine.sequential_charts.is_paused(chart))

    def test_until_false_true_cycle_faults_at_scan_budget_and_rolls_back(self):
        def close_loop(_, chart):
            chart.remove(chart.find('Stop'))
            chart.find("DirectedLink[@FromID='5']").set('ToID', '0')
        engine = self.checked(close_loop, sample=UNTIL_FALSE_SAMPLE)
        engine.instruction_limit = 30
        memory = engine.memory
        memory.write('StartRequest', True)
        memory.write('ReleaseRequest', True)
        with self.assertRaisesRegex(ModelError, 'budget'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 0)
        self.assertEqual(memory.read('SetupScans'), 0)
        self.assertEqual(memory.read('WaitScans'), 0)
        self.assertFalse(memory.read('AwaitRelease.X'))
        memory.write('ReleaseRequest', False)
        engine.step(10)
        self.assertTrue(memory.read('AwaitRelease.X'))
        self.assertEqual(memory.read('SetupScans'), 1)

    def test_automatic_postscan_clears_inline_and_called_outputs_without_parameter_transfers(self):
        engine = self.checked(sample=AUTOMATIC_RESET_SAMPLE)
        memory = engine.memory
        outputs = ('InlineCommand', 'TextCommand', 'LadderCommand')
        self.assertEqual(memory.read('WorkingValue'), 7)
        engine.step(10)
        self.assertTrue(all(memory.read(tag) for tag in outputs))
        self.assertTrue(memory.read('ReturnedValue'))
        self.assertEqual(memory.read('BatchResult'), 4)
        self.assertEqual(memory.read('RetainedBatch'), 4)
        self.assertEqual(memory.read('WorkingValue'), 0)
        memory.write('Supply', False)
        # None of the ordinary ladder operand reads or writes run during cleanup.
        memory.write('BatchDivisor', 0)
        memory.write('BatchResult', 8)
        memory.write('WorkingValue', 9)
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(any(memory.read(tag) for tag in outputs))
        self.assertTrue(memory.read('RoutineInput'))
        self.assertTrue(memory.read('ReturnedValue'))
        self.assertEqual(memory.read('RetainedScans'), 1)
        self.assertEqual(memory.read('BatchResult'), 8)
        self.assertEqual(memory.read('RetainedBatch'), 4)
        self.assertEqual(memory.read('WorkingValue'), 9)

    def test_automatic_reset_skips_ladder_computations_and_res(self):
        def configure(controller, _):
            ladder = controller.find(".//Routine[@Name='UpdateCoil']/RLLContent")
            text = ladder.find('Rung/Text')
            text.text = ('XIC(RoutineInput)ADD(BatchInput,6,BatchResult)SUB(BatchResult,2,BatchResult)'
                         'MUL(BatchResult,2,BatchResult)CPT(RetainedBatch,BatchResult/BatchDivisor)'
                         'RES(CleanupTimer)OTE(LadderCommand);')
            tag = ET.SubElement(controller.find('Tags'), 'Tag', Name='CleanupTimer',
                                TagType='Base', DataType='TIMER')
            data = ET.SubElement(tag, 'Data', Format='Decorated')
            timer = ET.SubElement(data, 'Structure', DataType='TIMER')
            for name, dtype in (('PRE', 'DINT'), ('ACC', 'DINT'), ('EN', 'BOOL'),
                                ('TT', 'BOOL'), ('DN', 'BOOL')):
                ET.SubElement(timer, 'DataValueMember', Name=name, DataType=dtype, Value='0')

        engine = self.checked(configure, sample=AUTOMATIC_RESET_SAMPLE)
        memory = engine.memory
        memory.write('CleanupTimer.ACC', 3)
        engine.step(10)
        self.assertEqual(memory.read('BatchResult'), 32)
        self.assertEqual(memory.read('RetainedBatch'), 10)
        self.assertEqual(memory.read('CleanupTimer.ACC'), 0)

        memory.write('BatchInput', 100)
        memory.write('BatchDivisor', 0)
        memory.write('CleanupTimer.ACC', 7)
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertFalse(memory.read('LadderCommand'))
        self.assertEqual(memory.read('BatchResult'), 32)
        self.assertEqual(memory.read('RetainedBatch'), 10)
        self.assertEqual(memory.read('CleanupTimer.ACC'), 7)

    def test_automatic_reset_follows_fbd_calls_to_ladder_timers(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        engine.step(10)
        self.assertEqual(memory.read('LadderOn.ACC'), 10)
        self.assertTrue(memory.read('LadderOff.DN'))
        retentive = memory.read('LadderRetentive').copy()
        block = memory.read('BlockTimer').copy()
        self.assertEqual(retentive['ACC'], 10)
        self.assertEqual(block['ACC'], 10)
        self.assertTrue(block['EnableIn'])
        self.assertTrue(block['EnableOut'])
        self.assertEqual(memory.read('PublishedElapsed'), 10)
        math = memory.read('BatchMath').copy()
        self.assertEqual(math, dict(EnableIn=True, EnableOut=True, SourceA=12.0, SourceB=3.0, Dest=4.0))
        self.assertEqual(memory.read('PublishedQuotient'), 4.0)
        range_block = memory.read('QuotientRange').copy()
        self.assertEqual(range_block, dict(EnableIn=True, EnableOut=True, LowLimit=4.0,
                                          Test=4.0, HighLimit=6.0, Dest=True))
        self.assertTrue(memory.read('PublishedInRange'))

        memory.write('BlockDivisor', 0.0)
        memory.write('PublishedInRange', False)
        memory.write('PublishedQuotient', 9.0)
        memory.write('LadderOff.PRE', 80)
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('LadderOn'), dict(PRE=50, ACC=0, EN=False, TT=False, DN=False))
        self.assertEqual(memory.read('LadderOff'), dict(PRE=80, ACC=80, EN=False, TT=False, DN=False))
        self.assertEqual(memory.read('LadderRetentive'), retentive)
        self.assertEqual(memory.read('BlockTimer'), {**block, 'EnableIn': False, 'EnableOut': False})
        self.assertEqual(memory.read('PublishedElapsed'), 10)
        self.assertEqual(memory.read('BatchMath'), math)
        self.assertEqual(memory.read('PublishedQuotient'), 9.0)
        self.assertEqual(memory.read('QuotientRange'), range_block)
        self.assertFalse(memory.read('PublishedInRange'))

    def test_automatic_reset_postscans_fbd_subroutine_without_replaying_parameters(self):
        def configure(controller, chart):
            tags = controller.find('Tags')
            for name, dtype, value in (('DivisorRequest', 'REAL', '3.0'),
                                       ('ElapsedReturn', 'DINT', '0'),
                                       ('ElapsedResult', 'DINT', '0')):
                tag = ET.SubElement(tags, 'Tag', Name=name, TagType='Base', DataType=dtype)
                ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                              'DataValue', DataType=dtype, Value=value)
            body = chart.find('.//Body/STContent/Line')
            body.text = 'JSR(UpdateBlock,1,DivisorRequest,ElapsedResult);'
            sheet = controller.find('.//Routine[@Name="UpdateBlock"]/FBDContent/Sheet')
            sheet.remove(sheet.find('IRef[@ID="5"]'))
            ET.SubElement(sheet, 'SBR', ID='5', In='BlockDivisor')
            sheet.find('Wire[@FromID="5"]').set('FromParam', 'BlockDivisor')
            ET.SubElement(sheet, 'RET', ID='90', Ret='ElapsedReturn')
            ET.SubElement(sheet, 'Wire', FromID='2', FromParam='ACC',
                          ToID='90', ToParam='ElapsedReturn')

        engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        engine.step(10)
        self.assertTrue(memory.read('BlockTimer.EnableOut'))
        self.assertEqual(memory.read('ElapsedReturn'), 10)
        self.assertEqual(memory.read('ElapsedResult'), 10)

        memory.write('DivisorRequest', 0.0)
        memory.write('ElapsedReturn', 47)
        memory.write('ElapsedResult', 53)
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('BlockTimer.EnableIn'))
        self.assertFalse(memory.read('BlockTimer.EnableOut'))
        self.assertEqual(memory.read('BlockDivisor'), 3.0)
        self.assertEqual(memory.read('ElapsedReturn'), 47)
        self.assertEqual(memory.read('ElapsedResult'), 53)

    def test_automatic_reset_retains_fbd_comparison_and_skips_ladder_conditions(self):
        def configure(controller, _):
            tag = controller.find("./Tags/Tag[@Name='QuotientRange']")
            tag.set('DataType', 'FBD_COMPARE')
            structure = tag.find('./Data/Structure')
            structure.set('DataType', 'FBD_COMPARE')
            structure.find("DataValueMember[@Name='LowLimit']").set('Name', 'SourceA')
            structure.find("DataValueMember[@Name='Test']").set('Name', 'SourceB')
            structure.remove(structure.find("DataValueMember[@Name='HighLimit']"))
            sheet = controller.find(".//Routine[@Name='UpdateBlock']//Sheet")
            block = sheet.find("Block[@ID='14']")
            block.set('Type', 'EQU')
            block.set('VisiblePins', 'EnableIn SourceA SourceB EnableOut Dest')
            sheet.find("Wire[@ToID='14']").set('ToParam', 'SourceB')

            rung = controller.find(".//Routine[@Name='UpdateLadder']//Rung[@Number='0']/Text")
            rung.text = ('EQU(BitMask,3)LIM(1,BitMask,3)MEQ(BitMask,3,3)'
                         'CMP(BitMask / BlockDivisor > 0)TON(LadderOn,?,?);')

        engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        engine.step(10)
        comparison = memory.read('QuotientRange').copy()
        self.assertTrue(comparison['Dest'])
        self.assertTrue(comparison['EnableOut'])
        self.assertEqual(memory.read('LadderOn.ACC'), 10)

        memory.write('BlockDivisor', 0.0)
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('QuotientRange'), comparison)
        self.assertEqual(memory.read('LadderOn.ACC'), 0)
        self.assertFalse(memory.read('LadderOn.EN'))

    def test_automatic_reset_retains_advanced_fbd_math_block(self):
        def configure(controller, _):
            tag = controller.find("./Tags/Tag[@Name='BatchMath']")
            tag.set('DataType', 'FBD_MATH_ADVANCED')
            structure = tag.find('./Data/Structure')
            structure.set('DataType', 'FBD_MATH_ADVANCED')
            structure.remove(structure.find("DataValueMember[@Name='SourceA']"))
            structure.find("DataValueMember[@Name='SourceB']").set('Name', 'Source')
            sheet = controller.find(".//Routine[@Name='UpdateBlock']//Sheet")
            block = sheet.find("Block[@ID='6']")
            block.set('Type', 'LN')
            block.set('VisiblePins', 'EnableIn Source EnableOut Dest')
            sheet.find("Wire[@ToID='6']").set('ToParam', 'Source')

        engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        memory.write('BlockDivisor', 2.0)
        engine.step(10)
        result = memory.read('PublishedQuotient')
        self.assertAlmostEqual(result, 0.69314718)
        self.assertTrue(memory.read('BatchMath.EnableOut'))

        memory.write('BlockDivisor', 0.0)
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('BatchMath.Source'), 2.0)
        self.assertEqual(memory.read('BatchMath.Dest'), result)
        self.assertTrue(memory.read('BatchMath.EnableOut'))

    def test_automatic_reset_preserves_fbd_logic_results_without_replaying_wires(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        gate = dict(EnableIn=True, EnableOut=True, In=False, Out=True)
        self.assertEqual(memory.read('Gate'), gate)
        self.assertTrue(memory.read('PublishedGate'))
        selected = memory.read('SelectedBits').copy()
        self.assertEqual(selected, dict(EnableIn=True, EnableOut=True, SourceA=7, SourceB=3, Dest=3))
        self.assertEqual(memory.read('PublishedBits'), 3)

        memory.write('GateInput', True)
        memory.write('BitMask', 0)
        memory.write('PublishedGate', False)
        memory.write('PublishedBits', 99)
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('Gate'), {**gate, 'EnableIn': False, 'EnableOut': False})
        self.assertEqual(memory.read('SelectedBits'), selected)
        self.assertFalse(memory.read('PublishedGate'))
        self.assertEqual(memory.read('PublishedBits'), 99)

    def test_automatic_reset_clears_target_bit_move_enables_in_st_and_fbd(self):
        moves = {
            'MVMT': ('TextMask', {'Source': 1, 'Mask': 3, 'Target': 6}),
            'BTDT': ('TextField', {'Source': 1, 'SourceBit': 0, 'Length': 2, 'DestBit': 0, 'Target': 6}),
        }
        for language, instruction in product(('ST', 'FBD'), moves):
            with self.subTest(language=language, instruction=instruction):
                tag_name, inputs = moves[instruction]

                def configure(controller, _):
                    source = ET.parse(SAMPLE.with_name('TargetMoveLab.L5X'))
                    tag = deepcopy(source.find(f".//Tag[@Name='{tag_name}']"))
                    tag.set('Name', 'BitMove')
                    controller.find('Tags').append(tag)
                    if language == 'ST':
                        body = controller.find('.//Action/Body/STContent')
                        ET.SubElement(body, 'Line', Number='1').text = f'{instruction}(BitMove);'
                    else:
                        sheet = controller.find(".//Routine[@Name='UpdateBlock']//Sheet[@Number='2']")
                        ET.SubElement(sheet, 'Block', ID='16', Type=instruction, Operand='BitMove')

                engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
                memory = engine.memory
                memory.write('BitMove.EnableIn', True)
                for member, value in inputs.items():
                    memory.write('BitMove.' + member, value)
                engine.step(10)
                self.assertTrue(memory.read('BitMove.EnableOut'))
                self.assertEqual(memory.read('BitMove.Dest'), 5)
                memory.write('FinishRequest', True)
                engine.step(10)
                self.assertTrue(memory.read('Complete.X'))
                self.assertFalse(memory.read('BitMove.EnableIn'))
                self.assertFalse(memory.read('BitMove.EnableOut'))
                self.assertEqual(memory.read('BitMove.Dest'), 5)

    def test_automatic_reset_preserves_sel_and_mux_outputs_and_diagnostics(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        self.assertEqual(memory.read('PublishedChannel'), 7.0)
        memory.write('ChannelRequest', 0)
        engine.step(10)
        choice = memory.read('BatchChoice').copy()
        mux = memory.read('BatchMux').copy()
        self.assertTrue(choice['EnableOut'])
        self.assertTrue(mux['EnableOut'])
        self.assertEqual(mux['Out'], 7.0)
        self.assertEqual(mux['Status'], 3)

        memory.write('ChooseAlternate', True)
        memory.write('ChannelRequest', 1)
        memory.write('PublishedChannel', 90.0)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('BatchChoice'), choice)
        self.assertEqual(memory.read('BatchMux'), {**mux, 'EnableIn': False, 'EnableOut': False})
        self.assertEqual(memory.read('PublishedChannel'), 90.0)

    def test_automatic_reset_clears_esel_enables_in_st_and_fbd(self):
        for language in ('ST', 'FBD'):
            with self.subTest(language=language):
                def configure(controller, _):
                    process_lab = ET.parse(SAMPLE.with_name('FBDProcessLab.L5X'))
                    tag = deepcopy(process_lab.find(".//Tag[@Name='Selector']"))
                    controller.find('Tags').append(tag)
                    if language == 'ST':
                        body = controller.find('.//Action/Body/STContent')
                        ET.SubElement(body, 'Line', Number='1').text = 'ESEL(Selector);'
                    else:
                        sheet = controller.find(".//Routine[@Name='UpdateBlock']//Sheet[@Number='3']")
                        ET.SubElement(sheet, 'Block', ID='25', Type='ESEL', Operand='Selector')

                engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
                memory = engine.memory
                for member, value in (('ProgProgReq', True), ('SelectorMode', 0),
                                      ('ProgSelector', 2), ('In2', 17.0)):
                    memory.write('Selector.' + member, value)
                engine.step(10)
                self.assertTrue(memory.read('Selector.EnableOut'))
                self.assertEqual(memory.read('Selector.Out'), 17.0)
                self.assertEqual(memory.read('Selector.SelectedIn'), 2)

                memory.write('Selector.OperOperReq', True)
                memory.write('FinishRequest', True)
                previous = memory.read('Selector').copy()
                engine.step(10)

                self.assertTrue(memory.read('Complete.X'))
                self.assertEqual(memory.read('Selector'), {**previous, 'EnableIn': False, 'EnableOut': False})

    def test_automatic_reset_clears_signal_enables_without_replaying_wires(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        scale = memory.read('ScaleSignal').copy()
        limit = memory.read('LimitSignal').copy()
        self.assertTrue(scale['EnableOut'])
        self.assertEqual(scale['Out'], 8.0)
        self.assertTrue(limit['EnableOut'])
        self.assertTrue(limit['HighAlarm'])
        self.assertEqual(memory.read('PublishedSignal'), 6.0)

        memory.write('RawSignal', 20.0)
        memory.write('PublishedSignal', 15.0)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('ScaleSignal'), {**scale, 'EnableIn': False, 'EnableOut': False})
        self.assertEqual(memory.read('LimitSignal'), {**limit, 'EnableIn': False, 'EnableOut': False})
        self.assertEqual(memory.read('PublishedSignal'), 15.0)

    def test_automatic_reset_preserves_pulse_history_in_st_and_fbd(self):
        for language in ('ST', 'FBD'):
            with self.subTest(language=language):
                def configure(controller, _):
                    pulse_lab = ET.parse(SAMPLE.with_name('PulseMultiplierLab.L5X'))
                    controller.find('Tags').append(deepcopy(pulse_lab.find(".//Tag[@Name='PulseState']")))
                    if language == 'ST':
                        body = controller.find('.//Action/Body/STContent')
                        ET.SubElement(body, 'Line', Number='1').text = 'PMUL(PulseState);'
                    else:
                        sheet = controller.find(".//Routine[@Name='UpdateBlock']//Sheet[@Number='4']")
                        ET.SubElement(sheet, 'Block', ID='34', Type='PMUL', Operand='PulseState')

                engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
                memory = engine.memory
                memory.write('PulseState.Multiplier', 150000)
                engine.step(10)
                memory.write('PulseState.In', 3)
                engine.step(10)
                self.assertTrue(memory.read('PulseState.EnableOut'))
                self.assertEqual(memory.read('PulseState.Out'), 4.0)
                key, parts, _ = memory.resolve('PulseState')
                history_key = ('ST-PULSE-MULTIPLIER', key, tuple(parts))
                history = engine.last_timer[history_key].copy()
                self.assertEqual(history['remainder'], 50000)

                memory.write('PulseState.In', 10)
                memory.write('FinishRequest', True)
                previous = memory.read('PulseState').copy()
                engine.step(10)

                self.assertTrue(memory.read('Complete.X'))
                self.assertEqual(memory.read('PulseState'), {**previous, 'EnableIn': False, 'EnableOut': False})
                self.assertEqual(engine.last_timer[history_key], history)

    def test_automatic_reset_retains_fbd_rate_limiter_output_and_history(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        self.assertEqual(memory.read('PublishedRamp'), 6.0)
        memory.write('RawSignal', 20.0)
        engine.step(10)
        ramp = memory.read('SignalRamp').copy()
        self.assertTrue(ramp['EnableOut'])
        self.assertEqual(ramp['Out'], 5.0)
        self.assertEqual(ramp['DeltaT'], 0.5)
        key, parts, _ = memory.resolve('SignalRamp')
        history_key = ('ST-RATE-LIMITER', key, tuple(parts))
        history = engine.last_timer[history_key].copy()

        memory.write('RawSignal', 100.0)
        memory.write('PublishedRamp', 99.0)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('SignalRamp'), {**ramp, 'EnableIn': False, 'EnableOut': False})
        self.assertEqual(memory.read('PublishedRamp'), 99.0)
        self.assertEqual(engine.last_timer[history_key], history)

    def test_automatic_reset_retains_s_curve_history_in_st_and_fbd(self):
        for language in ('ST', 'FBD'):
            with self.subTest(language=language):
                def configure(controller, _):
                    curve_lab = ET.parse(SAMPLE.with_name('SCurveLab.L5X'))
                    controller.find('Tags').append(deepcopy(curve_lab.find(".//Tag[@Name='RampState']")))
                    if language == 'ST':
                        body = controller.find('.//Action/Body/STContent')
                        ET.SubElement(body, 'Line', Number='1').text = 'SCRV(RampState);'
                    else:
                        sheet = controller.find(".//Routine[@Name='UpdateBlock']//Sheet[@Number='4']")
                        ET.SubElement(sheet, 'Block', ID='37', Type='SCRV', Operand='RampState')

                engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
                memory = engine.memory
                for member, value in (('OversampleDT', 0.5), ('AccelRate', 2.0),
                                      ('DecelRate', 2.0), ('JerkRate', 2.0), ('In', 10.0)):
                    memory.write('RampState.' + member, value)
                engine.step(10)
                self.assertTrue(memory.read('RampState.EnableOut'))
                self.assertEqual(memory.read('RampState.Out'), 0.25)
                self.assertEqual(memory.read('RampState.Rate'), 1.0)
                self.assertTrue(memory.read('RampState.S_Mode'))
                key, parts, _ = memory.resolve('RampState')
                history_key = ('ST-S-CURVE', key, tuple(parts))
                history = engine.last_timer[history_key].copy()

                memory.write('RampState.Initialize', True)
                memory.write('FinishRequest', True)
                before = memory.read('RampState').copy()
                engine.step(10)

                self.assertTrue(memory.read('Complete.X'))
                self.assertEqual(memory.read('RampState'), {**before, 'EnableIn': False, 'EnableOut': False})
                self.assertEqual(engine.last_timer[history_key], history)

    def test_automatic_reset_preserves_derivative_sample_and_output(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        self.assertEqual(memory.read('PublishedSlope'), 0.0)
        memory.write('RawSignal', 20.0)
        engine.step(10)
        slope = memory.read('SignalSlope').copy()
        self.assertEqual(memory.read('PublishedSlope'), -2.0)
        self.assertEqual(slope['In'], 5.0)
        self.assertTrue(slope['EnableOut'])
        key, parts, _ = memory.resolve('SignalSlope')
        history_key = ('ST-DERIVATIVE', key, tuple(parts))
        sample = engine.last_timer[history_key].copy()

        memory.write('RawSignal', 100.0)
        memory.write('PublishedSlope', 99.0)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('SignalSlope'), {**slope, 'EnableIn': False, 'EnableOut': False})
        self.assertEqual(memory.read('PublishedSlope'), 99.0)
        self.assertEqual(engine.last_timer[history_key], sample)

    def test_automatic_reset_preserves_filter_history_in_st_and_fbd(self):
        for language in ('ST', 'FBD'):
            with self.subTest(language=language):
                def configure(controller, _):
                    filter_lab = ET.parse(SAMPLE.with_name('FilterLab.L5X'))
                    controller.find('Tags').append(deepcopy(filter_lab.find(".//Tag[@Name='FilterState']")))
                    if language == 'ST':
                        body = controller.find('.//Action/Body/STContent')
                        ET.SubElement(body, 'Line', Number='1').text = 'LPF(FilterState);'
                    else:
                        sheet = controller.find(".//Routine[@Name='UpdateBlock']//Sheet[@Number='4']")
                        ET.SubElement(sheet, 'Block', ID='40', Type='LPF', Operand='FilterState')

                engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
                memory = engine.memory
                engine.step(10)
                memory.write('FilterState.In', 8.0)
                engine.step(10)
                self.assertTrue(memory.read('FilterState.EnableOut'))
                self.assertEqual(memory.read('FilterState.Out'), 4.0)
                key, parts, _ = memory.resolve('FilterState')
                history_key = ('ST-LOW-PASS', key, tuple(parts))
                history = deepcopy(engine.last_timer[history_key])

                memory.write('FilterState.Initialize', True)
                memory.write('FinishRequest', True)
                before = memory.read('FilterState').copy()
                engine.step(10)

                self.assertTrue(memory.read('Complete.X'))
                self.assertEqual(memory.read('FilterState'), {**before, 'EnableIn': False, 'EnableOut': False})
                self.assertEqual(engine.last_timer[history_key], history)

    def test_automatic_reset_retains_wired_moving_average_and_samples(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        self.assertEqual(memory.read('PublishedMean'), 80.0)
        memory.write('RawSignal', 20.0)
        engine.step(10)
        self.assertEqual(memory.read('PublishedMean'), 50.0)
        mean = memory.read('SignalMean').copy()
        self.assertTrue(mean['EnableOut'])
        self.assertEqual(memory.read('SignalSamples'), [20.0, 80.0, 0.0])

        memory.write('RawSignal', 100.0)
        memory.write('PublishedMean', 99.0)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('SignalMean'), {**mean, 'EnableIn': False, 'EnableOut': False})
        self.assertEqual(memory.read('SignalSamples'), [20.0, 80.0, 0.0])
        self.assertEqual(memory.read('PublishedMean'), 99.0)

    def test_automatic_reset_retains_statistic_extrema_and_delay_state_in_st_and_fbd(self):
        cases = (
            ('MAVE', 'MovingLab.L5X', 'GraphMeanState', 'GraphMeanSamples', 'ST-MOVING', 8.0),
            ('MSTD', 'MovingLab.L5X', 'GraphDeviationState', 'GraphDeviationSamples', 'ST-MOVING', 4.0),
            ('MAXC', 'CaptureLab.L5X', 'HighState', None, 'ST-CAPTURE', 12.0),
            ('MINC', 'CaptureLab.L5X', 'LowState', None, 'ST-CAPTURE', 4.0),
            ('DEDT', 'CurveDelayLab.L5X', 'GraphDelayState', 'GraphDelayBuffer', 'ST-DEADTIME', 7.0),
        )
        for instruction, fixture, record, storage, history_kind, expected in cases:
            for language in ('ST', 'FBD'):
                with self.subTest(instruction=instruction, language=language):
                    def configure(controller, _):
                        source = ET.parse(SAMPLE.with_name(fixture))
                        for name in filter(None, (record, storage)):
                            controller.find('Tags').append(deepcopy(source.find(f".//Tag[@Name='{name}']")))
                        if language == 'ST':
                            body = controller.find('.//Action/Body/STContent')
                            args = ','.join(filter(None, (record, storage)))
                            ET.SubElement(body, 'Line', Number='1').text = f'{instruction}({args});'
                        else:
                            sheet = controller.find(".//Routine[@Name='UpdateBlock']//Sheet[@Number='5']")
                            block = ET.SubElement(sheet, 'Block', ID='53', Type=instruction, Operand=record)
                            if storage:
                                ET.SubElement(block, 'Array', Name='StorageArray', Operand=storage)

                    engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
                    memory = engine.memory
                    if instruction == 'DEDT':
                        memory.write(f'{record}.Deadtime', 0.5)
                        memory.write(f'{record}.OversampleDT', 0.5)
                        memory.write(f'{storage}[0]', 7.0)
                    memory.write(f'{record}.In', 12.0)
                    engine.step(10)
                    memory.write(f'{record}.In', 4.0)
                    engine.step(10)

                    self.assertTrue(memory.read(f'{record}.EnableIn'))
                    self.assertTrue(memory.read(f'{record}.EnableOut'))
                    self.assertEqual(memory.read(f'{record}.Out'), expected)
                    if storage:
                        samples = list(memory.read(storage))
                    key, parts, _ = memory.resolve(record)
                    history_key = (history_kind, key, tuple(parts))
                    history = deepcopy(engine.last_timer[history_key])

                    memory.write(f'{record}.In', -99.0)
                    memory.write('FinishRequest', True)
                    before = memory.read(record).copy()
                    engine.step(10)

                    self.assertTrue(memory.read('Complete.X'))
                    self.assertEqual(memory.read(record), {**before, 'EnableIn': False, 'EnableOut': False})
                    self.assertEqual(engine.last_timer[history_key], history)
                    if storage:
                        self.assertEqual(memory.read(storage), samples)

    def test_automatic_reset_retains_wired_flip_flop_and_accumulator(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        self.assertFalse(memory.read('PublishedLatch'))
        self.assertEqual(memory.read('SignalTotal.Out'), 3.0)
        memory.write('ClockInput', True)
        engine.step(10)
        self.assertTrue(memory.read('PublishedLatch'))
        self.assertEqual(memory.read('SignalTotal.Out'), 6.0)

        memory.write('ClockInput', False)
        memory.write('ClockedState.Clear', True)
        memory.write('PublishedLatch', False)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('ClockedState.EnableOut'))
        self.assertTrue(memory.read('ClockedState.Clock'))
        self.assertTrue(memory.read('ClockedState.Q'))
        self.assertFalse(memory.read('PublishedLatch'))
        self.assertFalse(memory.read('SignalTotal.EnableOut'))
        self.assertEqual(memory.read('SignalTotal.Out'), 6.0)

    def test_automatic_reset_retains_boolean_and_accumulated_state_in_st_and_fbd(self):
        cases = (
            ('DFF', 'DigitalLab.L5X', 'DState', {'D': True}, {'Clock': True}, 'Q', True, 'Clear'),
            ('JKFF', 'DigitalLab.L5X', 'ToggleState', {}, {'Clock': True}, 'Q', True, 'Clear'),
            ('RESD', 'DigitalLab.L5X', 'ResetState', {'Set': True}, {}, 'Out', True, 'Reset'),
            ('SETD', 'DigitalLab.L5X', 'SetState', {'Reset': True}, {}, 'Out', False, 'Set'),
            ('UPDN', 'AccumulatorLab.L5X', 'TotalState', {'InPlus': 3.0}, {}, 'Out', 6.0, 'Initialize'),
            ('INTG', 'AccumulatorLab.L5X', 'IntegralState',
             {'TimingMode': 1, 'OversampleDT': 0.5, 'IGain': 2.0, 'In': 8.0, 'Initialize': True},
             {'Initialize': False}, 'Out', 8.0, 'Initialize'),
            ('TOT', 'TotalizerLab.L5X', 'GraphState',
             {'OversampleDT': 0.5, 'In': 8.0, 'ProgProgReq': True, 'ProgStartReq': True},
             {}, 'Total', 4.0, 'ProgResetReq'),
        )
        for instruction, fixture, record, initial, second, output, expected, request in cases:
            for language in ('ST', 'FBD'):
                with self.subTest(instruction=instruction, language=language):
                    def configure(controller, _):
                        source = ET.parse(SAMPLE.with_name(fixture))
                        tag = source.find(f".//Tag[@Name='{record}']")
                        controller.find('Tags').append(deepcopy(tag))
                        if language == 'ST':
                            body = controller.find('.//Action/Body/STContent')
                            ET.SubElement(body, 'Line', Number='1').text = f'{instruction}({record});'
                        else:
                            sheet = controller.find(".//Routine[@Name='UpdateBlock']//Sheet[@Number='6']")
                            ET.SubElement(sheet, 'Block', ID='64', Type=instruction, Operand=record)

                    engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
                    memory = engine.memory
                    for member, value in initial.items():
                        memory.write(f'{record}.{member}', value)
                    engine.step(10)
                    for member, value in second.items():
                        memory.write(f'{record}.{member}', value)
                    engine.step(10)

                    self.assertTrue(memory.read(f'{record}.EnableIn'))
                    self.assertTrue(memory.read(f'{record}.EnableOut'))
                    self.assertEqual(memory.read(f'{record}.{output}'), expected)
                    key, parts, _ = memory.resolve(record)
                    history_kind = 'ST-DIGITAL' if fixture == 'DigitalLab.L5X' else 'ST-ACCUMULATE'
                    history_key = (history_kind, key, tuple(parts))
                    history = engine.last_timer[history_key].copy()

                    memory.write(f'{record}.{request}', True)
                    memory.write('FinishRequest', True)
                    before = memory.read(record).copy()
                    engine.step(10)

                    self.assertTrue(memory.read('Complete.X'))
                    self.assertEqual(memory.read(record), {**before, 'EnableIn': False, 'EnableOut': False})
                    self.assertEqual(engine.last_timer[history_key], history)

    def test_automatic_reset_retains_conversion_results_across_languages(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        memory.write('RawSignal', 42.75)
        engine.step(10)

        expected = {
            'LadderPacked': 0x123, 'LadderDecoded': 123, 'LadderTruncated': 42,
            'LadderSwapped': 0x7B000000, 'TextSwapped': 0x7B000000,
        }
        for name, value in expected.items():
            self.assertEqual(memory.read(name), value, name)
        records = {name: memory.read(name).copy()
                   for name in ('PackDecimal', 'DecodeDecimal', 'TruncateSignal')}
        for name, value in zip(records, (0x123, 123, 42)):
            self.assertTrue(records[name]['EnableIn'], name)
            self.assertTrue(records[name]['EnableOut'], name)
            self.assertEqual(records[name]['Dest'], value, name)
        self.assertEqual(memory.read('PublishedDecimal'), 123)

        memory.write('DecimalInput', -1)
        memory.write('RawSignal', -5.5)
        memory.write('PublishedDecimal', 999)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        for name, value in (expected | records).items():
            self.assertEqual(memory.read(name), value, name)
        self.assertEqual(memory.read('PublishedDecimal'), 999)

    def test_automatic_reset_keeps_ladder_bit_moves_and_one_shot_state(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        memory.write('GateInput', True)
        engine.step(10)
        self.assertFalse(memory.read('OneShotCoil'))
        self.assertFalse(memory.read('RisePulse'))
        self.assertFalse(memory.read('FallPulse'))

        memory.write('GateInput', False)
        memory.write('ClockInput', True)
        engine.step(10)
        expected = {
            'LadderAnd': 3, 'LadderOr': 7, 'LadderXor': 4, 'LadderNot': -4,
            'PackedBits': 0x3A3, 'OneShotStorage': True,
            'RiseStorage': True, 'RisePulse': True, 'FallStorage': False, 'FallPulse': True,
        }
        self.assertTrue(memory.read('OneShotCoil'))
        for name, value in expected.items():
            self.assertEqual(memory.read(name), value, name)

        memory.write('BitMask', 12)
        memory.write('ClockInput', False)
        memory.write('GateInput', True)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('OneShotCoil'))
        for name, value in expected.items():
            self.assertEqual(memory.read(name), value, name)

    def test_automatic_reset_preserves_ladder_and_st_array_operations(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        expected = {
            'LadderArray': [20, 30, 3, 99], 'LadderSnapshot': [20, 30, 3, 99],
            'TextArray': [20, 30, 0, 99], 'TextSnapshot': [20, 30, 0, 99],
            'LadderArraySize': 4, 'TextArraySize': 4,
        }
        for name, value in expected.items():
            self.assertEqual(memory.read(name), value, name)

        memory.write('ArraySource[1]', 777)
        memory.write('BitMask', 12)
        memory.write('TransferLength', -1)
        memory.write('LadderArraySize', 14)
        memory.write('TextArraySize', 24)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        for name, value in (expected | {'LadderArraySize': 14, 'TextArraySize': 24}).items():
            self.assertEqual(memory.read(name), value, name)

    def test_automatic_reset_holds_string_edits_and_conversions_across_languages(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)

        expected = {'LabelDigits': '42', 'LadderLabel': 'Part42',
                    'TextLabelDigits': '42', 'TextUpperLabel': 'PART42'}
        records = {name: deepcopy(memory.read(name)) for name in expected}
        for name, value in expected.items():
            self.assertEqual(memory.string(name), value, name)
        self.assertEqual(memory.read('ParsedLabelNumber'), 42)
        self.assertTrue(memory.read('LabelReady'))

        memory.write('LabelNumber', 19)
        memory.write('LabelStart', 0)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('LabelReady'))
        self.assertEqual(memory.read('ParsedLabelNumber'), 42)
        for name, record in records.items():
            self.assertEqual(memory.read(name), record, name)

    def test_automatic_reset_keeps_ladder_math_results_without_evaluating_inputs(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)

        expected = {'MathRoot': 10.0, 'MathLog': 2.0, 'MathPower': 100.0,
                    'MathNegated': -10.0, 'MathAbsolute': 10.0, 'MathRemainder': 2}
        for name, value in expected.items():
            self.assertEqual(memory.read(name), value, name)
        self.assertTrue(memory.read('MathReady'))

        memory.write('MathInput', 0.0)
        with self.assertRaisesRegex(ModelError, 'LOG outside the finite REAL math profile'):
            engine.step(10)
        self.assertTrue(memory.read('MathReady'))
        for name, value in expected.items():
            self.assertEqual(memory.read(name), value, name)

        memory.write('LabelNumber', 19)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('MathReady'))
        for name, value in expected.items():
            self.assertEqual(memory.read(name), value, name)

    def test_automatic_reset_preserves_queue_shift_and_sequencer_control(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        memory.write('AdvanceData', True)
        engine.step(10)

        expected = {
            'BatchQueue': [42, 0, 0], 'BatchStack': [42, 0, 0],
            'LearnedSequence': [0, 42, 0, 0], 'SequenceValue': 20,
            'QueueValue': -1, 'StackValue': -1,
            'ShiftLeftData': [3], 'ShiftRightData': [129],
        }
        for name, value in expected.items():
            self.assertEqual(memory.read(name), value, name)
        self.assertTrue(memory.read('SequenceMatch'))
        controls = {}
        for name in ('QueueControl', 'StackControl', 'SequenceControl', 'LearnControl',
                     'ShiftLeftControl', 'ShiftRightControl'):
            controls[name] = memory.read(name).copy()
            self.assertTrue(controls[name]['EN'], name)
            self.assertEqual(controls[name]['POS'], 8 if name.startswith('Shift') else 1, name)

        memory.write('AdvanceData', False)
        memory.write('UnloadData', True)
        memory.write('LabelNumber', 99)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('SequenceMatch'))
        for name, value in (expected | controls).items():
            self.assertEqual(memory.read(name), value, name)

    def test_automatic_reset_retains_file_results_and_partial_progress(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)

        expected = {
            'FileMean': 20.0, 'FileDeviation': 10.0, 'FileMapped': [20, 40, 0, 0],
            'LadderSorted': [1, 2, 3, 4], 'TextSorted': [1, 2, 3, 4],
            'DiagnosticReference': [10, 88], 'CompareOffsets': [1, 3], 'DiagnosticOffsets': [1, 3],
        }
        for name, value in expected.items():
            self.assertEqual(memory.read(name), value, name)
        self.assertEqual(memory.read('MapControl.POS'), 1)
        self.assertTrue(memory.read('MapControl.EN'))
        self.assertFalse(memory.read('MapControl.DN'))
        self.assertEqual(memory.read('FindControl.POS'), 1)
        self.assertTrue(memory.read('FindControl.FD'))
        self.assertTrue(memory.read('FileMatch'))
        names = ('MeanControl', 'DeviationControl', 'MapControl', 'FindControl', 'LadderSortControl',
                 'TextSortControl', 'CompareControl', 'CompareResult', 'DiagnosticControl', 'DiagnosticResult')
        controls = {name: memory.read(name).copy() for name in names}

        memory.write('FileFactor', 9)
        memory.write('ArraySource[0]', 5)
        memory.write('TextSorted[0]', 99)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('FileMatch'))
        expected['TextSorted'] = [99, 2, 3, 4]
        for name, value in (expected | controls).items():
            self.assertEqual(memory.read(name), value, name)

    def test_automatic_reset_skips_system_value_reads_and_writes_in_ladder_and_st(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        self.assertEqual(memory.read('LadderWatchdogReadback'), 125000)
        self.assertEqual(memory.read('TextWatchdogReadback'), 250000)
        task = engine.scheduler_description()['tasks'][0]
        self.assertEqual(task['watchdog_override_us'], 250000)

        memory.write('LadderWatchdogCommand', 400000)
        memory.write('TextWatchdogCommand', -1)
        memory.write('LadderWatchdogReadback', 17)
        memory.write('TextWatchdogReadback', 23)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('LadderWatchdogReadback'), 17)
        self.assertEqual(memory.read('TextWatchdogReadback'), 23)
        task = engine.scheduler_description()['tasks'][0]
        self.assertEqual(task['watchdog_override_us'], 250000)

    def test_automatic_reset_holds_wired_device_output_and_feedback_history(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        record = memory.read('DeviceBlock').copy()
        self.assertTrue(record['EnableOut'])
        self.assertTrue(record['Out'])
        self.assertTrue(memory.read('PublishedDeviceOut'))
        key, parts, _ = memory.resolve('DeviceBlock')
        history_key = ('ST-DISCRETE-DEVICE', key, tuple(parts))
        before = engine.last_timer[history_key].copy()

        memory.write('RequestDeviceOn', False)
        memory.write('PublishedDeviceOut', False)
        memory.write('FinishRequest', True)
        engine.step(500)

        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('DeviceBlock'), {**record, 'EnableIn': False, 'EnableOut': False})
        self.assertFalse(memory.read('PublishedDeviceOut'))
        self.assertEqual(engine.last_timer[history_key], before)

    def test_automatic_reset_holds_discrete_and_pulse_models_in_st_and_fbd(self):
        cases = (
            ('D2SD', 'DiscreteDeviceLab', 'ST-DISCRETE-DEVICE',
             {'ProgProgReq': True, 'ProgCommand': True}, 'Out', {'ProgCommand': False}),
            ('D3SD', 'ThreeStateDeviceLab', 'ST-DISCRETE-DEVICE',
             {'ProgProgReq': True, 'Prog1Command': True}, 'Out1', {'Prog1Command': False}),
            ('SRTP', 'SplitRangeLab', 'ST-SRTP',
             {'In': 75.0, 'CycleTime': 1.0, 'MaxHeatTime': 1.0}, 'HeatOut', {'CycleTime': 0.0}),
            ('POSP', 'PositionProportionalLab', 'ST-POSP',
             {'SP': 50.0, 'CycleTime': 1.0, 'OpenRate': 100.0, 'MaxOnTime': 1.0}, 'OpenOut', {'OpenedFB': True}),
        )
        for instruction, fixture, history_kind, initial, output, changes in cases:
            for language in ('ST', 'FBD'):
                with self.subTest(instruction=instruction, language=language):
                    def configure(controller, _):
                        sample = ET.parse(SAMPLE.with_name(fixture + '.L5X'))
                        tag = deepcopy(sample.find(".//Tag[@Name='GraphState']"))
                        tag.set('Name', 'TestDevice')
                        controller.find('Tags').append(tag)
                        if language == 'ST':
                            body = controller.find(".//Routine[@Name='UpdateText']/STContent")
                            ET.SubElement(body, 'Line', Number='10').text = f'{instruction}(TestDevice);'
                        else:
                            sheet = controller.find(".//Routine[@Name='UpdateBlock']//Sheet[@Number='8']")
                            ET.SubElement(sheet, 'Block', ID='83', Type=instruction, Operand='TestDevice')

                    engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
                    memory = engine.memory
                    for name, value in initial.items():
                        memory.write(f'TestDevice.{name}', value)
                    engine.step(10)
                    engine.step(1000)
                    self.assertTrue(memory.read('TestDevice.EnableOut'))
                    self.assertTrue(memory.read(f'TestDevice.{output}'))
                    key, parts, _ = memory.resolve('TestDevice')
                    history_key = (history_kind, key, tuple(parts))
                    history = engine.last_timer[history_key].copy()

                    for name, value in changes.items():
                        memory.write(f'TestDevice.{name}', value)
                    record = memory.read('TestDevice').copy()
                    memory.write('FinishRequest', True)
                    engine.step(1000)

                    self.assertTrue(memory.read('Complete.X'))
                    self.assertEqual(memory.read('TestDevice'), {**record, 'EnableIn': False, 'EnableOut': False})
                    self.assertEqual(engine.last_timer[history_key], history)

    def test_automatic_reset_holds_wired_regulator_output_and_integral(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        engine.step(10)
        record = memory.read('SignalRegulator').copy()
        self.assertTrue(record['EnableIn'])
        self.assertTrue(record['EnableOut'])
        self.assertEqual(record['Out'], 9.0)
        self.assertEqual(memory.read('PublishedRegulator'), 9.0)
        key, parts, _ = memory.resolve('SignalRegulator')
        history_key = ('ST-PI', key, tuple(parts))
        history = engine.last_timer[history_key].copy()
        self.assertEqual(history['integral'], 1.0)

        memory.write('RegulatorInput', 50.0)
        memory.write('PublishedRegulator', 99.0)
        memory.write('FinishRequest', True)
        engine.step(500)

        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('SignalRegulator'), {**record, 'EnableIn': False, 'EnableOut': False})
        self.assertEqual(memory.read('PublishedRegulator'), 99.0)
        self.assertEqual(engine.last_timer[history_key], history)

    def test_automatic_reset_holds_process_control_models_in_st_and_fbd(self):
        cases = (
            ('PI', 'RegulatorLab', 'Initialize', 'InitialValue', 'Out'),
            ('SOC', 'SecondOrderControllerLab', 'Initialize', 'InitialValue', 'Out'),
            ('PIDE', 'EnhancedPIDLab', 'CVInitReq', 'CVInitValue', 'CV'),
            ('IMC', 'InternalModelControlLab', 'CVInitReq', 'CVInitValue', 'CV'),
            ('CC', 'CoordinatedControlLab', 'CV1InitReq', 'CV1InitValue', 'CV1'),
            ('MMC', 'MultivariableControlLab', 'CV1InitReq', 'CV1InitValue', 'CV1'),
        )
        for instruction, fixture, initialize, initial_value, output in cases:
            for language in ('ST', 'FBD'):
                with self.subTest(instruction=instruction, language=language):
                    def configure(controller, _):
                        sample = ET.parse(SAMPLE.with_name(fixture + '.L5X'))
                        tag = deepcopy(sample.find(".//Tag[@Name='GraphState']"))
                        tag.set('Name', 'TestRegulator')
                        controller.find('Tags').append(tag)
                        if language == 'ST':
                            body = controller.find(".//Routine[@Name='UpdateText']/STContent")
                            ET.SubElement(body, 'Line', Number='10').text = f'{instruction}(TestRegulator);'
                        else:
                            sheet = controller.find(".//Routine[@Name='UpdateBlock']//Sheet[@Number='9']")
                            ET.SubElement(sheet, 'Block', ID='93', Type=instruction, Operand='TestRegulator')

                    engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
                    memory = engine.memory
                    memory.write(f'TestRegulator.{initialize}', True)
                    memory.write(f'TestRegulator.{initial_value}', 25.0)
                    engine.step(10)
                    self.assertTrue(memory.read('TestRegulator.EnableIn'))
                    self.assertTrue(memory.read('TestRegulator.EnableOut'))
                    self.assertAlmostEqual(memory.read(f'TestRegulator.{output}'), 25.0)
                    key, parts, _ = memory.resolve('TestRegulator')
                    history_key = (f'ST-{instruction}', key, tuple(parts))
                    history = deepcopy(engine.last_timer[history_key])

                    memory.write(f'TestRegulator.{initial_value}', 75.0)
                    record = memory.read('TestRegulator').copy()
                    memory.write('FinishRequest', True)
                    engine.step(500)

                    self.assertTrue(memory.read('Complete.X'))
                    self.assertEqual(memory.read('TestRegulator'), {**record, 'EnableIn': False, 'EnableOut': False})
                    self.assertEqual(engine.last_timer[history_key], history)

    def test_automatic_reset_holds_array_backed_profile_in_st_and_fbd(self):
        def use_text(controller, _):
            diagram = controller.find(".//Routine[@Name='UpdateBlock']/FBDContent")
            diagram.remove(diagram.find("Sheet[@Number='10']"))
            body = controller.find(".//Routine[@Name='UpdateText']/STContent")
            ET.SubElement(body, 'Line', Number='10').text = (
                'RMPS(ProfileState,ProfileRamps,ProfileTargets,ProfileSoaks);')
            ET.SubElement(body, 'Line', Number='11').text = 'PublishedProfile := ProfileState.Out;'

        for language, configure in (('ST', use_text), ('FBD', None)):
            with self.subTest(language=language):
                engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
                memory = engine.memory
                engine.step(10)
                engine.step(10)
                record = memory.read('ProfileState').copy()
                self.assertTrue(record['EnableIn'])
                self.assertTrue(record['EnableOut'])
                self.assertTrue(record['Auto'])
                self.assertEqual(record['CurrentSeg'], 0)
                self.assertEqual(record['SoakTimeLeft'], 0.125)
                self.assertEqual(record['Out'], 10.0)
                self.assertEqual(memory.read('PublishedProfile'), 10.0)
                key, parts, _ = memory.resolve('ProfileState')
                history_key = ('ST-RMPS', key, tuple(parts))
                history = engine.last_timer[history_key].copy()

                # A normal scan would flag the negative ramp and rewrite the output link.
                memory.write('ProfileRamps[0]', -1.0)
                memory.write('PublishedProfile', 99.0)
                memory.write('FinishRequest', True)
                engine.step(500)

                self.assertTrue(memory.read('Complete.X'))
                self.assertEqual(memory.read('ProfileState'), {**record, 'EnableIn': False, 'EnableOut': False})
                self.assertEqual(memory.read('ProfileRamps'), [-1.0, 60000.0])
                self.assertEqual(memory.read('PublishedProfile'), 99.0)
                self.assertEqual(engine.last_timer[history_key], history)

    def test_automatic_reset_runs_v35_curve_with_live_table_without_replaying_wires(self):
        def use_text(controller, chart):
            diagram = controller.find(".//Routine[@Name='UpdateBlock']/FBDContent")
            diagram.remove(diagram.find("Sheet[@Number='11']"))
            routine = chart.find(".//Action[@Operand='WorkAction']/Body/STContent")
            for number, text in enumerate(('ExitCurve.In := CurveInput;',
                                           'FGEN(ExitCurve,CurveX,CurveY);',
                                           'PublishedCurve := ExitCurve.Out;'), 1):
                ET.SubElement(routine, 'Line', Number=str(number)).text = text

        for language, configure in (('ST', use_text), ('FBD', None)):
            with self.subTest(language=language):
                engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
                memory = engine.memory
                self.assertFalse(memory.read('ExitCurve.EnableIn'))
                self.assertFalse(memory.read('ExitCurve.EnableOut'))
                self.assertEqual(memory.read('ExitCurve.Out'), 77.0)
                engine.step(10)
                self.assertTrue(memory.read('ExitCurve.EnableOut'))
                self.assertEqual(memory.read('ExitCurve.Out'), 50.0)
                self.assertEqual(memory.read('PublishedCurve'), 50.0)
                memory.write('CurveInput', 10.0)
                memory.write('CurveEnabled', False)
                memory.write('ExitCurve.EnableIn', False)
                memory.write('FinishRequest', True)
                key, parts, _ = memory.resolve('CurveY[1]')
                memory.store(key, parts, None)
                before = memory.read('ExitCurve').copy()

                with self.assertRaisesRegex(ModelError, 'active array value is unknown'):
                    engine.step(10)
                self.assertTrue(memory.read('Work.X'))
                self.assertEqual(memory.read('ExitCurve'), before)
                self.assertEqual(memory.read('PublishedCurve'), 50.0)

                memory.write('CurveY[1]', 300.0)
                engine.step(10)
                self.assertTrue(memory.read('Complete.X'))
                self.assertEqual(memory.read('ExitCurve'), {
                    **before, 'EnableIn': True, 'EnableOut': True, 'Out': 150.0,
                })
                self.assertEqual(memory.read('PublishedCurve'), 50.0)

    def test_automatic_reset_clears_only_ladder_pid_enable(self):
        engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        self.assertFalse(memory.read('LadderRegulator.EN'))
        engine.step(10)
        record = deepcopy(memory.read('LadderRegulator'))
        output = memory.read('PIDOutput')
        self.assertTrue(memory.read('LadderRegulator.EN'))
        self.assertTrue(memory.read('LadderRegulator.INI'))
        self.assertEqual(output, 45.0)
        key, parts, _ = memory.resolve('LadderRegulator')
        history_key = ('RLL-PID', key, tuple(parts))
        history = deepcopy(engine.last_timer[history_key])

        key, parts, _ = memory.resolve('PIDInput')
        memory.store(key, parts, None)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('LadderRegulator.EN'))
        self.assertEqual(memory.read('LadderRegulator'), {**record, 'CTL': record['CTL'] & 0x7fffffff})
        self.assertEqual(memory.read('PIDOutput'), output)
        self.assertEqual(engine.last_timer[history_key], history)

    def test_automatic_reset_skips_event_and_interrupt_instructions_in_st_and_ladder(self):
        def use_text(controller, _):
            ladder = controller.find(".//Routine[@Name='UpdateLadder']/RLLContent")
            ladder.remove(ladder.find("Rung[@Number='35']"))
            text = controller.find(".//Routine[@Name='UpdateText']/STContent")
            ET.SubElement(text, 'Line', Number='10').text = (
                'IF RunActionEvent THEN UID(); EVENT(ActionEventTask); UIE(); END_IF;')

        for language, configure in (('ST', use_text), ('RLL', None)):
            with self.subTest(language=language):
                engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
                memory = engine.memory
                memory.write('RunActionEvent', True)
                engine.step(10)
                self.assertEqual(memory.read('ActionEvents'), 1)
                memory.write('FinishRequest', True)
                engine.step(10)
                self.assertTrue(memory.read('Complete.X'))
                self.assertEqual(memory.read('ActionEvents'), 1)
                event = next(task for task in engine.scheduler_description()['tasks']
                             if task['name'] == 'ActionEventTask')
                self.assertEqual(event['executions'], 1)

    def test_automatic_reset_skips_new_io_work_and_allows_pending_message_to_finish(self):
        for already_queued in (False, True):
            with self.subTest(already_queued=already_queued):
                engine = self.checked(sample=MIXED_POSTSCAN_SAMPLE)
                memory = engine.memory
                configure_module_connection(engine, {
                    'project_generation': 1, 'module': 'ActionOutput', 'state': 'running',
                })
                memory.write('RunActionTransfer', already_queued)
                engine.step(10)
                self.assertEqual(memory.read('TransferMessage.EW'), already_queued)
                self.assertEqual(memory.read('TransferReply'), 0)
                capture = deepcopy(engine.immediate_outputs)
                if already_queued:
                    self.assertEqual(capture['local:2:o']['value'], 17)
                    self.assertEqual(capture['local:2:o']['sequence'], 1)
                else:
                    self.assertEqual(capture, {})

                memory.write('RunActionTransfer', True)
                memory.write('Local:2:O', 99)
                memory.write('FinishRequest', True)
                engine.step(10)
                self.assertTrue(memory.read('Complete.X'))
                self.assertEqual(memory.read('TransferMessage.ST'), already_queued)
                self.assertEqual(memory.read('TransferReply'), 0)
                self.assertEqual(engine.immediate_outputs, capture)
                self.assertEqual(memory.read('Local:2:O'), 99)
                engine.step(10)

                self.assertEqual(memory.read('TransferMessage.DN'), already_queued)
                self.assertFalse(memory.read('TransferMessage.ER'))
                self.assertEqual(memory.read('TransferReply'), 17 if already_queued else 0)
                self.assertEqual(engine._messages, {})
                self.assertEqual(engine.immediate_outputs, capture)

    def test_automatic_reset_preserves_ladder_alarm_state_and_operator_requests(self):
        def use_aoi(controller, _):
            fixture = ET.parse(SAMPLE.with_name('AOIAlarmLab.L5X')).find('Controller')
            controller.insert(1, deepcopy(fixture.find('AddOnInstructionDefinitions')))
            tags = controller.find('Tags')
            for name in ('Monitor', 'AckAll'):
                tags.append(deepcopy(fixture.find(f"Tags/Tag[@Name='{name}']")))
            ladder = controller.find(".//Routine[@Name='UpdateLadder']/RLLContent")
            ladder.remove(ladder.find("Rung[@Number='38']"))
            ladder.find("Rung[@Number='37']/Text").text = (
                'LabAlarmMonitor(Monitor,ActionDigitalAlarm,ActionAnalogAlarm,AlarmDemand,AlarmPressure,AckAll);')

        cases = (
            ('ActionDigitalAlarm', 'ALMD', 'InAlarmUnack', 'OperAck'),
            ('ActionAnalogAlarm', 'ALMA', 'HInAlarmUnack', 'OperAckAll'),
        )
        for configure in (None, use_aoi):
            with self.subTest(add_on=configure is not None):
                engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
                memory = engine.memory
                engine.step(10)
                records, histories = {}, {}
                for name, instruction, alarm, request in cases:
                    self.assertTrue(memory.read(f'{name}.EnableIn'))
                    self.assertTrue(memory.read(f'{name}.EnableOut'))
                    self.assertTrue(memory.read(f'{name}.{alarm}'))
                    memory.write(f'{name}.{request}', True)
                    records[name] = deepcopy(memory.read(name))
                    key, _, _ = memory.resolve(name)
                    histories[instruction, key] = deepcopy(engine.last_timer[instruction, key])

                memory.write('AlarmDemand', False)
                memory.write('AlarmPressure', 50.0)
                memory.write('FinishRequest', True)
                engine.step(10)

                self.assertTrue(memory.read('Complete.X'))
                for name, record in records.items():
                    self.assertEqual(memory.read(name), {**record, 'EnableIn': False, 'EnableOut': False})
                for identity, history in histories.items():
                    self.assertEqual(engine.last_timer[identity], history)

    def test_automatic_reset_holds_process_alarm_and_rate_history_in_st_and_fbd(self):
        def use_text(controller, _):
            diagram = controller.find(".//Routine[@Name='UpdateBlock']/FBDContent")
            diagram.remove(diagram.find("Sheet[@Number='12']"))
            body = controller.find(".//Routine[@Name='UpdateText']/STContent")
            ET.SubElement(body, 'Line', Number='10').text = (
                'ProcessAlarm.In := AlarmPressure; ALM(ProcessAlarm); PublishedAlarmHigh := ProcessAlarm.HAlarm;')

        for language, configure in (('ST', use_text), ('FBD', None)):
            with self.subTest(language=language):
                engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
                memory = engine.memory
                engine.step(10)
                memory.write('AlarmPressure', 89.0)
                engine.step(125)
                record = memory.read('ProcessAlarm').copy()
                self.assertTrue(record['EnableIn'])
                self.assertTrue(record['EnableOut'])
                self.assertTrue(record['HAlarm'])
                self.assertEqual(record['ROC'], 32.0)
                self.assertTrue(memory.read('PublishedAlarmHigh'))
                key, parts, _ = memory.resolve('ProcessAlarm')
                binding = ('ST-ALM', key, tuple(parts))
                history = deepcopy(engine.last_timer[binding])

                memory.write('AlarmPressure', 50.0)
                memory.write('PublishedAlarmHigh', False)
                memory.write('FinishRequest', True)
                engine.step(125)

                self.assertTrue(memory.read('Complete.X'))
                self.assertEqual(memory.read('ProcessAlarm'), {**record, 'EnableIn': False, 'EnableOut': False})
                self.assertEqual(engine.last_timer[binding], history)
                self.assertFalse(memory.read('PublishedAlarmHigh'))

    def test_automatic_reset_skips_structured_text_file_fill(self):
        def add_fill(controller, _):
            body = controller.find(".//Routine[@Name='UpdateText']/STContent")
            ET.SubElement(body, 'Line', Number='10').text = 'FLL(BitMask,TextSnapshot[0],4);'

        engine = self.checked(add_fill, sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        self.assertEqual(memory.read('TextSnapshot'), [3, 3, 3, 3])
        memory.write('BitMask', 9)
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('TextSnapshot'), [3, 3, 3, 3])

    def test_automatic_reset_postscans_ladder_for_target_once_without_iterating(self):
        def add_cleanup(controller, _):
            fixture = ET.parse(SAMPLE.with_name('SFCAOIPostscanLab.L5X')).find('Controller')
            controller.insert(1, deepcopy(fixture.find('AddOnInstructionDefinitions')))
            tags = controller.find('Tags')
            for name in ('Batch', 'Cleanups', 'Published'):
                tags.append(deepcopy(fixture.find(f"Tags/Tag[@Name='{name}']")))
            body = controller.find(".//Routine[@Name='ActionLoop']/RLLContent")
            body.find("Rung[@Number='0']/Text").text = (
                'LabBatchState(Batch,ActionLoopIndex,Published,Cleanups)'
                'ADD(ActionLoopVisits,1,ActionLoopVisits)OTE(ActionLoopActive);')

        engine = self.checked(add_cleanup, sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        self.assertEqual(memory.read('ActionLoopVisits'), 2)
        self.assertEqual(memory.read('ActionLoopIndex'), 1)
        self.assertEqual(memory.read('Published'), 1)
        self.assertTrue(memory.read('ActionLoopActive'))
        self.assertEqual(memory.read('Cleanups'), 0)

        memory.write('ActionLoopIndex', 42)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('ActionLoopActive'))
        self.assertEqual(memory.read('ActionLoopVisits'), 2)
        self.assertEqual(memory.read('ActionLoopIndex'), 42)
        self.assertEqual(memory.read('Published'), 1)
        self.assertEqual(memory.read('Cleanups'), 1)
        self.assertTrue(memory.read('Batch.SawReset'))

    def test_automatic_reset_skips_data_transition_and_nonfinite_predicates(self):
        def add_checks(controller, _):
            ladder = controller.find(".//Routine[@Name='UpdateLadder']/RLLContent")
            for number, text in enumerate(('ISNAN(CurveInput)OTE(LabelReady);',
                                           'ISINF(RegulatorInput)OTE(MathReady);'), 41):
                ET.SubElement(ET.SubElement(ladder, 'Rung', Number=str(number), Type='N'), 'Text').text = text

        engine = self.checked(add_checks, sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        memory.write('ActionReference', 99)
        memory.write('BitMask', 9)
        for name in ('CurveInput', 'RegulatorInput'):
            key, parts, _ = memory.resolve(name)
            memory.store(key, parts, None)
        memory.write('FinishRequest', True)
        engine.step(10)

        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('LabelReady'))
        self.assertFalse(memory.read('MathReady'))
        self.assertEqual(memory.read('ActionReference'), 99)

    def test_automatic_reset_clears_outputs_inside_jumped_and_mcr_rungs(self):
        def add_control_flow(controller, _):
            body = controller.find(".//Routine[@Name='ActionLoop']/RLLContent")
            for number, text in enumerate(('XIC(AlarmDemand)JMP(AfterIndicators);',
                                           'XIC(AlarmDemand)MCR();',
                                           'OTE(LabelReady);',
                                           'MCR();',
                                           'LBL(AfterIndicators)NOP();'), 2):
                ET.SubElement(ET.SubElement(body, 'Rung', Number=str(number), Type='N'), 'Text').text = text

        engine = self.checked(add_control_flow, sample=MIXED_POSTSCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        memory.write('LabelReady', True)
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('LabelReady'))

    def test_automatic_reset_restarts_a_called_chart_without_parameter_transfers(self):
        for restart, child_stopped in product(('InitialStep', 'MostRecent'), (False, True)):
            with self.subTest(restart=restart, child_stopped=child_stopped):
                def configure(controller, _):
                    controller.set('SFCRestartPosition', restart)

                engine = self.checked(configure, sample=NESTED_RESET_SAMPLE)
                memory = engine.memory
                memory.write('StartRequest', True)
                engine.step(10)
                engine.step(10)
                self.assertTrue(memory.read('ChildCommand'))
                self.assertEqual(memory.read('PublishedTotal'), 3)
                if child_stopped:
                    memory.write('FinishChild', True)
                    engine.step(10)
                    self.assertTrue(memory.read('ChildDone.X'))

                memory.write('StartRequest', False)
                memory.write('LeaveParent', True)
                memory.write('NextAmount', 9)
                memory.write('PublishedTotal', 50)
                engine.step(10)
                self.assertTrue(memory.read('ParentIdle.X'))
                self.assertTrue(memory.read('ChildWork.X'))
                self.assertFalse(memory.read('ChildDone.X'))
                self.assertFalse(memory.read('ChildCommand'))
                self.assertFalse(memory.read('CountBatch.Q'))
                self.assertEqual(memory.read('ChildWork.T'), 0)
                self.assertEqual(memory.read('ChildAmount'), 3)
                self.assertEqual(memory.read('RetainedTotal'), 3)
                self.assertEqual(memory.read('PublishedTotal'), 50)
                self.assertFalse(any(event.get('detail') == 'SBR/RET' for event in engine.trace))

                memory.write('FinishChild', False)
                memory.write('LeaveParent', False)
                memory.write('StartRequest', True)
                engine.step(10)
                engine.step(10)
                self.assertTrue(memory.read('ChildCommand'))
                self.assertEqual(memory.read('PublishedTotal'), 12)

    def test_nested_automatic_reset_cleans_up_a_stored_action(self):
        def configure(controller, _):
            controller.find(".//Routine[@Name='BatchChart']//Action").set('Qualifier', 'S')

        engine = self.checked(configure, sample=NESTED_RESET_SAMPLE)
        memory = engine.memory
        memory.write('StartRequest', True)
        engine.step(10)
        engine.step(10)
        memory.write('FinishChild', True)
        engine.step(10)
        self.assertTrue(memory.read('ChildDone.X'))
        self.assertTrue(memory.read('ChildCommand'))
        memory.write('LeaveParent', True)
        engine.step(10)
        self.assertFalse(memory.read('ChildDone.X'))
        self.assertFalse(memory.read('ChildCommand'))
        self.assertFalse(memory.read('CountBatch.A'))
        self.assertEqual(engine.sequential_charts.positions['MainProgram/BatchChart'].stored, ())

    def test_nested_chart_with_most_recent_retains_stop_on_run_entry(self):
        engine = self.checked(sample=NESTED_RESET_SAMPLE)
        memory = engine.memory
        memory.write('StartRequest', True)
        engine.step(10)
        engine.step(10)
        memory.write('FinishChild', True)
        engine.step(10)
        self.assertTrue(memory.read('ChildDone.X'))

        engine.enter_run()
        engine.step(10)
        self.assertTrue(memory.read('ParentWork.X'))
        self.assertTrue(memory.read('ChildDone.X'))
        self.assertEqual(memory.read('RetainedTotal'), 3)

        memory.write('StartRequest', False)
        memory.write('LeaveParent', True)
        engine.step(10)
        self.assertTrue(memory.read('ParentIdle.X'))
        self.assertTrue(memory.read('ChildWork.X'))
        self.assertFalse(memory.read('ChildDone.X'))

    def test_recursive_called_charts_are_blocked(self):
        def cycle(controller, _):
            program = controller.find('.//Program')
            program.set('MainRoutineName', 'Driver')
            routines = program.find('Routines')
            driver = ET.SubElement(routines, 'Routine', Name='Driver', Type='ST')
            ET.SubElement(ET.SubElement(driver, 'STContent'), 'Line', Number='0').text = 'JSR(ParentChart,0);'
            action = routines.find("Routine[@Name='BatchChart']//Action/Body/STContent")
            ET.SubElement(action, 'Line', Number='2').text = 'JSR(ParentChart,0);'
        blockers = self.engine(cycle, sample=NESTED_RESET_SAMPLE).blockers
        self.assertTrue(any('Recursive JSR/FOR cycle' in issue for issue in blockers), blockers)

    def test_automatic_reset_clears_time_limited_actions_at_expiry(self):
        for qualifier in ('L', 'SL'):
            with self.subTest(qualifier=qualifier):
                def timed(_, chart):
                    chart.find('.//Action').set('Qualifier', qualifier)
                engine = self.checked(timed, sample=AUTOMATIC_RESET_SAMPLE)
                engine.step(10)
                self.assertTrue(engine.memory.read('InlineCommand'))
                engine.step(10)
                self.assertTrue(engine.memory.read('Work.X'))
                self.assertFalse(engine.memory.read('InlineCommand'))
                self.assertFalse(engine.memory.read('LadderCommand'))
                self.assertEqual(engine.memory.read('RetainedScans'), 1)

    def test_automatic_reset_cleans_a_falling_pulse_on_its_next_invocation(self):
        def pulse(_, chart):
            chart.find('.//Action').set('Qualifier', 'P0')
        engine = self.checked(pulse, sample=AUTOMATIC_RESET_SAMPLE)
        engine.memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(engine.memory.read('Complete.X'))
        self.assertTrue(engine.memory.read('InlineCommand'))
        engine.step(10)
        self.assertFalse(engine.memory.read('InlineCommand'))
        self.assertFalse(engine.memory.read('LadderCommand'))
        self.assertEqual(engine.memory.read('RetainedScans'), 1)

    def test_automatic_reset_postscans_the_active_stored_action_on_r(self):
        def configure(controller, chart):
            controller.set('SFCLastScan', 'AutomaticReset')
            chart.find(".//Action[@ID='21']/Body/STContent/Line").text = 'StoredScans [:=] 12;'
        engine = self.checked(configure, sample=STORED_SAMPLE)
        engine.step(10)
        self.assertEqual(engine.memory.read('StoredScans'), 12)
        engine.memory.write('StartRequest', True)
        engine.step(10)
        engine.memory.write('ResetRequest', True)
        engine.step(10)
        self.assertEqual(engine.memory.read('StoredScans'), 12)
        engine.step(10)
        self.assertEqual(engine.memory.read('StoredScans'), 0)

    def test_automatic_sfr_cleans_active_actions_even_when_chart_stays_paused(self):
        def driver(controller, _):
            program = controller.find('.//Program')
            program.set('MainRoutineName', 'DriveReset')
            routine = ET.SubElement(program.find('Routines'), 'Routine', Name='DriveReset', Type='RLL')
            content = ET.SubElement(routine, 'RLLContent')
            for i, text in enumerate((
                'XIC(FinishRequest)SFP(AutomaticResetSequence,1);',
                'XIC(FinishRequest)SFR(AutomaticResetSequence,0);',
                'JSR(AutomaticResetSequence,0);',
            )):
                ET.SubElement(ET.SubElement(content, 'Rung', Number=str(i), Type='N'), 'Text').text = text
        engine = self.checked(driver, sample=AUTOMATIC_RESET_SAMPLE)
        engine.step(10)
        self.assertTrue(engine.memory.read('InlineCommand'))
        engine.memory.write('FinishRequest', True)
        engine.step(10)
        chart = engine.project.routines['mainprogram/automaticresetsequence']
        self.assertTrue(engine.sequential_charts.is_paused(chart))
        self.assertTrue(engine.memory.read('Work.X'))
        self.assertFalse(engine.memory.read('InlineCommand'))
        self.assertFalse(engine.memory.read('LadderCommand'))
        self.assertEqual(engine.memory.read('RetainedScans'), 1)

    def test_automatic_reset_skips_chart_control_calls_at_action_exit(self):
        for swap_languages in (False, True):
            with self.subTest(swap_languages=swap_languages):
                def configure(controller, _):
                    if swap_languages:
                        ladder = controller.find(".//Routine[@Name='UpdateLadder']//Rung[@Number='33']/Text")
                        ladder.text = 'XIC(ResetControlTarget)SFR(ControlTarget,0);'
                        text = controller.find(".//Routine[@Name='UpdateText']/STContent/Line[@Number='9']")
                        text.text = 'IF HoldControlTarget THEN SFP(ControlTarget,1); END_IF;'

                engine = self.checked(configure, sample=MIXED_POSTSCAN_SAMPLE)
                memory = engine.memory
                target = engine.project.routines['mainprogram/controltarget']
                memory.write('AdvanceControlTarget', True)
                engine.step(10)
                self.assertTrue(memory.read('ControlInspect.X'))

                memory.write('HoldControlTarget', True)
                memory.write('FinishControlTarget', True)
                engine.step(10)
                self.assertTrue(engine.sequential_charts.is_paused(target))
                self.assertTrue(memory.read('ControlInspect.X'))

                memory.write('HoldControlTarget', False)
                memory.write('ResetControlTarget', True)
                memory.write('AdvanceControlTarget', False)
                engine.step(10)
                self.assertTrue(engine.sequential_charts.is_paused(target))
                self.assertTrue(memory.read('ControlIdle.X'))

                memory.write('ResetControlTarget', False)
                memory.write('ResumeControlTarget', True)
                memory.write('AdvanceControlTarget', True)
                engine.step(10)
                self.assertFalse(engine.sequential_charts.is_paused(target))
                self.assertTrue(memory.read('ControlInspect.X'))

                memory.write('ResumeControlTarget', False)
                memory.write('HoldControlTarget', True)
                memory.write('ResetControlTarget', True)
                memory.write('FinishRequest', True)
                engine.step(10)
                self.assertTrue(memory.read('Complete.X'))
                self.assertFalse(engine.sequential_charts.is_paused(target))
                self.assertTrue(memory.read('ControlDone.X'))

    def test_programmatic_final_action_sees_step_ls_and_action_flags_once(self):
        for finish_immediately in (False, True):
            with self.subTest(finish_immediately=finish_immediately):
                engine = self.checked(sample=LAST_SCAN_SAMPLE)
                memory = engine.memory
                if not finish_immediately:
                    engine.step(10)
                    self.assertTrue(memory.read('CommandActive'))
                    self.assertTrue(memory.read('WorkAction.Q'))
                memory.write('FinishRequest', True)
                engine.step(10)
                self.assertTrue(memory.read('Complete.X'))
                self.assertTrue(memory.read('ObservedFinalFlags'))
                self.assertFalse(memory.read('CommandActive'))
                self.assertFalse(memory.read('Work.LS'))
                self.assertTrue(memory.read('WorkAction.A'))
                self.assertFalse(memory.read('WorkAction.Q'))
                self.assertEqual(memory.read('WorkAction.Count'), 1)
                engine.step(10)
                self.assertFalse(memory.read('WorkAction.A'))
                self.assertEqual(memory.read('LastScans'), 1)

    def test_programmatic_sfr_finalizes_started_actions_and_cancels_pending_delay(self):
        def add_stored_actions(controller, chart):
            tags = controller.find('Tags')
            template = tags.find("./Tag[@Name='WorkAction']")
            step = chart.find('Step')
            for identity, name, qualifier, code in (
                ('11', 'Latched', 'S', 'IF NOT Latched.Q THEN ContinuingScans := ContinuingScans + 1; END_IF;'),
                ('12', 'Pending', 'SD', 'LastScans := -100;'),
                ('13', 'Falling', 'P0', 'IF Work.LS THEN LastScans := LastScans + 10; END_IF;'),
            ):
                tag = deepcopy(template)
                tag.set('Name', name)
                tags.append(tag)
                action = ET.SubElement(step, 'Action', ID=identity, Operand=name, Qualifier=qualifier,
                                       IsBoolean='false')
                body = ET.SubElement(ET.SubElement(action, 'Body'), 'STContent')
                ET.SubElement(body, 'Line', Number='0').text = code

        engine = self.checked(add_stored_actions, sample=LAST_SCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        self.assertTrue(memory.read('Latched.Q'))
        self.assertFalse(memory.read('Pending.A'))
        memory.write('ResetToStop', True)
        # The pending delay would mature in this scan if the chart scanned it normally.
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertTrue(memory.read('ObservedFinalFlags'))
        self.assertFalse(memory.read('CommandActive'))
        self.assertFalse(memory.read('Work.LS'))
        self.assertEqual(memory.read('LastScans'), 11)
        self.assertEqual(memory.read('ContinuingScans'), 1)
        for name, count in (('WorkAction', 1), ('Latched', 1), ('Pending', 0), ('Falling', 1)):
            self.assertFalse(memory.read(name + '.A'))
            self.assertFalse(memory.read(name + '.Q'))
            self.assertEqual(memory.read(name + '.Count'), count)
        engine.step(10)
        self.assertEqual(memory.read('LastScans'), 11)
        self.assertEqual(memory.read('ContinuingScans'), 1)

    def test_programmatic_sfr_keeps_reset_and_pause_requested_by_final_action(self):
        def controls(controller, chart):
            body = chart.find('.//Action/Body/STContent')
            ET.SubElement(body, 'Line', Number='9').text = (
                'IF Work.LS THEN SFP(LastScanSequence,1); SFR(LastScanSequence,0); END_IF;'
            )
            driver = controller.find(".//Routine[@Name='DriveLastScan']/STContent/Line")
            driver.text = ('IF ResetToStop THEN SFR(LastScanSequence,Complete); ResetToStop := FALSE; END_IF;')
            step = controller.find(".//Structure[@DataType='SFC_STEP']")
            ET.SubElement(step, 'DataValueMember', Name='Reset', DataType='BOOL', Value='0')

        engine = self.checked(controls, sample=LAST_SCAN_SAMPLE)
        memory = engine.memory
        routine = engine.project.routines['mainprogram/lastscansequence']
        engine.step(10)
        memory.write('ResetToStop', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertTrue(memory.read('Work.Reset'))
        self.assertTrue(engine.sequential_charts.is_paused(routine))
        engine.step(10)
        self.assertFalse(memory.read('Complete.X'))
        self.assertTrue(memory.read('Work.X'))
        self.assertTrue(memory.read('Work.Reset'))
        self.assertFalse(memory.read('WorkAction.A'))
        self.assertEqual(memory.read('LastScans'), 1)

    def test_dont_scan_keeps_the_previous_nonstored_result(self):
        def dont_scan(controller, _):
            controller.set('SFCLastScan', 'DontScan')
        engine = self.checked(dont_scan, sample=LAST_SCAN_SAMPLE)
        engine.step(10)
        engine.memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(engine.memory.read('Complete.X'))
        self.assertTrue(engine.memory.read('CommandActive'))
        self.assertEqual(engine.memory.read('LastScans'), 0)

    def test_sfc_scan_active_distinguishes_continuing_scans_from_entry_and_exit(self):
        engine = self.checked(sample=LAST_SCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        self.assertTrue(memory.read('Work.FS'))
        self.assertFalse(memory.read('Work.SA'))
        self.assertEqual(memory.read('ContinuingScans'), 0)
        engine.step(10)
        self.assertFalse(memory.read('Work.FS'))
        self.assertTrue(memory.read('Work.SA'))
        self.assertEqual(memory.read('ContinuingScans'), 1)
        memory.write('ObservedLastSA', True)
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('ObservedLastSA'))
        self.assertFalse(memory.read('Work.SA'))
        self.assertFalse(memory.read('Work.LS'))
        self.assertEqual(memory.read('ContinuingScans'), 1)

    def test_dont_scan_falling_pulse_observes_last_scan_without_scan_active(self):
        def falling(controller, chart):
            controller.set('SFCLastScan', 'DontScan')
            chart.find('.//Action').set('Qualifier', 'P0')
        engine = self.checked(falling, sample=LAST_SCAN_SAMPLE)
        memory = engine.memory
        engine.step(10)
        engine.step(10)
        self.assertTrue(memory.read('Work.SA'))
        self.assertEqual(memory.read('LastScans'), 0)
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('LastScans'), 1)
        self.assertFalse(memory.read('ObservedLastSA'))
        self.assertFalse(memory.read('Work.LS'))

    def test_programmatic_time_limits_run_one_cleanup_at_expiry(self):
        for qualifier in ('L', 'SL'):
            with self.subTest(qualifier=qualifier):
                def limit(_, chart):
                    action = chart.find('.//Action')
                    action.set('Qualifier', qualifier)
                    action.find('Body/STContent/Line').text = 'IF NOT WorkAction.Q THEN'
                engine = self.checked(limit, sample=LAST_SCAN_SAMPLE)
                memory = engine.memory
                engine.step(10)
                self.assertTrue(memory.read('WorkAction.Q'))
                engine.step(10)
                self.assertTrue(memory.read('Work.X'))
                self.assertTrue(memory.read('ObservedFinalFlags'))
                self.assertEqual(memory.read('LastScans'), 1)
                self.assertFalse(memory.read('CommandActive'))
                self.assertEqual(memory.read('WorkAction.Count'), 1)
                engine.step(10)
                self.assertFalse(memory.read('WorkAction.A'))
                self.assertEqual(memory.read('LastScans'), 1)

    def test_programmatic_reset_action_finalizes_only_a_latched_action(self):
        def configure(controller, chart):
            controller.set('SFCLastScan', 'ProgrammaticReset')
            for record in controller.findall(".//Structure[@DataType='SFC_ACTION']"):
                ET.SubElement(record, 'DataValueMember', Name='Count', DataType='DINT', Value='0')
            body = chart.find(".//Action[@ID='21']/Body/STContent/Line")
            body.text = 'IF CountStored.Q THEN StoredScans := StoredScans + 1; ELSE StoredScans := -100; END_IF;'
        engine = self.checked(configure, sample=STORED_SAMPLE)
        engine.step(10)
        engine.memory.write('StartRequest', True)
        engine.step(10)
        engine.memory.write('ResetRequest', True)
        engine.step(10)
        engine.step(10)
        self.assertEqual(engine.memory.read('StoredScans'), -100)
        self.assertTrue(engine.memory.read('CountStored.A'))
        self.assertFalse(engine.memory.read('CountStored.Q'))
        self.assertEqual(engine.memory.read('CountStored.Count'), 1)
        engine.memory.write('StoredScans', 7)
        engine.step(10)
        self.assertFalse(engine.memory.read('CountStored.A'))
        self.assertEqual(engine.memory.read('StoredScans'), 7)

    def test_programmatic_parallel_join_runs_each_steps_final_action(self):
        def configure(controller, chart):
            controller.set('SFCLastScan', 'ProgrammaticReset')
            for step in controller.findall(".//Structure[@DataType='SFC_STEP']"):
                ET.SubElement(step, 'DataValueMember', Name='LS', DataType='BOOL', Value='0')
            for side in ('Left', 'Right'):
                step = chart.find(f"Step[@Operand='{side}Ready']")
                step.find('Action/Body/STContent/Line').text = (
                    f'IF {side}Ready.LS THEN {side}Passes := {side}Passes + 1; END_IF;')
        engine = self.checked(configure, sample=PARALLEL_SAMPLE)
        memory = engine.memory
        memory.write('StartRequest', True)
        memory.write('Release', True)
        for _ in range(6):
            engine.step(10)
        self.assertTrue(memory.read('AfterJoin.X'))
        self.assertEqual([memory.read('LeftPasses'), memory.read('RightPasses')], [1, 1])
        engine.step(10)
        self.assertEqual([memory.read('LeftPasses'), memory.read('RightPasses')], [1, 1])

    def test_programmatic_final_action_fault_rolls_back_chart_exit(self):
        def fault(_, chart):
            chart.find(".//Action/Body/STContent/Line[@Number='3']").text = 'LastScans := LastScans / Work.PRE;'
        for request in ('FinishRequest', 'ResetToStop'):
            with self.subTest(request=request):
                engine = self.checked(fault, sample=LAST_SCAN_SAMPLE)
                memory = engine.memory
                engine.step(10)
                engine.step(10)
                self.assertTrue(memory.read('Work.SA'))
                memory.write(request, True)
                memory.write('Work.PRE', 0)
                with self.assertRaisesRegex(ModelError, 'zero'):
                    engine.step(10)
                self.assertEqual(engine.scan_count, 2)
                self.assertTrue(memory.read('Work.X'))
                self.assertTrue(memory.read('WorkAction.Q'))
                self.assertFalse(memory.read('Work.LS'))
                self.assertTrue(memory.read('Work.SA'))
                self.assertFalse(memory.read('Complete.X'))
                self.assertEqual(memory.read('LastScans'), 0)
                memory.write('Work.PRE', 1)
                engine.step(10)
                self.assertTrue(memory.read('Complete.X'))
                self.assertEqual(memory.read('LastScans'), 1)
                self.assertFalse(memory.read('Work.SA'))

    def test_sfr_restarts_after_stop_and_clears_retained_action_state(self):
        engine = self.checked(sample=RESET_SAMPLE)
        memory = engine.memory
        engine.step(10)
        engine.step(10)
        self.assertTrue(memory.read('StoredSignal.Q'))
        self.assertEqual(memory.read('DelayedAction.T'), 10)
        memory.write('AdvanceRequest', True)
        engine.step(10)
        memory.write('AdvanceRequest', False)
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertTrue(memory.read('StoredSignal.Q'))
        memory.write('FinishRequest', False)
        memory.write('ResetInspection', True)
        engine.step(10)
        self.assertFalse(memory.read('Complete.X'))
        self.assertTrue(memory.read('Inspect.FS'))
        self.assertFalse(memory.read('StoredSignal.Q'))
        self.assertEqual(memory.read('DelayedAction.T'), 0)
        self.assertEqual(memory.read('DelayedAction.PRE'), 30)
        self.assertEqual(memory.read('TimingWindow.T'), 0)
        memory.write('ResetInspection', False)
        memory.write('ResetInitial', True)
        engine.step(10)
        self.assertTrue(memory.read('TimingWindow.FS'))
        self.assertFalse(memory.read('Inspect.X'))
        self.assertTrue(memory.read('StoredSignal.Q'))

    def test_sfr_changes_a_paused_chart_position_and_sfp_starts_the_new_step(self):
        engine = self.checked(sample=RESET_SAMPLE)
        memory = engine.memory
        chart = engine.project.routines['mainprogram/computedsequence']
        engine.step(10)
        memory.write('PauseRequest', True)
        memory.write('ResetInspection', True)
        engine.step(10)
        self.assertTrue(engine.sequential_charts.is_paused(chart))
        self.assertTrue(memory.read('Inspect.X'))
        self.assertTrue(memory.read('Inspect.Reset'))
        self.assertFalse(memory.read('Inspect.FS'))
        self.assertFalse(memory.read('StoredSignal.Q'))
        memory.write('PauseRequest', False)
        memory.write('ResetInspection', False)
        memory.write('ResumeRequest', True)
        engine.step(10)
        self.assertFalse(engine.sequential_charts.is_paused(chart))
        self.assertTrue(memory.read('Inspect.FS'))
        self.assertFalse(memory.read('Inspect.Reset'))
        self.assertEqual(memory.read('Inspect.T'), 0)

    def test_sfr_can_select_a_stop_and_clear_its_marker_at_resume(self):
        engine = self.checked(sample=RESET_SAMPLE)
        memory = engine.memory
        chart = engine.project.routines['mainprogram/computedsequence']
        engine.step(10)
        memory.write('PauseRequest', True)
        memory.write('ResetInspection', True)
        engine.step(10)
        self.assertTrue(memory.read('Inspect.Reset'))
        memory.write('ResetInspection', False)
        memory.write('ResetToStop', True)
        engine.step(10)
        self.assertEqual(engine.sequential_charts.active_steps(chart), ('2',))
        self.assertTrue(memory.read('Complete.X'))
        self.assertTrue(memory.read('Complete.Reset'))
        self.assertFalse(memory.read('Inspect.Reset'))
        self.assertFalse(memory.read('StoredSignal.Q'))
        memory.write('PauseRequest', False)
        memory.write('ResetToStop', False)
        engine.step(10)
        self.assertTrue(memory.read('Complete.Reset'))
        memory.write('ResumeRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('Complete.Reset'))
        memory.write('ResumeRequest', False)
        memory.write('ResetInitial', True)
        engine.step(10)
        self.assertTrue(memory.read('TimingWindow.FS'))
        self.assertFalse(memory.read('TimingWindow.Reset'))
        self.assertFalse(memory.read('Complete.X'))

    def test_sfr_stop_request_is_visible_when_the_called_chart_is_skipped(self):
        def contingent(controller, _):
            rung = controller.find(".//Routine[@Name='Control']/RLLContent/Rung[@Number='5']/Text")
            rung.text = 'XIO(PauseRequest)JSR(ComputedSequence,0);'
        engine = self.checked(contingent, sample=RESET_SAMPLE)
        memory = engine.memory
        engine.step(10)
        memory.write('PauseRequest', True)
        memory.write('ResetToStop', True)
        engine.step(10)
        self.assertTrue(memory.read('TimingWindow.X'))
        self.assertTrue(memory.read('Complete.Reset'))
        self.assertFalse(memory.read('Complete.X'))
        memory.write('PauseRequest', False)
        memory.write('ResetToStop', False)
        memory.write('ResumeRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('Complete.Reset'))

    def test_sfr_from_an_action_callee_is_consumed_on_the_next_chart_invocation(self):
        def edit(controller, chart):
            control = controller.find(".//Routine[@Name='Control']/RLLContent")
            control.remove(control.find("./Rung[@Number='3']"))
            action = chart.find(".//Action[@Operand='StoredSignal']")
            action.set('IsBoolean', 'false')
            body = ET.SubElement(ET.SubElement(action, 'Body'), 'STContent')
            ET.SubElement(body, 'Line', Number='0').text = 'JSR(ResetNamedStep,0);'

        engine = self.checked(edit, sample=RESET_SAMPLE)
        engine.memory.write('ResetInspection', True)
        engine.step(10)
        self.assertTrue(engine.memory.read('TimingWindow.X'))
        engine.memory.write('ResetInspection', False)
        engine.step(10)
        self.assertTrue(engine.memory.read('Inspect.FS'))
        self.assertFalse(engine.memory.read('StoredSignal.A'))

    def test_sfr_and_cleared_outputs_roll_back_if_a_later_rung_faults(self):
        def edit(controller, _):
            control = controller.find(".//Routine[@Name='Control']/RLLContent")
            rung = ET.SubElement(control, 'Rung', Number='6', Type='N')
            ET.SubElement(rung, 'Text').text = 'JSR(FailLater,0);'
            routines = controller.find('.//Routines')
            fail = ET.SubElement(routines, 'Routine', Name='FailLater', Type='ST')
            ET.SubElement(ET.SubElement(fail, 'STContent'), 'Line', Number='0').text = 'Scratch := 10 / StepExtraMs;'
            tags = controller.find('Tags')
            scratch = ET.SubElement(tags, 'Tag', Name='Scratch', TagType='Base', DataType='DINT')
            ET.SubElement(ET.SubElement(scratch, 'Data', Format='Decorated'), 'DataValue', DataType='DINT', Value='0')

        engine = self.checked(edit, sample=RESET_SAMPLE)
        engine.step(10)
        self.assertTrue(engine.memory.read('StoredSignal.Q'))
        engine.memory.write('ResetInspection', True)
        engine.memory.write('StepExtraMs', 0)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertTrue(engine.memory.read('TimingWindow.X'))
        self.assertTrue(engine.memory.read('StoredSignal.Q'))
        self.assertFalse(engine.memory.read('Inspect.X'))
        self.assertFalse(engine.memory.read('Inspect.Reset'))
        engine.memory.write('StepExtraMs', 10)
        engine.step(10)
        self.assertTrue(engine.memory.read('Inspect.X'))
        self.assertFalse(engine.memory.read('StoredSignal.Q'))

    def test_sfr_requires_a_chart_position_outside_simultaneous_paths(self):
        def invalid_step(controller, _):
            controller.find(".//Routine[@Name='ResetNamedStep']/STContent/Line").text = 'SFR(ComputedSequence,StoredSignal);'
        self.assertIn('backing tag of a step or Stop', ' '.join(self.engine(invalid_step, sample=RESET_SAMPLE).blockers))

        def parallel_step(controller, chart):
            main = controller.find('.//Program')
            target = main.get('MainRoutineName')
            main.set('MainRoutineName', 'ResetDriver')
            routine = ET.SubElement(main.find('Routines'), 'Routine', Name='ResetDriver', Type='RLL')
            rung = ET.SubElement(ET.SubElement(routine, 'RLLContent'), 'Rung', Number='0', Type='N')
            ET.SubElement(rung, 'Text').text = f'SFR({target},LeftDelay);'
        self.assertIn('outside simultaneous paths',
                      ' '.join(self.engine(parallel_step, sample=PARALLEL_SAMPLE).blockers))

        def parallel_stop(controller, _):
            rung = controller.find(".//Routine[@Name='MainRoutine']//Rung/Text")
            rung.text = 'SFR(NestedStops,InspectComplete);'
        self.assertIn('outside simultaneous paths',
                      ' '.join(self.engine(parallel_stop, sample=NESTED_STOPS_SAMPLE).blockers))

    def test_ladder_pauses_chart_and_st_resumes_with_elapsed_time(self):
        engine = self.checked(sample=PAUSE_SAMPLE)
        chart = engine.project.routines['mainprogram/computedsequence']
        engine.step(10)
        self.assertFalse(engine.sequential_charts.is_paused(chart))
        self.assertEqual(engine.memory.read('ChartPaused'), 0)
        self.assertEqual(engine.memory.read('ResumeInsideChart'), 0)
        engine.memory.write('PauseRequest', True)
        engine.step(10)
        # A false rung after PauseRequest drops must not resume the chart.
        engine.memory.write('PauseRequest', False)
        engine.step(10)
        self.assertTrue(engine.sequential_charts.is_paused(chart))
        self.assertEqual(engine.memory.read('ChartPaused'), 1)
        self.assertEqual(engine.memory.read('ResumeBeforeChart'), 0)
        self.assertEqual(engine.sequential_charts.active_steps(chart), ('0',))
        self.assertEqual(engine.memory.read('TimingWindow.T'), 0)
        self.assertEqual(engine.memory.read('DelayedAction.T'), 0)
        self.assertFalse(engine.memory.read('DelayedAction.Q'))
        engine.memory.write('ResumeRequest', True)
        engine.step(10)
        self.assertFalse(engine.sequential_charts.is_paused(chart))
        self.assertEqual(engine.memory.read('TimingWindow.T'), 30)
        self.assertTrue(engine.memory.read('DelayedAction.Q'))
        self.assertEqual(engine.memory.read('ChartPaused'), 0)
        self.assertEqual(engine.memory.read('ResumeBeforeChart'), 1)
        self.assertEqual(engine.memory.read('ResumeInsideChart'), 1)
        self.assertEqual(engine.memory.read('ResumeAfterChart'), 0)
        engine.step(10)
        self.assertEqual(engine.memory.read('ResumeBeforeChart'), 0)
        self.assertTrue(engine.memory.read('Complete.X'))
        self.assertFalse(engine.memory.read('DelayedAction.Q'))
        engine.step(10)
        self.assertTrue(engine.memory.read('Complete.X'))

    def test_sfp_freezes_step_and_action_timers_independently_on_resume(self):
        for step_holds, action_holds in product((False, True), repeat=2):
            with self.subTest(step_holds=step_holds, action_holds=action_holds):
                engine = self.checked(sample=PAUSE_SAMPLE)
                memory = engine.memory
                memory.write('StepBaseMs', 100)
                memory.write('TimingWindow.PauseTimer', step_holds)
                memory.write('DelayedAction.PauseTimer', action_holds)
                engine.step(10)
                memory.write('PauseRequest', True)
                engine.step(10)
                engine.step(10)
                self.assertEqual(memory.read('TimingWindow.T'), 0)
                self.assertEqual(memory.read('DelayedAction.T'), 0)
                memory.write('PauseRequest', False)
                memory.write('ResumeRequest', True)
                engine.step(10)
                self.assertEqual(memory.read('TimingWindow.T'), 10 if step_holds else 30)
                self.assertEqual(memory.read('DelayedAction.T'), 10 if action_holds else 30)
                self.assertEqual(memory.read('DelayedAction.Q'), not action_holds)
                memory.write('ResumeRequest', False)
                engine.step(10)
                self.assertEqual(memory.read('DelayedAction.T'), 20 if action_holds else 40)
                engine.step(10)
                self.assertTrue(memory.read('DelayedAction.Q'))

    def test_sfp_freezes_carried_timers_after_their_origin_step_exits(self):
        def edit(controller, _):
            program = controller.find('.//Program')
            program.set('MainRoutineName', 'Control')
            routine = ET.SubElement(program.find('Routines'), 'Routine', Name='Control', Type='ST')
            body = ET.SubElement(routine, 'STContent')
            for i, line in enumerate((
                'IF Finish THEN SFP(StoredTimers,1); END_IF;',
                'IF ResetRequest THEN SFP(StoredTimers,0); ResetRequest := FALSE; END_IF;',
                'JSR(StoredTimers,0);',
            )):
                ET.SubElement(body, 'Line', Number=str(i)).text = line
            for action in controller.findall(".//Structure[@DataType='SFC_ACTION']"):
                ET.SubElement(action, 'DataValueMember', Name='PauseTimer', DataType='BOOL', Value='1')

        engine = self.checked(edit, sample=STORED_TIMED_SAMPLE)
        memory = engine.memory
        engine.step(10)
        memory.write('Advance', True)
        engine.step(10)
        self.assertTrue(memory.read('CarryTimers.X'))
        self.assertTrue(memory.read('CarriedLimit.Q'))
        self.assertFalse(memory.read('CarriedDelay.Q'))
        memory.write('Finish', True)
        for _ in range(3):
            engine.step(10)
        self.assertEqual(memory.read('CarriedDelay.T'), 10)
        memory.write('Finish', False)
        memory.write('ResetRequest', True)
        engine.step(10)
        self.assertEqual(memory.read('CarriedDelay.T'), 20)
        self.assertTrue(memory.read('CarriedDelay.Q'))
        self.assertEqual(memory.read('CarriedLimit.T'), 20)
        self.assertTrue(memory.read('CarriedLimit.Q'))
        engine.step(10)
        self.assertEqual(memory.read('CarriedLimit.T'), 30)
        self.assertFalse(memory.read('CarriedLimit.Q'))
        self.assertFalse(memory.read('LocalDelay.Q'))

    def test_pause_requested_by_an_action_callee_survives_chart_commit(self):
        def edit(controller, chart):
            action = chart.find('Step/Action')
            action.set('IsBoolean', 'false')
            body = ET.SubElement(ET.SubElement(action, 'Body'), 'STContent')
            ET.SubElement(body, 'Line', Number='0').text = 'JSR(PauseInside,0);'
            routines = controller.find('.//Routines')
            inside = ET.SubElement(routines, 'Routine', Name='PauseInside', Type='ST')
            ET.SubElement(ET.SubElement(inside, 'STContent'), 'Line', Number='0').text = 'SFP(ComputedSequence,1);'

        engine = self.checked(edit, sample=PAUSE_SAMPLE)
        chart = engine.project.routines['mainprogram/computedsequence']
        for _ in range(4):
            engine.step(10)
        self.assertTrue(engine.sequential_charts.is_paused(chart))
        self.assertEqual(engine.memory.read('TimingWindow.T'), 30)
        self.assertTrue(engine.memory.read('DelayedAction.A'))
        engine.step(10)
        self.assertEqual(engine.memory.read('TimingWindow.T'), 30)
        self.assertFalse(engine.memory.read('Complete.X'))

    def test_sfp_pause_is_rolled_back_if_a_later_rung_faults(self):
        def edit(controller, _):
            control = controller.find(".//Routine[@Name='Control']/RLLContent")
            rung = ET.SubElement(control, 'Rung', Number='6', Type='N')
            ET.SubElement(rung, 'Text').text = 'JSR(FailLater,0);'
            routines = controller.find('.//Routines')
            fail = ET.SubElement(routines, 'Routine', Name='FailLater', Type='ST')
            ET.SubElement(ET.SubElement(fail, 'STContent'), 'Line', Number='0').text = 'DelayExtraMs := 10 / StepExtraMs;'

        engine = self.checked(edit, sample=PAUSE_SAMPLE)
        chart = engine.project.routines['mainprogram/computedsequence']
        engine.step(10)
        engine.memory.write('PauseRequest', True)
        engine.memory.write('StepExtraMs', 0)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertFalse(engine.sequential_charts.is_paused(chart))
        engine.memory.write('StepExtraMs', 10)
        engine.step(10)
        self.assertTrue(engine.sequential_charts.is_paused(chart))

    def test_sfc_resume_status_waits_for_the_chart_to_be_called(self):
        def gate_chart(controller, _):
            rung = controller.find(".//Routine[@Name='Control']//Rung[@Number='4']/Text")
            rung.text = 'XIO(ResumeRequest)JSR(ComputedSequence,0);'
        engine = self.checked(gate_chart, sample=PAUSE_SAMPLE)
        memory = engine.memory
        engine.step(10)
        memory.write('PauseRequest', True)
        engine.step(10)
        memory.write('PauseRequest', False)
        memory.write('ResumeRequest', True)
        engine.step(10)
        self.assertEqual(memory.read('ResumeBeforeChart'), 1)
        self.assertEqual(memory.read('ResumeAfterChart'), 1)
        memory.write('ResumeRequest', False)
        engine.step(10)
        self.assertEqual(memory.read('ResumeBeforeChart'), 1)
        self.assertEqual(memory.read('ResumeAfterChart'), 0)
        engine.step(10)
        self.assertEqual(memory.read('ResumeBeforeChart'), 0)

    def test_sfc_resume_status_and_gsv_destinations_roll_back_together(self):
        def late_fault(controller, _):
            control = controller.find(".//Routine[@Name='Control']/RLLContent")
            rung = ET.SubElement(control, 'Rung', Number='6', Type='N')
            ET.SubElement(rung, 'Text').text = 'XIC(ResumeRequest)CPT(DelayExtraMs,10/StepExtraMs);'
        engine = self.checked(late_fault, sample=PAUSE_SAMPLE)
        memory = engine.memory
        chart = engine.project.routines['mainprogram/computedsequence']
        engine.step(10)
        memory.write('PauseRequest', True)
        engine.step(10)
        memory.write('PauseRequest', False)
        memory.write('ResumeRequest', True)
        memory.write('StepExtraMs', 0)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertTrue(engine.sequential_charts.is_paused(chart))
        self.assertFalse(engine.sequential_charts.is_resuming(chart))
        self.assertEqual(memory.read('ChartPaused'), 1)
        self.assertEqual(memory.read('ResumeBeforeChart'), 0)
        memory.write('StepExtraMs', 10)
        engine.step(10)
        self.assertEqual(memory.read('ResumeBeforeChart'), 1)
        self.assertEqual(memory.read('ResumeInsideChart'), 1)
        self.assertEqual(memory.read('ResumeAfterChart'), 0)

    def test_sfc_gsv_requires_a_named_chart_and_exact_int_destination(self):
        for instance, destination, message in (
            ('Control', 'ChartPaused', 'readable SFC routine'),
            ('THIS', 'ChartPaused', 'explicit SFC routine name'),
            ('ComputedSequence', 'StepBaseMs', 'exact scalar INT'),
        ):
            with self.subTest(instance=instance, destination=destination):
                def configure(controller, _):
                    rung = controller.find(".//Routine[@Name='Control']//Rung[@Number='2']/Text")
                    rung.text = f'GSV(Routine,{instance},SFCPaused,{destination});'
                blockers = self.engine(configure, sample=PAUSE_SAMPLE).blockers
                self.assertIn(message, ' '.join(blockers))

    def test_sfp_requires_sfc_target_and_immediate_state(self):
        for operand, message in (
            ('ResumeChart,1', 'requires a readable SFC routine'),
            ('Missing,1', 'requires a readable SFC routine'),
            ('ComputedSequence,2', 'target state must be the immediate 0 or 1'),
            ('ComputedSequence,PauseRequest', 'target state must be the immediate 0 or 1'),
        ):
            with self.subTest(operand=operand):
                def edit(controller, _):
                    controller.find(".//Routine[@Name='Control']/RLLContent/Rung/Text").text = f'SFP({operand});'
                self.assertIn(message, ' '.join(self.engine(edit, sample=PAUSE_SAMPLE).blockers))

    def test_action_calls_st_with_typed_transfers_and_runs_nested_fbd_and_ladder(self):
        engine = self.checked(sample=CALL_SAMPLE)
        self.assertEqual(engine.active, {'mainprogram/mainroutine', 'mainprogram/computescale',
                                         'mainprogram/publishvalue', 'mainprogram/countcalls'})
        engine.step(10)
        self.assertEqual(engine.memory.read('ScaledValue'), 21)
        self.assertEqual(engine.memory.read('CompletedCalls'), 1)
        engine.memory.write('RawValue', 8)
        engine.step(10)
        self.assertEqual(engine.memory.read('ScaledValue'), 24)
        self.assertEqual(engine.memory.read('CompletedCalls'), 2)
        engine.memory.write('Finish', True)
        engine.step(10)
        self.assertTrue(engine.memory.read('Complete.X'))
        self.assertEqual(engine.memory.read('CompletedCalls'), 2)

    def test_action_calls_fbd_and_ladder_directly(self):
        def direct(_, chart):
            content = chart.find('Step/Action/Body/STContent')
            content[0].text = 'JSR(PublishValue,1,RawValue,ScaledValue);'
            ET.SubElement(content, 'Line', Number='1').text = 'JSR(CountCalls,0);'
        engine = self.checked(direct, sample=CALL_SAMPLE)
        engine.step(10)
        self.assertEqual(engine.memory.read('ScaledValue'), 7)
        self.assertEqual(engine.memory.read('CompletedCalls'), 1)

    def test_action_callee_validation_checks_targets_signatures_and_recursion(self):
        for call, problem in (
            ('JSR(NoSuchRoutine,0);', 'nosuchroutine is missing'),
            ('JSR(ComputeScale,1,RawValue,ScaledValue);', 'counts must match'),
            ('JSR(ComputeScale,2,Finish,Gain,ScaledValue);', 'data types and array dimensions must match'),
        ):
            with self.subTest(call=call):
                def change(_, chart):
                    chart.find('Step/Action/Body/STContent/Line').text = call
                blockers = ' '.join(self.engine(change, sample=CALL_SAMPLE).blockers)
                self.assertIn('SFC action Calculate, ST line 1', blockers)
                self.assertIn(problem, blockers)

        def recursive(controller, _):
            controller.find(".//Routine[@Name='ComputeScale']/STContent/Line[@Number='2']").text = (
                'JSR(ComputeScale,2,RawValue,Gain,ScaledValue);')
        self.assertIn('Recursive JSR/FOR cycle at mainprogram/computescale',
                      self.engine(recursive, sample=CALL_SAMPLE).blockers)

    def test_action_callee_fault_rolls_back_nested_writes_and_recovers(self):
        def fault(controller, _):
            controller.find(".//Routine[@Name='ComputeScale']/STContent/Line[@Number='4']").text = (
                'Product := Product / RawValue; RET(Product);')
        engine = self.checked(fault, sample=CALL_SAMPLE)
        engine.memory.write('RawValue', 0)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 0)
        self.assertEqual(engine.memory.read('CompletedCalls'), 0)
        self.assertFalse(engine.memory.read('Calculate.A'))
        engine.memory.write('RawValue', 7)
        engine.step(10)
        self.assertEqual(engine.memory.read('CompletedCalls'), 1)
        self.assertEqual(engine.memory.read('ScaledValue'), 3)

    def test_preset_expressions_publish_pre_and_use_live_inputs(self):
        engine = self.checked(sample=PRESET_SAMPLE)
        memory = engine.memory
        self.assertEqual(memory.read('TimingWindow.PRE'), 0)
        self.assertEqual(memory.read('DelayedAction.PRE'), 0)
        engine.step(10)
        engine.step(10)
        self.assertEqual(memory.read('TimingWindow.PRE'), 40)
        self.assertEqual(memory.read('DelayedAction.PRE'), 30)
        self.assertFalse(memory.read('DelayedAction.Q'))
        memory.write('DelayExtraMs', 0)
        engine.step(10)
        self.assertEqual(memory.read('DelayedAction.PRE'), 20)
        self.assertTrue(memory.read('DelayedAction.Q'))
        memory.write('StepExtraMs', -10)
        engine.step(10)
        self.assertEqual(memory.read('TimingWindow.PRE'), 20)
        self.assertTrue(memory.read('TimingWindow.DN'))
        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('DelayedAction.Q'))

    def test_comments_in_timing_and_condition_expressions_do_not_affect_scan(self):
        def comment_expressions(_, chart):
            expressions = (
                ('Step/Preset/STContent', ('StepBaseMs + (* offset', 'in ms *) StepExtraMs; // step')),
                ('Step/Action/Preset/STContent', ('DelayBaseMs + /* adjust */', 'DelayExtraMs; // delay')),
                ('Transition/Condition/STContent', ('// Wait for the step timer', 'TimingWindow.DN; // ready')),
            )
            for path, lines in expressions:
                content = chart.find(path)
                content.clear()
                for index, line in enumerate(lines):
                    ET.SubElement(content, 'Line', Number=str(index)).text = line

        engine = self.checked(comment_expressions, sample=PRESET_SAMPLE)
        memory = engine.memory
        engine.step(10)
        self.assertEqual(memory.read('TimingWindow.PRE'), 40)
        self.assertEqual(memory.read('DelayedAction.PRE'), 30)
        self.assertFalse(memory.read('Complete.X'))
        for _ in range(4):
            engine.step(10)
        self.assertTrue(memory.read('Complete.X'))

    def test_action_numeric_preset_rounds_to_dint_and_disabled_expression_uses_tag(self):
        def configure(controller, chart):
            step = chart.find('Step')
            step.set('PresetUsesExpr', 'false')
            step.find('Preset/STContent/Line').text = '1 / 0;'
            tag = controller.find(".//Tag[@Name='TimingWindow']/Data/Structure/DataValueMember[@Name='PRE']")
            tag.set('Value', '11')
            chart.find('.//Action/Preset/STContent/Line').text = '10.5;'
        engine = self.checked(configure, sample=PRESET_SAMPLE)
        engine.step(10)
        self.assertEqual(engine.memory.read('TimingWindow.PRE'), 11)
        self.assertEqual(engine.memory.read('DelayedAction.PRE'), 10)
        engine.step(10)
        self.assertTrue(engine.memory.read('DelayedAction.Q'))

    def test_invalid_computed_preset_rolls_back_other_timer_writes(self):
        def fault(_, chart):
            chart.find('.//Action/Preset/STContent/Line').text = '30 / DelayExtraMs;'
        engine = self.checked(fault, sample=PRESET_SAMPLE)
        engine.memory.write('DelayExtraMs', 0)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 0)
        self.assertEqual(engine.memory.read('TimingWindow.PRE'), 0)
        self.assertFalse(engine.memory.read('DelayedAction.A'))
        engine.memory.write('DelayExtraMs', 2)
        engine.step(10)
        self.assertEqual(engine.memory.read('DelayedAction.PRE'), 15)
        self.assertEqual(engine.memory.read('TimingWindow.PRE'), 40)

    def test_expression_preset_must_be_numeric_and_nonnegative(self):
        def boolean(_, chart):
            chart.find('Step/Preset/STContent/Line').text = 'TRUE;'
        self.assertIn('requires a numeric result', ' '.join(self.engine(boolean, sample=PRESET_SAMPLE).blockers))
        engine = self.checked(sample=PRESET_SAMPLE)
        engine.memory.write('StepBaseMs', -20)
        with self.assertRaisesRegex(ModelError, 'nonnegative DINT PRE'):
            engine.step(10)

    def test_retained_delay_can_evaluate_its_preset_after_the_step_exits(self):
        def retained_preset(controller, chart):
            timer = chart.find(".//Action[@ID='21']")
            timer.set('PresetUsesExpression', 'Yes')
            timer.attrib.pop('PresetUsesExpr')
            content = ET.SubElement(ET.SubElement(timer, 'Preset'), 'STContent')
            ET.SubElement(content, 'Line', Number='0').text = '40 - CarryScans * 10;'
            tag = controller.find(".//Tag[@Name='CarriedDelay']/Data/Structure/DataValueMember[@Name='PRE']")
            tag.set('Value', '90')
        engine = self.checked(retained_preset, sample=STORED_TIMED_SAMPLE)
        engine.step(10)
        self.assertEqual(engine.memory.read('CarriedDelay.PRE'), 40)
        engine.memory.write('Advance', True)
        engine.step(10)
        self.assertTrue(engine.memory.read('CarryTimers.X'))
        self.assertEqual(engine.memory.read('CarriedDelay.PRE'), 30)
        self.assertFalse(engine.memory.read('CarriedDelay.Q'))
        engine.step(10)
        self.assertEqual(engine.memory.read('CarriedDelay.PRE'), 20)
        self.assertTrue(engine.memory.read('CarriedDelay.Q'))

    def test_priority_and_retry_loop_inside_lane_keep_the_sibling_running(self):
        engine = self.checked(sample=LANE_CHOICE_SAMPLE)
        routine = engine.project.routines['mainprogram/parallelchoice']
        engine.memory.write('AcceptResult', True)
        engine.memory.write('Release', True)
        cases = (
            ('StartRequest', ('2', '3'), 0),
            ('RequestRetry', ('5', '3'), 1),
            ('RetryComplete', ('2', '3'), 2),
            (None, ('5', '3'), 3),
            (None, ('2', '3'), 4),
            ('!RequestRetry', ('6', '3'), 5),
            (None, ('6', '3'), 6),
            (None, ('10',), 6),
        )
        for request, active, scans in cases:
            if request:
                engine.memory.write(request.removeprefix('!'), not request.startswith('!'))
            engine.step(10)
            self.assertEqual(engine.sequential_charts.active_steps(routine), active)
            self.assertEqual(engine.memory.read('RightScans'), scans)

    def test_lane_stop_bypasses_convergence_until_sfr_restarts_the_chart(self):
        for mode in ('CurrentActive', 'UntilFalse'):
            with self.subTest(mode=mode):
                def execution(controller, _):
                    controller.set('SFCExecutionControl', mode)
                engine = self.checked(execution, sample=LANE_CHOICE_SAMPLE)
                memory = engine.memory
                routine = engine.project.routines['mainprogram/parallelchoice']
                self.assertEqual(routine.diagram['convergences']['9'], ['6', '3'])
                for request in ('StartRequest', 'AbortRequest', 'AcceptResult', 'Release'):
                    memory.write(request, True)
                for _ in range(3):
                    engine.step(10)
                self.assertEqual(engine.sequential_charts.active_steps(routine), ('12', '3'))
                self.assertTrue(memory.read('Aborted.X'))
                self.assertFalse(memory.read('Complete.X'))
                scans = memory.read('RightScans')
                engine.step(10)
                self.assertEqual(memory.read('RightScans'), scans + 1)
                self.assertTrue(memory.read('Aborted.X'))

                memory.write('StartRequest', False)
                memory.write('AbortRequest', False)
                memory.write('ResetRequest', True)
                engine.step(10)
                self.assertTrue(memory.read('Waiting.X'))
                self.assertFalse(memory.read('Aborted.X'))
                self.assertFalse(memory.read('RightReady.X'))
                memory.write('ResetRequest', False)
                memory.write('StartRequest', True)
                for _ in range(4):
                    engine.step(10)
                self.assertTrue(memory.read('Complete.X'))
                self.assertFalse(memory.read('RightReady.X'))

    @staticmethod
    def merge_lane_choices(chart):
        branch = ET.SubElement(chart, 'Branch', ID='60', BranchType='Selection', BranchFlow='Converge')
        ET.SubElement(branch, 'Leg', ID='61')
        ET.SubElement(branch, 'Leg', ID='62')
        chart.find("DirectedLink[@FromID='8']").set('ToID', '61')
        chart.find("DirectedLink[@FromID='7']").set('ToID', '62')
        ET.SubElement(chart, 'DirectedLink', FromID='60', ToID='6')
        return branch

    def test_alternative_routes_can_share_a_selection_join_inside_one_lane(self):
        for retry in (False, True):
            with self.subTest(retry=retry):
                engine = self.checked(lambda _, chart: self.merge_lane_choices(chart), sample=LANE_CHOICE_SAMPLE)
                engine.memory.write('StartRequest', True)
                engine.memory.write('AcceptResult', True)
                engine.memory.write('RequestRetry', retry)
                engine.memory.write('RetryComplete', True)
                engine.step(10)
                engine.step(10)
                if retry:
                    self.assertTrue(engine.memory.read('RetryWork.X'))
                    engine.step(10)
                self.assertTrue(engine.memory.read('LeftReady.X'))
                self.assertTrue(engine.memory.read('RightReady.X'))

    def test_external_entry_through_a_selection_join_is_rejected(self):
        def exterior_entry(_, chart):
            converge = self.merge_lane_choices(chart)
            ET.SubElement(converge, 'Leg', ID='63')
            branch = ET.SubElement(chart, 'Branch', ID='70', BranchType='Selection', BranchFlow='Diverge')
            ET.SubElement(branch, 'Leg', ID='71')
            ET.SubElement(branch, 'Leg', ID='72')
            transition = ET.SubElement(chart, 'Transition', ID='73', X='60')
            content = ET.SubElement(ET.SubElement(transition, 'Condition'), 'STContent')
            ET.SubElement(content, 'Line', Number='0').text = 'AcceptResult;'
            chart.find("DirectedLink[@FromID='0']").set('ToID', '70')
            for start, target in (('71', '1'), ('72', '73'), ('73', '63')):
                ET.SubElement(chart, 'DirectedLink', FromID=start, ToID=target)
        self.assertIn('disjoint steps and one entry', ' '.join(self.engine(exterior_entry, sample=LANE_CHOICE_SAMPLE).blockers))

    def test_lane_rejects_a_loop_that_cannot_reach_its_convergence(self):
        def trapped(_, chart):
            chart.find("DirectedLink[@FromID='7']").set('ToID', '5')
        self.assertIn('path to its lane convergence', ' '.join(self.engine(trapped, sample=LANE_CHOICE_SAMPLE).blockers))

    def test_nested_convergence_can_loop_to_the_start_of_its_parent_lane(self):
        def parent_loop(_, chart):
            chart.find("DirectedLink[@FromID='7']").set('ToID', '2')
            branch = ET.SubElement(chart, 'Branch', ID='70', BranchType='Selection', BranchFlow='Diverge')
            ET.SubElement(branch, 'Leg', ID='71')
            ET.SubElement(branch, 'Leg', ID='72')
            transition = ET.SubElement(chart, 'Transition', ID='73', X='200')
            content = ET.SubElement(ET.SubElement(transition, 'Condition'), 'STContent')
            ET.SubElement(content, 'Line', Number='0').text = 'CloseOuter;'
            chart.find("DirectedLink[@FromID='2']").set('ToID', '70')
            for start, target in (('71', '4'), ('72', '73'), ('73', '8')):
                ET.SubElement(chart, 'DirectedLink', FromID=start, ToID=target)
        engine = self.checked(parent_loop, sample=NESTED_SAMPLE)
        routine = engine.project.routines['mainprogram/nestedsequence']
        for request, active in (
            ('StartRequest', ('2', '3')), ('SplitRequest', ('5', '6', '3')),
            ('CloseInner', ('5', '6', '3')), (None, ('2', '3')),
        ):
            if request:
                engine.memory.write(request, True)
            engine.step(10)
            self.assertEqual(engine.sequential_charts.active_steps(routine), active)
        engine.memory.write('SplitRequest', False)
        engine.memory.write('CloseOuter', True)
        engine.step(10)
        self.assertEqual(engine.sequential_charts.active_steps(routine), ('8', '3'))

    def test_user_priority_uses_saved_leg_order_and_stops_at_first_true(self):
        for disabled, selected, transition_ids in (
            ((), '6', ['3']),
            (('AllowRight',), '4', ['3', '1']),
            (('AllowRight', 'AllowLeft'), '5', ['3', '1', '2']),
            (('AllowRight', 'AllowLeft', 'AllowCenter'), '0', ['3', '1', '2']),
        ):
            with self.subTest(disabled=disabled):
                engine = self.checked(sample=PRIORITY_SAMPLE)
                for tag in disabled:
                    engine.memory.write(tag, False)
                engine.step(10)
                routine = engine.project.routines['mainprogram/prioritysequence']
                self.assertEqual(routine.diagram['choices']['0'], ['3', '1', '2'])
                self.assertEqual(routine.diagram['user_priorities'], ['0'])
                self.assertEqual(engine.sequential_charts.active(routine), selected)
                evaluations = [item for item in engine.trace if item['language'] == 'SFC']
                self.assertEqual([item['number'] for item in evaluations], transition_ids)
                self.assertEqual([item['power'] for item in evaluations],
                                 [False] * (len(transition_ids) - 1) + [selected != '0'])
                self.assertIs(engine.memory.read('TransitionResult'), selected != '0')

    def test_shared_transition_results_remain_scoped_to_one_chart(self):
        def duplicate_result(controller, chart):
            routines = controller.find('.//Routines')
            routines.find('Routine').set('Name', 'PriorityChart')
            controller.find('.//Program').set('MainRoutineName', 'Driver')
            driver = ET.SubElement(routines, 'Routine', Name='Driver', Type='ST')
            body = ET.SubElement(driver, 'STContent')
            ET.SubElement(body, 'Line', Number='0').text = 'JSR(PriorityChart,0);'
            ET.SubElement(body, 'Line', Number='1').text = 'JSR(CheckAgain,0);'
            independent = ET.SubElement(routines, 'Routine', Name='CheckAgain', Type='SFC')
            other = ET.SubElement(independent, 'SFCContent')
            tags = controller.find('Tags')
            for original, replacement in (('Choose', 'OtherStep'), ('LeftSelected', 'OtherStop')):
                tag = deepcopy(tags.find(f"Tag[@Name='{original}']"))
                tag.set('Name', replacement)
                tags.append(tag)
            ET.SubElement(other, 'Step', ID='0', Operand='OtherStep', InitialStep='true')
            transition = deepcopy(chart.find("Transition[@ID='1']"))
            other.append(transition)
            ET.SubElement(other, 'Stop', ID='2', Operand='OtherStop')
            ET.SubElement(other, 'DirectedLink', FromID='0', ToID='1')
            ET.SubElement(other, 'DirectedLink', FromID='1', ToID='2')

        blockers = self.engine(duplicate_result, sample=PRIORITY_SAMPLE).blockers
        self.assertIn('SFC backing tag TransitionResult is shared by multiple chart elements', ' '.join(blockers))

    def test_saved_transition_forces_override_only_reached_conditions(self):
        def faulting_condition(_, chart):
            chart.find(".//Transition[@ID='3']//Line").text = '1 / Choose.PRE > 0;'

        engine = self.checked(faulting_condition, sample=PRIORITY_SAMPLE)
        charts = engine.sequential_charts
        routine = engine.project.routines['mainprogram/prioritysequence']
        self.assertEqual(charts.forces[routine.key], {'2': True, '3': False})
        self.assertFalse(charts.forces_enabled)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)

        engine = self.checked(faulting_condition, sample=PRIORITY_SAMPLE)
        engine.sequential_charts.forces_enabled = True
        engine.memory.write('AllowCenter', False)
        engine.step(10)
        self.assertTrue(engine.memory.read('LeftSelected.X'))
        evaluations = [row for row in engine.trace if row['language'] == 'SFC']
        self.assertEqual([(row['number'], row['power'], row.get('forced')) for row in evaluations],
                         [('3', False, True), ('1', True, None)])

        engine = self.checked(faulting_condition, sample=PRIORITY_SAMPLE)
        engine.sequential_charts.forces_enabled = True
        engine.memory.write('AllowLeft', False)
        engine.memory.write('AllowCenter', False)
        engine.step(10)
        self.assertTrue(engine.memory.read('CenterSelected.X'))
        self.assertTrue(engine.memory.read('TransitionResult'))

    def test_forced_parallel_join_waits_for_its_wired_steps(self):
        def force_join(_, chart):
            chart.find("Transition[@ID='9']").set('Force', 'true')

        engine = self.checked(force_join, sample=LANE_CHOICE_SAMPLE)
        engine.sequential_charts.forces_enabled = True
        engine.memory.write('StartRequest', True)
        for _ in range(3):
            engine.step(10)
        self.assertTrue(engine.memory.read('RightReady.X'))
        self.assertFalse(any(row['number'] == '9' for row in engine.trace))
        engine.memory.write('AcceptResult', True)
        for _ in range(3):
            engine.step(10)
        self.assertTrue(engine.memory.read('Complete.X'))
        self.assertFalse(engine.memory.read('Release'))
        self.assertTrue(any(row['number'] == '9' and row.get('forced') for row in engine.trace))

    def test_invalid_saved_transition_force_blocks_execution(self):
        def invalid(_, chart):
            chart.find("Transition[@ID='3']").set('Force', 'unknown')

        self.assertIn('SFC Force requires a transition and a true or false value',
                      ' '.join(self.engine(invalid, sample=PRIORITY_SAMPLE).blockers))

    def test_user_order_is_independent_of_drawing_coordinates_and_link_order(self):
        def omit_positions(_, chart):
            for transition in chart.findall('Transition'):
                del transition.attrib['X']
            links = chart.findall('DirectedLink')
            for link in links:
                chart.remove(link)
            chart.extend(reversed(links))
        engine = self.checked(omit_positions, sample=PRIORITY_SAMPLE)
        engine.step(10)
        self.assertTrue(engine.memory.read('RightSelected.X'))

        def default(_, chart):
            chart.find('Branch').set('Priority', 'Default')
        engine = self.checked(default, sample=PRIORITY_SAMPLE)
        engine.step(10)
        self.assertTrue(engine.memory.read('LeftSelected.X'))

    def test_higher_priority_skips_a_faulting_later_condition(self):
        def fault(_, chart):
            chart.find(".//Transition[@ID='1']//Line").text = '1 / Choose.PRE > 0;'
        engine = self.checked(fault, sample=PRIORITY_SAMPLE)
        engine.step(10)
        self.assertTrue(engine.memory.read('RightSelected.X'))

        engine = self.checked(fault, sample=PRIORITY_SAMPLE)
        engine.memory.write('AllowRight', False)
        engine.memory.write('TransitionResult', True)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertTrue(engine.memory.read('Choose.X'))
        self.assertFalse(engine.memory.read('CenterSelected.X'))
        self.assertTrue(engine.memory.read('TransitionResult'))

    def test_nested_parallel_converges_before_its_parent_and_keeps_sibling_running(self):
        def inner_first(_, chart):
            transition = chart.find("Transition[@ID='4']")
            chart.remove(transition)
            chart.insert(0, transition)
        engine = self.checked(inner_first, sample=NESTED_SAMPLE)
        routine = engine.project.routines['mainprogram/nestedsequence']
        expected = (
            (('2', '3'), 0), (('5', '6', '3'), 1), (('5', '6', '3'), 2),
            (('8', '3'), 3), (('8', '3'), 4), (('10',), 4),
        )
        for request, (active, visits) in zip(
                ('StartRequest', 'SplitRequest', 'CloseInner', None, None, None), expected, strict=True):
            if request:
                engine.memory.write(request, True)
            engine.memory.write('CloseOuter', True)
            engine.step(10)
            self.assertEqual(engine.sequential_charts.active_steps(routine), active)
            self.assertEqual(engine.memory.read('RightScans'), visits)
            transitions = [item['number'] for item in engine.trace if item.get('language') == 'SFC']
            if active == ('5', '6', '3') and visits == 1:
                engine.enter_run()
                self.assertEqual(engine.sequential_charts.active_steps(routine), active)
            if active == ('8', '3') and visits == 3:
                self.assertEqual(transitions, ['7'])
            if active == ('10',):
                self.assertEqual(transitions, ['9'])

    def test_two_nested_sibling_groups_can_join_on_the_same_invocation(self):
        def second_group(controller, chart):
            chart.remove(chart.find("DirectedLink[@FromID='3']"))
            chart.find("Step[@ID='3']").set('Operand', 'RightBefore')
            for name in ('RightBefore', 'InnerThird', 'InnerFourth'):
                tag = deepcopy(controller.find("Tags/Tag[@Name='RightReady']"))
                tag.set('Name', name)
                controller.find('Tags').append(tag)
            for identity, x, name in (('65', '300', 'InnerThird'), ('66', '420', 'InnerFourth'),
                                      ('68', '360', 'RightReady')):
                ET.SubElement(chart, 'Step', ID=identity, X=x, Operand=name)
            for identity, condition in (('64', 'SplitRequest;'), ('67', 'CloseInner;')):
                transition = ET.SubElement(chart, 'Transition', ID=identity)
                content = ET.SubElement(ET.SubElement(transition, 'Condition'), 'STContent')
                ET.SubElement(content, 'Line', Number='0').text = condition
            for identity, flow, legs in (('70', 'Diverge', ('71', '72')), ('80', 'Converge', ('81', '82'))):
                branch = ET.SubElement(chart, 'Branch', ID=identity, BranchType='Simultaneous', BranchFlow=flow)
                for leg in legs:
                    ET.SubElement(branch, 'Leg', ID=leg)
            for start, target in (('3', '64'), ('64', '70'), ('71', '65'), ('72', '66'), ('65', '81'),
                                  ('66', '82'), ('80', '67'), ('67', '68'), ('68', '52')):
                ET.SubElement(chart, 'DirectedLink', FromID=start, ToID=target)
        engine = self.checked(second_group, sample=NESTED_SAMPLE)
        routine = engine.project.routines['mainprogram/nestedsequence']
        for request, active in (
            ('StartRequest', ('2', '3')), ('SplitRequest', ('5', '6', '65', '66')),
            ('CloseInner', ('5', '6', '65', '66')), (None, ('8', '68')),
            ('CloseOuter', ('8', '68')), (None, ('10',)),
        ):
            if request:
                engine.memory.write(request, True)
            engine.step(10)
            self.assertEqual(engine.sequential_charts.active_steps(routine), active)
            transitions = [item['number'] for item in engine.trace if item.get('language') == 'SFC']
            if active == ('8', '68') and request is None:
                self.assertEqual(transitions, ['7', '67'])

    def test_nested_convergence_can_start_a_second_group_in_the_same_lane(self):
        for mode in ('CurrentActive', 'UntilFalse'):
            with self.subTest(mode=mode):
                def configure(controller, chart):
                    controller.set('SFCExecutionControl', mode)
                    chart.find(".//Leg[@ID='63']").set('Force', 'false')

                engine = self.checked(configure, sample=CHAINED_GROUPS_SAMPLE)
                charts, memory = engine.sequential_charts, engine.memory
                charts.forces_enabled = True
                routine = engine.project.routines['mainprogram/chainedgroups']
                for name in ('StartRequest', 'SplitRequest', 'CloseInner', 'CloseOuter'):
                    memory.write(name, True)
                for _ in range(4):
                    engine.step(10)
                self.assertEqual(charts.active_steps(routine), ('62', '3'))
                self.assertEqual(charts.held_steps(routine), ('61',))
                self.assertFalse(memory.read('InnerLeft.X'))
                self.assertFalse(memory.read('InnerRight.X'))
                self.assertFalse(memory.read('LeftReady.X'))
                previous = memory.read('RightScans')
                engine.step(10)
                self.assertEqual(memory.read('RightScans'), previous + 1)
                memory.write('CloseVerify', True)
                charts.request_step_through(routine, '61')
                for _ in range(4):
                    engine.step(10)
                self.assertTrue(memory.read('Complete.X'))
                self.assertEqual(charts.held_steps(routine), ())

    def test_nested_convergence_selection_can_bypass_verification(self):
        for mode in ('CurrentActive', 'UntilFalse'):
            with self.subTest(mode=mode):
                def configure(controller, _):
                    controller.set('SFCExecutionControl', mode)

                engine = self.checked(configure, sample=CHAINED_GROUPS_SAMPLE)
                memory, charts = engine.memory, engine.sequential_charts
                routine = engine.project.routines['mainprogram/chainedgroups']
                memory.write('StartRequest', True)
                engine.step(10)
                memory.write('SplitRequest', True)
                engine.step(10)
                if mode == 'CurrentActive':
                    self.assertNotIn('73', charts.step_through_targets(routine))
                    self.assertNotIn('7', charts.step_through_targets(routine))
                    engine.step(10)
                self.assertEqual(charts.step_through_targets(routine), ('73', '7'))
                self.assertEqual(charts.active_steps(routine), ('5', '6', '3'))

                memory.write('CloseInner', True)
                memory.write('SkipVerify', True)
                previous_scans = memory.read('RightScans')
                engine.step(10)
                self.assertEqual(charts.active_steps(routine), ('8', '3'))
                self.assertEqual(memory.read('RightScans'), previous_scans + 1)
                self.assertFalse(memory.read('VerifyLeft.X'))
                self.assertFalse(memory.read('VerifyRight.X'))
                transitions = [row['number'] for row in engine.trace if row['language'] == 'SFC']
                self.assertEqual(transitions[0], '73')
                self.assertNotIn('7', transitions)

    def test_nested_convergence_selection_rejects_crossing_to_sibling(self):
        def configure(_, chart):
            chart.find("DirectedLink[@FromID='73']").set('ToID', '3')

        engine = self.engine(configure, sample=CHAINED_GROUPS_SAMPLE)
        self.assertIn('disjoint steps and one entry', ' '.join(engine.blockers))

    def test_nested_convergence_chain_rejects_cycle_and_external_entry(self):
        for transition, destination, problem in (
            ('68', '30', 'split chain must reach'),
            ('9', '60', 'entries must stay in the same owning lane'),
        ):
            with self.subTest(transition=transition):
                def configure(_, chart):
                    chart.find(f"DirectedLink[@FromID='{transition}']").set('ToID', destination)

                engine = self.engine(configure, sample=CHAINED_GROUPS_SAMPLE)
                self.assertIn(problem, ' '.join(engine.blockers))

    def test_nested_join_rolls_back_when_an_outer_sibling_faults(self):
        def sibling_fault(_, chart):
            chart.find(".//Action[@Operand='CountRight']/Body/STContent/Line").text = 'RightScans := 1 / RightScans;'
        engine = self.checked(sibling_fault, sample=NESTED_SAMPLE)
        routine = engine.project.routines['mainprogram/nestedsequence']
        engine.memory.write('RightScans', 1)
        for request in ('StartRequest', 'SplitRequest', 'CloseInner'):
            engine.memory.write(request, True)
            engine.step(10)
        engine.memory.write('RightScans', 0)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertEqual(engine.sequential_charts.active_steps(routine), ('5', '6', '3'))
        self.assertTrue(engine.memory.read('InnerLeft.X'))
        self.assertTrue(engine.memory.read('InnerRight.X'))
        self.assertFalse(engine.memory.read('LeftReady.X'))
        engine.memory.write('RightScans', 1)
        engine.step(10)
        self.assertEqual(engine.sequential_charts.active_steps(routine), ('8', '3'))

    def test_crossed_nested_convergences_are_rejected(self):
        def crossed(_, chart):
            chart.find("DirectedLink[@FromID='5']").set('ToID', '51')
            chart.find("DirectedLink[@FromID='8']").set('ToID', '41')
        self.assertIn('one matching convergence', ' '.join(self.engine(crossed, sample=NESTED_SAMPLE).blockers))

    def test_stored_timers_distinguish_delays_after_leaving_and_expire_a_carried_limit(self):
        engine = self.checked(sample=STORED_TIMED_SAMPLE)
        memory = engine.memory
        for index, (local, delayed, limit, scans) in enumerate((
            (False, False, True, 1), (False, False, True, 2),
            (False, True, True, 3), (False, True, False, 3),
        )):
            if index == 1:
                memory.write('Advance', True)
            engine.step(10)
            observed = [memory.read(name) for name in ('LocalDelay.Q', 'CarriedDelay.Q',
                                                       'CarriedLimit.A', 'CarryScans')]
            self.assertEqual(observed, [local, delayed, limit, scans])
            counts = [memory.read(name + '.Count') for name in ('LocalDelay', 'CarriedDelay', 'CarriedLimit')]
            self.assertEqual(counts, [0, int(delayed), 1])
        self.assertTrue(memory.read('CarryTimers.X'))
        self.assertEqual(memory.read('LocalDelay.T'), 0)
        self.assertEqual(memory.read('CarriedDelay.T'), 30)
        self.assertEqual(memory.read('CarriedLimit.T'), 30)

    def test_ds_reached_before_exit_stays_latched_until_reset(self):
        engine = self.checked(sample=STORED_TIMED_SAMPLE)
        memory = engine.memory
        for _ in range(3):
            engine.step(10)
        self.assertTrue(memory.read('LocalDelay.Q'))
        memory.write('Advance', True)
        engine.step(10)
        self.assertTrue(memory.read('LocalDelay.Q'))
        self.assertTrue(memory.read('CarryTimers.X'))
        memory.write('ResetRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('LocalDelay.Q'))
        engine.step(10)
        self.assertFalse(memory.read('LocalDelay.Q'))
        self.assertFalse(memory.read('CarriedDelay.Q'))

    def test_reset_cancels_pending_sd_and_a_carried_limit_before_expiry(self):
        engine = self.checked(sample=STORED_TIMED_SAMPLE)
        memory = engine.memory
        memory.write('CarriedDelay.PRE', 100)
        memory.write('CarriedLimit.PRE', 100)
        engine.step(10)
        for request in ('Advance', 'ResetRequest'):
            memory.write(request, True)
            engine.step(10)
        self.assertTrue(memory.read('CarriedLimit.A'))
        engine.step(10)
        self.assertFalse(memory.read('CarriedLimit.A'))
        self.assertEqual(memory.read('CarryScans'), 3)
        memory.write('CarriedDelay.PRE', 0)
        engine.step(10)
        self.assertFalse(memory.read('CarriedDelay.Q'))
        self.assertEqual(memory.read('CarryScans'), 3)

    def test_stored_timers_start_and_expire_at_stop_and_resume_under_most_recent(self):
        def go_to_stop(_, chart):
            for identity in ('2', '3', '4', '5'):
                chart.remove(chart.find(f"*[@ID='{identity}']"))
                chart.remove(chart.find(f"DirectedLink[@FromID='{identity}']"))
            chart.find("DirectedLink[@FromID='1']").set('ToID', '6')
        engine = self.checked(go_to_stop, sample=STORED_TIMED_SAMPLE)
        memory = engine.memory
        engine.step(10)
        memory.write('Advance', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('CarriedDelay.Q'))
        engine.enter_run()
        self.assertEqual(memory.read('CarriedDelay.T'), 10)
        engine.step(10)
        self.assertTrue(memory.read('CarriedDelay.Q'))
        self.assertTrue(memory.read('CarriedLimit.A'))
        engine.step(10)
        self.assertFalse(memory.read('CarriedLimit.A'))
        self.assertTrue(memory.read('CarriedDelay.Q'))
        memory.write('CarriedLimit.PRE', 200)
        engine.enter_run()
        self.assertTrue(memory.read('CarriedDelay.Q'))
        engine.step(10)
        self.assertFalse(memory.read('CarriedLimit.A'))
        self.assertEqual(memory.read('CarryScans'), 3)

    def test_stored_timer_activation_rolls_back_when_a_later_action_faults(self):
        def fail(_, chart):
            chart.find(".//Action[@Operand='CarriedLimit']/Body/STContent/Line").text = (
                'IF CarriedDelay.Q THEN CarryScans := 1/(CarryScans-1); '
                'ELSE CarryScans := CarryScans+1; END_IF;')
        engine = self.checked(fail, sample=STORED_TIMED_SAMPLE)
        memory = engine.memory
        memory.write('CarriedDelay.PRE', 10)
        engine.step(10)
        memory.write('Advance', True)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertTrue(memory.read('ArmTimers.X'))
        self.assertFalse(memory.read('CarriedDelay.Q'))
        self.assertEqual(memory.read('CarriedDelay.T'), 0)
        memory.write('CarriedDelay.PRE', 40)
        engine.step(10)
        self.assertTrue(memory.read('CarryTimers.X'))
        self.assertFalse(memory.read('CarriedDelay.Q'))
        self.assertEqual(memory.read('CarryScans'), 2)

    def test_delayed_and_limited_actions_switch_at_the_preset(self):
        engine = self.checked(sample=TIMED_SAMPLE)
        memory = engine.memory
        observed = []
        for dt in (10, 7, 13, 11):
            engine.step(dt)
            observed.append(tuple(memory.read(name) for name in (
                'DelayedAction.Q', 'LimitedAction.A', 'DelayedAction.T', 'LimitedAction.T', 'LimitedScans')))
        self.assertEqual(observed, [
            (False, True, 0, 0, 1),
            (False, True, 7, 7, 2),
            (True, False, 20, 20, 2),
            (True, False, 31, 20, 2),
        ])
        memory.write('Advance', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('DelayedAction.Q'))
        self.assertFalse(memory.read('LimitedAction.A'))

    def test_timed_boundaries_are_one_way_for_the_current_step_activation(self):
        engine = self.checked(sample=TIMED_SAMPLE)
        memory = engine.memory
        engine.step(10)
        for tag in ('DelayedAction.PRE', 'LimitedAction.PRE'):
            memory.write(tag, 5)
        engine.step(10)
        self.assertTrue(memory.read('DelayedAction.Q'))
        self.assertFalse(memory.read('LimitedAction.A'))
        self.assertEqual(memory.read('LimitedAction.T'), 10)
        for tag in ('DelayedAction.PRE', 'LimitedAction.PRE'):
            memory.write(tag, 100)
        engine.step(10)
        self.assertTrue(memory.read('DelayedAction.Q'))
        self.assertFalse(memory.read('LimitedAction.A'))
        engine.enter_run()
        engine.step(10)
        self.assertFalse(memory.read('DelayedAction.Q'))
        self.assertTrue(memory.read('LimitedAction.A'))
        self.assertEqual(memory.read('LimitedAction.T'), 0)

    def test_zero_presets_and_an_exit_before_the_delay(self):
        engine = self.checked(sample=TIMED_SAMPLE)
        for tag in ('DelayedAction.PRE', 'LimitedAction.PRE'):
            engine.memory.write(tag, 0)
        engine.step(10)
        self.assertTrue(engine.memory.read('DelayedAction.Q'))
        self.assertFalse(engine.memory.read('LimitedAction.A'))
        self.assertEqual(engine.memory.read('LimitedScans'), 0)

        engine = self.checked(sample=TIMED_SAMPLE)
        engine.step(10)
        engine.memory.write('Advance', True)
        engine.step(35)
        self.assertFalse(engine.memory.read('DelayedAction.Q'))
        self.assertEqual(engine.memory.read('LimitedScans'), 1)

    def test_failed_timed_body_rolls_back_timer_status_and_crossing(self):
        def fail(_, chart):
            chart.find(".//Action[@Operand='LimitedAction']/Body/STContent/Line").text = 'LimitedScans := 1 / LimitedScans;'
        engine = self.checked(fail, sample=TIMED_SAMPLE)
        memory = engine.memory
        memory.write('DelayedAction.PRE', 0)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 0)
        self.assertFalse(memory.read('DelayedAction.A'))
        self.assertFalse(memory.read('LimitedAction.A'))
        memory.write('DelayedAction.PRE', 20)
        memory.write('LimitedScans', 1)
        engine.step(10)
        self.assertFalse(memory.read('DelayedAction.Q'))
        self.assertTrue(memory.read('LimitedAction.A'))

    def test_timed_actions_require_dint_tag_presets(self):
        def expression(_, chart):
            chart.find(".//Action[@Operand='DelayedAction']").set('PresetUsesExpr', 'true')
        self.assertIn('requires one Preset element', ' '.join(self.engine(expression, sample=TIMED_SAMPLE).blockers))

        def missing(controller, _):
            tag = controller.find(".//Tag[@Name='DelayedAction']/Data/Structure")
            tag.remove(tag.find("DataValueMember[@Name='PRE']"))
        self.assertTrue(self.engine(missing, sample=TIMED_SAMPLE).blockers)
        engine = self.checked(sample=TIMED_SAMPLE)
        engine.memory.write('DelayedAction.PRE', -1)
        with self.assertRaisesRegex(ModelError, 'nonnegative DINT PRE'):
            engine.step(10)

    def test_pulses_run_once_for_each_edge_and_boolean_status_clears(self):
        engine = self.checked(sample=PULSE_SAMPLE)
        memory = engine.memory
        engine.step()
        self.assertEqual([memory.read(name) for name in ('Entries', 'Exits', 'Edges')], [1, 0, 1])
        self.assertTrue(memory.read('EntryPulse.Q'))
        self.assertTrue(memory.read('CountEntry.A'))
        self.assertFalse(memory.read('CountEntry.Q'))
        engine.step()
        self.assertFalse(memory.read('EntryPulse.Q'))
        self.assertFalse(memory.read('CountEntry.A'))
        self.assertEqual(memory.read('Edges'), 1)
        memory.write('Advance', True)
        engine.step()
        self.assertFalse(memory.read('PulseWindow.X'))
        self.assertTrue(memory.read('AfterPulse.X'))
        self.assertTrue(memory.read('ExitPulse.Q'))
        self.assertEqual([memory.read(name) for name in ('Entries', 'Exits', 'Edges')], [1, 1, 2])
        self.assertEqual([memory.read(name + '.Count') for name in ('CountEntry', 'CountExit', 'CountEdges')],
                         [1, 1, 2])
        engine.step()
        self.assertFalse(memory.read('ExitPulse.Q'))
        self.assertEqual(memory.read('Exits'), 1)

    def test_immediate_transition_runs_only_falling_pulses_and_clears_them_at_stop(self):
        def go_to_stop(_, chart):
            chart.remove(chart.find("Step[@ID='2']"))
            chart.remove(chart.find("Transition[@ID='3']"))
            chart.remove(chart.find("DirectedLink[@FromID='2']"))
            chart.remove(chart.find("DirectedLink[@FromID='3']"))
            chart.find("DirectedLink[@FromID='1']").set('ToID', '4')
        engine = self.checked(go_to_stop, sample=PULSE_SAMPLE)
        memory = engine.memory
        memory.write('Advance', True)
        engine.step()
        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('EntryPulse.Q'))
        self.assertTrue(memory.read('ExitPulse.Q'))
        self.assertEqual([memory.read(name) for name in ('Entries', 'Exits', 'Edges')], [0, 1, 1])
        engine.step()
        self.assertFalse(memory.read('ExitPulse.Q'))
        self.assertEqual(memory.read('Edges'), 1)

    def test_chart_loop_rearms_rising_pulses(self):
        def loop(_, chart):
            chart.remove(chart.find('Stop'))
            chart.find("DirectedLink[@FromID='3']").set('ToID', '0')
        engine = self.checked(loop, sample=PULSE_SAMPLE)
        engine.step()
        engine.memory.write('Advance', True)
        engine.step()
        engine.memory.write('Finish', True)
        engine.step()
        engine.memory.write('Advance', False)
        engine.step()
        self.assertTrue(engine.memory.read('EntryPulse.Q'))
        self.assertEqual([engine.memory.read(name) for name in ('Entries', 'Exits', 'Edges')], [2, 1, 3])

    def test_falling_pulse_fault_restores_preceding_action_outputs_and_step(self):
        def fault(_, chart):
            chart.find(".//Action[@Operand='CountExit']/Body/STContent/Line").text = 'Exits := 1/Exits;'
        engine = self.checked(fault, sample=PULSE_SAMPLE)
        engine.step()
        memory = engine.memory
        memory.write('Advance', True)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertTrue(memory.read('PulseWindow.X'))
        self.assertTrue(memory.read('EntryPulse.Q'))
        self.assertFalse(memory.read('ExitPulse.Q'))
        self.assertEqual(memory.read('Edges'), 1)
        self.assertEqual(memory.read('CountEdges.Count'), 1)
        self.assertEqual(memory.read('CountExit.Count'), 0)
        memory.write('Exits', 1)
        engine.step()
        self.assertFalse(memory.read('EntryPulse.Q'))
        self.assertTrue(memory.read('ExitPulse.Q'))
        self.assertEqual(memory.read('Edges'), 2)
        self.assertEqual(memory.read('CountEdges.Count'), 2)
        self.assertEqual(memory.read('CountExit.Count'), 1)

    def test_both_edge_action_can_count_two_pulses_in_one_invocation(self):
        def configure(controller, chart):
            controller.set('SFCExecutionControl', 'UntilFalse')
            for record in controller.findall(".//Structure[@DataType='SFC_ACTION']"):
                ET.SubElement(record, 'DataValueMember', Name='Count', DataType='DINT', Value='0')
            for step in ('LeftReady', 'RightReady'):
                chart.find(f"Step[@Operand='{step}']/Action").set('Qualifier', 'P')
        engine = self.checked(configure, sample=PARALLEL_SAMPLE)
        memory = engine.memory
        memory.write('StartRequest', True)
        memory.write('Release', True)
        for _ in range(6):
            engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual([memory.read(name) for name in ('LeftPasses', 'RightPasses')], [2, 2])
        self.assertEqual([memory.read(name) for name in ('LeftAction.Count', 'RightAction.Count')], [2, 2])

    def test_action_count_resets_at_initial_run_entry_and_preserves_most_recent(self):
        for restart in ('InitialStep', 'MostRecent'):
            with self.subTest(restart=restart):
                def configure(controller, _):
                    controller.set('SFCRestartPosition', restart)
                engine = self.checked(configure, sample=STORED_TIMED_SAMPLE)
                engine.step(10)
                self.assertEqual(engine.memory.read('CarriedLimit.Count'), 1)
                engine.enter_run()
                expected = int(restart == 'MostRecent')
                self.assertEqual(engine.memory.read('CarriedLimit.Count'), expected)
                engine.step(10)
                self.assertEqual(engine.memory.read('CarriedLimit.Count'), 1)

    def test_parallel_convergence_runs_each_final_step_falling_pulse(self):
        def pulse_on_join(_, chart):
            for step in ('LeftReady', 'RightReady'):
                chart.find(f"Step[@Operand='{step}']/Action").set('Qualifier', 'P0')
        engine = self.checked(pulse_on_join, sample=PARALLEL_SAMPLE)
        memory = engine.memory
        memory.write('StartRequest', True)
        memory.write('Release', True)
        for _ in range(6):
            engine.step(10)
        self.assertTrue(memory.read('AfterJoin.X'))
        self.assertTrue(memory.read('LeftAction.A'))
        self.assertTrue(memory.read('RightAction.A'))
        self.assertEqual([memory.read('LeftPasses'), memory.read('RightPasses')], [1, 1])
        engine.step(10)
        self.assertFalse(memory.read('LeftAction.A'))
        self.assertFalse(memory.read('RightAction.A'))

    def test_stored_action_indicator_tags_survive_import_and_use_existing_tag_values(self):
        engine = self.checked(sample=STORED_SAMPLE)
        routine = engine.project.routines['mainprogram/storedsequence']
        step = routine.diagram['nodes'][routine.diagram['initial']]
        self.assertEqual(step['operand'], 'StoreSignal')
        self.assertEqual([action['indicator'] for action in step['actions']], ['HoldMessage', 'StoredScans'])
        self.assertNotIn('20', routine.sfc_actions)
        self.assertIn('21', routine.sfc_actions)
        engine.step(10)
        rows = {row['name']: row['value'] for row in engine.memory.leaves()}
        self.assertEqual(rows['Program:MainProgram.HoldMessage'], 'READY')
        self.assertEqual(rows['StoredScans'], 1)
        self.assertTrue(rows['HoldStatus.Q'])

    @staticmethod
    def aliased_indicators(controller, chart):
        tags = controller.find('Tags')
        ET.SubElement(tags, 'Tag', Name='MessageView', TagType='Alias',
                      AliasFor='Program:MainProgram.HoldMessage')
        chart.find('.//Action[@ID="20"]').set('IndicatorTag', 'MessageView')
        chart.find('.//Action[@ID="21"]').set('IndicatorTag', 'MissingIndicator')

    def test_fixed_indicator_alias_resolves_without_requiring_missing_indicators(self):
        engine = self.checked(self.aliased_indicators, sample=STORED_SAMPLE)
        routine = engine.project.routines['mainprogram/storedsequence']
        actions = routine.diagram['nodes'][routine.diagram['initial']]['actions']
        self.assertEqual(actions[0]['indicator'], 'MessageView')
        self.assertEqual(actions[0]['indicator_address'], 'Program:MainProgram.HoldMessage')
        self.assertEqual(actions[1]['indicator'], 'MissingIndicator')
        self.assertNotIn('indicator_address', actions[1])
        engine.step()
        values = {row['name']: row['value'] for row in engine.memory.leaves()}
        self.assertEqual(values[actions[0]['indicator_address']], 'READY')

    def test_stored_actions_survive_the_origin_step_and_reset_without_rewriting_body_results(self):
        engine = self.checked(sample=STORED_SAMPLE)
        memory = engine.memory
        engine.step()
        self.assertTrue(memory.read('HoldStatus.Q'))
        self.assertEqual(memory.read('StoredScans'), 1)
        memory.write('StartRequest', True)
        engine.step()
        self.assertFalse(memory.read('StoreSignal.X'))
        self.assertTrue(memory.read('Processing.X'))
        self.assertTrue(memory.read('CountStored.A'))
        self.assertEqual(memory.read('StoredScans'), 2)
        memory.write('ResetRequest', True)
        engine.step()
        self.assertTrue(memory.read('ResetSignal.X'))
        self.assertEqual(memory.read('StoredScans'), 3)
        engine.step()
        self.assertFalse(memory.read('HoldStatus.Q'))
        self.assertFalse(memory.read('CountStored.A'))
        self.assertEqual(memory.read('StoredScans'), 3)

    @staticmethod
    def stored_reset_alias(controller, chart):
        ET.SubElement(controller.find('Tags'), 'Tag', Name='HoldView', TagType='Alias', AliasFor='HoldStatus')
        chart.find('.//Action[@ID="22"]').set('Operand', 'HoldView')

    def test_stored_action_reset_matches_fixed_backing_alias(self):
        engine = self.checked(self.stored_reset_alias, sample=STORED_SAMPLE)
        memory = engine.memory
        engine.step()
        self.assertTrue(memory.read('HoldStatus.Q'))
        memory.write('StartRequest', True)
        engine.step()
        self.assertTrue(memory.read('HoldStatus.Q'))
        memory.write('ResetRequest', True)
        engine.step()
        engine.step()
        self.assertFalse(memory.read('HoldStatus.Q'))
        self.assertEqual(memory.read('StoredScans'), 3)

    def test_stored_actions_keep_running_at_stop_if_the_reset_step_is_skipped(self):
        engine = self.checked(sample=STORED_SAMPLE)
        engine.step()
        for request in ('StartRequest', 'ResetRequest', 'FinishRequest'):
            engine.memory.write(request, True)
            engine.step()
        self.assertTrue(engine.memory.read('Complete.X'))
        self.assertEqual(engine.memory.read('StoredScans'), 4)
        engine.step()
        self.assertTrue(engine.memory.read('HoldStatus.Q'))
        self.assertEqual(engine.memory.read('StoredScans'), 5)

    def test_stored_actions_restart_with_the_retained_chart_position(self):
        for restart in ('InitialStep', 'MostRecent'):
            with self.subTest(restart=restart):
                engine = self.checked(lambda controller, _: controller.set('SFCRestartPosition', restart),
                                      sample=STORED_SAMPLE)
                engine.step()
                engine.memory.write('StartRequest', True)
                engine.step()
                engine.enter_run()
                retained = restart == 'MostRecent'
                self.assertEqual(engine.memory.read('HoldStatus.Q'), retained)
                self.assertEqual(engine.memory.read('Processing.X'), retained)
                engine.step()
                self.assertEqual(engine.memory.read('StoredScans'), 3 if retained else 2)

    def test_failed_stored_action_rolls_back_latch_and_action_status(self):
        def bad_body(_, chart):
            chart.find(".//Action[@Operand='CountStored']/Body/STContent/Line").text = 'StoredScans := 1/StoredScans;'
        engine = self.checked(bad_body, sample=STORED_SAMPLE)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertFalse(engine.memory.read('HoldStatus.Q'))
        self.assertFalse(engine.memory.read('CountStored.A'))
        self.assertEqual(engine.sequential_charts.positions['MainProgram/StoredSequence'].stored, ())
        engine.memory.write('StartRequest', True)
        engine.step()
        self.assertTrue(engine.memory.read('Processing.X'))
        self.assertFalse(engine.memory.read('CountStored.A'))

    def test_reset_from_another_parallel_lane_stops_action_while_its_owning_step_stays_active(self):
        def reset_in_parallel(_, chart):
            left_ready = chart.find("Step[@Operand='LeftReady']")
            left_action = left_ready.find('Action')
            left_ready.remove(left_action)
            left_action.set('Qualifier', 'Stored')
            chart.find("Step[@Operand='LeftDelay']").append(left_action)
            reset = chart.find("Step[@Operand='RightReady']/Action")
            reset.attrib.update(Qualifier='Reset', Operand='leftAction')
            reset.find('Body/STContent/Line').text = ''
        engine = self.checked(reset_in_parallel, sample=PARALLEL_SAMPLE)
        engine.memory.write('StartRequest', True)
        engine.step(10)
        engine.step(10)
        self.assertTrue(engine.memory.read('LeftDelay.X'))
        self.assertFalse(engine.memory.read('LeftAction.Q'))
        self.assertEqual(engine.memory.read('LeftPasses'), 1)
        engine.step(10)
        self.assertTrue(engine.memory.read('LeftDelay.X'))
        self.assertEqual(engine.memory.read('LeftPasses'), 1)

    def test_stored_action_reset_rejects_unknown_target_and_executable_body(self):
        def wrong_target(_, chart):
            chart.find(".//Action[@ID='22']").set('Operand', 'Missing')

        def executable_body(_, chart):
            action = chart.find(".//Action[@ID='23']")
            content = ET.SubElement(ET.SubElement(action, 'Body'), 'STContent')
            ET.SubElement(content, 'Line', Number='0').text = 'StoredScans := 99;'
        for edit, expected in ((wrong_target, 'requires a matching Stored action'),
                               (executable_body, 'cannot contain executable ST')):
            with self.subTest(edit=edit.__name__):
                self.assertIn(expected, ' '.join(self.engine(edit, sample=STORED_SAMPLE).blockers))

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

    def test_transition_uses_shared_st_bitwise_rules_for_narrow_tags(self):
        def add_mask(controller, chart):
            tag = ET.SubElement(controller.find('Tags'), 'Tag', Name='ByteMask', TagType='Base', DataType='SINT')
            data = ET.SubElement(tag, 'Data', Format='Decorated')
            ET.SubElement(data, 'DataValue', DataType='SINT', Value='0')
            chart.find("./Transition[@ID='1']/Condition/STContent/Line").text = (
                'StartPermissive AND ((ByteMask OR 256) = 511);'
            )

        engine = self.checked(add_mask)
        engine.memory.write('StartRequest', True)
        engine.step(10)
        self.assertEqual(self.active(engine), '0')
        engine.memory.write('ByteMask', -1)
        engine.step(10)
        self.assertEqual(self.active(engine), '2')

    def test_string_transition_uses_shared_st_comparison_with_partial_data(self):
        def add_string_condition(controller, chart):
            tags = controller.find('Tags')
            tag = ET.SubElement(tags, 'Tag', Name='CommandText', TagType='Base', DataType='STRING')
            ET.SubElement(tag, 'Data', Format='String', Length='4').text = "'Idle'"
            count = ET.SubElement(tags, 'Tag', Name='BatchNumber', TagType='Base', DataType='LINT')
            data = ET.SubElement(count, 'Data', Format='Decorated')
            ET.SubElement(data, 'DataValue', DataType='LINT', Value='9007199254740993')
            chart.find("./Transition[@ID='1']/Condition/STContent/Line").text = (
                "StartPermissive AND CommandText <> 'Idle' AND BatchNumber > 9007199254740992L;"
            )

        engine = self.checked(add_string_condition)
        memory = engine.memory
        memory.write('StartRequest', True)
        engine.step(10)
        self.assertEqual(self.active(engine), '0')
        memory.write_string('CommandText', 'Run')
        memory.values['commandtext']['DATA'][0] = None
        engine.step(10)
        self.assertEqual(self.active(engine), '2')

    def test_transition_combines_bool_permissive_and_log_of_ulint(self):
        def edit(controller, chart):
            tag = ET.SubElement(controller.find('Tags'), 'Tag', Name='BatchCount', DataType='ULINT')
            data = ET.SubElement(tag, 'Data', Format='Decorated')
            ET.SubElement(data, 'DataValue', DataType='ULINT', Value='10')
            chart.find("./Transition[@ID='1']/Condition/STContent/Line").text = (
                'StartPermissive AND (LOG(BatchCount) = 2);'
            )

        engine = self.checked(edit)
        engine.memory.write('StartRequest', True)
        engine.step(10)
        self.assertEqual(self.active(engine), '0')
        engine.memory.write('StartRequest', False)
        engine.memory.write('BatchCount', 0)
        with self.assertRaisesRegex(ModelError, 'REAL expression arithmetic domain/range failure'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(self.active(engine), '0')
        engine.memory.write('StartRequest', True)
        engine.memory.write('BatchCount', 100)
        engine.step(10)
        self.assertEqual(self.active(engine), '2')

    def test_transition_combines_exact_time_comparison_and_boolean_permissive(self):
        def edit(controller, chart):
            tag = ET.SubElement(controller.find('Tags'), 'Tag', Name='Elapsed', TagType='Base', DataType='LTIME')
            data = ET.SubElement(tag, 'Data', Format='Decorated')
            ET.SubElement(data, 'DataValue', DataType='LTIME', Value='1000')
            chart.find("./Transition[@ID='1']/Condition/STContent/Line").text = (
                'StartPermissive AND Elapsed > T#1us;'
            )

        engine = self.checked(edit)
        engine.memory.write('StartRequest', True)
        engine.step(10)
        self.assertEqual(self.active(engine), '0')
        engine.memory.write('Elapsed', 1001)
        engine.step(10)
        self.assertEqual(self.active(engine), '2')

    def test_transition_uses_exact_trunc_of_wide_integer(self):
        def edit(controller, chart):
            tag = ET.SubElement(controller.find('Tags'), 'Tag', Name='BatchCount', DataType='ULINT')
            data = ET.SubElement(tag, 'Data', Format='Decorated')
            ET.SubElement(data, 'DataValue', DataType='ULINT', Value='9007199254740992')
            chart.find("./Transition[@ID='1']/Condition/STContent/Line").text = (
                'StartPermissive AND (TRUNC(BatchCount) = 9007199254740993UL);'
            )

        engine = self.checked(edit)
        engine.memory.write('StartRequest', True)
        engine.step(10)
        self.assertEqual(self.active(engine), '0')
        engine.memory.write('BatchCount', 9007199254740993)
        engine.step(10)
        self.assertEqual(self.active(engine), '2')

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
            chart.find("Branch[@BranchFlow='Diverge']").set('BranchType', 'Other')

        def numeric(_, chart):
            chart.find('.//Condition/STContent/Line').text = '12;'

        def execution(controller, _):
            controller.set('SFCExecutionControl', 'Unknown')

        def unconnected(_, chart):
            chart.remove(chart.find("DirectedLink[@FromID='8']"))

        def convergence_priority(_, chart):
            chart.find("Branch[@BranchFlow='Converge']").set('Priority', 'UserDefined')

        cases = ((branch, 'Branch'), (numeric, 'requires BOOL'), (execution, 'CurrentActive'),
                 (unconnected, 'unconnected'), (convergence_priority, 'requires a divergent selection branch'))
        for edit, problem in cases:
            with self.subTest(edit=edit.__name__):
                engine = self.engine(edit)
                self.assertTrue(any(problem in message for message in engine.blockers), engine.blockers)

    def test_simultaneous_paths_join_after_each_final_step_runs(self):
        engine = self.checked(sample=PARALLEL_SAMPLE)
        memory = engine.memory
        routine = engine.project.routines['mainprogram/parallel']
        memory.write('StartRequest', True)
        memory.write('Release', True)
        for steps, left, right in [
            (('2', '5'), 0, 0), (('2', '5'), 0, 1), (('2', '5'), 0, 2),
            (('4', '5'), 0, 3), (('4', '5'), 1, 4),
        ]:
            engine.step(10)
            self.assertEqual(engine.sequential_charts.active_steps(routine), steps)
            self.assertIsNone(engine.sequential_charts.active(routine))
            self.assertEqual((memory.read('LeftPasses'), memory.read('RightPasses')), (left, right))
            self.assertFalse(any(entry['number'] == '7' and entry.get('language') == 'SFC'
                                 for entry in engine.trace))
        engine.step(10)
        self.assertEqual(engine.sequential_charts.active_steps(routine), ('8',))
        self.assertFalse(memory.read('LeftReady.X'))
        self.assertFalse(memory.read('RightReady.X'))
        self.assertFalse(memory.read('LeftAction.A'))
        self.assertFalse(memory.read('RightAction.A'))
        self.assertTrue(memory.read('AfterJoin.X'))
        self.assertEqual((memory.read('LeftPasses'), memory.read('RightPasses')), (1, 4))

    def test_convergence_choice_waits_for_both_lanes_and_evaluates_once(self):
        for mode in ('CurrentActive', 'UntilFalse'):
            with self.subTest(mode=mode):
                def configure(controller, _):
                    controller.set('SFCExecutionControl', mode)

                engine = self.checked(configure, sample=JOIN_CHOICE_SAMPLE)
                memory, charts = engine.memory, engine.sequential_charts
                routine = engine.project.routines['mainprogram/joinchoice']
                memory.write('StartRequest', True)
                engine.step(10)
                self.assertNotIn('13', charts.step_through_targets(routine))
                for _ in range(6):
                    engine.step(10)
                self.assertEqual(charts.active_steps(routine), ('4', '5'))
                transitions = [(row['number'], row['power']) for row in engine.trace if row['language'] == 'SFC']
                self.assertEqual(transitions, [('9', False), ('13', False)])
                self.assertEqual(charts.step_through_targets(routine), ('9', '13'))
                memory.write('StartRequest', False)
                memory.write('Release', True)
                memory.write('RepeatRequest', True)
                engine.step(10)
                self.assertEqual(charts.active_steps(routine), ('2', '5'))
                self.assertTrue(any(row['number'] == '9' and row['power'] for row in engine.trace))
                self.assertFalse(any(row['number'] == '13' for row in engine.trace))

    def test_user_defined_join_selection_changes_first_choice(self):
        def priority(_, chart):
            select = chart.find("Branch[@ID='40']")
            select.set('Priority', 'UserDefined')
            select[:] = reversed(select)

        engine = self.checked(priority, sample=JOIN_CHOICE_SAMPLE)
        for name in ('StartRequest', 'Release', 'RepeatRequest'):
            engine.memory.write(name, True)
        for _ in range(6):
            engine.step(10)
        self.assertTrue(engine.memory.read('Complete.X'))
        self.assertEqual([(row['number'], row['power']) for row in engine.trace], [('13', True)])

    def test_step_through_can_select_ready_join_alternative(self):
        engine = self.checked(sample=JOIN_CHOICE_SAMPLE)
        memory, charts = engine.memory, engine.sequential_charts
        routine = engine.project.routines['mainprogram/joinchoice']
        memory.write('StartRequest', True)
        for _ in range(6):
            engine.step(10)
        charts.request_step_through(routine, '13')
        engine.step(10)
        self.assertFalse(memory.read('Release'))
        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual([(row['number'], row.get('step_through')) for row in engine.trace],
                         [('9', None), ('13', True)])

    def test_parallel_loop_reenters_same_split_without_rechecking_original_entry(self):
        for mode in ('CurrentActive', 'UntilFalse'):
            with self.subTest(mode=mode):
                def configure(controller, _):
                    controller.set('SFCExecutionControl', mode)
                engine = self.checked(configure, sample=PARALLEL_SAMPLE)
                memory, charts = engine.memory, engine.sequential_charts
                routine = engine.project.routines['mainprogram/parallel']
                for name in ('StartRequest', 'Release', 'RepeatRequest'):
                    memory.write(name, True)
                engine.step(10)
                memory.write('StartRequest', False)
                for _ in range(8):
                    engine.step(10)
                    if any(row['number'] == '9' and row['power'] for row in engine.trace):
                        break
                self.assertEqual(charts.active_steps(routine), ('2', '5'))
                self.assertFalse(memory.read('Waiting.X'))
                self.assertFalse(memory.read('AfterJoin.X'))
                self.assertFalse(memory.read('Complete.X'))
                self.assertEqual(sum(row['number'] == '9' and row['power'] for row in engine.trace), 1)
                memory.write('RepeatRequest', False)
                for _ in range(8):
                    engine.step(10)
                self.assertTrue(memory.read('Complete.X'))

    def test_top_level_join_can_return_directly_to_a_split_and_apply_lane_force(self):
        def configure(_, chart):
            chart.find("DirectedLink[@FromID='7']").set('ToID', '10')
            for identity in ('8', '40', '9', '13', '14'):
                chart.remove(chart.find(f"*[@ID='{identity}']"))
            for identity in ('8', '41', '42', '9', '13'):
                chart.remove(chart.find(f"DirectedLink[@FromID='{identity}']"))

        engine = self.checked(configure, sample=PARALLEL_SAMPLE)
        memory, charts = engine.memory, engine.sequential_charts
        routine = engine.project.routines['mainprogram/parallel']
        memory.write('StartRequest', True)
        memory.write('Release', True)
        for _ in range(5):
            engine.step(10)
        self.assertEqual(charts.active_steps(routine), ('4', '5'))
        charts.forces_enabled = True
        engine.step(10)
        self.assertEqual(charts.active_steps(routine), ('5',))
        self.assertEqual(charts.held_steps(routine), ('2',))
        self.assertFalse(memory.read('LeftReady.X'))
        self.assertEqual(charts.forces[routine.key], {'2': False})

    def test_nested_split_rejects_an_entry_from_outside_its_lane(self):
        def invalid(_, chart):
            chart.find("DirectedLink[@FromID='9']").set('ToID', '30')
            chart.remove(chart.find("Stop[@ID='10']"))

        engine = self.engine(invalid, sample=NESTED_SAMPLE)
        self.assertIn('entries must stay in the same owning lane', ' '.join(engine.blockers))

    def test_simultaneous_join_waits_for_condition_and_keeps_both_positions_on_run(self):
        engine = self.checked(sample=PARALLEL_SAMPLE)
        memory = engine.memory
        routine = engine.project.routines['mainprogram/parallel']
        memory.write('StartRequest', True)
        for _ in range(6):
            engine.step(10)
        self.assertEqual(engine.sequential_charts.active_steps(routine), ('4', '5'))
        self.assertEqual((memory.read('LeftPasses'), memory.read('RightPasses')), (2, 5))
        self.assertTrue(any(entry['number'] == '7' and not entry['power'] for entry in engine.trace
                            if entry.get('language') == 'SFC'))
        engine.enter_run()
        self.assertEqual(engine.sequential_charts.active_steps(routine), ('4', '5'))
        memory.write('Release', True)
        engine.step(10)
        self.assertEqual(engine.sequential_charts.active_steps(routine), ('4', '5'))
        engine.step(10)
        self.assertEqual(engine.sequential_charts.active_steps(routine), ('8',))

    def test_saved_path_force_leaves_sibling_running_and_releases_on_disable(self):
        for mode in ('CurrentActive', 'UntilFalse'):
            with self.subTest(mode=mode):
                def configure(controller, chart):
                    controller.set('SFCExecutionControl', mode)
                    chart.find("Transition[@ID='7']").set('Force', 'true')

                engine = self.checked(configure, sample=PARALLEL_SAMPLE)
                charts, memory = engine.sequential_charts, engine.memory
                routine = engine.project.routines['mainprogram/parallel']
                self.assertEqual(charts.forces[routine.key], {'2': False, '7': True})
                charts.forces_enabled = True
                memory.write('StartRequest', True)
                for _ in range(4):
                    engine.step(10)
                self.assertEqual(charts.active_steps(routine), ('5',))
                self.assertEqual(charts.held_steps(routine), ('2',))
                self.assertFalse(memory.read('LeftDelay.X'))
                self.assertEqual(memory.read('LeftDelay.T'), 0)
                self.assertGreater(memory.read('RightPasses'), 0)
                self.assertFalse(memory.read('Complete.X'))
                self.assertFalse(any(entry['number'] == '7' for entry in engine.trace))

                engine.enter_run()
                self.assertEqual(charts.held_steps(routine), ('2',))
                charts.forces_enabled = False
                memory.write('Release', True)
                engine.step(10)
                self.assertEqual(charts.active_steps(routine), ('2', '5'))
                self.assertEqual(charts.held_steps(routine), ())
                self.assertEqual(memory.read('LeftDelay.T'), 0)
                charts.forces_enabled = True
                for _ in range(5):
                    engine.step(10)
                self.assertTrue(memory.read('Complete.X'))

    def test_all_paths_held_resume_without_rechecking_the_fork(self):
        def configure(_, chart):
            chart.find(".//Leg[@ID='12']").set('Force', 'false')

        engine = self.checked(configure, sample=PARALLEL_SAMPLE)
        charts, memory = engine.sequential_charts, engine.memory
        routine = engine.project.routines['mainprogram/parallel']
        charts.forces_enabled = True
        memory.write('StartRequest', True)
        engine.step(10)
        memory.write('StartRequest', False)
        engine.step(10)
        self.assertEqual(charts.active_steps(routine), ())
        self.assertEqual(charts.held_steps(routine), ('2', '5'))
        self.assertFalse(memory.read('Waiting.X'))
        self.assertEqual(memory.read('RightPasses'), 0)
        charts.forces_enabled = False
        engine.step(10)
        self.assertEqual(charts.active_steps(routine), ('2', '5'))
        self.assertEqual(memory.read('RightPasses'), 1)
        self.assertEqual(charts.held_steps(routine), ())

    def test_step_through_releases_only_the_target_held_path(self):
        def configure(_, chart):
            chart.find(".//Leg[@ID='12']").set('Force', 'false')

        engine = self.checked(configure, sample=PARALLEL_SAMPLE)
        charts, memory = engine.sequential_charts, engine.memory
        routine = engine.project.routines['mainprogram/parallel']
        charts.forces_enabled = True
        memory.write('StartRequest', True)
        engine.step(10)
        self.assertEqual(charts.step_through_targets(routine), ('2', '5'))
        with self.assertRaisesRegex(ModelError, 'eligible transition'):
            charts.request_step_through(routine, '7')
        charts.request_step_through(routine, '2')
        with self.assertRaisesRegex(ModelError, 'already queued'):
            charts.request_step_through(routine, '5')
        engine.step(10)
        self.assertEqual(charts.active_steps(routine), ('2',))
        self.assertEqual(charts.held_steps(routine), ('5',))
        self.assertTrue(charts.forces_enabled)
        self.assertIsNone(charts.pending_step_through(routine))
        self.assertEqual(memory.read('LeftDelay.T'), 0)
        self.assertFalse(memory.read('RightReady.X'))

    def test_runtime_edits_can_replace_and_remove_saved_transition_forces(self):
        engine = self.checked(sample=PRIORITY_SAMPLE)
        charts, memory = engine.sequential_charts, engine.memory
        routine = engine.project.routines['mainprogram/prioritysequence']
        charts.forces_enabled = True
        charts.set_force(routine, '3', None)
        charts.set_force(routine, '2', False)
        charts.set_force(routine, '1', True)
        memory.write('AllowRight', False)
        memory.write('AllowLeft', False)
        engine.step(10)
        self.assertTrue(memory.read('LeftSelected.X'))
        self.assertFalse(routine.diagram['nodes']['3']['force'])
        self.assertTrue(routine.diagram['nodes']['2']['force'])
        self.assertNotIn('force', routine.diagram['nodes']['1'])

    def test_remove_one_held_path_force_keeps_others_installed(self):
        engine = self.checked(sample=PARALLEL_SAMPLE)
        charts, memory = engine.sequential_charts, engine.memory
        routine = engine.project.routines['mainprogram/parallel']
        with self.assertRaisesRegex(ModelError, 'FALSE for a path'):
            charts.set_force(routine, '5', True)
        with self.assertRaisesRegex(ModelError, 'target must be'):
            charts.set_force(routine, '4', False)
        charts.forces_enabled = True
        charts.set_force(routine, '5', False)
        memory.write('StartRequest', True)
        engine.step(10)
        self.assertEqual(charts.held_steps(routine), ('2', '5'))
        charts.set_force(routine, '2', None)
        self.assertEqual(charts.step_through_targets(routine), ('5',))
        engine.step(10)
        self.assertEqual(charts.active_steps(routine), ('2',))
        self.assertEqual(charts.held_steps(routine), ('5',))
        self.assertEqual(memory.read('LeftDelay.T'), 0)
        self.assertTrue(charts.forces_enabled)

    def test_step_through_is_consumed_on_first_visit_even_within_until_false(self):
        def create_loop(controller, chart):
            controller.set('SFCExecutionControl', 'UntilFalse')
            chart.find("DirectedLink[@FromID='5']").set('ToID', '4')
            chart.remove(chart.find("Stop[@ID='6']"))

        engine = self.checked(create_loop, sample=UNTIL_FALSE_SAMPLE)
        charts, memory = engine.sequential_charts, engine.memory
        routine = next(iter(engine.project.routines.values()))
        memory.write('StartRequest', True)
        engine.step(10)
        self.assertEqual(charts.step_through_targets(routine), ('5',))
        charts.request_step_through(routine, '5')
        engine.step(10)
        rows = [row for row in engine.trace if row['language'] == 'SFC' and row['number'] == '5']
        self.assertEqual([(row['power'], row.get('step_through')) for row in rows],
                         [(True, True), (False, None)])
        self.assertIsNone(charts.pending_step_through(routine))
        engine.step(10)
        self.assertFalse(any(row.get('step_through') for row in engine.trace))

    def test_step_through_expires_when_a_higher_priority_transition_wins(self):
        engine = self.checked(sample=PRIORITY_SAMPLE)
        charts = engine.sequential_charts
        routine = engine.project.routines['mainprogram/prioritysequence']
        for tag in ('AllowLeft', 'AllowCenter', 'AllowRight'):
            engine.memory.write(tag, False)
        engine.step(10)
        charts.request_step_through(routine, '2')
        engine.memory.write('AllowRight', True)
        engine.step(10)
        self.assertTrue(engine.memory.read('RightSelected.X'))
        self.assertIsNone(charts.pending_step_through(routine))
        self.assertFalse(any(row.get('step_through') for row in engine.trace))

    def test_step_through_rolls_back_with_chart_fault_and_can_retry(self):
        def configure(_, chart):
            line = chart.find(".//Action[@Operand='RightAction']//Line")
            line.text = 'RightPasses := 1 / RightPasses;'

        engine = self.checked(configure, sample=PARALLEL_SAMPLE)
        charts, memory = engine.sequential_charts, engine.memory
        routine = engine.project.routines['mainprogram/parallel']
        memory.write('StartRequest', True)
        engine.step(10)
        charts.request_step_through(routine, '3')
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertEqual(charts.active_steps(routine), ('2', '5'))
        self.assertEqual(charts.pending_step_through(routine), '3')
        memory.write('RightPasses', 1)
        engine.step(10)
        self.assertEqual(charts.active_steps(routine), ('4', '5'))
        self.assertIsNone(charts.pending_step_through(routine))

    def test_chart_reset_clears_pending_paths(self):
        engine = self.checked(
            lambda _, chart: chart.find(".//Leg[@ID='11']").set('Force', 'false'),
            sample=NESTED_STOPS_SAMPLE)
        charts, memory = engine.sequential_charts, engine.memory
        routine = engine.project.routines['mainprogram/nestedstops']
        charts.forces_enabled = True
        memory.write('StartRequest', True)
        engine.step(10)
        self.assertEqual(charts.held_steps(routine), ('2',))
        memory.write('StartRequest', False)
        memory.write('ResetRequest', True)
        engine.step(10)
        self.assertEqual(charts.held_steps(routine), ())
        self.assertTrue(memory.read('Waiting.X'))
        self.assertFalse(memory.read('SlowPath.X'))

    def test_invalid_path_force_values_and_placements_are_rejected(self):
        for sample, leg_id, value in ((PARALLEL_SAMPLE, '11', 'true'),
                                      (PARALLEL_SAMPLE, '21', 'false'),
                                      (PRIORITY_SAMPLE, '31', 'false')):
            with self.subTest(sample=sample.name, leg=leg_id, value=value):
                engine = self.engine(
                    lambda _, chart: chart.find(f".//Leg[@ID='{leg_id}']").set('Force', value),
                    sample=sample)
                self.assertIn('simultaneous divergence leg', ' '.join(engine.blockers))

    def test_parallel_scan_rolls_back_earlier_path_when_later_action_faults(self):
        def fault(_, chart):
            chart.find(".//Action[@Operand='RightAction']//Line").text = 'RightPasses := 1 / RightPasses;'

        engine = self.checked(fault, sample=PARALLEL_SAMPLE)
        memory = engine.memory
        routine = engine.project.routines['mainprogram/parallel']
        memory.write('StartRequest', True)
        memory.write('RightPasses', 1)
        for _ in range(4):
            engine.step(10)
        memory.write('RightPasses', 0)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertEqual(engine.sequential_charts.active_steps(routine), ('4', '5'))
        self.assertEqual((engine.scan_count, memory.read('LeftPasses'), memory.read('RightPasses')), (4, 0, 0))
        self.assertFalse(memory.read('LeftAction.A'))
        memory.write('RightPasses', 1)
        engine.step(10)
        self.assertEqual((engine.scan_count, memory.read('LeftPasses'), memory.read('RightPasses')), (5, 1, 1))

    def test_parallel_chart_rejects_crossing_into_other_path(self):
        def cross(_, chart):
            chart.find("DirectedLink[@FromID='3']").set('ToID', '5')

        blocked = self.engine(cross, sample=PARALLEL_SAMPLE)
        self.assertTrue(any('disjoint steps' in problem for problem in blocked.blockers), blocked.blockers)

    def test_parallel_chart_rejects_initial_step_inside_one_path(self):
        def initial_inside(_, chart):
            chart.find("Step[@ID='0']").set('InitialStep', 'false')
            chart.find("Step[@ID='2']").set('InitialStep', 'true')

        blocked = self.engine(initial_inside, sample=PARALLEL_SAMPLE)
        self.assertTrue(any('initial step must be outside' in problem for problem in blocked.blockers), blocked.blockers)
