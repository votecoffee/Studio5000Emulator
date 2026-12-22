"""Clipped numeric FLL windows, capture, scope and conservative ST effects."""
import copy
from itertools import product
import math
import struct
import unittest
from xml.etree import ElementTree as E

import test_numeric_fill as fixtures
from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


def deepcopy_members(source, offset):
    record = copy.deepcopy(source)
    for number in record.iter():
        if number.get('Value') is not None:
            number.set('Value', str(int(number.get('Value')) + offset))
    return record


def narrow_record(root, *, padded=None):
    controller = root.find('Controller')
    tags = controller.find('Tags')
    types = controller.find('DataTypes')
    fields = [
        ('Header', 'SINT', -5), ('Code', 'USINT', 240), ('Status', 'INT', -1234),
        ('Flags', 'UINT', 0x1234), ('Limit', 'INT', 0x5678), ('Bytes', 'SINT', [-1, 2, 3, 4]),
        ('Words', 'INT', [0x1122, -32767]), ('Double', 'LREAL', 1.0),
        ('Marker', 'DINT', 777), ('Spare', 'UDINT', 0x11223344),
    ]
    if padded == 'array start':
        fields.insert(2, fields.pop(5))
    if padded == 'array end':
        fields[5:6] = [('Bytes', 'SINT', [-1, 2, 3]), ('ByteGuard', 'SINT', 4)]

    members = E.SubElement(E.SubElement(types, 'DataType', Name='NumericCell', Class='User'), 'Members')
    for name, dtype, value in fields:
        dimension = len(value) if isinstance(value, list) else 0
        E.SubElement(members, 'Member', Name=name, DataType=dtype, Dimension=str(dimension))
    envelope = E.SubElement(E.SubElement(types, 'DataType', Name='NumericEnvelope', Class='User'), 'Members')
    for name, dtype, dimension in (('Lead', 'LINT', '0'), ('Cells', 'NumericCell', '2'), ('Tail', 'LINT', '0')):
        E.SubElement(envelope, 'Member', Name=name, DataType=dtype, Dimension=dimension)

    packet = E.SubElement(tags, 'Tag', Name='Packet', DataType='NumericEnvelope', TagType='Base')
    data = E.SubElement(packet, 'Data', Format='Decorated')
    record = E.SubElement(data, 'Structure', DataType='NumericEnvelope')
    E.SubElement(record, 'DataValueMember', Name='Lead', DataType='LINT', Value='123')
    cells = E.SubElement(record, 'ArrayMember', Name='Cells', DataType='NumericCell', Dimensions='2')
    for i in range(2):
        cell = E.SubElement(E.SubElement(cells, 'Element', Index=f'[{i}]'), 'Structure', DataType='NumericCell')
        for name, dtype, value in fields:
            if isinstance(value, list):
                array = E.SubElement(cell, 'ArrayMember', Name=name, DataType=dtype, Dimensions=str(len(value)))
                for j, scalar in enumerate(value):
                    E.SubElement(array, 'Element', Index=f'[{j}]', Value=str(scalar))
            else:
                saved = value + i * 1000 if name == 'Marker' else value
                E.SubElement(cell, 'DataValueMember', Name=name, DataType=dtype, Value=str(saved))
    E.SubElement(record, 'DataValueMember', Name='Tail', DataType='LINT', Value='999')
    byte_index = 2 if padded == 'array end' else 3
    E.SubElement(tags, 'Tag', Name='ByteView', TagType='Alias', AliasFor=f'Packet.Cells[0].Bytes[{byte_index}]')


