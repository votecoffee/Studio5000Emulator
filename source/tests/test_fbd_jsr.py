"""FBD JSR admission, cross-language calls and reached parameter transfers."""
import copy
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as E

from logixlab.model import ModelError, Project
from logixlab.routine_edits import record_revision
from logixlab.runtime import Engine


SAMPLES = Path(__file__).resolve().parents[1] / 'samples'
MAIN = 'MainProgram/MainRoutine'


class FunctionBlockCallTests(unittest.TestCase):
    def engine(self, mutate=None, *, sample='FBDCallLab', routine=''):
        source = SAMPLES / (sample + '.L5X')
        mode = 'routine' if routine else 'project'
        if mutate is None:
            return Engine(Project(source), mode, routine)
        root = E.parse(source)
        mutate(root)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'caller.L5X'
            root.write(path, encoding='utf-8', xml_declaration=True)
            return Engine(Project(path), mode, routine)

    @staticmethod
    def call_trace(engine):
        return [(visit['number'], visit['power']) for visit in engine.trace if visit.get('detail') == 'JSR'
                and visit.get('language') == 'FBD']

    def test_enabled_caller_copies_inputs_and_return_and_visits_nested_ladder(self):
        for routine in ('', MAIN):
            with self.subTest(routine=routine):
                engine = self.engine(routine=routine)
                self.assertEqual(engine.blockers, [])
                self.assertEqual(engine.project.instruction_counts['JSR'], 2)
                self.assertIn('mainprogram/computescale', engine.active)
                self.assertIn('mainprogram/countcalls', engine.active)
                self.assertEqual(engine.memory.read('CompletedCalls'), 0)
                engine.step()
                self.assertEqual(engine.memory.read('ScaledValue'), 21)
                self.assertEqual(engine.memory.read('CompletedCalls'), 1)
                self.assertEqual(self.call_trace(engine), [('10', True)])
                engine.memory.write('RawValue', 10)
                engine.memory.write('Gain', -2)
                engine.step()
                self.assertEqual(engine.memory.read('ScaledValue'), -20)
                self.assertEqual(engine.memory.read('CompletedCalls'), 2)

    def test_false_enable_skips_unknown_inputs_and_preserves_result(self):
        engine = self.engine()
        engine.step()
        engine.memory.write('ExecuteCall', False)
        key, parts, _ = engine.memory.resolve('RawValue')
        engine.memory.store(key, parts, None)
        engine.step()
        self.assertEqual(engine.memory.read('ScaledValue'), 21)
        self.assertEqual(engine.memory.read('CompletedCalls'), 1)
        self.assertEqual(self.call_trace(engine), [('10', False)])

    def test_unwired_caller_is_enabled_and_reached_fault_rolls_back_nested_writes(self):
        def edit(root):
            sheet = root.find('.//Sheet')
            sheet.remove(sheet.find('Wire'))
            routine = root.find('.//STContent')
            routine[1].text = 'JSR(CountCalls,0);'
            routine[2].text = 'Product := Sample / Factor;'
        engine = self.engine(edit)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('ExecuteCall', False)
        engine.memory.write('Gain', 0)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.read('CompletedCalls'), 0)
        self.assertEqual(engine.memory.read('ScaledValue'), 0)
        self.assertEqual(engine.calls.stack, [])
        engine.memory.write('Gain', 1)
        engine.step()
        self.assertEqual(engine.memory.read('ScaledValue'), 7)
        self.assertEqual(engine.memory.read('CompletedCalls'), 1)

    def test_parameterless_call_into_fbd_and_sfc(self):
        def route(root):
            routines = root.find('.//Routines')
            caller = E.SubElement(routines, 'Routine', Name='Route', Type='FBD')
            sheet = E.SubElement(E.SubElement(caller, 'FBDContent'), 'Sheet', Number='1')
            E.SubElement(sheet, 'JSR', ID='1', Routine='Permissive')
            E.SubElement(sheet, 'JSR', ID='2', Routine='Cycle', In='', Ret='')
        engine = self.engine(route, sample='LanguageLab', routine='MainProgram/Route')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('StartRequest', True)
        engine.step()
        self.assertTrue(engine.memory.read('StartPermissive'))
        self.assertEqual(engine.sequential_charts.active_steps(engine.project.routines['mainprogram/cycle']), ('2',))
        self.assertEqual(self.call_trace(engine), [('1', True), ('2', True)])
        revised = copy.copy(engine.project)
        record_revision(engine.project, revised, MAIN.lower(), 0)
        self.assertEqual(revised.instruction_counts['JSR'], engine.project.instruction_counts['JSR'])

    def test_direct_ladder_call_and_unknown_enable(self):
        def route(root):
            root.find('.//JSR').attrib.update(Routine='CountCalls', In='', Ret='')
        engine = self.engine(route, routine=MAIN)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('CompletedCalls'), 1)
        key, parts, _ = engine.memory.resolve('ExecuteCall')
        engine.memory.store(key, parts, None)
        with self.assertRaisesRegex(ModelError, 'JSR EnableIn is unknown'):
            engine.step()
        self.assertEqual(engine.memory.read('CompletedCalls'), 1)

    def test_call_target_parameter_pin_and_recursion_errors(self):
        for attribute, value, expected in (
            ('Routine', 'Missing', 'is missing'),
            ('Routine', 'MainRoutine', 'cannot call a main routine'),
            ('In', 'RawValue', 'counts must match'),
            ('In', 'RawValue ExecuteCall', 'types and array dimensions must match'),
            ('Ret', 'Gain ScaledValue', 'counts must match'),
            ('EnablePin', 'In', 'Invalid FBD destination pin'),
        ):
            def change(root):
                if attribute == 'EnablePin':
                    root.find('.//Wire').set('ToParam', value)
                else:
                    root.find('.//JSR').set(attribute, value)
            with self.subTest(attribute=attribute, value=value):
                self.assertIn(expected, ' '.join(self.engine(change).blockers))

        def recursive(root):
            routines = root.find('.//Routines')
            route = E.SubElement(routines, 'Routine', Name='Route', Type='FBD')
            sheet = E.SubElement(E.SubElement(route, 'FBDContent'), 'Sheet', Number='1')
            E.SubElement(sheet, 'JSR', ID='1', Routine='ComputeScale', In='RawValue Gain', Ret='ScaledValue')
            root.find('.//STContent')[2].text = 'JSR(Route,0);'
        self.assertIn('Recursive JSR/FOR cycle', ' '.join(self.engine(recursive, routine=MAIN).blockers))


if __name__ == '__main__':
    unittest.main()
