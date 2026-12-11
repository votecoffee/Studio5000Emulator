"""SFC action instructions use the normal ST solvers and qualified postscan."""
import copy
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'SFCActionInstructionsLab.L5X'


class ActionInstructionTests(unittest.TestCase):
    def lab(self, edit=None):
        path = SAMPLE
        if edit is not None:
            root = ET.parse(SAMPLE).getroot()
            edit(root, root.find('.//Action/Body/STContent'))
            path = Path(self.enterContext(tempfile.TemporaryDirectory())) / SAMPLE.name
            ET.ElementTree(root).write(path, encoding='utf-8')
        return Engine(Project(path))

    def test_direct_timer_counter_and_pulse_with_automatic_postscan(self):
        engine = self.lab()
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        for name in ('DwellTimer', 'BatchCounter', 'PulseDetector'):
            self.assertFalse(memory.read(name + '.EnableIn'))
        engine.step(10)
        self.assertEqual(memory.read('DwellTimer.ACC'), 0)
        memory.write('PulseRequest', True)
        engine.step(10)
        self.assertEqual(memory.read('DwellTimer.ACC'), 10)
        self.assertEqual(memory.read('BatchCounter.ACC'), 1)
        self.assertTrue(memory.read('CyclePulse'))
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertFalse(memory.read('CyclePulse'))
        self.assertTrue(memory.read('PulseDetector.OutputBit'))
        self.assertTrue(memory.read('DwellTimer.TT'))
        self.assertEqual(memory.read('DwellTimer.ACC'), 10)
        self.assertEqual(memory.read('BatchCounter.ACC'), 1)
        for name in ('DwellTimer', 'BatchCounter', 'PulseDetector'):
            self.assertFalse(memory.read(name + '.EnableIn'))
            self.assertFalse(memory.read(name + '.EnableOut'))

    def test_nested_st_routine_uses_the_same_postscan(self):
        def edit(root, body):
            routines = root.find('.//Routines')
            routine = ET.SubElement(routines, 'Routine', Name='RunDwell', Type='ST')
            st = ET.SubElement(routine, 'STContent')
            ET.SubElement(st, 'Line', Number='0').text = 'TONR(DwellTimer);'
            body.find("Line[@Number='1']").text = 'JSR(RunDwell,0);'
        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertTrue(engine.memory.read('DwellTimer.EnableOut'))
        engine.memory.write('FinishRequest', True)
        engine.step(10)
        self.assertFalse(engine.memory.read('DwellTimer.EnableOut'))
        self.assertTrue(engine.memory.read('Complete.X'))

    def test_dont_scan_prescans_action_records_and_retains_on_exit(self):
        def edit(root, _):
            root.find('Controller').set('SFCLastScan', 'DontScan')
        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        self.assertFalse(engine.memory.read('DwellTimer.EnableIn'))
        engine.step(10)
        engine.memory.write('PulseRequest', True)
        engine.step(10)
        engine.memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(engine.memory.read('DwellTimer.EnableOut'))
        self.assertTrue(engine.memory.read('CyclePulse'))
        self.assertTrue(engine.memory.read('Complete.X'))

    def test_fault_rolls_back_timer_counter_and_one_shot_history(self):
        engine = self.lab()
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        engine.memory.write('PulseRequest', True)
        engine.memory.write('FaultDivisor', 0)
        state = lambda: (engine.memory.values, engine.time_ms, engine.sequential_charts.positions,
                         engine.last_timer, engine._st_counter_edges, engine._st_oneshot_edges)
        before = copy.deepcopy(state())
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertEqual(state(), before)
        engine.memory.write('FaultDivisor', 1)
        engine.step(10)
        self.assertEqual(engine.memory.read('PartCount'), 1)
        self.assertTrue(engine.memory.read('CyclePulse'))
        self.assertEqual(engine.memory.read('TimerElapsed'), 10)

    def test_wrong_record_and_calls_requiring_formals_block_preflight(self):
        for instruction, message in (('TONR(PartCount);', 'FBD_TIMER'),
                                     ('SBR(PartCount);', 'belongs in a called routine'),
                                     ('RET();', 'belongs in a called routine')):
            with self.subTest(instruction=instruction):
                def edit(_, body):
                    body.find("Line[@Number='1']").text = instruction
                engine = self.lab(edit)
                self.assertTrue(any('WorkAction' in item and message in item for item in engine.blockers),
                                engine.blockers)

    def test_automatic_reset_requires_a_fixed_timer_record(self):
        def edit(root, body):
            tag = root.find(".//Tag[@Name='DwellTimer']")
            tag.set('Dimensions', '2')
            data = tag.find('Data')
            record = data.find('Structure')
            data.remove(record)
            array = ET.SubElement(data, 'Array', Dimensions='2', DataType='FBD_TIMER')
            for i in range(2):
                item = ET.SubElement(array, 'Element', Index=f'[{i}]')
                item.append(copy.deepcopy(record))
            for line in body:
                line.text = line.text.replace('DwellTimer', 'DwellTimer[PartCount]')
        engine = self.lab(edit)
        self.assertTrue(any('fixed destination' in item for item in engine.blockers), engine.blockers)
