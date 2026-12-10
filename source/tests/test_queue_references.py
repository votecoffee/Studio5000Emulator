"""Aliases and bounded indirect starts for ladder shifts and FIFO/LIFO."""
import copy
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as E

import test_control_operations as controls
import test_fifo_records as records
from logixlab.control_operations import UnloadExtentError
from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


def scalar(parent,name,dtype,value):
    tag=E.SubElement(parent,'Tag',Name=name,DataType=dtype,TagType='Base')
    E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType=dtype,Value=str(value))


class QueueReferenceTests(unittest.TestCase):
    setUp=controls.ControlOperationTests.setUp

    def engine(self,rungs,*,mutate=None,**kwargs):
        def refs(root):
            tags=root.find('./Controller/Tags');scalar(tags,'Index','DINT',1)
            dtype=tags.find('Tag[@Name="Queue"]').get('DataType')
            for name,target in (('QueueAlias','Queue[1]'),('BitAlias','Words[1]'),('AliasChain','QueueAlias')):
                E.SubElement(tags,'Tag',Name=name,DataType='DINT' if name=='BitAlias' else dtype,TagType='Alias',AliasFor=target)
            if mutate:mutate(root)
        return controls.ControlOperationTests.engine(self,rungs,mutate=refs,**kwargs)

    def checked(self,*args,**kwargs):
        e=self.engine(*args,**kwargs);self.assertEqual(e.blockers,[]);return e

    def snapshot(self,e):
        return copy.deepcopy((e.memory.values,e.memory.frames,e.scan_count,e.time_ms,e.scheduler_description(),e.trace,e.last_timer))

    def paired(self,*,start='Queue[Index]',stack=False,queue=(101,0,0,0,999),**kwargs):
        load,unload=('LFL','LFU') if stack else ('FFL','FFU')
        return self.checked([f'XIC(StartPB){load}(Incoming,{start},Ctl,?,?);',f'XIC(PartSensor){unload}({start},Outgoing,Ctl,?,?);'],length=3,queue=queue,**kwargs)

    def pulse(self,e,gate,value=None):
        e.memory.write(gate,False);e.step()
        if value is not None:e.memory.write('Incoming',value)
        e.memory.write(gate,True);e.step()

    def test_loaders_select_one_high_slot_and_skip_dormant_queue_snapshots(self):
        for name in ('FFL', 'LFL'):
            with self.subTest(name=name):
                e = self.checked([f'XIC(StartPB){name}(Incoming,AliasChain,Ctl,?,?);'],
                                 length=4095, position=4094, queue=(101,) + (0,) * 4095)
                with patch.object(e.memory, '_remember', wraps=e.memory._remember) as remember:
                    e.step()
                self.assertNotIn('queue', [call.args[0] for call in remember.call_args_list])
                e.memory.write('StartPB', True)
                with patch.object(e.memory, 'region', wraps=e.memory.region) as region:
                    e.step()
                windows = [(call.args[1], call.kwargs.get('offset'))
                           for call in region.call_args_list if call.args[1]]
                self.assertEqual(windows, [(1, 4094)])
                self.assertEqual(e.memory.read('Queue[4095]'), 11)
                self.assertEqual(e.memory.read('Queue[4094]'), 0)
                self.assertEqual(e.memory.read('Queue[0]'), 101)
                self.assertEqual(e.memory.read('Ctl.POS'), 4095)
                self.assertTrue(e.memory.read('Ctl.DN'))
                with patch.object(e.memory, '_remember', wraps=e.memory._remember) as remember:
                    e.step()
                self.assertNotIn('queue', [call.args[0] for call in remember.call_args_list])

    def test_lfu_large_stack_checks_length_with_only_the_reached_slot_path(self):
        e = self.checked(['XIC(PartSensor)LFU(AliasChain,Outgoing,Ctl,?,?);'],
                         length=4095, position=2048,
                         queue=(101,) + (0,) * 2047 + (1729, 42) + (0,) * 2046)
        e.memory.values['queue'][-1] = None
        e.step()
        e.memory.write('PartSensor', True)
        with patch.object(e.memory, 'region', wraps=e.memory.region) as region:
            e.step()
        windows = [call for call in region.call_args_list if 'minimum_extent' in call.kwargs]
        self.assertEqual([(call.args[1], call.kwargs['offset'], call.kwargs['minimum_extent'])
                          for call in windows], [(1, 2047, 4095)])
        self.assertEqual(e.memory.read('Outgoing'), 1729)
        self.assertEqual(e.memory.read('Queue[2048]'), 0)
        self.assertEqual(e.memory.read('Queue[2049]'), 42)
        self.assertEqual(e.memory.read('Ctl.POS'), 2047)
        self.assertIsNone(e.memory.values['queue'][-1])

    def test_empty_unloads_check_length_without_building_any_slot_paths(self):
        for name in ('FFU', 'LFU'):
            e = self.checked([f'XIC(PartSensor){name}(Queue[Index],Outgoing,Ctl,?,?);'],
                             length=3, position=0, queue=(101, 11, 22, 33))
            e.step()
            e.memory.write('PartSensor', True)
            e.memory.write('Index', 2)
            before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'LEN exceeds') as fault:
                e.step()
            self.assertIsInstance(fault.exception.__cause__, UnloadExtentError)
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('Index', 1)
            with patch.object(e.memory, 'region', wraps=e.memory.region) as region:
                e.step()
            windows = [call for call in region.call_args_list if 'minimum_extent' in call.kwargs]
            self.assertEqual([(call.args[1], call.kwargs['offset'], call.kwargs['minimum_extent'])
                              for call in windows], [(0, 0, 3)])
            self.assertEqual(e.memory.read('Outgoing'), 0)
            self.assertEqual(e.memory.read('Queue'), [101, 11, 22, 33])
            self.assertTrue(e.memory.read('Ctl.EM'))

    def test_fifo_alias_chain_and_indirect_start_keep_guard_elements(self):
        for start in ('Queue[Index]','QueueAlias','AliasChain'):
            e=self.paired(start=start);e.step()
            for value in (11,22,33):self.pulse(e,'StartPB',value)
            self.assertEqual(e.memory.read('Queue'),[101,11,22,33,999]);self.assertTrue(e.memory.read('Ctl.DN'))
            e.memory.write('StartPB',False)
            for expected in (11,22,33):self.pulse(e,'PartSensor');self.assertEqual(e.memory.read('Outgoing'),expected)
            self.assertEqual(e.memory.read('Queue'),[101,0,0,0,999]);self.assertTrue(e.memory.read('Ctl.EM'))

    def test_lifo_alias_and_indirect_start_pop_in_reverse_order(self):
        for start in ('Queue[Index]','AliasChain'):
            e=self.paired(start=start,stack=True);e.step()
            for value in (11,22,33):self.pulse(e,'StartPB',value)
            e.memory.write('StartPB',False)
            for expected in (33,22,11):self.pulse(e,'PartSensor');self.assertEqual(e.memory.read('Outgoing'),expected)
            self.assertEqual(e.memory.read('Queue'),[101,0,0,0,999])

    def test_existing_numeric_payload_types_work_with_indirect_starts(self):
        for dtype in ('SINT','INT','DINT','REAL'):
            e=self.paired(dtype=dtype,queue=(101,0,0,0,99));e.step();self.pulse(e,'StartPB',12);e.memory.write('StartPB',False);self.pulse(e,'PartSensor')
            self.assertEqual(e.memory.read('Outgoing'),12);self.assertEqual(e.memory.read('Queue[0]'),101)

    def test_nonempty_fifo_uses_resolved_slots_for_the_full_length(self):
        e = self.checked(['XIC(PartSensor)FFU(QueueAlias,Outgoing,Ctl,?,?);'],
                         length=3, position=1, queue=(101, 15, 27, 39, 99))
        e.step()
        e.memory.write('PartSensor', True)
        with patch.object(e.memory, 'address', wraps=e.memory.address) as address:
            e.step()
        self.assertNotIn('queue', [call.args[0] for call in address.call_args_list])
        self.assertEqual(e.memory.read('Queue'), [101, 27, 39, 0, 99])
        self.assertEqual(e.memory.read('Outgoing'), 15)
        self.assertEqual(e.memory.read('Ctl.POS'), 0)

    @staticmethod
    def shared_queue_records(root):
        controller = root.find('Controller')
        dtype = E.SubElement(controller.find('DataTypes'), 'DataType', Name='QueueRecord',
                             Family='NoFamily', Class='User')
        fields = E.SubElement(dtype, 'Members')
        E.SubElement(fields, 'Member', Name='Slots', DataType='DINT', Dimension='4')
        E.SubElement(fields, 'Member', Name='Output', DataType='DINT', Dimension='0')
        tags = controller.find('Tags')
        scalar(tags, 'Bias', 'DINT', 0)
        tag = E.SubElement(tags, 'Tag', Name='QueueRecords', DataType='QueueRecord',
                           TagType='Base', Dimensions='2')
        data = E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'Array',
                            DataType='QueueRecord', Dimensions='2')
        for index, values in enumerate(((11, 0, 33, 444), (13, 14, 15, 555))):
            record = E.SubElement(E.SubElement(data, 'Element', Index=f'[{index}]'),
                                  'Structure', DataType='QueueRecord')
            slots = E.SubElement(record, 'ArrayMember', Name='Slots', DataType='DINT', Dimensions='4')
            for slot, value in enumerate(values):
                E.SubElement(slots, 'Element', Index=f'[{slot}]', Value=str(value))
            E.SubElement(record, 'DataValueMember', Name='Output', DataType='DINT', Value='99')
        E.SubElement(tags, 'Tag', Name='LocalOutput', TagType='Alias', AliasFor='QueueRecords[0].Output')
        E.SubElement(tags, 'Tag', Name='LiveOutput', TagType='Alias',
                     AliasFor='QueueRecords[QueueRecords[0].Slots[0]+Bias].Slots[3]')

    def test_unloads_write_same_record_sibling_and_empty_zero(self):
        for name in ('FFU', 'LFU'):
            for position, expected in ((1, 11), (0, 0)):
                with self.subTest(name=name, position=position):
                    e = self.checked([f'XIC(PartSensor){name}(QueueRecords[0].Slots[0],LocalOutput,Ctl,?,?);'],
                                     length=3, position=position, mutate=self.shared_queue_records)
                    self.pulse(e, 'PartSensor')
                    self.assertEqual(e.memory.read('QueueRecords[0].Output'), expected)
                    self.assertEqual(e.memory.read('QueueRecords[0].Slots[3]'), 444)
                    self.assertTrue(e.memory.read('Ctl.EM'))

    def test_unload_checks_output_after_moving_slots_and_rolls_back_overlap(self):
        for name in ('FFU', 'LFU'):
            with self.subTest(name=name):
                e = self.checked([f'XIC(PartSensor){name}(QueueRecords[0].Slots[0],LiveOutput,Ctl,?,?);'],
                                 length=3, position=1, mutate=self.shared_queue_records)
                e.step()
                e.memory.write('PartSensor', True)
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, 'selected queue array storage'):
                    e.step()
                self.assertEqual(self.snapshot(e), before)

                e.memory.write('Bias', 1)
                e.step()
                self.assertEqual(e.memory.read('QueueRecords[1].Slots[3]'), 11)
                self.assertEqual(e.memory.read('QueueRecords[0].Slots[3]'), 444)
                self.assertEqual(e.memory.read('Ctl.POS'), 0)

    def test_fixed_output_in_queue_still_blocks_preflight(self):
        logic = 'AFI()FFU(QueueRecords[0].Slots[0],QueueRecords[0].Slots[3],Ctl,?,?);'
        self.assertTrue(any('queue array storage' in reason for reason in
                            self.engine([logic], mutate=self.shared_queue_records).blockers))

    def test_shifts_alias_and_indirect_start_preserve_partial_word(self):
        for start in ('Words[Index]','BitAlias'):
            e=self.checked([f'BSL({start},Ctl,BitIn,?);'],words=(111,-2147483648,0x12345678,777));e.step()
            self.assertEqual(e.memory.read('Words'),[111,1,0x12345679,777]);self.assertFalse(e.memory.read('Ctl.UL'))
            e=self.checked([f'BSR({start},Ctl,BitIn,?);'],words=(111,1,0x12345679,777));e.step()
            self.assertEqual(e.memory.read('Words'),[111,-2147483648,0x12345679,777]);self.assertTrue(e.memory.read('Ctl.UL'))

    def test_index_expression_is_resolved_on_each_data_moving_edge(self):
        e=self.checked(['XIC(StartPB)BSL(Words[Index+1],Ctl,BitIn,?);'],length=1,words=(100,0,0,777))
        e.memory.write('Index',0);self.pulse(e,'StartPB');self.assertEqual(e.memory.read('Words'),[100,1,0,777])
        e.memory.write('Index',1);self.pulse(e,'StartPB');self.assertEqual(e.memory.read('Words'),[100,1,1,777])

    def test_false_and_held_shift_do_not_consume_invalid_or_unknown_start_index(self):
        e=self.checked(['XIC(StartPB)BSL(Words[Index],Ctl,BitIn,?);'],length=1,words=(100,0,0,777))
        e.memory.values['index']=None;e.step();e.memory.write('Index',1);e.memory.write('StartPB',True);e.step()
        e.memory.write('Index',999);e.step();self.assertEqual(e.memory.read('Words'),[100,1,0,777])
        e.memory.write('StartPB',False);e.step();e.memory.write('StartPB',True);before=self.snapshot(e)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(self.snapshot(e),before);self.assertFalse(e.memory.read('Ctl.EN'))
        e.memory.write('Index',2);e.step();self.assertEqual(e.memory.read('Words'),[100,1,1,777])

    def test_false_held_full_and_empty_queue_calls_skip_start_reads(self):
        e=self.paired();e.memory.write('Index',999);e.step();e.memory.write('Index',1);e.memory.write('StartPB',True);e.step()
        e.memory.write('Index',999);e.step();self.assertEqual(e.memory.read('Ctl.POS'),1)
        e.memory.write('StartPB',False);e.step();e.memory.write('StartPB',True);before=self.snapshot(e)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(self.snapshot(e),before);e.memory.write('Index',1);e.step();self.assertEqual(e.memory.read('Ctl.POS'),2)
        self.pulse(e,'StartPB',33);e.memory.write('Index',999);self.pulse(e,'StartPB',44);self.assertEqual(e.memory.read('Ctl.POS'),3)
        e.memory.write('StartPB',False);e.memory.write('Index',1)
        for _ in range(3):self.pulse(e,'PartSensor')
        # Empty unload still establishes a typed zero; its existing profile
        # resolves the configured region before selecting the empty case.
        e.memory.write('Index',999);e.memory.write('PartSensor',False);e.step();e.memory.write('PartSensor',True);before=self.snapshot(e)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(self.snapshot(e),before)

    def test_start_can_select_a_new_window_after_control_reset(self):
        e=self.paired();e.step();self.pulse(e,'StartPB',11);e.memory.write('StartPB',False);e.step()
        from logixlab.control_operations import reset
        reset(e.memory,'Ctl','MainProgram');e.memory.write('Index',2);e.memory.write('StartPB',True);e.step()
        self.assertEqual(e.memory.read('Queue'),[101,11,11,0,999]);self.assertEqual(e.memory.read('Ctl.POS'),1)

    def test_invalid_initial_dynamic_index_is_structural_until_first_edge(self):
        def invalid(root):root.find('./Controller/Tags/Tag[@Name="Index"]/Data/DataValue').set('Value','999')
        e=self.paired(mutate=invalid);e.step();self.assertEqual(e.memory.read('Ctl.POS'),0)
        e.memory.write('StartPB',True);before=self.snapshot(e)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(self.snapshot(e),before)

    def test_out_of_bounds_starts_and_load_slots_roll_back_earlier_writes(self):
        for index in (-1,4,5,2147483647):
            e=self.checked(['MOV(99,SpeedCommand);','XIC(StartPB)FFL(Incoming,Queue[Index],Ctl,?,?);'],length=3,queue=(101,0,0,0,999));e.step()
            e.memory.write('Index', index)
            e.memory.write('Ctl.POS', 1)
            e.memory.write('SpeedCommand', 17)
            e.memory.write('StartPB', True)
            before = self.snapshot(e)
            with self.assertRaises(ModelError):e.step()
            self.assertEqual(self.snapshot(e),before)

    def test_shift_and_queue_preserve_omitted_values_outside_or_inside_the_reached_window(self):
        e=self.checked(['BSL(Words[Index],Ctl,BitIn,?);'],words=(111,0,0,777));e.memory.values['words'][0]=None;e.step()
        self.assertIsNone(e.memory.values['words'][0]);self.assertEqual(e.memory.read('Words[1]'),1)
        e = self.paired()
        e.step()
        e.memory.values['queue'][2] = None
        e.memory.write('Ctl.POS', 3)
        e.memory.write('PartSensor', True)
        e.step()
        self.assertEqual(e.memory.read('Queue'), [101, None, 0, 0, 999])
        self.assertEqual(e.memory.read('Outgoing'), 0)
        self.assertEqual(e.memory.read('Ctl.POS'), 2)

    def test_program_local_alias_and_explicit_program_reference(self):
        def local(root):
            tags=root.find('./Controller/Programs/Program/Tags');scalar(tags,'LocalIndex','DINT',1)
            E.SubElement(tags,'Tag',Name='LocalAlias',TagType='Alias',DataType='DINT',AliasFor='Words[1]')
        for start in ('LocalAlias','Words[LocalIndex]','Program:MainProgram.LocalAlias'):
            e=self.checked([f'BSL({start},Ctl,BitIn,?);'],words=(111,0,0,777),mutate=local);e.step();self.assertEqual(e.memory.read('Words'),[111,1,0,777])

    def test_nested_udt_array_stays_inside_selected_member(self):
        def nested(root):
            c=root.find('Controller');m=E.SubElement(E.SubElement(c.find('DataTypes'),'DataType',Name='Window',Family='NoFamily',Class='User'),'Members')
            E.SubElement(m,'Member',Name='Data',DataType='DINT',Dimension='4');E.SubElement(m,'Member',Name='Guard',DataType='DINT',Dimension='0')
            obj=E.SubElement(E.SubElement(E.SubElement(c.find('Tags'),'Tag',Name='Window1',DataType='Window',TagType='Base'),'Data',Format='Decorated'),'Structure',DataType='Window')
            a=E.SubElement(obj,'ArrayMember',Name='Data',DataType='DINT',Dimensions='4')
            for i,v in enumerate((101,0,0,999)):E.SubElement(a,'Element',Index=f'[{i}]',Value=str(v))
            E.SubElement(obj,'DataValueMember',Name='Guard',DataType='DINT',Value='777')
        e=self.checked(['XIC(StartPB)FFL(Incoming,Window1.Data[Index],Ctl,?,?);'],length=2,mutate=nested);e.step();self.pulse(e,'StartPB')
        self.assertEqual(e.memory.read('Window1.Data'),[101,11,0,999]);self.assertEqual(e.memory.read('Window1.Guard'),777)
        e.memory.write('Ctl.LEN', 4)
        self.pulse(e, 'StartPB', 22)
        self.assertEqual(e.memory.read('Window1.Data'), [101, 11, 22, 999])
        e.memory.write('Ctl.POS', 3)
        e.memory.write('StartPB', False)
        e.step()
        e.memory.write('StartPB', True)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'load position exceeds the array boundary'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        self.assertEqual(e.memory.read('Window1.Guard'), 777)

    def test_multidimensional_indirect_start_uses_existing_flat_region(self):
        def dimensions(root):
            tag=root.find('./Controller/Tags/Tag[@Name="Queue"]');tag.set('Dimensions','2,3');a=tag.find('./Data/Array');a.clear();a.attrib.update(DataType='DINT',Dimensions='2,3')
            for index,value in (((0,0),101),((0,1),102),((0,2),0),((1,0),0),((1,1),0),((1,2),999)):
                E.SubElement(a,'Element',Index='['+','.join(map(str,index))+']',Value=str(value))
        for stack in (False, True):
            e=self.paired(start='Queue[0,Index+1]',stack=stack,mutate=dimensions);e.step()
            for value in (11,22,33):self.pulse(e,'StartPB',value)
            self.assertEqual(e.memory.read('Queue'),[[101,102,11],[22,33,999]])
            if stack:
                e.memory.write('StartPB', False)
                self.pulse(e, 'PartSensor')
                self.assertEqual(e.memory.read('Outgoing'), 33)
                self.assertEqual(e.memory.read('Queue'), [[101, 102, 11], [22, 0, 999]])
                e.memory.write('PartSensor', False)
                e.step()
                e.memory.write('Ctl.LEN', 5)
                e.memory.write('PartSensor', True)
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, 'LEN exceeds') as fault:
                    e.step()
                self.assertIsInstance(fault.exception.__cause__, UnloadExtentError)
                self.assertEqual(self.snapshot(e), before)

    def test_scalar_members_of_record_arrays_are_not_flat_numeric_regions(self):
        def records(root):
            c=root.find('Controller');m=E.SubElement(E.SubElement(c.find('DataTypes'),'DataType',Name='Cell',Family='NoFamily',Class='User'),'Members')
            E.SubElement(m,'Member',Name='Word',DataType='DINT',Dimension='0')
            a=E.SubElement(E.SubElement(E.SubElement(c.find('Tags'),'Tag',Name='Cells',DataType='Cell',TagType='Base',Dimensions='2'),'Data',Format='Decorated'),'Array',DataType='Cell',Dimensions='2')
            for i in range(2):
                obj=E.SubElement(E.SubElement(a,'Element',Index=f'[{i}]'),'Structure',DataType='Cell');E.SubElement(obj,'DataValueMember',Name='Word',DataType='DINT',Value='0')
        for start in ('Cells[0].Word','Cells[Index].Word'):
            self.assertTrue(self.engine([f'FFL(Incoming,{start},Ctl,?,?);'],mutate=records).blockers)

    def test_constant_bases_scalar_aliases_bits_and_invalid_index_types_block(self):
        for name in ('Queue','Words'):
            def constant(root):root.find(f'./Controller/Tags/Tag[@Name="{name}"]').set('Constant','true')
            rung='FFL(Incoming,QueueAlias,Ctl,?,?);' if name=='Queue' else 'BSL(BitAlias,Ctl,BitIn,?);'
            self.assertTrue(self.engine([rung],mutate=constant).blockers)
        for start in ('Outgoing','Outgoing.0','Queue[BitIn]','Queue[1.0]','Queue[100]','Queue[Index MOD 2]'):
            self.assertTrue(self.engine([f'FFL(Incoming,{start},Ctl,?,?);']).blockers,start)
        for dtype in ('BOOL','REAL','LREAL'):
            def index(root):
                t=root.find('./Controller/Tags/Tag[@Name="Index"]');t.set('DataType',dtype);t.find('Data/DataValue').set('DataType',dtype)
            self.assertTrue(self.engine(['FFL(Incoming,Queue[Index],Ctl,?,?);'],mutate=index).blockers)

    def test_profile_gate_preserves_old_static_starts(self):
        for attr,value in (('MajorRev','34'),('ProcessorType','1756-L75'),('ProcessorType','5069-L340ERM')):
            def profile(root):root.find('Controller').set(attr,value)
            for start in ('QueueAlias','Queue[Index]'):
                self.assertTrue(self.engine([f'FFL(Incoming,{start},Ctl,?,?);'],mutate=profile).blockers)
            e=self.engine(['FFL(Incoming,Queue[0],Ctl,?,?);'],mutate=profile)
            from logixlab.control_operations import validate
            from logixlab.model import Op
            validate(e.memory,Op('FFL',['Incoming','Queue[0]','Ctl','?','?']),'MainProgram')

    def test_event_task_reference_fault_restores_scheduler_and_edge_state(self):
        def event(root):
            p=E.SubElement(root.find('./Controller/Programs'),'Program',Name='EventProgram',MainRoutineName='EventShift',Class='Standard',Disabled='false');E.SubElement(p,'Tags')
            content=E.SubElement(E.SubElement(E.SubElement(p,'Routines'),'Routine',Name='EventShift',Type='RLL'),'RLLContent')
            E.SubElement(E.SubElement(content,'Rung',Number='0',Type='N'),'Text').text='XIC(StartPB)BSL(Words[Index],Ctl,BitIn,?);'
            t=E.SubElement(root.find('./Controller/Tasks'),'Task',Name='ShiftEvent',Type='EVENT',Priority='1',Watchdog='500',Class='Standard',InhibitTask='false');E.SubElement(t,'EventInfo',EventTrigger='EVENT Instruction Only',EnableTimeout='false');E.SubElement(E.SubElement(t,'ScheduledPrograms'),'ScheduledProgram',Name='EventProgram')
        e=self.checked(['EVENT(ShiftEvent);'],length=1,words=(100,0,0,777),mutate=event);e.step();self.pulse(e,'StartPB');self.assertEqual(e.memory.read('Words[1]'),1)
        e.memory.write('StartPB',False);e.step();e.memory.write('Index',999);e.memory.write('StartPB',True);before=self.snapshot(e)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(self.snapshot(e),before)

    def test_separate_file_consumers_stay_static_and_unbound_aoi_frames_are_rejected(self):
        e=self.checked(['NOP();'])
        from logixlab import control_operations as impl
        for start in ('QueueAlias','Queue[Index]'):
            with self.assertRaises(ModelError):impl.array_region(e.memory,start,1,'MainProgram')
        e.memory.frames['@test']={}
        with self.assertRaisesRegex(ModelError,'AOI'):impl.starting_array(e.memory,'Queue[0]','@test')

    def test_record_and_custom_string_aliases_preserve_payloads_and_guards(self):
        def refs(root):
            tags=root.find('./Controller/Tags');scalar(tags,'RecordIndex','DINT',0)
            for name,dtype,target in (('PartAlias','PartRecord','PartQueue[0]'),('TextAlias','LabelText','TextQueue[0]')):
                E.SubElement(tags,'Tag',Name=name,DataType=dtype,TagType='Alias',AliasFor=target)
        e=records.RecordQueueTests.engine(self,['XIC(LoadPart)FFL(IncomingPart,PartQueue[RecordIndex],PartControl,?,?);','XIC(UnloadPart)FFU(PartAlias,OutgoingPart,PartControl,?,?);',
                                               'XIC(LoadText)FFL(IncomingText,TextAlias,TextControl,?,?);','XIC(UnloadText)FFU(TextQueue[RecordIndex],OutgoingText,TextControl,?,?);'],mutate=refs)
        self.assertEqual(e.blockers,[]);e.step();e.memory.write('IncomingPart.Lot',9007199254740993);e.memory.values['incomingpart']['Readings'][1]=None
        value=copy.deepcopy(e.memory.read('IncomingPart'));text=copy.deepcopy(e.memory.read('IncomingText'))
        for tag in ('LoadPart','LoadText'):e.memory.write(tag,True)
        e.step()
        for tag in ('LoadPart','LoadText'):e.memory.write(tag,False)
        for tag in ('UnloadPart','UnloadText'):e.memory.write(tag,True)
        e.step();self.assertEqual(e.memory.read('OutgoingPart'),value);self.assertEqual(e.memory.read('OutgoingText'),text)
        self.assertEqual(e.memory.read('PartQueue[3].Id'),999);self.assertEqual(e.memory.string('TextQueue[3]'),'KEEP')

    def test_periodic_routine_harness_run_entry_and_budget(self):
        path=Path(__file__).resolve().parents[1]/'samples/QueueReferenceLab.L5X'
        xml=E.parse(path).getroot();task=xml.find('./Controller/Tasks/Task');task.set('Type','Periodic');task.set('Rate','10')
        p=Path(self.tmp.name)/'periodic.L5X';E.ElementTree(xml).write(p,encoding='utf8')
        for e in (Engine(Project(p)),Engine(Project(path),mode='routine',routine='MainProgram/MainRoutine')):
            self.assertEqual(e.blockers,[]);e.step(10);e.memory.write('Load',True);e.step(10);self.assertEqual(e.memory.read('Buffer[1]'),11)
            e.enter_run();e.step(10);self.assertEqual(e.memory.read('QueueControl.POS'),1)
        e=Engine(Project(path));e.step();e.memory.write('Load',True);e.instruction_limit=2;before=self.snapshot(e)
        with self.assertRaisesRegex(ModelError,'budget'):e.step()
        self.assertEqual(self.snapshot(e),before)

    def test_late_fault_rolls_back_queue_shift_and_edge_latches_then_retry(self):
        e=Engine(Project(Path(__file__).resolve().parents[1]/'samples/QueueReferenceLab.L5X'));self.assertEqual(e.blockers,[]);e.step()
        for tag in ('Load','Push','ShiftLeft'):e.memory.write(tag,True)
        e.memory.write('FaultDivisor',0);before=self.snapshot(e)
        with self.assertRaisesRegex(ModelError,'zero'):e.step()
        self.assertEqual(self.snapshot(e),before);e.memory.write('FaultDivisor',1);e.step()
        self.assertEqual(e.memory.read('Buffer[1]'),11);self.assertEqual(e.memory.read('Stack[1]'),11);self.assertEqual(e.memory.read('Bits[1]'),1)

    def test_report_and_bundled_ladder_only_lab(self):
        from logixlab.server import SAMPLES
        self.assertIn('QueueReferenceLab',SAMPLES);e=Engine(Project(Path(__file__).resolve().parents[1]/'samples/QueueReferenceLab.L5X'));self.assertEqual(e.blockers,[])
        self.assertEqual({r.kind for r in e.project.routines.values()},{'RLL'});e.step();self.assertEqual(e.memory.read('Steps'),1)
        p=e.report()['control_operations'];self.assertIn('indirect',p['starting_references']);self.assertFalse(p['native_control_layout'])


if __name__=='__main__':unittest.main()
