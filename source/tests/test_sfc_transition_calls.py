"""Transition calls use normal routine scans and one invocation-local EOT result."""
import copy
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'SFCTransitionCallLab.L5X'


class TransitionCallTests(unittest.TestCase):
    def lab(self, edit=None, *, mode='project', routine=''):
        path = SAMPLE
        if edit is not None:
            root = ET.parse(SAMPLE).getroot()
            edit(root)
            path = Path(self.enterContext(tempfile.TemporaryDirectory())) / SAMPLE.name
            ET.ElementTree(root).write(path, encoding='utf-8')
        return Engine(Project(path), mode=mode, routine=routine)

    def test_st_and_ladder_eot_follow_power_and_stop_at_true(self):
        engine = self.lab()
        self.assertEqual(engine.blockers, [])
        chart = engine.project.routines['mainprogram/mainroutine']
        self.assertEqual(chart.diagram['nodes']['1']['call'], ['CheckStart', '1', 'StartRequest'])
        memory = engine.memory
        engine.step(10)
        self.assertEqual(engine.sequential_charts.active(chart), '0')
        self.assertFalse(memory.read('StartResult'))
        self.assertEqual(memory.read('StChecks'), 1)
        memory.write('StartRequest', True)
        engine.step(10)
        self.assertEqual(engine.sequential_charts.active(chart), '2')
        self.assertTrue(memory.read('StartResult'))
        self.assertEqual(memory.read('StChecks'), 1)
        memory.write('FinishRequest', True)
        memory.write('Permit', False)
        engine.step(10)
        self.assertFalse(memory.read('FinishResult'))
        self.assertEqual(memory.read('LadderChecks'), 1)
        memory.write('Permit', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertTrue(memory.read('FinishResult'))
        self.assertEqual(memory.read('LadderChecks'), 1)
        result = [event for visit in engine.trace for event in visit['events']
                  if event['instruction'] == 'EOT' and event.get('transfer')]
        self.assertEqual(result[-1]['operand_samples'], [{'address':'FinishRequest','type':'BOOL','value':True}])

    def test_enabled_force_skips_transition_jsr(self):
        def force(root):
            root.find(".//Transition[@ID='1']").set('Force', 'true')

        engine = self.lab(force)
        self.assertEqual(engine.blockers, [])
        engine.sequential_charts.forces_enabled = True
        engine.step(10)
        self.assertTrue(engine.memory.read('StartResult'))
        self.assertEqual(engine.memory.read('StChecks'), 0)

    def test_direct_transition_compares_stored_lreal_infinity(self):
        def edit(root):
            tags = root.find('./Controller/Tags')
            tag = ET.SubElement(tags, 'Tag', Name='Reading', TagType='Base', DataType='LREAL')
            data = ET.SubElement(tag, 'Data', Format='Decorated')
            ET.SubElement(data, 'DataValue', DataType='LREAL', Value='0')
            content = root.find(".//Transition[@ID='1']/Condition/STContent")
            content.find('Line').text = 'Reading > 100.0L'

        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.values['reading'] = float('-inf')
        engine.step(10)
        self.assertTrue(memory.read('Waiting.X'))
        memory.values['reading'] = float('inf')
        engine.step(10)
        self.assertTrue(memory.read('Running.X'))
        self.assertTrue(memory.read('StartResult'))

    def test_direct_transition_combines_time_and_numeric_conditions(self):
        def edit(root):
            tags = root.find('./Controller/Tags')
            tag = ET.SubElement(tags, 'Tag', Name='Delay', TagType='Base', DataType='LTIME')
            data = ET.SubElement(tag, 'Data', Format='Decorated')
            ET.SubElement(data, 'DataValue', DataType='LTIME', Value='1001')
            content = root.find(".//Transition[@ID='1']/Condition/STContent")
            content.find('Line').text = '(Delay > T#1us) AND (StChecks >= 2)'

        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('StChecks', 1)
        engine.step(10)
        self.assertTrue(engine.memory.read('Waiting.X'))
        engine.memory.write('StChecks', 2)
        engine.step(10)
        self.assertTrue(engine.memory.read('Running.X'))

    def test_comments_in_transition_call_preserve_the_eot_result(self):
        def annotate(root):
            content = root.find(".//Transition[@ID='1']/Condition/STContent")
            content.find('Line').text = '// Ask the startup routine'
            ET.SubElement(content, 'Line', Number='1').text = 'JSR(CheckStart, (* one input *) 1,'
            ET.SubElement(content, 'Line', Number='2').text = '    StartRequest); // result via EOT'

        engine = self.lab(annotate)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        engine.step(10)
        self.assertTrue(memory.read('Waiting.X'))
        self.assertEqual(memory.read('StChecks'), 1)
        memory.write('StartRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Running.X'))
        self.assertTrue(memory.read('StartResult'))
        self.assertEqual(memory.read('StChecks'), 1)

    def test_nested_normal_call_cannot_complete_its_parent_transition(self):
        def edit(root):
            root.find('.//Routine[@Name="CheckStart"]/STContent/Line[@Number="2"]').text = (
                'JSR(CheckFinish,0);')
        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('StartRequest', True)
        engine.memory.write('FinishRequest', True)
        engine.step(10)
        self.assertFalse(engine.memory.read('StartResult'))
        self.assertTrue(engine.memory.read('Waiting.X'))
        self.assertEqual(engine.memory.read('StChecks'), 1)
        self.assertEqual(engine.memory.read('LadderChecks'), 1)

    def test_eot_in_normal_ladder_routine_is_noop(self):
        engine = self.lab(mode='routine', routine='mainprogram/checkfinish')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('FinishRequest', True)
        engine.step(10)
        self.assertEqual(engine.memory.read('LadderChecks'), 1)
        self.assertFalse(engine.memory.read('FinishResult'))

    def test_bad_operand_and_incompatible_jsr_fail_preflight(self):
        for new, message, site in (
            ('EOT(StChecks);', 'scalar BOOL tag', './/Routine[@Name="CheckStart"]/STContent/Line[@Number="2"]'),
            ('EOT(TRUE);', 'scalar BOOL tag', './/Routine[@Name="CheckStart"]/STContent/Line[@Number="2"]'),
            ('JSR(Missing,0);', 'is missing', './/Transition/Condition/STContent/Line'),
            ('JSR(CheckStart,0);', 'counts must match', './/Transition/Condition/STContent/Line'),
            ('JSR(MainRoutine,0);', 'cannot call a main routine', './/Transition/Condition/STContent/Line'),
            ('JSR(CheckFinish,0); Permit;', 'requires one JSR', './/Transition/Condition/STContent/Line'),
            ('// no expression', 'condition is empty', './/Transition/Condition/STContent/Line'),
            ('Permit (* open comment', 'Unclosed ST comment', './/Transition/Condition/STContent/Line'),
        ):
            with self.subTest(new=new):
                engine = self.lab(lambda root: setattr(root.find(site),'text',new))
                self.assertTrue(any(message in issue for issue in engine.blockers), engine.blockers)

    def test_recursion_through_transition_is_rejected_in_routine_mode(self):
        def edit(root):
            root.find('.//Routine[@Name="CheckStart"]/STContent/Line[@Number="2"]').text = (
                'JSR(MainRoutine,0);')
            program = root.find('.//Program')
            program.set('MainRoutineName', 'Entry')
            routines = program.find('Routines')
            entry = ET.SubElement(routines, 'Routine', Name='Entry', Type='ST')
            source = ET.SubElement(entry, 'STContent')
            ET.SubElement(source, 'Line', Number='0').text = 'JSR(MainRoutine,0);'
        engine = self.lab(edit, mode='routine', routine='mainprogram/mainroutine')
        self.assertTrue(any('Recursive JSR/FOR cycle' in issue for issue in engine.blockers),engine.blockers)

    def test_late_fault_rolls_back_chart_and_callee_writes(self):
        def edit(root):
            st = root.find('.//Routine[@Name="CheckStart"]/STContent')
            ET.SubElement(st,'Line',Number='4').text = 'StChecks := 1 / RequestedCount;'
            tags = root.find('.//Controller/Tags')
            tag = ET.SubElement(tags,'Tag',Name='RequestedCount',TagType='Base',DataType='DINT')
            data = ET.SubElement(tag,'Data',Format='Decorated')
            ET.SubElement(data,'DataValue',DataType='DINT',Value='0')
        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        before = copy.deepcopy((engine.memory.values, engine.time_ms, engine.sequential_charts.positions))
        with self.assertRaisesRegex(ModelError,'zero'):
            engine.step(10)
        self.assertEqual((engine.memory.values, engine.time_ms, engine.sequential_charts.positions),before)
        self.assertEqual(engine.calls.stack, [])
        engine.memory.write('StartRequest', True)
        engine.step(10)
        self.assertTrue(engine.memory.read('Running.X'))
