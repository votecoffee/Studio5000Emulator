"""Exercise FBD AOI pins, shared scan modes and nested reference bindings."""

import math
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'FBDAOILab.L5X'
MAIN = './Controller/Programs/Program/Routines/Routine'
TAGS = './Controller/Tags'
DEFS = './Controller/AddOnInstructionDefinitions'
BATCH_DEFINITION = DEFS + '/AddOnInstructionDefinition[@Name="LabBatch"]'

def use_indexed_inout(root, _, sheet):
    tag = root.find(TAGS + '/Tag[@Name="SharedTotal"]')
    tag.set('Dimensions', '2')
    data = tag.find('Data')
    data.remove(data.find('DataValue'))
    array = ET.SubElement(data, 'Array', DataType='DINT', Dimensions='2')
    ET.SubElement(array, 'Element', Index='[0]', Value='10')
    ET.SubElement(array, 'Element', Index='[1]', Value='20')
    sheet.find('.//InOutParameter').set('Argument', 'SharedTotal[Increment - 1]')
    sheet.find('IRef[@ID="3"]').set('Operand', 'SharedTotal[0]')


def use_nested_indexed_inout(root, _, _sheet):
    batch = root.find(BATCH_DEFINITION)
    ET.SubElement(batch.find('LocalTags'), 'LocalTag', Name='SharedSlots', DataType='DINT', Dimensions='2')
    instance = root.find(TAGS + '/Tag[@Name="Batch"]/Data/Structure')
    slots = ET.SubElement(instance, 'ArrayMember', Name='SharedSlots', DataType='DINT', Dimensions='2')
    ET.SubElement(slots, 'Element', Index='[0]', Value='10')
    ET.SubElement(slots, 'Element', Index='[1]', Value='20')
    batch.find('.//InOutParameter').set('Argument', 'SharedSlots[Increment - 1]')


def use_two_indexed_calls(root, main, sheet):
    use_indexed_inout(root, main, sheet)
    tags = root.find(TAGS)
    second = ET.fromstring(ET.tostring(tags.find('Tag[@Name="Batch"]')))
    second.set('Name', 'SecondBatch')
    tags.append(second)
    for name, initial in (('SecondIndex', '1'), ('SecondTotal', '0')):
        tag = ET.SubElement(tags, 'Tag', Name=name, DataType='DINT')
        ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                      'DataValue', DataType='DINT', Value=initial)
    node = ET.SubElement(sheet, 'AddOnInstruction', ID='11', Name='LabBatch', Operand='SecondBatch')
    ET.SubElement(node, 'InOutParameter', Name='Shared', Argument='SharedTotal[SecondIndex]')
    ET.SubElement(sheet, 'ORef', ID='22', Operand='SecondTotal')
    ET.SubElement(sheet, 'Wire', FromID='2', ToID='11', ToParam='Increment')
    ET.SubElement(sheet, 'Wire', FromID='11', FromParam='Result', ToID='22')


