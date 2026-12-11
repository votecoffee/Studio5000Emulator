"""Sequencer mask/payload selection, held data, unknowns and rollback."""
import copy
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as E

import test_control_operations as fixtures
import test_aoi_sequencers as aoi
from logixlab.model import ModelError


class SequencerOperandTests(unittest.TestCase):
    setUp = fixtures.ControlOperationTests.setUp

    def engine(self, rungs, *, mutate=None, **kwargs):
        def fields(root):
            tags = root.find('./Controller/Tags')
            for name in ('MaskIndex', 'PayloadIndex', 'OutputIndex'):
                tag = E.SubElement(tags, 'Tag', Name=name, DataType='DINT', TagType='Base')
                E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'DataValue', DataType='DINT', Value='99')
            for name, kind in [('Masks', 'DINT'), ('Samples', 'DINT'), ('Outputs', 'DINT'), ('Controls', 'CONTROL')]:
                tag = E.SubElement(tags, 'Tag', Name=name, DataType=kind, TagType='Base', Dimensions='3')
                E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'Array', DataType=kind, Dimensions='3')
            if mutate:mutate(root)
        return fixtures.ControlOperationTests.engine(self, rungs, mutate=fields, **kwargs)

    def checked(self, *args, **kwargs):
        e = self.engine(*args, **kwargs); self.assertEqual(e.blockers, []); self.assertFalse(e.memory.structural); return e

    @staticmethod
    def snapshot(e):
        return copy.deepcopy((e.memory.values, e.memory.frames, e.memory._resolved if e.project.aois else None,
                              e.addons.instances, e.scan_count, e.time_ms, e.scheduler_description(), e.trace, e.last_timer))

    def test_sqo_false_skips_mask_and_destination_then_true_requires_each(self):
        e = self.checked(['XIC(StartPB)SQO(Queue[0],Masks[MaskIndex],Outputs[OutputIndex],Ctl,?,?);'], length=2, queue=(10, 20, 30, 999))
        e.step(); self.assertIsNone(e.memory.read('Outputs')[0]); e.memory.write('StartPB', True)
        for expected, writes in [('outside bounds', []), ('Unknown', [('MaskIndex', 0)]), ('outside bounds', [('Masks[0]', -1)])]:
            for ref, value in writes:e.memory.write(ref, value)
            before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, expected):e.step()
            self.assertEqual(self.snapshot(e), before)
        e.memory.write('OutputIndex', 1); e.step(); self.assertEqual(e.memory.read('Outputs')[1], 20)
        self.assertEqual(e.memory.read('Ctl.POS'), 1); self.assertIsNone(e.memory.read('Outputs')[0])

    def test_sqo_held_true_reselects_mask_and_destination_without_advancing(self):
        e = self.checked(['SQO(Queue[0],Masks[MaskIndex],Outputs[OutputIndex],Ctl,?,?);'], length=2, queue=(10, 20, 30, 999))
        e.memory.write('MaskIndex', 0); e.memory.write('Masks[0]', -1); e.memory.write('OutputIndex', 0); e.step()
        e.memory.write('Queue[0]', 55); e.memory.write('OutputIndex', 1); e.step()
        self.assertEqual(e.memory.read('Outputs')[:2], [10, 55]); self.assertEqual(e.memory.read('Ctl.POS'), 0)
        e.memory.write('MaskIndex', 99); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before)

    def test_sqo_journals_captured_control_and_reads_new_position_in_operands(self):
        def saved_controls(root):
            array = root.find('./Controller/Tags/Tag[@Name="Controls"]/Data/Array')
            fixtures.control_data(E.SubElement(array, 'Element', Index='[1]'), 2, 1, ER=True)
            fixtures.control_data(E.SubElement(array, 'Element', Index='[2]'), 0, 47)

        e = self.checked([
            'XIC(StartPB)SQO(Queue[0],Masks[Controls[1].POS],'
            'Outputs[Controls[1].POS+OutputIndex],Controls[Controls[1].POS],?,?);',
        ], queue=(10, 20, 30, 99), mutate=saved_controls)
        for address, value in (('Masks[1]', 0), ('Masks[2]', -1), ('OutputIndex', 1)):
            e.memory.write(address, value)
        with patch.object(e.memory, '_remember', wraps=e.memory._remember) as snapshot_tag:
            e.step()
            e.memory.write('StartPB', True)
            before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'outside bounds'):
                e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('OutputIndex', 0)
            e.step()
        self.assertNotIn('controls', [call.args[0] for call in snapshot_tag.call_args_list])
        self.assertEqual(e.memory.read('Outputs', mutable=False), [None, None, 30])
        self.assertEqual(e.memory.read('Controls[1].POS'), 2)
        self.assertTrue(e.memory.read('Controls[1].EN'))
        self.assertTrue(e.memory.read('Controls[1].DN'))
        self.assertFalse(e.memory.read('Controls[1].ER'))
        self.assertEqual(e.memory.read('Controls[2].POS'), 47)

    def test_sqi_false_and_zero_mask_skip_compared_source_but_nonzero_consumes_it(self):
        e = self.checked(['XIC(StartPB)SQI(Queue[0],Masks[MaskIndex],Samples[PayloadIndex],Ctl,?,?)OTE(RunLatch);'], length=2, queue=(10, 20, 30, 999))
        e.step(); self.assertFalse(e.memory.read('RunLatch')); e.memory.write('StartPB', True); e.memory.write('MaskIndex', 0); e.memory.write('Masks[0]', 0)
        e.step(); self.assertTrue(e.memory.read('RunLatch')); self.assertEqual(e.memory.read('PayloadIndex'), 99)
        e.memory.write('Masks[0]', -1); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before); e.memory.write('PayloadIndex', 0); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'Unknown'):e.step()
        self.assertEqual(self.snapshot(e), before); e.memory.write('Samples[0]', 10); e.step(); self.assertTrue(e.memory.read('RunLatch'))
        e.memory.write('Samples[0]', 11); e.step(); self.assertFalse(e.memory.read('RunLatch')); self.assertEqual(e.memory.read('Ctl.POS'), 0)

    def test_sqi_same_omitted_row_matches_through_alias_and_live_index(self):
        def fields(root):
            tags = root.find('./Controller/Tags')
            queue = tags.find('Tag[@Name="Queue"]/Data/Array')
            queue.remove(queue.find('Element[@Index="[1]"]'))
            E.SubElement(tags, 'Tag', Name='FeedbackView', TagType='Alias', AliasFor='Queue')

        e = self.checked([
            'XIC(StartPB)SQI(Queue[0],Masks[0],FeedbackView[PayloadIndex],Ctl,?,?)OTE(RunLatch);',
            'CPT(SpeedCommand,100/SpeedSetpoint);',
        ], length=2, position=1, queue=(10, 20, 30, 999), mutate=fields)
        m = e.memory
        m.write('SpeedSetpoint', 1)
        e.step()
        self.assertFalse(m.read('RunLatch'))

        m.write('StartPB', True)
        m.write('PayloadIndex', 1)
        e.step()
        self.assertTrue(m.read('RunLatch'))
        self.assertIsNone(m.read('Masks')[0])
        self.assertIsNone(m.read('Queue')[1])
        m.write('StartPB', False)
        m.write('PayloadIndex', 99)
        e.step()

        m.write('StartPB', True)
        m.write('Masks[0]', 0)
        e.step()
        self.assertTrue(m.read('RunLatch'))
        m.write('RunLatch', False)
        m.write('Ctl.ER', True)
        for expected, repairs in (
            ('outside bounds', [('Masks[0]', -1)]),
            (r'Unknown.*[Qq]ueue\[1\]', [('PayloadIndex', 0)]),
            ('zero', [('PayloadIndex', 1), ('SpeedSetpoint', 0)]),
        ):
            with self.subTest(fault=expected):
                for tag, value in repairs:
                    m.write(tag, value)
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, expected):
                    e.step()
                self.assertEqual(self.snapshot(e), before)

        m.write('SpeedSetpoint', 1)
        for mask in (-1, 255):
            m.write('Masks[0]', mask)
            e.step()
            self.assertTrue(m.read('RunLatch'))
            self.assertEqual(m.read('Queue'), [10, None, 30, 999])
            self.assertEqual(m.read('Ctl.POS'), 1)
            self.assertFalse(m.read('Ctl.ER'))

        m.write('Queue[1]', 10)
        m.write('PayloadIndex', 0)
        e.step()
        self.assertTrue(m.read('RunLatch'))
        m.write('PayloadIndex', 2)
        e.step()
        self.assertFalse(m.read('RunLatch'))

    def test_sql_false_skips_source_and_held_true_reloads_selected_live_value(self):
        e = self.checked(['XIC(StartPB)SQL(Queue[0],Samples[PayloadIndex],Ctl,?,?);'], length=2, queue=(10, 0, 0, 999))
        e.step(); e.memory.write('StartPB', True); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before)
        e.memory.write('PayloadIndex', 0)
        e.step()
        self.assertEqual(e.memory.read('Queue'), [10, None, 0, 999])
        self.assertEqual(e.memory.read('Ctl.POS'), 1)
        e.memory.write('Samples[0]', -41)
        e.step()
        self.assertEqual(e.memory.read('Queue')[1], -41)
        e.memory.write('PayloadIndex', 1); e.memory.write('Samples[1]', 55); e.step()
        self.assertEqual(e.memory.read('Queue'), [10, 55, 0, 999]); self.assertEqual(e.memory.read('Ctl.POS'), 1)
        e.memory.write('PayloadIndex', 99); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before)

    def test_invalid_control_paths_skip_live_masks_and_payloads(self):
        for text in ('SQO(Queue[0],Masks[MaskIndex],Outputs[OutputIndex],Ctl,?,?);',
                     'SQI(Queue[0],Masks[MaskIndex],Samples[PayloadIndex],Ctl,?,?)OTE(RunLatch);',
                     'SQL(Queue[0],Samples[PayloadIndex],Ctl,?,?);'):
            e = self.checked([text], length=0); before = copy.deepcopy(e.memory.read('Queue')); e.step()
            self.assertTrue(e.memory.read('Ctl.ER')); self.assertEqual(e.memory.read('Queue'), before)
            self.assertIsNone(e.memory.read('Outputs')[0]); self.assertEqual(e.memory.read('MaskIndex'), 99)

    def test_zero_mask_skips_live_output_and_row_values_but_still_checks_table(self):
        e = self.checked(['SQO(Queue[0],0,Outputs[OutputIndex],Ctl,?,?);'], length=2)
        e.memory.values['queue'][0] = None; e.step(); self.assertIsNone(e.memory.read('Outputs')[0])
        e = self.checked(['SQO(Queue[PayloadIndex],0,Outputs[OutputIndex],Ctl,?,?);'], length=2)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before)
        e = self.checked(['SQI(Queue[0],Masks[MaskIndex],Samples[PayloadIndex],Ctl,?,?)OTE(RunLatch);'], length=4, position=4)
        e.step(); self.assertTrue(e.memory.read('Ctl.ER')); self.assertFalse(e.memory.read('RunLatch'))

    def test_full_mask_establishes_unknown_output_partial_mask_requires_old_bits(self):
        for mask in (-1, 255):
            e = self.checked([f'SQO(Queue[0],{mask},Outputs[OutputIndex],Ctl,?,?);'], length=2, queue=(10, 20, 30, 999))
            e.memory.write('OutputIndex', 1)
            if mask == -1:e.step(); self.assertEqual(e.memory.read('Outputs')[1], 10)
            else:
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, 'Unknown'):e.step()
                self.assertEqual(self.snapshot(e), before); e.memory.write('Outputs[1]', 0x120000); e.step()
                self.assertEqual(e.memory.read('Outputs')[1], 0x12000a)

    def test_sql_and_sqo_keep_omitted_data_and_roll_back_failed_scans(self):
        e = self.checked([
            'XIC(StartPB)SQL(Queue[0],Samples[PayloadIndex],Ctl,?,?)'
            'SQO(Queue[0],Masks[0],Outputs[OutputIndex],Ctl,?,?)OTE(RunLatch);',
            'CPT(SpeedCommand,100/SpeedSetpoint);',
        ], length=2, queue=(10, 20, 30, 999))
        for tag, value in (('Masks[0]', -1), ('Outputs[1]', 91),
                           ('Outputs[2]', 99), ('SpeedSetpoint', 1)):
            e.memory.write(tag, value)
        # Omitting the index itself must still fault. The omitted payload is Samples[1].
        e.memory.values['payloadindex'] = None
        e.step()
        self.assertEqual(e.memory.read('Queue'), [10, 20, 30, 999])
        e.memory.write('StartPB', True)
        for expected, repairs in (
            ('Unknown.*PayloadIndex', []),
            ('outside bounds', [('PayloadIndex', 1)]),
            (r'Unknown.*[Qq]ueue\[1\]', [('OutputIndex', 1), ('Masks[0]', 255)]),
            ('zero', [('Masks[0]', -1), ('SpeedSetpoint', 0)]),
        ):
            with self.subTest(fault=expected):
                for tag, value in repairs:
                    e.memory.write(tag, value)
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, expected):
                    e.step()
                self.assertEqual(self.snapshot(e), before)

        e.memory.write('SpeedSetpoint', 1)
        e.step()
        self.assertEqual(e.memory.read('Queue'), [10, None, 30, 999])
        self.assertEqual(e.memory.read('Outputs'), [None, None, 99])
        self.assertTrue(e.memory.read('RunLatch'))
        self.assertEqual(e.memory.read('Ctl.POS'), 1)
        e.memory.write('Samples[1]', -73)
        e.step()
        self.assertEqual(e.memory.read('Queue'), [10, -73, 30, 999])
        self.assertEqual(e.memory.read('Outputs'), [None, -73, 99])
        self.assertEqual(e.memory.read('Ctl.POS'), 1)

    def test_runtime_checks_control_addresses_when_the_instruction_uses_them(self):
        for name, payload in (('SQO', 'Outgoing'), ('SQI', 'Incoming')):
            for power, prefix in ((False, 'AFI()'), (True, '')):
                with self.subTest(instruction=name, power=power):
                    text = f'{prefix}{name}(Queue[0],0,{payload},Controls[PayloadIndex],?,?);'
                    engine = self.checked([text])
                    before = self.snapshot(engine)
                    if name == 'SQI' and not power:
                        engine.step()
                        self.assertEqual(engine.scan_count, 1)
                        self.assertEqual(engine.memory.values['controls'], before[0]['controls'])
                    else:
                        with self.assertRaisesRegex(ModelError, 'outside bounds'):
                            engine.step()
                        self.assertEqual(self.snapshot(engine), before)

    def test_alias_constant_mask_and_input_sources_resolve_canonical_values(self):
        def setup(root):
            tags = root.find('./Controller/Tags'); tags.find('Tag[@Name="Masks"]').set('Constant', 'true'); tags.find('Tag[@Name="Samples"]').set('Constant', 'true')
            E.SubElement(root.find('./Controller/Programs/Program/Tags'), 'Tag', Name='MaskView', TagType='Alias', AliasFor='Masks[MaskIndex]')
            E.SubElement(tags, 'Tag', Name='InputView', TagType='Alias', AliasFor='Samples[PayloadIndex]')
        e = self.checked(['XIC(StartPB)SQL(Queue[0],InputView,Ctl,?,?);', 'XIC(PartSensor)SQI(Queue[0],MaskView,InputView,Ctl,?,?)OTE(RunLatch);'], length=2, mutate=setup)
        e.step(); e.memory.values['masks'][0] = -1; e.memory.values['samples'][1] = 73
        e.memory.write('MaskIndex', 0); e.memory.write('PayloadIndex', 1); e.memory.write('StartPB', True); e.memory.write('PartSensor', True); e.step()
        self.assertEqual(e.memory.read('Queue[1]'), 73); self.assertTrue(e.memory.read('RunLatch'))

    def test_later_fault_restores_output_table_flags_and_scheduler(self):
        e = self.checked(['XIC(StartPB)SQO(Queue[0],-1,Outputs[OutputIndex],Ctl,?,?);', 'XIC(StartPB)SQL(Queue[0],Samples[PayloadIndex],Ctl,?,?);', 'XIC(StartPB)CPT(SpeedCommand,1/SpeedSetpoint);'], length=2, queue=(10, 20, 30, 999))
        e.step(); e.memory.write('OutputIndex', 1); e.memory.write('PayloadIndex', 1); e.memory.write('Samples[1]', 77); e.memory.write('SpeedSetpoint', 0); e.memory.write('StartPB', True); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'zero'):e.step()
        self.assertEqual(self.snapshot(e), before); e.memory.write('SpeedSetpoint', 1); e.step()
        self.assertEqual(e.memory.read('Outputs')[1], 20); self.assertEqual(e.memory.read('Queue[1]'), 77)

    @staticmethod
    def aoi_operands(root):
        d = root.find('./Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition')
        for name, kind, size in [('Pick', 'DINT', 0), ('Masks', 'DINT', 3), ('Values', 'DINT', 3)]:
            tag = E.SubElement(d.find('LocalTags'), 'LocalTag', Name=name, DataType=kind)
            if size:tag.set('Dimensions', str(size))
        for record in root.findall('./Controller/Tags/Tag[@DataType="LabSequencer"]/Data/Structure'):
            E.SubElement(record, 'DataValueMember', Name='Pick', DataType='DINT', Value='99')
            for name in ('Masks', 'Values'):E.SubElement(record, 'ArrayMember', Name=name, DataType='DINT', Dimensions='3')
        for text in d.findall('./Routines/Routine[@Name="Logic"]/RLLContent/Rung/Text'):
            text.text = text.text.replace('16#FF', 'Masks[Pick]').replace(',Value,', ',Values[Pick],')
            if text.text == 'MOV(Scratch[2],LocalValue);':
                text.text = 'NOP();'  # Observe the omitted row before an instruction consumes it.

    def test_aoi_local_operands_are_lazy_independent_and_restore_bindings(self):
        fixture = aoi.AOISequencerTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        e = fixture.checked(self.aoi_operands); e.step()
        for tag, value in [('DriverA.Pick', 1), ('DriverA.Masks[1]', -1), ('DriverB.Masks[2]', -1), ('DriverB.Values[2]', 71), ('Step', True), ('Teach', True)]:e.memory.write(tag, value)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before); e.memory.write('DriverB.Pick', 2); e.step()
        self.assertEqual((e.memory.read('OutputsA'), e.memory.read('OutputsB')), (1, 8))
        self.assertEqual((e.memory.read('LearnedA')[2], e.memory.read('LearnedB[3]')), (None, 71))
        e.memory.write('DriverA.Values[1]', 81); e.step(); self.assertEqual(e.memory.read('LearnedA[2]'), 81); self.assertEqual(e.memory.read('TeachA.POS'), 1)

    def test_structural_type_bounds_permissions_and_profile_guards_remain(self):
        for text in ('SQO(Queue[0],Masks[99],Outgoing,Ctl,?,?);', 'SQO(Queue[0],0,Outputs[99],Ctl,?,?);', 'SQL(Queue[0],Samples[99],Ctl,?,?);', 'SQO(Queue[0],TRUE,Outgoing,Ctl,?,?);', 'SQL(Queue[0],BitIn,Ctl,?,?);'):
            self.assertTrue(self.engine(['AFI()' + text], length=2).blockers, text)
        def constant(root):root.find('./Controller/Tags/Tag[@Name="Outputs"]').set('Constant', 'true')
        self.assertTrue(self.engine(['AFI()SQO(Queue[0],0,Outputs[OutputIndex],Ctl,?,?);'], mutate=constant).blockers)
        def older(root):root.find('Controller').set('ProcessorType', '1756-L75')
        self.assertTrue(self.engine(['AFI()SQL(Queue[0],Samples[PayloadIndex],Ctl,?,?);'], mutate=older).blockers)


if __name__ == '__main__':unittest.main()
