"""Dimension-wise file statistics, sample deviation and CONTROL transitions."""
import copy
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as E

import test_control_operations as fixtures
from logixlab.model import ModelError, UnknownValueError


STD_OVERFLOW_CASES = (
    ((3e38, 3e38), 1),
    ((2e20, -2e20), 0),
    ((1e19, 1e19, -1e19, -1e19), 3),
)


class ArrayStatisticsTests(unittest.TestCase):
    setUp=fixtures.ControlOperationTests.setUp
    checked=fixtures.ControlOperationTests.checked

    def engine(self,rungs,*,length=4,position=0,queue=(2,4,6,8,999),dtype='DINT',mutate=None):
        def extra(root):
            tags=root.find('./Controller/Tags')
            tag=E.SubElement(tags,'Tag',Name='Result',DataType='REAL',TagType='Base')
            E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType='REAL',Value='7')
            if mutate:mutate(root)
        return fixtures.ControlOperationTests.engine(self,rungs,length=length,position=position,queue=queue,dtype=dtype,mutate=extra)

    @staticmethod
    def multidimensional(shape,values):
        def change(root):
            tag=root.find('./Controller/Tags/Tag[@Name="Queue"]');dims=','.join(map(str,shape))
            tag.set('Dimensions',dims);array=tag.find('./Data/Array');array.clear()
            array.attrib.update(DataType=tag.get('DataType'),Dimensions=dims)
            import itertools
            for index,value in zip(itertools.product(*(range(n) for n in shape)),values,strict=True):
                E.SubElement(array,'Element',Index='['+','.join(map(str,index))+']',Value=str(value))
        return change

    def test_average_numeric_source_types_and_guard_values(self):
        for dtype in ('SINT','INT','DINT','REAL'):
            e=self.checked(['AVE(Queue[0],0,Result,Ctl,?,?);'],dtype=dtype,queue=(2,4,6,8,99))
            e.step();self.assertEqual(e.memory.read('Result'),5.0)
            self.assertEqual(e.memory.read('Queue'),[2,4,6,8,99])
            self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],[True,True,False,4])

    def test_standard_deviation_uses_sample_n_minus_one(self):
        e=self.checked(['STD(Queue[0],0,Result,Ctl,?,?);']);e.step()
        self.assertAlmostEqual(e.memory.read('Result'),2.581988897,places=6)
        self.assertNotAlmostEqual(e.memory.read('Result'),2.236067977,places=4)
        self.assertEqual(e.memory.read('Ctl.POS'),4);self.assertTrue(e.memory.read('Ctl.DN'))

    def test_fractional_negative_and_constant_samples(self):
        for values,expected in (((-2.5,-0.5,1.5),2.0),((9.25,9.25,9.25),0.0)):
            e=self.checked(['STD(Queue[0],0,Result,Ctl,?,?);'],dtype='REAL',length=3,queue=values)
            e.step();self.assertEqual(e.memory.read('Result'),expected)

    def test_offset_preserves_unselected_prefix_and_suffix(self):
        e=self.checked(['AVE(Queue[1],0,Result,Ctl,?,?);'],length=3,queue=(111,2,4,6,999))
        e.step();self.assertEqual(e.memory.read('Result'),4.0)
        self.assertEqual(e.memory.read('Queue'),[111,2,4,6,999])

    def test_two_dimensional_rows_and_columns_do_not_flatten(self):
        change=self.multidimensional((2,3),(2,4,6,8,10,12))
        for source,dimension,length,expected in (('Queue[0,1]',0,2,7.0),('Queue[1,0]',1,3,10.0)):
            e=self.checked([f'AVE({source},{dimension},Result,Ctl,?,?);'],length=length,mutate=change)
            e.step();self.assertEqual(e.memory.read('Result'),expected)
        e=self.checked(['AVE(Queue[0,2],1,Result,Ctl,?,?);'],length=2,mutate=change)
        e.step()
        self.assertEqual(e.memory.read('Result'), 7)
        self.assertTrue(e.memory.read('Ctl.ER'))
        self.assertEqual(e.memory.read('Ctl.POS'), 1)

    def test_three_dimensional_axis_selection(self):
        change=self.multidimensional((2,2,3),range(12))
        for source,dimension,length,expected in (('Queue[0,1,1]',0,2,7.0),
                ('Queue[1,0,2]',1,2,9.5),('Queue[1,1,0]',2,3,10.0)):
            e=self.checked([f'AVE({source},{dimension},Result,Ctl,?,?);'],length=length,mutate=change)
            e.step();self.assertEqual(e.memory.read('Result'),expected)
        e=self.checked(['STD(Queue[1,1,0],2,Result,Ctl,?,?);'],length=3,mutate=change)
        e.step();self.assertEqual(e.memory.read('Result'),1.0)

    def test_grouped_dimensions_select_average_and_deviation_windows(self):
        change = self.multidimensional((2, 3), (2, 4, 6, 8, 10, 12))
        for name, dimension, expected in (('AVE', '2#0000 0001', 10.0), ('STD', '8#0000 0001', 2.0)):
            with self.subTest(name=name):
                engine = self.checked([f'{name}(Queue[1,0],{dimension},Result,Ctl,?,?);'],
                                      length=3, mutate=change)
                engine.step()
                self.assertEqual(engine.memory.read('Result'), expected)
                self.assertEqual(engine.memory.read('Queue'), [[2, 4, 6], [8, 10, 12]])
        for dimension in ('16#FFFF FFFF', '2#0000 0010', '8#0000 0008', '16#0000 0001L'):
            with self.subTest(dimension=dimension):
                self.assertTrue(self.engine([f'AFI()AVE(Queue[1,0],{dimension},Result,Ctl,?,?);'],
                                            length=3, mutate=change).blockers)

    def test_held_true_does_not_recalculate_and_false_rearms(self):
        for name in ('AVE','STD'):
            e=self.checked([f'XIC(StartPB){name}(Queue[0],0,Result,Ctl,?,?);'])
            e.memory.write('StartPB',True);e.step();first=e.memory.read('Result')
            e.memory.write('Queue[0]',14);e.step();self.assertEqual(e.memory.read('Result'),first)
            e.memory.write('StartPB',False);e.step()
            self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],[False,False,False,0])
            e.memory.write('StartPB',True);e.step();self.assertNotEqual(e.memory.read('Result'),first)

    def test_average_false_rung_only_resets_completed_nonerror_state(self):
        e=self.checked(['XIC(StartPB)AVE(Queue[0],0,Result,Ctl,?,?);'])
        for dn,er,reset in ((False,False,False),(False,True,False),(True,True,False),(True,False,True)):
            for tag,value in dict(EN=True,DN=dn,ER=er,POS=2,EU=True).items():e.memory.write('Ctl.'+tag,value)
            e.step()
            self.assertEqual(e.memory.read('Ctl.POS'),0 if reset else 2)
            self.assertEqual(e.memory.read('Ctl.EN'),not reset);self.assertTrue(e.memory.read('Ctl.EU'))
            self.assertEqual(e.memory.read('Ctl.ER'),False if reset else er)

    def test_std_false_rung_clears_enable_error_done_and_position(self):
        e=self.checked(['XIC(StartPB)STD(Queue[0],0,Result,Ctl,?,?);'])
        for tag,value in dict(EN=True,DN=True,ER=True,POS=2,EU=True).items():e.memory.write('Ctl.'+tag,value)
        e.step();self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],[False,False,False,0])
        self.assertTrue(e.memory.read('Ctl.EU'))

    def test_prescan_differences_retain_saved_position_and_source_data(self):
        def flags(root):
            obj=root.find('./Controller/Tags/Tag[@Name="Ctl"]/Data/Structure')
            for name in ('EN','DN','ER','EU','UL'):obj.find(f'DataValueMember[@Name="{name}"]').set('Value','1')
        for name in ('AVE','STD'):
            e=self.checked([f'{name}(Queue[0],0,Result,Ctl,?,?);'],position=2,mutate=flags)
            self.assertFalse(e.memory.read('Ctl.EN'));self.assertFalse(e.memory.read('Ctl.DN'))
            self.assertEqual(e.memory.read('Ctl.ER'),name=='AVE');self.assertEqual(e.memory.read('Ctl.POS'),2)
            self.assertTrue(e.memory.read('Ctl.EU'));self.assertEqual(e.memory.read('Result'),7.0)
        e=self.checked(['AVE(Queue[0],0,Result,Ctl,?,?);'],position=2)
        self.assertFalse(any(e.memory.read('Ctl.'+n) for n in fixtures.FLAGS));self.assertEqual(e.memory.read('Ctl.POS'),2)

    def test_error_latch_inhibits_until_manually_cleared(self):
        e=self.checked(['AVE(Queue[0],0,Result,Ctl,?,?);']);e.memory.write('Ctl.ER',True)
        e.step();self.assertEqual(e.memory.read('Result'),7.0);self.assertEqual(e.memory.read('Ctl.POS'),0)
        e.memory.write('Ctl.ER',False);e.step();self.assertEqual(e.memory.read('Result'),5.0)

    def test_unknown_source_rolls_back_but_inactive_guard_is_not_read(self):
        e=self.checked(['AVE(Queue[0],0,Result,Ctl,?,?);']);e.memory.values['queue'][4]=None
        with patch.object(e.memory, '_remember', wraps=e.memory._remember) as remember:
            e.step()
            self.assertNotIn('queue', [args[0] for args, _ in remember.call_args_list])
        self.assertEqual(e.memory.read('Result'),5.0)
        e=self.checked(['STD(Queue[0],0,Result,Ctl,?,?);']);e.memory.values['queue'][1]=None
        before=copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError, r'Unknown initial byte/value omitted by export: Queue\[1\]') as error:
            e.step()
        self.assertIsInstance(error.exception.__cause__, UnknownValueError)
        self.assertEqual(e.memory.values,before)

    def test_success_establishes_unknown_destination_and_rung_out(self):
        e=self.checked(['AVE(Queue[0],0,Result,Ctl,?,?)OTE(RunLatch);'])
        e.memory.values['result']=None;e.step();self.assertEqual(e.memory.read('Result'),5.0)
        self.assertTrue(e.memory.read('RunLatch'))

    def test_invalid_lengths_positions_bounds_and_limits_roll_back(self):
        for name,length,position in (('AVE',0,0),('STD',1,0),('AVE',-1,0),('AVE',4,-1),('AVE',4,1)):
            e=self.checked([f'{name}(Queue[0],0,Result,Ctl,?,?);'],length=length,position=position)
            before=copy.deepcopy(e.memory.values)
            with self.assertRaises(ModelError):e.step()
            self.assertEqual(e.memory.values,before);self.assertEqual((e.scan_count,e.time_ms),(0,0))
        e=self.checked(['AVE(Queue[0],0,Result,Ctl,?,?);'],length=4097,queue=(0,)*4097)
        with self.assertRaisesRegex(ModelError,'software limit'):e.step()

    def test_late_fault_rolls_back_completed_mean(self):
        e=self.checked(['AVE(Queue[0],0,Result,Ctl,?,?);','CPT(SpeedCommand,1/0);'])
        before=copy.deepcopy(e.memory.values)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(e.memory.values,before);self.assertEqual(e.scheduler_description()['tasks'][0]['executions'],0)

    def test_std_overflow_latches_control_at_failing_sample_and_continues_rung(self):
        for values, position in STD_OVERFLOW_CASES:
            with self.subTest(values=values):
                e = self.checked(['MOV(42,SpeedCommand);',
                                  'STD(Queue[0],0,Result,Ctl,?,?)OTE(RunLatch);'],
                                 dtype='REAL', length=len(values), queue=values+(999,))
                source = copy.deepcopy(e.memory.read('Queue'))
                e.step()
                self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],
                                 [True,False,True,position])
                self.assertEqual(e.memory.read('Result'),7.0)
                self.assertEqual(e.memory.read('Queue'),source)
                self.assertEqual(e.memory.read('SpeedCommand'),42)
                self.assertTrue(e.memory.read('RunLatch'))
                self.assertEqual(e.scan_count,1)
                self.assertIsNone(e.last_cleared_program_fault)

    def test_std_overflow_preserves_unknown_result_until_false_rung_rearms(self):
        e = self.checked(['XIC(StartPB)STD(Queue[0],0,Result,Ctl,?,?);'],
                         dtype='REAL', length=2, queue=(3e38,3e38,999))
        e.memory.values['result'] = None
        e.memory.write('StartPB',True)
        e.step()
        self.assertTrue(e.memory.read('Ctl.ER'))
        self.assertIsNone(e.memory.values['result'])
        e.memory.values['queue'][0] = None
        e.step()
        self.assertTrue(e.memory.read('Ctl.ER'))
        self.assertIsNone(e.memory.values['result'])
        e.memory.write('StartPB',False)
        e.step()
        self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],
                         [False,False,False,0])
        e.memory.write('Queue[0]',2.0)
        e.memory.write('Queue[1]',4.0)
        e.memory.write('StartPB',True)
        e.step()
        self.assertAlmostEqual(e.memory.read('Result'),2**0.5,places=6)
        self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],
                         [True,True,False,2])
        self.assertEqual(e.memory.read('Queue[2]'),999)

    def test_std_overflow_latch_rolls_back_with_a_later_fault(self):
        e = self.checked(['STD(Queue[0],0,Result,Ctl,?,?);','CPT(SpeedCommand,1/0);'],
                         dtype='REAL', length=2, queue=(3e38,3e38))
        before = copy.deepcopy(e.memory.values)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(e.memory.values,before)
        self.assertEqual((e.scan_count,e.time_ms),(0,0))
        self.assertEqual(e.scheduler_description()['tasks'][0]['executions'],0)

    def test_std_one_dimensional_extent_latches_before_samples_or_result_writes(self):
        for dtype in ('SINT','INT','DINT','REAL'):
            with self.subTest(dtype=dtype):
                e = self.checked(['MOV(42,SpeedCommand);',
                                  'STD(Queue[3],0,Result,Ctl,?,?)OTE(RunLatch);'],
                                 dtype=dtype, length=3, queue=(2,4,6,8,99))
                e.memory.values['queue'][3] = None
                e.memory.values['result'] = None
                source = copy.deepcopy(e.memory.values['queue'])
                e.step()
                self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],
                                 [True,False,True,2])
                self.assertIsNone(e.memory.values['result'])
                self.assertEqual(e.memory.values['queue'],source)
                self.assertEqual(e.memory.read('SpeedCommand'),42)
                self.assertTrue(e.memory.read('RunLatch'))
                self.assertIsNone(e.last_cleared_program_fault)

    def test_std_extent_error_skips_held_indices_and_rearms_after_range_repair(self):
        e = self.checked(['XIC(StartPB)STD(Queue[SpeedCommand],0,Result,Ctl,?,?);'],length=3)
        e.memory.write('SpeedCommand',3)
        e.memory.write('StartPB',True)
        e.step()
        self.assertEqual(e.memory.read('Ctl.POS'),2)
        self.assertTrue(e.memory.read('Ctl.ER'))
        self.assertEqual(e.memory.read('Result'),7)
        e.memory.write('SpeedCommand',999)
        e.step()
        self.assertTrue(e.memory.read('Ctl.ER'))
        e.memory.write('StartPB',False)
        e.step()
        self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],
                         [False,False,False,0])
        e.memory.write('SpeedCommand',1)
        e.memory.write('StartPB',True)
        e.step()
        self.assertEqual(e.memory.read('Result'),2)
        self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],
                         [True,True,False,3])

    def test_std_extent_error_checks_live_destination_before_latching(self):
        def results(root):
            tags=root.find('./Controller/Tags')
            tag=E.SubElement(tags,'Tag',Name='Results',DataType='REAL',TagType='Base',Dimensions='2')
            array=E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'Array',DataType='REAL',Dimensions='2')
            for i,value in enumerate((7,9)):E.SubElement(array,'Element',Index=f'[{i}]',Value=str(value))
        e=self.checked(['STD(Queue[3],0,Results[SpeedCommand],Ctl,?,?);'],length=3,mutate=results)
        e.memory.write('SpeedCommand',999)
        before=copy.deepcopy(e.memory.values)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(e.memory.values,before)

    def test_std_extent_error_latch_rolls_back_with_a_later_fault(self):
        e = self.checked(['STD(Queue[3],0,Result,Ctl,?,?);','CPT(SpeedCommand,1/0);'],length=3)
        before = copy.deepcopy(e.memory.values)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(e.memory.values,before)
        self.assertEqual((e.scan_count,e.time_ms),(0,0))

    def test_multidimensional_extent_latches_before_samples_and_recalculates_after_rearm(self):
        for op in ('AVE', 'STD'):
            with self.subTest(op=op):
                change = self.multidimensional((3, 2, 3), range(18))
                engine = self.checked([f'XIC(StartPB){op}(Queue[SpeedCommand,1,2],0,Result,Ctl,?,?)OTE(RunLatch);',
                                       'XIC(PartSensor)RES(Ctl);'], length=3, mutate=change)
                memory = engine.memory
                memory.values['queue'][1][1][2] = None
                memory.values['result'] = None
                source = copy.deepcopy(memory.values['queue'])
                memory.write('SpeedCommand', 1)
                memory.write('StartPB', True)
                engine.step()

                names = ['Ctl.' + name for name in ('EN', 'DN', 'ER', 'POS')]
                self.assertEqual([memory.read(name) for name in names], [True, False, True, 2])
                self.assertIsNone(memory.values['result'])
                self.assertEqual(memory.values['queue'], source)
                self.assertTrue(memory.read('RunLatch'))
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('SpeedCommand', 999)
                engine.step()
                self.assertTrue(memory.read('Ctl.ER'))
                memory.write('StartPB', False)
                engine.step()
                self.assertIs(memory.read('Ctl.ER'), op == 'AVE')
                if op == 'AVE':
                    memory.write('PartSensor', True)
                    engine.step()
                    memory.write('PartSensor', False)
                self.assertEqual([memory.read(name) for name in names], [False, False, False, 0])

                memory.write('Queue[1,1,2]', 11)
                memory.write('SpeedCommand', 1)
                memory.write('Ctl.LEN', 2)
                memory.write('StartPB', True)
                engine.step()
                self.assertAlmostEqual(memory.read('Result'), 14.0 if op == 'AVE' else 18 ** 0.5, places=6)
                self.assertEqual([memory.read(name) for name in names], [True, True, False, 2])

    def test_ave_arithmetic_overflow_latches_at_failing_sample_and_continues(self):
        for values,position in (((3e38,3e38),1),((1e38,1e38,1e38,1e38),3)):
            with self.subTest(values=values):
                e=self.checked(['MOV(42,SpeedCommand);','AVE(Queue[0],0,Result,Ctl,?,?)OTE(RunLatch);'],
                               dtype='REAL',length=len(values),queue=values+(999,))
                source=copy.deepcopy(e.memory.read('Queue'))
                e.step()
                self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],
                                 [True,False,True,position])
                self.assertEqual(e.memory.read('Result'),7)
                self.assertEqual(e.memory.read('Queue'),source)
                self.assertEqual(e.memory.read('SpeedCommand'),42)
                self.assertTrue(e.memory.read('RunLatch'))

    def test_ave_extent_skips_samples_and_retains_unknown_result(self):
        for dtype in ('SINT','INT','DINT','REAL'):
            e=self.checked(['AVE(Queue[3],0,Result,Ctl,?,?);'],dtype=dtype,length=3,queue=(2,4,6,8,99))
            e.memory.values['queue'][3]=None
            e.memory.values['result']=None
            e.step()
            self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],
                             [True,False,True,2])
            self.assertIsNone(e.memory.values['result'])
            self.assertIsNone(e.memory.values['queue'][3])

    def test_ave_errors_survive_false_rungs_until_control_reset_then_recalculate(self):
        cases=(((3e38,3e38,6,8,99),2,0,1),((2,4,6,8,99),3,3,2))
        for values,length,index,position in cases:
            with self.subTest(length=length):
                e=self.checked(['XIC(StartPB)AVE(Queue[SpeedCommand],0,Result,Ctl,?,?);',
                                'XIC(RunLatch)RES(Ctl);'],dtype='REAL',length=length,queue=values)
                e.memory.values['result']=None
                e.memory.write('SpeedCommand',index)
                e.memory.write('StartPB',True)
                e.step()
                status=[True,False,True,position]
                self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],status)
                e.memory.write('SpeedCommand',999)
                e.step()
                e.memory.write('StartPB',False)
                e.step()
                self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],status)
                self.assertIsNone(e.memory.values['result'])
                e.memory.write('RunLatch',True)
                e.step()
                self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],
                                 [False,False,False,0])
                for i,value in enumerate((2,4,6,8,99)):e.memory.write(f'Queue[{i}]',value)
                for ref,value in (('RunLatch',False),('SpeedCommand',1),('Ctl.LEN',3),('StartPB',True)):
                    e.memory.write(ref,value)
                e.step()
                self.assertEqual(e.memory.read('Result'),6)
                self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],
                                 [True,True,False,3])

    def test_ave_error_latches_roll_back_with_a_later_fault(self):
        for start,length,values in ((0,2,(3e38,3e38,6,8,99)),(3,3,(2,4,6,8,99))):
            e=self.checked([f'AVE(Queue[{start}],0,Result,Ctl,?,?);','CPT(SpeedCommand,1/0);'],
                           dtype='REAL',length=length,queue=values)
            before=copy.deepcopy(e.memory.values)
            with self.assertRaises(ModelError):e.step()
            self.assertEqual(e.memory.values,before)
            self.assertEqual((e.scan_count,e.time_ms),(0,0))

    def test_constant_sources_allowed_constant_results_and_controls_rejected(self):
        def source(root):root.find('./Controller/Tags/Tag[@Name="Queue"]').set('Constant','true')
        e=self.checked(['AVE(Queue[0],0,Result,Ctl,?,?);'],mutate=source);e.step()
        self.assertEqual(e.memory.read('Result'),5.0)
        for tag in ('Ctl','Result'):
            def constant(root):root.find(f'./Controller/Tags/Tag[@Name="{tag}"]').set('Constant','true')
            self.assertTrue(self.engine(['STD(Queue[0],0,Result,Ctl,?,?);'],mutate=constant).blockers)

    def test_unsupported_dimensions_types_pseudo_operands_and_overlap_block(self):
        for text in ('AVE(Queue[0],1,Result,Ctl,?,?);','AVE(Queue[0],Incoming,Result,Ctl,?,?);',
            'AVE(Queue[0],TRUE,Result,Ctl,?,?);','AVE(Queue[0],0.0,Result,Ctl,?,?);',
            'STD(Queue[0],0,Outgoing,Ctl,?,?);','AVE(Queue,0,Result,Ctl,?,?);',
            'AVE(Queue[Ctl.POS],0,Result,Ctl,?,?);','AVE(Queue[0],0,Result,Ctl,4,1.0);',
            'STD(Queue[0],0,Result,Ctl,?);'):
            self.assertTrue(self.engine([text]).blockers,text)
        self.assertTrue(self.engine(['STD(Queue[0],0,Queue[1],Ctl,?,?);'],dtype='REAL').blockers)
        self.assertTrue(self.engine(['AVE(Queue[0],0,Result,Ctl,?,?);'],dtype='LINT').blockers)

    def test_primitive_udt_array_member_with_sibling_alias_result(self):
        def member(root):
            c=root.find('Controller');members=E.SubElement(E.SubElement(c.find('DataTypes'),'DataType',Name='Packet',Family='NoFamily',Class='User'),'Members')
            E.SubElement(members,'Member',Name='Samples',DataType='REAL',Dimension='4')
            E.SubElement(members,'Member',Name='Mean',DataType='REAL',Dimension='0')
            tags=c.find('Tags');obj=E.SubElement(E.SubElement(E.SubElement(tags,'Tag',Name='Packet1',DataType='Packet',TagType='Base'),'Data',Format='Decorated'),'Structure',DataType='Packet')
            arr=E.SubElement(obj,'ArrayMember',Name='Samples',DataType='REAL',Dimensions='4')
            for i,v in enumerate((2,4,6,8)):E.SubElement(arr,'Element',Index=f'[{i}]',Value=str(v))
            E.SubElement(obj,'DataValueMember',Name='Mean',DataType='REAL',Value='0')
            E.SubElement(tags,'Tag',Name='MeanAlias',TagType='Alias',DataType='REAL',AliasFor='Packet1.Mean')
        e=self.checked(['AVE(Packet1.Samples[0],0,MeanAlias,Ctl,?,?);'],mutate=member);e.step()
        self.assertEqual(e.memory.read('Packet1.Mean'),5.0)
        e=self.checked(['AVE(Packet1.Samples[0],0,MeanAlias,Ctl,?,?);'],length=5,mutate=member)
        e.step()
        self.assertEqual(e.memory.read('Packet1.Mean'),0)
        self.assertEqual(e.memory.read('Packet1.Samples'),[2,4,6,8])
        self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],
                         [True,False,True,4])

    def test_st_calls_remain_unavailable(self):
        for text in ('AVE(Queue[0],0,Result,Ctl);','STD(Queue[0],0,Result,Ctl);'):
            def st(root):
                routine=root.find('./Controller/Programs/Program/Routines/Routine')
                routine.set('Type','ST');routine.remove(routine.find('RLLContent'))
                E.SubElement(E.SubElement(routine,'STContent'),'Line',Number='0').text=text
            self.assertTrue(self.engine([],mutate=st).blockers)

    def test_profile_and_report_expose_remaining_forms(self):
        def old(root):root.find('Controller').set('ProcessorType','1756-L75')
        self.assertTrue(self.engine(['AVE(Queue[0],0,Result,Ctl,?,?);'],mutate=old).blockers)
        e=self.checked(['AVE(Queue[0],0,Result,Ctl,?,?);']);report=e.report()['array_statistics']
        self.assertEqual(report['instructions'],['AVE','STD']);self.assertFalse(report['native_math_status'])
        self.assertIn('N-1',report['calculation'])


    def test_bundled_stats_lab_uses_independent_control_and_dimensions(self):
        from pathlib import Path
        from logixlab.model import Project
        from logixlab.runtime import Engine
        from logixlab.server import SAMPLES
        self.assertIn('StatsLab',SAMPLES)
        e=Engine(Project(Path(__file__).resolve().parents[1]/'samples/StatsLab.L5X'))
        self.assertEqual(e.blockers,[]);e.step();e.memory.write('Calculate',True);e.step()
        for tag,value in dict(Average=5.0,ColumnMean=7.0,RowMean=10.0,Ready=True).items():
            self.assertEqual(e.memory.read(tag),value,tag)
        self.assertAlmostEqual(e.memory.read('Deviation'),2.581988897,places=6)
        self.assertEqual(e.memory.read('Values[4]'),999)


if __name__=='__main__':unittest.main()