class FBDAOITests(unittest.TestCase):
    def lab(self, edit=None):
        if edit is None:
            return Engine(Project(SAMPLE))
        root = ET.parse(SAMPLE)
        main = root.find(MAIN)
        edit(root, main, main.find('FBDContent/Sheet'))
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / SAMPLE.name
        root.write(path, encoding='utf-8', xml_declaration=True)
        return Engine(Project(path))

    def test_nested_prescan_true_and_false_use_shared_instance_runtime(self):
        engine = self.lab()
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('Batch.Core.Count', 45)
        engine.enter_run()
        self.assertEqual(memory.read('Batch.Core.Count'), 0)
        self.assertFalse(memory.read('Batch.Core.EnableOut'))
        watched = ('Total', 'SharedTotal', 'BatchReady', 'Batch.Increment', 'Batch.Core.Count')
        for enabled, increment, expected in (
                (True, 3, (3, 13, True, 3, 3)),
                (False, 8, (-1, 13, False, 8, 3)),
                (True, -1, (2, 12, False, -1, 2))):
            memory.write('RunBatch', enabled)
            memory.write('Increment', increment)
            engine.step(10)
            self.assertEqual(tuple(memory.read(ref) for ref in watched), expected)
        self.assertEqual(memory.read('Batch.SlotTotals'), [0, 0, 0, 2])
        self.assertEqual(memory.read('Batch.PriorSlotTotal'), 3)
        self.assertEqual(engine.addons.instances['Batch.Core']['definition'], 'LabAccumulate')
        self.assertIn(('AOI:LabBatch/Logic', 'Batch', 'FBD'),
                      [(row['routine'], row['context'], row['language']) for row in engine.trace])

    def test_ladder_and_st_can_call_an_fbd_definition(self):
        for kind in ('RLL', 'ST'):
            def edit(_, main, sheet):
                main.set('Type', kind)
                main.remove(main.find('FBDContent'))
                call = 'LabBatch(Batch,Increment,Total,SharedTotal);'
                if kind == 'RLL':
                    rung = ET.SubElement(ET.SubElement(main, 'RLLContent'), 'Rung', Number='0', Type='N')
                    ET.SubElement(rung, 'Text').text = call
                else:
                    ET.SubElement(ET.SubElement(main, 'STContent'), 'Line', Number='0').text = call
            with self.subTest(kind=kind):
                engine = self.lab(edit)
                self.assertEqual(engine.blockers, [])
                engine.step(10)
                self.assertEqual(engine.memory.read('Total'), 3)
                self.assertEqual(engine.memory.read('SharedTotal'), 13)

    def test_unwired_enable_runs_and_an_optional_feedback_input_uses_prior_value(self):
        def edit(root, _, sheet):
            sheet.remove(sheet.find('Wire[@ToParam="EnableIn"]'))
            params = root.find(DEFS + '/AddOnInstructionDefinition[@Name="LabBatch"]/Parameters')
            ET.SubElement(params, 'Parameter', Name='Previous', DataType='DINT', Usage='Input')
            ET.SubElement(sheet, 'FeedbackWire', FromID='10', FromParam='result', ToID='10', ToParam='previous')
        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('RunBatch', False)
        engine.step(10)
        self.assertTrue(engine.memory.read('BatchReady'))
        engine.step(10)
        self.assertEqual(engine.memory.read('Batch.Previous'), 3)
        self.assertEqual(engine.memory.read('Total'), 6)

    def test_numeric_wires_convert_aoi_inputs_outputs_and_feedback(self):
        def change_wire_types(root, _, sheet):
            for name in ('Increment', 'Total'):
                tag = root.find(TAGS + f'/Tag[@Name="{name}"]')
                tag.set('DataType', 'REAL')
                tag.find('Data/DataValue').set('DataType', 'REAL')
            params = root.find(BATCH_DEFINITION + '/Parameters')
            ET.SubElement(params, 'Parameter', Name='Previous', DataType='REAL', Usage='Input')
            ET.SubElement(sheet, 'FeedbackWire', FromID='10', FromParam='Result', ToID='10', ToParam='Previous')

        engine = self.lab(change_wire_types)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        watched = ('Batch.Increment', 'Batch.Previous', 'Total', 'SharedTotal', 'Batch.Core.Count')
        memory.write('Increment', 2.5)
        engine.step(10)
        self.assertEqual(tuple(memory.read(name) for name in watched), (2, 0.0, 2.0, 12, 2))
        self.assertIs(type(memory.read('Total')), float)

        memory.write('Increment', 2147483648.0)
        with self.assertRaisesRegex(ModelError, 'FBD wire to Batch.Increment: DINT overflow'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(tuple(memory.read(name) for name in watched), (2, 0.0, 2.0, 12, 2))

        memory.write('Increment', 3.5)
        engine.step(10)
        self.assertEqual(tuple(memory.read(name) for name in watched), (4, 2.0, 6.0, 16, 6))
        self.assertIs(type(memory.read('Batch.Previous')), float)

    def test_temporal_wires_convert_across_nested_aoi_inputs_and_outputs(self):
        def edit(root, _, sheet):
            batch = root.find(BATCH_DEFINITION)
            core = root.find(DEFS + '/AddOnInstructionDefinition[@Name="LabAccumulate"]')
            for definition, dtype in ((batch, 'LTIME'), (core, 'TIME')):
                params = definition.find('Parameters')
                for name, usage in (('DelayIn', 'Input'), ('DelayOut', 'Output')):
                    ET.SubElement(params, 'Parameter', Name=name, DataType=dtype, Usage=usage)
            logic = core.find('./Routines/Routine[@Name="Logic"]/STContent')
            ET.SubElement(logic, 'Line', Number='4').text = 'DelayOut := DelayIn;'
            inner = batch.find('./Routines/Routine[@Name="Logic"]/FBDContent/Sheet')
            for graph, source, dest in ((sheet, 'RequestedDelay', 'PublishedDelay'),
                                        (inner, 'DelayIn', 'DelayOut')):
                ET.SubElement(graph, 'IRef', ID='71', Operand=source)
                ET.SubElement(graph, 'ORef', ID='72', Operand=dest)
                ET.SubElement(graph, 'Wire', FromID='71', ToID='10', ToParam='DelayIn')
                ET.SubElement(graph, 'Wire', FromID='10', FromParam='DelayOut', ToID='72')
            for name, dtype, value in (('RequestedDelay', 'LTIME', '25001000'),
                                       ('PublishedDelay', 'TIME32', '0')):
                tag = ET.SubElement(root.find(TAGS), 'Tag', Name=name, DataType=dtype, TagType='Base')
                ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                              'DataValue', DataType=dtype, Value=value)

        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        engine.step(10)
        lookup = ('PublishedDelay', 'Batch.DelayIn', 'Batch.Core.DelayIn', 'Batch.DelayOut')
        self.assertEqual(tuple(memory.read(name, allow_time=True) for name in lookup),
                         (25001, 25001000, 25001, 25001000))
        memory.write('RequestedDelay', 32002000)
        engine.step(10)
        self.assertEqual(memory.read('PublishedDelay', allow_time=True), 32002)

        for delay, diagnostic in ((32002001, 'would discard fractional ticks'),
                                  (2147483648000, 'TIME32 requires exact ticks')):
            with self.subTest(delay=delay):
                memory.write('RequestedDelay', delay)
                with self.assertRaisesRegex(ModelError, diagnostic):
                    engine.step(10)
                self.assertEqual(engine.scan_count, 2)
                self.assertEqual(tuple(memory.read(name, allow_time=True) for name in lookup),
                                 (32002, 32002000, 32002, 32002000))

    def test_fbd_aoi_can_read_and_write_fixed_bits_of_local_integer_tags(self):
        def edit(root, _, _sheet):
            batch = root.find(BATCH_DEFINITION)
            ET.SubElement(batch.find('LocalTags'), 'LocalTag', Name='Flags', DataType='DINT')
            sheet = batch.find('./Routines/Routine[@Name="Logic"]/FBDContent/Sheet')
            ET.SubElement(sheet, 'IRef', ID='71', Operand='Flags.0')
            ET.SubElement(sheet, 'Function', ID='72', Type='BNOT_F')
            ET.SubElement(sheet, 'Wire', FromID='71', ToID='72', ToParam='In')
            ET.SubElement(sheet, 'ORef', ID='73', Operand='Flags.2')
            ET.SubElement(sheet, 'Wire', FromID='72', FromParam='Out', ToID='73')

        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('Batch.Flags', 8)
        engine.step(10)
        self.assertEqual(memory.read('Batch.Flags'), 12)
        memory.write('Batch.Flags.0', True)
        engine.step(10)
        self.assertEqual(memory.read('Batch.Flags'), 9)

    def test_fbd_aoi_reads_exact_wide_integer_literals(self):
        def edit(root, _, _sheet):
            batch = root.find(BATCH_DEFINITION)
            ET.SubElement(batch.find('LocalTags'), 'LocalTag', Name='WideValue', DataType='LINT')
            sheet = batch.find('./Routines/Routine[@Name="Logic"]/FBDContent/Sheet')
            ET.SubElement(sheet, 'IRef', ID='71', Operand='9007199254740993L')
            ET.SubElement(sheet, 'ORef', ID='72', Operand='WideValue')
            ET.SubElement(sheet, 'Wire', FromID='71', ToID='72')

        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('Batch.WideValue'), 9007199254740993)

    def test_nested_fbd_aoi_passes_time_members_by_reference(self):
        for indexed in (False, True):
            with self.subTest(indexed=indexed):
                def edit(root, _, _sheet):
                    batch = root.find(BATCH_DEFINITION)
                    ET.SubElement(batch.find('LocalTags'), 'LocalTag',
                                  Name='DelaySlots', DataType='TIME', Dimensions='3')
                    core = root.find(DEFS + '/AddOnInstructionDefinition[@Name="LabAccumulate"]')
                    ET.SubElement(core.find('Parameters'), 'Parameter', Name='Delay',
                                  DataType='TIME', Usage='InOut', Required='true')
                    logic = core.find('./Routines/Routine[@Name="Logic"]/STContent')
                    ET.SubElement(logic, 'Line', Number='4').text = 'Delay := T#25001us;'
                    call = batch.find('.//AddOnInstruction')
                    index = 'Increment - 1' if indexed else '1'
                    ET.SubElement(call, 'InOutParameter', Name='Delay', Argument=f'DelaySlots[{index}]')

                engine = self.lab(edit)
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                for index in range(3):
                    memory.write(f'Batch.DelaySlots[{index}]', 0)
                memory.write('Increment', 2)
                engine.step(10)
                self.assertEqual(memory.read('Batch.DelaySlots[1]', allow_time=True), 25001)
                self.assertEqual(memory.read('Batch.DelaySlots[0]', allow_time=True), 0)
                memory.write('Increment', 1)
                engine.step(10)
                self.assertEqual(memory.read('Batch.DelaySlots[0]', allow_time=True),
                                 25001 if indexed else 0)
                if indexed:
                    memory.write('Increment', 4)
                    with self.assertRaisesRegex(ModelError, 'Array index outside bounds'):
                        engine.step(10)
                    self.assertEqual(engine.scan_count, 2)
                    self.assertEqual(memory.read('Batch.DelaySlots[2]', allow_time=True), 0)
                    memory.write('Increment', 3)
                    engine.step(10)
                    self.assertEqual(memory.read('Batch.DelaySlots[2]', allow_time=True), 25001)

    def test_nested_fbd_aoi_wires_forward_floating_exceptions(self):
        def edit(root, _, sheet):
            batch = root.find(BATCH_DEFINITION)
            core = root.find(DEFS + '/AddOnInstructionDefinition[@Name="LabAccumulate"]')
            ET.SubElement(batch.find('Parameters'), 'Parameter', Name='Signal', DataType='LREAL', Usage='Input')
            ET.SubElement(batch.find('Parameters'), 'Parameter', Name='Forwarded', DataType='REAL', Usage='Output')
            ET.SubElement(core.find('Parameters'), 'Parameter', Name='Signal', DataType='REAL', Usage='Input')
            inner = batch.find('./Routines/Routine[@Name="Logic"]/FBDContent/Sheet')
            ET.SubElement(inner, 'IRef', ID='71', Operand='Signal')
            ET.SubElement(inner, 'Wire', FromID='71', ToID='10', ToParam='Signal')
            ET.SubElement(inner, 'ORef', ID='72', Operand='Forwarded')
            ET.SubElement(inner, 'Wire', FromID='71', ToID='72')
            for name in ('IncomingSignal', 'PublishedSignal'):
                tag = ET.SubElement(root.find(TAGS), 'Tag', Name=name, DataType='REAL', TagType='Base')
                ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                              'DataValue', DataType='REAL', Value='0')
            ET.SubElement(sheet, 'IRef', ID='71', Operand='IncomingSignal')
            ET.SubElement(sheet, 'Wire', FromID='71', ToID='10', ToParam='Signal')
            ET.SubElement(sheet, 'ORef', ID='72', Operand='PublishedSignal')
            ET.SubElement(sheet, 'Wire', FromID='10', FromParam='Forwarded', ToID='72')

        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        for value in (math.inf, -math.inf, math.nan, 1.25):
            with self.subTest(value=value):
                if math.isfinite(value):
                    memory.write('IncomingSignal', value)
                else:
                    memory.write_floating_exception('IncomingSignal', value)
                engine.step(10)
                for ref in ('Batch.Signal', 'Batch.Core.Signal', 'PublishedSignal'):
                    actual = memory.read(ref)
                    if math.isnan(value):
                        self.assertTrue(math.isnan(actual), ref)
                    else:
                        self.assertEqual(actual, value, ref)

    def test_disabled_call_without_a_false_routine_still_updates_pins(self):
        def edit(root, _main, _sheet):
            root.find(DEFS + '/AddOnInstructionDefinition[@Name="LabBatch"]').set('ExecuteEnableInFalse', 'false')
        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        engine.memory.write('RunBatch', False)
        engine.memory.write('Increment', 4)
        engine.step(10)
        self.assertEqual(engine.memory.read('Batch.Increment'), 4)
        self.assertEqual(engine.memory.read('Total'), 3)
        self.assertEqual(engine.memory.read('SharedTotal'), 13)
        self.assertFalse(engine.memory.read('BatchReady'))

    def test_fault_rolls_back_wired_inputs_local_state_and_inout_writes(self):
        def edit(root, _, sheet):
            # The last ORef targets a bit in an omitted DINT array element.
            tags = root.find(TAGS)
            tag = ET.SubElement(tags, 'Tag', Name='ReadyWords', DataType='DINT', Dimensions='1')
            data = ET.SubElement(tag, 'Data', Format='Decorated')
            ET.SubElement(data, 'Array', DataType='DINT', Dimensions='1')
            sheet.find('ORef[@ID="21"]').set('Operand', 'ReadyWords[0].0')
        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        with self.assertRaisesRegex(ModelError, 'Unknown'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 0)
        self.assertEqual(engine.memory.read('SharedTotal'), 10)
        self.assertEqual(engine.memory.read('Batch.Core.Count'), 0)
        self.assertFalse(engine.memory.read('Batch.EnableIn'))
        self.assertEqual(engine.memory.read('Batch.Increment'), 0)

    def test_fbd_body_rejects_an_indirect_ladder_inout_binding(self):
        def edit(root, main, _):
            root.find(TAGS + '/Tag[@Name="Increment"]/Data/DataValue').set('Value', '1')
            tag = root.find(TAGS + '/Tag[@Name="SharedTotal"]')
            tag.set('Dimensions', '2')
            data = tag.find('Data')
            data.remove(data.find('DataValue'))
            array = ET.SubElement(data, 'Array', DataType='DINT', Dimensions='2')
            ET.SubElement(array, 'Element', Index='[0]', Value='10')
            ET.SubElement(array, 'Element', Index='[1]', Value='20')
            main.set('Type', 'RLL')
            main.remove(main.find('FBDContent'))
            rung = ET.SubElement(ET.SubElement(main, 'RLLContent'), 'Rung', Number='0', Type='N')
            ET.SubElement(rung, 'Text').text = 'LabBatch(Batch,Increment,Total,SharedTotal[Increment]);'
        engine = self.lab(edit)
        self.assertIn('FBD AOI InOut requires a fixed address', str(engine.blockers))

    def test_fbd_inout_rebinds_on_each_call_and_rolls_back_out_of_range(self):
        engine = self.lab(use_indexed_inout)
        self.assertEqual(engine.blockers, [])
        engine.enter_run()  # The saved index is out of range during prescan.
        engine.memory.write('Increment', 1)
        engine.step(10)
        self.assertEqual(engine.memory.read('SharedTotal'), [11, 20])
        engine.memory.write('Increment', 2)
        engine.step(10)
        self.assertEqual(engine.memory.read('SharedTotal'), [11, 22])
        self.assertEqual(engine.memory.frames['@AOI:batch']['shared'][0], 'SharedTotal[1]')
        self.assertEqual(engine.memory.frames['@AOI:batch.core']['shared'][0], 'SharedTotal[1]')
        engine.memory.write('Increment', 3)
        with self.assertRaisesRegex(ModelError, 'Array index outside bounds'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 2)
        self.assertEqual(engine.memory.read('SharedTotal'), [11, 22])
        self.assertEqual(engine.memory.read('Total'), 3)

    def test_wired_jsr_input_and_indexed_aoi_inout_share_distinct_cells(self):
        for call_id in ('9', '30'):
            with self.subTest(call_id=call_id):
                def edit(root, main, sheet):
                    use_indexed_inout(root, main, sheet)
                    routines = root.find('./Controller/Programs/Program/Routines')
                    sub = ET.SubElement(routines, 'Routine', Name='ConsumeInput', Type='ST')
                    ET.SubElement(ET.SubElement(sub, 'STContent'), 'Line', Number='0').text = 'SBR(Received);'
                    for name, initial in (('Received', '0'), ('WireSlot', '0')):
                        tag = ET.SubElement(root.find(TAGS), 'Tag', Name=name, DataType='DINT')
                        ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                                      'DataValue', DataType='DINT', Value=initial)
                    ref = 'SharedTotal[WireSlot]'
                    ET.SubElement(sheet, 'JSR', ID=call_id, Routine='ConsumeInput', In=ref)
                    ET.SubElement(sheet, 'Wire', FromID='2', ToID=call_id, ToParam=ref)

                engine = self.lab(edit)
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('Increment', 2)
                engine.step(10)
                self.assertEqual(memory.read('SharedTotal'), [2, 22])
                self.assertEqual(memory.read('Received'), 2)

                memory.write('WireSlot', 1)
                with self.assertRaisesRegex(ModelError, r'FBD wired parameter and InOut overlap at SharedTotal\[1\]'):
                    engine.step(10)
                self.assertEqual(engine.scan_count, 1)
                self.assertEqual(memory.read('SharedTotal'), [2, 22])
                self.assertEqual(memory.read('Batch.Core.Count'), 2)

                memory.write('WireSlot', 0)
                engine.step(10)
                self.assertEqual(memory.read('SharedTotal'), [2, 24])

    def test_wired_ret_source_and_fixed_aoi_inout_share_distinct_cells(self):
        def edit(root, main, sheet):
            use_indexed_inout(root, main, sheet)
            sheet.find('.//InOutParameter').set('Argument', 'SharedTotal[1]')
            moved = [node for node in sheet if node.tag != 'Description']
            for node in moved:
                sheet.remove(node)
            routines = root.find('./Controller/Programs/Program/Routines')
            sub = ET.SubElement(routines, 'Routine', Name='CollectResult', Type='FBD')
            graph = ET.SubElement(ET.SubElement(sub, 'FBDContent'), 'Sheet', Number='1')
            graph.extend(moved)
            for name in ('ResultSlot', 'Collected'):
                tag = ET.SubElement(root.find(TAGS), 'Tag', Name=name, DataType='DINT')
                ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                              'DataValue', DataType='DINT', Value='0')
            ref = 'SharedTotal[ResultSlot]'
            ET.SubElement(graph, 'RET', ID='30', Ret=ref)
            ET.SubElement(graph, 'Wire', FromID='10', FromParam='Result', ToID='30', ToParam=ref)
            ET.SubElement(sheet, 'JSR', ID='31', Routine='CollectResult', Ret='Collected')

        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        engine.step(10)
        self.assertEqual(memory.read('SharedTotal'), [3, 23])
        self.assertEqual(memory.read('Collected'), 3)
        memory.write('ResultSlot', 1)
        with self.assertRaisesRegex(ModelError, r'FBD wired parameter and InOut overlap at SharedTotal\[1\]'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(memory.read('SharedTotal'), [3, 23])
        self.assertEqual(memory.read('Collected'), 3)

    def test_fixed_oref_shares_array_with_indexed_inout_until_collision(self):
        def use_fixed_oref(root, main, sheet):
            use_indexed_inout(root, main, sheet)
            sheet.find('ORef[@ID="20"]').set('Operand', 'SharedTotal[1]')

        engine = self.lab(use_fixed_oref)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Increment', 1)
        engine.step(10)
        self.assertEqual(engine.memory.read('SharedTotal'), [11, 1])
        engine.memory.write('Increment', 2)
        with self.assertRaisesRegex(ModelError, r'FBD ORef and InOut overlap at SharedTotal\[1\]'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('SharedTotal'), [11, 1])
        self.assertEqual(engine.memory.read('Batch.Core.Count'), 1)
        engine.memory.write('Increment', 1)
        engine.step(10)
        self.assertEqual(engine.memory.read('SharedTotal'), [12, 2])

    def test_indexed_inout_and_oref_share_array_until_their_addresses_collide(self):
        def add_indexed_oref(root, main, sheet):
            use_indexed_inout(root, main, sheet)
            tag = ET.SubElement(root.find(TAGS), 'Tag', Name='OutputSlot', DataType='DINT')
            ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                          'DataValue', DataType='DINT', Value='1')
            ET.SubElement(sheet, 'ORef', ID='22', Operand='SharedTotal[OutputSlot]')
            ET.SubElement(sheet, 'Wire', FromID='10', FromParam='Result', ToID='22')

        engine = self.lab(add_indexed_oref)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Increment', 1)
        engine.step(10)
        self.assertEqual(engine.memory.read('SharedTotal'), [11, 1])
        engine.memory.write('OutputSlot', 0)
        with self.assertRaisesRegex(ModelError, r'FBD ORef and InOut overlap at SharedTotal\[0\]'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('SharedTotal'), [11, 1])
        self.assertEqual(engine.memory.read('Batch.Core.Count'), 1)
        self.assertEqual(engine.memory.read('Total'), 1)
        engine.memory.write('Increment', 2)
        engine.step(10)
        self.assertEqual(engine.memory.read('SharedTotal'), [3, 3])
        self.assertEqual(engine.memory.read('Total'), 3)

    def test_indexed_oref_and_fixed_inout_share_array_until_collision(self):
        def use_fixed_inout(root, main, sheet):
            use_indexed_inout(root, main, sheet)
            sheet.find('.//InOutParameter').set('Argument', 'SharedTotal[0]')
            sheet.find('ORef[@ID="20"]').set('Operand', 'SharedTotal[Increment - 1]')

        engine = self.lab(use_fixed_inout)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Increment', 2)
        engine.step(10)
        self.assertEqual(engine.memory.read('SharedTotal'), [12, 2])
        engine.memory.write('Increment', 1)
        with self.assertRaisesRegex(ModelError, r'FBD ORef and InOut overlap at SharedTotal\[0\]'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('SharedTotal'), [12, 2])
        self.assertEqual(engine.memory.read('Batch.Core.Count'), 2)
        engine.memory.write('Increment', 2)
        engine.step(10)
        self.assertEqual(engine.memory.read('SharedTotal'), [14, 4])

    def test_indexed_inout_calls_share_an_array_and_roll_back_on_collision(self):
        engine = self.lab(use_two_indexed_calls)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Increment', 1)
        engine.step(10)
        self.assertEqual(engine.memory.read('SharedTotal'), [11, 21])
        self.assertEqual(engine.memory.read('SecondTotal'), 1)
        engine.memory.write('SecondIndex', 0)
        with self.assertRaisesRegex(ModelError, r'FBD indexed InOut overlap at SharedTotal\[0\]'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('SharedTotal'), [11, 21])
        self.assertEqual(engine.memory.read('Batch.Core.Count'), 1)
        self.assertEqual(engine.memory.read('SecondBatch.Core.Count'), 1)
        engine.memory.write('Increment', 2)
        engine.step(10)
        self.assertEqual(engine.memory.read('SharedTotal'), [13, 23])
        self.assertEqual(engine.memory.read('SecondTotal'), 3)

    def test_fixed_and_indexed_inout_calls_share_array_until_collision_in_either_order(self):
        for indexed_first in (True, False):
            with self.subTest(indexed_first=indexed_first):
                def mix_inout_addresses(root, main, sheet):
                    use_two_indexed_calls(root, main, sheet)
                    dynamic, fixed = 'SharedTotal[Increment - 1]', 'SharedTotal[1]'
                    arguments = (dynamic, fixed) if indexed_first else (fixed, dynamic)
                    for ident, argument in zip((10, 11), arguments, strict=True):
                        binding = sheet.find(f'AddOnInstruction[@ID="{ident}"]/InOutParameter')
                        binding.set('Argument', argument)

                engine = self.lab(mix_inout_addresses)
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('Increment', 1)
                engine.step(10)
                self.assertEqual(memory.read('SharedTotal'), [11, 21])

                memory.write('Increment', 2)
                with self.assertRaisesRegex(ModelError, r'FBD indexed InOut overlap at SharedTotal\[1\]'):
                    engine.step(10)
                self.assertEqual(engine.scan_count, 1)
                self.assertEqual(memory.read('SharedTotal'), [11, 21])
                self.assertEqual(memory.read('Batch.Core.Count'), 1)
                self.assertEqual(memory.read('SecondBatch.Core.Count'), 1)

                memory.write('Increment', 1)
                engine.step(10)
                self.assertEqual(memory.read('SharedTotal'), [12, 22])
                self.assertEqual(memory.read('SecondTotal'), 2)

    def test_overlapping_fixed_inout_calls_are_rejected_during_validation(self):
        def collide(root, main, sheet):
            use_two_indexed_calls(root, main, sheet)
            for binding in sheet.findall('AddOnInstruction/InOutParameter'):
                binding.set('Argument', 'SharedTotal[1]')

        engine = self.lab(collide)
        self.assertRegex(str(engine.blockers), 'FBD AOI InOut has an overlapping graph reference')

    def test_iref_latches_value_before_nested_aoi_writes_the_same_element(self):
        def read_shared_slot(root, main, sheet):
            use_nested_indexed_inout(root, main, sheet)
            root.find(BATCH_DEFINITION + '/.//IRef[@ID="3"]').set('Operand', 'SharedSlots[Increment - 1]')

        engine = self.lab(read_shared_slot)
        self.assertEqual(engine.blockers, [])
        for increment, previous, current in ((1, 10, 11), (1, 11, 12), (2, 20, 22)):
            with self.subTest(increment=increment, previous=previous):
                engine.memory.write('Increment', increment)
                engine.step(10)
                self.assertEqual(engine.memory.read('Batch.PriorSlotTotal'), previous)
                self.assertEqual(engine.memory.read(f'Batch.SharedSlots[{increment - 1}]'), current)

    def test_iref_latches_fixed_tag_before_aoi_writes_through_inout_binding(self):
        engine = self.lab()
        self.assertEqual(engine.blockers, [])
        for previous, current in ((10, 13), (13, 16)):
            engine.step(10)
            self.assertEqual(engine.memory.read('PreviousSharedTotal'), previous)
            self.assertEqual(engine.memory.read('SharedTotal'), current)

    def test_fbd_prescan_can_admit_an_omitted_inout_index(self):
        def omit_index(root, main, sheet):
            use_indexed_inout(root, main, sheet)
            tag = ET.SubElement(root.find(TAGS), 'Tag', Name='Indices', DataType='DINT', Dimensions='1')
            ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                          'Array', DataType='DINT', Dimensions='1')
            sheet.find('.//InOutParameter').set('Argument', 'SharedTotal[Indices[0]]')

        engine = self.lab(omit_index)
        self.assertEqual(engine.blockers, [])
        engine.enter_run()
        self.assertEqual(engine.memory.read('SharedTotal'), [10, 20])
        engine.memory.write('Increment', 1)
        engine.memory.write('Indices[0]', 0)
        engine.step(10)
        self.assertEqual(engine.memory.read('SharedTotal'), [11, 20])

    def test_nested_fbd_inout_uses_the_callers_local_array_and_index(self):
        engine = self.lab(use_nested_indexed_inout)
        self.assertEqual(engine.blockers, [])
        # The saved Increment selects an out-of-range element during prescan.
        engine.enter_run()
        for increment, slots, total in ((1, [11, 20], 1), (2, [11, 22], 3)):
            with self.subTest(increment=increment):
                engine.memory.write('Increment', increment)
                engine.step(10)
                self.assertEqual(engine.memory.read('Batch.SharedSlots'), slots)
                self.assertEqual(engine.memory.read('Total'), total)
        self.assertEqual(engine.memory.frames['@AOI:batch.core']['shared'][0], 'Batch.SharedSlots[1]')

        engine.memory.write('Increment', 3)
        with self.assertRaisesRegex(ModelError, 'Array index outside bounds'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 2)
        self.assertEqual(engine.memory.read('Batch.SharedSlots'), [11, 22])
        self.assertEqual(engine.memory.read('Batch.Core.Count'), 3)
        self.assertEqual(engine.memory.read('Batch.Increment'), 2)
        self.assertEqual(engine.memory.read('SharedTotal'), 10)
        engine.memory.write('Increment', 1)
        engine.step(10)
        self.assertEqual(engine.memory.read('Batch.SharedSlots'), [12, 22])
        self.assertEqual(engine.memory.read('Total'), 4)

    def test_nested_fbd_inout_and_fixed_oref_share_a_local_array(self):
        def use_fixed_oref(root, main, sheet):
            use_nested_indexed_inout(root, main, sheet)
            root.find(BATCH_DEFINITION + '/.//ORef[@ID="23"]').set('Operand', 'SharedSlots[1]')

        engine = self.lab(use_fixed_oref)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Increment', 1)
        engine.step(10)
        self.assertEqual(engine.memory.read('Batch.SharedSlots'), [11, 0])
        engine.memory.write('Increment', 2)
        with self.assertRaisesRegex(ModelError, r'FBD ORef and InOut overlap at Batch.SharedSlots\[1\]'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('Batch.SharedSlots'), [11, 0])

    def test_nested_fbd_inout_can_index_a_parent_inout_array(self):
        def bind_parent_array(root, main, sheet):
            use_indexed_inout(root, main, sheet)
            sheet.find('.//InOutParameter').set('Argument', 'SharedTotal')
            batch = root.find(BATCH_DEFINITION)
            batch.find('Parameters/Parameter[@Name="Shared"]').set('Dimensions', '2')
            batch.find('.//InOutParameter').set('Argument', 'Shared[Increment - 1]')

        engine = self.lab(bind_parent_array)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Increment', 2)
        engine.step(10)
        self.assertEqual(engine.memory.read('SharedTotal'), [10, 22])
        engine.memory.write('Increment', 1)
        engine.step(10)
        self.assertEqual(engine.memory.read('SharedTotal'), [11, 22])

    def test_indexed_local_slots_use_each_aoi_instances_input_parameter(self):
        def call_two_instances(root, main, _):
            tags = root.find(TAGS)
            second = ET.fromstring(ET.tostring(tags.find('Tag[@Name="Batch"]')))
            second.set('Name', 'SecondBatch')
            tags.append(second)
            for name in ('SecondTotal', 'SecondShared'):
                tag = ET.SubElement(tags, 'Tag', Name=name, DataType='DINT')
                ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                              'DataValue', DataType='DINT', Value='0')
            main.set('Type', 'ST')
            main.remove(main.find('FBDContent'))
            content = ET.SubElement(main, 'STContent')
            ET.SubElement(content, 'Line', Number='0').text = 'LabBatch(Batch,Increment,Total,SharedTotal);'
            ET.SubElement(content, 'Line', Number='1').text = 'LabBatch(SecondBatch,1,SecondTotal,SecondShared);'

        engine = self.lab(call_two_instances)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('Batch.SlotTotals'), [0, 0, 0, 3])
        self.assertEqual(engine.memory.read('SecondBatch.SlotTotals'), [0, 1, 0, 0])
        engine.memory.write('Increment', 1)
        engine.step(10)
        self.assertEqual(engine.memory.read('Batch.PriorSlotTotal'), 0)
        self.assertEqual(engine.memory.read('Batch.SlotTotals'), [0, 4, 0, 3])
        self.assertEqual(engine.memory.read('SecondBatch.PriorSlotTotal'), 1)
        self.assertEqual(engine.memory.read('SecondBatch.SlotTotals'), [0, 2, 0, 0])

    def test_indexed_local_output_fault_rolls_back_nested_aoi_state(self):
        def use_unmasked_output_index(root, _, _sheet):
            graph = root.find(DEFS + '/AddOnInstructionDefinition[@Name="LabBatch"]/.//Sheet')
            graph.find('ORef[@ID="22"]').set('Operand', 'SlotTotals[Increment]')

        engine = self.lab(use_unmasked_output_index)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        engine.memory.write('Increment', 4)
        with self.assertRaisesRegex(ModelError, 'Array index outside bounds'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('Batch.SlotTotals'), [0, 0, 0, 3])
        self.assertEqual(engine.memory.read('Batch.Core.Count'), 3)
        self.assertEqual(engine.memory.read('SharedTotal'), 13)
        engine.memory.write('Increment', 1)
        engine.step(10)
        self.assertEqual(engine.memory.read('Batch.SlotTotals'), [0, 4, 0, 3])
        self.assertEqual(engine.memory.read('SharedTotal'), 14)

    def test_indexed_local_output_collision_rolls_back_a_fixed_nested_binding(self):
        def bind_slot(root, _, _sheet):
            graph = root.find(DEFS + '/AddOnInstructionDefinition[@Name="LabBatch"]/.//Sheet')
            graph.find('.//InOutParameter').set('Argument', 'SlotTotals[0]')

        engine = self.lab(bind_slot)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('Batch.SlotTotals'), [3, 0, 0, 3])
        engine.memory.write('Increment', 4)
        with self.assertRaisesRegex(ModelError, r'FBD ORef and InOut overlap at Batch.SlotTotals\[0\]'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(engine.memory.read('Batch.SlotTotals'), [3, 0, 0, 3])
        self.assertEqual(engine.memory.read('Batch.Core.Count'), 3)

    def test_bad_pins_types_and_inout_bindings_block_before_prescan(self):
        for problem, change in (
                ('required pin is unwired', lambda sheet: sheet.remove(sheet.find('Wire[@ToParam="Increment"]'))),
                ('matching scalar types', lambda sheet: sheet.find('IRef[@ID="2"]').set('Operand', 'RunBatch')),
                ('named InOut bindings', lambda sheet: sheet.find('.//InOutParameter').set('Name', 'Misspelled')),
                ('overlapping graph reference', lambda sheet: sheet.find('.//InOutParameter').set('Argument', 'Total')),
                ('Invalid FBD destination pin', lambda sheet: sheet.find('Wire[@ToParam="Increment"]').set('ToParam', 'Shared'))):
            with self.subTest(problem=problem):
                engine = self.lab(lambda root, main, sheet: change(sheet))
                self.assertIn(problem, str(engine.blockers))
                self.assertEqual(engine.prescan_count, 0)

    def test_recursion_through_an_fbd_body_is_rejected(self):
        def edit(root, _, sheet):
            batch = root.find(DEFS + '/AddOnInstructionDefinition[@Name="LabBatch"]')
            ET.SubElement(batch.find('Parameters'), 'Parameter', Name='Peer', DataType='LabBatch',
                          Usage='InOut', Required='true')
            tags = root.find(TAGS)
            peer = ET.fromstring(ET.tostring(tags.find('Tag[@Name="Batch"]')))
            peer.set('Name', 'SecondBatch')
            tags.append(peer)
            ET.SubElement(sheet.find('AddOnInstruction'), 'InOutParameter', Name='Peer', Argument='SecondBatch')
            graph = batch.find('.//FBDContent/Sheet')
            node = graph.find('AddOnInstruction')
            node.set('Name', 'LabBatch')
            node.set('Operand', 'Peer')
            node.set('VisiblePins', 'Increment Result EnableOut')
            ET.SubElement(node, 'InOutParameter', Name='Peer', Argument='Peer')
            graph.find('Wire[@ToParam="Step"]').set('ToParam', 'Increment')
            for wire in graph.findall('Wire[@FromParam="Total"]'):
                wire.set('FromParam', 'Result')
        engine = self.lab(edit)
        self.assertIn('Recursive AOI call: LabBatch', str(engine.blockers))
        self.assertEqual(engine.prescan_count, 0)