class ClippedFillTests(unittest.TestCase):
    setUp = fixtures.NumericFillTests.setUp
    engine = fixtures.NumericFillTests.engine
    checked = fixtures.NumericFillTests.checked
    snapshot = staticmethod(fixtures.NumericFillTests.snapshot)
    aoi = fixtures.NumericFillTests.aoi

    def st(self, text, **kwargs):
        extra = kwargs.pop('mutate', None)
        def source(root):
            routine = root.find('./Controller/Programs/Program/Routines/Routine'); routine.set('Type', 'ST'); routine.remove(routine.find('RLLContent'))
            E.SubElement(E.SubElement(routine, 'STContent'), 'Line', Number='0').text = text
            if extra:extra(root)
        return self.engine(['NOP();'], mutate=source, **kwargs)

    def test_st_real_fill_keeps_checked_narrow_destination(self):
        e = self.st('FLL(Source,Fills[1],Mask);', source_type='REAL', dest_type='SINT', value=127.5)
        self.assertEqual(e.blockers, [])
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'SINT overflow'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        e.memory.write('Source', 126.5)
        e.step()
        self.assertEqual(e.memory.read('Fills'), [11, 126, 126, 126, 55])

    def clipped_aoi(self):
        e = self.aoi(typed=True); root = E.parse(e.project.path).getroot()
        for text in root.findall('.//AddOnInstructionDefinition/Routines/Routine/RLLContent/Rung/Text'):
            text.text = text.text.replace('FLL(Value,Buffer[Index],2)', 'FLL(Value,Buffer[Index],100000)').replace('FLL(Value,Stack[0],2)', 'FLL(Value,Stack[0],100000)')
        E.ElementTree(root).write(e.project.path, encoding='utf8', xml_declaration=True); e = Engine(Project(e.project.path)); self.assertEqual(e.blockers, []); return e

    def test_all_sixteen_type_pairs_clip_without_changing_conversion(self):
        for source in ('SINT', 'INT', 'DINT', 'REAL'):
            for dest in ('SINT', 'INT', 'DINT', 'REAL'):
                value = 3.5 if source == 'REAL' else 3
                result = 3.5 if source == dest == 'REAL' else 4 if source == 'REAL' else 3
                e = self.checked(['FLL(Source,Fills[3],Mask);'], source_type=source, dest_type=dest, value=value, count=100000); e.step()
                self.assertEqual(e.memory.read('Fills'), [11, 22, 33, result, result]); self.assertEqual(e.memory.read('Source'), value)

    def test_whole_array_and_scalar_destinations_clip_at_their_own_ends(self):
        e = self.checked(['FLL(Source,Fills,100000)FLL(Source,Dest,100000);'], source_type='REAL', dest_type='INT', value=3.5); e.step()
        self.assertEqual(e.memory.read('Fills'), [4] * 5); self.assertEqual(e.memory.read('Dest'), 4)

    def test_source_and_length_are_captured_before_clipped_overlap_stores(self):
        e = self.checked(['FLL(Fills[1],Fills[0],Fills[0]);'], dest_type='DINT'); e.memory.write('Fills[0]', 100000); e.step()
        self.assertEqual(e.memory.read('Fills'), [22] * 5)

    def test_zero_length_skips_unknown_source_and_still_checks_destination(self):
        e = self.checked(['FLL(Source,Fills[Dest],0);']); e.memory.values['source'] = None; e.step()
        self.assertEqual(e.memory.read('Fills'), [11, 22, 33, 44, 55]); e.memory.write('Dest', 99); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before)

    def test_false_call_keeps_invalid_destination_and_length_dormant(self):
        e = self.checked(['XIC(StartPB)FLL(Source,Fills[Dest],Mask);'], value=4660, count=100000); e.memory.write('Dest', 99); e.step()
        e.memory.write('StartPB', True); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before); e.memory.write('Dest', 3); e.step(); self.assertEqual(e.memory.read('Fills'), [11, 22, 33, 52, 52])
        e.memory.write('StartPB', False); e.memory.write('Mask', -1); e.step()

    def test_st_clipped_fill_propagates_an_omitted_integer_source_into_real_elements(self):
        def unknown(root):
            inputs = root.find('./Controller/Tags/Tag[@Name="Inputs"]/Data/Array')
            inputs.remove(inputs[0])

        e = self.st('FLL(Inputs[0],Fills[3],Mask);', dest_type='REAL', count=100000, mutate=unknown)
        self.assertEqual(e.blockers, [])
        e.step()
        self.assertEqual(e.memory.read('Fills'), [11.0, 22.0, 33.0, None, None])
        e.memory.write('Inputs[0]', -4660)
        e.step()
        self.assertEqual(e.memory.read('Fills'), [11.0, 22.0, 33.0, -4660.0, -4660.0])

    def test_multidimensional_tail_is_row_major_and_bounded(self):
        def matrix(root):
            tag = root.find('./Controller/Tags/Tag[@Name="Fills"]'); tag.set('Dimensions', '2,3'); array = tag.find('Data/Array'); array.clear(); array.attrib.update(DataType='SINT', Dimensions='2,3')
            for i in range(6):E.SubElement(array, 'Element', Index=f'[{i//3},{i%3}]', Value=str(i))
        e = self.checked(['FLL(Source,Fills[0,2],100000);'], value=128, mutate=matrix); e.step(); self.assertEqual(e.memory.read('Fills'), [[0, 1, -128], [-128, -128, -128]])

    def test_member_array_in_record_with_bool_uses_ladder_base_tag_boundary(self):
        def member(root):
            controller = root.find('Controller'); types = controller.find('DataTypes'); dtype = E.SubElement(types, 'DataType', Name='Packet', Family='NoFamily', Class='User'); members = E.SubElement(dtype, 'Members')
            E.SubElement(members, 'Member', Name='Values', DataType='SINT', Dimension='3'); E.SubElement(members, 'Member', Name='Guard', DataType='DINT', Dimension='0')
            E.SubElement(members, 'Member', Name='Ready', DataType='BOOL', Dimension='0')
            tag = E.SubElement(controller.find('Tags'), 'Tag', Name='Packet1', DataType='Packet', TagType='Base'); record = E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'Structure', DataType='Packet'); array = E.SubElement(record, 'ArrayMember', Name='Values', DataType='SINT', Dimensions='3')
            for i, value in enumerate((11, 22, 33)):E.SubElement(array, 'Element', Index=f'[{i}]', Value=str(value))
            E.SubElement(record, 'DataValueMember', Name='Guard', DataType='DINT', Value='777'); E.SubElement(controller.find('Tags'), 'Tag', Name='View', TagType='Alias', AliasFor='Packet1.Values')
            E.SubElement(record, 'DataValueMember', Name='Ready', DataType='BOOL', Value='1')
        engine = self.checked(['FLL(Source,View[1],Mask);'], value=128, count=3, mutate=member)
        memory = engine.memory
        engine.step()
        self.assertEqual(memory.read('Packet1.Values'), [11, -128, -128])
        self.assertEqual(memory.read('Packet1.Guard'), 777)
        self.assertIs(memory.read('Packet1.Ready'), True)
        memory.write('Mask', 100000)
        engine.step()
        self.assertEqual(memory.read('Packet1.Guard'), -2139062144)
        self.assertIs(memory.read('Packet1.Ready'), False)

        st = self.st('FLL(Source,View[1],100000);', value=99, mutate=member)
        self.assertEqual(st.blockers, [])
        st.step()
        self.assertEqual(st.memory.read('Packet1.Values'), [11, 99, 99])
        self.assertEqual(st.memory.read('Packet1.Guard'), 777)
        self.assertIs(st.memory.read('Packet1.Ready'), True)

    def test_ladder_numeric_fill_updates_packed_array_words_and_explicit_hosts(self):
        from test_numeric_copy import NumericCopyTests

        def prepare(root):
            NumericCopyTests.packed_array_records(root, count=33, header='DINT')
            NumericCopyTests.hidden_bit_records(root)

        engine = self.checked(['FLL(16#8002_0181,Packets[0].Header,3);',
                               'FLL(16#0400_0085,HostView.Header,3);'], mutate=prepare)
        memory = engine.memory
        memory.write('HostRows[1].Tail', 42)
        before = copy.deepcopy(memory.read('Packets[1]'))
        engine.step()
        self.assertEqual([index for index, flag in enumerate(memory.read('Packets[0].Flags')) if flag],
                         [0, 7, 8, 17, 31, 32])
        self.assertEqual(memory.read('Packets[0].Tail'), 999)
        self.assertEqual(memory.read('Packets[1]'), before)
        self.assertEqual(memory.read('HostRows[1]'), {
            'Header': 0x04000085, 'Count': 0x0400, 'High': True, 'Ready': True, 'AuxActive': True, 'Tail': 42,
        })

    def test_ladder_fill_from_string_data_reaches_part_of_a_numeric_field(self):
        from test_numeric_copy import NumericCopyTests

        engine = self.checked(['FLL(Source,RowLabel.DATA[4],5);'],
                              value=90, mutate=NumericCopyTests.nested_string_packets)
        memory = engine.memory
        memory.write('RowLabel', 'ABCxy')
        memory.values['source'] = None
        memory.write('Catalog.Rows[1].Result', 0x12345678)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'omitted bytes in only part'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)
        memory.write('Source', 90)
        engine.step()
        self.assertEqual(memory.string('RowLabel'), 'ABCxZ')
        self.assertEqual(memory.read('Catalog.Rows[1].Result'), 0x1234565a)
        self.assertEqual(memory.read('Catalog.Tail'), 777)

    def test_ladder_fill_covers_whole_control_fields_and_rolls_back_later_faults(self):
        from test_numeric_copy import NumericCopyTests

        engine = self.checked(['FLL(Source,Packet.Header,4);', 'CPT(SpeedCommand,1/SpeedSetpoint);'],
                              value=0x25010203, mutate=NumericCopyTests.control_records)
        memory = engine.memory
        memory.write('SpeedSetpoint', 0)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'divide by zero'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)
        memory.write('SpeedSetpoint', 1)
        engine.step()
        self.assertEqual(memory.read('Packet'), {
            'Header': 0x25010203, 'Guard': 99,
            'QueueState': dict(LEN=0x25010203, POS=0x25010203, EN=False, EU=False, DN=True, EM=False,
                               ER=False, UL=True, IN=False, FD=True),
        })

    def test_ladder_member_fill_reaches_all_five_temporal_types_from_an_alias(self):
        from test_numeric_copy import NumericCopyTests

        engine = self.checked(['FLL(Source,TimeView.Kind,Mask);'], value=5, count=100000,
                              mutate=NumericCopyTests.temporal_records)
        memory = engine.memory
        guard = copy.deepcopy(memory.read('TimeRows[0]'))
        engine.step()
        self.assertEqual(memory.read('TimeRows[0]'), guard)
        wide_ticks = 0x0000000500000005
        self.assertEqual(memory.read('TimeRows[1]'), {
            'Kind': 5, 'Samples': [5, 5], 'Elapsed': wide_ticks, 'Delay': wide_ticks,
            'Stamp': wide_ticks, 'StampNs': wide_ticks, 'Tail': 5,
        })
        memory.values['source'] = None
        engine.step()
        self.assertEqual(memory.read('TimeRows[1]'), {
            'Kind': None, 'Samples': [None, None], 'Elapsed': None, 'Delay': None,
            'Stamp': None, 'StampNs': None, 'Tail': None,
        })
        self.assertEqual(memory.read('TimeRows[0]'), guard)

    def test_ladder_member_fill_preserves_partial_date_bytes_and_rolls_back_invalid_ticks(self):
        from test_numeric_copy import NumericCopyTests

        engine = self.checked(['MOV(71,SpeedCommand);', 'FLL(Source,TimeView.Kind,Mask);'],
                              value=-1, count=10, mutate=NumericCopyTests.temporal_records)
        memory = engine.memory
        stamp = 1767225600000001
        memory.write('TimeView.Stamp', stamp)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'DT requires exact ticks'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)

        memory.write('Mask', 9)
        memory.values['source'] = None
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'omitted bytes in only part'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)

        memory.write('Source', -1)
        engine.step()
        record = memory.read('TimeRows[1]')
        self.assertEqual(record['Stamp'], stamp | 0xffffffff)
        self.assertEqual(record['StampNs'], 0)

    def test_ladder_numeric_member_fill_continues_into_later_nested_rows_only(self):
        from test_numeric_copy import NumericCopyTests

        engine = self.checked(['FLL(Source,Catalog.Rows[0].Result,100000);',
                               'CPT(SpeedCommand,1/SpeedSetpoint);'],
                              value=3, mutate=NumericCopyTests.nested_packets_with_pid)
        memory = engine.memory
        memory.write('Catalog.Rows[0].Label', 'hold')
        memory.write('Catalog.Caption', 'keep')
        memory.write('Catalog.Loop.CTL', 13)
        memory.write('SpeedSetpoint', 0)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'divide by zero'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)

        memory.write('SpeedSetpoint', 1)
        engine.step()
        self.assertEqual(memory.read('Catalog.Rows[0].Result'), 3)
        self.assertEqual(memory.string('Catalog.Rows[0].Label'), 'hold')
        self.assertEqual(memory.read('Catalog.Rows[1]'), {
            'Code': 3, 'Label': {'LEN': 3, 'DATA': [3, 0, 0, 0, 3]}, 'Result': 3,
        })
        self.assertEqual(memory.string('Catalog.Caption'), 'keep')
        self.assertEqual(memory.read('Catalog.Loop.CTL'), 13)
        self.assertEqual(memory.read('Catalog.Tail'), 777)

    @staticmethod
    def flat_dint_record(root):
        controller = root.find('Controller')
        schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name='FlatDints', Family='NoFamily', Class='User')
        members = E.SubElement(schema, 'Members')
        tags = controller.find('Tags')
        tag = E.SubElement(tags, 'Tag', Name='Packet1', DataType='FlatDints', TagType='Base')
        data = E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'Structure', DataType='FlatDints')
        for name, values in (('Head', 7), ('Values', [11, 22, 33]), ('Next', [44, 55]), ('Tail', 66)):
            extent = len(values) if isinstance(values, list) else 0
            E.SubElement(members, 'Member', Name=name, DataType='DINT', Dimension=str(extent))
            if extent:
                array = E.SubElement(data, 'ArrayMember', Name=name, DataType='DINT', Dimensions=str(extent))
                for index, value in enumerate(values):
                    E.SubElement(array, 'Element', Index=f'[{index}]', Value=str(value))
            else:
                E.SubElement(data, 'DataValueMember', Name=name, DataType='DINT', Value=str(values))
        E.SubElement(tags, 'Tag', Name='View', TagType='Alias', AliasFor='Packet1.Values')

    @classmethod
    def flat_dint_array(cls, root, *, shape=(3,)):
        cls.flat_dint_record(root)
        tags = root.find('Controller/Tags')
        tag = tags.find("Tag[@Name='Packet1']")
        dimension_text = ','.join(map(str, shape))
        tag.set('Dimensions', dimension_text)
        data = tag.find('Data')
        saved = data.find('Structure')
        data.remove(saved)
        array = E.SubElement(data, 'Array', DataType='FlatDints', Dimensions=dimension_text)
        for index, coordinate in enumerate(product(*(range(extent) for extent in shape))):
            position = '[' + ','.join(map(str, coordinate)) + ']'
            E.SubElement(array, 'Element', Index=position).append(deepcopy_members(saved, 100 * index))
        selected = (1,) if len(shape) == 1 else (0, *(extent - 1 for extent in shape[1:]))
        address = ','.join(map(str, selected))
        tags.find("Tag[@Name='View']").set('AliasFor', f'Packet1[{address}].Next[1]')

    @classmethod
    def nested_dint_record(cls, root):
        cls.flat_dint_record(root)
        controller = root.find('Controller')
        types = controller.find('DataTypes')
        schema = E.SubElement(types, 'DataType', Name='Envelope', Family='NoFamily', Class='User')
        members = E.SubElement(schema, 'Members')
        for name, dtype, extent in (('Lead', 'DINT', '0'), ('Child', 'FlatDints', '0'),
                                    ('Rows', 'FlatDints', '2'), ('Tail', 'DINT', '0')):
            E.SubElement(members, 'Member', Name=name, DataType=dtype, Dimension=extent)
        tags = controller.find('Tags')
        tag = tags.find("Tag[@Name='Packet1']")
        tag.set('DataType', 'Envelope')
        data = tag.find('Data')
        source = data.find('Structure')
        data.remove(source)
        record = E.SubElement(data, 'Structure', DataType='Envelope')
        E.SubElement(record, 'DataValueMember', Name='Lead', DataType='DINT', Value='1')
        child = deepcopy_members(source, 100)
        child.tag = 'StructureMember'
        child.set('Name', 'Child')
        record.append(child)
        rows = E.SubElement(record, 'ArrayMember', Name='Rows', DataType='FlatDints', Dimensions='2')
        for i, offset in enumerate((200, 300)):
            E.SubElement(rows, 'Element', Index=f'[{i}]').append(deepcopy_members(source, offset))
        E.SubElement(record, 'DataValueMember', Name='Tail', DataType='DINT', Value='999')
        tags.find("Tag[@Name='View']").set('AliasFor', 'Packet1.Child.Next[1]')

    @classmethod
    def mixed_word_record(cls, root):
        cls.nested_dint_record(root)
        members = root.find("./Controller/DataTypes/DataType[@Name='FlatDints']/Members")
        data = root.find("./Controller/Tags/Tag[@Name='Packet1']/Data")
        for name, dtype in (('Values', 'UDINT'), ('Next', 'REAL')):
            members.find(f"Member[@Name='{name}']").set('DataType', dtype)
            for member in data.findall(f".//ArrayMember[@Name='{name}']"):
                member.set('DataType', dtype)

    def test_dint_fill_crosses_nested_members_and_stops_at_the_base_tag(self):
        engine = self.checked(['FLL(Source,View,Mask);'], value=-17, count=4,
                              mutate=self.nested_dint_record)
        memory = engine.memory
        guard = copy.deepcopy(memory.read('Fills'))
        engine.step()
        self.assertEqual(memory.read('Packet1.Child.Next'), [144, -17])
        self.assertEqual(memory.read('Packet1.Child.Tail'), -17)
        self.assertEqual(memory.read('Packet1.Rows[0]'),
                         {'Head': -17, 'Values': [-17, 222, 233], 'Next': [244, 255], 'Tail': 266})
        self.assertEqual(memory.read('Packet1.Rows[1].Head'), 307)

        memory.write('Mask', 100000)
        engine.step()
        self.assertEqual(memory.read('Packet1.Rows[1]'),
                         {'Head': -17, 'Values': [-17] * 3, 'Next': [-17] * 2, 'Tail': -17})
        self.assertEqual(memory.read('Packet1.Tail'), -17)
        self.assertEqual(memory.read('Packet1.Lead'), 1)
        self.assertEqual(memory.read('Fills'), guard)

    def test_dint_fill_from_a_nested_scalar_rolls_back_and_retries(self):
        engine = self.checked(['FLL(Source,Packet1.Rows[Dest].Tail,3);',
                               'CPT(SpeedCommand,1/SpeedSetpoint);'],
                              value=143, mutate=self.nested_dint_record)
        memory = engine.memory
        memory.write('Dest', 0)
        memory.write('SpeedSetpoint', 0)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)

        memory.write('SpeedSetpoint', 1)
        engine.step()
        self.assertEqual(memory.read('Packet1.Rows[0].Tail'), 143)
        self.assertEqual(memory.read('Packet1.Rows[1]'),
                         {'Head': 143, 'Values': [143, 322, 333], 'Next': [344, 355], 'Tail': 366})

    def test_dint_member_fill_repeats_the_initial_conversion_across_32_bit_fields(self):
        engine = self.checked(['FLL(Source,Packet1.Child.Tail,7);'],
                              source_type='REAL', value=1065353216.0, mutate=self.mixed_word_record)
        engine.step()
        memory = engine.memory
        self.assertEqual(memory.read('Packet1.Child.Tail'), 0x3f800000)
        self.assertEqual(memory.read('Packet1.Rows[0]'),
                         {'Head': 0x3f800000, 'Values': [0x3f800000] * 3,
                          'Next': [1.0, 1.0], 'Tail': 266})
        self.assertEqual(memory.read('Source'), 1065353216.0)
        self.assertEqual(memory.read('Packet1.Child.Next[1]'), 155.0)

    def test_real_member_fill_reinterprets_the_fp_image_in_following_integers(self):
        engine = self.checked(['FLL(Source,View,4);'], value=1, mutate=self.mixed_word_record)
        engine.step()
        memory = engine.memory
        self.assertEqual(memory.read('Packet1.Child.Next'), [144.0, 1.0])
        self.assertEqual(memory.read('Packet1.Child.Tail'), 0x3f800000)
        self.assertEqual(memory.read('Packet1.Rows[0].Head'), 0x3f800000)
        self.assertEqual(memory.read('Packet1.Rows[0].Values'), [0x3f800000, 222, 233])

    def test_mixed_fill_preserves_signed_zero_and_retries_after_late_fault(self):
        engine = self.checked(['FLL(Source,Packet1.Rows[Dest].Next[1],Mask);',
                               'CPT(SpeedCommand,1/SpeedSetpoint);'],
                              source_type='REAL', value=-0.0, count=100000, mutate=self.mixed_word_record)
        memory = engine.memory
        memory.write('Dest', 1)
        memory.write('SpeedSetpoint', 0)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)

        memory.write('SpeedSetpoint', 1)
        engine.step()
        self.assertEqual(math.copysign(1, memory.read('Packet1.Rows[1].Next[1]')), -1)
        self.assertEqual(memory.read('Packet1.Rows[1].Tail'), -2147483648)
        self.assertEqual(memory.read('Packet1.Tail'), -2147483648)
        self.assertEqual(memory.read('Packet1.Rows[1].Next[0]'), 344.0)
        self.assertEqual(memory.read('Fills'), [11, 22, 33, 44, 55])

    def test_narrow_fill_uses_the_starting_width_and_preserves_partial_int_bytes(self):
        engine = self.checked(['FLL(Source,ByteView,4);'], value=0x12345678, mutate=narrow_record)
        engine.step()
        memory = engine.memory
        self.assertEqual(memory.read('Packet.Cells[0].Bytes'), [-1, 2, 3, 0x78])
        self.assertEqual(memory.read('Packet.Cells[0].Words'), [0x7878, -32648])
        self.assertEqual(memory.read('Packet.Cells[0].Double'), 1.0)
        self.assertEqual(memory.read('Source'), 0x12345678)

    @staticmethod
    def omitted_mixed_source(root):
        narrow_record(root)
        inputs = root.find('./Controller/Tags/Tag[@Name="Inputs"]/Data/Array')
        inputs.remove(inputs[0])

    def test_omitted_fill_preserves_whole_mixed_fields_and_faults_on_partial_fields(self):
        engine = self.checked(['XIC(StartPB)FLL(Inputs[0],ByteView,Mask);',
                               'CPT(SpeedCommand,1/SpeedSetpoint);'],
                              count=4, mutate=self.omitted_mixed_source)
        m = engine.memory
        m.write('StartPB', True)
        m.write('SpeedSetpoint', 1)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'FLL cannot store omitted bytes'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)

        m.write('Mask', 3)
        m.write('SpeedSetpoint', 0)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)

        m.write('SpeedSetpoint', 1)
        engine.step()
        self.assertEqual(m.read('Packet.Cells[0].Bytes'), [-1, 2, 3, None])
        self.assertEqual(m.read('Packet.Cells[0].Words'), [None, -32767])
        self.assertEqual(m.read('Packet.Cells[0].Double'), 1.0)
        self.assertEqual(m.read('Packet.Cells[1].Words'), [0x1122, -32767])

        m.write('Inputs[0]', 0x12345678)
        engine.step()
        self.assertEqual(m.read('Packet.Cells[0].Bytes'), [-1, 2, 3, 0x78])
        self.assertEqual(m.read('Packet.Cells[0].Words'), [0x7878, -32767])

    def test_narrow_fill_partial_lreal_needs_known_bytes_and_rolls_back(self):
        engine = self.checked(['FLL(Source,Packet.Cells[1].Words[1],2);',
                               'CPT(SpeedCommand,1/SpeedSetpoint);'],
                              value=4660.0, source_type='REAL', mutate=narrow_record)
        memory = engine.memory
        memory.values['packet']['Cells'][1]['Double'] = None
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'Partial FLL destination'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)

        memory.write('Packet.Cells[1].Double', 1.0)
        memory.write('SpeedSetpoint', 0)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)

        memory.write('SpeedSetpoint', 1)
        engine.step()
        self.assertEqual(memory.read('Packet.Cells[1].Words'), [0x1122, 0x1234])
        self.assertEqual(struct.pack('<d', memory.read('Packet.Cells[1].Double')),
                         bytes.fromhex('341200000000f03f'))
        self.assertEqual(memory.read('Packet.Cells[1].Marker'), 1777)

    def test_dint_fill_repeats_across_narrow_fields_and_clips_at_the_base_tag(self):
        engine = self.checked(['FLL(Source,Packet.Cells[Dest].Marker,Mask);'],
                              value=0x3ff00000, count=100000, mutate=narrow_record)
        engine.step()
        memory = engine.memory
        self.assertEqual(memory.read('Packet.Cells[0].Words'), [0x1122, -32767])
        self.assertEqual(memory.read('Packet.Cells[0].Marker'), 0x3ff00000)
        self.assertEqual(memory.read('Packet.Cells[1].Bytes'), [0, 0, -16, 63])
        self.assertEqual(struct.pack('<d', memory.read('Packet.Cells[1].Double')),
                         bytes.fromhex('0000f03f0000f03f'))
        self.assertEqual(memory.read('Packet.Tail'), 0x3ff000003ff00000)
        self.assertEqual(memory.read('Fills'), [11, 22, 33, 44, 55])

    def test_narrow_fill_counts_padding_before_reaching_later_fields(self):
        engine = self.checked(['FLL(Source,ByteView,Mask);'], value=0x78, count=2,
                              mutate=lambda root: narrow_record(root, padded='array end'))
        engine.step()
        memory = engine.memory
        self.assertEqual(memory.read('Packet.Cells[0].Bytes'), [-1, 2, 0x78])
        self.assertEqual(memory.read('Packet.Cells[0].ByteGuard'), 4)
        self.assertEqual(memory.read('Packet.Cells[0].Words'), [0x1122, -32767])

        memory.write('Mask', 7)
        memory.values['source'] = None
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'omitted bytes in only part'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)

        memory.write('Source', 0x78)
        engine.step()
        self.assertEqual(memory.read('Packet.Cells[0].ByteGuard'), 0x78)
        self.assertEqual(memory.read('Packet.Cells[0].Words'), [0x1178, -32767])
        self.assertEqual(memory.read('Packet.Cells[1].Bytes'), [-1, 2, 3])

    def test_fill_crosses_padded_record_stride_at_a_multidimensional_row_boundary(self):
        def padded(root):
            self.flat_dint_array(root, shape=(2, 3))
            schema = root.find(".//DataType[@Name='FlatDints']/Members/Member[@Name='Tail']")
            schema.set('DataType', 'SINT')
            tag = root.find(".//Tag[@Name='Packet1']")
            for tail in tag.findall(".//DataValueMember[@Name='Tail']"):
                tail.set('DataType', 'SINT')
                tail.set('Value', '42')

        engine = self.checked(['FLL(16#78,Packet1[0,2].Tail,5);'], mutate=padded)
        engine.step()
        memory = engine.memory
        self.assertEqual(memory.read('Packet1[0,2].Tail'), 0x78)
        self.assertEqual(memory.read('Packet1[1,0].Head'), 0x178)
        self.assertEqual(memory.read('Packet1[1,0].Values'), [311, 322, 333])
        self.assertEqual(memory.read('Packet1[1,1].Head'), 407)

    def test_st_fill_keeps_logical_clipping_for_padded_records(self):
        def mixed(root):
            self.nested_dint_record(root)
            schema = root.find(".//DataType[@Name='Envelope']/Members/Member[@Name='Tail']")
            schema.set('DataType', 'SINT')
            saved = root.find(".//Tag[@Name='Packet1']/Data/Structure/DataValueMember[@Name='Tail']")
            saved.set('DataType', 'SINT')
            saved.set('Value', '99')

        engine = self.st('FLL(Source,View,100000);', value=143, mutate=mixed)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        engine.step()
        self.assertEqual(memory.read('Packet1.Child.Next'), [144, 143])
        self.assertEqual(memory.read('Packet1.Child.Tail'), 166)
        self.assertEqual(memory.read('Packet1.Rows[0].Head'), 207)

    def test_flat_dint_array_fill_crosses_elements_and_clips_at_the_base_tag(self):
        engine = self.checked(['FLL(Source,View,Mask);'], value=1024, count=4,
                              mutate=self.flat_dint_array)
        memory = engine.memory
        first = copy.deepcopy(memory.read('Packet1[0]'))
        guard = copy.deepcopy(memory.read('Fills'))
        engine.step()
        self.assertEqual(memory.read('Packet1[0]'), first)
        self.assertEqual(memory.read('Packet1[1]'),
                         {'Head': 107, 'Values': [111, 122, 133], 'Next': [144, 1024], 'Tail': 1024})
        self.assertEqual(memory.read('Packet1[2]'),
                         {'Head': 1024, 'Values': [1024, 222, 233], 'Next': [244, 255], 'Tail': 266})

        memory.write('Mask', 100000)
        memory.write('Source', -37)
        engine.step()
        self.assertEqual(memory.read('Packet1[0]'), first)
        self.assertEqual(memory.read('Packet1[1]'),
                         {'Head': 107, 'Values': [111, 122, 133], 'Next': [144, -37], 'Tail': -37})
        self.assertEqual(memory.read('Packet1[2]'),
                         {'Head': -37, 'Values': [-37, -37, -37], 'Next': [-37, -37], 'Tail': -37})
        self.assertEqual(memory.read('Fills'), guard)

    def test_flat_dint_array_fill_restores_both_elements_on_a_later_fault(self):
        engine = self.checked(['FLL(Source,Packet1[Dest].Tail,3);', 'CPT(SpeedCommand,1/SpeedSetpoint);'],
                              value=143, mutate=self.flat_dint_array)
        memory = engine.memory
        memory.write('Dest', 1)
        memory.write('SpeedSetpoint', 0)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)

        memory.write('SpeedSetpoint', 1)
        engine.step()
        self.assertEqual(memory.read('Packet1[1].Tail'), 143)
        self.assertEqual(memory.read('Packet1[2]'),
                         {'Head': 143, 'Values': [143, 222, 233], 'Next': [244, 255], 'Tail': 266})

    def test_flat_dint_record_matrix_follows_row_order_and_clips_at_the_base(self):
        def matrix(root):
            self.flat_dint_array(root, shape=(2, 3))

        engine = self.checked(['FLL(Source,View,Mask);'], value=1024, count=4, mutate=matrix)
        memory = engine.memory
        guard = copy.deepcopy(memory.read('Fills'))
        first = copy.deepcopy(memory.read('Packet1[0,1]'))
        engine.step()
        self.assertEqual(memory.read('Packet1[0,1]'), first)
        self.assertEqual(memory.read('Packet1[0,2].Next'), [244, 1024])
        self.assertEqual(memory.read('Packet1[0,2].Tail'), 1024)
        self.assertEqual(memory.read('Packet1[1,0]'),
                         {'Head': 1024, 'Values': [1024, 322, 333], 'Next': [344, 355], 'Tail': 366})

        memory.write('Mask', 100000)
        engine.step()
        self.assertEqual(memory.read('Packet1[1,2]'),
                         {'Head': 1024, 'Values': [1024] * 3, 'Next': [1024] * 2, 'Tail': 1024})
        self.assertEqual(memory.read('Fills'), guard)

    def test_flat_dint_record_cube_crosses_a_plane_and_rolls_back(self):
        def cube(root):
            self.flat_dint_array(root, shape=(2, 2, 3))

        engine = self.checked(['FLL(Source,Packet1[0,1,Dest].Tail,3);',
                               'CPT(SpeedCommand,1/SpeedSetpoint);'],
                              value=143, mutate=cube)
        memory = engine.memory
        memory.write('Dest', 2)
        memory.write('SpeedSetpoint', 0)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)

        memory.write('SpeedSetpoint', 1)
        engine.step()
        self.assertEqual(memory.read('Packet1[0,1,2].Tail'), 143)
        self.assertEqual(memory.read('Packet1[1,0,0]'),
                         {'Head': 143, 'Values': [143, 622, 633], 'Next': [644, 655], 'Tail': 666})

    def test_flat_dint_fill_follows_member_order_and_clips_at_the_base_tag(self):
        engine = self.checked(['FLL(Source,View[Dest],Mask);'], value=1024, count=3,
                              mutate=self.flat_dint_record)
        memory = engine.memory
        memory.write('Dest', 1)
        engine.step()
        self.assertEqual(memory.read('Packet1'),
                         {'Head': 7, 'Values': [11, 1024, 1024], 'Next': [1024, 55], 'Tail': 66})

        guard = copy.deepcopy(memory.read('Fills'))
        memory.write('Mask', 100000)
        memory.write('Source', -37)
        engine.step()
        self.assertEqual(memory.read('Packet1'),
                         {'Head': 7, 'Values': [11, -37, -37], 'Next': [-37, -37], 'Tail': -37})
        self.assertEqual(memory.read('Fills'), guard)

    def test_flat_dint_fill_from_a_scalar_member_rolls_back_with_a_later_fault(self):
        engine = self.checked(['FLL(Source,Packet1.Head,4);', 'CPT(SpeedCommand,1/Dest);'],
                              value=143, mutate=self.flat_dint_record)
        memory = engine.memory
        memory.write('Dest', 0)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)

        memory.write('Dest', 1)
        engine.step()
        self.assertEqual(memory.read('Packet1'),
                         {'Head': 143, 'Values': [143, 143, 143], 'Next': [44, 55], 'Tail': 66})

    def test_st_flat_dint_fill_keeps_the_selected_member_boundary(self):
        engine = self.st('FLL(Source,View[1],100000);', value=1024, mutate=self.flat_dint_record)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('Packet1'),
                         {'Head': 7, 'Values': [11, 1024, 1024], 'Next': [44, 55], 'Tail': 66})

    def test_bad_lengths_conversion_ranges_and_later_faults_are_atomic(self):
        for count in (-1, 100001):
            e = self.checked(['XIC(StartPB)FLL(Source,Fills[3],Mask);'], count=count); e.step(); e.memory.write('StartPB', True); before = self.snapshot(e)
            with self.assertRaises(ModelError):e.step()
            self.assertEqual(self.snapshot(e), before)
        e = self.checked(['XIC(StartPB)FLL(Source,Fills[3],Mask);'], source_type='REAL', dest_type='DINT', value=3.4e38, count=100000); e.step(); e.memory.write('StartPB', True); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'overflow'):e.step()
        self.assertEqual(self.snapshot(e), before)
        e = self.checked(['XIC(StartPB)FLL(Source,Fills[3],Mask)CPT(SpeedCommand,1/Dest);'], value=4660, count=100000); e.step(); e.memory.write('StartPB', True); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'zero'):e.step()
        self.assertEqual(self.snapshot(e), before); e.memory.write('Dest', 1); e.step(); self.assertEqual(e.memory.read('Fills')[3:], [52, 52])

    def test_existing_aoi_inout_and_typed_local_arrays_clip_independently(self):
        e = self.clipped_aoi(); e.step()
        self.assertEqual(e.memory.read('BufferA'), [101] + [22136] * 5); self.assertEqual(e.memory.read('BufferB')[2:], [-129] * 4)
        self.assertEqual(e.memory.read('DriverA.Stack'), [120] * 4); self.assertEqual(e.memory.read('DriverB.Stack'), [127] * 4)
        e = self.clipped_aoi(); e.memory.write('FaultDivisor', 0); before = self.snapshot(e)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(self.snapshot(e), before)

    def test_grouped_length_clips_and_negative_word_fails_atomically(self):
        engine = self.checked(['FLL(99,Fills[3],16#0001 86a0);'])
        engine.step()
        self.assertEqual(engine.memory.read('Fills'), [11, 22, 33, 99, 99])
        guarded = self.checked(['MOV(31,Dest);', 'FLL(99,Fills[3],16#ffff ffff);'])
        before = self.snapshot(guarded)
        with self.assertRaisesRegex(ModelError, 'length must be an integer in 0'):
            guarded.step()
        self.assertEqual(self.snapshot(guarded), before)

    def test_emulator_st_extension_clips_and_protects_the_complete_for_window(self):
        e = self.st('FLL(Source,Fills[3],100000);', value=4660); self.assertEqual(e.blockers, []); e.step(); self.assertEqual(e.memory.read('Fills'), [11, 22, 33, 52, 52])
        e = self.st('FOR Dest:=0 TO Fills[0] DO FLL(Source,Fills[3],16#0001 86a0); END_FOR;', dest_type='DINT', value=3); self.assertEqual(e.blockers, []); e.step(); self.assertEqual(e.memory.read('Fills'), [11, 22, 33, 3, 3])
        e = self.st('FOR Dest:=0 TO Fills[4] DO FLL(Source,Fills[3],16#0001 86a0); END_FOR;', dest_type='DINT'); self.assertTrue(e.blockers)

    def test_st_dynamic_alias_effects_are_conservative_and_zero_literal_is_empty(self):
        def view(root):E.SubElement(root.find('./Controller/Tags'), 'Tag', Name='View', TagType='Alias', AliasFor='Fills[Mask]')
        e = self.st('FOR Dest:=0 TO Fills[0] DO FLL(Source,View,1); END_FOR;', dest_type='DINT', count=3, mutate=view); self.assertTrue(e.blockers)
        e = self.st('FOR Dest:=0 TO Fills[0] DO FLL(Source,View,2#0000 0000); END_FOR;', dest_type='DINT', count=3, mutate=view); self.assertEqual(e.blockers, []); e.step(); self.assertEqual(e.memory.read('Fills'), [11, 22, 33, 44, 55])

    def test_st_fixed_alias_uses_clipped_fill_window(self):
        def fixed_view(root):
            tags = root.find('./Controller/Tags')
            E.SubElement(tags, 'Tag', Name='FillStart', TagType='Alias', AliasFor='Fills[16#3U]')
            E.SubElement(tags, 'Tag', Name='View', TagType='Alias', AliasFor='FillStart')

        engine = self.st('FOR Dest:=0 TO Fills[0] DO FLL(Source,View,3); END_FOR;',
                         dest_type='DINT', value=3, mutate=fixed_view)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('Fills'), [11, 22, 33, 3, 3])

        engine = self.st('FOR Dest:=0 TO Fills[4L] DO FLL(Source,View,3); END_FOR;',
                         dest_type='DINT', mutate=fixed_view)
        self.assertIn('FOR body cannot modify tags used by its bounds/step', str(engine.blockers))

    def test_st_runtime_fill_length_stays_in_the_fixed_destination_suffix(self):
        text = 'FOR Dest:=0 TO Fills[0] DO FLL(Source,Fills[16#3U],Mask); END_FOR;'
        engine = self.st(text, dest_type='DINT', value=3, count=0)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('Fills'), [11, 22, 33, 44, 55])
        engine.memory.write('Mask', 100000)
        engine.step()
        self.assertEqual(engine.memory.read('Fills'), [11, 22, 33, 3, 3])

        engine = self.st(text.replace('TO Fills[0]', 'TO Fills[4L]'), dest_type='DINT', count=0)
        self.assertIn('FOR body cannot modify tags used by its bounds/step', str(engine.blockers))

    def test_st_fixed_fill_alias_accepts_case_insensitive_program_qualifier(self):
        def scoped_view(root):
            program = root.find('./Controller/Programs/Program')
            tag = root.find('./Controller/Tags/Tag[@Name="Fills"]')
            root.find('./Controller/Tags').remove(tag)
            tags = program.find('Tags')
            if tags is None:
                tags = E.SubElement(program, 'Tags')
            tags.append(tag)
            E.SubElement(root.find('./Controller/Tags'), 'Tag', Name='View', TagType='Alias',
                         AliasFor='pRoGrAm:MainProgram.Fills[16#3U]')

        engine = self.st('FOR Dest:=0 TO Fills[0] DO FLL(Source,View,3); END_FOR;',
                         dest_type='DINT', value=3, mutate=scoped_view)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('Fills', 'MainProgram'), [11, 22, 33, 3, 3])

        engine = self.st('FOR Dest:=0 TO Fills[4] DO FLL(Source,View,3); END_FOR;',
                         dest_type='DINT', mutate=scoped_view)
        self.assertIn('FOR body cannot modify tags used by its bounds/step', str(engine.blockers))

    def test_st_fixed_fill_alias_accepts_module_style_tag(self):
        def module_view(root):
            tags = root.find('./Controller/Tags')
            tags.find('Tag[@Name="Fills"]').set('Name', 'Local:2:O')
            E.SubElement(tags, 'Tag', Name='Guard', TagType='Alias', AliasFor='Local:2:O[0]')
            E.SubElement(tags, 'Tag', Name='View', TagType='Alias', AliasFor='Local:2:O[16#3U]')

        text = 'FOR Dest:=0 TO Guard DO FLL(Source,View,3); END_FOR;'
        engine = self.st(text, dest_type='DINT', value=3, mutate=module_view)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('Local:2:O'), [11, 22, 33, 3, 3])

        def overlapping_view(root):
            module_view(root)
            root.find('./Controller/Tags/Tag[@Name="Guard"]').set('AliasFor', 'Local:2:O[4L]')

        engine = self.st(text, dest_type='DINT', mutate=overlapping_view)
        self.assertIn('FOR body cannot modify tags used by its bounds/step', str(engine.blockers))

    def test_aggregate_clipping_other_profiles_and_wide_types_stay_separate(self):
        import test_aggregate_fill as aggregate
        helper = aggregate.AggregateFillTests(); helper.setUp(); self.addCleanup(helper.doCleanups)
        self.assertEqual(helper.engine(['AFI()FLL(0,Records[0],4);']).blockers,[])
        for source in ('LINT', 'USINT', 'ULINT'):self.assertTrue(self.engine(source_type=source).blockers)
        def old(root):root.find('Controller').set('ProcessorType', '1756-L75')
        self.assertTrue(self.engine(count=100000, mutate=old).blockers)
        e = self.checked(); self.assertTrue(e.report()['numeric_fill']['clipping']); self.assertFalse(e.report()['numeric_fill']['native_runtime_parity'])


if __name__ == '__main__':unittest.main()
