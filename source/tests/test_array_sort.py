"""Dimension-wise SRT, exact integers and Structured Text transition effects."""
import copy
import math
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as E

import test_array_statistics as fixtures
from logixlab.model import ModelError


class ArraySortTests(unittest.TestCase):
    setUp=fixtures.ArrayStatisticsTests.setUp
    checked=fixtures.ArrayStatisticsTests.checked
    multidimensional=staticmethod(fixtures.ArrayStatisticsTests.multidimensional)

    def engine(self,rungs,*,length=4,position=0,queue=(8,2,6,4,999),dtype='DINT',mutate=None):
        return fixtures.ArrayStatisticsTests.engine(self,rungs,length=length,position=position,queue=queue,dtype=dtype,mutate=mutate)

    def st(self,text,*,mutate=None,**kwargs):
        def change(root):
            routine=root.find('./Controller/Programs/Program/Routines/Routine')
            routine.set('Type','ST');routine.remove(routine.find('RLLContent'))
            E.SubElement(E.SubElement(routine,'STContent'),'Line',Number='0').text=text
            if mutate is not None:mutate(root)
        return self.engine([],mutate=change,**kwargs)

    def test_numeric_types_sort_ascending_and_preserve_guard(self):
        for dtype,values,expected in (('SINT',(127,-128,0,-1,99),[-128,-1,0,127,99]),
            ('INT',(32767,-32768,0,-1,999),[-32768,-1,0,32767,999]),
            ('DINT',(8,2,6,4,999),[2,4,6,8,999]),
            ('REAL',(1.5,-2.5,0.5,1.5,999),[-2.5,0.5,1.5,1.5,999])):
            e=self.checked(['SRT(Queue[0],0,Ctl,?,?);'],dtype=dtype,queue=values);e.step()
            self.assertEqual(e.memory.read('Queue'),expected)
            self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],[True,True,False,0])

    def test_dint_sort_does_not_round_through_real(self):
        e=self.checked(['SRT(Queue[0],0,Ctl,?,?);'],queue=(2147483647,16777217,16777216,-2147483648,999))
        e.step();self.assertEqual(e.memory.read('Queue'),[-2147483648,16777216,16777217,2147483647,999])

    def test_real_signed_zero_and_duplicate_values_preserved(self):
        e=self.checked(['SRT(Queue[0],0,Ctl,?,?);'],dtype='REAL',queue=(0.0,-0.0,-1.0,1.0,999))
        e.step();values=e.memory.read('Queue')
        self.assertEqual(values,[-1.0,0.0,-0.0,1.0,999])
        self.assertEqual(math.copysign(1,values[1]),1);self.assertEqual(math.copysign(1,values[2]),-1)

    def test_real_sort_orders_infinities_and_preserves_the_signs_of_zeros(self):
        for language in ('RLL', 'ST'):
            with self.subTest(language=language):
                options = dict(dtype='REAL', length=6, queue=(31, 0, -0.0, 0.0, -3.5, 0, 1.5, 99))
                e = (self.checked(['SRT(Queue[1],0,Ctl,?,?);'], **options) if language == 'RLL'
                     else self.st('SRT(Queue[1],0,Ctl);', **options))
                self.assertEqual(e.blockers, [])
                m = e.memory
                m.values['queue'][1] = math.inf
                m.values['queue'][5] = -math.inf
                e.step()
                values = m.read('Queue')
                self.assertEqual(values, [31, -math.inf, -3.5, -0.0, 0.0, 1.5, math.inf, 99])
                self.assertEqual([math.copysign(1, x) for x in values[3:5]], [-1.0, 1.0])
                self.assertTrue(m.read('Ctl.DN'))

    def test_selected_offset_preserves_prefix_and_suffix(self):
        e=self.checked(['SRT(Queue[1],0,Ctl,?,?);'],length=3,queue=(111,6,2,4,999))
        e.step();self.assertEqual(e.memory.read('Queue'),[111,2,4,6,999])

    @staticmethod
    def omitted_singleton(root):
        tags = root.find('./Controller/Tags')
        queue = tags.find('Tag[@Name="Queue"]/Data/Array')
        queue.remove(queue.find('Element[@Index="[1]"]'))
        index = E.SubElement(tags, 'Tag', Name='SortIndex', TagType='Base', DataType='DINT')
        E.SubElement(E.SubElement(index, 'Data', Format='Decorated'), 'DataValue',
                     DataType='DINT', Value='99')
        E.SubElement(tags, 'Tag', Name='SortView', TagType='Alias', AliasFor='Queue')

    def test_empty_ladder_sort_checks_live_start_and_rearms_for_populated_window(self):
        e = self.checked([
            'XIC(StartPB)SRT(SortView[SortIndex],0,Ctl,?,?)OTE(RunLatch);',
            'CPT(SpeedCommand,100/SpeedSetpoint);',
        ], length=0, mutate=self.omitted_singleton)
        m = e.memory
        m.write('SpeedSetpoint', 1)
        e.step()
        self.assertFalse(m.read('RunLatch'))
        m.write('StartPB', True)
        before = copy.deepcopy((m.values, e.scan_count, e.time_ms, e.trace))
        with self.assertRaisesRegex(ModelError, 'outside bounds'):
            e.step()
        self.assertEqual((m.values, e.scan_count, e.time_ms, e.trace), before)

        m.write('SortIndex', 1)
        m.write('SpeedSetpoint', 0)
        before = copy.deepcopy((m.values, e.scan_count, e.time_ms, e.trace))
        with patch('logixlab.array_sort.ordered_window', side_effect=AssertionError('Empty sort compared values')):
            with self.assertRaisesRegex(ModelError, 'zero'):
                e.step()
            self.assertEqual((m.values, e.scan_count, e.time_ms, e.trace), before)
            m.write('SpeedSetpoint', 1)
            e.step()

        self.assertEqual(m.read('Queue'), [8, None, 6, 4, 999])
        self.assertEqual([m.read('Ctl.' + name) for name in ('LEN', 'POS', 'EN', 'DN', 'ER')],
                         [0, 0, True, True, False])
        self.assertTrue(m.read('RunLatch'))
        m.write('SortIndex', 99)
        m.write('Ctl.LEN', 2)
        e.step()
        self.assertEqual(m.read('Queue'), [8, None, 6, 4, 999])
        m.write('StartPB', False)
        e.step()
        self.assertFalse(m.read('Ctl.DN'))
        m.write('SortIndex', 2)
        m.write('StartPB', True)
        e.step()
        self.assertEqual(m.read('Queue'), [8, None, 4, 6, 999])
        self.assertTrue(m.read('Ctl.DN'))

    def test_empty_st_sort_completes_without_comparing_nan(self):
        e = self.st('SRT(Queue[1],0,Ctl);', dtype='REAL', length=0)
        self.assertEqual(e.blockers, [])
        m = e.memory
        m.values['queue'][1] = math.nan
        e.step()
        self.assertTrue(math.isnan(m.read('Queue[1]')))
        self.assertTrue(m.read('Ctl.DN'))
        m.write('Ctl.LEN', 2)
        before = copy.deepcopy((m.values, e.scan_count, e.time_ms, e.trace))
        with self.assertRaisesRegex(ModelError, 'orderable'):
            e.step()
        self.assertEqual((m.values, e.scan_count, e.time_ms, e.trace), before)
        m.write('Queue[1]', 10.0)
        e.step()
        self.assertEqual(m.read('Queue'), [8.0, 6.0, 10.0, 4.0, 999.0])

    def test_ladder_singleton_sort_keeps_omitted_cell_and_journals_flags(self):
        e = self.checked(['XIC(StartPB)SRT(SortView[SortIndex],0,Ctl,?,?)OTE(RunLatch);',
                          'CPT(SpeedCommand,100/SpeedSetpoint);'],
                         length=1, mutate=self.omitted_singleton)
        m = e.memory
        m.write('SpeedSetpoint', 1)
        e.step()
        self.assertFalse(m.read('RunLatch'))
        m.write('StartPB', True)
        before = copy.deepcopy((m.values, e.scan_count, e.time_ms))
        with self.assertRaisesRegex(ModelError, 'outside bounds'):
            e.step()
        self.assertEqual((m.values, e.scan_count, e.time_ms), before)

        m.write('SortIndex', 1)
        m.write('SpeedSetpoint', 0)
        before = copy.deepcopy((m.values, e.scan_count, e.time_ms))
        with self.assertRaisesRegex(ModelError, 'zero'):
            e.step()
        self.assertEqual((m.values, e.scan_count, e.time_ms), before)

        m.write('SpeedSetpoint', 1)
        e.step()
        self.assertEqual(m.read('Queue'), [8, None, 6, 4, 999])
        self.assertEqual([m.read('Ctl.' + name) for name in ('EN', 'DN', 'ER', 'POS')],
                         [True, True, False, 0])
        self.assertTrue(m.read('RunLatch'))
        m.write('SortIndex', 99)
        e.step()
        self.assertTrue(m.read('Ctl.DN'))

        m.write('StartPB', False)
        e.step()
        m.write('SortIndex', 1)
        m.write('Ctl.LEN', 2)
        m.write('StartPB', True)
        with self.assertRaisesRegex(ModelError, r'Unknown.*Queue\[1\]'):
            e.step()
        self.assertFalse(m.read('Ctl.DN'))
        m.write('Queue[1]', 10)
        e.step()
        self.assertEqual(m.read('Queue'), [8, 6, 10, 4, 999])

    def test_integer_extremes_place_multiple_omitted_sort_values_and_keep_guards(self):
        def omit(root):
            self.omitted_singleton(root)
            array = root.find("./Controller/Tags/Tag[@Name='Queue']/Data/Array")
            array.remove(array.find("Element[@Index='[4]']"))

        for dtype, minimum, maximum in (('SINT', -128, 127), ('INT', -32768, 32767),
                                       ('DINT', -(1 << 31), (1 << 31) - 1)):
            with self.subTest(dtype=dtype):
                e = self.checked([
                    'XIC(StartPB)SRT(SortView[SortIndex],0,Ctl,?,?)OTE(RunLatch);',
                    'CPT(SpeedCommand,100/SpeedSetpoint);',
                ], length=6, dtype=dtype, queue=(31, 0, maximum, minimum, 0, minimum, maximum, 99), mutate=omit)
                m = e.memory
                m.write('SpeedSetpoint', 1)
                e.step()
                self.assertEqual(m.read('Queue'), [31, None, maximum, minimum, None, minimum, maximum, 99])
                m.write('StartPB', True)
                m.write('SortIndex', 1)
                m.write('SpeedSetpoint', 0)
                before = copy.deepcopy((m.values, e.scan_count, e.time_ms, e.trace))
                with self.assertRaisesRegex(ModelError, 'zero'):
                    e.step()
                self.assertEqual((m.values, e.scan_count, e.time_ms, e.trace), before)

                m.write('SpeedSetpoint', 4)
                e.step()
                self.assertEqual(m.read('Queue'), [31, minimum, minimum, None, None, maximum, maximum, 99])
                self.assertTrue(m.read('RunLatch'))
                self.assertTrue(m.read('Ctl.EN'))
                self.assertTrue(m.read('Ctl.DN'))
                self.assertEqual(m.read('Ctl.POS'), 0)

    def test_integer_sort_still_faults_for_ambiguous_omitted_windows(self):
        for interior, second in ((0, 127), (0, None)):
            with self.subTest(interior=interior, second=second):
                e = self.checked(['SRT(Queue[1],0,Ctl,?,?);'], length=3, dtype='SINT',
                                 queue=(31, 0, interior, 127, 99), mutate=self.omitted_singleton)
                e.memory.values['queue'][3] = second
                before = copy.deepcopy((e.memory.values, e.scan_count, e.trace))
                with self.assertRaisesRegex(ModelError, r'Unknown.*Queue\[1\]'):
                    e.step()
                self.assertEqual((e.memory.values, e.scan_count, e.trace), before)

    def test_all_omitted_integer_window_completes_and_retains_neighboring_values(self):
        e = self.st('SRT(Queue[1],0,Ctl);', length=3, dtype='DINT')
        self.assertEqual(e.blockers, [])
        e.memory.values['queue'][1:4] = [None, None, None]
        e.step()
        self.assertEqual(e.memory.read('Queue'), [8, None, None, None, 999])
        self.assertTrue(e.memory.read('Ctl.DN'))

    def test_st_sort_can_move_one_omitted_integer_after_repeated_minima(self):
        e = self.st('SRT(Queue[0],0,Ctl);', length=3, dtype='INT',
                    queue=(0, -32768, -32768, 11, 99))
        self.assertEqual(e.blockers, [])
        e.memory.values['queue'][0] = None
        e.step()
        self.assertEqual(e.memory.read('Queue'), [-32768, -32768, None, 11, 99])
        self.assertTrue(e.memory.read('Ctl.DN'))

    def test_st_singleton_keeps_omitted_real_and_still_checks_a_longer_window(self):
        e = self.st('SRT(Queue[1],0,Ctl);', length=1, dtype='REAL')
        self.assertEqual(e.blockers, [])
        m = e.memory
        m.values['queue'][1] = None
        e.step()
        self.assertEqual(m.read('Queue'), [8.0, None, 6.0, 4.0, 999.0])
        self.assertTrue(m.read('Ctl.DN'))
        m.write('Ctl.LEN', 2)
        before = copy.deepcopy(m.values)
        with self.assertRaisesRegex(ModelError, r'Unknown.*Queue\[1\]'):
            e.step()
        self.assertEqual(m.values, before)

    def test_two_dimensional_column_and_row_selection(self):
        change=self.multidimensional((2,3),(6,10,2,12,4,8))
        e=self.checked(['SRT(Queue[0,1],0,Ctl,?,?);'],length=2,mutate=change);e.step()
        self.assertEqual(e.memory.read('Queue'),[[6,4,2],[12,10,8]])
        e=self.checked(['SRT(Queue[1,0],1,Ctl,?,?);'],length=3,mutate=change);e.step()
        self.assertEqual(e.memory.read('Queue'),[[6,10,2],[4,8,12]])

    def test_three_dimensional_selection(self):
        change=self.multidimensional((2,2,3),(6,5,4,3,2,1,12,11,10,9,8,7))
        e=self.checked(['SRT(Queue[1,1,0],16#0000 0002,Ctl,?,?);'],length=3,mutate=change);e.step()
        self.assertEqual(e.memory.read('Queue'),[[[6,5,4],[3,2,1]],[[12,11,10],[7,8,9]]])

    def test_ladder_held_enable_does_not_repeat_false_rearms(self):
        e=self.checked(['XIC(StartPB)SRT(Queue[0],0,Ctl,?,?);'])
        e.memory.write('StartPB',True);e.step();e.memory.write('Queue[0]',10);e.step()
        self.assertEqual(e.memory.read('Queue'),[10,4,6,8,999])
        e.memory.write('StartPB',False);e.step()
        self.assertFalse(e.memory.read('Ctl.EN'));self.assertFalse(e.memory.read('Ctl.DN'))
        e.memory.write('StartPB',True);e.step();self.assertEqual(e.memory.read('Queue'),[4,6,8,10,999])

    def test_prescan_leaves_saved_control_and_data_unchanged(self):
        def flags(root):
            obj=root.find('./Controller/Tags/Tag[@Name="Ctl"]/Data/Structure')
            for name in ('EN','DN','ER','EU'):obj.find(f'DataValueMember[@Name="{name}"]').set('Value','1')
        e=self.checked(['SRT(Queue[0],0,Ctl,?,?);'],position=2,mutate=flags)
        self.assertTrue(all(e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','EU')))
        self.assertEqual(e.memory.read('Ctl.POS'),2);self.assertEqual(e.memory.read('Queue'),[8,2,6,4,999])
        e.step();self.assertEqual(e.memory.read('Queue'),[8,2,6,4,999])

    def test_false_rung_retains_error_position_and_other_flags(self):
        e=self.checked(['AFI()SRT(Queue[0],0,Ctl,?,?);'],position=2)
        for name in ('EN','DN','ER','EU'):e.memory.write('Ctl.'+name,True)
        e.step();self.assertFalse(e.memory.read('Ctl.EN'));self.assertFalse(e.memory.read('Ctl.DN'))
        self.assertTrue(e.memory.read('Ctl.ER'));self.assertTrue(e.memory.read('Ctl.EU'));self.assertEqual(e.memory.read('Ctl.POS'),2)

    def test_error_inhibits_until_cleared_without_data_movement(self):
        e=self.checked(['SRT(Queue[0],0,Ctl,?,?);']);e.memory.write('Ctl.ER',True);e.step()
        self.assertEqual(e.memory.read('Queue'),[8,2,6,4,999]);self.assertFalse(e.memory.read('Ctl.DN'))
        e.memory.write('Ctl.ER',False);e.step();self.assertEqual(e.memory.read('Queue'),[2,4,6,8,999])

    def test_st_three_operand_call_repeats_without_explicit_rearm(self):
        e=self.st('SRT(Queue[0],8#0000 0000,Ctl);');self.assertEqual(e.blockers,[]);e.step()
        e.memory.write('Queue[0]',10);e.step();self.assertEqual(e.memory.read('Queue'),[4,6,8,10,999])
        self.assertTrue(e.memory.read('Ctl.EN'));self.assertTrue(e.memory.read('Ctl.DN'));self.assertEqual(e.memory.read('Ctl.POS'),0)
        self.assertTrue(any(t.get('language')=='ST' and t.get('detail')=='SRT' for t in e.trace))

    def test_false_st_branch_is_not_a_false_scan_of_the_instruction(self):
        e=self.st('IF StartPB THEN SRT(Queue[0],0,Ctl); END_IF;');self.assertEqual(e.blockers,[])
        e.memory.write('Ctl.EN',True);e.memory.write('Ctl.DN',True);e.step()
        self.assertTrue(e.memory.read('Ctl.EN'));self.assertTrue(e.memory.read('Ctl.DN'))
        self.assertEqual(e.memory.read('Queue'),[8,2,6,4,999])
        e.memory.write('StartPB',True);e.step();self.assertEqual(e.memory.read('Queue'),[2,4,6,8,999])

    def test_st_for_bound_and_step_protection_covers_whole_selected_array_member(self):
        for text in ('FOR Incoming:=0 TO Queue[4] DO SRT(Queue[0],0,Ctl); END_FOR;',
                     'FOR Incoming:=0 TO 2 BY Queue[4] DO SRT(Queue[0],0,Ctl); END_FOR;'):
            e=self.st(text);self.assertTrue(any('bounds/step' in b for b in e.blockers),e.blockers)
        e=self.st('FOR Incoming:=0 TO Ctl.LEN DO SRT(Queue[0],0,Ctl); END_FOR;')
        self.assertEqual(e.blockers,[]);e.step();self.assertEqual(e.memory.read('Incoming'),5)
        self.assertEqual(e.memory.read('Queue'),[2,4,6,8,999])

    def test_st_for_fixed_sort_protects_only_reachable_cells_in_selected_dimension(self):
        shape = self.multidimensional((2, 3), (1, 7, 9, 8, 4, 2))
        text = 'FOR Incoming:=0 TO Queue[0,0] DO SRT(Queue[1,1],1,Ctl); END_FOR;'
        engine = self.st(text, length=2, mutate=shape)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('Queue'), [[1, 7, 9], [8, 2, 4]])

        for bound in ('Queue[1,0]', 'Queue[1,2]'):
            with self.subTest(bound=bound):
                engine = self.st(text.replace('Queue[0,0]', bound), length=1, mutate=shape)
                if bound == 'Queue[1,0]':
                    self.assertEqual(engine.blockers, [])
                else:
                    self.assertIn('FOR body cannot modify tags used by its bounds/step', str(engine.blockers))

    def test_st_for_protects_fixed_sort_parent_without_blocking_other_records(self):
        def add_packets(root):
            controller = root.find('Controller')
            schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name='SortPacket', Class='User')
            E.SubElement(E.SubElement(schema, 'Members'), 'Member',
                         Name='Values', DataType='DINT', Dimension='4')
            tag = E.SubElement(controller.find('Tags'), 'Tag', Name='Packets', DataType='SortPacket',
                               TagType='Base', Dimensions='2')
            data = E.SubElement(tag, 'Data', Format='Decorated')
            array = E.SubElement(data, 'Array', DataType='SortPacket', Dimensions='2')
            for index in range(2):
                element = E.SubElement(array, 'Element', Index=f'[{index}]')
                record = E.SubElement(element, 'Structure', DataType='SortPacket')
                values = E.SubElement(record, 'ArrayMember', Name='Values', DataType='DINT', Dimensions='4')
                for slot in range(4):
                    E.SubElement(values, 'Element', Index=f'[{slot}]', Value='0')

        engine = self.st('FOR Incoming:=0 TO Packets[0].Values[0] DO '
                         'SRT(Packets[16#1U].Values[0],0,Ctl); END_FOR;', mutate=add_packets)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('Packets[0].Values[0]', 1)
        for index, value in enumerate([8, 2, 6, 4]):
            engine.memory.write(f'Packets[1].Values[{index}]', value)
        engine.step()
        self.assertEqual(engine.memory.read('Packets[0].Values[0]'), 1)
        self.assertEqual(engine.memory.read('Packets[1].Values'), [2, 4, 6, 8])

        for target, bound in (('16#1U', '1L'), ('Incoming', '1L')):
            with self.subTest(target=target, bound=bound):
                engine = self.st(f'FOR Incoming:=0 TO Packets[{bound}].Values[0] DO '
                                 f'SRT(Packets[{target}].Values[0],0,Ctl); END_FOR;', mutate=add_packets)
                self.assertIn('FOR body cannot modify tags used by its bounds/step', str(engine.blockers))

    def test_st_for_checks_the_live_sort_window_before_writing(self):
        engine = self.st(
            'FOR Queue[Incoming] := 0 TO 2 DO SRT(Queue[0],0,Ctl); END_FOR;',
            length=2,
        )
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('Incoming', 1)
        memory.write('Ctl.EN', True)
        memory.write('Ctl.DN', True)
        before = copy.deepcopy(memory.values)
        with self.assertRaisesRegex(ModelError, 'FOR body cannot write an active counter'):
            engine.step()
        self.assertEqual(memory.values, before)
        self.assertEqual(engine.scan_count, 0)

        memory.write('Ctl.LEN', 0)
        engine.step()
        self.assertEqual(memory.read('Queue')[:2], [8, 3])

        memory.write('Incoming', 4)
        memory.write('Ctl.LEN', 2)
        engine.step()
        self.assertEqual(memory.read('Queue'), [3, 8, 6, 4, 3])

    def test_invalid_lengths_positions_and_dimension_bounds_roll_back(self):
        for length,position in ((0,1),(-1,0),(4,-1),(4,1),(6,0)):
            e=self.checked(['SRT(Queue[0],0,Ctl,?,?);'],length=length,position=position);before=copy.deepcopy(e.memory.values)
            with self.assertRaises(ModelError):e.step()
            self.assertEqual(e.memory.values,before);self.assertEqual((e.scan_count,e.time_ms),(0,0))
        change=self.multidimensional((2,3),(6,10,2,12,4,8))
        e=self.checked(['SRT(Queue[0,2],1,Ctl,?,?);'],length=2,mutate=change)
        with self.assertRaisesRegex(ModelError,'boundary'):e.step()
        e=self.checked(['SRT(Queue[0],0,Ctl,?,?);'],length=4097,queue=(0,)*4097)
        with self.assertRaisesRegex(ModelError,'software limit'):e.step()

    def test_unknown_real_and_nan_roll_back_and_guards_are_not_read(self):
        for value in (None,float('nan')):
            e=self.checked(['SRT(Queue[0],0,Ctl,?,?);'],dtype='REAL');e.memory.values['queue'][1]=value
            with self.assertRaises(ModelError):e.step()
            self.assertEqual(e.memory.read('Queue[0]'),8.0);self.assertFalse(e.memory.read('Ctl.DN'))
        e=self.checked(['SRT(Queue[0],0,Ctl,?,?);']);e.memory.values['queue'][4]=None;e.step()
        self.assertEqual(e.memory.read('Queue[0]'),2);self.assertIsNone(e.memory.values['queue'][4])

    def test_late_fault_rolls_back_rll_and_st_sorting(self):
        e=self.checked(['SRT(Queue[0],0,Ctl,?,?);','CPT(SpeedCommand,1/0);'])
        before=copy.deepcopy(e.memory.values)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(e.memory.values,before);self.assertEqual(e.scheduler_description()['tasks'][0]['executions'],0)
        e=self.st('SRT(Queue[0],0,Ctl); Result:=1.0/0.0;');self.assertEqual(e.blockers,[]);before=copy.deepcopy(e.memory.values)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(e.memory.values,before)

    def test_st_negative_cursor_rolls_back_without_committing_er(self):
        engine = self.st('SRT(Queue[0],0,Ctl);', position=-1)
        self.assertEqual(engine.blockers, [])
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'Type 4 Code 21'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_read_only_arrays_and_controls_rejected(self):
        for name in ('Queue','Ctl'):
            def constant(root):root.find(f'./Controller/Tags/Tag[@Name="{name}"]').set('Constant','true')
            self.assertTrue(self.engine(['SRT(Queue[0],0,Ctl,?,?);'],mutate=constant).blockers)

    def test_alias_control_and_udt_array_member(self):
        def member(root):
            c=root.find('Controller');members=E.SubElement(E.SubElement(c.find('DataTypes'),'DataType',Name='Packet',Family='NoFamily',Class='User'),'Members')
            E.SubElement(members,'Member',Name='Values',DataType='DINT',Dimension='4');E.SubElement(members,'Member',Name='Guard',DataType='DINT',Dimension='0')
            tags=c.find('Tags');obj=E.SubElement(E.SubElement(E.SubElement(tags,'Tag',Name='Packet1',DataType='Packet',TagType='Base'),'Data',Format='Decorated'),'Structure',DataType='Packet')
            arr=E.SubElement(obj,'ArrayMember',Name='Values',DataType='DINT',Dimensions='4')
            for i,v in enumerate((8,2,6,4)):E.SubElement(arr,'Element',Index=f'[{i}]',Value=str(v))
            E.SubElement(obj,'DataValueMember',Name='Guard',DataType='DINT',Value='999')
            E.SubElement(tags,'Tag',Name='AliasControl',TagType='Alias',DataType='CONTROL',AliasFor='Ctl')
        e=self.checked(['SRT(Packet1.Values[0],0,AliasControl,?,?);'],mutate=member);e.step()
        self.assertEqual(e.memory.read('Packet1.Values'),[2,4,6,8]);self.assertEqual(e.memory.read('Packet1.Guard'),999)
        e=self.checked(['SRT(Packet1.Values[0],0,Ctl,?,?);'],length=5,mutate=member)
        before = copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError,'boundary'):e.step()
        self.assertEqual(e.memory.values, before)

    def test_unqualified_types_references_dimensions_and_arities_block(self):
        for dtype in ('LINT','USINT','UINT','UDINT','ULINT'):
            self.assertTrue(self.engine(['SRT(Queue[0],0,Ctl,?,?);'],dtype=dtype).blockers)
        for text in ('SRT(Queue,0,Ctl,?,?);','SRT(Queue[Ctl.POS],0,Ctl,?,?);',
                     'SRT(Queue[0],Incoming,Ctl,?,?);','SRT(Queue[0],1,Ctl,?,?);',
                     'SRT(Queue[0],0,Ctl);','SRT(Queue[0],0,Ctl,4,16#GG);'):
            self.assertTrue(self.engine([text]).blockers,text)
        for text in ('SRT(Queue[0],0);','SRT(Queue[0],0,Ctl,4);','SRT(Queue[0],0,Ctl,4,0);'):
            self.assertTrue(self.st(text).blockers,text)

    def test_profile_and_report_expose_native_position_gap(self):
        def old(root):root.find('Controller').set('ProcessorType','1756-L75')
        self.assertTrue(self.engine(['SRT(Queue[0],0,Ctl,?,?);'],mutate=old).blockers)
        e=self.checked(['SRT(Queue[0],0,Ctl,?,?);']);report=e.report()['array_sort']
        self.assertEqual(report['languages'],['RLL','ST']);self.assertFalse(report['native_fault_classification'])
        self.assertIn('POS zero retained',report['position'])


    def test_bundled_stats_lab_combines_ladder_and_st_sorting(self):
        from pathlib import Path
        from logixlab.model import Project
        from logixlab.runtime import Engine
        e=Engine(Project(Path(__file__).resolve().parents[1]/'samples/StatsLab.L5X'))
        self.assertEqual(e.blockers,[]);e.memory.write('Sort',True);e.memory.write('TextSort',True);e.step()
        self.assertEqual(e.memory.read('SortValues'),[2,4,6,8,999])
        self.assertEqual(e.memory.read('SortGrid'),[[6,4,2],[12,10,8]])
        e.memory.write('SortValues[0]',10);e.memory.write('SortGrid[0,1]',20);e.step()
        self.assertEqual(e.memory.read('SortValues'),[10,4,6,8,999])
        self.assertEqual(e.memory.read('SortGrid'),[[6,10,2],[12,20,8]])


if __name__=='__main__':unittest.main()
