"""Numeric byte images, clipped regions, partial writes and transaction boundaries."""
import copy
import itertools
import math
import struct
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as E
from logixlab.model import ARITIES,ST_ONLY_ARITIES,ModelError,Project
from logixlab.runtime import Engine
import test_clipped_fills as clipped
from test_basic_record_queues import record as basic_record
from test_st_timers import logic

mixed_word_record = clipped.ClippedFillTests.mixed_word_record
narrow_record = clipped.narrow_record

SAMPLES=Path(__file__).resolve().parents[1]/'samples'


def tag(parent,name,dtype,value,*,dims=None):
    t=E.SubElement(parent,'Tag',Name=name,TagType='Base',DataType=dtype)
    data=E.SubElement(t,'Data',Format='Decorated')
    if dims is None:E.SubElement(data,'DataValue',DataType=dtype,Value=str(value))
    else:
        t.set('Dimensions',','.join(map(str,dims)));a=E.SubElement(data,'Array',DataType=dtype,Dimensions=','.join(map(str,dims)))
        for indices,item in zip(itertools.product(*(range(d) for d in dims)),value,strict=True):
            E.SubElement(E.SubElement(a,'Element',Index='['+','.join(map(str,indices))+']'),'DataValue',DataType=dtype,Value=str(item))
    return t


class NumericCopyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)

    def engine(self,lines=None,*,source_type='DINT',source=None,dest_type='REAL',dest=None,source_dims=(3,),dest_dims=(3,),mutate=None,st=False):
        root=E.parse(SAMPLES/'ConveyorDemo.L5X').getroot();tags=root.find('./Controller/Tags')
        tag(tags,'Src',source_type,[1065353216,1073741824,-1071644672] if source is None else source,dims=source_dims)
        tag(tags,'Dst',dest_type,[0,0,0] if dest is None else dest,dims=dest_dims)
        tag(tags,'Length','DINT',3)
        routine=root.find('./Controller/Programs/Program/Routines/Routine');lines=lines if lines is not None else ['COP(Src[0],Dst[0],3);']
        if st:logic(routine,lines)
        else:
            content=routine.find('RLLContent');content.clear()
            for i,text in enumerate(lines):E.SubElement(E.SubElement(content,'Rung',Number=str(i),Type='N'),'Text').text=text
        if mutate:mutate(root)
        p=Path(self.tmp.name)/'copy.L5X';E.ElementTree(root).write(p,encoding='utf-8',xml_declaration=True)
        return Engine(Project(p))

    def checked(self,*args,**kwargs):
        e=self.engine(*args,**kwargs);self.assertEqual(e.blockers,[]);return e

    @staticmethod
    def numeric_packets(root):
        controller = root.find('Controller')
        tags = controller.find('Tags')
        schemas = (
            ('RawPacket', 'Packets', [('Code', 'SINT', -9), ('Flags', 'INT', 0x1122),
                                     ('Payload', 'DINT', 1065353216)]),
            ('DecodedPacket', 'Decoded', [('State', 'SINT', 99), ('Mask', 'INT', 99),
                                           ('Reading', 'REAL', 2.0)]),
        )
        for dtype, name, fields in schemas:
            schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name=dtype, Class='User')
            members = E.SubElement(schema, 'Members')
            for field, kind, value in fields:
                E.SubElement(members, 'Member', Name=field, DataType=kind, Dimension='0')
            packet = E.SubElement(tags, 'Tag', Name=name, TagType='Base', DataType=dtype)
            data = E.SubElement(packet, 'Data', Format='Decorated')
            if name == 'Packets':
                packet.set('Dimensions', '3')
                array = E.SubElement(data, 'Array', DataType=dtype, Dimensions='3')
                parents = [E.SubElement(array, 'Element', Index=f'[{index}]') for index in range(3)]
            else:
                parents = [data]
            for parent in parents:
                storage = E.SubElement(parent, 'Structure', DataType=dtype)
                for field, kind, value in fields:
                    E.SubElement(storage, 'DataValueMember', Name=field, DataType=kind, Value=str(value))
        E.SubElement(tags, 'Tag', Name='PacketAlias', TagType='Alias', AliasFor='Packets')

    def test_ladder_buffer_round_trip_through_whole_padded_records(self):
        records = ((-5, 0x1234, 777), (42, -33, -1001))
        image = b''.join(struct.pack('<bBhi', code, 0x5a, flags, payload)
                         for code, flags, payload in records)
        signed = list(struct.unpack('<16b', image))
        engine = self.checked(['CPS(Src[1],PacketAlias[0],16#0000_0002);',
                               'COP(Packets[1],Dst[1],8);'],
                              source_type='SINT', source=[99, *signed, 99], source_dims=(18,),
                              dest_type='SINT', dest=[99] * 10, dest_dims=(10,), mutate=self.numeric_packets)
        guard = copy.deepcopy(engine.memory.read('Packets[2]'))
        engine.step()
        self.assertEqual(engine.memory.read('Packets'), [
            {'Code': code, 'Flags': flags, 'Payload': payload} for code, flags, payload in records
        ] + [guard])
        self.assertEqual(engine.memory.read('Dst'), [99, 42, None, *signed[10:], 99])

    def test_ladder_copy_reinterprets_differing_whole_numeric_udt_types(self):
        call = 'CPS(Packets[0],Decoded,1);'
        engine = self.checked([call], mutate=self.numeric_packets)
        engine.step()
        self.assertEqual(engine.memory.read('Decoded'), {'State': -9, 'Mask': 0x1122, 'Reading': 1.0})
        st = self.engine([call], mutate=self.numeric_packets, st=True)
        self.assertTrue(any('identical declared element types' in blocker for blocker in st.blockers))

    def test_ladder_short_buffer_to_whole_record_preserves_partial_field_or_rolls_back(self):
        engine = self.checked(['MOV(41,SpeedCommand);', 'COP(Src[0],Packets[0],1);'],
                              source_type='SINT', source=[12, 34, 0x78], mutate=self.numeric_packets)
        engine.memory.values['packets'][0]['Flags'] = None
        before = copy.deepcopy((engine.memory.values, engine.scan_count, engine.time_ms))
        with self.assertRaisesRegex(ModelError, 'Partial numeric-copy destination'):
            engine.step()
        self.assertEqual((engine.memory.values, engine.scan_count, engine.time_ms), before)

        engine.memory.write('Packets[0].Flags', 0x1122)
        engine.step()
        self.assertEqual(engine.memory.read('Packets[0]'), {'Code': 12, 'Flags': 0x1178, 'Payload': 1065353216})

    def test_ladder_zero_length_validates_reached_whole_record_index(self):
        engine = self.checked(['XIC(StartPB)COP(Src[0],PacketAlias[Length],0);'],
                              mutate=self.numeric_packets)
        before = copy.deepcopy(engine.memory.read('Packets'))
        engine.step()
        engine.memory.write('StartPB', True)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):
            engine.step()
        engine.memory.write('Length', 2)
        engine.step()
        self.assertEqual(engine.memory.read('Packets'), before)

    @staticmethod
    def string_packets(root):
        controller = root.find('Controller')
        tags = controller.find('Tags')
        texts = E.SubElement(tags, 'Tag', Name='Texts', TagType='Base', DataType='STRING', Dimensions='3')
        E.SubElement(E.SubElement(texts, 'Data', Format='Decorated'), 'Array', DataType='STRING', Dimensions='3')
        E.SubElement(tags, 'Tag', Name='TextAlias', TagType='Alias', AliasFor='Texts')
        schema = E.SubElement(controller.find('DataTypes'), 'DataType',
                              Name='FiveChars', Class='User', Family='StringFamily')
        members = E.SubElement(schema, 'Members')
        E.SubElement(members, 'Member', Name='LEN', DataType='DINT', Dimension='0')
        E.SubElement(members, 'Member', Name='DATA', DataType='SINT', Dimension='5')
        compact = E.SubElement(tags, 'Tag', Name='Compact', TagType='Base', DataType='FiveChars')
        data = E.SubElement(compact, 'Data', Format='Decorated')
        value = E.SubElement(data, 'Structure', DataType='FiveChars')
        E.SubElement(value, 'DataValueMember', Name='LEN', DataType='DINT', Value='0')
        chars = E.SubElement(value, 'ArrayMember', Name='DATA', DataType='SINT', Dimensions='5')
        for index in range(5):
            E.SubElement(chars, 'Element', Index=f'[{index}]', Value='77')

    def test_ladder_default_string_array_uses_88_byte_stride_and_copies_inactive_data(self):
        def image(length, text, inactive):
            return struct.pack('<i', length) + text.ljust(82, bytes([inactive])) + b'\x11\x22'

        first = image(3, b'ABC', 90)
        second = image(2, b'Hi!', 200)
        payload = list(struct.unpack('<176b', first + second))
        engine = self.checked(['CPS(Src[0],TextAlias[0],2);', 'COP(Texts[1],Dst[0],88);'],
                              source_type='SINT', source=payload, source_dims=(176,),
                              dest_type='SINT', dest=[99] * 89, dest_dims=(89,), mutate=self.string_packets)
        memory = engine.memory
        memory.write('Texts[2]', 'guard')
        engine.step()
        self.assertEqual([memory.string(f'Texts[{i}]') for i in range(3)], ['ABC', 'Hi', 'guard'])
        self.assertEqual(memory.read('Texts[0].DATA[81]'), 90)
        self.assertEqual(memory.read('Texts[1].DATA[81]'), -56)
        self.assertEqual(memory.read('Dst'), [*payload[88:174], None, None, 99])

    def test_ladder_copy_to_and_from_custom_string_matches_lengths_and_backing_storage(self):
        calls = ['CPS(Texts[0],Compact,1);', 'COP(Compact,Dst[0],100);']
        engine = self.checked(calls, dest_type='SINT', dest=[99] * 13, dest_dims=(13,),
                              mutate=self.string_packets)
        memory = engine.memory
        memory.write('Texts[0]', 'ABCxyz')
        memory.write('Texts[0].LEN', 3)
        engine.step()
        self.assertEqual(memory.string('Compact'), 'ABC')
        self.assertEqual(memory.read('Compact.DATA'), [65, 66, 67, 120, 121])
        self.assertEqual(memory.read('Dst'), [3, 0, 0, 0, 65, 66, 67, 120, 121, None, None, None, 99])
        memory.write('Texts[0].LEN', 6)
        engine.step()
        self.assertEqual(memory.read('Compact.LEN'), 6)
        with self.assertRaisesRegex(ModelError, 'exceeds DATA capacity'):
            memory.string('Compact')
        self.assertTrue(self.engine(calls, mutate=self.string_packets, st=True).blockers)

    def test_ladder_partial_string_len_patch_requires_known_old_bytes(self):
        engine = self.checked(['MOV(41,SpeedCommand);', 'COP(Src[0],Compact,1);'],
                              source_type='SINT', source=[3], source_dims=(1,), mutate=self.string_packets)
        memory = engine.memory
        memory.values['compact']['LEN'] = None
        before = copy.deepcopy((memory.values, engine.scan_count, engine.time_ms))
        with self.assertRaisesRegex(ModelError, 'Partial numeric-copy destination'):
            engine.step()
        self.assertEqual((memory.values, engine.scan_count, engine.time_ms), before)
        memory.write('Compact.LEN', 0)
        engine.step()
        self.assertEqual(memory.string('Compact'), 'MMM')
        self.assertEqual(memory.read('Compact.DATA'), [77] * 5)

    @classmethod
    def nested_string_packets(cls, root):
        cls.string_packets(root)
        controller = root.find('Controller')
        types = controller.find('DataTypes')
        records = (
            ('TextRow', [('Code', 'DINT', '0'), ('Label', 'FiveChars', '0'), ('Result', 'DINT', '0')]),
            ('TextEnvelope', [('Sequence', 'DINT', '0'), ('Rows', 'TextRow', '2'),
                              ('Caption', 'STRING', '0'), ('Tail', 'DINT', '0')]),
        )
        for name, fields in records:
            schema = E.SubElement(types, 'DataType', Name=name, Class='User')
            members = E.SubElement(schema, 'Members')
            for field, dtype, dimension in fields:
                E.SubElement(members, 'Member', Name=field, DataType=dtype, Dimension=dimension)

        tags = controller.find('Tags')
        tag(tags, 'RowIndex', 'DINT', 1)
        catalog = E.SubElement(tags, 'Tag', Name='Catalog', TagType='Base', DataType='TextEnvelope')
        value = E.SubElement(E.SubElement(catalog, 'Data', Format='Decorated'), 'Structure',
                             DataType='TextEnvelope')
        E.SubElement(value, 'DataValueMember', Name='Sequence', DataType='DINT', Value='99')
        E.SubElement(value, 'DataValueMember', Name='Tail', DataType='DINT', Value='777')
        E.SubElement(tags, 'Tag', Name='RowLabel', TagType='Alias', AliasFor='Catalog.Rows[1].Label')

    def test_ladder_copies_a_selected_record_with_string_and_reads_an_aliased_nested_string_span(self):
        row = struct.pack('<ii5s3si', 0x1122, 3, b'ABCxy', b'pad', 0x12345678)
        payload = list(struct.unpack('<24b', row + b'extr'))
        engine = self.checked(['CPS(Src[0],Catalog.Rows[RowIndex],Length);',
                               'COP(RowLabel,Dst[0],16);'],
                              source_type='SINT', source=payload, source_dims=(24,),
                              dest_type='SINT', dest=[99] * 17, dest_dims=(17,), mutate=self.nested_string_packets)
        memory = engine.memory
        memory.write('Length', 1)
        memory.write('Catalog.Rows[0].Label', 'hold')
        memory.write('Catalog.Caption', 'stay')
        engine.step()
        self.assertEqual(memory.read('Catalog.Rows[1].Code'), 0x1122)
        self.assertEqual(memory.string('Catalog.Rows[1].Label'), 'ABC')
        self.assertEqual(memory.read('Catalog.Rows[1].Result'), 0x12345678)
        self.assertEqual(memory.read('Dst'), [*payload[4:13], None, None, None, *payload[16:20], 99])
        self.assertEqual(memory.string('Catalog.Rows[0].Label'), 'hold')
        self.assertEqual(memory.string('Catalog.Caption'), 'stay')
        self.assertEqual(memory.read('Catalog.Tail'), 777)

    def test_ladder_whole_record_with_built_in_and_custom_strings_preserves_aligned_offsets(self):
        first = struct.pack('<ii5s3si', 11, 3, b'OneXY', b'pad', 111)
        second = struct.pack('<ii5s3si', 22, 3, b'TwoYZ', b'pad', 222)
        caption = struct.pack('<i', 4) + b'Line'.ljust(82, b'Z') + b'GC'
        image = struct.pack('<i', 123) + first + second + caption + struct.pack('<i', 456)
        payload = list(struct.unpack('<136b', image))
        engine = self.checked(['COP(Src[0],Catalog,1);', 'CPS(Catalog,Dst[0],137);'],
                              source_type='SINT', source=payload, source_dims=(136,),
                              dest_type='SINT', dest=[99] * 137, dest_dims=(137,), mutate=self.nested_string_packets)
        engine.step()
        memory = engine.memory
        self.assertEqual(memory.read('Catalog.Sequence'), 123)
        self.assertEqual(memory.string('Catalog.Rows[0].Label'), 'One')
        self.assertEqual(memory.string('Catalog.Rows[1].Label'), 'Two')
        self.assertEqual(memory.string('Catalog.Caption'), 'Line')
        self.assertEqual(memory.read('Catalog.Caption.DATA[81]'), 90)
        self.assertEqual(memory.read('Catalog.Tail'), 456)
        padding = {17, 18, 19, 37, 38, 39, 130, 131}
        self.assertEqual(memory.read('Dst'),
                         [None if index in padding else value for index, value in enumerate(payload)] + [99])

    @classmethod
    def nested_packets_with_pid(cls, root):
        cls.nested_string_packets(root)
        members = root.find('Controller/DataTypes/DataType[@Name="TextEnvelope"]/Members')
        E.SubElement(members, 'Member', Name='Loop', DataType='PID', Dimension='0')

    @classmethod
    def qualified_payload_with_pid(cls, root):
        cls.nested_string_packets(root)
        controller = root.find('Controller')
        schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name='OpaqueEnvelope', Class='User')
        members = E.SubElement(schema, 'Members')
        for field, dtype in [('Payload', 'TextEnvelope'), ('Loop', 'PID'), ('Guard', 'DINT')]:
            E.SubElement(members, 'Member', Name=field, DataType=dtype, Dimension='0')
        tags = controller.find('Tags')
        wrapped = E.SubElement(tags, 'Tag', Name='Wrapped', TagType='Base', DataType='OpaqueEnvelope')
        value = E.SubElement(E.SubElement(wrapped, 'Data', Format='Decorated'), 'Structure',
                             DataType='OpaqueEnvelope')
        payload = copy.deepcopy(tags.find('Tag[@Name="Catalog"]/Data/Structure'))
        payload.tag = 'StructureMember'
        payload.set('Name', 'Payload')
        value.append(payload)
        E.SubElement(value, 'DataValueMember', Name='Guard', DataType='DINT', Value='801')
        E.SubElement(tags, 'Tag', Name='WrappedLabel', TagType='Alias', AliasFor='Wrapped.Payload.Rows[1].Label')

    def test_ladder_mixed_copy_starts_at_a_whole_record_within_an_enclosing_layout(self):
        image = struct.pack('<i5s3si', 3, b'ABCxy', b'pad', 0x12345678)
        payload = list(struct.unpack('<16b', image))
        engine = self.checked(['CPS(Src[0],WrappedLabel,100000);', 'COP(WrappedLabel,Dst[0],16);'],
                              source_type='SINT', source=payload, source_dims=(16,),
                              dest_type='SINT', dest=[99] * 17, dest_dims=(17,),
                              mutate=self.qualified_payload_with_pid)
        memory = engine.memory
        memory.write('Wrapped.Loop.CTL', 13)
        first_row = copy.deepcopy(memory.read('Wrapped.Payload.Rows[0]'))
        engine.step()
        self.assertEqual(memory.string('WrappedLabel'), 'ABC')
        self.assertEqual(memory.read('Wrapped.Payload.Rows[1].Result'), 0x12345678)
        self.assertEqual(memory.read('Dst'), payload[:9] + [None] * 3 + payload[12:] + [99])
        self.assertEqual(memory.read('Wrapped.Payload.Rows[0]'), first_row)
        self.assertEqual(memory.read('Wrapped.Payload.Tail'), 777)
        self.assertEqual(memory.read('Wrapped.Loop.CTL'), 13)
        self.assertEqual(memory.read('Wrapped.Guard'), 801)

    def test_ladder_byte_copies_use_a_nested_record_array_with_an_opaque_parent_layout(self):
        first = struct.pack('<ii5s3si', 11, 3, b'OneXY', b'pad', 111)
        second = struct.pack('<ii5s3si', 22, 3, b'TwoYZ', b'pad', 222)
        payload = list(struct.unpack('<44b', first + second + b'extr'))
        engine = self.checked(['CPS(Src[0],Catalog.Rows[0],100000);', 'COP(Catalog.Rows[1],Dst[0],100000);'],
                              source_type='SINT', source=payload, source_dims=(44,),
                              dest_type='SINT', dest=[99] * 22, dest_dims=(22,),
                              mutate=self.nested_packets_with_pid)
        memory = engine.memory
        memory.write('Catalog.Caption', 'guard')
        memory.write('Catalog.Loop.CTL', 13)
        engine.step()
        self.assertEqual([row['Code'] for row in memory.read('Catalog.Rows')], [11, 22])
        self.assertEqual([row['Result'] for row in memory.read('Catalog.Rows')], [111, 222])
        self.assertEqual(memory.string('Catalog.Rows[0].Label'), 'One')
        self.assertEqual(memory.string('Catalog.Rows[1].Label'), 'Two')
        image = list(struct.unpack('<20b', second))
        self.assertEqual(memory.read('Dst'), image[:13] + [None] * 3 + image[16:] + [99, 99])
        self.assertEqual(memory.string('Catalog.Caption'), 'guard')
        self.assertEqual(memory.read('Catalog.Loop.CTL'), 13)
        self.assertEqual(memory.read('Catalog.Tail'), 777)

    def test_aoi_byte_copy_uses_the_nested_layout_inside_an_inout_binding(self):
        from test_aggregate_copy import AggregateCopyTests

        def bind(root):
            self.nested_packets_with_pid(root)
            AggregateCopyTests.bound_copy_logic(
                root, [('Target', 'TextEnvelope', 0), ('Bytes', 'SINT', 24)],
                'CPS(Bytes[0],Target.Rows[1],100000);')

        row = struct.pack('<ii5s3si', 22, 3, b'TwoYZ', b'pad', 222)
        payload = list(struct.unpack('<24b', row + b'extr'))
        engine = self.checked(['BoundCopy(Worker,Catalog,Src,CopyLength);'],
                              source_type='SINT', source=payload, source_dims=(24,), mutate=bind)
        memory = engine.memory
        memory.write('Catalog.Caption', 'keep')
        guard = copy.deepcopy(memory.read('Catalog.Rows[0]'))
        engine.step()
        self.assertEqual(memory.read('Catalog.Rows[1]'), {
            'Code': 22, 'Label': {'LEN': 3, 'DATA': list(b'TwoYZ')}, 'Result': 222,
        })
        self.assertEqual(memory.read('Catalog.Rows[0]'), guard)
        self.assertEqual(memory.string('Catalog.Caption'), 'keep')

    def test_ladder_rejects_whole_opaque_records_as_byte_operands(self):
        for ref in ('Catalog', 'Catalog.Loop'):
            with self.subTest(ref=ref):
                engine = self.engine([f'CPS(Src[0],{ref},1);'], mutate=self.nested_packets_with_pid)
                self.assertTrue(any('identical declared element types' in b for b in engine.blockers),
                                engine.blockers)

    def test_ladder_numeric_member_copies_use_the_nested_layout_and_stop_at_its_end(self):
        payload = [90, 17, 34, 51, 0x78, 0x56, 0x34, 0x12, 99, 98, 97, 96]
        engine = self.checked(['CPS(Src[0],RowLabel.DATA[4],100000);',
                               'COP(RowLabel.DATA[4],Dst[0],100000);'],
                              source_type='SINT', source=payload, source_dims=(12,),
                              dest_type='SINT', dest=[99] * 13, dest_dims=(13,),
                              mutate=self.nested_packets_with_pid)
        memory = engine.memory
        memory.write('RowLabel', 'ABCxy')
        memory.write('Catalog.Caption', 'keep')
        memory.write('Catalog.Loop.CTL', 13)
        guard = copy.deepcopy(memory.read('Catalog.Rows[0]'))
        engine.step()
        self.assertEqual(memory.string('RowLabel'), 'ABCxZ')
        self.assertEqual(memory.read('Catalog.Rows[1].Result'), 0x12345678)
        self.assertEqual(memory.read('Dst'), [90, None, None, None, *payload[4:8]] + [99] * 5)
        self.assertEqual(memory.read('Catalog.Rows[0]'), guard)
        self.assertEqual(memory.string('Catalog.Caption'), 'keep')
        self.assertEqual(memory.read('Catalog.Loop.CTL'), 13)
        self.assertEqual(memory.read('Catalog.Tail'), 777)

    def test_aoi_binding_to_a_numeric_element_does_not_widen_to_its_parent_record(self):
        from test_aggregate_copy import AggregateCopyTests

        def bind(root):
            self.nested_packets_with_pid(root)
            AggregateCopyTests.bound_copy_logic(
                root, [('Target', 'SINT', 0), ('Bytes', 'SINT', 8)],
                'CPS(Bytes[0],Target,100000);')

        for target in ('RowLabel.DATA[3]', 'Dst[1]'):
            with self.subTest(target=target):
                engine = self.checked([f'BoundCopy(Worker,{target},Src,CopyLength);'],
                                      source_type='SINT', source=[90, 17, 34, 51, 0x78, 0x56, 0x34, 0x12],
                                      source_dims=(8,), dest_type='SINT', dest=[88] * 3, mutate=bind)
                memory = engine.memory
                memory.write('RowLabel', 'ABCxy')
                memory.write('Catalog.Rows[1].Result', 456)
                engine.step()
                self.assertEqual(memory.read('Catalog.Rows[1].Result'), 456)
                if target == 'Dst[1]':
                    self.assertEqual(memory.read('Dst'), [88, 90, 88])
                else:
                    self.assertEqual(memory.string('RowLabel'), 'ABCZy')

    def test_ladder_short_copy_into_nested_string_rolls_back_and_preserves_backing_bytes(self):
        engine = self.checked(['MOV(41,Catalog.Sequence);', 'CPS(Src[0],RowLabel,1);',
                               'COP(RowLabel.LEN,Dst[0],2);'],
                              source_type='SINT', source=[3, 0], source_dims=(2,),
                              dest_type='DINT', dest=[99] * 3, mutate=self.nested_string_packets)
        memory = engine.memory
        memory.write('RowLabel', 'HELLO')
        memory.values['catalog']['Rows'][1]['Label']['LEN'] = None
        before = copy.deepcopy((memory.values, engine.scan_count, engine.time_ms))
        with self.assertRaisesRegex(ModelError, 'Partial numeric-copy destination'):
            engine.step()
        self.assertEqual((memory.values, engine.scan_count, engine.time_ms), before)
        memory.write('RowLabel.LEN', 5)
        engine.step()
        self.assertEqual(memory.string('RowLabel'), 'HEL')
        self.assertEqual(memory.read('RowLabel.DATA'), list(b'HELLO'))
        self.assertEqual(memory.read('Dst'), [3, 0x4c4c4548, 99])

    def test_ladder_copy_starting_at_data_crosses_padding_to_adjacent_member(self):
        payload = [90, 17, 34, 51, 0x78, 0x56, 0x34, 0x12]
        engine = self.checked(['CPS(Src[0],RowLabel.DATA[4],8);', 'COP(RowLabel.DATA[4],Dst[0],8);'],
                              source_type='SINT', source=payload, source_dims=(8,),
                              dest_type='SINT', dest=[99] * 9, dest_dims=(9,), mutate=self.nested_string_packets)
        memory = engine.memory
        memory.write('RowLabel', 'ABCxy')
        memory.write('Catalog.Rows[1].Code', 7)
        memory.write('Catalog.Rows[0].Result', 13)
        engine.step()
        self.assertEqual(memory.string('RowLabel'), 'ABCxZ')
        self.assertEqual(memory.read('Catalog.Rows[1].Result'), 0x12345678)
        self.assertEqual(memory.read('Dst'), [90, None, None, None, *payload[4:], 99])
        self.assertEqual(memory.read('Catalog.Rows[1].Code'), 7)
        self.assertEqual(memory.read('Catalog.Rows[0].Result'), 13)

    def test_ladder_copy_starting_at_numeric_field_includes_following_string(self):
        engine = self.checked(['COP(Catalog.Rows[1].Code,Dst[0],12);'],
                              dest_type='SINT', dest=[99] * 13, dest_dims=(13,), mutate=self.nested_string_packets)
        memory = engine.memory
        memory.write('Catalog.Rows[1].Code', 0x12345678)
        memory.write('RowLabel', 'ABCDE')
        engine.step()
        self.assertEqual(memory.read('Dst'), [0x78, 0x56, 0x34, 0x12, 5, 0, 0, 0, *b'ABCD', 99])

    def test_ladder_copy_starting_at_last_data_element_reaches_the_next_string(self):
        engine = self.checked(['COP(TextAlias[0].DATA[81],Dst[0],8);'],
                              dest_type='SINT', dest=[99] * 9, dest_dims=(9,), mutate=self.string_packets)
        memory = engine.memory
        memory.write('Texts[0].DATA[81]', 90)
        memory.write('Texts[1]', 'ABC')
        engine.step()
        self.assertEqual(memory.read('Dst'), [90, None, None, 3, 0, 0, 0, 65, 99])

    def test_st_copy_stays_within_len_and_ladder_fill_reaches_string_data(self):
        st = self.checked(['COP(RowLabel.LEN,Dst[0],2);'], dest_type='DINT', dest=[99] * 3,
                          st=True, mutate=self.nested_string_packets)
        st.memory.write('RowLabel', 'HELLO')
        st.step()
        self.assertEqual(st.memory.read('Dst'), [5, 99, 99])

        ladder = self.checked(['FLL(1,Compact.LEN,2);'], mutate=self.string_packets)
        ladder.memory.write('Compact', 'HELLO')
        ladder.step()
        self.assertEqual(ladder.memory.string('Compact'), '\x01')
        self.assertEqual(ladder.memory.read('Compact.DATA'), [1, 0, 0, 0, 79])

    @staticmethod
    def packed_flag_records(root):
        controller = root.find('Controller')
        tags = controller.find('Tags')
        for dtype, name in (('FlagRecord', 'Flags'), ('FlagMirror', 'Mirror')):
            schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name=dtype, Class='User')
            members = E.SubElement(schema, 'Members')
            fields = [(f'Flag{index}', 'BOOL', 0) for index in range(9)]
            fields.extend([('Marker', 'SINT', 21), ('Count', 'DINT', 999)])
            record = E.SubElement(tags, 'Tag', Name=name, TagType='Base', DataType=dtype)
            structure = E.SubElement(E.SubElement(record, 'Data', Format='Decorated'),
                                     'Structure', DataType=dtype)
            for field, kind, value in fields:
                E.SubElement(members, 'Member', Name=field, DataType=kind, Dimension='0')
                E.SubElement(structure, 'DataValueMember', Name=field, DataType=kind, Value=str(value))

    def test_ladder_byte_copy_packs_nine_scalar_bools_across_two_bytes(self):
        payload = [-91, -1, 17, 44, 1, 2, 3, 4]
        engine = self.checked(['CPS(Src[0],Flags,1);', 'COP(Flags,Dst[0],9);'],
                              source_type='SINT', source=payload, source_dims=(8,),
                              dest_type='SINT', dest=[99] * 9, dest_dims=(9,), mutate=self.packed_flag_records)
        engine.step()
        memory = engine.memory
        self.assertEqual([memory.read(f'Flags.Flag{index}') for index in range(9)],
                         [True, False, True, False, False, True, False, True, True])
        self.assertEqual(memory.read('Flags.Marker'), 17)
        self.assertEqual(memory.read('Flags.Count'), 0x04030201)
        self.assertEqual(memory.read('Dst'), [-91, 1, 17, None, 1, 2, 3, 4, 99])
        self.assertTrue(self.engine(['COP(Flags.Flag0,Dst[0],1);'], mutate=self.packed_flag_records).blockers)

    def test_ladder_packed_copy_preserves_omitted_flags_and_rolls_back_partial_numeric_output(self):
        engine = self.checked(['CPS(Flags,Mirror,1);', 'XIC(StartPB)COP(Flags,Dst[0],1);'],
                              dest_type='SINT', dest=[10, 20, 30], mutate=self.packed_flag_records)
        memory = engine.memory
        memory.write('Flags.Flag1', True)
        memory.values['flags']['Flag2'] = None
        memory.write('Flags.Flag5', True)
        engine.step()
        mirrored = memory.read('Mirror')
        self.assertEqual([mirrored[f'Flag{index}'] for index in range(8)],
                         [False, True, None, False, False, True, False, False])

        memory.write('Flags.Count', 123)
        memory.write('StartPB', True)
        before = copy.deepcopy((memory.values, engine.scan_count, engine.time_ms))
        with self.assertRaisesRegex(ModelError, 'omitted bytes in only part'):
            engine.step()
        self.assertEqual((memory.values, engine.scan_count, engine.time_ms), before)
        memory.write('Flags.Flag2', True)
        engine.step()
        self.assertEqual(memory.read('Mirror.Count'), 123)
        self.assertEqual(memory.read('Dst'), [38, 20, 30])

    @staticmethod
    def packed_array_records(root, count=33, rows=2, header='INT'):
        controller = root.find('Controller')
        tags = controller.find('Tags')
        for dtype, name in (('FlagArrayRecord', 'Packets'), ('FlagArrayMirror', 'Mirror')):
            schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name=dtype, Class='User')
            members = E.SubElement(schema, 'Members')
            for field, kind, dimension in (('Header', header, 0), ('Flags', 'BOOL', count), ('Tail', 'DINT', 0)):
                E.SubElement(members, 'Member', Name=field, DataType=kind, Dimension=str(dimension))
            tag_element = E.SubElement(tags, 'Tag', Name=name, TagType='Base', DataType=dtype)
            parent = E.SubElement(tag_element, 'Data', Format='Decorated')
            if name == 'Packets':
                tag_element.set('Dimensions', str(rows))
                array = E.SubElement(parent, 'Array', DataType=dtype, Dimensions=str(rows))
                parents = [E.SubElement(array, 'Element', Index=f'[{index}]') for index in range(rows)]
            else:
                parents = [parent]
            for record in parents:
                storage = E.SubElement(record, 'Structure', DataType=dtype)
                E.SubElement(storage, 'DataValueMember', Name='Header', DataType=header, Value='-11')
                flags = E.SubElement(storage, 'ArrayMember', Name='Flags', DataType='BOOL', Dimensions=str(count))
                for index in range(count):
                    E.SubElement(flags, 'Element', Index=f'[{index}]', Value='0')
                E.SubElement(storage, 'DataValueMember', Name='Tail', DataType='DINT', Value='999')

    def test_ladder_bool_member_arrays_use_aligned_32_bit_words(self):
        for count in (32, 33):
            with self.subTest(count=count):
                extra_word = [-1, 12, 34, 56] if count == 33 else []
                payload = [0x34, 0x12, 66, 77, -127, 2, 0, -128, *extra_word, 0x78, 0x56, 0x34, 0x12]
                engine = self.checked(['CPS(Src[0],Packets[1],1);', 'COP(Packets[1].Header,Dst[0],100);'],
                                      source_type='SINT', source=payload, source_dims=(len(payload),),
                                      dest_type='SINT', dest=[99] * (len(payload) + 1),
                                      dest_dims=(len(payload) + 1,),
                                      mutate=lambda root: self.packed_array_records(root, count))
                memory = engine.memory
                guard = copy.deepcopy(memory.read('Packets[0]'))
                engine.step()
                self.assertEqual(memory.read('Packets[0]'), guard)
                self.assertEqual(memory.read('Packets[1].Header'), 0x1234)
                self.assertEqual(memory.read('Packets[1].Tail'), 0x12345678)
                flags = memory.read('Packets[1].Flags')
                self.assertEqual([index for index, flag in enumerate(flags) if flag],
                                 [0, 7, 9, 31, 32] if count == 33 else [0, 7, 9, 31])
                extra_read = [1, 0, 0, 0] if count == 33 else []
                self.assertEqual(memory.read('Dst'),
                                 [0x34, 0x12, None, None, -127, 2, 0, -128, *extra_read, *payload[-4:], 99])

    def test_ladder_short_copy_writes_only_the_reached_flags_in_the_array(self):
        engine = self.checked(['CPS(Src[0],Packets[0],1);'], source_type='SINT',
                              source=[0x34, 0x12, 66, 77, -128], source_dims=(5,),
                              mutate=self.packed_array_records)
        memory = engine.memory
        for index in (0, 8, 32):
            memory.write(f'Packets[0].Flags[{index}]', True)
        engine.step()
        self.assertEqual([index for index, flag in enumerate(memory.read('Packets[0].Flags')) if flag], [7, 8, 32])
        self.assertEqual(memory.read('Packets[0].Tail'), 999)

    def test_ladder_packed_array_reads_the_final_word_into_a_dint_buffer(self):
        engine = self.checked(
            ['XIC(StartPB)CPS(Src[0],Packets[1],1);', 'COP(Packets[1],Dst[0],5);'],
            source=[17, -2147483647, -1, 77], source_dims=(4,),
            dest_type='DINT', dest=[99] * 5, dest_dims=(5,),
            mutate=lambda root: self.packed_array_records(root, count=33, header='DINT'))
        memory = engine.memory
        memory.write('StartPB', True)
        engine.step()
        self.assertEqual(memory.read('Dst'), [17, -2147483647, 1, 77, 99])
        self.assertEqual([index for index, flag in enumerate(memory.read('Packets[1].Flags')) if flag], [0, 31, 32])

        memory.write('StartPB', False)
        memory.store('packets', [1, 'Flags', 32], None)
        before = copy.deepcopy((memory.values, engine.scan_count, engine.time_ms))
        with self.assertRaisesRegex(ModelError, 'omitted bytes in only part'):
            engine.step()
        self.assertEqual((memory.values, engine.scan_count, engine.time_ms), before)
        memory.write('Packets[1].Flags[32]', False)
        engine.step()
        self.assertEqual(memory.read('Dst'), [17, -2147483647, 0, 77, 99])

    def test_ladder_packed_array_copy_preserves_missing_bits_and_rolls_back_numeric_readback(self):
        engine = self.checked(['CPS(Packets[0],Mirror,1);', 'XIC(StartPB)COP(Mirror.Header,Dst[0],16);'],
                              dest_type='SINT', dest=[99] * 16, dest_dims=(16,), mutate=self.packed_array_records)
        memory = engine.memory
        for index in (7, 15, 32):
            memory.write(f'Packets[0].Flags[{index}]', True)
        memory.values['packets'][0]['Flags'][8] = None
        engine.step()
        self.assertEqual(memory.read('Mirror.Flags'), memory.read('Packets[0].Flags'))
        memory.write('Packets[0].Tail', 321)
        memory.write('StartPB', True)
        before = copy.deepcopy((memory.values, engine.scan_count, engine.time_ms))
        with self.assertRaisesRegex(ModelError, 'omitted bytes in only part'):
            engine.step()
        self.assertEqual((memory.values, engine.scan_count, engine.time_ms), before)
        memory.write('Packets[0].Flags[8]', True)
        engine.step()
        self.assertEqual(memory.read('Mirror.Tail'), 321)
        self.assertEqual(memory.read('Dst'), [-11, -1, None, None, -128, -127, 0, 0, 1, 0, 0, 0, 65, 1, 0, 0])

    @staticmethod
    def hidden_bit_records(root, count=2):
        controller = root.find('Controller')
        tags = controller.find('Tags')
        status = 'ZZZZZZZZZZStatus'
        auxiliary = 'ZZZZZZZZZZAux'
        fields = (
            ('Header', 'DINT', {}),
            (status, 'SINT', {'Hidden': 'true'}),
            ('Count', 'INT', {}),
            ('High', 'BIT', {'Target': status, 'BitNumber': '7'}),
            (auxiliary, 'SINT', {'Hidden': 'true'}),
            ('Ready', 'BIT', {'Target': status, 'BitNumber': '0'}),
            ('AuxActive', 'BIT', {'Target': auxiliary, 'BitNumber': '2'}),
            ('Tail', 'DINT', {}),
        )
        for dtype, name in (('HostPacket', 'HostRows'), ('HostMirror', 'HostCopy')):
            schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name=dtype, Class='User')
            members = E.SubElement(schema, 'Members')
            for field, kind, attributes in fields:
                E.SubElement(members, 'Member', Name=field, DataType=kind, Dimension='0', **attributes)
            record = E.SubElement(tags, 'Tag', Name=name, TagType='Base', DataType=dtype)
            data = E.SubElement(record, 'Data', Format='Decorated')
            if name == 'HostRows':
                record.set('Dimensions', str(count))
                array = E.SubElement(data, 'Array', DataType=dtype, Dimensions=str(count))
                parents = [E.SubElement(array, 'Element', Index=f'[{index}]') for index in range(count)]
            else:
                parents = [data]
            for parent in parents:
                storage = E.SubElement(parent, 'Structure', DataType=dtype)
                for field, kind, attributes in fields:
                    if 'Hidden' not in attributes:
                        E.SubElement(storage, 'DataValueMember', Name=field,
                                     DataType='BOOL' if kind == 'BIT' else kind, Value='0')
        E.SubElement(tags, 'Tag', Name='HostView', TagType='Alias', AliasFor='HostRows[1]')

    def test_ladder_matching_padded_packed_spans_propagate_forward_and_roll_back(self):
        engine = self.checked(['CPS(HostRows[0].Header,HostView.Header,12);', 'CPT(SpeedCommand,1/SpeedSetpoint);'],
                              mutate=lambda root: self.hidden_bit_records(root, count=4))
        memory = engine.memory
        for index in range(4):
            prefix = f'HostRows[{index}]'
            memory.write(f'{prefix}.Header', index + 11)
            memory.write(f'{prefix}.Count', index + 21)
            memory.write(f'{prefix}.Tail', index + 31)
        memory.write('HostRows[0].Ready', True)
        memory.write('HostRows[0].AuxActive', True)
        memory.values['hostrows'][0]['High'] = None
        memory.write('SpeedSetpoint', 0)
        before = copy.deepcopy((memory.values, engine.scan_count, engine.time_ms))
        with self.assertRaisesRegex(ModelError, 'Scan rolled back: Expression divide by zero'):
            engine.step()
        self.assertEqual((memory.values, engine.scan_count, engine.time_ms), before)

        memory.write('SpeedSetpoint', 1)
        seed = copy.deepcopy(memory.read('HostRows[0]'))
        engine.step()
        self.assertEqual(memory.read('HostRows'), [seed] * 4)

    def test_ladder_matching_contiguous_packed_array_spans_propagate_forward(self):
        engine = self.checked(['COP(Packets[0].Header,Packets[1].Header,6);'],
                              mutate=lambda root: self.packed_array_records(root, count=32, rows=3, header='DINT'))
        memory = engine.memory
        for index in range(3):
            memory.write(f'Packets[{index}].Header', index + 11)
            memory.write(f'Packets[{index}].Tail', index + 21)
        memory.write('Packets[0].Flags[7]', True)
        memory.values['packets'][0]['Flags'][31] = None
        seed = copy.deepcopy(memory.read('Packets[0]'))
        engine.step()
        self.assertEqual(memory.read('Packets'), [seed] * 3)

    def test_ladder_overlapping_different_bit_maps_capture_original_values(self):
        def prepare(root):
            controller = root.find('Controller')
            schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name='TripletRecord', Class='User')
            members = E.SubElement(schema, 'Members')
            triplet = E.SubElement(controller.find('Tags'), 'Tag', Name='Triplet', TagType='Base',
                                   DataType='TripletRecord')
            data = E.SubElement(triplet, 'Data', Format='Decorated')
            storage = E.SubElement(data, 'Structure', DataType='TripletRecord')
            for index, flag_count in enumerate((2, 1, 2)):
                fields = [(f'Word{index}', 'DINT', (index + 1) * 11)]
                fields.extend((f'Flag{index}_{bit}', 'BOOL', int(index != 1)) for bit in range(flag_count))
                for field, kind, value in fields:
                    E.SubElement(members, 'Member', Name=field, DataType=kind, Dimension='0')
                    E.SubElement(storage, 'DataValueMember', Name=field, DataType=kind, Value=str(value))

        engine = self.checked(['COP(Triplet.Word0,Triplet.Word1,4);'], mutate=prepare)
        engine.step()
        self.assertEqual(engine.memory.read('Triplet'), {
            'Word0': 11, 'Flag0_0': True, 'Flag0_1': True,
            'Word1': 11, 'Flag1_0': True,
            'Word2': 22, 'Flag2_0': False, 'Flag2_1': False,
        })

    def test_ladder_explicit_BIT_hosts_respect_physical_order_and_sparse_bits(self):
        payload = [11, 0, 0, 0, -1, 123, 0x34, 0x12, -1, 1, 2, 3, 0x78, 0x56, 0x34, 0x12]
        engine = self.checked(['CPS(Src[0],HostView,1);', 'COP(HostRows[1].Header,Dst[0],17);'],
                              source_type='SINT', source=payload, source_dims=(16,),
                              dest_type='SINT', dest=[99] * 17, dest_dims=(17,), mutate=self.hidden_bit_records)
        memory = engine.memory
        guard = copy.deepcopy(memory.read('HostRows[0]'))
        engine.step()
        self.assertEqual(memory.read('HostRows[0]'), guard)
        self.assertEqual(memory.read('HostRows[1]'), {
            'Header': 11, 'Count': 0x1234, 'High': True, 'Ready': True, 'AuxActive': True, 'Tail': 0x12345678,
        })
        self.assertEqual(memory.read('Dst'),
                         [11, 0, 0, 0, -127, None, 0x34, 0x12, 4, None, None, None, 0x78, 0x56, 0x34, 0x12, 99])

    @classmethod
    def wide_bit_records(cls, root):
        cls.hidden_bit_records(root)
        for name in ('HostPacket', 'HostMirror'):
            members = root.find(f"Controller/DataTypes/DataType[@Name='{name}']/Members")
            members.find("Member[@Name='Header']").set('DataType', 'SINT')
            members.find("Member[@Name='ZZZZZZZZZZStatus']").set('DataType', 'DINT')
            members.find("Member[@Name='ZZZZZZZZZZAux']").set('DataType', 'INT')
            members.find("Member[@Name='High']").set('BitNumber', '31')
            members.find("Member[@Name='AuxActive']").set('BitNumber', '14')
        for name in ('HostRows', 'HostCopy'):
            for header in root.findall(f"Controller/Tags/Tag[@Name='{name}']//DataValueMember[@Name='Header']"):
                header.set('DataType', 'SINT')

    def test_ladder_wide_BIT_hosts_copy_named_bits_across_aligned_bytes(self):
        payload = [11, 0, 0, 0, -1, 123, 19, -1, 0x34, 0x12, -1, 0x40, 0x78, 0x56, 0x34, 0x12]
        engine = self.checked(
            ['CPS(Src[0],HostView,1);', 'CPS(HostView,HostCopy,1);',
             'COP(HostCopy,Dst[0],16);', 'COP(HostCopy.Count,Dst[16],4);'],
            source_type='SINT', source=payload, source_dims=(16,),
            dest_type='SINT', dest=[99] * 21, dest_dims=(21,), mutate=self.wide_bit_records)
        memory = engine.memory
        guard = copy.deepcopy(memory.read('HostRows[0]'))
        engine.step()
        record = dict(Header=11, Count=0x1234, High=True, Ready=True, AuxActive=True, Tail=0x12345678)
        self.assertEqual(memory.read('HostRows[0]'), guard)
        self.assertEqual(memory.read('HostRows[1]'), record)
        self.assertEqual(memory.read('HostCopy'), record)
        self.assertEqual(memory.read('Dst'),
                         [11, None, None, None, 1, 0, 0, -128, 0x34, 0x12, 0, 0x40,
                          0x78, 0x56, 0x34, 0x12, 0x34, 0x12, 0, 0x40, 99])

    @classmethod
    def eight_byte_bit_records(cls, root, host_type='ULINT'):
        cls.wide_bit_records(root)
        for name in ('HostPacket', 'HostMirror'):
            members = root.find(f"Controller/DataTypes/DataType[@Name='{name}']/Members")
            members.find("Member[@Name='ZZZZZZZZZZStatus']").set('DataType', host_type)
            members.find("Member[@Name='ZZZZZZZZZZAux']").set('DataType', 'UINT')
            members.find("Member[@Name='High']").set('BitNumber', '63')
            E.SubElement(members, 'Member', Name='Trailer', DataType='SINT', Dimension='0')
        for name in ('HostRows', 'HostCopy'):
            for value in root.findall(f"Controller/Tags/Tag[@Name='{name}']//Structure"):
                E.SubElement(value, 'DataValueMember', Name='Trailer', DataType='SINT', Value='99')

    def test_ladder_64_bit_hosts_preserve_record_stride_and_readback(self):
        first = [0] * 32
        second = ([11] + [42] * 7 + [-1, -2, -3, -4, -5, -6, -7, -8]
                  + [0x34, 0x12, -1, 0x40, 0x78, 0x56, 0x34, 0x12, 37] + [55] * 7)
        for host_type in ('LINT', 'ULINT'):
            with self.subTest(host_type=host_type):
                engine = self.checked(['CPS(Src[0],HostRows[0],2);', 'COP(HostView,Dst[0],33);'],
                                      source_type='SINT', source=first + second, source_dims=(64,),
                                      dest_type='SINT', dest=[99] * 33, dest_dims=(33,),
                                      mutate=lambda root: self.eight_byte_bit_records(root, host_type))
                engine.step()
                memory = engine.memory
                self.assertEqual(memory.read('HostRows[0].Trailer'), 0)
                self.assertEqual(memory.read('HostView'),
                                 dict(Header=11, Count=0x1234, High=True, Ready=True, AuxActive=True,
                                      Tail=0x12345678, Trailer=37))
                self.assertEqual(memory.read('Dst'),
                                 [11] + [None] * 7 + [1, 0, 0, 0, 0, 0, 0, -128]
                                 + [0x34, 0x12, 0, 0x40, 0x78, 0x56, 0x34, 0x12, 37] + [None] * 7 + [99])

    def test_ladder_explicit_BIT_hosts_preserve_omissions_and_roll_back_numeric_readback(self):
        engine = self.checked(['CPS(HostRows[0],HostCopy,1);', 'XIC(StartPB)COP(HostCopy.Header,Dst[0],16);'],
                              dest_type='SINT', dest=[99] * 16, dest_dims=(16,), mutate=self.hidden_bit_records)
        memory = engine.memory
        memory.write('HostRows[0].Ready', True)
        memory.write('HostRows[0].AuxActive', True)
        memory.values['hostrows'][0]['High'] = None
        engine.step()
        self.assertEqual(memory.read('HostCopy'), memory.read('HostRows[0]'))
        memory.write('HostRows[0].Tail', 17)
        memory.write('StartPB', True)
        before = copy.deepcopy((memory.values, engine.scan_count, engine.time_ms))
        with self.assertRaisesRegex(ModelError, 'omitted bytes in only part'):
            engine.step()
        self.assertEqual((memory.values, engine.scan_count, engine.time_ms), before)
        memory.write('HostRows[0].High', True)
        engine.step()
        self.assertEqual(memory.read('Dst'), [0, 0, 0, 0, -127, None, 0, 0, 4, None, None, None, 17, 0, 0, 0])

    def test_ladder_explicit_BIT_host_must_precede_its_aliases(self):
        def invalid(root):
            self.hidden_bit_records(root)
            members = root.find(".//DataType[@Name='HostPacket']/Members")
            host = members.find("Member[@Name='ZZZZZZZZZZStatus']")
            members.remove(host)
            members.append(host)

        engine = self.engine(['CPS(Src[0],HostRows[0],1);'], mutate=invalid)
        self.assertTrue(any('identical declared element types' in blocker for blocker in engine.blockers), engine.blockers)

    @staticmethod
    def timer_counter_records(root):
        controller = root.find('Controller')
        tags = controller.find('Tags')
        timers = E.SubElement(tags, 'Tag', Name='TimerRows', TagType='Base', DataType='TIMER', Dimensions='3')
        data = E.SubElement(timers, 'Data', Format='Decorated')
        array = E.SubElement(data, 'Array', DataType='TIMER', Dimensions='3')
        for index in range(3):
            E.SubElement(array, 'Element', Index=f'[{index}]').append(basic_record('TIMER', 11 + index))
        E.SubElement(tags, 'Tag', Name='TimerView', TagType='Alias', AliasFor='TimerRows[1]')

        schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name='StatusPacket', Class='User')
        members = E.SubElement(schema, 'Members')
        packet = E.SubElement(tags, 'Tag', Name='Packet', TagType='Base', DataType='StatusPacket')
        storage = E.SubElement(E.SubElement(packet, 'Data', Format='Decorated'), 'Structure', DataType='StatusPacket')
        fields = (('Header', 'DINT'), ('Delay', 'TIMER'), ('Count', 'COUNTER'), ('Guard', 'INT'))
        for field, dtype in fields:
            E.SubElement(members, 'Member', Name=field, DataType=dtype, Dimension='0')
            if dtype in ('TIMER', 'COUNTER'):
                storage.append(basic_record(dtype, 0, member=field))
            else:
                E.SubElement(storage, 'DataValueMember', Name=field, DataType=dtype, Value='99')

    def test_ladder_timer_byte_image_roundtrips_through_selected_alias(self):
        engine = self.checked(['CPS(Src[0],TimerView,1);', 'COP(TimerView,Dst[0],3);'],
                              source_type='UDINT', source=[0xabcd1234, 500, 123],
                              dest_type='UDINT', dest=[99] * 4, dest_dims=(4,),
                              mutate=self.timer_counter_records)
        memory = engine.memory
        guards = [copy.deepcopy(memory.read(f'TimerRows[{index}]')) for index in (0, 2)]
        engine.last_timer.update({('timerrows', (0,)): 2, ('timerrows', (1,)): 5})
        before_clock = engine.last_timer.copy()
        engine.step()
        self.assertEqual(memory.read('TimerRows'), [
            guards[0], dict(PRE=500, ACC=123, EN=True, TT=False, DN=True), guards[1],
        ])
        self.assertEqual(memory.read('Dst'), [0xa0000000, 500, 123, 99])
        self.assertEqual(engine.last_timer, before_clock)

    def test_ladder_copy_spans_nested_timer_counter_words_and_numeric_fields(self):
        payload = [42, 0x60000003, 1000, 17, 0xdfffffff, 20, 0xffffffff]
        engine = self.checked(['CPS(Src[0],Packet.Header,7);', 'COP(Packet.Header,Dst[0],7);'],
                              source_type='UDINT', source=payload, source_dims=(7,),
                              dest_type='UDINT', dest=[99] * 8, dest_dims=(8,),
                              mutate=self.timer_counter_records)
        engine.step()
        self.assertEqual(engine.memory.read('Packet'), {
            'Header': 42, 'Delay': dict(PRE=1000, ACC=17, EN=False, TT=True, DN=True),
            'Count': dict(PRE=20, ACC=-1, CU=True, CD=True, DN=False, OV=True, UN=True), 'Guard': 99,
        })
        self.assertEqual(engine.memory.read('Dst'), [42, 0x60000000, 1000, 17, 0xd8000000, 20, 0xffffffff, 99])

    def test_ladder_timer_member_span_propagates_through_next_record(self):
        engine = self.checked(['CPS(TimerRows[0].PRE,TimerView.PRE,4);'], mutate=self.timer_counter_records)
        memory = engine.memory
        memory.write('TimerRows[0].PRE', 222)
        memory.values['timerrows'][1]['TT'] = None
        memory.write('TimerRows[2].ACC', 23)
        engine.step()
        self.assertEqual(memory.read('TimerRows[1]'), dict(PRE=222, ACC=11, EN=True, TT=None, DN=False))
        self.assertEqual(memory.read('TimerRows[2]'), dict(PRE=222, ACC=23, EN=True, TT=None, DN=False))

    def test_ladder_timer_to_nested_counter_transfers_only_mapped_bits(self):
        engine = self.checked(['COP(TimerView,Packet.Count,1);'], mutate=self.timer_counter_records)
        memory = engine.memory
        memory.values['timerrows'][1]['TT'] = None
        memory.write('TimerView.DN', True)
        memory.write('Packet.Count.OV', True)
        engine.step()
        self.assertEqual(memory.read('Packet.Count'),
                         dict(PRE=500, ACC=12, CU=True, CD=None, DN=True, OV=False, UN=False))
        self.assertEqual(memory.read('Packet.Delay.ACC'), 0)

    def test_ladder_timer_short_prefix_preserves_flags_and_omitted_readback_rolls_back(self):
        engine = self.checked(['CPS(Src[0],TimerView,1);', 'MOV(431,TimerView.PRE);',
                               'COP(TimerView,Dst[0],3);'],
                              source_type='SINT', source=[-1, -1, -1],
                              dest_type='UDINT', dest=[99] * 3, mutate=self.timer_counter_records)
        memory = engine.memory
        memory.values['timerrows'][1]['TT'] = None
        before = copy.deepcopy((memory.values, engine.scan_count, engine.time_ms))
        with self.assertRaisesRegex(ModelError, 'omitted bytes in only part'):
            engine.step()
        self.assertEqual((memory.values, engine.scan_count, engine.time_ms), before)
        memory.write('TimerView.TT', False)
        engine.step()
        self.assertEqual(memory.read('TimerRows[1]'), dict(PRE=431, ACC=12, EN=True, TT=False, DN=False))
        self.assertEqual(memory.read('Dst'), [0x80000000, 431, 12])

    @staticmethod
    def control_records(root):
        controller = root.find('Controller')
        tags = controller.find('Tags')
        rows = E.SubElement(tags, 'Tag', Name='ControlRows', TagType='Base', DataType='CONTROL', Dimensions='3')
        data = E.SubElement(rows, 'Data', Format='Decorated')
        array = E.SubElement(data, 'Array', DataType='CONTROL', Dimensions='3')
        for index in range(3):
            E.SubElement(array, 'Element', Index=f'[{index}]').append(basic_record('CONTROL', index + 3))
        E.SubElement(tags, 'Tag', Name='ControlView', TagType='Alias', AliasFor='ControlRows[1]')

        schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name='QueuePacket', Class='User')
        members = E.SubElement(schema, 'Members')
        packet = E.SubElement(tags, 'Tag', Name='Packet', TagType='Base', DataType='QueuePacket')
        storage = E.SubElement(E.SubElement(packet, 'Data', Format='Decorated'), 'Structure', DataType='QueuePacket')
        for field, dtype in (('Header', 'DINT'), ('QueueState', 'CONTROL'), ('Guard', 'DINT')):
            E.SubElement(members, 'Member', Name=field, DataType=dtype, Dimension='0')
            if dtype == 'CONTROL':
                storage.append(basic_record(dtype, 0, member=field))
            else:
                E.SubElement(storage, 'DataValueMember', Name=field, DataType=dtype, Value='99')
        tag(tags, 'QueueData', 'DINT', [11, 22, 33, 999], dims=(4,))
        tag(tags, 'Popped', 'DINT', -1)

    def test_ladder_control_roundtrip_maps_status_flags_and_signed_numbers(self):
        engine = self.checked(['CPS(Src[0],ControlView,1);', 'COP(ControlView,Dst[0],3);'],
                              source_type='UDINT', source=[0xa5010203, 40, 0xfffffffd],
                              dest_type='UDINT', dest=[99] * 4, dest_dims=(4,), mutate=self.control_records)
        memory = engine.memory
        before = copy.deepcopy(memory.read('ControlRows'))
        engine.step()
        expected = dict(LEN=40, POS=-3, EN=True, EU=False, DN=True, EM=False,
                        ER=False, UL=True, IN=False, FD=True)
        self.assertEqual(memory.read('ControlRows'), [before[0], expected, before[2]])
        self.assertEqual(memory.read('Dst'), [0xa5000000, 40, 0xfffffffd, 99])

    def test_ladder_control_copy_supplies_the_live_fifo_cursor_and_status(self):
        engine = self.checked(['CPS(Src[0],Packet.Header,4);',
                               'FFU(QueueData[0],Popped,Packet.QueueState,?,?);',
                               'COP(Packet.Header,Dst[0],5);'],
                              source_type='UDINT', source=[42, 0x07010203, 3, 2], source_dims=(4,),
                              dest_type='UDINT', dest=[99] * 6, dest_dims=(6,), mutate=self.control_records)
        engine.step()
        memory = engine.memory
        self.assertEqual(memory.read('Popped'), 11)
        self.assertEqual(memory.read('QueueData'), [22, 33, 0, 999])
        self.assertEqual(memory.read('Dst'), [42, 0x47000000, 3, 1, 99, 99])

    def test_ladder_control_pos_read_crosses_the_next_record_and_rolls_back_on_omitted_flag(self):
        engine = self.checked(['MOV(71,ControlRows[0].POS);', 'COP(ControlRows[0].POS,Dst[0],4);'],
                              dest_type='UDINT', dest=[99] * 5, dest_dims=(5,), mutate=self.control_records)
        memory = engine.memory
        memory.values['controlrows'][1]['FD'] = None
        before = copy.deepcopy((memory.values, engine.scan_count, engine.time_ms))
        with self.assertRaisesRegex(ModelError, 'omitted bytes in only part'):
            engine.step()
        self.assertEqual((memory.values, engine.scan_count, engine.time_ms), before)
        memory.write('ControlView.FD', True)
        engine.step()
        self.assertEqual(memory.read('Dst'), [71, 0x85000000, 4, 2, 99])

    @staticmethod
    def temporal_records(root):
        controller = root.find('Controller')
        schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name='TemporalPacket', Class='User')
        members = E.SubElement(schema, 'Members')
        fields = (('Kind', 'DINT', '0'), ('Samples', 'TIME32', '2'), ('Elapsed', 'TIME', '0'),
                  ('Delay', 'LTIME', '0'), ('Stamp', 'DT', '0'), ('StampNs', 'LDT', '0'), ('Tail', 'SINT', '0'))
        for name, dtype, dimension in fields:
            E.SubElement(members, 'Member', Name=name, DataType=dtype, Dimension=dimension)
        tags = controller.find('Tags')
        rows = E.SubElement(tags, 'Tag', Name='TimeRows', TagType='Base', DataType='TemporalPacket', Dimensions='2')
        data = E.SubElement(rows, 'Data', Format='Decorated')
        array = E.SubElement(data, 'Array', DataType='TemporalPacket', Dimensions='2')
        for index in range(2):
            element = E.SubElement(array, 'Element', Index=f'[{index}]')
            record = E.SubElement(element, 'Structure', DataType='TemporalPacket')
            for name, dtype, dimension in fields:
                if dimension == '2':
                    samples = E.SubElement(record, 'ArrayMember', Name=name, DataType=dtype, Dimensions=dimension)
                    for row in range(2):
                        E.SubElement(samples, 'Element', Index=f'[{row}]', Value='0')
                else:
                    E.SubElement(record, 'DataValueMember', Name=name, DataType=dtype, Value='0')
        E.SubElement(tags, 'Tag', Name='TimeView', TagType='Alias', AliasFor='TimeRows[1]')

    @staticmethod
    def temporal_packet_image():
        packed = struct.pack('<iii4xqqQQb7x', 42, -311, 912, -1_234_567, 92_000_017,
                             1767225600000001, 1767225600000000123, 37)
        return list(struct.unpack('<56b', packed))

    def test_ladder_udt_byte_copy_preserves_temporal_ticks_and_alignment(self):
        payload = self.temporal_packet_image()
        engine = self.checked(['CPS(Src[0],TimeView,1);', 'COP(TimeView.Kind,Dst[0],56);'],
                              source_type='SINT', source=payload, source_dims=(56,),
                              dest_type='SINT', dest=[99] * 57, dest_dims=(57,), mutate=self.temporal_records)
        memory = engine.memory
        guard = copy.deepcopy(memory.read('TimeRows[0]'))
        engine.step()
        self.assertEqual(memory.read('TimeRows'), [guard, {
            'Kind': 42, 'Samples': [-311, 912], 'Elapsed': -1_234_567, 'Delay': 92_000_017,
            'Stamp': 1767225600000001, 'StampNs': 1767225600000000123, 'Tail': 37,
        }])
        padding = {*range(12, 16), *range(49, 56)}
        self.assertEqual(memory.read('Dst'), [None if i in padding else value for i, value in enumerate(payload)] + [99])

    def test_ladder_temporal_copy_validates_completed_and_partial_ticks_before_writing(self):
        payload = self.temporal_packet_image()
        invalid = payload[:47] + [-1] + payload[48:]
        calls = ['MOV(71,SpeedCommand);', 'CPS(Src[0],TimeView,1);']
        bad = self.checked(calls, source_type='SINT', source=invalid, source_dims=(56,), mutate=self.temporal_records)
        before = copy.deepcopy((bad.memory.values, bad.scan_count, bad.time_ms))
        with self.assertRaisesRegex(ModelError, 'LDT requires exact ticks'):
            bad.step()
        self.assertEqual((bad.memory.values, bad.scan_count, bad.time_ms), before)

        prefix = payload[:32] + [-85]
        short = self.checked(calls, source_type='SINT', source=prefix, source_dims=(33,), mutate=self.temporal_records)
        memory = short.memory
        memory.values['timerows'][1]['Stamp'] = None
        before = copy.deepcopy((memory.values, short.scan_count, short.time_ms))
        with self.assertRaisesRegex(ModelError, 'Partial numeric-copy destination must be known'):
            short.step()
        self.assertEqual((memory.values, short.scan_count, short.time_ms), before)
        memory.write('TimeView.Stamp', 0x123456789abc)
        short.step()
        self.assertEqual(memory.read('TimeView')['Stamp'], 0x123456789aab)
        self.assertEqual(memory.read('TimeView')['StampNs'], 0)

    def test_v35_ladder_direct_temporal_copy_operands_remain_outside_the_byte_profile(self):
        for text in ('COP(TimeView.Stamp,Dst[0],2);', 'CPS(Src[0],TimeView.Samples[0],1);'):
            with self.subTest(text=text):
                engine = self.engine([text], mutate=self.temporal_records)
                self.assertTrue(any('Time/date COP/CPS' in blocker for blocker in engine.blockers), engine.blockers)

    def test_real_dint_bit_patterns_are_reinterpreted_in_both_languages(self):
        for instruction in ('COP','CPS'):
            for st in (False,True):
                e=self.checked([instruction+'(Src[0],Dst[0],3);'],st=st);e.step()
                self.assertEqual(e.memory.read('Dst'),[1,2,-2.5])

    def test_real_to_integer_uses_bits_instead_of_numeric_conversion(self):
        e=self.checked(source_type='REAL',source=[1,2,-2.5],dest_type='DINT');e.step()
        self.assertEqual(e.memory.read('Dst'),[1065353216,1073741824,-1071644672])

    def test_signed_unsigned_images_cover_every_integer_width(self):
        cases=(('SINT',-1,'USINT',255),('USINT',255,'SINT',-1),('INT',-2,'UINT',65534),('UINT',65535,'INT',-1),
               ('DINT',-2,'UDINT',4294967294),('UDINT',2147483648,'DINT',-2147483648),
               ('LINT',-2,'ULINT',18446744073709551614),('ULINT',9223372036854775808,'LINT',-9223372036854775808))
        for source_type,value,dest_type,expected in cases:
            e=self.checked(['CPS(Src,Dst,1);'],source_type=source_type,source=value,source_dims=None,dest_type=dest_type,dest=0,dest_dims=None)
            with self.subTest(source=source_type,dest=dest_type):e.step();self.assertEqual(e.memory.read('Dst'),expected)

    def test_destination_element_width_determines_transfer_size(self):
        e=self.checked(['COP(Src[0],Dst[0],2);'],source=[0x12345678],source_dims=(1,),dest_type='INT',dest=[0,0],dest_dims=(2,));e.step()
        self.assertEqual(e.memory.read('Dst'),[0x5678,0x1234])
        e=self.checked(['COP(Src[0],Dst,1);'],source_type='INT',source=[0x5678,0x1234],source_dims=(2,),dest_type='DINT',dest=0,dest_dims=None);e.step()
        self.assertEqual(e.memory.read('Dst'),0x12345678)

    def test_little_endian_signed_bytes_can_build_real_values(self):
        e=self.checked(['COP(Src[0],Dst[0],2);'],source_type='SINT',source=[0,0,-128,63,0,0,32,-64],source_dims=(8,),dest=[0,0],dest_dims=(2,));e.step()
        self.assertEqual(e.memory.read('Dst'),[1,-2.5])

    def test_source_end_clip_preserves_uncopied_destination_bytes(self):
        e=self.checked(['COP(Src[0],Dst[0],20);'],source_type='SINT',source=[1,2,3,4,5],source_dims=(5,),dest_type='DINT',dest=[0,0x11223344,0x55667788]);e.step()
        self.assertEqual(e.memory.read('Dst'),[0x04030201,0x11223305,0x55667788])

    def test_destination_end_and_source_start_offsets_clip_correctly(self):
        e=self.checked(['COP(Src[1],Dst[1],20);'],source_type='SINT',source=[9,1,2,3,4,5],source_dims=(6,),dest_type='INT',dest=[99,0,0]);e.step()
        self.assertEqual(e.memory.read('Dst'),[99,0x0201,0x0403])

    def test_partial_wide_destination_preserves_upper_half(self):
        e=self.checked(['CPS(Src,Dst,1);'],source_type='REAL',source=1,source_dims=None,dest_type='ULINT',dest=0x1122334400000000,dest_dims=None);e.step()
        self.assertEqual(e.memory.read('Dst'),0x112233443f800000)

    def test_partial_source_element_does_not_copy_its_remaining_bytes(self):
        e=self.checked(['COP(Src,Dst,1);'],source_type='ULINT',source=0x112233443f800000,source_dims=None,dest_type='REAL',dest=0,dest_dims=None);e.step()
        self.assertEqual(e.memory.read('Dst'),1)

    def test_full_overwrite_establishes_unknown_destination(self):
        e=self.checked();e.memory.values['dst']=[None]*3;e.step();self.assertEqual(e.memory.read('Dst'),[1,2,-2.5])

    def test_partial_overwrite_requires_known_preserved_bytes(self):
        e=self.checked(['COP(Src,Dst,1);'],source_type='SINT',source=1,source_dims=None,dest_type='DINT',dest=0,dest_dims=None)
        e.memory.values['dst']=None
        with self.assertRaisesRegex(ModelError,'Partial numeric-copy destination'):e.step()
        self.assertEqual((e.memory.values['dst'],e.time_ms),(None,0))

    def test_wholly_omitted_elements_propagate_in_same_and_mixed_type_copies(self):
        for dest_type, expected in (('REAL', [1.0, None, -2.5]),
                                    ('DINT', [1065353216, None, -1071644672])):
            with self.subTest(dest_type=dest_type):
                engine = self.checked(dest_type=dest_type)
                engine.memory.values['src'][1] = None
                engine.step()
                self.assertEqual(engine.memory.read('Dst'), expected)

    def test_mixed_width_copy_keeps_omitted_words_when_splitting_and_recombining(self):
        def prepare(root):
            tags = root.find('Controller/Tags')
            source = tags.find('Tag[@Name="Src"]/Data/Array')
            source.remove(source.find('Element[@Index="[1]"]'))
            tag(tags, 'Roundtrip', 'DINT', [99, 99, 99], dims=(3,))

        for st in (False, True):
            with self.subTest(structured_text=st):
                engine = self.checked(['COP(Src[0],Dst[1],6);', 'CPS(Dst[1],Roundtrip[0],3);'],
                                      source=[0x04030201, 0, 0x0C0B0A09], dest_type='INT',
                                      dest=[99] * 8, dest_dims=(8,), mutate=prepare, st=st)
                engine.step()
                self.assertEqual(engine.memory.read('Dst'),
                                 [99, 0x0201, 0x0403, None, None, 0x0A09, 0x0C0B, 99])
                self.assertEqual(engine.memory.read('Roundtrip'), [0x04030201, None, 0x0C0B0A09])

    def test_mixed_and_partial_omitted_destination_elements_fault_before_any_write(self):
        for count, omitted, expected in (
            (8, 5, 0x08070605),
            (5, 4, 0x55667705),
        ):
            with self.subTest(source_length=count, omitted_index=omitted):
                engine = self.checked(['MOV(77,SpeedCommand);', 'CPS(Src[0],Dst[0],2);'],
                                      source_type='SINT', source=list(range(1, count + 1)),
                                      source_dims=(count,), dest_type='DINT',
                                      dest=[0x11223344, 0x55667788, 99])
                engine.memory.values['src'][omitted] = None
                before = copy.deepcopy((engine.memory.values, engine.scan_count, engine.time_ms))
                with self.assertRaisesRegex(ModelError, 'omitted bytes in only part'):
                    engine.step()
                self.assertEqual((engine.memory.values, engine.scan_count, engine.time_ms), before)
                engine.memory.write(f'Src[{omitted}]', omitted + 1)
                engine.step()
                self.assertEqual(engine.memory.read('Dst'), [0x04030201, expected, 99])

    def test_nonfinite_real_images_round_trip_without_quieting_signaling_nan(self):
        images = [0x7f800000, 0xff800000, 0xffc12345, 0x7f800001]

        def add_image(root):
            tag(root.find('./Controller/Tags'), 'Roundtrip', 'UDINT', [0] * 4, dims=(4,))

        for st in (False, True):
            with self.subTest(structured_text=st):
                e = self.checked(['COP(Src[0],Dst[0],4);', 'CPS(Dst[0],Roundtrip[0],4);'],
                                 source_type='UDINT', source=images, source_dims=(4,),
                                 dest=[0] * 4, dest_dims=(4,), mutate=add_image, st=st)
                e.memory.values['dst'] = [None] * 4
                e.step()
                a, b, quiet, signaling = e.memory.read('Dst')
                self.assertEqual((a, b), (math.inf, -math.inf))
                self.assertTrue(math.isnan(quiet) and math.isnan(signaling))
                self.assertEqual(e.memory.read('Roundtrip'), images)

    def test_partial_real_copy_preserves_nonfinite_backing_bytes(self):
        def add_images(root):
            tags = root.find('./Controller/Tags')
            tag(tags, 'Seed', 'UDINT', 0xff812345)
            tag(tags, 'Roundtrip', 'UDINT', 0)

        e = self.checked(['COP(Seed,Dst,1);', 'CPS(Src,Dst,1);', 'COP(Dst,Roundtrip,1);'],
                         source_type='USINT', source=0xa5, source_dims=None,
                         dest=0, dest_dims=None, mutate=add_images)
        e.step()
        self.assertTrue(math.isnan(e.memory.read('Dst')))
        self.assertEqual(e.memory.read('Roundtrip'), 0xff8123a5)

    def test_signed_zero_roundtrips_through_its_integer_image(self):
        e=self.checked(['COP(Src,Dst,1);'],source_type='REAL',source=-0.0,source_dims=None,dest_type='DINT',dest=0,dest_dims=None);e.step()
        self.assertEqual(e.memory.read('Dst'),-2147483648)

    def test_same_type_overlap_propagates_forward_and_copies_backward(self):
        for instruction in ('COP','CPS'):
            e=self.checked([instruction+'(Src[0],Src[1],20);'],source=[1,2,3]);e.step();self.assertEqual(e.memory.read('Src'),[1,1,1])
            e=self.checked([instruction+'(Src[1],Src[0],20);'],source=[1,2,3]);e.step();self.assertEqual(e.memory.read('Src'),[2,3,3])

    def test_aliased_overlap_uses_the_same_resolved_region(self):
        def alias(root):E.SubElement(root.find('./Controller/Tags'),'Tag',Name='AliasSrc',TagType='Alias',AliasFor='Src')
        e=self.checked(['COP(AliasSrc[0],Src[1],2);'],source=[1,2,3],mutate=alias);e.step();self.assertEqual(e.memory.read('Src'),[1,1,1])

    def test_large_flat_overlap_preserves_forward_order_and_rolls_back(self):
        count = 2051
        seed = [100, -8, None, 23, 37]
        destination = [999] * count

        def configure(root):
            tags = root.find('./Controller/Tags')
            E.SubElement(tags, 'Tag', Name='AliasSrc', TagType='Alias', AliasFor='Src')
            source = tags.find('Tag[@Name="Src"]/Data/Array')
            source.remove(source.find('Element[@Index="[2]"]'))
            tag(tags, 'FaultDivisor', 'DINT', 0)

        engine = self.checked(
            ['MOV(555,Src[7]);', 'CPS(AliasSrc[0],Src[5],Length);', 'CPT(SpeedCommand,1/FaultDivisor);'],
            source=[100, -8, 0, 23, 37, *destination, -1], source_dims=(count + 6,), mutate=configure)
        memory = engine.memory
        memory.write('Length', count)
        before = copy.deepcopy((memory.values, engine.scan_count, engine.time_ms, engine.scheduler_description()))
        with self.assertRaises(ModelError):
            engine.step()
        self.assertEqual((memory.values, engine.scan_count, engine.time_ms, engine.scheduler_description()), before)
        self.assertEqual(engine.changes, [])

        memory.write('FaultDivisor', 1)
        filled = (seed * (count // len(seed) + 1))[:count]
        changes = engine.step()
        self.assertEqual(memory.read('Src'), [*seed, *filled, -1])
        rows = [(row['tag'], row['before'], row['after']) for row in changes if row['tag'].startswith('Src[')]
        self.assertEqual(rows, [(f'Src[{index}]', 999, value) for index, value in enumerate(filled, 5)])
        self.assertEqual(engine.changes, changes[:2000])

    def test_same_type_copy_between_flat_and_multidimensional_arrays(self):
        engine = self.checked(['COP(Src[1],Dst[0,1],3);', 'CPS(Dst[0,1],Src[0],3);'],
                              source=[0, 1, 2, 3], source_dims=(4,), dest_type='DINT',
                              dest=[99] * 6, dest_dims=(2, 3), st=True)
        engine.step()
        self.assertEqual(engine.memory.read('Dst'), [[99, 1, 2], [3, 99, 99]])
        self.assertEqual(engine.memory.read('Src'), [1, 2, 3, 3])

    def test_multidimensional_arrays_copy_row_major_from_selected_offsets(self):
        e=self.checked(['COP(Src[0,1,0],Dst[0,1],3);'],source=[0,0,1065353216,1073741824,-1071644672,0,0,0],source_dims=(2,2,2),dest=[0]*6,dest_dims=(2,3));e.step()
        self.assertEqual(e.memory.read('Dst'),[[0,1,2],[-2.5,0,0]])

    def test_zero_length_reads_no_values_and_changes_nothing(self):
        e=self.checked(['COP(Src[0],Dst[0],0);']);e.memory.values['src']=[None]*3;e.step();self.assertEqual(e.memory.read('Dst'),[0,0,0])

    def test_huge_requested_length_clips_to_small_actual_regions(self):
        e=self.checked(['COP(Src,Dst,100000);'],source=1065353216,source_dims=None,dest=0,dest_dims=None);e.step();self.assertEqual(e.memory.read('Dst'),1)

    def test_dynamic_lengths_recompute_and_negative_fault_rolls_back(self):
        e=self.checked(['MOV(99,SpeedCommand);','COP(Src[0],Dst[0],Length);']);e.memory.write('Length',1);e.step();self.assertEqual(e.memory.read('Dst'),[1,0,0])
        e.memory.write('Length',-1);before=copy.deepcopy((e.memory.values,e.time_ms,e.scan_count,e.scheduler_description()))
        with self.assertRaisesRegex(ModelError,'length'):e.step()
        self.assertEqual((e.memory.values,e.time_ms,e.scan_count,e.scheduler_description()),before)

    def test_false_rung_and_prescan_do_not_copy(self):
        e=self.checked(['XIC(StartPB)COP(Src[0],Dst[0],3);']);e.step();self.assertEqual(e.memory.read('Dst'),[0,0,0])
        e.memory.write('StartPB',True);e.step();e.memory.write('Dst[0]',9);e.enter_run();self.assertEqual(e.memory.read('Dst')[0],9)

    def test_byte_budget_failure_restores_all_prior_writes(self):
        e=self.checked(['MOV(99,SpeedCommand);','COP(Src[0],Dst[0],3);']);e.instruction_limit=5;before=copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError,'byte budget'):e.step()
        self.assertEqual((e.memory.values,e.time_ms),(before,0))

    def test_transfer_cap_applies_to_actual_bytes(self):
        e=self.checked(['COP(Src[0],Dst[0],32768);'],source=[0]*8192,source_dims=(8192,),dest_type='SINT',dest=[0]*32768,dest_dims=(32768,));e.step()
        self.assertEqual(len(e.memory.read('Dst')),32768)
        e=self.engine(['COP(Src[0],Dst[0],32769);'],source=[0]*8193,source_dims=(8193,),dest_type='SINT',dest=[0]*32769,dest_dims=(32769,))
        self.assertTrue(any('32768 bytes' in problem for problem in e.blockers))

    def test_readonly_source_is_allowed_and_constant_destination_blocks(self):
        def source_constant(root):root.find('./Controller/Tags/Tag[@Name="Src"]').set('Constant','true')
        e=self.checked(mutate=source_constant);e.step();self.assertEqual(e.memory.read('Dst'),[1,2,-2.5])
        def dest_constant(root):root.find('./Controller/Tags/Tag[@Name="Dst"]').set('Constant','true')
        self.assertTrue(self.engine(mutate=dest_constant).blockers)

    def test_bits_literals_and_aggregate_mismatches_are_blocked(self):
        for text in ('COP(Src[0].0,Dst[0],1);','COP(1,Dst[0],1);','COP(Src[0],StartPB,1);','COP(StationTimer,Dst[0],1);'):
            self.assertTrue(self.engine([text]).blockers)

    def test_other_profiles_keep_legacy_matching_copy_and_block_mixed_forms(self):
        for version,processor in (('34','1756-L85E'),('35','1756-L73')):
            def profile(root):root.find('Controller').set('MajorRev',version);root.find('Controller').set('ProcessorType',processor)
            self.assertTrue(self.engine(mutate=profile).blockers)
            e=self.engine(['COP(Src[0],Src[1],2);'],source=[1,2,3],mutate=profile)
            if version=='34':self.assertTrue(any('Revision 34' in b for b in e.blockers))
            else:self.assertEqual(e.blockers,[]);e.step();self.assertEqual(e.memory.read('Src'),[1,1,1])
            self.assertFalse(e.report()['numeric_copy']['available'])

    def test_report_exposes_byte_contract_for_existing_copy_instructions(self):
        e=self.checked();profile=e.report()['numeric_copy'];self.assertTrue(profile['available']);self.assertFalse(profile['native_runtime_parity'])
        self.assertEqual((profile['endianness'],profile['types']),('little',['DINT','INT','LINT','LREAL','REAL','SINT','UDINT','UINT','ULINT','USINT']))
        self.assertEqual(profile['instructions'],['COP','CPS'])
        self.assertEqual([ARITIES[name] for name in profile['instructions']],[3,3])
        self.assertTrue(set(profile['instructions']).isdisjoint(ST_ONLY_ARITIES))

    def test_program_local_and_aoi_inout_arrays_use_resolved_regions(self):
        def setup(root):
            tags=root.find('./Controller/Tags');t=tags.find('./Tag[@Name="Src"]');tags.remove(t);root.find('./Controller/Programs/Program/Tags').append(t)
            E.SubElement(tags,'Tag',Name='AliasSrc',TagType='Alias',AliasFor='Program:MainProgram.Src')
            a=E.SubElement(root.find('./Controller/AddOnInstructionDefinitions'),'AddOnInstructionDefinition',Name='ConvertBlock',Revision='1.0');p=E.SubElement(a,'Parameters')
            for name,usage in (('EnableIn','Input'),('EnableOut','Output')):E.SubElement(p,'Parameter',Name=name,TagType='Base',DataType='BOOL',Usage=usage,Required='false',Visible='false')
            for name,dtype in (('Input','DINT'),('Output','REAL')):E.SubElement(p,'Parameter',Name=name,TagType='Base',DataType=dtype,Dimensions='3',Usage='InOut',Required='true',Visible='true')
            E.SubElement(a,'LocalTags');logic(E.SubElement(E.SubElement(a,'Routines'),'Routine',Name='Logic',Type='ST'),['COP(Input[0],Output[0],3);'])
            t=E.SubElement(tags,'Tag',Name='Instance',DataType='ConvertBlock',TagType='Base');obj=E.SubElement(E.SubElement(t,'Data',Format='Decorated'),'Structure',DataType='ConvertBlock')
            for name in ('EnableIn','EnableOut'):E.SubElement(obj,'DataValueMember',Name=name,DataType='BOOL',Value='0')
        e=self.checked(['ConvertBlock(Instance,AliasSrc,Dst);'],mutate=setup,st=True);e.step();self.assertEqual(e.memory.read('Dst'),[1,2,-2.5])
        h=Engine(e.project,'routine','MainProgram/MainRoutine');self.assertEqual(h.blockers,[]);h.step();self.assertEqual(h.memory.read('Dst'),[1,2,-2.5])

    def test_st_nested_record_member_arrays_copy_within_member_boundaries(self):
        def nested(root):
            members=E.SubElement(E.SubElement(root.find('./Controller/DataTypes'),'DataType',Name='PacketCell',Class='User',Family='NoFamily'),'Members')
            for name,dtype,dimension in (('Bytes','SINT','5'),('Words','DINT','3'),('Sentinel','DINT','0')):E.SubElement(members,'Member',Name=name,DataType=dtype,Dimension=dimension)
            tags=root.find('./Controller/Tags');t=E.SubElement(tags,'Tag',Name='Cells',TagType='Base',DataType='PacketCell',Dimensions='2');arr=E.SubElement(E.SubElement(t,'Data',Format='Decorated'),'Array',DataType='PacketCell',Dimensions='2')
            for i in range(2):
                obj=E.SubElement(E.SubElement(arr,'Element',Index=f'[{i}]'),'Structure',DataType='PacketCell')
                for name,dtype,values in (('Bytes','SINT',[1,2,3,4,5]),('Words','DINT',[0,0x11223344,99])):
                    a=E.SubElement(obj,'ArrayMember',Name=name,DataType=dtype,Dimensions=str(len(values)))
                    for j,value in enumerate(values):E.SubElement(a,'Element',Index=f'[{j}]',Value=str(value))
                E.SubElement(obj,'DataValueMember',Name='Sentinel',DataType='DINT',Value='77')
        e=self.checked(['COP(Cells[1].Bytes[0],Cells[1].Words[0],100);'],mutate=nested,st=True);e.step()
        self.assertEqual(e.memory.read('Cells[1].Words'),[0x04030201,0x11223305,99]);self.assertEqual(e.memory.read('Cells[1].Sentinel'),77)
        self.assertEqual(e.memory.read('Cells[0].Words'),[0,0x11223344,99])

    def test_ladder_source_window_clips_at_the_nested_dint_base_tag(self):
        def fixture(root):
            clipped.ClippedFillTests.nested_dint_record(root)
            view = root.find("./Controller/Tags/Tag[@Name='View']")
            view.set('AliasFor', 'Packet1.Rows[1].Next[1]')

        e = self.checked(['COP(View,Dst[0],100000);'], dest_type='INT',
                         dest=[-1] * 7, dest_dims=(7,), mutate=fixture)
        e.step()
        self.assertEqual(e.memory.read('Dst'), [355, 0, 366, 0, 999, 0, -1])

    def test_ladder_copy_patches_partial_nested_member_and_clips_at_destination(self):
        e = self.checked(['CPS(Src[0],View,100000);'], source_type='SINT',
                         source=[1, 2, 3, 4, 5], source_dims=(5,),
                         mutate=clipped.ClippedFillTests.nested_dint_record)
        e.memory.write('Packet1.Child.Tail', 0x11223344)
        e.step()
        self.assertEqual(e.memory.read('Packet1.Child.Next'), [144, 0x04030201])
        self.assertEqual(e.memory.read('Packet1.Child.Tail'), 0x11223305)
        self.assertEqual(e.memory.read('Packet1.Rows[0].Head'), 207)

        e = self.checked(['COP(Src[0],Packet1.Rows[1].Tail,100000);'],
                         source=[1, 2, 3], mutate=clipped.ClippedFillTests.nested_dint_record)
        e.step()
        self.assertEqual(e.memory.read('Packet1.Rows[1].Next[1]'), 355)
        self.assertEqual(e.memory.read('Packet1.Rows[1].Tail'), 1)
        self.assertEqual(e.memory.read('Packet1.Tail'), 2)
        self.assertEqual(e.memory.read('Dst'), [0, 0, 0])

    def test_dint_overlap_crosses_nested_members_in_ladder(self):
        for instruction, st in itertools.product(('COP', 'CPS'), (False, True)):
            with self.subTest(instruction=instruction, structured_text=st):
                e = self.checked([f'{instruction}(View,Packet1.Child.Tail,4);'],
                                 mutate=clipped.ClippedFillTests.nested_dint_record, st=st)
                e.step()
                self.assertEqual(e.memory.read('Packet1.Child.Tail'), 155)
                self.assertEqual(e.memory.read('Packet1.Rows[0].Values'),
                                 [211, 222, 233] if st else [155, 155, 233])
                self.assertEqual(e.memory.read('Packet1.Rows[0].Head'), 207 if st else 155)

    def test_ladder_dint_copy_live_index_crosses_rows_and_rolls_back(self):
        def fixture(root):
            clipped.ClippedFillTests.flat_dint_array(root, shape=(2, 2))
            tag(root.find('./Controller/Tags'), 'CopyIndex', 'DINT', 99)

        e = self.checked(['XIC(StartPB)CPS(Src[0],Packet1[0,CopyIndex].Tail,Length);',
                          'CPT(SpeedCommand,1/SpeedSetpoint);'],
                         source=[41, 42, 43], mutate=fixture)
        e.memory.write('SpeedSetpoint', 1)
        e.step()
        e.memory.write('StartPB', True)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):
            e.step()
        e.memory.write('CopyIndex', 1)
        e.memory.write('SpeedSetpoint', 0)
        before = clipped.ClippedFillTests.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'zero'):
            e.step()
        self.assertEqual(clipped.ClippedFillTests.snapshot(e), before)
        e.memory.write('SpeedSetpoint', 1)
        e.step()
        self.assertEqual(e.memory.read('Packet1[0,1].Tail'), 41)
        self.assertEqual(e.memory.read('Packet1[1,0].Head'), 42)
        self.assertEqual(e.memory.read('Packet1[1,0].Values'), [43, 222, 233])

    def test_ladder_word_record_roundtrips_real_and_integer_images(self):
        images = [0x7f800001, 0x80000000, 0xffffffff, 0xabcdef00, 9, 0]
        e = self.checked(['COP(Src[0],View,6);', 'CPS(View,Dst[0],6);'],
                         source_type='UDINT', source=images, source_dims=(6,),
                         dest_type='UDINT', dest=[0xffffffff] * 7, dest_dims=(7,),
                         mutate=mixed_word_record)
        e.step()
        self.assertEqual(e.memory.read('Dst'), images + [0xffffffff])
        self.assertTrue(math.isnan(e.memory.read('Packet1.Child.Next[1]')))
        self.assertEqual(e.memory.read('Packet1.Child.Tail'), -2147483648)
        self.assertEqual(e.memory.read('Packet1.Rows[0].Head'), -1)
        self.assertEqual(e.memory.read('Packet1.Rows[0].Values'), [0xabcdef00, 9, 0])
        self.assertEqual(e.memory.read('Packet1.Rows[0].Next'), [244.0, 255.0])

    def test_word_copy_partial_real_write_preserves_high_byte(self):
        e = self.checked(['CPS(Src[0],Packet1.Child.Values[2],2);',
                          'COP(Packet1.Child.Values[2],Dst[0],2);'],
                         source_type='SINT', source=[1, 2, 3, 4, 5, 6, 7], source_dims=(7,),
                         dest_type='UDINT', dest=[0, 0, 99], mutate=mixed_word_record)
        e.memory.write('Packet1.Child.Next[0]', 1.0)
        e.step()
        self.assertEqual(e.memory.read('Dst'), [0x04030201, 0x3f070605, 99])
        self.assertEqual(e.memory.read('Packet1.Child.Next[1]'), 155.0)

    def test_overlapping_word_copy_captures_mixed_source_before_writing(self):
        e = self.checked(['COP(Packet1.Child.Values[0],Packet1.Child.Values[1],6);',
                          'CPS(Packet1.Child.Values[1],Dst[0],6);'],
                         dest_type='UDINT', dest=[0] * 6, dest_dims=(6,),
                         mutate=mixed_word_record)
        e.step()
        self.assertEqual(e.memory.read('Dst'), [111, 122, 133, 0x43100000, 0x431b0000, 166])

    @staticmethod
    def contiguous_numeric_records(root):
        controller = root.find('Controller')
        schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name='NumericRow', Class='User')
        members = E.SubElement(schema, 'Members')
        fields = (('Header', 'DINT'), ('Reading', 'REAL'), ('Token', 'ULINT'))
        for field, kind in fields:
            E.SubElement(members, 'Member', Name=field, DataType=kind, Dimension='0')
        tags = controller.find('Tags')
        rows = E.SubElement(tags, 'Tag', Name='NumericRows', TagType='Base', DataType='NumericRow', Dimensions='4')
        data = E.SubElement(rows, 'Data', Format='Decorated')
        array = E.SubElement(data, 'Array', DataType='NumericRow', Dimensions='4')
        for index in range(4):
            element = E.SubElement(array, 'Element', Index=f'[{index}]')
            storage = E.SubElement(element, 'Structure', DataType='NumericRow')
            values = (index + 11, index + 0.5 if index else -0.0, ((index + 22) << 32) | (index + 33))
            for (field, kind), value in zip(fields, values):
                E.SubElement(storage, 'DataValueMember', Name=field, DataType=kind, Value=str(value))
        E.SubElement(tags, 'Tag', Name='NumericView', TagType='Alias', AliasFor='NumericRows[1]')

    def test_matching_contiguous_mixed_records_copy_forward(self):
        for instruction in ('COP', 'CPS'):
            with self.subTest(instruction=instruction):
                engine = self.checked([f'{instruction}(NumericRows[0].Header,NumericView.Header,8);'],
                                      mutate=self.contiguous_numeric_records)
                memory = engine.memory
                memory.values['numericrows'][0]['Token'] = None
                seed = copy.deepcopy(memory.read('NumericRows[0]'))
                guard = copy.deepcopy(memory.read('NumericRows[3]'))
                engine.step()
                self.assertEqual(memory.read('NumericRows'), [seed, seed, seed, guard])
                for index in range(3):
                    reading = memory.read(f'NumericRows[{index}].Reading')
                    self.assertEqual(struct.pack('<f', reading), b'\x00\x00\x00\x80')

    def test_partial_contiguous_mixed_fields_capture_source_before_writing(self):
        engine = self.checked(['COP(NumericRows[0].Header,NumericView.Header,7);'],
                              mutate=self.contiguous_numeric_records)
        memory = engine.memory
        original = copy.deepcopy(memory.read('NumericRows'))
        engine.step()
        # The low half of row 2's Token comes from the original row 1.
        patched_token = (original[2]['Token'] & 0xffffffff00000000) | (original[1]['Token'] & 0xffffffff)
        self.assertEqual(memory.read('NumericRows'), [
            original[0], original[0], dict(original[1], Token=patched_token), original[3],
        ])

    def test_word_copy_checks_only_types_inside_the_clipped_transfer(self):
        e = self.checked(['COP(Packet1.Child.Values[2],Dst[0],100000);'],
                         dest_type='UDINT', dest=[10], dest_dims=(1,), mutate=mixed_word_record)
        e.memory.values['packet1']['Child']['Values'][2] = None
        e.step()
        self.assertEqual(e.memory.read('Dst'), [None])

        e = self.checked(['MOV(41,SpeedCommand);',
                          'CPS(Packet1.Child.Values[2],Dst[0],2);'],
                         dest_type='UDINT', dest=[5, 6, 7], mutate=mixed_word_record)
        e.memory.values['packet1']['Child']['Next'][0] = None
        e.step()
        self.assertEqual(e.memory.read('Dst'), [133, None, 7])
        self.assertEqual(e.memory.read('SpeedCommand'), 41)

    def test_ladder_narrow_source_alias_crosses_arrays_and_lreal_fields(self):
        e = self.checked(['COP(ByteView,Dst[0],4);'], dest_type='UDINT',
                         dest=[0, 0, 0, 0, 99], dest_dims=(5,), mutate=narrow_record)
        e.step()
        raw = struct.pack('<bhhdi', 4, 0x1122, -32767, 1.0, 777)
        self.assertEqual(e.memory.read('Dst'), list(struct.unpack('<4I', raw[:16])) + [99])

    def test_ladder_narrow_destination_counts_starting_width_and_preserves_high_bytes(self):
        e = self.checked(['CPS(Src[0],Packet.Cells[1].Words[1],2);'],
                         source_type='SINT', source=[1, 2, 3, 4], source_dims=(4,),
                         mutate=narrow_record)
        e.step()
        memory = e.memory
        self.assertEqual(memory.read('Packet.Cells[1].Words'), [0x1122, 0x0201])
        self.assertEqual(struct.pack('<d', memory.read('Packet.Cells[1].Double')),
                         bytes.fromhex('030400000000f03f'))
        self.assertEqual(memory.read('Packet.Cells[1].Marker'), 1777)

    def test_ladder_narrow_scalar_fields_copy_across_natural_boundaries(self):
        e = self.checked(['CPS(Packet.Cells[0].Header,Dst[0],2);'],
                         dest_type='UDINT', dest=[0, 0, 99], mutate=narrow_record)
        e.step()
        raw = struct.pack('<bBhHh', -5, 240, -1234, 0x1234, 0x5678)
        self.assertEqual(e.memory.read('Dst'), list(struct.unpack('<2I', raw)) + [99])

    def test_ladder_padded_source_exposes_unknown_bytes_without_shifting_fields(self):
        cases = (
            ('array start', [4, 0x2e, 0xfb, 0x34, 0x12, 0x78, 0x56, None]),
            ('array end', [3, None, 4, None, None, None, 0x22, 0x11]),
        )
        for padding, expected in cases:
            with self.subTest(padding=padding):
                e = self.checked(['COP(ByteView,Dst[0],8);'], dest_type='USINT',
                                 dest=[99] * 8, dest_dims=(8,),
                                 mutate=lambda root: narrow_record(root, padded=padding))
                e.step()
                self.assertEqual(e.memory.read('Dst'), expected)

    def test_ladder_padded_destination_consumes_padding_and_preserves_uncopied_bytes(self):
        engine = self.checked(['CPS(Src[0],ByteView,7);'], source_type='SINT',
                              source=[7, 8, 9, 10, 11, 12, 13], source_dims=(7,),
                              mutate=lambda root: narrow_record(root, padded='array end'))
        engine.step()
        memory = engine.memory
        self.assertEqual(memory.read('Packet.Cells[0].Bytes'), [-1, 2, 7])
        self.assertEqual(memory.read('Packet.Cells[0].ByteGuard'), 9)
        self.assertEqual(memory.read('Packet.Cells[0].Words'), [0x110d, -32767])
        self.assertEqual(memory.read('Packet.Cells[1].Bytes'), [-1, 2, 3])

    def test_ladder_padding_in_part_of_an_element_rolls_back_the_advance(self):
        engine = self.checked(['MOV(41,SpeedCommand);', 'CPS(ByteView,Dst[0],1);'],
                              dest_type='INT', dest=[0x1122, 99, 99],
                              mutate=lambda root: narrow_record(root, padded='array end'))
        before = copy.deepcopy((engine.memory.values, engine.time_ms, engine.scan_count))
        with self.assertRaisesRegex(ModelError, 'omitted bytes in only part'):
            engine.step()
        self.assertEqual((engine.memory.values, engine.time_ms, engine.scan_count), before)
        self.assertEqual(engine.changes, [])

    def test_ladder_matching_padded_windows_propagate_forward_and_clip_at_base_tag(self):
        def padded_array(root):
            clipped.ClippedFillTests.flat_dint_array(root)
            schema = root.find(".//DataType[@Name='FlatDints']/Members/Member[@Name='Tail']")
            schema.set('DataType', 'SINT')
            tag = root.find(".//Tag[@Name='Packet1']")
            for index, tail in enumerate(tag.findall(".//DataValueMember[@Name='Tail']")):
                tail.set('DataType', 'SINT')
                tail.set('Value', str(10 + index))

        engine = self.checked(['CPS(Packet1[0].Head,Packet1[1].Head,100000);',
                               'COP(Packet1[2].Tail,Dst[0],8);'],
                              dest_type='SINT', dest=[99] * 8, dest_dims=(8,), mutate=padded_array)
        expected = copy.deepcopy(engine.memory.read('Packet1[0]'))
        engine.step()
        self.assertEqual(engine.memory.read('Packet1'), [expected] * 3)
        self.assertEqual(engine.memory.read('Dst'), [10, None, None, None, 99, 99, 99, 99])

    def test_grouped_radix_lengths_count_destination_elements_and_clip(self):
        for instruction, length in (('COP', '16#0000 0002'), ('CPS', '2#0000 0010')):
            with self.subTest(instruction=instruction):
                engine = self.checked([f'XIC(StartPB){instruction}(Src[0],Dst[1],{length});'],
                                      source_type='DINT', dest_type='INT', source=[0x00020001, 0x00040003, 0],
                                      dest=[41, 42, 43])
                engine.step()
                self.assertEqual(engine.memory.read('Dst'), [41, 42, 43])
                engine.memory.write('StartPB', True)
                engine.step()
                self.assertEqual(engine.memory.read('Dst'), [41, 1, 2])
        for length in ('16#ffff ffff', '16#0001 86a1', '16#1_0000_0000', '16#2U'):
            with self.subTest(length=length):
                self.assertTrue(self.engine([f'AFI()COP(Src[0],Dst[0],{length});']).blockers)

    def test_st_for_guards_every_copied_element_and_dynamic_extent(self):
        for text in ('FOR SpeedCommand:=0 TO Dst[1] DO COP(Src[0],Dst[0],2); END_FOR;',
                     'FOR SpeedCommand:=0 TO Dst[1] DO COP(Src[0],Dst[0],8#0000 0002); END_FOR;',
                     'FOR SpeedCommand:=0 TO Dst[2] DO COP(Src[0],Dst[0],Length); END_FOR;',
                     'FOR SpeedCommand:=0 TO Dst[1] DO COP(Src[0],Dst[Index],1); END_FOR;'):
            self.assertTrue(self.engine([text],dest_type='DINT',st=True).blockers)
        e=self.checked(['FOR SpeedCommand:=0 TO Dst[2] DO COP(Src[0],Dst[0],16#0000 0001); END_FOR;'],dest_type='DINT',st=True);e.step()

    def test_st_for_copy_covers_other_parent_records_for_an_indirect_destination(self):
        def fixture(root):
            narrow_record(root)
            tags = root.find('./Controller/Tags')
            tag(tags, 'CopySelector', 'DINT', 1)
            E.SubElement(tags, 'Tag', Name='WordView', TagType='Alias',
                         AliasFor='Packet.Cells[CopySelector].Words[0]')

        for op in ('COP', 'CPS'):
            with self.subTest(op=op):
                text = f'FOR SpeedCommand:=0 TO Packet.Cells[1].Words[0] DO {op}(Src[0],WordView,1); END_FOR;'
                engine = self.engine([text], mutate=fixture, st=True)
                self.assertIn('FOR body cannot modify tags used by its bounds/step', str(engine.blockers))

                text = (f'FOR SpeedCommand:=0 TO Packet.Cells[1].Words[0] DO '
                        f'{op}(Src[0],Packet.Cells[0].Words[0],1); END_FOR;')
                engine = self.checked([text], source=[123, 7, 8], mutate=fixture, st=True)
                engine.memory.write('Packet.Cells[1].Words[0]', 0)
                engine.step()
                self.assertEqual(engine.memory.read('Packet.Cells[0].Words[0]'), 123)
                self.assertEqual(engine.memory.read('Packet.Cells[1].Words[0]'), 0)

    def test_st_for_copy_bounds_fixed_destination_when_source_index_changes(self):
        def fixture(root):
            tag(root.find('./Controller/Tags'), 'CopySelector', 'DINT', 2)

        for op in ('COP', 'CPS'):
            with self.subTest(op=op):
                text = f'FOR SpeedCommand:=0 TO Dst[2] DO {op}(Src[CopySelector],Dst[0],2); END_FOR;'
                engine = self.checked([text], source=[11, 22, 33], dest_type='DINT',
                                      dest=[0, 0, 1], mutate=fixture, st=True)
                engine.step()
                self.assertEqual(engine.memory.read('Dst'), [33, 0, 1])
                engine.memory.write('CopySelector', 0)
                engine.step()
                self.assertEqual(engine.memory.read('Dst'), [11, 22, 1])

                engine = self.engine([text.replace('TO Dst[2]', 'TO Dst[1]')],
                                     dest_type='DINT', mutate=fixture, st=True)
                self.assertIn('FOR body cannot modify tags used by its bounds/step', str(engine.blockers))

    def test_st_for_copy_bounds_varying_length_by_fixed_source_extent(self):
        for op in ('COP', 'CPS'):
            with self.subTest(op=op):
                text = f'FOR SpeedCommand:=0 TO Dst[2] DO {op}(Src[2],Dst[0],Length); END_FOR;'
                engine = self.checked([text], source=[11, 22, 33], dest_type='DINT',
                                      dest=[0, 0, 1], st=True)
                engine.step()
                self.assertEqual(engine.memory.read('Dst'), [33, 0, 1])
                engine = self.engine([text.replace('TO Dst[2]', 'TO Dst[0]')], dest_type='DINT', st=True)
                self.assertIn('FOR body cannot modify tags used by its bounds/step', str(engine.blockers))

    def test_st_for_zero_length_copy_with_live_destination_has_no_write_effect(self):
        text = 'FOR SpeedCommand:=0 TO Dst[0] DO COP(Src[0],Dst[SpeedCommand],0); END_FOR;'
        engine = self.checked([text], dest_type='DINT', dest=[1, 22, 33], st=True)
        engine.step()
        self.assertEqual(engine.memory.read('Dst'), [1, 22, 33])

    def test_st_copy_with_live_source_and_count_preserves_fixed_destination_prefix(self):
        def fixture(root):
            tag(root.find('./Controller/Tags'), 'CopySelector', 'DINT', 2)

        for op in ('COP', 'CPS'):
            with self.subTest(op=op):
                text = f'FOR SpeedCommand:=0 TO Dst[0] DO {op}(Src[CopySelector],Dst[1],Length); END_FOR;'
                engine = self.checked([text], source=[11, 22, 33], dest_type='DINT',
                                      dest=[1, 0, 0], mutate=fixture, st=True)
                engine.step()
                self.assertEqual(engine.memory.read('Dst'), [1, 33, 0])
                engine.memory.write('CopySelector', 0)
                engine.step()
                self.assertEqual(engine.memory.read('Dst'), [1, 11, 22])
                blocked = self.engine([text.replace('TO Dst[0]', 'TO Dst[2]')],
                                      dest_type='DINT', mutate=fixture, st=True)
                self.assertIn('FOR body cannot modify tags used by its bounds/step', str(blocked.blockers))

    def test_st_for_checks_indirect_copy_transfer_cap_when_reached(self):
        def fixture(root):
            tag(root.find('./Controller/Tags'), 'CopySelector', 'DINT', 1)

        for op in ('COP', 'CPS'):
            with self.subTest(op=op):
                text = (f'FOR SpeedCommand:=0 TO 0 DO {op}(Src[CopySelector],Dst[0],8193); END_FOR;')
                engine = self.checked([text], source=[77] * 8193, source_dims=(8193,),
                                      dest_type='DINT', dest=[0] * 8193, dest_dims=(8193,),
                                      mutate=fixture, st=True)
                engine.step()
                self.assertEqual(engine.memory.read('Dst[8191]'), 77)
                self.assertEqual(engine.memory.read('Dst[8192]'), 0)
                engine.memory.write('CopySelector', 0)
                before = copy.deepcopy(engine.memory.values)
                with self.assertRaisesRegex(ModelError, 'Numeric-copy transfer exceeds 32768 bytes'):
                    engine.step()
                self.assertEqual(engine.memory.values, before)
                self.assertEqual(engine.scan_count, 1)

    def test_st_for_guard_includes_partially_modified_destination_element(self):
        e=self.engine(['FOR SpeedCommand:=0 TO Dst[1] DO COP(Src[0],Dst[0],20); END_FOR;'],source_type='SINT',source=[1,2,3,4,5],source_dims=(5,),dest_type='DINT',st=True)
        self.assertTrue(any('bounds/step' in b for b in e.blockers))

    def test_st_for_copy_guards_fixed_typed_windows(self):
        for mnemonic in ('COP', 'CPS'):
            with self.subTest(mnemonic=mnemonic):
                copy = f'{mnemonic}(Src[0U],Dst[16#1U],1);'
                engine = self.checked(
                    [f'FOR SpeedCommand:=0 TO Dst[0] DO {copy} END_FOR;'],
                    dest_type='DINT', st=True,
                )
                engine.step()
                self.assertEqual(engine.memory.read('Dst[1]'), engine.memory.read('Src[0]'))
                engine = self.engine(
                    [f'FOR SpeedCommand:=0 TO Dst[1L] DO {copy} END_FOR;'],
                    dest_type='DINT', st=True,
                )
                self.assertIn('FOR body cannot modify tags used by its bounds/step', str(engine.blockers))

    def test_late_fault_restores_tags_time_and_scheduler_after_raw_copy(self):
        e=self.checked(['COP(Src[0],Dst[0],3);','CPT(SpeedCommand,1/SpeedSetpoint);']);e.memory.write('SpeedSetpoint',0)
        before=copy.deepcopy((e.memory.values,e.time_ms,e.scan_count,e.scheduler_description()))
        with self.assertRaisesRegex(ModelError,'zero'):e.step()
        self.assertEqual((e.memory.values,e.time_ms,e.scan_count,e.scheduler_description()),before)
        e.memory.write('SpeedSetpoint',1);e.step();self.assertEqual(e.memory.read('Dst'),[1,2,-2.5])

    def test_event_reads_copied_values_and_fault_rolls_back_both_tasks(self):
        def event(root):
            p=E.SubElement(root.find('./Controller/Programs'),'Program',Name='CopyEvent',MainRoutineName='MainRoutine',Class='Standard',Disabled='false');E.SubElement(p,'Tags')
            routine=E.SubElement(E.SubElement(p,'Routines'),'Routine',Name='MainRoutine',Type='ST');logic(routine,['CPS(Dst[0],Src[0],3); SpeedCommand:=1/SpeedSetpoint;'])
            t=E.SubElement(root.find('./Controller/Tasks'),'Task',Name='CopyEventTask',Type='EVENT',Priority='1',Watchdog='500',Class='Standard',InhibitTask='false');E.SubElement(t,'EventInfo',EventTrigger='EVENT Instruction Only',EnableTimeout='false');E.SubElement(E.SubElement(t,'ScheduledPrograms'),'ScheduledProgram',Name='CopyEvent')
        e=self.checked(['COP(Src[0],Dst[0],3); EVENT(CopyEventTask);'],mutate=event,st=True);e.memory.write('SpeedSetpoint',0)
        before=copy.deepcopy((e.memory.values,e.time_ms,e.scheduler_description()))
        with self.assertRaisesRegex(ModelError,'zero'):e.step()
        self.assertEqual((e.memory.values,e.time_ms,e.scheduler_description()),before)
        e.memory.write('SpeedSetpoint',1);e.step();self.assertEqual(e.memory.read('Dst'),[1,2,-2.5])

    def test_detached_routine_replacement_does_not_execute_or_lose_copied_values(self):
        from logixlab.routine_edits import prepare
        from logixlab.routine_source import decode
        from test_routine_source import container,xml_source
        e=self.checked();e.step();before=copy.deepcopy(e.memory.values)
        neutral=['CPS(Src[0],Dst[0],3);','NOP();'];xml=xml_source();content=xml.find('RLLContent')
        for child in list(content):content.remove(child)
        for i,text in enumerate(neutral):E.SubElement(E.SubElement(content,'Rung',Type='N',RegionId=str(i+1)),'TextIOI').text=text
        candidate,_=prepare(e,decode(container(E.tostring(xml,encoding='utf-8'))),tuple(neutral),'MainProgram',0)
        self.assertEqual(e.memory.values,before);self.assertEqual(candidate.memory.values,before)
        candidate.memory.write('Src[0]',1077936128);candidate.step();self.assertEqual(candidate.memory.read('Dst'),[3,2,-2.5])


if __name__=='__main__':unittest.main()
