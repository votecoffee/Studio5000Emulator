"""Exact v35 time/date storage, matching ladder operands and rollback."""
import copy
import unittest
from pathlib import Path
from xml.etree import ElementTree as E

from logixlab import time_values
from logixlab.model import ModelError, Project
from logixlab.runtime import Engine
import test_bit_transfer as fixtures


class TimeValueTests(unittest.TestCase):
    setUp = fixtures.BitTransferTests.setUp

    def engine(self, rungs, *, dtype='LTIME', values=('LT#1s_1ns', 0, 0), mutate=None):
        return fixtures.BitTransferTests.engine(self, rungs, types=(dtype,) * 3, values=values, mutate=mutate)

    def checked(self, rungs, **options):
        engine = self.engine(rungs, **options)
        self.assertEqual(engine.blockers, [])
        return engine

    def test_matching_moves_and_clear_on_all_five_declared_types(self):
        for dtype, raw, expected in (
            ('TIME32', 'T32#-1ms_2us', -1002),
            ('TIME', 'T#31d_12h_59m_59s_999ms_999us', 2725199999999),
            ('LTIME', 'LT#31d_12h_59m_59s_999ms_999us_999ns', 2725199999999999),
            ('DT', 'DT#2020-03-05-08:11:44.345_678(UTC+08:00)', 1583367104345678),
            ('LDT', 'LDT#2020-10-25-11:05:20.123_456_789', 1603623920123456789),
        ):
            with self.subTest(dtype=dtype):
                e = self.checked(['MOV(Source,Dest);', 'MOV('+raw+',Mask);',
                                  'EQU(Dest,Mask)OTE(RunLatch);', 'CLR(Mask);'],
                                 dtype=dtype, values=(raw, 0, 0))
                e.step()
                self.assertEqual(e.memory.read('Source', allow_time=True), expected)
                self.assertEqual(e.memory.read('Dest', allow_time=True), expected)
                self.assertTrue(e.memory.read('RunLatch'))
                self.assertEqual(e.memory.read('Mask', allow_time=True), 0)
                dest = next(row for row in e.memory.leaves() if row['name'] == 'Dest')
                self.assertEqual((dest['value'], dest['kind'], dest['type']),
                                 (str(expected), 'integer_text', dtype))

    def test_exact_timestamp_ordering_across_adjacent_nanoseconds(self):
        for op, expected in (('EQU', False), ('NEQ', True), ('LES', True), ('LEQ', True),
                             ('GRT', False), ('GEQ', False)):
            with self.subTest(op=op):
                e = self.checked([f'{op}(Source,LDT#2026-11-05-00:00:00.000_000_002)OTE(RunLatch);'],
                                 dtype='LDT', values=('LDT#2026-11-05-00:00:00.000_000_001', 0, 0))
                e.step()
                self.assertEqual(e.memory.read('RunLatch'), expected)

    def test_ladder_relations_compare_legacy_lint_ticks_as_ldt(self):
        microseconds = 1767225600000001
        nanoseconds = microseconds * 1000
        for op, equal, greater in (('EQU', True, False), ('NEQ', False, True),
                                   ('LES', False, False), ('LEQ', True, False),
                                   ('GRT', False, True), ('GEQ', True, True)):
            with self.subTest(op=op):
                e = fixtures.BitTransferTests.engine(
                    self, [f'{op}(Mask,Source)OTE(RunLatch);'],
                    types=('DT', 'LINT', 'DINT'), values=(microseconds, nanoseconds, 0))
                self.assertEqual(e.blockers, [])
                e.step()
                self.assertEqual(e.memory.read('RunLatch'), equal)
                e.memory.write('Mask', nanoseconds + 1)
                e.step()
                self.assertEqual(e.memory.read('RunLatch'), greater)

        e = fixtures.BitTransferTests.engine(
            self, ['LES(LDT#2026-01-01-00:00:00.000_001_000,Mask)OTE(RunLatch);'],
            types=('DINT', 'LINT', 'DINT'), values=(0, nanoseconds + 1, 0))
        self.assertEqual(e.blockers, [])
        e.step()
        self.assertTrue(e.memory.read('RunLatch'))

    def test_legacy_lint_comparison_defers_index_range_and_omission_checks(self):
        def legacy_array(root):
            tags = root.find('./Controller/Tags')
            tag = E.SubElement(tags, 'Tag', Name='Legacy', DataType='LINT', TagType='Base', Dimensions='4')
            array = E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'),
                                 'Array', DataType='LINT', Dimensions='4')
            E.SubElement(array, 'Element', Index='[0]', Value='-1')
            E.SubElement(array, 'Element', Index='[1]', Value=str(time_values.BOUNDS['LDT'][1] + 1))
            E.SubElement(array, 'Element', Index='[3]', Value='1001')
            E.SubElement(tags, 'Tag', Name='SelectedLegacy', TagType='Alias',
                         AliasFor='Legacy[SpeedSetpoint]')
            tag = E.SubElement(tags, 'Tag', Name='Stamps', DataType='DT', TagType='Base', Dimensions='2')
            array = E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'),
                                 'Array', DataType='DT', Dimensions='2')
            E.SubElement(array, 'Element', Index='[1]', Value='1')

        e = self.checked([
            'CPT(SpeedCommand,100/DisplayedPartCount);',
            'XIC(StartPB)NEQ(Stamps[0],SelectedLegacy)OTE(RunLatch);',
        ], dtype='DT', values=(0, 0, 0), mutate=legacy_array)
        memory = e.memory
        memory.write('DisplayedPartCount', 2)
        memory.write('SpeedSetpoint', 99)
        e.step()
        memory.write('StartPB', True)
        memory.write('DisplayedPartCount', 4)
        for index, reason in ((99, 'outside bounds'), (0, 'LDT requires exact ticks'),
                              (1, 'LDT requires exact ticks'), (2, 'Unknown')):
            with self.subTest(index=index):
                memory.write('SpeedSetpoint', index)
                before = copy.deepcopy((memory.values, e.scan_count, e.time_ms))
                with self.assertRaisesRegex(ModelError, reason):
                    e.step()
                self.assertEqual((memory.values, e.scan_count, e.time_ms), before)
        memory.write('SpeedSetpoint', 3)
        e.step()
        self.assertTrue(memory.read('RunLatch'))
        self.assertEqual(memory.read('SpeedCommand'), 25)

    def test_legacy_timestamp_profile_requires_a_date_and_a_scalar_lint_tag(self):
        for expression, types in (
            ('EQU(Source,Mask)', ('TIME', 'LINT', 'DINT')),
            ('EQU(Source,Mask)', ('DT', 'DINT', 'DINT')),
            ('EQU(Source,Mask)', ('DT', 'ULINT', 'DINT')),
            ('EQU(Source,1L)', ('DT', 'LINT', 'DINT')),
        ):
            with self.subTest(expression=expression, types=types):
                e = fixtures.BitTransferTests.engine(
                    self, [f'AFI(){expression}OTE(RunLatch);'], types=types, values=(0, 0, 0))
                self.assertTrue(e.blockers)

        e = self.checked(['LES(Source,Mask)OTE(RunLatch);'], dtype='LINT', values=(-2, -1, 0))
        e.step()
        self.assertTrue(e.memory.read('RunLatch'))

    def test_bounds_precision_calendar_and_literal_formats(self):
        for text, value in (
            ('T32#-35m_47s_483ms_647us', -2147483647),
            ('LT#-1d_1ns', -86400000000001),
            ('DT#1970-01-01-05:30:00(UTC+05:30)', 0),
            ('LDT#1969-12-31-19:00:00(UTC-05:00)', 0),
            ('LDT#2250-12-31-23:59:59.999_999_999', 8867491199999999999),
        ):
            self.assertEqual(time_values.literal(text)[1], value)
        for text in (
            'T32#-35m_47s_483ms_648us', 'T#32d', 'LT#32d',
            'T#1ns', 'LT#1s_1s', 'T#1us_1s', 'T#1.5s',
            'DT#1969-12-31-23:59:59.999999', 'LDT#2251-01-01-00:00:00',
            'DT#2026-02-29-00:00:00', 'DT#2026-11-05-00:00:00.0000001',
            'LDT#2026-11-05-00:00:00(UTC+24:00)',
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                time_values.literal(text)
        for value in (True, 1.0, 2147483648, 'LT#1ns'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                time_values.coerce(value, 'TIME32')

    def test_scope_and_invalid_operands_are_structural_blockers_even_while_false(self):
        for text in ('MOV(DT#1970-01-01-00:00:00,Dest);', 'MOV(1,Dest);', 'MOV(Source,SpeedCommand);',
                     'MOV(Source.0,Dest);', 'EQU(Source,DT#1970-01-01-00:00:00)OTE(RunLatch);',
                     'LIM(Source,Source,Source)OTE(RunLatch);', 'MUL(Source,Source,Dest);',
                     'CPT(Dest,Source*Source);', 'EQU(Source,LT#32d)OTE(RunLatch);',
                     'COP(Source,Dest,1);', 'CPS(Source,Dest,1);'):
            with self.subTest(text=text):
                self.assertTrue(self.engine(['AFI()'+text]).blockers)
        def older(root):
            root.find('Controller').set('ProcessorType', '1756-L75')
        self.assertTrue(self.engine(['MOV(Source,Dest);'], mutate=older).blockers)
        def constant(root):
            root.find('.//Tag[@Name="Dest"]').set('Constant', 'true')
        self.assertTrue(self.engine(['AFI()CLR(Dest);'], mutate=constant).blockers)
        def structured(root):
            routine = root.find('.//Routine')
            routine.set('Type', 'ST')
            routine.remove(routine.find('RLLContent'))
            E.SubElement(E.SubElement(routine, 'STContent'), 'Line', Number='0').text = 'Dest := Source * Source;'
        self.assertTrue(self.engine([], mutate=structured).blockers)

    @staticmethod
    def array_tags(root):
        tags = root.find('./Controller/Tags')
        dtype = E.SubElement(root.find('./Controller/DataTypes'), 'DataType', Name='TimePacket', Family='NoFamily')
        members = E.SubElement(dtype, 'Members')
        E.SubElement(members, 'Member', Name='Ticks', DataType='LTIME', Dimension='3')
        tag = E.SubElement(tags, 'Tag', Name='Packet', DataType='TimePacket', TagType='Base')
        struct = E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'Structure', DataType='TimePacket')
        arr = E.SubElement(struct, 'ArrayMember', Name='Ticks', DataType='LTIME', Dimensions='3')
        E.SubElement(arr, 'Element', Index='[2]', Value='LT#9ns')
        E.SubElement(tags, 'Tag', Name='FirstTick', DataType='LTIME', TagType='Alias', AliasFor='Packet.Ticks[0]')

    def test_lazy_alias_and_selected_unknown_writes_and_whole_scan_rollback(self):
        e = self.checked([
            'XIC(StartPB)MOV(Source,Packet.Ticks[SpeedSetpoint]);',
            'XIC(StartPB)CLR(Packet.Ticks[1]);',
            'XIC(StartPB)EQU(FirstTick,LT#1s_1ns)OTE(RunLatch);',
            'CPT(DisplayedPartCount,1/SpeedCommand);',
        ], mutate=self.array_tags)
        e.memory.write('SpeedSetpoint', 99)
        e.memory.write('SpeedCommand', 1)
        e.step()
        self.assertEqual(e.memory.read('Packet')['Ticks'], [None, None, 9])
        e.memory.write('StartPB', True)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):
            e.step()
        e.memory.write('SpeedSetpoint', 0)
        e.memory.write('SpeedCommand', 0)
        before = copy.deepcopy((e.memory.values, e.scan_count, e.time_ms, e.scheduler_description()))
        with self.assertRaisesRegex(ModelError, 'zero'):
            e.step()
        self.assertEqual((e.memory.values, e.scan_count, e.time_ms, e.scheduler_description()), before)
        e.memory.write('SpeedCommand', 1)
        e.step()
        self.assertEqual(e.memory.read('Packet')['Ticks'], [1000000001, 0, 9])
        self.assertTrue(e.memory.read('RunLatch'))

    def test_lossless_moves_scale_each_family_and_bridge_raw_lint_ticks(self):
        for source, dest, literal, expected in (
            ('TIME32', 'TIME', 'T32#-1ms_2us', -1002),
            ('TIME', 'LTIME', 'T#-1ms_2us', -1002000),
            ('LTIME', 'TIME32', 'LT#-1ms_2us_0ns', -1002),
            ('DT', 'LDT', 'DT#2026-01-01-00:00:00.000_001', 1767225600000001000),
            ('LDT', 'DT', 'LDT#2026-01-01-00:00:00.000_001_000', 1767225600000001),
            ('LDT', 'LINT', 'LDT#2026-01-01-00:00:00.000_000_001', 1767225600000000001),
            ('LINT', 'LDT', '1767225600000000001', 1767225600000000001),
        ):
            with self.subTest(source=source, dest=dest):
                e = fixtures.BitTransferTests.engine(
                    self, ['MOV(Source,Dest);'], types=(source, 'DINT', dest), values=(literal, 0, 0))
                self.assertEqual(e.blockers, [])
                e.step()
                self.assertEqual(e.memory.read('Dest', allow_time=True), expected)
        e = self.checked(['MOV(T#1ms_2us,Dest);'])
        e.step()
        self.assertEqual(e.memory.read('Dest', allow_time=True), 1002000)

    def test_mixed_temporal_comparisons_preserve_submicrosecond_order(self):
        for dtype, raw, op, other in (
            ('LTIME', 'LT#-1us_1ns', 'LES', 'T#-1us'),
            ('TIME32', 'T32#1ms_2us', 'EQU', 'T#1ms_2us'),
            ('DT', 'DT#2026-01-01-00:00:00.000_001', 'GRT', 'LDT#2026-01-01-00:00:00.000_000_999'),
            ('LDT', 'LDT#1970-01-01-05:30:00(UTC+05:30)', 'EQU', 'DT#1970-01-01-00:00:00'),
        ):
            with self.subTest(dtype=dtype, op=op, other=other):
                e = self.checked([f'{op}(Source,{other})OTE(RunLatch);'], dtype=dtype, values=(raw, 0, 0))
                e.step()
                self.assertTrue(e.memory.read('RunLatch'))

    def test_same_omitted_temporal_cell_compares_through_alias_and_live_index(self):
        for op, expected in (('EQU', True), ('NEQ', False), ('LES', False),
                             ('LEQ', True), ('GRT', False), ('GEQ', True)):
            with self.subTest(instruction=op):
                e = self.checked([
                    f'XIC(StartPB){op}(FirstTick,Packet.Ticks[SpeedSetpoint])OTE(RunLatch);',
                    'CPT(SpeedCommand,100/DisplayedPartCount);',
                ], mutate=self.array_tags)
                m = e.memory
                m.write('DisplayedPartCount', 1)
                m.write('SpeedSetpoint', 99)
                e.step()
                self.assertFalse(m.read('RunLatch'))
                m.write('StartPB', True)
                before = copy.deepcopy((m.values, e.scan_count, e.time_ms))
                with self.assertRaisesRegex(ModelError, 'outside bounds'):
                    e.step()
                self.assertEqual((m.values, e.scan_count, e.time_ms), before)

                m.write('SpeedSetpoint', 1)
                before = copy.deepcopy(m.values)
                with self.assertRaisesRegex(ModelError, 'Unknown'):
                    e.step()
                self.assertEqual(m.values, before)

                m.write('SpeedSetpoint', 0)
                m.write('DisplayedPartCount', 0)
                before = copy.deepcopy((m.values, e.scan_count, e.time_ms))
                with self.assertRaisesRegex(ModelError, 'zero'):
                    e.step()
                self.assertEqual((m.values, e.scan_count, e.time_ms), before)
                m.write('DisplayedPartCount', 1)
                e.step()
                self.assertIs(m.read('RunLatch'), expected)
                self.assertEqual(m.read('Packet')['Ticks'], [None, None, 9])

    def test_omitted_time_bounds_and_precision_can_determine_comparisons(self):
        for dtype, instruction, expected in (
            ('TIME32', 'LES(Source,LT#1h)', True),
            ('TIME32', 'GEQ(Source,LT#1h)', False),
            ('TIME32', 'LES(LT#-1h,Source)', True),
            ('TIME32', 'NEQ(Source,LT#1h)', True),
            ('TIME', 'EQU(Source,LT#-1ns)', False),
            ('DT', 'NEQ(LDT#1970-01-01-00:00:00.000_000_001,Source)', True),
            ('LDT', 'GEQ(Source,DT#1970-01-01-00:00:00)', True),
        ):
            with self.subTest(dtype=dtype, instruction=instruction):
                e = self.checked([instruction + 'OTE(RunLatch);'], dtype=dtype, values=(0, 0, 0))
                e.memory.values['source'] = None
                e.step()
                self.assertIs(e.memory.read('RunLatch'), expected)
                self.assertIsNone(e.memory.values['source'])

    def test_omitted_temporal_comparison_faults_when_different_values_can_change_result(self):
        for dtype, instruction, known, expected in (
            ('TIME32', 'GRT(T32#35m_47s_483ms_647us,Source)', 2147483647, False),
            ('TIME', 'EQU(Source,LT#-1us)', -1, True),
            ('LDT', 'EQU(Source,LDT#1970-01-01-00:00:00.000_000_001)', 1, True),
        ):
            with self.subTest(dtype=dtype, instruction=instruction):
                e = self.checked([instruction + 'OTE(RunLatch);'], dtype=dtype, values=(0, 0, 0))
                m = e.memory
                m.values['source'] = None
                before = copy.deepcopy((m.values, e.scan_count, e.time_ms))
                with self.assertRaisesRegex(ModelError, 'Unknown.*Source'):
                    e.step()
                self.assertEqual((m.values, e.scan_count, e.time_ms), before)
                m.write('Source', known)
                e.step()
                self.assertIs(m.read('RunLatch'), expected)

    def test_omitted_temporal_moves_propagate_through_total_conversions(self):
        pairs = [(dtype, dtype) for dtype in ('TIME32', 'TIME', 'LTIME', 'DT', 'LDT')]
        pairs += [('TIME32', 'TIME'), ('TIME32', 'LTIME'), ('TIME', 'LTIME'), ('DT', 'LDT'),
                  ('DT', 'LINT'), ('LDT', 'LINT')]
        for source, dest in pairs:
            with self.subTest(source=source, dest=dest):
                e = fixtures.BitTransferTests.engine(
                    self, ['MOV(Source,Dest)OTE(RunLatch);'],
                    types=(source, 'DINT', dest), values=(0, 0, 99))
                self.assertEqual(e.blockers, [])
                m = e.memory
                m.values['source'] = None
                e.step()
                self.assertIsNone(m.values['dest'])
                self.assertTrue(m.read('RunLatch'))

    def test_omitted_temporal_moves_retain_fractional_and_range_checks(self):
        for source, dest, value, expected in (
            ('TIME', 'TIME32', 1000, 1000),
            ('LTIME', 'TIME32', 1000, 1),
            ('LTIME', 'TIME', 1000, 1),
            ('LDT', 'DT', 1000, 1),
            ('LINT', 'DT', 1000, 1000),
            ('LINT', 'LDT', 1000, 1000),
        ):
            with self.subTest(source=source, dest=dest):
                e = fixtures.BitTransferTests.engine(
                    self, ['MOV(Source,Dest);'], types=(source, 'DINT', dest), values=(0, 0, 99))
                self.assertEqual(e.blockers, [])
                m = e.memory
                m.values['source'] = None
                before = copy.deepcopy((m.values, e.scan_count, e.time_ms))
                with self.assertRaisesRegex(ModelError, 'Unknown.*Source'):
                    e.step()
                self.assertEqual((m.values, e.scan_count, e.time_ms), before)
                m.write('Source', value)
                e.step()
                self.assertEqual(m.read('Dest', allow_time=True), expected)

    def test_omitted_temporal_move_checks_selected_index_and_late_rollback(self):
        e = self.checked([
            'XIC(StartPB)MOV(Packet.Ticks[SpeedSetpoint],Dest)OTE(RunLatch);',
            'CPT(DisplayedPartCount,100/SpeedCommand);',
        ], values=(0, 0, 99), mutate=self.array_tags)
        m = e.memory
        m.write('SpeedCommand', 1)
        m.write('SpeedSetpoint', 99)
        e.step()
        self.assertEqual(m.read('Dest', allow_time=True), 99)
        self.assertFalse(m.read('RunLatch'))
        m.write('StartPB', True)
        before = copy.deepcopy((m.values, e.scan_count, e.time_ms))
        with self.assertRaisesRegex(ModelError, 'outside bounds'):
            e.step()
        self.assertEqual((m.values, e.scan_count, e.time_ms), before)

        m.values['speedsetpoint'] = None
        with self.assertRaisesRegex(ModelError, 'Unknown.*SpeedSetpoint'):
            e.step()
        self.assertEqual(m.read('Dest', allow_time=True), 99)

        m.write('SpeedSetpoint', 0)
        m.write('SpeedCommand', 0)
        before = copy.deepcopy((m.values, e.scan_count, e.time_ms))
        with self.assertRaisesRegex(ModelError, 'zero'):
            e.step()
        self.assertEqual((m.values, e.scan_count, e.time_ms), before)
        m.write('SpeedCommand', 1)
        e.step()
        self.assertIsNone(m.values['dest'])
        self.assertTrue(m.read('RunLatch'))
        m.write('SpeedSetpoint', 2)
        e.step()
        self.assertEqual(m.read('Dest', allow_time=True), 9)
        self.assertEqual(m.read('Packet')['Ticks'], [None, None, 9])

    def test_lossy_moves_and_out_of_range_bridges_roll_back_only_when_reached(self):
        for source, dest, raw, reason in (
            ('LTIME', 'TIME', 'LT#-1ns', 'fractional ticks'),
            ('LDT', 'DT', 'LDT#1970-01-01-00:00:00.000_000_001', 'fractional ticks'),
            ('TIME', 'TIME32', 'T#1h', 'exact ticks in range'),
            ('LINT', 'LDT', '-1', 'exact ticks in range'),
        ):
            with self.subTest(source=source, dest=dest):
                e = fixtures.BitTransferTests.engine(
                    self, ['MOV(55,SpeedCommand);', 'XIC(StartPB)MOV(Source,Dest);'],
                    types=(source, 'DINT', dest), values=(raw, 0, 0))
                self.assertEqual(e.blockers, [])
                e.step()
                e.memory.write('StartPB', True)
                e.memory.write('SpeedCommand', 7)
                before = copy.deepcopy((e.memory.values, e.scan_count, e.time_ms, e.scheduler_description()))
                with self.assertRaisesRegex(ModelError, reason):
                    e.step()
                self.assertEqual((e.memory.values, e.scan_count, e.time_ms, e.scheduler_description()), before)
                e.memory.write('Source', 1000)
                e.step()
                self.assertEqual(e.memory.read('Dest', allow_time=True), 1 if source in ('LTIME', 'LDT') else 1000)

    def test_ladder_serialization_supplies_only_valid_exact_temporal_literals(self):
        from logixlab.model import parse_rung
        from logixlab.server import serialize_nodes

        timestamp = 'LDT#2026-01-01-00:00:00.000_000_001'
        rung = f'[MOV({timestamp},A),MOV(T#1ns,B),MOV(T#-1ms_1us,C),MOV(16#FF,D)];'
        branch = serialize_nodes(parse_rung(rung))[0]['branch']
        self.assertEqual(branch[0][0]['literal_values'],
                         {timestamp: {'type': 'LDT literal', 'value': '1767225600000000001'}})
        self.assertNotIn('literal_values', branch[1][0])
        self.assertEqual(branch[2][0]['literal_values'],
                         {'T#-1ms_1us': {'type': 'TIME literal', 'value': '-1001'}})
        self.assertNotIn('literal_values', branch[3][0])

    def test_add_sub_preserve_mixed_units_order_and_signed_elapsed_time(self):
        for op, left_type, left, right_type, right, dest, expected in (
            ('ADD', 'TIME32', -1501, 'TIME', 1250007, 'TIME', 1248506),
            ('SUB', 'TIME', 1250007, 'TIME32', 2000000, 'TIME', -749993),
            ('ADD', 'DT', 1767225600000001, 'LTIME', 1, 'LDT', 1767225600000001001),
            ('ADD', 'LTIME', 1, 'DT', 1767225600000001, 'LDT', 1767225600000001001),
            ('SUB', 'LDT', 1767225600000001001, 'LTIME', 2, 'LDT', 1767225600000000999),
            ('SUB', 'TIME', 2, 'LDT', 1, 'LDT', 1999),
            ('SUB', 'DT', 1767225600000001, 'LDT', 1767225600000001001, 'LTIME', -1),
        ):
            with self.subTest(op=op, left=left_type, right=right_type, dest=dest):
                e = fixtures.BitTransferTests.engine(
                    self, [f'{op}(Source,Mask,Dest);'],
                    types=(left_type, right_type, dest), values=(left, right, 0))
                self.assertEqual(e.blockers, [])
                e.step()
                self.assertEqual(e.memory.read('Dest', allow_time=True), expected)
        e = self.checked(['ADD(LT#1us_1ns,LT#-1ns,Source);', 'SUB(Source,LT#1us,Source);'])
        e.step()
        self.assertEqual(e.memory.read('Source', allow_time=True), 0)

    def test_ladder_add_sub_accept_legacy_lint_timestamp_sources(self):
        stamp = 1767225600000001000
        for operation, left_type, left, right_type, right, dest, expected in (
            ('ADD', 'LINT', stamp, 'LTIME', 1, 'LDT', stamp + 1),
            ('ADD', 'TIME', 2, 'LINT', stamp, 'DT', stamp // 1000 + 2),
            ('SUB', 'LINT', stamp + 1, 'DT', stamp // 1000, 'LTIME', 1),
            ('SUB', 'LDT', stamp - 1, 'LINT', stamp, 'LTIME', -1),
            ('SUB', 'LINT', stamp + 1000, 'LINT', stamp, 'TIME32', 1),
            ('SUB', 'LINT', stamp + 1001, 'LTIME', 1, 'DT', stamp // 1000 + 1),
        ):
            with self.subTest(operation=operation, left_type=left_type, right_type=right_type, dest=dest):
                e = fixtures.BitTransferTests.engine(
                    self, [f'{operation}(Source,Mask,Dest);'],
                    types=(left_type, right_type, dest), values=(left, right, 0))
                self.assertEqual(e.blockers, [])
                e.step()
                self.assertEqual(e.memory.read('Dest', allow_time=True), expected)

    def test_ladder_legacy_timestamp_arithmetic_rolls_back_and_retries(self):
        stamp = 1767225600000001000

        def inputs(root):
            tags = root.find('./Controller/Tags')
            tag = E.SubElement(tags, 'Tag', Name='Raw', DataType='LINT', TagType='Base', Dimensions='4')
            array = E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'),
                                 'Array', DataType='LINT', Dimensions='4')
            for index, ticks in ((0, -1), (2, stamp), (3, stamp + 999)):
                E.SubElement(array, 'Element', Index=f'[{index}]', Value=str(ticks))
            E.SubElement(tags, 'Tag', Name='SelectedRaw', TagType='Alias',
                         AliasFor='Raw[SpeedSetpoint]')

        e = self.checked([
            'XIC(StartPB)ADD(SelectedRaw,LT#1ns,Dest)OTE(RunLatch);',
            'CPT(SpeedCommand,100/DisplayedPartCount);',
        ], dtype='DT', values=(0, 0, 99), mutate=inputs)
        memory = e.memory
        memory.write('SpeedSetpoint', 99)
        memory.write('DisplayedPartCount', 1)
        e.step()
        self.assertEqual(memory.read('Dest', allow_time=True), 99)
        memory.write('StartPB', True)
        for index, divisor, error in ((99, 1, 'outside bounds'), (0, 1, 'LDT requires exact ticks'),
                                      (1, 1, 'Unknown'), (2, 1, 'fractional ticks'), (3, 0, 'zero')):
            with self.subTest(index=index, divisor=divisor):
                memory.write('SpeedSetpoint', index)
                memory.write('DisplayedPartCount', divisor)
                before = copy.deepcopy((memory.values, e.scan_count, e.time_ms))
                with self.assertRaisesRegex(ModelError, error):
                    e.step()
                self.assertEqual((memory.values, e.scan_count, e.time_ms), before)

        memory.write('DisplayedPartCount', 4)
        e.step()
        self.assertEqual(memory.read('Dest', allow_time=True), stamp // 1000 + 1)
        self.assertTrue(memory.read('RunLatch'))

    def test_ladder_legacy_timestamps_require_calendar_validity_even_when_subtracting_self(self):
        e = fixtures.BitTransferTests.engine(
            self, ['SUB(Source,Source,Dest);'], types=('LINT', 'LINT', 'LTIME'), values=(42, 17, 99))
        self.assertEqual(e.blockers, [])
        for ticks, error in ((None, 'Unknown'), (time_values.BOUNDS['LDT'][1] + 1, 'LDT requires exact ticks')):
            with self.subTest(ticks=ticks):
                e.memory.values['source'] = ticks
                with self.assertRaisesRegex(ModelError, error):
                    e.step()
                self.assertEqual(e.memory.read('Dest', allow_time=True), 99)
        e.memory.write('Source', time_values.BOUNDS['LDT'][1])
        e.step()
        self.assertEqual(e.memory.read('Dest', allow_time=True), 0)

        e = self.checked(['SUB(Source,Mask,Dest);'], dtype='LINT', values=(-10, 7, 0))
        e.step()
        self.assertEqual(e.memory.read('Dest'), -17)
        e = fixtures.BitTransferTests.engine(
            self, ['AFI()ADD(Source,Mask,Dest);'], types=('LINT', 'LINT', 'DT'), values=(0, 0, 0))
        self.assertTrue(any('two timestamps' in problem for problem in e.blockers))

    def test_ladder_add_sub_write_raw_nanoseconds_to_lint(self):
        stamp = 1767225600000001000
        for text, source_type, ticks, dest, expected in (
            ('ADD(Source,LT#1ns,Dest);', 'DT', stamp // 1000, 'Dest', stamp + 1),
            ('ADD(T32#1us,Source,Dest);', 'LINT', stamp, 'Dest', stamp + 1000),
            ('SUB(Source,T#1us,Dest);', 'LDT', stamp, 'Dest', stamp - 1000),
            ('SUB(Source,LT#1ns,Source);', 'LINT', stamp, 'Source', stamp - 1),
            ('ADD(LDT#1970-01-01-00:00:00.000_000_001,LT#1ns,Dest);', 'LINT', 0, 'Dest', 2),
        ):
            with self.subTest(text=text, source_type=source_type):
                e = fixtures.BitTransferTests.engine(
                    self, [text], types=(source_type, 'DINT', 'LINT'), values=(ticks, 0, 0))
                self.assertEqual(e.blockers, [])
                e.step()
                self.assertEqual(e.memory.read(dest), expected)

    def test_ladder_lint_timestamp_destination_requires_a_timestamp_result(self):
        for text, source_type, diagnostic in (
            ('ADD(T#1us,LT#1ns,Dest);', 'DINT', 'duration destination'),
            ('SUB(Source,DT#1970-01-01-00:00:00,Dest);', 'LDT', 'duration destination'),
            ('ADD(Source,DT#1970-01-01-00:00:00,Dest);', 'LINT', 'two timestamps'),
            ('ADD(Source,T#1us,Dest);', 'DINT', 'time/date source operands'),
        ):
            with self.subTest(text=text):
                e = fixtures.BitTransferTests.engine(
                    self, ['AFI()'+text], types=(source_type, 'DINT', 'LINT'), values=(0, 0, 0))
                self.assertTrue(any(diagnostic in problem for problem in e.blockers), e.blockers)

        for text, source_type, raw, expected in (
            ('SUB(Source,1L,Dest);', 'LINT', -5, -6),
            ('ADD(Source,16#0000_0000_0000_0001L,Dest);', 'LINT', -5, -4),
            ('ADD(Source,1.0,Dest);', 'REAL', 2.25, 3),
        ):
            with self.subTest(text=text):
                e = fixtures.BitTransferTests.engine(
                    self, [text], types=(source_type, 'DINT', 'LINT'), values=(raw, 0, 0))
                self.assertEqual(e.blockers, [])
                e.step()
                self.assertEqual(e.memory.read('Dest'), expected)

    def test_ladder_lint_timestamp_write_validates_result_bounds_and_rolls_back(self):
        def selected_destination(root):
            tags = root.find('./Controller/Tags')
            tag = E.SubElement(tags, 'Tag', Name='RawStamps', DataType='LINT', TagType='Base', Dimensions='2')
            array = E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'),
                                 'Array', DataType='LINT', Dimensions='2')
            E.SubElement(array, 'Element', Index='[0]', Value='99')
            E.SubElement(tags, 'Tag', Name='SelectedStamp', TagType='Alias',
                         AliasFor='RawStamps[SpeedSetpoint]')

        max_stamp = time_values.BOUNDS['LDT'][1]
        e = fixtures.BitTransferTests.engine(
            self, ['XIC(StartPB)ADD(Source,Mask,SelectedStamp)OTE(RunLatch);',
                   'CPT(SpeedCommand,100/DisplayedPartCount);'],
            types=('LDT', 'LTIME', 'LINT'), values=(max_stamp, 1, 0), mutate=selected_destination)
        self.assertEqual(e.blockers, [])
        memory = e.memory
        memory.write('SpeedSetpoint', 99)
        memory.write('DisplayedPartCount', 1)
        e.step()
        self.assertEqual(memory.read('RawStamps'), [99, None])

        memory.write('StartPB', True)
        for index, stamp, delta, divisor, error in (
            (99, max_stamp, 1, 1, 'outside bounds'),
            (1, max_stamp, 1, 1, 'LDT requires exact ticks'),
            (1, 0, -1, 1, 'LDT requires exact ticks'),
            (1, max_stamp - 1, 1, 0, 'zero'),
        ):
            with self.subTest(index=index, stamp=stamp, divisor=divisor):
                for tag, value in (('SpeedSetpoint', index), ('Source', stamp), ('Mask', delta),
                                   ('DisplayedPartCount', divisor)):
                    memory.write(tag, value)
                before = copy.deepcopy((memory.values, e.scan_count, e.time_ms))
                with self.assertRaisesRegex(ModelError, error):
                    e.step()
                self.assertEqual((memory.values, e.scan_count, e.time_ms), before)

        memory.write('DisplayedPartCount', 4)
        e.step()
        self.assertEqual(memory.read('RawStamps'), [99, max_stamp])
        self.assertTrue(memory.read('RunLatch'))

    def test_ladder_temporal_subtracts_same_omitted_cell_after_live_index_checks(self):
        e = self.checked([
            'XIC(StartPB)SUB(FirstTick,Packet.Ticks[SpeedSetpoint],Dest)OTE(RunLatch);',
            'CPT(SpeedCommand,100/DisplayedPartCount);',
        ], dtype='TIME32', values=(0, 0, 99), mutate=self.array_tags)
        m = e.memory
        m.write('DisplayedPartCount', 1)
        m.write('SpeedSetpoint', 99)
        e.step()
        self.assertEqual(m.read('Dest', allow_time=True), 99)
        m.write('StartPB', True)
        for index, divisor, diagnostic in ((99, 1, 'outside bounds'), (1, 1, 'Unknown'),
                                            (0, 0, 'zero')):
            with self.subTest(index=index, divisor=divisor):
                m.write('SpeedSetpoint', index)
                m.write('DisplayedPartCount', divisor)
                before = copy.deepcopy((m.values, e.scan_count, e.time_ms))
                with self.assertRaisesRegex(ModelError, diagnostic):
                    e.step()
                self.assertEqual((m.values, e.scan_count, e.time_ms), before)

        m.write('DisplayedPartCount', 1)
        e.step()
        self.assertEqual(m.read('Dest', allow_time=True), 0)
        self.assertTrue(m.read('RunLatch'))
        self.assertEqual(m.read('Packet')['Ticks'], [None, None, 9])
        m.write('Packet.Ticks[0]', 2009)
        m.write('SpeedSetpoint', 2)
        e.step()
        self.assertEqual(m.read('Dest', allow_time=True), 2)

    def test_same_omitted_timestamp_subtracts_to_zero_but_literal_difference_faults(self):
        for dtype in ('DT', 'LDT'):
            with self.subTest(dtype=dtype):
                e = fixtures.BitTransferTests.engine(
                    self, ['SUB(Source,Source,Dest);'], types=(dtype, 'DINT', 'LTIME'),
                    values=(0, 0, 99))
                self.assertEqual(e.blockers, [])
                e.memory.values['source'] = None
                e.step()
                self.assertEqual(e.memory.read('Dest', allow_time=True), 0)
                self.assertIsNone(e.memory.values['source'])

        e = self.checked(['SUB(Source,LT#1ns,Dest);'])
        e.memory.values['source'] = None
        with self.assertRaisesRegex(ModelError, 'Unknown.*Source'):
            e.step()

    def test_temporal_arithmetic_carries_omissions_when_all_ticks_fit(self):
        for text, source_type, dest_type in (
            ('ADD(Source,LT#1ns,Dest);', 'TIME32', 'LTIME'),
            ('SUB(LT#1ns,Source,Dest);', 'TIME32', 'LTIME'),
            ('SUB(Source,T#1us,Dest);', 'TIME32', 'TIME'),
            ('ADD(Source,LT#999ns,Dest);', 'DT', 'LINT'),
            ('SUB(DT#2026-01-01-00:00:00,Source,Dest);', 'TIME32', 'DT'),
            ('ADD(Source,LT#0ns,Dest);', 'LTIME', 'LTIME'),
        ):
            with self.subTest(text=text, source_type=source_type, dest_type=dest_type):
                e = fixtures.BitTransferTests.engine(
                    self, [text], types=(source_type, 'DINT', dest_type), values=(0, 0, 99))
                self.assertEqual(e.blockers, [])
                e.memory.values['source'] = None
                e.step()
                self.assertIsNone(e.memory.values['dest'])

    def test_ladder_temporal_arithmetic_with_two_omissions_checks_combined_bounds(self):
        for operation, left, right, dest, safe in (
            ('ADD', 'TIME32', 'TIME32', 'TIME', True),
            ('SUB', 'TIME32', 'TIME32', 'LTIME', True),
            ('ADD', 'TIME32', 'TIME32', 'TIME32', False),
            ('ADD', 'TIME32', 'TIME', 'LTIME', False),
            ('SUB', 'TIME', 'LTIME', 'TIME', False),
            ('SUB', 'DT', 'DT', 'LTIME', False),
            ('ADD', 'DT', 'TIME32', 'LDT', False),
            ('ADD', 'LINT', 'TIME32', 'LDT', False),
        ):
            with self.subTest(operation=operation, left=left, right=right, dest=dest):
                e = fixtures.BitTransferTests.engine(
                    self, [f'{operation}(Source,Mask,Dest);'], types=(left, right, dest), values=(0, 0, 99))
                self.assertEqual(e.blockers, [])
                e.memory.values['source'] = None
                e.memory.values['mask'] = None
                if safe:
                    e.step()
                    self.assertIsNone(e.memory.values['dest'])
                    continue
                before = copy.deepcopy((e.memory.values, e.scan_count, e.time_ms))
                with self.assertRaisesRegex(ModelError, 'Unknown.*Source'):
                    e.step()
                self.assertEqual((e.memory.values, e.scan_count, e.time_ms), before)

    def test_temporal_arithmetic_cannot_discard_range_precision_or_invalid_lint(self):
        for text, source_type, other_type, other, dest_type, message in (
            ('ADD(Source,LT#1ns,Dest);', 'TIME32', 'DINT', 0, 'TIME', 'Unknown'),
            ('ADD(Source,LT#0ns,Dest);', 'LTIME', 'DINT', 0, 'TIME', 'Unknown'),
            ('ADD(Source,LT#1000ns,Dest);', 'DT', 'DINT', 0, 'LDT', 'Unknown'),
            ('SUB(DT#1970-01-01-00:00:00,Source,Dest);', 'TIME32', 'DINT', 0, 'LDT', 'Unknown'),
            ('ADD(Source,Mask,Dest);', 'TIME32', 'LINT', -1, 'LDT', 'LDT requires exact ticks'),
        ):
            with self.subTest(text=text, source_type=source_type, dest_type=dest_type):
                e = fixtures.BitTransferTests.engine(
                    self, [text], types=(source_type, other_type, dest_type), values=(0, other, 99))
                self.assertEqual(e.blockers, [])
                e.memory.values['source'] = None
                with self.assertRaisesRegex(ModelError, message):
                    e.step()
                self.assertEqual(e.memory.read('Dest', allow_time=True), 99)

    def test_temporal_arithmetic_omission_validates_live_index_and_rolls_back_later_fault(self):
        def input_array(root):
            tags = root.find('./Controller/Tags')
            tag = E.SubElement(tags, 'Tag', Name='Delays', DataType='TIME32', TagType='Base', Dimensions='2')
            data = E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'),
                                'Array', DataType='TIME32', Dimensions='2')
            E.SubElement(data, 'Element', Index='[1]', Value='4')
            E.SubElement(tags, 'Tag', Name='SelectedDelay', TagType='Alias',
                         AliasFor='Delays[SpeedSetpoint]')

        e = self.checked([
            'XIC(StartPB)SUB(LT#1ns,SelectedDelay,Dest)OTE(RunLatch);',
            'CPT(SpeedCommand,100/DisplayedPartCount);',
        ], values=(0, 0, 99), mutate=input_array)
        memory = e.memory
        memory.write('SpeedSetpoint', 99)
        memory.write('DisplayedPartCount', 1)
        e.step()
        memory.write('StartPB', True)
        for index, divisor, reason in ((99, 1, 'outside bounds'), (0, 0, 'zero')):
            with self.subTest(index=index):
                memory.write('SpeedSetpoint', index)
                memory.write('DisplayedPartCount', divisor)
                before = copy.deepcopy((memory.values, e.scan_count, e.time_ms))
                with self.assertRaisesRegex(ModelError, reason):
                    e.step()
                self.assertEqual((memory.values, e.scan_count, e.time_ms), before)
        memory.write('DisplayedPartCount', 4)
        e.step()
        self.assertTrue(memory.read('RunLatch'))
        self.assertIsNone(memory.values['dest'])
        memory.write('SpeedSetpoint', 1)
        e.step()
        self.assertEqual(memory.read('Dest', allow_time=True), -3999)

    def test_time_arithmetic_blocks_bad_families_and_non_temporal_operands(self):
        for text, dest, diagnostic in (
            ('ADD(DT#1970-01-01-00:00:00,LDT#1970-01-01-00:00:00,Dest);', 'LTIME', 'two timestamps'),
            ('SUB(DT#1970-01-01-00:00:00,LDT#1970-01-01-00:00:00,Dest);', 'DT', 'duration destination'),
            ('ADD(T#1us,LT#2ns,Dest);', 'DT', 'duration destination'),
            ('ADD(LDT#1970-01-01-00:00:00,LT#2ns,Dest);', 'LTIME', 'timestamp destination'),
            ('ADD(Source,1L,Dest);', 'LTIME', 'time/date source operands'),
            ('SUB(LT#2ns,1,Dest);', 'LTIME', 'time/date source operands'),
        ):
            with self.subTest(text=text, dest=dest):
                e = fixtures.BitTransferTests.engine(
                    self, ['AFI()'+text], types=('LTIME', 'DINT', dest), values=(0, 0, 0))
                self.assertTrue(any(diagnostic in problem for problem in e.blockers), e.blockers)
        for text in ('ADD(LT#1ns,LT#2ns,SpeedCommand);',
                     'ADD(Source,LT#2ns,Packet.Ticks);', 'ADD(Packet.Ticks,LT#2ns,Dest);'):
            self.assertTrue(self.engine(['AFI()'+text], mutate=self.array_tags).blockers)
        def constant(root):
            root.find('.//Tag[@Name="Dest"]').set('Constant', 'true')
        self.assertTrue(self.engine(['AFI()ADD(Source,LT#2ns,Dest);'], mutate=constant).blockers)

    def test_temporal_precision_range_and_exact_cancellation(self):
        for op, source, raw, right, dest, reason in (
            ('ADD', 'LTIME', -1001, 'LT#0ns', 'TIME', 'fractional ticks'),
            ('ADD', 'TIME32', 2147483647, 'T32#1us', 'TIME32', 'exact ticks in range'),
            ('SUB', 'DT', 0, 'LT#1us', 'LDT', 'exact ticks in range'),
            ('ADD', 'LDT', time_values.BOUNDS['LDT'][1], 'LT#1ns', 'LDT', 'exact ticks in range'),
        ):
            with self.subTest(op=op, source=source, dest=dest, raw=raw):
                e = fixtures.BitTransferTests.engine(
                    self, ['MOV(33,SpeedCommand);', f'XIC(StartPB){op}(Source,{right},Dest);'],
                    types=(source, 'DINT', dest), values=(raw, 0, 0))
                self.assertEqual(e.blockers, [])
                e.step()
                e.memory.write('StartPB', True)
                e.memory.write('SpeedCommand', 7)
                before = copy.deepcopy((e.memory.values, e.scan_count, e.time_ms, e.scheduler_description()))
                with self.assertRaisesRegex(ModelError, reason):
                    e.step()
                self.assertEqual((e.memory.values, e.scan_count, e.time_ms, e.scheduler_description()), before)
        e = fixtures.BitTransferTests.engine(
            self, ['ADD(LT#1us_1ns,LT#-1ns,Dest);', 'SUB(LT#-1us_1ns,LT#-1ns,Source);'],
            types=('TIME', 'DINT', 'TIME'), values=(0, 0, 0))
        self.assertEqual(e.blockers, [])
        e.step()
        self.assertEqual(e.memory.read('Dest', allow_time=True), 1)
        self.assertEqual(e.memory.read('Source', allow_time=True), -1)

    def test_lazy_temporal_sources_and_unknown_destination_retry(self):
        e = self.checked([
            'XIC(StartPB)ADD(Packet.Ticks[SpeedSetpoint],LT#1ns,Packet.Ticks[1]);',
            'CPT(DisplayedPartCount,1/SpeedCommand);',
        ], mutate=self.array_tags)
        e.memory.write('SpeedSetpoint', 99)
        e.memory.write('SpeedCommand', 1)
        e.step()
        self.assertEqual(e.memory.read('Packet')['Ticks'], [None, None, 9])
        e.memory.write('StartPB', True)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):
            e.step()
        e.memory.write('SpeedSetpoint', 0)
        with self.assertRaisesRegex(ModelError, 'Unknown'):
            e.step()
        e.memory.write('SpeedSetpoint', 2)
        e.memory.write('SpeedCommand', 0)
        before = copy.deepcopy((e.memory.values, e.scan_count, e.time_ms, e.scheduler_description()))
        with self.assertRaisesRegex(ModelError, 'zero'):
            e.step()
        self.assertEqual((e.memory.values, e.scan_count, e.time_ms, e.scheduler_description()), before)
        e.memory.write('SpeedCommand', 1)
        e.step()
        self.assertEqual(e.memory.read('Packet')['Ticks'], [None, 10, 9])

    def test_bundled_data_lab_moves_time_types_and_compares_nanoseconds(self):
        p = Path(__file__).resolve().parents[1] / 'samples/DataLab.L5X'
        e = Engine(Project(p))
        self.assertEqual(e.blockers, [])
        e.step()
        self.assertEqual(e.memory.read('LongStamp', allow_time=True), 0)
        e.memory.write('TimeDateDemo', True)
        e.step()
        self.assertEqual(e.memory.read('LongStamp', allow_time=True), 1767225600000000001)
        self.assertTrue(e.memory.read('EarlierNano'))
        self.assertEqual(e.memory.read('ShortDelay', allow_time=True), -1501)
        self.assertEqual(e.memory.read('TimeToClear', allow_time=True), 0)
        self.assertEqual(e.memory.read('ConvertedDuration', allow_time=True), 1250007000)
        self.assertTrue(e.memory.read('DurationMatches'))
        self.assertEqual(e.memory.read('TimestampTicks'), 1767225600000000001)
        self.assertEqual(e.memory.read('BridgedStamp', allow_time=True), 1767225600000000001)
        self.assertEqual(e.memory.read('PromotedWallStamp', allow_time=True), 1767225600000001000)
        self.assertEqual(e.memory.read('DurationTotal', allow_time=True), 1248506)
        self.assertEqual(e.memory.read('DurationDelta', allow_time=True), -749993)
        self.assertEqual(e.memory.read('NextStamp', allow_time=True), 1767225600000001001)
        self.assertEqual(e.memory.read('NanoDelta', allow_time=True), 1)
        self.assertEqual(e.memory.read('EarlierStamp', allow_time=True), 1767225600000000999)


if __name__ == '__main__':
    unittest.main()
