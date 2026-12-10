"""Matching record copies, lazy references, overlap and atomic recovery."""
import copy
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as E

from logixlab.model import ModelError
import test_aggregate_fill as fill
from test_numeric_copy import NumericCopyTests, logic


class AggregateCopyTests(unittest.TestCase):
    setUp = fill.AggregateFillTests.setUp
    engine = fill.AggregateFillTests.engine
    checked = fill.AggregateFillTests.checked
    snapshot = staticmethod(fill.AggregateFillTests.snapshot)

    @staticmethod
    def fields(root):
        fill.AggregateFillTests.fields(root)
        tags = root.find('./Controller/Tags')
        for name in ('Records', 'Timers', 'Counters', 'Controls', 'Texts', 'CustomTexts'):
            tag = copy.deepcopy(tags.find('./Tag[@Name="' + name + '"]'))
            tag.set('Name', 'Copy' + name)
            tags.append(tag)

    def test_false_and_prescan_skip_saved_length_and_both_live_indices(self):
        e = self.checked(['XIC(StartPB)COP(Records[SourceIndex],CopyRecords[Index],Lengths[0]);'])
        before = copy.deepcopy(e.memory.values); e.step(); self.assertEqual(e.memory.values, before)
        e.memory.write('StartPB', True)
        for expected, writes in [('Unknown', []), ('outside bounds', [('Lengths[0]', 1)]),
                                 ('outside bounds', [('SourceIndex', 2)])]:
            for ref, value in writes:e.memory.write(ref, value)
            before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, expected):e.step()
            self.assertEqual(self.snapshot(e), before)
        e.memory.write('Index', 0); e.step()
        self.assertEqual(e.memory.read('CopyRecords')[0], e.memory.read('Records')[2])
        self.assertEqual(e.memory.read('CopyRecords')[0]['Count'], 777)

    def test_matching_nested_records_propagate_overlap_in_the_qualified_enclosing_record(self):
        engine = self.checked(['COP(Wrapped.Payload.Rows[0].Label,WrappedLabel,2);'],
                              NumericCopyTests.qualified_payload_with_pid)
        memory = engine.memory
        memory.write('Wrapped.Payload.Rows[0].Label', 'ABCDE')
        memory.write('Wrapped.Payload.Rows[0].Result', 0x12345678)
        memory.write('Wrapped.Payload.Rows[1].Code', 3)
        memory.write('Wrapped.Payload.Caption', 'stay')
        memory.write('Wrapped.Loop.CTL', 13)
        engine.step()
        self.assertEqual(memory.string('WrappedLabel'), 'ABCDE')
        self.assertEqual(memory.read('Wrapped.Payload.Rows[1].Result'), 0x12345678)
        self.assertEqual(memory.read('Wrapped.Payload.Caption.LEN'), 3)
        self.assertEqual(memory.read('Wrapped.Payload.Caption.DATA')[:4], [5, 0, 0, 0])
        self.assertEqual(memory.read('Wrapped.Payload.Rows[1].Code'), 3)
        self.assertEqual(memory.read('Wrapped.Loop.CTL'), 13)
        self.assertEqual(memory.read('Wrapped.Guard'), 801)

    @staticmethod
    def matching_nested_arrays(root):
        NumericCopyTests.qualified_payload_with_pid(root)
        controller = root.find('Controller')
        schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name='LooseEnvelope', Class='User')
        members = E.SubElement(schema, 'Members')
        for field, dtype, dimension in [('Rows', 'TextRow', '2'), ('Loop', 'PID', '0'), ('Guard', 'DINT', '0')]:
            E.SubElement(members, 'Member', Name=field, DataType=dtype, Dimension=dimension)
        tags = controller.find('Tags')
        for name in ('Loose', 'CopyLoose'):
            envelope = E.SubElement(tags, 'Tag', Name=name, TagType='Base', DataType='LooseEnvelope')
            value = E.SubElement(E.SubElement(envelope, 'Data', Format='Decorated'),
                                 'Structure', DataType='LooseEnvelope')
            E.SubElement(value, 'DataValueMember', Name='Guard', DataType='DINT', Value='999')
            E.SubElement(tags, 'Tag', Name=name + 'Rows', TagType='Alias', AliasFor=name + '.Rows')

    def test_matching_nested_array_copy_uses_independent_layout_on_either_side(self):
        engine = self.checked([
            'COP(LooseRows,Wrapped.Payload.Rows[1],100000);',
            'CPS(Wrapped.Payload.Rows[1],CopyLooseRows,100000);',
        ], self.matching_nested_arrays)
        memory = engine.memory
        for index, code, label, result in [(0, 20, 'First', 32), (1, 3, 'Other', 777)]:
            row = f'Loose.Rows[{index}]'
            memory.write(row + '.Code', code)
            memory.write(row + '.Label', label)
            memory.write(row + '.Result', result)
        memory.write('Wrapped.Payload.Caption.LEN', 0)
        memory.write('Wrapped.Payload.Caption.DATA[16]', 90)
        memory.write('Loose.Loop.CTL', 11)
        memory.write('Wrapped.Loop.CTL', 12)
        memory.write('CopyLoose.Loop.CTL', 13)
        first_row = copy.deepcopy(memory.read('Wrapped.Payload.Rows[0]'))
        engine.step()
        self.assertEqual(memory.read('Wrapped.Payload.Rows[1]'), memory.read('Loose.Rows[0]'))
        self.assertEqual(memory.read('Wrapped.Payload.Caption.LEN'), 3)
        self.assertEqual(memory.read('Wrapped.Payload.Caption.DATA[16]'), 90)
        self.assertEqual(memory.read('Wrapped.Payload.Rows[0]'), first_row)
        self.assertEqual(memory.read('CopyLoose.Rows'), memory.read('Loose.Rows'))
        self.assertEqual(memory.read('Loose.Loop.CTL'), 11)
        self.assertEqual(memory.read('Wrapped.Loop.CTL'), 12)
        self.assertEqual(memory.read('CopyLoose.Loop.CTL'), 13)
        self.assertEqual(memory.read('Wrapped.Guard'), 801)
        self.assertEqual(memory.read('CopyLoose.Guard'), 999)

    def test_full_records_copy_unknowns_without_consuming_them_and_own_storage(self):
        for op in ('COP', 'CPS'):
            e = self.checked([f'{op}(Records[0],CopyRecords[1],1);'])
            e.memory.write('Records[0].Enabled', True); e.memory.write('Records[0].Flags[0]', True)
            e.memory.write('CopyRecords[1].Count', 123); guard = copy.deepcopy(e.memory.read('CopyRecords')[2])
            with patch.object(e.memory, '_remember', wraps=e.memory._remember) as remember:
                e.step()
                touched = [args[0] for args, _ in remember.call_args_list]
                self.assertNotIn('records', touched)
                self.assertNotIn('copyrecords', touched)
            self.assertEqual(e.memory.read('Records')[0], e.memory.read('CopyRecords')[1])
            self.assertIsNone(e.memory.read('CopyRecords')[1]['Count'])
            self.assertEqual(e.memory.read('CopyRecords')[2], guard)
            e.memory.write('Records[0].Flags[0]', False)
            self.assertIs(e.memory.read('CopyRecords')[1]['Flags'][0], True)
            self.assertIsNot(e.memory.read('Records')[0], e.memory.read('CopyRecords')[1])

    def test_all_basic_records_and_custom_strings_copy_complete_saved_values(self):
        for name in ('Timers', 'Counters', 'Controls', 'Texts', 'CustomTexts'):
            e = self.checked([f'CPS({name}[0],Copy{name}[1],1);'])
            field = 'DATA[0]' if 'Texts' in name else 'ACC' if name in ('Timers', 'Counters') else 'POS'
            e.memory.write(name + '[0].' + field, 65 if 'Texts' in name else 17)
            if 'Texts' in name:e.memory.write(name + '[0].LEN', 0)
            e.step(); self.assertEqual(e.memory.read(name)[0], e.memory.read('Copy' + name)[1])
            self.assertIsNone(e.memory.read('Copy' + name)[0]['LEN' if 'Texts' in name or name == 'Controls' else 'ACC'])
            if 'Texts' in name:self.assertEqual(e.memory.read('Copy' + name)[1]['DATA'][0], 65)

    def test_forward_and_backward_overlap_retain_sequential_logical_behavior(self):
        for op in ('COP', 'CPS'):
            for source, dest, expected in [(0, 1, [10, 10, 10]), (1, 0, [20, 30, 30])]:
                e = self.checked([f'{op}(Records[{source}],Records[{dest}],2);'])
                for i, value in enumerate((10, 20, 30)):e.memory.write(f'Records[{i}].Count', value)
                e.step(); self.assertEqual([row['Count'] for row in e.memory.read('Records')], expected)
                e.memory.write('Records[1].Count', 99); self.assertEqual(e.memory.read('Records')[2]['Count'], expected[2])

    def test_source_destination_windows_and_length_are_captured_before_writes(self):
        e = self.checked(['COP(Records[0],Records[1],Records[1].Count);'])
        e.memory.write('Records[0].Count', 7); e.memory.write('Records[1].Count', 2)
        e.step(); self.assertEqual([row['Count'] for row in e.memory.read('Records')], [7, 7, 7])
        e = self.checked(['CPS(Records[0],Records[Records[1].Count],2);'])
        e.memory.write('Records[0].Count', 7); e.memory.write('Records[1].Count', 1)
        e.step(); self.assertEqual([row['Count'] for row in e.memory.read('Records')], [7, 7, 7])

    def test_zero_length_still_resolves_both_live_addresses_without_values(self):
        e = self.checked(['COP(Records[SourceIndex],CopyRecords[Index],0);'])
        for writes in ([], [('SourceIndex', 0)]):
            for ref, value in writes:e.memory.write(ref, value)
            before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
            self.assertEqual(self.snapshot(e), before)
        e.memory.write('Index', 0); before = copy.deepcopy(e.memory.values); e.step()
        self.assertEqual(e.memory.values, before)

    def test_regions_clip_and_dynamic_lengths_are_checked_when_reached(self):
        for ref in ('Records[0],CopyRecords[Index]', 'Records[Index],CopyRecords[0]'):
            e = self.checked(['MOV(55,SpeedCommand);', f'COP({ref},Lengths[0]);'])
            e.memory.write('Index', 2); e.memory.write('Lengths[0]', 2); e.step()
            self.assertEqual(e.memory.read('SpeedCommand'),55)
            for length in (-1, 100001):
                e.memory.write('Lengths[0]', length); before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, 'length'):e.step()
                self.assertEqual(self.snapshot(e), before)
            e.memory.write('Lengths[0]', 1); e.step(); self.assertEqual(e.memory.read('SpeedCommand'), 55)

    def test_budget_and_later_fault_restore_records_time_scheduler_and_bindings(self):
        for tail, expected in [([], 'scalar-member budget'), (['CPT(SpeedCommand,1/SpeedSetpoint);'], 'zero')]:
            e = self.checked(['MOV(55,SpeedCommand);', 'CPS(Records[2],CopyRecords[0],1);'] + tail)
            e.memory.write('SpeedSetpoint', 0)
            if not tail:e.instruction_limit = 10
            before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, expected):e.step()
            self.assertEqual(self.snapshot(e), before)
            e.instruction_limit = 1000; e.memory.write('SpeedSetpoint', 1); e.step()
            self.assertEqual(e.memory.read('CopyRecords')[0]['Count'], 777)

    def test_alias_constant_source_and_multidimensional_member_windows(self):
        def setup(root):
            tags = root.find('./Controller/Tags')
            grid = E.SubElement(tags, 'Tag', Name='Grid', DataType='FillCell', TagType='Base', Dimensions='2,2')
            E.SubElement(E.SubElement(grid, 'Data', Format='Decorated'), 'Array', DataType='FillCell', Dimensions='2,2')
            members = E.SubElement(E.SubElement(root.find('./Controller/DataTypes'), 'DataType', Name='Box'), 'Members')
            E.SubElement(members, 'Member', Name='Cells', DataType='FillCell', Dimension='3')
            boxed = E.SubElement(tags, 'Tag', Name='Boxed', DataType='Box', TagType='Base')
            record = E.SubElement(E.SubElement(boxed, 'Data', Format='Decorated'), 'Structure', DataType='Box')
            E.SubElement(record, 'ArrayMember', Name='Cells', DataType='FillCell', Dimensions='3')
            E.SubElement(root.find('./Controller/Programs/Program/Tags'), 'Tag', Name='View', TagType='Alias', AliasFor='Grid')
            tags.find('./Tag[@Name="Records"]').set('Constant', 'true')
        e = self.checked(['COP(Records[1],View[0,1],2);', 'CPS(View[1,0],Boxed.Cells[1],1);'], setup)
        e.step(); self.assertIsNone(e.memory.read('Grid')[0][0]['Count'])
        self.assertEqual(e.memory.read('Grid')[1][0]['Count'], 777)
        self.assertEqual(e.memory.read('Boxed.Cells')[1]['Count'], 777)
        self.assertIsNone(e.memory.read('Boxed.Cells')[2]['Count'])

    @staticmethod
    def matching_timed_windows(root):
        fill.AggregateFillTests.timed_member_window(root)
        controller = root.find('Controller')
        types = controller.find('DataTypes')
        schema = copy.deepcopy(types.find('DataType[@Name="TimedEvent"]'))
        schema.set('Name', 'TimedReplica')
        E.SubElement(schema.find('Members'), 'Member', Name='Guard', DataType='LINT', Dimension='0')
        types.append(schema)

        tags = controller.find('Tags')
        replica = copy.deepcopy(tags.find('Tag[@Name="EventPacket"]'))
        replica.attrib.update(Name='Replica', DataType='TimedReplica')
        record = replica.find('Data/Structure')
        record.set('DataType', 'TimedReplica')
        record.find('DataValueMember[@Name="Stamp"]').set('Value', '1000000000000000')
        record.find('DataValueMember[@Name="Tail"]').set('Value', '105')
        last = record.find('ArrayMember/Element[@Index="[1]"]/Structure/DataValueMember')
        last.set('Value', '-9')
        E.SubElement(record, 'DataValueMember', Name='Guard', DataType='LINT', Value='901')
        tags.append(replica)
        E.SubElement(tags, 'Tag', Name='DestRow', TagType='Alias', AliasFor='Replica.Rows[1]')

    def test_matching_ladder_copies_follow_both_base_tag_extents(self):
        for op in ('COP', 'CPS'):
            with self.subTest(op=op):
                e = self.checked([f'{op}(LastRow,DestRow,Lengths[0]);'], self.matching_timed_windows)
                memory = e.memory
                source = copy.deepcopy(memory.read('EventPacket'))
                original = memory.read('Replica')['Stamp']
                memory.write('Lengths[0]', 3)
                e.step()
                self.assertEqual(memory.read('Replica'), {
                    'Head': 77, 'Rows': [{'Value': 111}, {'Value': 222}],
                    'Stamp': (original & ~0xffffffff) | (source['Stamp'] & 0xffffffff),
                    'Tail': 105, 'Guard': 901,
                })

                memory.write('Lengths[0]', 100000)
                e.step()
                self.assertEqual(memory.read('Replica'), {**source, 'Guard': 901})
                self.assertEqual(memory.read('EventPacket'), source)

    def test_matching_ladder_copy_rolls_back_omitted_partial_fields_and_retries(self):
        e = self.checked(['MOV(55,SpeedCommand);', 'CPS(LastRow,DestRow,Lengths[0]);'],
                         self.matching_timed_windows)
        memory = e.memory
        memory.write('Lengths[0]', 3)
        memory.store('eventpacket', ['Stamp'], None)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'omitted bytes in only part'):
            e.step()
        self.assertEqual(self.snapshot(e), before)

        memory.write('Lengths[0]', 4)
        e.step()
        replica = memory.read('Replica')
        self.assertIsNone(replica['Stamp'])
        self.assertEqual(replica['Rows'][1]['Value'], 222)
        self.assertEqual((replica['Tail'], replica['Guard']), (105, 901))

    @staticmethod
    def matching_overlap_records(root):
        fill.AggregateFillTests.timed_member_window(root)
        controller = root.find('Controller')
        fields = controller.find('DataTypes/DataType[@Name="TimedEvent"]/Members')
        E.SubElement(fields, 'Member', Name='Flags', DataType='BOOL', Dimension='3')
        tags = controller.find('Tags')
        base = tags.find('Tag[@Name="EventPacket"]')
        base.set('Dimensions', '3')
        data = base.find('Data')
        template = data.find('Structure')
        data.remove(template)
        array = E.SubElement(data, 'Array', DataType='TimedEvent', Dimensions='3')
        for index in range(3):
            element = E.SubElement(array, 'Element', Index=f'[{index}]')
            record = copy.deepcopy(template)
            for member in record.iter():
                value = member.get('Value')
                if value is not None:
                    member.set('Value', str(int(value) + index))
            flags = E.SubElement(record, 'ArrayMember', Name='Flags', DataType='BOOL', Dimensions='3')
            for bit in range(3):
                E.SubElement(flags, 'Element', Index=f'[{bit}]', Value=str(int(bit == index)))
            element.append(record)
        tags.find('Tag[@Name="LastRow"]').set('AliasFor', 'EventPacket[0].Rows[1]')
        E.SubElement(tags, 'Tag', Name='NextRow', TagType='Alias', AliasFor='EventPacket[1].Rows[1]')

    def test_matching_nested_ladder_copies_propagate_through_a_backing_array(self):
        for op in ('COP', 'CPS'):
            with self.subTest(op=op):
                e = self.checked([f'{op}(LastRow,NextRow,100000);', 'CPT(SpeedCommand,1/SpeedSetpoint);'],
                                 self.matching_overlap_records)
                memory = e.memory
                memory.store('eventpacket', [0, 'Stamp'], None)
                memory.store('eventpacket', [0, 'Flags', 1], None)
                memory.write('SpeedSetpoint', 0)
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, 'divide by zero'):
                    e.step()
                self.assertEqual(self.snapshot(e), before)

                first, second, _ = copy.deepcopy(memory.read('EventPacket'))
                memory.write('SpeedSetpoint', 1)
                e.step()
                expected = {**first, 'Head': second['Head'], 'Rows': [second['Rows'][0], first['Rows'][1]]}
                self.assertEqual(memory.read('EventPacket'), [first, expected, expected])

    def test_matching_nested_ladder_copy_reads_later_records_when_moving_backward(self):
        e = self.checked(['CPS(NextRow,LastRow,100000);'], self.matching_overlap_records)
        first, second, third = copy.deepcopy(e.memory.read('EventPacket'))
        e.step()
        expected_first = {**second, 'Head': first['Head'], 'Rows': [first['Rows'][0], second['Rows'][1]]}
        self.assertEqual(e.memory.read('EventPacket'), [expected_first, third, third])

    def test_same_tag_copy_propagates_bytes_into_a_differently_aligned_partial_field(self):
        for op in ('COP', 'CPS'):
            with self.subTest(op=op):
                e = self.checked([f'{op}(EventPacket[0].Rows[0],LastRow,3);'], self.matching_overlap_records)
                expected = copy.deepcopy(e.memory.read('EventPacket'))
                expected[0]['Rows'][1] = expected[0]['Rows'][0]
                expected[0]['Stamp'] = (expected[0]['Stamp'] & ~0xffffffff) | 111
                e.step()
                self.assertEqual(e.memory.read('EventPacket'), expected)

    def test_same_tag_partial_span_rollback_on_unknown_bytes_and_invalid_dates(self):
        e = self.checked(['MOV(55,SpeedCommand);', 'CPS(EventPacket[0].Rows[0],LastRow,Lengths[0]);'],
                         self.matching_overlap_records)
        memory = e.memory
        memory.write('Lengths[0]', 4)
        memory.write('EventPacket[0].Rows[0].Value', -1)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'DT requires exact ticks'):
            e.step()
        self.assertEqual(self.snapshot(e), before)

        memory.write('Lengths[0]', 3)
        memory.store('eventpacket', [0, 'Rows', 0, 'Value'], None)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'omitted bytes in only part'):
            e.step()
        self.assertEqual(self.snapshot(e), before)

        memory.write('Lengths[0]', 4)
        e.step()
        self.assertIsNone(memory.read('EventPacket[0]')['Stamp'])
        self.assertIsNone(memory.read('EventPacket[0]')['Rows'][1]['Value'])
        self.assertEqual(memory.read('EventPacket[0].Tail'), 99)

    def test_same_tag_backward_bytes_read_original_fields_and_padding(self):
        e = self.checked(['COP(LastRow,EventPacket[0].Rows[0],4);'], self.matching_overlap_records)
        expected = copy.deepcopy(e.memory.read('EventPacket'))
        original_stamp = expected[0]['Stamp']
        expected[0]['Rows'] = [expected[0]['Rows'][1], {'Value': None}]
        expected[0]['Stamp'] = (original_stamp & ~0xffffffff) | (original_stamp >> 32)
        e.step()
        self.assertEqual(e.memory.read('EventPacket'), expected)

    @staticmethod
    def bound_copy_logic(root, bindings, text):
        controller = root.find('Controller')
        definition = E.SubElement(controller.find('AddOnInstructionDefinitions'), 'AddOnInstructionDefinition',
                                  Name='BoundCopy', Class='Standard', ExecutePrescan='false',
                                  ExecutePostscan='false', ExecuteEnableInFalse='false')
        params = E.SubElement(definition, 'Parameters')
        for name, usage in (('EnableIn', 'Input'), ('EnableOut', 'Output')):
            E.SubElement(params, 'Parameter', Name=name, DataType='BOOL', Usage=usage,
                         Required='false', Visible='false')
        for name, dtype, extent in bindings:
            param = E.SubElement(params, 'Parameter', Name=name, DataType=dtype, Usage='InOut',
                                 Required='true', Visible='true')
            if extent:
                param.set('Dimensions', str(extent))
        E.SubElement(params, 'Parameter', Name='Count', DataType='DINT', Usage='Input',
                     Required='true', Visible='true')
        E.SubElement(definition, 'LocalTags')
        routine = E.SubElement(E.SubElement(definition, 'Routines'), 'Routine', Name='Logic', Type='RLL')
        rung = E.SubElement(E.SubElement(routine, 'RLLContent'), 'Rung', Number='0', Type='N')
        E.SubElement(rung, 'Text').text = text

        tags = controller.find('Tags')
        length = E.SubElement(tags, 'Tag', Name='CopyLength', DataType='DINT', TagType='Base')
        E.SubElement(E.SubElement(length, 'Data', Format='Decorated'), 'DataValue', DataType='DINT', Value='3')
        instance = E.SubElement(tags, 'Tag', Name='Worker', DataType='BoundCopy', TagType='Base')
        value = E.SubElement(E.SubElement(instance, 'Data', Format='Decorated'), 'Structure', DataType='BoundCopy')
        for name, dtype in (('EnableIn', 'BOOL'), ('EnableOut', 'BOOL'), ('Count', 'DINT')):
            E.SubElement(value, 'DataValueMember', Name=name, DataType=dtype, Value='0')

    @classmethod
    def scalar_record_copy_logic(cls, root, *, scalar_destination=True):
        if scalar_destination:
            bindings = [('Source', 'FillCell', 3), ('Target', 'FillCell', 0)]
            text = 'CPS(Source[0],Target,Count);'
        else:
            bindings = [('Source', 'FillCell', 0), ('Target', 'FillCell', 3)]
            text = 'COP(Source,Target[0],Count);'
        cls.bound_copy_logic(root, bindings, text)

    def test_aoi_scalar_record_copy_clips_either_operand_to_one_record(self):
        cases = (
            (True, 'Records,CopyRecords[1]', [90, 11, 92]),
            (False, 'Records[1],CopyRecords', [22, 91, 92]),
        )
        for scalar_destination, operands, expected in cases:
            with self.subTest(scalar_destination=scalar_destination):
                engine = self.checked(
                    [f'BoundCopy(Worker,{operands},CopyLength);'],
                    lambda root: self.scalar_record_copy_logic(root, scalar_destination=scalar_destination))
                memory = engine.memory
                for index, value in enumerate((11, 22, 33)):
                    memory.write(f'Records[{index}].Count', value)
                    memory.write(f'CopyRecords[{index}].Count', 90 + index)
                engine.step()
                self.assertEqual([row['Count'] for row in memory.read('CopyRecords')], expected)

    @classmethod
    def aoi_nested_binding_copy(cls, root, *, source_is_envelope=True):
        cls.matching_overlap_records(root)
        controller = root.find('Controller')
        tags = controller.find('Tags')
        schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name='EventEnvelope', Class='User')
        members = E.SubElement(schema, 'Members')
        for name, dtype, extent in (('Prefix', 'DINT', '0'), ('Events', 'TimedEvent', '3'),
                                    ('Suffix', 'DINT', '0')):
            E.SubElement(members, 'Member', Name=name, DataType=dtype, Dimension=extent)
        tag = E.SubElement(tags, 'Tag', Name='SharedEvents', DataType='EventEnvelope', TagType='Base')
        value = E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'Structure', DataType='EventEnvelope')
        E.SubElement(value, 'DataValueMember', Name='Prefix', DataType='DINT', Value='801')
        events = copy.deepcopy(tags.find('Tag[@Name="EventPacket"]/Data/Array'))
        events.tag = 'ArrayMember'
        events.set('Name', 'Events')
        value.append(events)
        E.SubElement(value, 'DataValueMember', Name='Suffix', DataType='DINT', Value='802')

        text = ('CPS(Bank.Events[1].Rows[0],Cell.Rows[1],Count);' if source_is_envelope
                else 'COP(Cell.Rows[0],Bank.Events[1].Rows[1],Count);')
        cls.bound_copy_logic(root, [('Bank', 'EventEnvelope', 0), ('Cell', 'TimedEvent', 0)], text)

    def test_aoi_nested_inout_overlap_uses_the_callers_array_element_offset(self):
        for source_is_envelope in (True, False):
            with self.subTest(source_is_envelope=source_is_envelope):
                e = self.checked(['BoundCopy(Worker,SharedEvents,SharedEvents.Events[1],CopyLength);'],
                                 lambda root: self.aoi_nested_binding_copy(root, source_is_envelope=source_is_envelope))
                memory = e.memory
                expected = copy.deepcopy(memory.read('SharedEvents'))
                e.step()
                cell = expected['Events'][1]
                cell['Rows'][1] = {'Value': 112}
                cell['Stamp'] = (cell['Stamp'] & ~0xffffffff) | 112
                self.assertEqual(memory.read('SharedEvents'), expected)

                if source_is_envelope:
                    memory.write('CopyLength', 100000)
                    e.step()
                    cell.update(Stamp=(112 << 32) | 112, Tail=112, Flags=[False] * 3)
                    self.assertEqual(memory.read('SharedEvents'), expected)

    @classmethod
    def aoi_disjoint_binding_copy(cls, root):
        cls.matching_timed_windows(root)
        controller = root.find('Controller')
        tags = controller.find('Tags')
        schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name='CopyEnvelope', Class='User')
        members = E.SubElement(schema, 'Members')
        tag = E.SubElement(tags, 'Tag', Name='Shared', DataType='CopyEnvelope', TagType='Base')
        value = E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'Structure', DataType='CopyEnvelope')
        for member, original, dtype in (('Source', 'EventPacket', 'TimedEvent'),
                                        ('Destination', 'Replica', 'TimedReplica')):
            E.SubElement(members, 'Member', Name=member, DataType=dtype, Dimension='0')
            copied = copy.deepcopy(tags.find(f'Tag[@Name="{original}"]/Data/Structure'))
            copied.tag = 'StructureMember'
            copied.set('Name', member)
            value.append(copied)
        E.SubElement(members, 'Member', Name='Guard', DataType='DINT', Dimension='0')
        E.SubElement(value, 'DataValueMember', Name='Guard', DataType='DINT', Value='802')
        cls.bound_copy_logic(root, [('Src', 'TimedEvent', 0), ('Dst', 'TimedReplica', 0)],
                            'COP(Src.Rows[1],Dst.Rows[1],Count);')

    def test_disjoint_aoi_bindings_in_one_tag_copy_partial_fields_and_preserve_guards(self):
        e = self.checked(['BoundCopy(Worker,Shared.Source,Shared.Destination,CopyLength);',
                          'CPT(SpeedCommand,1/SpeedSetpoint);'], self.aoi_disjoint_binding_copy)
        memory = e.memory
        memory.write('SpeedSetpoint', 0)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'divide by zero'):
            e.step()
        self.assertEqual(self.snapshot(e), before)

        memory.write('SpeedSetpoint', 1)
        source = copy.deepcopy(memory.read('Shared.Source'))
        expected = copy.deepcopy(memory.read('Shared.Destination'))
        expected['Rows'][1] = source['Rows'][1]
        expected['Stamp'] = (expected['Stamp'] & ~0xffffffff) | (source['Stamp'] & 0xffffffff)
        e.step()
        self.assertEqual(memory.read('Shared.Destination'), expected)

        memory.write('CopyLength', 100000)
        e.step()
        self.assertEqual(memory.read('Shared'), {
            'Source': source, 'Destination': {**source, 'Guard': 901}, 'Guard': 802,
        })

    @staticmethod
    def aoi_logic(root):
        fill.AggregateFillTests.aoi_logic(root)
        texts = root.findall('./Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition[@Name="FillWorker"]/Routines/Routine/RLLContent/Rung/Text')
        for node, text in zip(texts, ['COP(Buffer[Position],LocalCells[Position],1);', 'CPS(LocalCells[Position],Buffer[Position],1);']):node.text = text

    def test_aoi_local_and_inout_copies_have_independent_storage_and_binding_rollback(self):
        e = self.checked(['XIC(EnabledA)FillWorker(First,Records,IndexA);', 'XIC(EnabledB)FillWorker(Second,Records,IndexB);'], self.aoi_logic)
        e.memory.write('Records[0].Count', 17); e.memory.write('Records[1].Count', 27); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before)
        e.memory.write('IndexB', 1); e.step()
        self.assertEqual((e.memory.read('First.LocalCells')[0]['Count'], e.memory.read('Second.LocalCells')[1]['Count']), (17, 27))
        e.memory.write('Records[0].Count', 19); self.assertEqual(e.memory.read('First.LocalCells')[0]['Count'], 17)
        e.memory.write('EnabledB', False); e.memory.write('IndexB', 99); e.step()
        e.memory.write('EnabledB', True); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before)

    @staticmethod
    def aoi_member_copy_logic(root):
        fill.AggregateFillTests.aoi_member_fill_logic(root)
        definition = root.find('Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition[@Name="FillWorker"]')
        rungs = definition.findall('Routines/Routine/RLLContent/Rung/Text')
        rungs[0].text = 'COP(Buffer[Position].Count,LocalCells[Position].Count,Pattern);'
        rungs[1].text = 'CPS(LocalCells[Position].Count,Buffer[Position+1].Count,100000);'

    def test_ladder_aoi_member_copy_clips_both_boundaries_and_recovers(self):
        engine = self.checked(['XIC(EnabledA)FillWorker(First,Envelope.Rows,IndexA,100000);',
                               'XIC(EnabledB)FillWorker(Second,OtherRecords,IndexB,1);'],
                              self.aoi_member_copy_logic)
        memory = engine.memory
        memory.write('IndexA', 1)
        memory.write('IndexB', 2)
        memory.write('Envelope.Rows[1].Count', 31)
        memory.write('Envelope.Rows[1].Flags[2]', True)
        memory.write('Envelope.Rows[1].Text', 'SOURCE')
        memory.write('Envelope.Rows[1].Timer.PRE', 154)
        memory.write('Envelope.Rows[2].Enabled', False)
        memory.write('OtherRecords[0].Count', 45)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)
        memory.write('IndexB', 0)
        engine.step()

        for ref in ('Envelope.Rows[2]', 'First.LocalCells[1]'):
            record = memory.read(ref)
            self.assertEqual(record['Count'], 31)
            self.assertEqual(record['Flags'], [None, None, True])
            self.assertEqual(memory.string(ref + '.Text'), 'SOURCE')
            self.assertEqual(record['Timer']['PRE'], 154)
        self.assertIs(memory.read('Envelope.Rows[2].Enabled'), False)
        self.assertEqual(memory.read('Envelope.Guard'), 94)
        self.assertEqual(memory.read('First.Guard'), 93)
        self.assertEqual(memory.read('OtherRecords[1].Count'), 45)
        self.assertIsNone(memory.read('OtherRecords[1]')['Text']['LEN'])

    @staticmethod
    def aoi_timer_image_logic(root):
        from test_numeric_copy import tag

        fill.AggregateFillTests.aoi_logic(root)
        controller = root.find('Controller')
        definition = controller.find('AddOnInstructionDefinitions/AddOnInstructionDefinition[@Name="FillWorker"]')
        params = definition.find('Parameters')
        for name in ('Raw', 'Readback'):
            E.SubElement(params, 'Parameter', Name=name, DataType='SINT', TagType='Base', Usage='InOut',
                         Required='true', Visible='true', Dimensions='13')
        rungs = definition.findall('Routines/Routine/RLLContent/Rung/Text')
        rungs[0].text = 'CPS(Raw[0],LocalCells[Position].Timer,1);'
        rungs[1].text = 'COP(LocalCells[Position].Timer,Readback[0],12);'
        tags = controller.find('Tags')
        tag(tags, 'TimerInput', 'SINT', [11, 22, 33, -95, 100, 0, 0, 0, 7, 0, 0, 0, 99], dims=(13,))
        tag(tags, 'TimerOutput', 'SINT', [98] * 13, dims=(13,))

    def test_ladder_aoi_mixed_whole_timer_and_buffer_copy_uses_record_width(self):
        engine = self.checked(['FillWorker(First,Records,IndexA,TimerInput,TimerOutput);'], self.aoi_timer_image_logic)
        memory = engine.memory
        memory.write('IndexA', 1)
        memory.write('First.LocalCells[1].Counter.ACC', 166)
        earlier = copy.deepcopy(memory.read('First.LocalCells[0]'))
        engine.step()
        self.assertEqual(memory.read('First.LocalCells[1].Timer'),
                         dict(PRE=100, ACC=7, EN=True, TT=False, DN=True))
        self.assertEqual(memory.read('First.LocalCells[1].Counter.ACC'), 166)
        self.assertEqual(memory.read('First.LocalCells[0]'), earlier)
        self.assertEqual(memory.read('TimerOutput'), [0, 0, 0, -96, 100, 0, 0, 0, 7, 0, 0, 0, 98])

    def test_grouped_radix_lengths_keep_the_logical_record_boundary(self):
        engine = self.checked(['CPS(Records[2],CopyRecords[1],16#0001 86a0);'])
        untouched = copy.deepcopy(engine.memory.read('CopyRecords[2]'))
        engine.step()
        self.assertEqual(engine.memory.read('CopyRecords[1]'), engine.memory.read('Records[2]'))
        self.assertEqual(engine.memory.read('CopyRecords[2]'), untouched)

    def test_existing_st_calls_share_selection_and_for_protects_nested_bound_members(self):
        def st(root):
            routine = root.find('./Controller/Programs/Program/Routines/Routine')
            routine.remove(routine.find('RLLContent')); routine.set('Type', 'ST')
            logic(routine, ['IF StartPB THEN CPS(Records[SourceIndex],CopyRecords[Index],Lengths[0]); END_IF;'])
        e = self.checked([], st); e.step(); e.memory.write('Lengths[0]', 1); e.memory.write('SourceIndex', 2); e.memory.write('Index', 1); e.memory.write('StartPB', True); e.step()
        self.assertEqual(e.memory.read('CopyRecords')[1]['Count'], 777)
        def loop(root):
            st(root); routine = root.find('./Controller/Programs/Program/Routines/Routine')
            routine.remove(routine.find('STContent')); logic(routine, ['FOR SpeedCommand:=0 TO CopyRecords[1].Count DO COP(Records[0],CopyRecords[0],2#0000 0010); END_FOR;'])
        self.assertTrue(any('bounds/step' in b for b in self.engine([], loop).blockers))

    def test_structural_errors_constants_and_excluded_schemas_stay_blocked(self):
        for instruction in ('COP', 'CPS'):
            for args in ('Records[99],CopyRecords[0],0', 'Records[0],CopyRecords[0],100001',
                         'Records[0],CopyRecords[0],-1', 'Records[0],CopyRecords[0],1.0',
                         'Records[0],CopyRecords[0],StartPB', 'Records[0],CopyRecords[0],Records[0].Wide'):
                self.assertTrue(self.engine([f'AFI(){instruction}({args});']).blockers, args)
        def constant(root):root.find('./Controller/Tags/Tag[@Name="CopyRecords"]').set('Constant', 'true')
        self.assertTrue(self.engine(['AFI()COP(Records[0],CopyRecords[0],1);'], constant).blockers)
        def operational(root):root.find('./Controller/DataTypes/DataType[@Name="FillCell"]/Members/Member[@Name="Timer"]').set('DataType', 'MESSAGE')
        self.assertTrue(self.engine(['AFI()COP(Records[0],CopyRecords[0],1);'], operational).blockers)
        def older(root):root.find('Controller').set('ProcessorType', '1756-L75')
        self.assertTrue(self.engine(['AFI()COP(Records[SourceIndex],CopyRecords[Index],Lengths[0]);'], older).blockers)
        report = self.checked(['AFI()COP(Records[0],CopyRecords[0],1);']).report()['aggregate_copy']
        self.assertTrue(report['available']); self.assertFalse(report['native_runtime_parity'])

    def test_mixed_ladder_copy_qualifies_the_record_containing_control(self):
        engine = self.checked(['COP(Records[0],CopyTimers[0],1);'])
        engine.memory.write('Records[0].Count', 11)
        engine.memory.write('Records[0].Measure', 1.0)
        engine.step()
        self.assertEqual(engine.memory.read('CopyTimers[0]'),
                         dict(PRE=11, ACC=0x3f800000, EN=None, TT=None, DN=None))


if __name__ == '__main__':unittest.main()
