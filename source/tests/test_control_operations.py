"""Logical CONTROL, transitional shifts, bounded FIFO pairs and member access."""
import copy
import struct
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as E

from logixlab.control_operations import FLAGS, ShiftExtentError, UnloadExtentError, default
from logixlab.model import BlockExtentError, ModelError, Project
from logixlab.runtime import Engine

SAMPLES = Path(__file__).resolve().parents[1] / 'samples'


def control_data(parent, length, position=0, **flags):
    obj=E.SubElement(parent,'Structure',DataType='CONTROL')
    for name,value in dict(default(),LEN=length,POS=position,**flags).items():
        E.SubElement(obj,'DataValueMember',Name=name,DataType='BOOL' if name in FLAGS else 'DINT',Value=str(int(value)))
    return obj


class ControlOperationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)

    def engine(self,rungs,*,length=33,position=0,words=(0,0,7),queue=(0,0,0,999),dtype='DINT',mutate=None):
        root=E.parse(SAMPLES/'ConveyorDemo.L5X').getroot();tags=root.find('./Controller/Tags')
        tag=E.SubElement(tags,'Tag',Name='Ctl',DataType='CONTROL',TagType='Base')
        control_data(E.SubElement(tag,'Data',Format='Decorated'),length,position)
        for name,kind,values in (('Words','DINT',words),('Queue',dtype,queue)):
            tag=E.SubElement(tags,'Tag',Name=name,DataType=kind,TagType='Base',Dimensions=str(len(values)))
            data=E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'Array',DataType=kind,Dimensions=str(len(values)))
            for i,value in enumerate(values):E.SubElement(data,'Element',Index=f'[{i}]',Value=str(value))
        for name,kind,value in (('Incoming',dtype,11),('Outgoing',dtype,99),('BitIn','BOOL',1)):
            tag=E.SubElement(tags,'Tag',Name=name,DataType=kind,TagType='Base')
            E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType=kind,Value=str(value))
        content=root.find('./Controller/Programs/Program/Routines/Routine/RLLContent');content.clear()
        for i,text in enumerate(rungs):E.SubElement(E.SubElement(content,'Rung',Number=str(i),Type='N'),'Text').text=text
        if mutate:mutate(root)
        path=Path(self.tmp.name)/'fixture.L5X';E.ElementTree(root).write(path,encoding='utf-8',xml_declaration=True)
        return Engine(Project(path))

    def checked(self,*args,**kwargs):
        e=self.engine(*args,**kwargs);self.assertEqual(e.blockers,[]);return e

    def test_control_schema_preserves_saved_values_and_member_types(self):
        e=self.checked(['NOP();'],length=47,position=8)
        self.assertEqual(e.memory.read('Ctl'),default()|dict(LEN=47,POS=8))
        self.assertNotIn('CONTROL',e.project.data_only_types)
        for name in FLAGS:self.assertEqual(e.memory.resolve('Ctl.'+name)[2],'BOOL')
        for name in ('LEN','POS'):self.assertEqual(e.memory.resolve('Ctl.'+name)[2],'DINT')

    def test_left_shift_crosses_words_preserves_partial_word_and_next_word(self):
        e=self.checked(['BSL(Words[0],Ctl,BitIn,?);'],words=(-2147483648,0x12345678,7))
        e.step();self.assertEqual(e.memory.read('Words'),[1,0x12345679,7])
        self.assertTrue(e.memory.read('Ctl.EN'));self.assertTrue(e.memory.read('Ctl.DN'))
        self.assertFalse(e.memory.read('Ctl.UL'));self.assertEqual(e.memory.read('Ctl.POS'),33)

    def test_right_shift_crosses_words_preserves_partial_word_and_next_word(self):
        e=self.checked(['BSR(Words[0],Ctl,BitIn,?);'],words=(1,0x12345679,7))
        e.step();self.assertEqual(e.memory.read('Words'),[-2147483648,0x12345679,7])
        self.assertTrue(e.memory.read('Ctl.UL'));self.assertEqual(e.memory.read('Ctl.POS'),33)

    def test_right_shift_crosses_nested_members_from_an_alias(self):
        import test_clipped_fills as fills

        engine = self.checked(['BSR(View,Ctl,BitIn,?);'], length=65,
                              mutate=fills.ClippedFillTests.nested_dint_record)
        memory = engine.memory
        memory.write('BitIn', False)
        expected = copy.deepcopy(memory.read('Packet1'))
        expected['Child']['Next'][1] = 77
        expected['Child']['Tail'] = -2147483565
        expected['Rows'][0]['Head'] = 206
        for _ in range(2):
            engine.step()
            self.assertEqual(memory.read('Packet1'), expected)
            self.assertEqual(memory.read('Ctl'), default() | dict(LEN=65, POS=65, EN=True, DN=True, UL=True))

    def test_right_shift_crosses_record_array_rows_from_a_live_index(self):
        import test_clipped_fills as fills

        engine = self.checked(['BSR(Packet1[0,SpeedCommand].Next[1],Ctl,BitIn,?);'], length=65,
                              mutate=lambda root: fills.ClippedFillTests.flat_dint_array(root, shape=(2, 2)))
        memory = engine.memory
        memory.write('SpeedCommand', 1)
        memory.write('BitIn', False)
        expected = copy.deepcopy(memory.read('Packet1'))
        expected[0][1]['Next'][1] = 77
        expected[0][1]['Tail'] = -2147483565
        expected[1][0]['Head'] = 206
        engine.step()
        self.assertEqual(memory.read('Packet1'), expected)

    def test_member_shift_rejects_left_crossing_and_mixed_right_crossing(self):
        import test_clipped_fills as fills

        def mixed_tail(root):
            fills.ClippedFillTests.nested_dint_record(root)
            tail = root.find(".//DataType[@Name='FlatDints']/Members/Member[@Name='Tail']")
            tail.set('DataType', 'REAL')
            packet = root.find(".//Tag[@Name='Packet1']")
            for value in packet.findall(".//Structure[@DataType='FlatDints']/DataValueMember[@Name='Tail']"):
                value.set('DataType', 'REAL')
            packet.find(".//StructureMember[@Name='Child']/DataValueMember[@Name='Tail']").set('DataType', 'REAL')

        cases = (
            ('BSL', fills.ClippedFillTests.nested_dint_record, ShiftExtentError),
            ('BSR', mixed_tail, BlockExtentError),
        )
        for instruction, configure, error_type in cases:
            with self.subTest(instruction=instruction):
                engine = self.checked([f'{instruction}(View,Ctl,BitIn,?);'], mutate=configure)
                before = copy.deepcopy(engine.memory.values)
                with self.assertRaises(ModelError) as fault:
                    engine.step()
                self.assertIs(type(fault.exception.__cause__), error_type)
                self.assertEqual(engine.memory.values, before)

    def test_shift_runs_once_per_edge_and_false_resets_status(self):
        e=self.checked(['XIC(StartPB)BSL(Words[0],Ctl,BitIn,?);'],length=8)
        e.memory.write('StartPB',True);e.step();self.assertEqual(e.memory.read('Words[0]'),1)
        e.step();self.assertEqual(e.memory.read('Words[0]'),1)
        e.memory.write('StartPB',False);e.step()
        self.assertFalse(e.memory.read('Ctl.EN'));self.assertFalse(e.memory.read('Ctl.DN'));self.assertEqual(e.memory.read('Ctl.POS'),0)
        e.memory.write('StartPB',True);e.step();self.assertEqual(e.memory.read('Words[0]'),3)

    def test_shift_prescan_clears_enable_done_error_position_but_retains_data_ul(self):
        def flags(root):
            obj=root.find('./Controller/Tags/Tag[@Name="Ctl"]/Data/Structure')
            for n in ('EN','DN','ER','UL'):obj.find(f'DataValueMember[@Name="{n}"]').set('Value','1')
        e=self.checked(['BSL(Words[0],Ctl,BitIn,?);'],length=8,position=5,words=(123,0,7),mutate=flags)
        self.assertEqual(e.memory.read('Words[0]'),123);self.assertTrue(e.memory.read('Ctl.UL'))
        self.assertEqual([e.memory.read('Ctl.'+n) for n in ('EN','DN','ER','POS')],[False,False,False,0])
        e.step();self.assertEqual(e.memory.read('Words[0]'),247)

    def test_shift_zero_and_negative_length_status_paths(self):
        for instruction in ('BSL','BSR'):
            e=self.checked([f'{instruction}(Words[0],Ctl,BitIn,?);'],length=0,words=(123,0,7))
            e.step();self.assertEqual(e.memory.read('Words[0]'),123)
            self.assertTrue(e.memory.read('Ctl.DN'));self.assertTrue(e.memory.read('Ctl.UL'));self.assertEqual(e.memory.read('Ctl.POS'),0)
            e=self.checked([f'{instruction}(Words[0],Ctl,BitIn,?);'],length=-3)
            e.memory.write('Ctl.POS',7);e.step()
            self.assertTrue(e.memory.read('Ctl.ER'));self.assertFalse(e.memory.read('Ctl.DN'));self.assertEqual(e.memory.read('Ctl.POS'),7)

    def test_shift_source_bit_from_array_uses_value_before_shift(self):
        e=self.checked(['BSL(Words[0],Ctl,Words[0].31,?);'],length=32,words=(-2147483648,17,7))
        e.step();self.assertEqual(e.memory.read('Words'),[1,17,7]);self.assertTrue(e.memory.read('Ctl.UL'))

    def test_shift_bounds_resource_limit_and_late_fault_roll_back_everything(self):
        for length, error_type in ((97, ShiftExtentError), (131073, ModelError)):
            e=self.checked(['BSL(Words[0],Ctl,BitIn,?);'],length=length);before=copy.deepcopy(e.memory.values)
            with self.assertRaises(ModelError) as fault:e.step()
            self.assertIs(type(fault.exception.__cause__), error_type)
            self.assertEqual(e.memory.values,before);self.assertEqual((e.scan_count,e.time_ms),(0,0))
        e=self.checked(['BSL(Words[0],Ctl,BitIn,?);','CPT(SpeedCommand,1/0);']);before=copy.deepcopy(e.memory.values)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(e.memory.values,before);self.assertEqual(e.scheduler_description()['tasks'][0]['executions'],0)

    def test_unknown_length_and_array_words_remain_unknown_on_failed_step(self):
        for name in ('Ctl.LEN','Words[0]'):
            e=self.checked(['BSL(Words[0],Ctl,BitIn,?);'])
            if name=='Ctl.LEN':e.memory.values['ctl']['LEN']=None
            else:e.memory.values['words'][0]=None
            before=copy.deepcopy(e.memory.values)
            with self.assertRaisesRegex(ModelError,'unknown|Unknown'):e.step()
            self.assertEqual(e.memory.values,before)

    def test_res_control_retains_len_clears_all_flags_and_position(self):
        e=self.checked(['RES(Ctl);'],length=47,position=8)
        e.memory.values['ctl'].update(dict.fromkeys(FLAGS,True));e.step()
        self.assertEqual(e.memory.read('Ctl'),default()|dict(LEN=47))

    def test_false_res_retains_control_and_zero_fill_is_explicitly_bounded(self):
        e=self.checked(['AFI()RES(Ctl);'],length=47,position=8);before=copy.deepcopy(e.memory.read('Ctl'));e.step()
        self.assertEqual(e.memory.read('Ctl'),before)
        e=self.checked(['FLL(0,Ctl,1);'],length=47,position=8);e.step();self.assertEqual(e.memory.read('Ctl'),default())
        e=self.checked(['FLL(0,Ctl,1);']);e.memory.values['ctl']['EN']=None;e.step()
        self.assertIs(e.memory.read('Ctl.EN'),False)

    def paired(self,**kwargs):
        return self.checked(['XIC(StartPB)FFL(Incoming,Queue[0],Ctl,?,?);','XIC(PartSensor)FFU(Queue[0],Outgoing,Ctl,?,?);'],length=3,**kwargs)

    @staticmethod
    def pulse(e,tag,value=None):
        e.memory.write(tag,False);e.step()
        if value is not None:e.memory.write('Incoming',value)
        e.memory.write(tag,True);e.step()

    def test_fifo_prescan_prevents_first_scan_load_or_unload(self):
        def enable(root):
            for name in ('StartPB','PartSensor'):root.find(f'./Controller/Tags/Tag[@Name="{name}"]/Data/DataValue').set('Value','1')
        e=self.paired(mutate=enable);self.assertTrue(e.memory.read('Ctl.EN'));self.assertTrue(e.memory.read('Ctl.EU'))
        e.step();self.assertEqual(e.memory.read('Ctl.POS'),0);self.assertEqual(e.memory.read('Outgoing'),99)
        self.assertEqual(e.memory.read('Queue'),[0,0,0,999])

    def test_fifo_order_edges_full_empty_and_unused_elements(self):
        e=self.paired();e.step()
        for value in (11,22,33):self.pulse(e,'StartPB',value)
        self.assertEqual(e.memory.read('Queue'),[11,22,33,999]);self.assertEqual(e.memory.read('Ctl.POS'),3)
        self.assertTrue(e.memory.read('Ctl.DN'));self.assertFalse(e.memory.read('Ctl.EM'))
        self.pulse(e,'StartPB',44);self.assertEqual(e.memory.read('Queue'),[11,22,33,999])
        e.memory.write('StartPB',False)
        for value in (11,22,33):
            self.pulse(e,'PartSensor');self.assertEqual(e.memory.read('Outgoing'),value)
        self.assertEqual(e.memory.read('Ctl.POS'),0);self.assertTrue(e.memory.read('Ctl.EM'));self.assertFalse(e.memory.read('Ctl.DN'))
        self.assertEqual(e.memory.read('Queue'),[0,0,0,999])
        self.pulse(e,'PartSensor');self.assertEqual(e.memory.read('Outgoing'),0)

    def test_fifo_held_true_does_not_repeat_and_latches_are_independent(self):
        e=self.paired();e.step();e.memory.write('StartPB',True);e.step()
        e.step();self.assertEqual(e.memory.read('Ctl.POS'),1)
        e.memory.write('PartSensor',True);e.step();self.assertEqual(e.memory.read('Outgoing'),11)
        self.assertEqual(e.memory.read('Ctl.POS'),0);e.step();self.assertEqual(e.memory.read('Outgoing'),11)
        self.assertTrue(e.memory.read('Ctl.EN'));self.assertTrue(e.memory.read('Ctl.EU'))

    def test_fifo_same_scan_load_unload_obeys_rung_order(self):
        e=self.paired();e.step();e.memory.write('StartPB',True);e.memory.write('PartSensor',True);e.step()
        self.assertEqual(e.memory.read('Outgoing'),11);self.assertEqual(e.memory.read('Ctl.POS'),0)

    def test_fifo_selected_offset_region_stays_inside_array(self):
        e=self.checked(['XIC(StartPB)FFL(Incoming,Queue[1],Ctl,?,?);','XIC(PartSensor)FFU(Queue[1],Outgoing,Ctl,?,?);'],length=2,queue=(77,0,0,999))
        e.step();self.pulse(e,'StartPB',11);self.pulse(e,'StartPB',22);e.memory.write('StartPB',False)
        self.pulse(e,'PartSensor');self.assertEqual(e.memory.read('Outgoing'),11)
        self.assertEqual(e.memory.read('Queue'),[77,22,0,999])

    def test_fifo_numeric_types_keep_matching_declared_values(self):
        for dtype,value in (('SINT',-12),('INT',-1234),('DINT',123456),('REAL',1.25)):
            e=self.paired(dtype=dtype,queue=(0,0,0,0));e.step();self.pulse(e,'StartPB',value)
            e.memory.write('StartPB',False);self.pulse(e,'PartSensor');self.assertEqual(e.memory.read('Outgoing'),value)

    def test_fifo_invalid_length_or_negative_pos_sets_empty_and_done_without_io(self):
        for length,position in ((0,0),(-1,0),(3,-1)):
            e=self.checked(['XIC(StartPB)FFL(Incoming,Queue[0],Ctl,?,?);'],length=length,position=position)
            e.step();e.memory.write('StartPB',True);e.step()
            self.assertTrue(e.memory.read('Ctl.DN'));self.assertTrue(e.memory.read('Ctl.EM'))
            self.assertEqual(e.memory.read('Queue'),[0,0,0,999])

    def test_fifo_pos_beyond_len_and_array_bounds_faults_are_transactional(self):
        for length, position, processor in ((3, 4, '1756-L85E'), (5, 0, '1756-L75')):
            with self.subTest(processor=processor, length=length, position=position):
                def configure(root):
                    root.find('Controller').set('ProcessorType', processor)

                e = self.checked(['XIC(StartPB)FFL(Incoming,Queue[0],Ctl,?,?);'],
                                 length=length, position=position, mutate=configure)
                e.step()
                e.memory.write('StartPB', True)
                before = copy.deepcopy(e.memory.values)
                with self.assertRaises(ModelError):e.step()
                self.assertEqual(e.memory.values, before)

    def test_queue_work_limit_retains_the_model_error(self):
        for name, operands in (('FFL', 'Incoming,Queue[0]'), ('LFL', 'Incoming,Queue[0]'),
                               ('FFU', 'Queue[0],Outgoing'), ('LFU', 'Queue[0],Outgoing')):
            with self.subTest(name=name):
                e = self.checked([f'XIC(StartPB){name}({operands},Ctl,?,?);'], length=4097, position=1)
                e.step()
                e.memory.write('StartPB', True)
                before = copy.deepcopy(e.memory.values)
                with self.assertRaisesRegex(ModelError, '4096-element software limit') as fault:
                    e.step()
                self.assertIs(type(fault.exception.__cause__), ModelError)
                self.assertEqual(e.memory.values, before)

    def test_fifo_unload_unknown_data_rolls_back_prior_rungs_and_control(self):
        e=self.checked(['MOV(7,SpeedCommand);','XIC(PartSensor)FFU(Queue[0],Outgoing,Ctl,?,?);'],length=3,position=1)
        e.step();e.memory.values['queue'][1]=None;e.memory.write('PartSensor',True);before=copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError,'Unknown'):e.step()
        self.assertEqual(e.memory.values,before)

    def test_neutral_operands_types_and_source_control_overlap_stay_explicit(self):
        for text in ('BSL(Words[0],Ctl,BitIn,Incoming);','FFL(Incoming,Queue[0],Ctl,3,2147483648);',
                     'BSR(Words[0],Ctl,1,?);','BSL(Words[0],Ctl,Ctl.UL,?);','BSL(Incoming,Ctl,BitIn,?);',
                     'FFU(Queue[0],Queue[1],Ctl,?,?);',
                     'BSL(Words[0],SourceA,BitIn,?);','FFL(BitIn,Queue[0],Ctl,?,?);',
                     'BSL(Words[0],Words[0].0,BitIn,?);','BSL(BitIn,Ctl,BitIn,?);'):
            self.assertTrue(self.engine([text]).blockers,text)
        e=self.checked(['BSL(Queue[Incoming],Ctl,BitIn,?);']);before=copy.deepcopy(e.memory.values)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(e.memory.values,before)
        def constant(root):root.find('./Controller/Tags/Tag[@Name="Ctl"]').set('Constant','true')
        self.assertTrue(self.engine(['BSL(Words[0],Ctl,BitIn,?);'],mutate=constant).blockers)

    def test_literal_control_operands_bind_only_the_documented_fields(self):
        def add_diagnostic_tags(root):
            tags = root.find('./Controller/Tags')
            tag = E.SubElement(tags, 'Tag', Name='OtherCtl', DataType='CONTROL', TagType='Base')
            control_data(E.SubElement(tag, 'Data', Format='Decorated'), 17, 2)
            results = E.SubElement(tags, 'Tag', Name='DiagResults', DataType='DINT', TagType='Base', Dimensions='4')
            array = E.SubElement(E.SubElement(results, 'Data', Format='Decorated'), 'Array',
                                 DataType='DINT', Dimensions='4')
            for i in range(4):
                E.SubElement(array, 'Element', Index=f'[{i}]', Value='0')
            deviation = E.SubElement(tags, 'Tag', Name='Deviation', DataType='REAL', TagType='Base')
            E.SubElement(E.SubElement(deviation, 'Data', Format='Decorated'), 'DataValue',
                         DataType='REAL', Value='0')

        calls = (
            ('BSL(Words[0],Ctl,BitIn,3);', 1, (3, 2)),
            ('BSR(Words[0],Ctl,BitIn,3);', 1, (3, 2)),
            ('FFL(Incoming,Queue[0],Ctl,3,0);', 2, (3, 0)),
            ('FFU(Queue[0],Outgoing,Ctl,3,0);', 2, (3, 0)),
            ('LFL(Incoming,Queue[0],Ctl,3,0);', 2, (3, 0)),
            ('LFU(Queue[0],Outgoing,Ctl,3,0);', 2, (3, 0)),
            ('SQO(Queue[0],-1,Outgoing,Ctl,3,0);', 2, (3, 0)),
            ('SQI(Queue[0],-1,Incoming,Ctl,3,0);', 2, (3, 0)),
            ('SQL(Queue[0],Incoming,Ctl,3,0);', 2, (3, 0)),
            ('AVE(Queue[0],0,Outgoing,Ctl,3,0);', 2, (3, 0)),
            ('STD(Queue[0],0,Deviation,Ctl,3,0);', 2, (3, 0)),
            ('SRT(Queue[0],0,Ctl,3,0);', 2, (3, 0)),
            ('FAL(Ctl,3,0,ALL,Queue[Ctl.POS],Incoming);', 2, (3, 0)),
            ('FSC(Ctl,3,0,ALL,Queue[Ctl.POS]>Incoming);', 2, (3, 0)),
            ('FBC(Words[0],Queue[0],DiagResults[0],Ctl,40,0,OtherCtl,3,0);', 4, (40, 0)),
            ('DDT(Words[0],Queue[0],DiagResults[0],Ctl,40,0,OtherCtl,3,0);', 4, (40, 0)),
        )
        for text, replacements, expected in calls:
            with self.subTest(text=text):
                e = self.checked([text], length=19, position=2, mutate=add_diagnostic_tags)
                ctl = e.project.initial['ctl']
                self.assertEqual((ctl['LEN'], ctl['POS']), expected)
                other = e.project.initial['otherctl']
                self.assertEqual((other['LEN'], other['POS']), (3, 0) if replacements == 4 else (17, 2))
                rung = e.project.routines['mainprogram/mainroutine'].rungs[0]
                self.assertEqual(rung['text'], text)
                self.assertEqual(rung['nodes'][0].args.count('?'), replacements)

    def test_literal_queue_state_initializes_once_and_resets_with_a_fresh_image(self):
        def alias(root):
            E.SubElement(root.find('./Controller/Tags'), 'Tag', Name='QueueControl',
                         DataType='CONTROL', TagType='Alias', AliasFor='Ctl')

        e = self.checked([
            'XIC(StartPB)FFL(Incoming,Queue[0],QueueControl,2#11,8#1);',
            'XIC(PartSensor)FFU(Queue[0],Outgoing,CTL,3,?);',
        ], length=19, queue=(7, 0, 0, 999), mutate=alias)
        self.assertEqual((e.memory.read('Ctl.LEN'), e.memory.read('Ctl.POS')), (3, 1))
        e.memory.write('Ctl.LEN', 2)
        e.enter_run()
        e.step()
        e.memory.write('StartPB', True)
        e.step()
        e.step()
        self.assertEqual(e.memory.read('Queue'), [7, 11, 0, 999])
        self.assertEqual((e.memory.read('Ctl.LEN'), e.memory.read('Ctl.POS')), (2, 2))
        reset = Engine(e.project)
        self.assertEqual((reset.memory.read('Ctl.LEN'), reset.memory.read('Ctl.POS')), (3, 1))

    def test_conflict_or_invalid_second_control_preserves_all_saved_members(self):
        for rungs, error in (
            (['FFL(Incoming,Queue[0],Ctl,3,1);', 'FFU(Queue[0],Outgoing,CTL,?,2);'], 'Conflicting POS'),
            (['FBC(Words[0],Queue[0],DiagResults[0],Ctl,40,0,Missing,3,0);'], 'static backing tag'),
        ):
            with self.subTest(rungs=rungs):
                e = self.engine(rungs, length=19, position=2)
                self.assertTrue(any(error.casefold() in problem.casefold() for problem in e.blockers), e.blockers)
                ctl = e.project.initial['ctl']
                self.assertEqual((ctl['LEN'], ctl['POS']), (19, 2))

    def test_pending_literal_rung_leaves_the_saved_image_intact(self):
        def pending(root):
            root.find('.//RLLContent/Rung').set('Type', 'I')

        e = self.engine(['BSL(Words[0],Ctl,BitIn,3);'], length=19, mutate=pending)
        self.assertTrue(any('pending/test edit rung type' in problem for problem in e.blockers))
        self.assertEqual(e.project.initial['ctl']['LEN'], 19)

    def test_control_arrays_udt_members_alias_and_member_boundary(self):
        def record(root):
            members=E.SubElement(E.SubElement(root.find('./Controller/DataTypes'),'DataType',Name='ShiftRecord',Class='User',Family='NoFamily'),'Members')
            E.SubElement(members,'Member',Name='State',DataType='CONTROL',Dimension='0')
            E.SubElement(members,'Member',Name='Bits',DataType='DINT',Dimension='2')
            tag=E.SubElement(root.find('./Controller/Tags'),'Tag',Name='Record',DataType='ShiftRecord',TagType='Base')
            obj=E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'Structure',DataType='ShiftRecord')
            state=control_data(obj,33);state.tag='StructureMember';state.set('Name','State')
            array=E.SubElement(obj,'ArrayMember',Name='Bits',DataType='DINT',Dimensions='2')
            for i,value in enumerate((-2147483648,0)):E.SubElement(array,'Element',Index=f'[{i}]',Value=str(value))
            E.SubElement(root.find('./Controller/Tags'),'Tag',Name='ControlAlias',DataType='CONTROL',TagType='Alias',AliasFor='Record.State')
        e=self.checked(['BSL(Record.Bits[0],ControlAlias,BitIn,?);'],mutate=record);e.step()
        self.assertEqual(e.memory.read('Record.Bits'),[1,1]);self.assertEqual(e.memory.read('Record.State.POS'),33)
        for name, error in (('BSL', ShiftExtentError), ('BSR', BlockExtentError)):
            with self.subTest(name=name):
                e = self.checked([f'{name}(Record.Bits[0],ControlAlias,BitIn,?);'], mutate=record)
                e.memory.write('Record.State.LEN', 65)
                before = copy.deepcopy(e.memory.values)
                with self.assertRaises(ModelError) as fault:
                    e.step()
                self.assertIs(type(fault.exception.__cause__), error)
                self.assertEqual(e.memory.values, before)

        for name, error in (('FFU', BlockExtentError), ('LFU', UnloadExtentError)):
            with self.subTest(name=name):
                e = self.checked([f'XIC(StartPB){name}(Record.Bits[0],Outgoing,ControlAlias,?,?);'], mutate=record)
                e.step()
                e.memory.write('StartPB', True)
                e.memory.write('Record.State.POS', 1)
                before = copy.deepcopy(e.memory.values)
                with self.assertRaises(ModelError) as fault:
                    e.step()
                self.assertIs(type(fault.exception.__cause__), error)
                self.assertEqual(e.memory.values, before)

    def test_alias_start_array_is_supported_and_st_calls_remain_blocked(self):
        def alias(root):E.SubElement(root.find('./Controller/Tags'),'Tag',Name='ArrayAlias',DataType='DINT',TagType='Alias',AliasFor='Words[0]')
        e=self.checked(['BSL(ArrayAlias,Ctl,BitIn,?);'],mutate=alias);e.step();self.assertEqual(e.memory.read('Words[0]'),1)
        def structured(root):
            routine=root.find('./Controller/Programs/Program/Routines/Routine')
            routine.set('Type','ST');routine.remove(routine.find('RLLContent'))
            E.SubElement(E.SubElement(routine,'STContent'),'Line',Number='0').text='FFL(Incoming,Queue[0],Ctl,0,0);'
        self.assertTrue(self.engine([],mutate=structured).blockers)

    def test_control_array_element_retains_other_control_instances(self):
        def controls(root):
            tag=E.SubElement(root.find('./Controller/Tags'),'Tag',Name='States',DataType='CONTROL',TagType='Base',Dimensions='2')
            array=E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'Array',DataType='CONTROL',Dimensions='2')
            for i,length in enumerate((17,33)):control_data(E.SubElement(array,'Element',Index=f'[{i}]'),length)
        e=self.checked(['BSL(Words[0],States[1],BitIn,?);'],mutate=controls);e.step()
        self.assertEqual(e.memory.read('States[0]'),default()|dict(LEN=17))
        self.assertEqual(e.memory.read('States[1].POS'),33)

    def test_omitted_control_fields_remain_unknown_until_specific_initialization(self):
        def missing(root):
            obj=root.find('./Controller/Tags/Tag[@Name="Ctl"]/Data/Structure');obj.remove(obj.find('DataValueMember[@Name="FD"]'))
        e=self.checked(['NOP();'],mutate=missing)
        with self.assertRaisesRegex(ModelError,'Unknown'):e.memory.read('Ctl.FD')
        e=self.checked(['RES(Ctl);'],mutate=missing);e.step();self.assertIs(e.memory.read('Ctl.FD'),False)

    def test_full_control_wire_layout_withheld_but_atomic_members_readable(self):
        from logixlab.server import Application
        from logixlab.ethernetip import Endpoint, Session
        from test_ethernetip import request
        e=self.checked(['NOP();'],length=47,position=8)
        app=Application(Path(self.tmp.name)/'app');self.addCleanup(app.close);app.engine=e
        endpoint=Endpoint(app,0,True);self.addCleanup(endpoint.stop)
        session=Session(handle=1,generation=app.generation)
        reply=endpoint.router.handle(request(0x4c,'Ctl.LEN',struct.pack('<H',1)),session)
        self.assertEqual(reply[2],0);self.assertEqual(reply[-4:],struct.pack('<i',47))
        whole=endpoint.router.handle(request(0x4c,'Ctl',struct.pack('<H',1)),session)
        self.assertNotEqual(whole[2],0)
        self.assertFalse(e.report()['control_operations']['native_control_layout'])

    def test_bundled_control_lab_exposes_common_models_without_data_only_types(self):
        from logixlab.server import SAMPLES as names
        self.assertIn('ControlLab',names)
        e=Engine(Project(SAMPLES/'ControlLab.L5X'));self.assertEqual(e.blockers,[])
        self.assertEqual(e.project.data_only_types,set());e.step()
        e.memory.write('ShiftRight',True);e.step()
        self.assertEqual(e.memory.read('RightBits'),[-2147483648,0x12345679,999])
        self.assertTrue(e.memory.read('RightControl.UL'))

    def lifo_pair(self,**kwargs):
        return self.checked(['XIC(StartPB)LFL(Incoming,Queue[0],Ctl,?,?);','XIC(PartSensor)LFU(Queue[0],Outgoing,Ctl,?,?);'],length=3,**kwargs)

    def test_lifo_order_zeroes_popped_slot_without_shifting_and_rejects_full_push(self):
        e=self.lifo_pair();e.step()
        for value in (11,22,33):self.pulse(e,'StartPB',value)
        self.pulse(e,'StartPB',44);self.assertEqual(e.memory.read('Queue'),[11,22,33,999])
        e.memory.write('StartPB',False)
        for value in (33,22,11,0):
            self.pulse(e,'PartSensor');self.assertEqual(e.memory.read('Outgoing'),value)
        self.assertEqual(e.memory.read('Queue'),[0,0,0,999]);self.assertTrue(e.memory.read('Ctl.EM'))

    def test_lifo_pop_preserves_lower_and_unknown_inactive_elements(self):
        e=self.checked(['XIC(PartSensor)LFU(Queue[0],Outgoing,Ctl,?,?);'],length=3,position=2,queue=(11,22,0,999))
        e.step();e.memory.values['queue'][2]=None;self.pulse(e,'PartSensor')
        self.assertEqual(e.memory.read('Outgoing'),22);self.assertEqual(e.memory.read('Queue[0]'),11)
        self.assertIsNone(e.memory.values['queue'][2]);self.assertEqual(e.memory.read('Queue[1]'),0)

    def test_lifo_numeric_types_prescan_and_held_true_edges(self):
        for dtype,value in (('SINT',-12),('INT',-1234),('DINT',123456),('REAL',1.25)):
            e=self.lifo_pair(dtype=dtype,queue=(0,0,0,0));e.memory.write('StartPB',True);e.step()
            self.assertEqual(e.memory.read('Ctl.POS'),0)
            self.pulse(e,'StartPB',value);e.step();self.assertEqual(e.memory.read('Ctl.POS'),1)
            e.memory.write('StartPB',False);self.pulse(e,'PartSensor');e.step()
            self.assertEqual(e.memory.read('Outgoing'),value);self.assertEqual(e.memory.read('Ctl.POS'),0)

    def test_lifo_offset_bounds_and_unknown_top_are_transactional(self):
        e=self.checked(['XIC(PartSensor)LFU(Queue[1],Outgoing,Ctl,?,?);'],length=2,position=2,queue=(111,11,22,999))
        e.step();self.pulse(e,'PartSensor');self.assertEqual(e.memory.read('Queue'),[111,11,0,999])
        self.assertEqual(e.memory.read('Outgoing'),22)
        e=self.checked(['XIC(PartSensor)LFU(Queue[0],Outgoing,Ctl,?,?);'],length=3,position=1)
        e.step();e.memory.values['queue'][0]=None;e.memory.write('PartSensor',True);before=copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError,'Unknown'):e.step()
        self.assertEqual(e.memory.values,before)


if __name__=='__main__':unittest.main()
