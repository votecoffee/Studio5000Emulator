"""CONTROL reset and shift/queue payload selection without dormant reads."""
import copy
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as E

import test_control_operations as fixtures
import test_aoi_queues as aoi
from logixlab import file_incremental
from logixlab.control_operations import FLAGS
from logixlab.model import ModelError


class ControlOperandTests(unittest.TestCase):
    setUp = fixtures.ControlOperationTests.setUp

    def engine(self, rungs, *, mutate=None, **kwargs):
        def fields(root):
            tags = root.find('./Controller/Tags')
            for name in ('SourceIndex', 'DestIndex', 'ControlIndex'):
                tag = E.SubElement(tags, 'Tag', Name=name, DataType='DINT', TagType='Base')
                E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'DataValue', DataType='DINT', Value='99')
            for name, dtype in [('Inputs', 'DINT'), ('Outputs', 'DINT'), ('Bits', 'BOOL'), ('Controls', 'CONTROL')]:
                tag = E.SubElement(tags, 'Tag', Name=name, DataType=dtype, TagType='Base', Dimensions='3')
                E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'Array', DataType=dtype, Dimensions='3')
            if mutate:mutate(root)
        return fixtures.ControlOperationTests.engine(self, rungs, mutate=fields, **kwargs)

    def checked(self, *args, **kwargs):
        e = self.engine(*args, **kwargs); self.assertEqual(e.blockers, []); self.assertFalse(e.memory.structural); return e

    @staticmethod
    def snapshot(e):
        return copy.deepcopy((e.memory.values, e.memory.frames, e.memory._resolved if e.project.aois else None, e.addons.instances,
                              e._file_incremental, e.scan_count, e.time_ms, e.scheduler_description(), e.trace, e.last_timer))

    def test_shift_false_and_held_skip_source_index_then_reached_source_faults_and_recovers(self):
        for op in ('BSL', 'BSR'):
            e = self.checked([f'XIC(StartPB){op}(Words[0],Ctl,Bits[SourceIndex],?);'], length=1)
            e.step(); e.memory.write('StartPB', True); before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('SourceIndex', 0); before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'Unknown'):e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('Bits[0]', True); e.step(); words = copy.deepcopy(e.memory.read('Words'))
            e.memory.write('SourceIndex', 99); e.step(); self.assertEqual(e.memory.read('Words'), words)
            e.memory.write('StartPB', False); e.step(); self.assertFalse(e.memory.read('Ctl.EN'))

    @staticmethod
    def indexed_shift_source(root):
        tags = root.find('./Controller/Tags')
        E.SubElement(tags, 'Tag', Name='ShiftSource', TagType='Alias',
                     AliasFor='Controls[SourceIndex].UL')

    def test_shift_uses_source_from_disjoint_indexed_control(self):
        for op, shifted in (('BSL', 9), ('BSR', 10)):
            for length in (0, 4):
                with self.subTest(op=op, length=length):
                    e = self.checked([f'XIC(StartPB){op}(Words[0],Controls[ControlIndex],ShiftSource,?);'],
                                     words=(4, 31, 99), mutate=self.indexed_shift_source)
                    m = e.memory
                    m.write('ControlIndex', 0)
                    m.write('Controls[0].LEN', length)
                    m.write('Controls[0].UL', False)
                    m.write('Controls[1].UL', True)
                    m.write('SourceIndex', 0)
                    e.step()
                    m.write('StartPB', True)
                    before = self.snapshot(e)
                    with self.assertRaisesRegex(ModelError, 'Shift source must not overlap'):
                        e.step()
                    self.assertEqual(self.snapshot(e), before)

                    m.write('SourceIndex', 1)
                    e.step()
                    self.assertEqual(m.read('Words'), [shifted if length else 4, 31, 99])
                    self.assertEqual(m.read('Controls[0].POS'), length)
                    self.assertEqual(m.read('Controls[0].UL'), not length)
                    self.assertTrue(m.read('Controls[0].DN'))
                    self.assertTrue(m.read('Controls[1].UL'))

                    m.write('SourceIndex', 0)
                    e.step()
                    self.assertEqual(m.read('Words'), [shifted if length else 4, 31, 99])

    def test_fixed_source_can_overlap_actual_but_not_placeholder_control(self):
        e = self.checked(['XIC(StartPB)BSR(Words[0],Controls[ControlIndex],Controls[1].UL,?);'])
        e.memory.write('ControlIndex', 1)
        e.memory.write('Controls[1].LEN', 4)
        e.memory.write('Controls[1].UL', True)
        e.step()
        e.memory.write('StartPB', True)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'Shift source must not overlap'):
            e.step()
        self.assertEqual(self.snapshot(e), before)

        fixed = self.engine(['AFI()BSR(Words[0],Controls[1],Controls[1].UL,?);'])
        self.assertTrue(any('Shift source must not overlap' in reason for reason in fixed.blockers))

    def test_shift_journals_only_the_selected_control_and_known_words(self):
        e = self.checked([
            'XIC(StartPB)BSL(Words[0],Controls[ControlIndex],Bits[SourceIndex],?);',
            'CPT(SpeedCommand,11/SpeedSetpoint);',
        ], words=(4, 31, 99))
        for address, value in (
            ('ControlIndex', 1), ('Controls[1].LEN', 4), ('Controls[1].POS', 7),
            ('Controls[1].EN', True), ('Controls[1].UL', True),
            ('Controls[2].POS', 47), ('SpeedSetpoint', 1),
        ):
            e.memory.write(address, value)
        with patch.object(e.memory, '_remember', wraps=e.memory._remember) as snapshot_tag:
            e.step()
            self.assertEqual(e.memory.read('Controls[1].POS'), 0)
            self.assertTrue(e.memory.read('Controls[1].UL'))
            e.memory.write('StartPB', True)
            e.memory.write('SourceIndex', 0)
            e.memory.write('Bits[0]', True)
            e.memory.write('SpeedSetpoint', 0)
            before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'zero'):
                e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('SpeedSetpoint', 1)
            e.step()
            e.memory.write('SourceIndex', 99)
            e.step()
        self.assertNotIn('controls', [call.args[0] for call in snapshot_tag.call_args_list])
        self.assertEqual(e.memory.read('Words', mutable=False), [9, 31, 99])
        self.assertEqual(e.memory.read('Controls[1].POS'), 4)
        self.assertTrue(e.memory.read('Controls[1].EN'))
        self.assertTrue(e.memory.read('Controls[1].DN'))
        self.assertFalse(e.memory.read('Controls[1].UL'))
        self.assertEqual(e.memory.read('Controls[2].POS'), 47)

    def test_load_false_held_and_full_skip_payload_but_each_moving_edge_reads_it(self):
        for op in ('FFL', 'LFL'):
            e = self.checked([f'XIC(StartPB){op}(Inputs[SourceIndex],Queue[0],Ctl,?,?);'], length=1)
            e.step(); e.memory.write('StartPB', True); before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('SourceIndex', 0)
            e.step()
            self.assertIsNone(e.memory.read('Queue')[0])
            self.assertEqual(e.memory.read('Ctl.POS'), 1)
            e.memory.write('SourceIndex', 99); e.step(); self.assertEqual(e.memory.read('Ctl.POS'), 1)
            e.memory.write('StartPB', False); e.step(); e.memory.write('StartPB', True); e.step()
            self.assertEqual(e.memory.read('Ctl.POS'), 1); self.assertTrue(e.memory.read('Ctl.DN'))

    def test_unload_false_held_and_empty_write_destination_selection(self):
        for op in ('FFU', 'LFU'):
            e = self.checked([f'XIC(StartPB){op}(Queue[0],Outputs[DestIndex],Ctl,?,?);'], length=2, position=1, queue=(31, 0, 0, 999))
            e.step(); e.memory.write('StartPB', True); before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('DestIndex', 1); e.step(); self.assertEqual(e.memory.read('Outputs')[1], 31)
            self.assertIsNone(e.memory.read('Outputs')[0]); e.memory.write('DestIndex', 99); e.step()
            e.memory.write('StartPB', False); e.step(); e.memory.write('StartPB', True); before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('DestIndex', 1); e.step(); self.assertEqual(e.memory.read('Outputs')[1], 0)

    def test_fifo_unload_journals_selected_record_and_resolves_destination_after_shift(self):
        e = self.checked([
            'XIC(StartPB)OTE(Controls[1].ER);',
            'XIC(StartPB)FFU(Queue[0],Outputs[Queue[0]],Controls[ControlIndex],?,?);',
            'CPT(SpeedCommand,11/SpeedSetpoint);',
        ], queue=(31, 99, 0, 999))
        for address, value in (
            ('ControlIndex', 1), ('Controls[1].LEN', 2), ('Controls[1].POS', 2),
            ('Controls[1].EU', True), ('Controls[2].POS', 47), ('SpeedSetpoint', 1),
        ):
            e.memory.write(address, value)
        with patch.object(e.memory, '_remember', wraps=e.memory._remember) as snapshot_tag:
            e.step()
            e.memory.write('StartPB', True)
            before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'outside bounds'):
                e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('Queue[1]', 1)
            e.memory.write('SpeedSetpoint', 0)
            before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'zero'):
                e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('SpeedSetpoint', 1)
            e.step()
        self.assertNotIn('controls', [call.args[0] for call in snapshot_tag.call_args_list])
        self.assertEqual(e.memory.read('Queue', mutable=False), [1, 0, 0, 999])
        self.assertEqual(e.memory.read('Outputs', mutable=False), [None, 31, None])
        self.assertEqual(e.memory.read('Controls[1].POS'), 1)
        self.assertTrue(e.memory.read('Controls[1].EU'))
        self.assertTrue(e.memory.read('Controls[1].ER'))
        self.assertFalse(e.memory.read('Controls[1].DN'))
        self.assertEqual(e.memory.read('Controls[2].POS'), 47)

    def test_fifo_unload_into_own_cursor_applies_destination_before_decrement(self):
        e = self.checked([
            'XIC(StartPB)FFU(Queue[0],Controls[ControlIndex].POS,Controls[ControlIndex],?,?);',
        ], queue=(2, 1, 0, 999))
        for address, value in (
            ('ControlIndex', 1), ('Controls[1].LEN', 2), ('Controls[1].POS', 1),
            ('Controls[1].EU', True),
        ):
            e.memory.write(address, value)
        e.step()
        e.memory.write('StartPB', True)
        e.step()
        self.assertEqual(e.memory.read('Controls[1].POS'), 1)
        self.assertFalse(e.memory.read('Controls[1].EM'))
        self.assertEqual(e.memory.read('Queue', mutable=False), [1, 0, 0, 999])

    def test_control_reset_false_prescan_and_true_unknown_record_initialization(self):
        e = self.checked(['XIC(StartPB)RES(Controls[ControlIndex]);'])
        before = copy.deepcopy(e.memory.values)
        with patch.object(e.memory, '_remember', wraps=e.memory._remember) as remember:
            e.step()
        self.assertNotIn('controls', [call.args[0] for call in remember.call_args_list])
        self.assertEqual(e.memory.values, before)
        e.memory.write('StartPB', True); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before)
        e.memory.write('ControlIndex', 1)
        with patch.object(e.memory, '_remember', wraps=e.memory._remember) as remember:
            e.step()
        self.assertNotIn('controls', [call.args[0] for call in remember.call_args_list])
        obj = e.memory.read('Controls')[1]
        self.assertIsNone(obj['LEN']); self.assertEqual(obj['POS'], 0)
        self.assertTrue(all(obj[flag] is False for flag in FLAGS)); self.assertIsNone(e.memory.read('Controls')[0]['POS'])

    def test_reset_preserves_known_length_and_removes_only_resolved_incremental_identity(self):
        def aliases(root):E.SubElement(root.find('./Controller/Tags'), 'Tag', Name='View', TagType='Alias', AliasFor='Controls[ControlIndex]')
        e = self.checked(['XIC(StartPB)RES(View);'], mutate=aliases)
        e.memory.write('ControlIndex', 1); e.memory.write('Controls[1].LEN', -17); e.memory.write('Controls[1].POS', 5)
        for flag in FLAGS:e.memory.write('Controls[1].' + flag, True)
        first = file_incremental.identity(e, 'Controls[1]', ''); other = file_incremental.identity(e, 'Controls[2]', '')
        e._file_incremental.update((first, other)); e.step(); self.assertIn(first, e._file_incremental)
        e.memory.write('StartPB', True); e.step(); obj = e.memory.read('Controls')[1]
        self.assertEqual((obj['LEN'], obj['POS']), (-17, 0)); self.assertTrue(all(obj[flag] is False for flag in FLAGS))
        self.assertEqual(e._file_incremental, {other})

    def test_reset_and_queue_late_faults_restore_flags_payloads_and_incremental_state(self):
        for text in ('RES(Controls[ControlIndex]);', 'FFL(Inputs[SourceIndex],Queue[0],Ctl,?,?);'):
            e = self.checked(['XIC(StartPB)' + text, 'XIC(StartPB)CPT(SpeedCommand,1/SpeedSetpoint);'], length=2)
            e.step(); e.memory.write('ControlIndex', 1); e.memory.write('SourceIndex', 1); e.memory.write('Inputs[1]', 47)
            e.memory.write('Controls[1].POS', 9); e.memory.write('Controls[1].EN', True)
            key = file_incremental.identity(e, 'Controls[1]', ''); e._file_incremental.add(key)
            e.memory.write('StartPB', True); e.memory.write('SpeedSetpoint', 0); before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'zero'):e.step()
            self.assertEqual(self.snapshot(e), before); e.memory.write('SpeedSetpoint', 1); e.step()
            if text.startswith('RES'):self.assertEqual(e.memory.read('Controls')[1]['POS'], 0); self.assertNotIn(key, e._file_incremental)
            else:self.assertEqual(e.memory.read('Queue[0]'), 47)

    def test_alias_payload_indices_and_constant_inputs_use_canonical_storage(self):
        def aliases(root):
            tags = root.find('./Controller/Tags'); tags.find('Tag[@Name="Inputs"]').set('Constant', 'true')
            E.SubElement(root.find('./Controller/Programs/Program/Tags'), 'Tag', Name='View', TagType='Alias', AliasFor='Inputs[SourceIndex]')
        e = self.checked(['XIC(StartPB)FFL(View,Queue[0],Ctl,?,?);'], length=1, mutate=aliases)
        e.step(); e.memory.values['inputs'][1] = 53; e.memory.write('SourceIndex', 1); e.memory.write('StartPB', True); e.step()
        self.assertEqual(e.memory.read('Queue[0]'), 53); self.assertEqual(e.memory.read('Inputs')[1], 53)

    def test_prescan_skips_bad_control_addresses_but_requires_resolved_queue_state(self):
        for text in ('BSL(Words[0],Controls[ControlIndex],BitIn,?);', 'FFL(Incoming,Queue[0],Controls[ControlIndex],?,?);'):
            engine = self.checked(['AFI()' + text])
            before = self.snapshot(engine)
            with self.assertRaisesRegex(ModelError, 'outside bounds'):
                engine.step()
            self.assertEqual(self.snapshot(engine), before)
        self.assertTrue(any('CONTROL.LEN' in b for b in self.engine(['AFI()FFL(Incoming,Queue[0],Controls[0],?,?);']).blockers))

    @staticmethod
    def omitted_control_selector(root):
        tags = root.find('./Controller/Tags')
        array = tags.find('Tag[@Name="Controls"]/Data/Array')
        for index in range(3):
            fixtures.control_data(E.SubElement(array, 'Element', Index=f'[{index}]'), 2,
                                  position=1, EN=True, EU=True, DN=True, UL=True)
        E.SubElement(tags, 'Tag', Name='LateControl', TagType='Alias',
                     AliasFor='Controls[Inputs[0]]')
        control = tags.find('Tag[@Name="Ctl"]/Data/Structure')
        for field, value in (('EN', '1'), ('POS', '7'), ('UL', '1')):
            control.find(f'DataValueMember[@Name="{field}"]').set('Value', value)

    def test_omitted_control_selector_can_be_initialized_in_ladder(self):
        cases = (
            ('BSL(Words[0],LateControl,BitIn,?);', 'Words[0]', 3, 2, 'DINT'),
            ('BSR(Words[0],LateControl,BitIn,?);', 'Words[0]', 2, 2, 'DINT'),
            ('FFL(Incoming,Queue[0],LateControl,?,?);', 'Queue[1]', 11, 2, 'DINT'),
            ('LFL(Incoming,Queue[0],LateControl,?,?);', 'Queue[1]', 11, 2, 'DINT'),
            ('FFU(Queue[0],Outgoing,LateControl,?,?);', 'Outgoing', 10, 0, 'DINT'),
            ('LFU(Queue[0],Outgoing,LateControl,?,?);', 'Outgoing', 10, 0, 'DINT'),
            ('SQO(Queue[0],-1,Outgoing,LateControl,?,?);', 'Outgoing', 77, 2, 'DINT'),
            ('SQL(Queue[0],Incoming,LateControl,?,?);', 'Queue[2]', 11, 2, 'DINT'),
            ('AVE(Words[0],0,Outgoing,LateControl,?,?);', 'Outgoing', 3.0, 2, 'REAL'),
            ('STD(Words[0],0,Outgoing,LateControl,?,?);', 'Outgoing', 2.828427, 2, 'REAL'),
        )
        for call, output, expected, position, dtype in cases:
            with self.subTest(call=call):
                e = self.checked([
                    'XIC(RunLatch)MOV(1,Inputs[0]);',
                    'XIC(StartPB)' + call,
                    'AFI()BSL(Words[1],Ctl,BitIn,?);',
                ], words=(1, 5, 99), queue=(10, 20, 77), dtype=dtype, mutate=self.omitted_control_selector)
                m = e.memory
                self.assertEqual(m.read('Controls', mutable=False), e.project.initial['controls'])
                self.assertIsNone(m.read('Inputs', mutable=False)[0])
                self.assertFalse(m.read('Ctl.EN'))
                self.assertEqual(m.read('Ctl.POS'), 0)
                self.assertTrue(m.read('Ctl.UL'))

                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, 'Unknown.*Inputs'):
                    e.step()
                self.assertEqual(self.snapshot(e), before)

                m.write('RunLatch', True)
                e.step()
                self.assertEqual(m.read('Inputs[0]'), 1)
                m.write('StartPB', True)
                e.step()
                self.assertAlmostEqual(m.read(output), expected, places=6)
                self.assertEqual(m.read('Controls[1].POS'), position)
                for guard in (0, 2):
                    self.assertEqual(m.read(f'Controls[{guard}]'), e.project.initial['controls'][guard])

    def test_structural_errors_permissions_literal_bounds_and_older_profiles_stay_blocked(self):
        for text in ('FFL(Inputs[99],Queue[0],Ctl,?,?);', 'FFU(Queue[0],Outputs[99],Ctl,?,?);', 'BSL(Words[0],Ctl,Inputs[SourceIndex],?);', 'FFL(Bits[SourceIndex],Queue[0],Ctl,?,?);', 'RES(Controls[99]);', 'RES(Controls);'):
            self.assertTrue(self.engine(['AFI()' + text]).blockers, text)
        def constant(root):root.find('./Controller/Tags/Tag[@Name="Controls"]').set('Constant', 'true')
        self.assertTrue(self.engine(['AFI()RES(Controls[ControlIndex]);'], mutate=constant).blockers)
        def read_only(root):root.find('./Controller/Tags/Tag[@Name="Outputs"]').set('Constant', 'true')
        self.assertTrue(self.engine(['AFI()FFU(Queue[0],Outputs[DestIndex],Ctl,?,?);'], mutate=read_only).blockers)
        def older(root):root.find('Controller').set('ProcessorType', '1756-L75')
        self.assertTrue(self.engine(['AFI()RES(Controls[ControlIndex]);'], mutate=older).blockers)
        self.assertTrue(self.engine(['AFI()FFL(Inputs[SourceIndex],Queue[0],Ctl,?,?);'], mutate=older).blockers)

    @staticmethod
    def aoi_payloads(root):
        definition = root.find('./Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition')
        E.SubElement(definition.find('LocalTags'), 'LocalTag', Name='Values', DataType='DINT', Dimensions='3')
        for tag in root.findall('./Controller/Tags/Tag[@DataType="LabQueueDriver"]/Data/Structure'):
            E.SubElement(tag, 'ArrayMember', Name='Values', DataType='DINT', Dimensions='3')
        node = definition.find('./Routines/Routine[@Name="Logic"]/RLLContent/Rung[@Number="0"]/Text')
        node.text = node.text.replace('FFL(Value,', 'FFL(Values[Index],')

    def test_aoi_local_payload_indices_keep_instance_scope_and_rollback_bindings(self):
        fixture = aoi.AOIQueueTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        e = fixture.checked(self.aoi_payloads); e.step()
        e.memory.write('DriverA.Values[1]', 61); e.memory.write('DriverB.Values[2]', 71)
        e.memory.write('Load', True); e.step(); self.assertEqual((e.memory.read('BufferA')[1], e.memory.read('BufferB')[2]), (61, 71))
        e.memory.write('IndexB', 99); e.step(); e.memory.write('Load', False); e.step(); e.memory.write('Load', True); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before); e.memory.write('IndexB', 2); e.step(); self.assertEqual(e.memory.read('StateA.POS'), 2)

    def test_aoi_local_and_inout_resets_preserve_length_and_restore_bindings_on_later_fault(self):
        def setup(root):
            definition = root.find('./Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition')
            E.SubElement(definition.find('LocalTags'), 'LocalTag', Name='Controls', DataType='CONTROL', Dimensions='3')
            for tag in root.findall('./Controller/Tags/Tag[@DataType="LabQueueDriver"]/Data/Structure'):
                E.SubElement(tag, 'ArrayMember', Name='Controls', DataType='CONTROL', Dimensions='3')
            aoi.logic(root, ['XIC(Load)RES(State);', 'XIC(Load)RES(Controls[Index]);'])
        fixture = aoi.AOIQueueTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        e = fixture.checked(setup); e.step(); saved_length = e.memory.read('StateA.LEN'); e.memory.write('StateA.POS', 5); e.memory.write('StateB.POS', 7)
        first = file_incremental.identity(e, 'StateA', ''); second = file_incremental.identity(e, 'StateB', '')
        e._file_incremental.update((first, second)); e.memory.write('IndexB', 99); e.memory.write('Load', True); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before); e.memory.write('IndexB', 2); e.step()
        self.assertEqual((e.memory.read('StateA.POS'), e.memory.read('StateB.POS')), (0, 0))
        self.assertEqual(e.memory.read('StateA.LEN'), saved_length); self.assertFalse(e._file_incremental)
        for name, index in [('DriverA', 1), ('DriverB', 2)]:
            obj = e.memory.read(name + '.Controls')[index]
            self.assertIsNone(obj['LEN']); self.assertEqual(obj['POS'], 0); self.assertTrue(all(obj[flag] is False for flag in FLAGS))
            self.assertIsNone(e.memory.read(name + '.Controls')[0]['POS'])


if __name__ == '__main__':unittest.main()
