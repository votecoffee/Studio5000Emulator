"""SFC Automatic Reset executes AOI cleanup in the shared routine runtime."""

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'SFCAOIPostscanLab.L5X'


class AddOnPostscanTests(unittest.TestCase):
    def lab(self, edit=None):
        path = SAMPLE
        if edit is not None:
            root = ET.parse(SAMPLE)
            edit(root)
            path = Path(self.enterContext(tempfile.TemporaryDirectory())) / SAMPLE.name
            root.write(path, encoding='utf-8')
        return Engine(Project(path))

    def test_postscan_reuses_aoi_bindings_in_all_calling_languages(self):
        for language in ('FBD', 'RLL', 'ST'):
            with self.subTest(language=language):
                def caller(root):
                    if language == 'FBD':
                        return
                    routine = root.find(".//Routine[@Name='RunBatch']")
                    call = 'LabBatchState(Batch,NextValue,Published,Cleanups);'
                    if language == 'ST':
                        root.find('.//Program/Routines').remove(routine)
                        root.find('.//Action/Body/STContent/Line').text = call
                    else:
                        routine.set('Type', language)
                        routine.remove(routine.find('FBDContent'))
                        rungs = ET.SubElement(routine, 'RLLContent')
                        ET.SubElement(ET.SubElement(rungs, 'Rung', Number='0', Type='N'), 'Text').text = call

                engine = self.lab(caller)
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertEqual(memory.read('Cleanups'), 0)
                engine.step(10)
                self.assertTrue(memory.read('Batch.Active'))
                self.assertEqual(memory.read('Published'), 7)
                memory.write('NextValue', 9)
                memory.write('FinishRequest', True)
                engine.step(10)
                self.assertTrue(memory.read('Complete.X'))
                self.assertFalse(memory.read('Batch.EnableIn'))
                self.assertFalse(memory.read('Batch.EnableOut'))
                self.assertFalse(memory.read('Batch.Active'))
                self.assertTrue(memory.read('Batch.SawReset'))
                self.assertEqual(memory.read('Batch.StartValue'), 7)
                self.assertEqual(memory.read('Batch.LastValue'), -1)
                self.assertEqual(memory.read('Published'), 7)
                self.assertEqual(memory.read('Cleanups'), 1)
                self.assertTrue(any(visit['routine'].endswith('/Postscan') and visit['context'] == 'Batch'
                                    for visit in engine.trace))
                engine.step(10)
                self.assertEqual(memory.read('Cleanups'), 1)

    def test_optional_postscan_can_be_disabled(self):
        def disable(root):
            root.find('.//AddOnInstructionDefinition').set('ExecutePostscan', 'false')
            root.find(".//Routine[@Name='Postscan']//Line").text = 'BadOperand := TRUE;'
        engine = self.lab(disable)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        engine.memory.write('FinishRequest', True)
        engine.step(10)
        self.assertFalse(engine.memory.read('Batch.Active'))
        self.assertEqual(engine.memory.read('Cleanups'), 0)

    def test_authored_fbd_postscan_uses_normal_wires(self):
        def use_fbd(root):
            routine = root.find(".//Routine[@Name='Postscan']")
            routine.set('Type', 'FBD')
            routine.remove(routine.find('STContent'))
            sheet = ET.SubElement(ET.SubElement(routine, 'FBDContent'), 'Sheet', Number='1')
            ET.SubElement(sheet, 'IRef', ID='1', Operand='-1')
            ET.SubElement(sheet, 'ORef', ID='2', Operand='LastValue')
            ET.SubElement(sheet, 'Wire', FromID='1', ToID='2')

        engine = self.lab(use_fbd)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        engine.memory.write('FinishRequest', True)
        engine.step(10)
        self.assertFalse(engine.memory.read('Batch.Active'))
        self.assertEqual(engine.memory.read('Batch.LastValue'), -1)
        self.assertEqual(engine.memory.read('Published'), 7)

    def test_two_calls_to_the_same_subroutine_each_postscan(self):
        def call_twice(root):
            body = root.find('.//Action/Body/STContent')
            ET.SubElement(body, 'Line', Number=str(len(body))).text = body.find('Line').text

        engine = self.lab(call_twice)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        engine.memory.write('FinishRequest', True)
        engine.step(10)
        self.assertEqual(engine.memory.read('Cleanups'), 2)

    def test_nested_aoi_postscan_resolves_the_callers_inout(self):
        def wrap(root):
            definitions = root.find('.//AddOnInstructionDefinitions')
            inner = definitions.find('AddOnInstructionDefinition')
            outer = ET.SubElement(definitions, 'AddOnInstructionDefinition', Name='LabWrapper', Class='Standard')
            outer.append(deepcopy(inner.find('Parameters')))
            locals_ = ET.SubElement(outer, 'LocalTags')
            ET.SubElement(locals_, 'LocalTag', Name='Core', DataType=inner.get('Name'))
            routines = ET.SubElement(outer, 'Routines')
            logic = ET.SubElement(routines, 'Routine', Name='Logic', Type='ST')
            line = ET.SubElement(ET.SubElement(logic, 'STContent'), 'Line', Number='0')
            line.text = 'LabBatchState(Core,StartValue,LastValue,CleanupCount);'
            tag = root.find(".//Tag[@Name='Batch']")
            tag.set('DataType', 'LabWrapper')
            data = tag.find('Data')
            inner_value = data.find('Structure')
            data.remove(inner_value)
            outer_value = ET.SubElement(data, 'Structure', DataType='LabWrapper')
            for member in list(inner_value)[:4]:
                outer_value.append(deepcopy(member))
            inner_value.tag = 'StructureMember'
            inner_value.set('Name', 'Core')
            outer_value.append(inner_value)
            root.find('.//Sheet/AddOnInstruction').set('Name', 'LabWrapper')

        engine = self.lab(wrap)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        memory = engine.memory
        self.assertTrue(memory.read('Batch.Core.Active'))
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertFalse(memory.read('Batch.Core.Active'))
        self.assertTrue(memory.read('Batch.Core.SawReset'))
        self.assertEqual(memory.read('Cleanups'), 1)

    def test_invalid_enabled_postscan_is_reported_on_load(self):
        def invalidate(root):
            root.find(".//Routine[@Name='Postscan']//Line").text = 'BadOperand := TRUE;'
        engine = self.lab(invalidate)
        self.assertTrue(any('WorkAction' in item and 'Postscan' in item and 'BadOperand' in item
                            for item in engine.blockers), engine.blockers)

    def test_optional_inout_uses_guarded_postscan_in_ladder_and_fbd_calls(self):
        def use_fbd(root):
            routine = root.find(".//Routine[@Name='RunOptionalCleanup']")
            routine.set('Type', 'FBD')
            routine.remove(routine.find('RLLContent'))
            sheet = ET.SubElement(ET.SubElement(routine, 'FBDContent'), 'Sheet', Number='1')
            for identity, instance, ref in (('1', 'BoundCleanup', 'OptionalRecord'),
                                            ('2', 'UnboundCleanup', '0')):
                block = ET.SubElement(sheet, 'AddOnInstruction', ID=identity,
                                      Name='OptionalBatchCleanup', Operand=instance)
                ET.SubElement(block, 'InOutParameter', Name='Record', Argument=ref)

        for caller in (None, use_fbd):
            with self.subTest(fbd=caller is not None):
                engine = self.lab(caller)
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                engine.step(10)
                self.assertEqual(memory.read('OptionalRecord'), 7)
                self.assertFalse(memory.read('UnboundCleanup.UsedFallback'))
                memory.write('FinishRequest', True)
                engine.step(10)

                self.assertTrue(memory.read('Complete.X'))
                self.assertEqual(memory.read('OptionalRecord'), -1)
                self.assertFalse(memory.read('BoundCleanup.UsedFallback'))
                self.assertTrue(memory.read('UnboundCleanup.UsedFallback'))
                self.assertFalse(memory.read('UnboundCleanup.EnableOut'))

    def test_nullable_inout_can_be_forwarded_to_nested_aoi_postscan(self):
        def wrap(root):
            definitions = root.find('.//AddOnInstructionDefinitions')
            child = definitions.find("AddOnInstructionDefinition[@Name='OptionalBatchCleanup']")
            wrapper = ET.SubElement(definitions, 'AddOnInstructionDefinition', Name='CleanupWrapper', Class='Standard')
            wrapper.append(deepcopy(child.find('Parameters')))
            ET.SubElement(ET.SubElement(wrapper, 'LocalTags'), 'LocalTag', Name='Core', DataType=child.get('Name'))
            logic = ET.SubElement(ET.SubElement(wrapper, 'Routines'), 'Routine', Name='Logic', Type='RLL')
            rung = ET.SubElement(ET.SubElement(logic, 'RLLContent'), 'Rung', Number='0', Type='N')
            ET.SubElement(rung, 'Text').text = 'OptionalBatchCleanup(Core,Record);'
            tag = root.find(".//Tag[@Name='UnboundCleanup']")
            tag.set('DataType', 'CleanupWrapper')
            data = tag.find('Data')
            core = data.find('Structure')
            data.remove(core)
            instance = ET.SubElement(data, 'Structure', DataType='CleanupWrapper')
            for name in ('EnableIn', 'EnableOut'):
                instance.append(deepcopy(core.find(f"DataValueMember[@Name='{name}']")))
            core.tag = 'StructureMember'
            core.set('Name', 'Core')
            instance.append(core)
            root.find(".//Routine[@Name='RunOptionalCleanup']//Rung[@Number='1']/Text").text = (
                'CleanupWrapper(UnboundCleanup,0);')

        engine = self.lab(wrap)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        engine.step(10)
        self.assertFalse(memory.read('UnboundCleanup.Core.UsedFallback'))
        memory.write('FinishRequest', True)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertTrue(memory.read('UnboundCleanup.Core.UsedFallback'))
        self.assertFalse(memory.read('UnboundCleanup.Core.EnableOut'))

    def test_postscan_failure_rolls_back_actions_and_aoi_members(self):
        def fault(root):
            root.find(".//Routine[@Name='Postscan']//Line[@Number='2']").text = 'LastValue := 7 / StartValue;'
        engine = self.lab(fault)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('NextValue', 0)
        engine.step(10)
        memory.write('FinishRequest', True)
        before = deepcopy((memory.values, engine.sequential_charts.positions, memory.frames))
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step(10)
        self.assertEqual((memory.values, engine.sequential_charts.positions, memory.frames), before)
        memory.write('Batch.StartValue', 1)
        engine.step(10)
        self.assertTrue(memory.read('Complete.X'))
        self.assertEqual(memory.read('Cleanups'), 1)
