"""Declared-schema zero FLL, unknown records, scoped windows and rollback."""
import copy
from itertools import product
import math
import struct
import unittest
from xml.etree import ElementTree as E

import test_clipped_fills as clipped
import test_runtime as fixtures
from logixlab.model import ModelError, unknown_shape


class AggregateFillTests(unittest.TestCase):
    setUp=fixtures.RuntimeTests.setUp

    @staticmethod
    def fields(root):
        types=root.find('./Controller/DataTypes');tags=root.find('./Controller/Tags')
        text=E.SubElement(E.SubElement(types,'DataType',Name='TinyText'),'Members')
        for name,dtype,size in [('LEN','DINT',0),('DATA','SINT',8)]:E.SubElement(text,'Member',Name=name,DataType=dtype,Dimension=str(size))
        cell=E.SubElement(E.SubElement(types,'DataType',Name='FillCell'),'Members')
        for name,dtype,size in [('Enabled','BOOL',0),('Count','DINT',0),('Measure','REAL',0),('Wide','LINT',0),('Bytes','SINT',4),('Flags','BOOL',3),('Timer','TIMER',0),('Counter','COUNTER',0),('State','CONTROL',0),('Text','TinyText',0)]:E.SubElement(cell,'Member',Name=name,DataType=dtype,Dimension=str(size))
        for name,value in [('Index',99),('SourceIndex',99)]:
            tag=E.SubElement(tags,'Tag',Name=name,DataType='DINT',TagType='Base');E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType='DINT',Value=str(value))
        for name,dtype in [('Records','FillCell'),('Timers','TIMER'),('Counters','COUNTER'),('Controls','CONTROL'),('Texts','STRING'),('CustomTexts','TinyText'),('Lengths','DINT'),('Zeros','DINT')]:
            tag=E.SubElement(tags,'Tag',Name=name,DataType=dtype,TagType='Base',Dimensions='3');array=E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'Array',DataType=dtype,Dimensions='3')
            if name=='Records':
                obj=E.SubElement(E.SubElement(array,'Element',Index='[2]'),'Structure',DataType=dtype)
                for field,kind,value in [('Enabled','BOOL',1),('Count','DINT',777),('Measure','REAL',1.25)]:E.SubElement(obj,'DataValueMember',Name=field,DataType=kind,Value=str(value))

    @staticmethod
    def mixed_record_array(root, shape=(2, 2)):
        clipped.ClippedFillTests.mixed_word_record(root)
        tags = root.find('Controller/Tags')
        tag = tags.find("Tag[@Name='Packet1']")
        dims = ','.join(map(str, shape))
        tag.set('Dimensions', dims)
        data = tag.find('Data')
        record = data.find('Structure')
        data.remove(record)
        array = E.SubElement(data, 'Array', DataType='Envelope', Dimensions=dims)
        indices = product(*(range(n) for n in shape))
        for i, coordinate in enumerate(indices):
            index = '[' + ','.join(map(str, coordinate)) + ']'
            element = E.SubElement(array, 'Element', Index=index)
            element.append(clipped.deepcopy_members(record, i * 1000))
        first = '[' + ','.join('0' for _ in shape) + ']'
        tags.find("Tag[@Name='View']").set('AliasFor', f'Packet1{first}.Child.Next[1]')
        E.SubElement(tags, 'Tag', Name='RecordAlias', TagType='Alias', AliasFor='Packet1')

    def engine(self,rungs,mutate=None):
        self.root=E.parse(fixtures.SAMPLE).getroot()
        def fields(root):
            self.fields(root)
            if mutate:mutate(root)
        return fixtures.RuntimeTests.engine(self,rungs,fields)

    def checked(self,*args,**kwargs):
        e=self.engine(*args,**kwargs);self.assertEqual(e.blockers,[]);self.assertFalse(e.memory.structural);return e

    @staticmethod
    def snapshot(e):return copy.deepcopy((e.memory.values,e.memory.frames,e.memory._resolved,e.addons.instances,e.scan_count,e.time_ms,e.scheduler_description(),e.trace,e.last_timer))

    @staticmethod
    def temporal_fill_field(root):
        members = root.find('Controller/DataTypes/DataType[@Name="FillCell"]/Members')
        E.SubElement(members, 'Member', Name='Stamp', DataType='DT', Dimension='0')

    @staticmethod
    def integral_fields(root):
        types=root.find('./Controller/DataTypes');tags=root.find('./Controller/Tags')
        leaf=E.SubElement(E.SubElement(types,'DataType',Name='MaskLeaf'),'Members')
        for name,dtype in [('Enabled','BOOL'),('Byte','SINT'),('Unsigned','UDINT'),('Big','ULINT')]:
            E.SubElement(leaf,'Member',Name=name,DataType=dtype,Dimension='0')
        cell=E.SubElement(E.SubElement(types,'DataType',Name='MaskCell'),'Members')
        for name,dtype,size in [('Count','DINT',0),('Wide','LINT',0),('Small','USINT',0),('Leaf','MaskLeaf',0),
                                ('Flags','BOOL',3),('Words','INT',2),('Timer','TIMER',0),('Counter','COUNTER',0),('State','CONTROL',0)]:
            E.SubElement(cell,'Member',Name=name,DataType=dtype,Dimension=str(size))
        tag=E.SubElement(tags,'Tag',Name='Masks',DataType='MaskCell',TagType='Base',Dimensions='3')
        E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'Array',DataType='MaskCell',Dimensions='3')

    def assert_mask_ones(self,obj):
        self.assertEqual((obj['Count'],obj['Wide'],obj['Small']),(-1,-1,255))
        self.assertEqual(obj['Leaf'],dict(Enabled=True,Byte=-1,Unsigned=2**32-1,Big=2**64-1))
        self.assertEqual(obj['Flags'],[True]*3)
        self.assertEqual(obj['Words'],[-1]*2)
        for name in ('Timer','Counter','State'):
            for value in obj[name].values():
                self.assertTrue(value) if type(value) is bool else self.assertEqual(value,-1)

    def assert_cell_zero(self,obj):
        self.assertIs(obj['Enabled'],False);self.assertIs(type(obj['Measure']),float);self.assertEqual(obj['Measure'],0.0)
        self.assertEqual((obj['Count'],obj['Wide']),(0,0));self.assertEqual(obj['Bytes'],[0]*4);self.assertTrue(all(value is False for value in obj['Flags']))
        self.assertEqual(obj['Timer'],dict(PRE=0,ACC=0,EN=False,TT=False,DN=False));self.assertIs(obj['Timer']['EN'],False)
        self.assertEqual(obj['Counter'],dict(PRE=0,ACC=0,CU=False,CD=False,DN=False,OV=False,UN=False));self.assertIs(obj['Counter']['CU'],False)
        self.assertIs(obj['State']['EM'],False);self.assertEqual(obj['Text'],dict(LEN=0,DATA=[0]*8))

    def test_unknown_nested_records_get_typed_zeros_and_guards_and_copies_are_independent(self):
        e=self.checked(['FLL(0,Records[0],2);']);guard=copy.deepcopy(e.memory.read('Records')[2]);e.step();rows=e.memory.read('Records')
        for obj in rows[:2]:self.assert_cell_zero(obj)
        self.assertEqual(rows[2],guard);self.assertIsNot(rows[0],rows[1]);e.memory.write('Records[0].Flags[0]',True);self.assertIs(e.memory.read('Records')[1]['Flags'][0],False)

    def test_all_five_basic_record_kinds_and_custom_strings_establish_unknowns(self):
        for name in ('Timers','Counters','Controls','Texts','CustomTexts'):
            e=self.checked([f'FLL(0,{name}[0],2);']);e.step();rows=e.memory.read(name)
            self.assertEqual(rows[0],rows[1]);self.assertIsNone(rows[2]['LEN' if name in ('Texts','CustomTexts') else 'ACC' if name in ('Timers','Counters') else 'LEN'])
            if name=='Controls':self.assertIs(rows[0]['EM'],False);self.assertIs(rows[0]['EN'],False)
            if name in ('Texts','CustomTexts'):self.assertEqual(e.memory.string(name+'[0]'),'');self.assertTrue(all(v==0 and type(v) is int for v in rows[0]['DATA']))
            if name=='Timers':self.assertIs(rows[0]['EN'],False)
            if name=='Counters':self.assertIs(rows[0]['CU'],False)

    def test_false_and_prescan_skip_unknown_lengths_source_values_and_live_indices(self):
        e = self.checked(['XIC(StartPB)FLL(Zeros[SourceIndex],Records[Index],Lengths[0]);'])
        memory = e.memory
        before = copy.deepcopy(memory.values)
        e.step()
        self.assertEqual(memory.values, before)
        memory.write('StartPB', True)
        for error, writes in [('Unknown', []), ('outside bounds', [('Lengths[0]', 1)]),
                              ('outside bounds', [('Index', 0)])]:
            for ref, value in writes:
                memory.write(ref, value)
            before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, error):
                e.step()
            self.assertEqual(self.snapshot(e), before)
        memory.values['sourceindex'] = None
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'Unknown.*SourceIndex'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        memory.write('SourceIndex', 0)
        memory.write('Records[0].Count', 123)
        e.step()
        self.assertIsNone(memory.read('Records[0]')['Count'])
        memory.write('Zeros[0]', 0)
        e.step()
        self.assert_cell_zero(memory.read('Records')[0])
        self.assertIsNone(memory.read('Records')[1]['Enabled'])

    def test_zero_length_resolves_destination_but_skips_invalid_unknown_source(self):
        e=self.checked(['FLL(Zeros[SourceIndex],Records[Index],0);']);before=self.snapshot(e)
        with self.assertRaisesRegex(ModelError,'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e),before);e.memory.write('Index',0);e.step();self.assertIsNone(e.memory.read('Records')[0]['Enabled']);self.assertEqual(e.memory.read('SourceIndex'),99)

    def test_source_tag_must_be_supported_only_when_positive_window_executes(self):
        def logical_record(root):
            members = root.find('Controller/DataTypes/DataType[@Name="FillCell"]/Members')
            E.SubElement(members, 'Member', Name='Loop', DataType='PID', Dimension='0')

        e = self.checked(['XIC(StartPB)FLL(Zeros[0],Records[0],1);'], logical_record)
        e.step()
        e.memory.write('StartPB', True)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'Unknown.*Zeros'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        e.memory.write('Zeros[0]', 7)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError,'integer zero or -1 only'):e.step()
        self.assertEqual(self.snapshot(e),before);e.memory.write('Zeros[0]',0);e.step();self.assert_cell_zero(e.memory.read('Records')[0])

    def test_length_and_overlapping_zero_source_are_captured_before_any_store(self):
        e=self.checked(['FLL(Records[0].Bytes[0],Records[0],Records[0].Count);']);e.memory.write('Records[0].Count',2);e.memory.write('Records[0].Bytes[0]',0);guard=copy.deepcopy(e.memory.read('Records')[2]);e.step()
        for obj in e.memory.read('Records')[:2]:self.assert_cell_zero(obj)
        self.assertEqual(e.memory.read('Records')[2],guard)

    def test_zeroed_timer_and_counter_can_be_consumed_as_typed_records(self):
        e = self.checked([
            'XIC(S:FS)FLL(0,Timers[0],1);', 'XIC(S:FS)FLL(0,Counters[0],1);',
            'TON(Timers[0],?,?);', 'CTU(Counters[0],?,?);',
        ])
        e.step()
        self.assertTrue(e.memory.read('Timers[0].TT'))
        self.assertFalse(e.memory.read('Timers[0].DN'))
        self.assertEqual(e.memory.read('Counters[0].ACC'), 1)
        self.assertTrue(e.memory.read('Counters[0].DN'))
        e.step()
        self.assertTrue(e.memory.read('Timers[0].DN'))
        self.assertEqual(e.memory.read('Counters[0].ACC'), 1)

    def test_static_and_dynamic_lengths_regions_and_budget_remain_bounded(self):
        for count in ('-1','100001','1.0','StartPB'):
            self.assertTrue(self.engine([f'AFI()FLL(0,Records[0],{count});']).blockers,count)
        e=self.checked(['MOV(99,SpeedCommand);','FLL(0,Records[Index],Lengths[0]);']);e.memory.write('Index',2);e.memory.write('Lengths[0]',2);e.step();self.assert_cell_zero(e.memory.read('Records')[2])
        e.memory.write('Index',0);e.memory.write('Lengths[0]',1);e.instruction_limit=10;before=self.snapshot(e)
        with self.assertRaisesRegex(ModelError,'scalar-member budget'):e.step()
        self.assertEqual(self.snapshot(e),before);e.instruction_limit=1000;e.step();self.assert_cell_zero(e.memory.read('Records')[0])

    def test_later_fault_restores_full_records_and_flags(self):
        e=self.checked(['FLL(0,Records[0],2);','CPT(SpeedCommand,1/SpeedSetpoint);']);e.memory.write('SpeedSetpoint',0);before=self.snapshot(e)
        with self.assertRaisesRegex(ModelError,'zero'):e.step()
        self.assertEqual(self.snapshot(e),before);e.memory.write('SpeedSetpoint',1);e.step();self.assert_cell_zero(e.memory.read('Records')[1])

    def test_alias_multidimensional_member_regions_and_constant_source(self):
        def setup(root):
            tags=root.find('./Controller/Tags');grid=E.SubElement(tags,'Tag',Name='Grid',DataType='FillCell',TagType='Base',Dimensions='2,2');E.SubElement(E.SubElement(grid,'Data',Format='Decorated'),'Array',DataType='FillCell',Dimensions='2,2')
            E.SubElement(root.find('./Controller/Programs/Program/Tags'),'Tag',Name='View',DataType='FillCell',TagType='Alias',AliasFor='Grid')
            source=E.SubElement(tags,'Tag',Name='ZeroConstant',DataType='DINT',TagType='Base',Constant='true');E.SubElement(E.SubElement(source,'Data',Format='Decorated'),'DataValue',DataType='DINT',Value='0')
        e=self.checked(['FLL(ZeroConstant,View[0,1],2);'],setup);e.step();self.assertIsNone(e.memory.read('Grid')[0][0]['Enabled']);self.assertIsNone(e.memory.read('Grid')[1][1]['Enabled']);self.assert_cell_zero(e.memory.read('Grid')[0][1]);self.assert_cell_zero(e.memory.read('Grid')[1][0]);self.assertEqual(e.memory.read('ZeroConstant'),0)

    @staticmethod
    def aoi_logic(root):
        c=root.find('Controller');tags=c.find('Tags')
        for name,value in [('EnabledA',1),('EnabledB',1),('IndexA',0),('IndexB',99)]:
            kind='BOOL' if name.startswith('Enabled') else 'DINT';tag=E.SubElement(tags,'Tag',Name=name,DataType=kind,TagType='Base');E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType=kind,Value=str(value))
        definition=E.SubElement(c.find('AddOnInstructionDefinitions'),'AddOnInstructionDefinition',Name='FillWorker',Class='Standard',ExecutePrescan='false',ExecutePostscan='false',ExecuteEnableInFalse='false');params=E.SubElement(definition,'Parameters')
        for name,dtype,usage,required,size in [('EnableIn','BOOL','Input','false',0),('EnableOut','BOOL','Output','false',0),('Buffer','FillCell','InOut','true',3),('Position','DINT','Input','true',0)]:
            p=E.SubElement(params,'Parameter',Name=name,DataType=dtype,TagType='Base',Usage=usage,Required=required,Visible=required)
            if size:p.set('Dimensions',str(size))
        E.SubElement(E.SubElement(definition,'LocalTags'),'LocalTag',Name='LocalCells',DataType='FillCell',Dimensions='2');content=E.SubElement(E.SubElement(E.SubElement(definition,'Routines'),'Routine',Name='Logic',Type='RLL'),'RLLContent')
        for i,text in enumerate(['FLL(0,Buffer[Position],1);','FLL(0,LocalCells[Position],1);']):E.SubElement(E.SubElement(content,'Rung',Number=str(i),Type='N'),'Text').text=text
        for name in ('First','Second'):
            obj=E.SubElement(E.SubElement(E.SubElement(tags,'Tag',Name=name,DataType='FillWorker',TagType='Base'),'Data',Format='Decorated'),'Structure',DataType='FillWorker')
            for field,kind,value in [('EnableIn','BOOL',0),('EnableOut','BOOL',0),('Position','DINT',0)]:E.SubElement(obj,'DataValueMember',Name=field,DataType=kind,Value=str(value))
            E.SubElement(obj,'ArrayMember',Name='LocalCells',DataType='FillCell',Dimensions='2')

    def test_aoi_local_and_inout_records_fill_independently_and_restore_bindings(self):
        e=self.checked(['XIC(EnabledA)FillWorker(First,Records,IndexA);','XIC(EnabledB)FillWorker(Second,Records,IndexB);'],self.aoi_logic);before=self.snapshot(e)
        with self.assertRaisesRegex(ModelError,'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e),before);e.memory.write('IndexB',1);e.step();self.assert_cell_zero(e.memory.read('First.LocalCells')[0]);self.assert_cell_zero(e.memory.read('Second.LocalCells')[1]);self.assertIsNone(e.memory.read('First.LocalCells')[1]['Enabled']);self.assertIsNone(e.memory.read('Second.LocalCells')[0]['Enabled'])
        e.memory.write('EnabledB',False);e.memory.write('IndexB',99);e.step();e.memory.write('EnabledB',True);e.memory.write('Records[0].Count',17);before=self.snapshot(e)
        with self.assertRaisesRegex(ModelError,'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e),before)

    @classmethod
    def scalar_inout_fill_logic(cls, root):
        cls.aoi_logic(root)
        definition = root.find('Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition[@Name="FillWorker"]')
        definition.find('Parameters/Parameter[@Name="Buffer"]').attrib.pop('Dimensions')
        definition.find('Routines/Routine/RLLContent/Rung/Text').text = 'FLL(3,Buffer,100000);'

    def test_aoi_scalar_record_fill_leaves_adjacent_array_elements_intact(self):
        engine = self.checked(['FillWorker(First,Records[1],0);'], self.scalar_inout_fill_logic)
        memory = engine.memory
        before = copy.deepcopy(memory.read('Records'))
        engine.step()
        self.assertEqual(memory.read('Records[1].Count'), 3)
        self.assertEqual(memory.read('Records[0]'), before[0])
        self.assertEqual(memory.read('Records[2]'), before[2])

    @classmethod
    def aoi_pattern_logic(cls, root):
        cls.aoi_logic(root)
        controller = root.find('Controller')
        definition = controller.find('AddOnInstructionDefinitions/AddOnInstructionDefinition[@Name="FillWorker"]')
        E.SubElement(definition.find('Parameters'), 'Parameter', Name='Pattern', DataType='DINT',
                     TagType='Base', Usage='Input', Required='true', Visible='true')
        rungs = definition.findall('Routines/Routine/RLLContent/Rung/Text')
        rungs[0].text = 'FLL(Pattern,Buffer[Position],100000);'
        rungs[1].text = 'FLL(Pattern,LocalCells[Position],100000);'
        tags = controller.find('Tags')
        other = copy.deepcopy(tags.find("Tag[@Name='Records']"))
        other.set('Name', 'OtherRecords')
        tags.append(other)

    def test_ladder_aoi_patterns_clip_bound_and_local_records_and_restore_failed_calls(self):
        engine = self.checked(['XIC(EnabledA)FillWorker(First,Records,IndexA,3);',
                               'XIC(EnabledB)FillWorker(Second,OtherRecords,IndexB,5);'],
                              self.aoi_pattern_logic)
        memory = engine.memory
        memory.write('IndexA', 1)
        memory.write('IndexB', 2)
        guards = {ref: copy.deepcopy(memory.read(ref)) for ref in ('Records[0]', 'First.LocalCells[0]')}
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)

        memory.write('IndexB', 0)
        engine.step()
        for ref, pattern in (('Records[1]', 3), ('Records[2]', 3), ('First.LocalCells[1]', 3),
                             ('OtherRecords[0]', 5), ('OtherRecords[2]', 5),
                             ('Second.LocalCells[0]', 5), ('Second.LocalCells[1]', 5)):
            with self.subTest(ref=ref):
                record = memory.read(ref)
                self.assertEqual(record['Count'], pattern)
                self.assertEqual(record['Text'], dict(LEN=pattern, DATA=[pattern, 0, 0, 0] * 2))
                self.assertEqual(record['Timer']['PRE'], pattern)
        self.assertEqual({ref: memory.read(ref) for ref in guards}, guards)
        memory.write('Second.LocalCells[0].Count', 149)
        self.assertEqual(memory.read('Second.LocalCells[1].Count'), 5)
        self.assertEqual(memory.read('OtherRecords[0].Count'), 5)

    @classmethod
    def aoi_member_fill_logic(cls, root):
        cls.aoi_pattern_logic(root)
        controller = root.find('Controller')
        tags = controller.find('Tags')
        definition = controller.find('AddOnInstructionDefinitions/AddOnInstructionDefinition[@Name="FillWorker"]')
        rungs = definition.findall('Routines/Routine/RLLContent/Rung/Text')
        rungs[0].text = 'FLL(Pattern,Buffer[Position].Count,100000);'
        rungs[1].text = 'FLL(Pattern,LocalCells[Position].Count,100000);'
        E.SubElement(definition.find('LocalTags'), 'LocalTag', Name='Guard', DataType='DINT')
        for instance in ('First', 'Second'):
            storage = tags.find(f'Tag[@Name="{instance}"]/Data/Structure')
            E.SubElement(storage, 'DataValueMember', Name='Guard', DataType='DINT', Value='93')

        schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name='EnvelopeType', Class='User')
        members = E.SubElement(schema, 'Members')
        E.SubElement(members, 'Member', Name='Rows', DataType='FillCell', Dimension='3')
        E.SubElement(members, 'Member', Name='Guard', DataType='DINT', Dimension='0')
        envelope = E.SubElement(tags, 'Tag', Name='Envelope', DataType='EnvelopeType', TagType='Base')
        data = E.SubElement(envelope, 'Data', Format='Decorated')
        value = E.SubElement(data, 'Structure', DataType='EnvelopeType')
        E.SubElement(value, 'ArrayMember', Name='Rows', DataType='FillCell', Dimensions='3')
        E.SubElement(value, 'DataValueMember', Name='Guard', DataType='DINT', Value='94')

    def test_ladder_aoi_member_spans_stop_at_the_bound_storage_and_restore_on_fault(self):
        engine = self.checked(['XIC(EnabledA)FillWorker(First,Envelope.Rows,IndexA,3);',
                               'XIC(EnabledB)FillWorker(Second,OtherRecords,IndexB,5);'],
                              self.aoi_member_fill_logic)
        memory = engine.memory
        memory.write('IndexA', 1)
        memory.write('IndexB', 2)
        memory.write('Envelope.Rows[1].Enabled', False)
        memory.write('First.LocalCells[1].Enabled', False)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)
        memory.write('IndexB', 1)
        engine.step()

        self.assertEqual(memory.read('Envelope.Guard'), 94)
        self.assertEqual(memory.read('First.Guard'), 93)
        self.assertEqual(memory.read('Second.Guard'), 93)
        self.assertIsNone(memory.read('Envelope.Rows[0]')['Count'])
        self.assertIsNone(memory.read('First.LocalCells[0]')['Count'])
        self.assertIs(memory.read('Envelope.Rows[1].Enabled'), False)
        self.assertIs(memory.read('First.LocalCells[1].Enabled'), False)
        self.assertIs(memory.read('Envelope.Rows[2].Enabled'), True)
        for ref, pattern in (('Envelope.Rows[1]', 3), ('Envelope.Rows[2]', 3), ('First.LocalCells[1]', 3),
                             ('OtherRecords[1]', 5), ('OtherRecords[2]', 5), ('Second.LocalCells[1]', 5)):
            with self.subTest(ref=ref):
                record = memory.read(ref)
                self.assertEqual(record['Count'], pattern)
                self.assertEqual(record['Text'], dict(LEN=pattern, DATA=[pattern, 0, 0, 0] * 2))
                self.assertEqual(record['Timer']['PRE'], pattern)

    def test_all_ones_nested_integral_records_clip_and_have_independent_storage(self):
        e=self.checked(['FLL(-1,Masks[1],100000);'],self.integral_fields)
        guard=copy.deepcopy(e.memory.read('Masks')[0])
        e.step()
        self.assertEqual(e.memory.read('Masks')[0],guard)
        self.assert_mask_ones(e.memory.read('Masks')[1])
        self.assert_mask_ones(e.memory.read('Masks')[2])
        e.memory.write('Masks[1].Count',42)
        self.assertEqual(e.memory.read('Masks[2].Count'),-1)

    def test_radix_sources_use_their_dint_byte_images_for_record_patterns(self):
        engine = self.checked([
            'FLL(16#ffff,Masks[0],1);',
            'FLL(16#ffff ffff,Masks[1],1);',
            'FLL(2#0000_0000,Records[1],8#0000 0001);',
        ], self.integral_fields)
        engine.step()
        short = engine.memory.read('Masks[0]')
        self.assertEqual(short['Timer'], dict(PRE=65535, ACC=65535, EN=False, TT=False, DN=False))
        self.assertEqual(short['Counter'], dict(PRE=65535, ACC=65535, CU=False, CD=False,
                                                 DN=False, OV=False, UN=False))
        self.assertEqual(short['State'], dict(LEN=65535, POS=65535, EN=False, EU=False, DN=False, EM=False,
                                               ER=False, UL=False, IN=False, FD=False))
        self.assert_mask_ones(engine.memory.read('Masks')[1])
        self.assert_cell_zero(engine.memory.read('Records')[1])

    def test_all_ones_basic_records_and_each_signed_source_width(self):
        for name in ('Timers','Counters','Controls'):
            e=self.checked([f'FLL(-1,{name}[0],1);'])
            e.step()
            for value in e.memory.read(name)[0].values():
                self.assertTrue(value) if type(value) is bool else self.assertEqual(value,-1)
        for dtype in ('SINT','INT','DINT'):
            def source(root):
                self.integral_fields(root)
                tag=E.SubElement(root.find('./Controller/Tags'),'Tag',Name='Pattern',DataType=dtype,TagType='Base')
                E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType=dtype,Value='-1')
            e=self.checked(['FLL(Pattern,Masks[0],1);'],source)
            e.step()
            self.assert_mask_ones(e.memory.read('Masks')[0])
            self.assertEqual(e.memory.read('Pattern'),-1)

    def test_all_ones_source_and_length_are_captured_before_overlapping_fill(self):
        e=self.checked(['FLL(Masks[0].Count,Masks[0],Masks[0].Leaf.Byte);'],self.integral_fields)
        e.memory.write('Masks[0].Count',-1)
        e.memory.write('Masks[0].Leaf.Byte',2)
        e.step()
        self.assert_mask_ones(e.memory.read('Masks')[0])
        self.assert_mask_ones(e.memory.read('Masks')[1])
        self.assertIsNone(e.memory.read('Masks')[2]['Count'])

    def test_all_ones_dynamic_source_stays_lazy_on_false_and_zero_length(self):
        e=self.checked(['XIC(StartPB)FLL(Zeros[SourceIndex],Masks[Index],Lengths[0]);'],self.integral_fields)
        e.step()
        e.memory.write('StartPB',True);e.memory.write('Index',0);e.memory.write('Lengths[0]',0)
        e.step()
        self.assertIsNone(e.memory.read('Masks')[0]['Count'])
        e.memory.write('SourceIndex',0);e.memory.write('Zeros[0]',-1);e.memory.write('Lengths[0]',1)
        e.step()
        self.assert_mask_ones(e.memory.read('Masks')[0])

    def test_whole_temporal_record_fill_checks_date_ranges_before_storing(self):
        e = self.checked(['MOV(71,SpeedCommand);', 'XIC(StartPB)FLL(Zeros[0],Records[0],2);'],
                         self.temporal_fill_field)
        memory = e.memory
        memory.write('Zeros[0]', -1)
        e.step()
        memory.write('StartPB', True)
        memory.write('SpeedCommand', 0)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'DT requires exact ticks'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        memory.write('Zeros[0]', 7)
        e.step()
        self.assertEqual([row['Stamp'] for row in memory.read('Records')], [0x0000000700000007] * 2 + [None])

    def test_whole_temporal_record_fill_clips_an_alias_and_propagates_omitted_patterns(self):
        from test_numeric_copy import NumericCopyTests

        e = self.checked(['FLL(Zeros[0],TimeView,100000);'], NumericCopyTests.temporal_records)
        memory = e.memory
        guard = copy.deepcopy(memory.read('TimeRows[0]'))
        e.step()
        self.assertEqual(memory.read('TimeRows[1]'), unknown_shape(guard))
        memory.write('Zeros[0]', 5)
        e.step()
        wide_ticks = 0x0000000500000005
        self.assertEqual(memory.read('TimeRows[1]'), {
            'Kind': 5, 'Samples': [5, 5], 'Elapsed': wide_ticks, 'Delay': wide_ticks,
            'Stamp': wide_ticks, 'StampNs': wide_ticks, 'Tail': 5,
        })
        self.assertEqual(memory.read('TimeRows[0]'), guard)

    def test_all_ones_budget_and_later_faults_restore_complete_records(self):
        e=self.checked(['FLL(-1,Masks[0],2);','CPT(SpeedCommand,1/SpeedSetpoint);'],self.integral_fields)
        e.memory.write('SpeedSetpoint',0);before=self.snapshot(e)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(self.snapshot(e),before)
        e.memory.write('SpeedSetpoint',1);e.instruction_limit=10;before=self.snapshot(e)
        with self.assertRaisesRegex(ModelError,'scalar-member budget'):e.step()
        self.assertEqual(self.snapshot(e),before)
        e.instruction_limit=1000;e.step();self.assert_mask_ones(e.memory.read('Masks')[0])

    def test_all_ones_aoi_local_and_inout_records_restore_bindings_after_failure(self):
        def worker(root):
            self.integral_fields(root);self.aoi_logic(root)
            definition=root.find('./Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition')
            definition.find('./Parameters/Parameter[@Name="Buffer"]').set('DataType','MaskCell')
            definition.find('./LocalTags/LocalTag[@Name="LocalCells"]').set('DataType','MaskCell')
            for text in definition.findall('./Routines/Routine/RLLContent/Rung/Text'):
                text.text=text.text.replace('FLL(0,','FLL(-1,')
            for tag in root.findall('./Controller/Tags/Tag'):
                if tag.get('DataType')=='FillWorker':tag.find('./Data/Structure/ArrayMember').set('DataType','MaskCell')
        e=self.checked(['XIC(EnabledA)FillWorker(First,Masks,IndexA);',
                        'XIC(EnabledB)FillWorker(Second,Masks,IndexB);'],worker)
        before=self.snapshot(e)
        with self.assertRaisesRegex(ModelError,'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e),before)
        e.memory.write('IndexB',1);e.step()
        self.assert_mask_ones(e.memory.read('First.LocalCells')[0])
        self.assert_mask_ones(e.memory.read('Second.LocalCells')[1])
        self.assertIsNone(e.memory.read('First.LocalCells')[1]['Count'])

    def test_whole_word_record_fills_dint_image_without_numeric_conversion(self):
        e = self.checked(['FLL(16#3F80_0000,Packet1,1);'],
                         clipped.ClippedFillTests.mixed_word_record)
        e.step()
        row = {'Head': 0x3f800000, 'Values': [0x3f800000] * 3,
               'Next': [1.0, 1.0], 'Tail': 0x3f800000}
        self.assertEqual(e.memory.read('Packet1'),
                         {'Lead': 0x3f800000, 'Child': row, 'Rows': [row, row], 'Tail': 0x3f800000})
        e.memory.write('Packet1.Rows[0].Values[0]', 1)
        self.assertEqual(e.memory.read('Packet1.Rows[1].Values[0]'), 0x3f800000)

    @staticmethod
    def real_pattern_record(root):
        from test_numeric_copy import tag

        clipped.ClippedFillTests.mixed_word_record(root)
        tags = root.find('Controller/Tags')
        tag(tags, 'Pattern', 'REAL', 1.0)
        tag(tags, 'FillBits', 'DINT', [99, 99, 99], dims=(3,))

    def test_whole_record_fill_preserves_stored_nonfinite_real_bits(self):
        for bits in (0x7f800000, 0xff812345):
            with self.subTest(bits=hex(bits)):
                engine = self.checked([
                    'COP(Zeros[0],Pattern,1);',
                    'FLL(Pattern,Packet1.Child,1);',
                    'FLL(Pattern,Packet1.Rows[1],100000);',
                    'COP(Packet1.Child.Next[0],FillBits[0],1);',
                    'COP(Packet1.Rows[1].Next[1],FillBits[1],1);',
                    'CPT(SpeedCommand,1/SpeedSetpoint);',
                ], self.real_pattern_record)
                memory = engine.memory
                signed = int.from_bytes(bits.to_bytes(4, 'little'), 'little', signed=True)
                memory.write('Zeros[0]', signed)
                memory.write('SpeedSetpoint', 0)
                before = self.snapshot(engine)
                with self.assertRaisesRegex(ModelError, 'divide by zero'):
                    engine.step()
                self.assertEqual(self.snapshot(engine), before)

                memory.write('SpeedSetpoint', 1)
                engine.step()
                self.assertEqual(memory.read('Packet1.Child.Values'), [bits] * 3)
                self.assertEqual(memory.read('Packet1.Rows[1].Values'), [bits] * 3)
                self.assertEqual(memory.read('Packet1.Tail'), signed)
                self.assertEqual(memory.read('Packet1.Rows[0].Head'), 207)
                self.assertEqual(memory.read('Packet1.Lead'), 1)
                self.assertEqual(memory.read('FillBits'), [signed, signed, 99])

    def test_whole_record_alias_captures_real_source_and_length_then_retries(self):
        e = self.checked([
            'FLL(Packet1[0,1].Child.Next[1],RecordAlias[0,Index],Packet1[0,1].Lead);',
            'CPT(SpeedCommand,1/SpeedSetpoint);',
        ], self.mixed_record_array)
        memory = e.memory
        memory.write('Index', 1)
        memory.write('Packet1[0,1].Child.Next[1]', -0.0)
        memory.write('Packet1[0,1].Lead', 2)
        memory.write('SpeedSetpoint', 0)
        memory.read('Packet1[0,1]')
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'zero'):
            e.step()
        self.assertEqual(self.snapshot(e), before)

        memory.write('SpeedSetpoint', 1)
        e.step()
        for address in ('Packet1[0,1]', 'Packet1[1,0]'):
            self.assertEqual(memory.read(f'{address}.Lead'), -2147483648)
            self.assertEqual(memory.read(f'{address}.Rows[1].Values'), [0x80000000] * 3)
            self.assertEqual(math.copysign(1, memory.read(f'{address}.Rows[1].Next[0]')), -1)
        self.assertEqual(memory.read('Packet1[0,0].Tail'), 999)
        self.assertEqual(memory.read('Packet1[1,1].Lead'), 3001)

    def test_whole_record_word_pattern_reaches_later_members_within_the_budget(self):
        e = self.checked(['FLL(-1,Packet1.Rows[1],100000);'],
                         clipped.ClippedFillTests.mixed_word_record)
        e.instruction_limit = 2
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'scalar-member budget'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        e.instruction_limit = 100000
        e.step()
        self.assertEqual(e.memory.read('Packet1.Rows[1].Values'), [0xffffffff] * 3)
        self.assertTrue(math.isnan(e.memory.read('Packet1.Rows[1].Next[0]')))
        self.assertEqual(e.memory.read('Packet1.Rows[1].Tail'), -1)
        self.assertEqual(e.memory.read('Packet1.Rows[0].Head'), 207)
        self.assertEqual(e.memory.read('Packet1.Tail'), -1)

    def test_whole_mixed_width_record_follows_the_source_pattern_across_fields(self):
        e = self.checked(['FLL(16#1234_5678,Packet,1);'], clipped.narrow_record)
        e.step()
        memory = e.memory
        self.assertEqual(memory.read('Packet.Lead'), 0x1234567812345678)
        self.assertEqual(memory.read('Packet.Cells[0].Header'), 0x78)
        self.assertEqual(memory.read('Packet.Cells[0].Code'), 0x56)
        self.assertEqual(memory.read('Packet.Cells[0].Status'), 0x1234)
        self.assertEqual(memory.read('Packet.Cells[1].Bytes'), [0x78, 0x56, 0x34, 0x12])
        self.assertEqual(memory.read('Packet.Cells[1].Words'), [0x5678, 0x1234])
        self.assertEqual(struct.pack('<d', memory.read('Packet.Cells[1].Double')),
                         bytes.fromhex('7856341278563412'))
        self.assertEqual(memory.read('Packet.Tail'), 0x1234567812345678)

    def test_whole_mixed_width_rows_capture_int_source_and_length_and_retry(self):
        def fixture(root):
            clipped.narrow_record(root)
            E.SubElement(root.find('Controller/Tags'), 'Tag', Name='RowsView',
                         TagType='Alias', AliasFor='Packet.Cells')

        e = self.checked([
            'FLL(Packet.Cells[0].Status,RowsView[Index],Packet.Cells[0].Marker);',
            'CPT(SpeedCommand,1/SpeedSetpoint);',
        ], fixture)
        memory = e.memory
        memory.write('Index', 0)
        memory.write('Packet.Cells[0].Status', 0x5678)
        memory.write('Packet.Cells[0].Marker', 2)
        memory.write('SpeedSetpoint', 0)
        memory.read('Packet')
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'zero'):
            e.step()
        self.assertEqual(self.snapshot(e), before)

        memory.write('SpeedSetpoint', 1)
        e.step()
        for index in range(2):
            self.assertEqual(memory.read(f'Packet.Cells[{index}].Bytes'), [0x78, 0x56] * 2)
            self.assertEqual(memory.read(f'Packet.Cells[{index}].Marker'), 0x56785678)
            self.assertEqual(memory.read(f'Packet.Cells[{index}].Words'), [0x5678] * 2)
        self.assertEqual(memory.read('Packet.Tail'), 999)

    def test_whole_mixed_width_sint_pattern_skips_dormant_indices_and_clips(self):
        e = self.checked(['FLL(Packet.Cells[0].Bytes[SourceIndex],Packet.Cells[1],Lengths[0]);'],
                         clipped.narrow_record)
        memory = e.memory
        memory.write('Lengths[0]', 0)
        e.step()
        self.assertEqual(memory.read('Packet.Cells[1].Marker'), 1777)

        memory.write('SourceIndex', 3)
        memory.write('Lengths[0]', 100000)
        e.step()
        self.assertEqual(memory.read('Packet.Cells[1].Status'), 0x0404)
        self.assertEqual(memory.read('Packet.Cells[1].Marker'), 0x04040404)
        self.assertEqual(struct.pack('<d', memory.read('Packet.Cells[1].Double')), bytes([4] * 8))
        self.assertEqual(memory.read('Packet.Cells[0].Marker'), 777)
        self.assertEqual(memory.read('Packet.Tail'), 0x0404040404040404)

    @staticmethod
    def timed_member_window(root):
        controller = root.find('Controller')
        types = controller.find('DataTypes')
        leaf = E.SubElement(E.SubElement(types, 'DataType', Name='FillWord', Class='User'), 'Members')
        E.SubElement(leaf, 'Member', Name='Value', DataType='DINT', Dimension='0')
        fields = E.SubElement(E.SubElement(types, 'DataType', Name='TimedEvent', Class='User'), 'Members')
        for name, kind, extent in (('Head', 'DINT', '0'), ('Rows', 'FillWord', '2'),
                                   ('Stamp', 'DT', '0'), ('Tail', 'DINT', '0')):
            E.SubElement(fields, 'Member', Name=name, DataType=kind, Dimension=extent)

        tags = controller.find('Tags')
        tag = E.SubElement(tags, 'Tag', Name='EventPacket', DataType='TimedEvent', TagType='Base')
        record = E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'Structure', DataType='TimedEvent')
        for name, kind, value in (('Head', 'DINT', '77'), ('Stamp', 'DT', '1767225600000001'),
                                  ('Tail', 'DINT', '99')):
            E.SubElement(record, 'DataValueMember', Name=name, DataType=kind, Value=value)
        rows = E.SubElement(record, 'ArrayMember', Name='Rows', DataType='FillWord', Dimensions='2')
        for index, value in enumerate(('111', '222')):
            row = E.SubElement(E.SubElement(rows, 'Element', Index=f'[{index}]'), 'Structure', DataType='FillWord')
            E.SubElement(row, 'DataValueMember', Name='Value', DataType='DINT', Value=value)
        E.SubElement(tags, 'Tag', Name='LastRow', TagType='Alias', AliasFor='EventPacket.Rows[1]')

    def test_whole_record_fill_counts_padding_and_preserves_unwritten_date_bytes(self):
        e = self.checked(['MOV(71,SpeedCommand);', 'FLL(Zeros[0],LastRow,Lengths[0]);'], self.timed_member_window)
        memory = e.memory
        memory.write('Lengths[0]', 4)
        memory.write('Zeros[0]', -1)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'DT requires exact ticks'):
            e.step()
        self.assertEqual(self.snapshot(e), before)

        memory.write('Lengths[0]', 3)
        memory.store('zeros', [0], None)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'omitted bytes in only part'):
            e.step()
        self.assertEqual(self.snapshot(e), before)

        memory.write('Zeros[0]', -1)
        e.step()
        self.assertEqual(memory.read('EventPacket'), {
            'Head': 77, 'Rows': [{'Value': 111}, {'Value': -1}],
            'Stamp': 1767225600000001 | 0xffffffff, 'Tail': 99,
        })
        memory.write('Lengths[0]', 100000)
        memory.write('Zeros[0]', 5)
        e.step()
        self.assertEqual(memory.read('EventPacket'), {
            'Head': 77, 'Rows': [{'Value': 111}, {'Value': 5}],
            'Stamp': 0x0000000500000005, 'Tail': 5,
        })

    def test_ladder_copy_from_custom_string_length_reaches_backing_bytes(self):
        e = self.checked(['COP(CustomTexts[0].LEN,Lengths[0],2);'])
        e.memory.write('CustomTexts[0]', 'ABCD')
        e.memory.write('Lengths[1]', 99)
        e.step()
        self.assertEqual(e.memory.read('Lengths[0]'), 4)
        self.assertEqual(e.memory.read('Lengths[1]'), 0x44434241)

    def test_whole_record_patterns_use_real_offsets_after_member_padding(self):
        def padded(root):
            clipped.narrow_record(root, padded='array end')

        for pattern in (0, 0x12345678):
            with self.subTest(pattern=pattern):
                engine = self.checked([f'FLL({pattern},Packet.Cells[0],1);'], padded)
                memory = engine.memory
                second = copy.deepcopy(memory.read('Packet.Cells[1]'))
                engine.step()
                cell = memory.read('Packet.Cells[0]')
                self.assertEqual(cell['Bytes'], [0x78, 0x56, 0x34] if pattern else [0, 0, 0])
                self.assertEqual(cell['ByteGuard'], pattern & 255)
                self.assertEqual(cell['Words'], [pattern & 0xffff, pattern >> 16])
                self.assertEqual(struct.pack('<d', cell['Double']), struct.pack('<II', pattern, pattern))
                self.assertEqual(memory.read('Packet.Cells[1]'), second)
                self.assertEqual(memory.read('Packet.Tail'), 999)

    def test_whole_packed_records_fill_sparse_bit_hosts_and_rollback(self):
        from test_numeric_copy import NumericCopyTests, tag

        def fixture(root):
            NumericCopyTests.hidden_bit_records(root, count=3)
            tag(root.find('Controller/Tags'), 'FillImage', 'SINT', [99] * 17, dims=(17,))

        engine = self.checked(['FLL(16#0400_0085,HostView,2);',
                               'COP(HostRows[2].Header,FillImage[0],16);',
                               'CPT(SpeedCommand,1/SpeedSetpoint);'], fixture)
        memory = engine.memory
        guard = copy.deepcopy(memory.read('HostRows[0]'))
        memory.write('SpeedSetpoint', 0)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'divide by zero'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)
        memory.write('SpeedSetpoint', 1)
        engine.step()
        filled = dict(Header=0x04000085, Count=0x0400, High=True, Ready=True, AuxActive=True, Tail=0x04000085)
        self.assertEqual(memory.read('HostRows'), [guard, filled, filled])
        self.assertEqual(memory.read('FillImage'),
                         [-123, 0, 0, 4, -127, None, 0, 4, 4, None, None, None, -123, 0, 0, 4, 99])
        memory.write('HostRows[1].Ready', False)
        self.assertIs(memory.read('HostRows[2].Ready'), True)

    def test_whole_packed_fill_maps_bits_above_the_first_byte_of_hidden_hosts(self):
        from test_numeric_copy import NumericCopyTests, tag

        def fixture(root):
            NumericCopyTests.wide_bit_records(root)
            tag(root.find('Controller/Tags'), 'FillImage', 'SINT', [99] * 17, dims=(17,))

        engine = self.checked(['FLL(16#C040_0001,HostView,1);', 'COP(HostView,FillImage[0],17);'], fixture)
        memory = engine.memory
        guard = copy.deepcopy(memory.read('HostRows[0]'))
        engine.step()
        signed_pattern = 0xc0400001 - (1 << 32)
        self.assertEqual(memory.read('HostView'),
                         dict(Header=1, Count=1, High=True, Ready=True, AuxActive=True,
                              Tail=signed_pattern))
        self.assertEqual(memory.read('HostRows[0]'), guard)
        self.assertEqual(memory.read('FillImage'),
                         [1, None, None, None, 1, 0, 0, -128, 1, 0, 0, 64, 1, 0, 64, -64, 99])

    def test_whole_packed_pattern_uses_offsets_for_scalar_flags_and_nested_flag_arrays(self):
        from test_numeric_copy import NumericCopyTests

        def fixture(root):
            NumericCopyTests.packed_array_records(root, count=33, header='DINT')
            controller = root.find('Controller')
            schema = E.SubElement(controller.find('DataTypes'), 'DataType', Name='PackedBox', Class='User')
            members = E.SubElement(schema, 'Members')
            fields = (('Prefix', 'SINT', '0'), ('Ready', 'BOOL', '0'), ('Warn', 'BOOL', '0'), ('Trip', 'BOOL', '0'),
                      ('Rows', 'FlagArrayRecord', '2'), ('Tail', 'INT', '0'))
            for name, dtype, extent in fields:
                E.SubElement(members, 'Member', Name=name, DataType=dtype, Dimension=extent)
            box = E.SubElement(controller.find('Tags'), 'Tag', Name='Box', DataType='PackedBox', TagType='Base')
            data = E.SubElement(box, 'Data', Format='Decorated')
            storage = E.SubElement(data, 'Structure', DataType='PackedBox')
            E.SubElement(storage, 'DataValueMember', Name='Prefix', DataType='SINT', Value='99')

        engine = self.checked(['FLL(16#8040_0301,Box,1);'], fixture)
        engine.step()
        box = engine.memory.read('Box')
        self.assertEqual({key: box[key] for key in ('Prefix', 'Ready', 'Warn', 'Trip', 'Tail')},
                         dict(Prefix=1, Ready=True, Warn=True, Trip=False, Tail=0x0301))
        for row in box['Rows']:
            self.assertEqual(row['Header'] & 0xffffffff, 0x80400301)
            self.assertEqual(row['Tail'] & 0xffffffff, 0x80400301)
            self.assertEqual([index for index, flag in enumerate(row['Flags']) if flag], [0, 8, 9, 22, 31, 32])
        self.assertEqual(len(box['Rows']), 2)

    def test_whole_instruction_record_patterns_preserve_flag_positions_and_timer_history(self):
        from test_numeric_copy import tag

        def fixture(root):
            tags = root.find('Controller/Tags')
            tag(tags, 'Pattern', 'INT', -23278)
            E.SubElement(tags, 'Tag', Name='TimerView', TagType='Alias', AliasFor='Timers[1]')

        engine = self.checked(['FLL(Pattern,TimerView,100000);', 'FLL(1.0,Counters[1],1);',
                               'FLL(16#2501_0203,Controls[1],1);'], fixture)
        memory = engine.memory
        guards = {ref: copy.deepcopy(memory.read(ref)) for ref in ('Timers[0]', 'Counters[2]', 'Controls[2]')}
        history = {('timers', (0,)): 2, ('timers', (1,)): 5}
        engine.last_timer.update(history)
        engine.step()
        ticks = int.from_bytes(bytes.fromhex('12a512a5'), 'little', signed=True)
        timer = dict(PRE=ticks, ACC=ticks, EN=True, TT=False, DN=True)
        self.assertEqual(memory.read('Timers')[1:], [timer, timer])
        self.assertEqual(memory.read('Counters[1]'), dict(PRE=0x3f800000, ACC=0x3f800000,
                                                          CU=False, CD=False, DN=True, OV=True, UN=True))
        self.assertEqual(memory.read('Controls[1]'), dict(LEN=0x25010203, POS=0x25010203, EN=False, EU=False,
                                                          DN=True, EM=False, ER=False, UL=True, IN=False, FD=True))
        self.assertEqual({ref: memory.read(ref) for ref in guards}, guards)
        self.assertEqual(engine.last_timer, history)

    def test_whole_udt_pattern_includes_nested_control_and_rolls_back(self):
        from test_numeric_copy import NumericCopyTests, tag

        def fixture(root):
            NumericCopyTests.control_records(root)
            tag(root.find('Controller/Tags'), 'Pattern', 'SINT', -123)

        engine = self.checked(['FLL(Pattern,Packet,1);', 'CPT(SpeedCommand,1/SpeedSetpoint);'], fixture)
        memory = engine.memory
        memory.write('SpeedSetpoint', 0)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'divide by zero'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)
        memory.write('SpeedSetpoint', 1)
        engine.step()
        word = int.from_bytes(b'\x85' * 4, 'little', signed=True)
        self.assertEqual(memory.read('Packet'), {
            'Header': word, 'Guard': word,
            'QueueState': dict(LEN=word, POS=word, EN=True, EU=False, DN=False, EM=False,
                               ER=False, UL=True, IN=False, FD=True),
        })

    def test_whole_string_fills_set_length_and_every_backing_byte(self):
        from test_numeric_copy import tag

        def fixture(root):
            tags = root.find('Controller/Tags')
            tag(tags, 'Pattern', 'SINT', 65)
            E.SubElement(tags, 'Tag', Name='TextView', TagType='Alias', AliasFor='Texts[1]')

        engine = self.checked(['FLL(3,TextView,1);', 'FLL(Pattern,CustomTexts[1],1);',
                               'MOV(3,CustomTexts[1].LEN);'], fixture)
        memory = engine.memory
        memory.write('Texts[0]', 'before')
        memory.write('Texts[2]', 'after')
        engine.step()
        self.assertEqual(memory.read('Texts[1]'), {'LEN': 3, 'DATA': ([3, 0, 0, 0] * 21)[:82]})
        self.assertEqual([memory.string(f'Texts[{index}]') for index in (0, 2)], ['before', 'after'])
        self.assertEqual(memory.read('CustomTexts[1]'), {'LEN': 3, 'DATA': [65] * 8})
        self.assertEqual(memory.string('CustomTexts[1]'), 'AAA')

    def test_omitted_real_pattern_fills_nested_records_and_rolls_back_a_later_fault(self):
        def fixture(root):
            tags = root.find('Controller/Tags')
            pattern = E.SubElement(tags, 'Tag', Name='Pattern', DataType='REAL', TagType='Base', Dimensions='2')
            data = E.SubElement(pattern, 'Data', Format='Decorated')
            array = E.SubElement(data, 'Array', DataType='REAL', Dimensions='2')
            E.SubElement(array, 'Element', Index='[1]', Value='1.0')
            E.SubElement(tags, 'Tag', Name='FillView', TagType='Alias', AliasFor='Records[1]')

        engine = self.checked(['FLL(Pattern[0],FillView,100000);', 'CPT(SpeedCommand,1/SpeedSetpoint);'], fixture)
        memory = engine.memory
        memory.write('Records[1].Text', 'HELLO')
        memory.write('Records[1].Flags[0]', True)
        memory.write('Records[2].Counter.ACC', 88)
        guard = copy.deepcopy(memory.read('Records[0]'))
        memory.write('SpeedSetpoint', 0)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'divide by zero'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)
        memory.write('SpeedSetpoint', 1)
        engine.step()
        unknown = unknown_shape(engine.project.default('FillCell'))
        self.assertEqual(memory.read('Records'), [guard, unknown, unknown])
        memory.write('Records[1].Flags[0]', True)
        self.assertIsNone(memory.read('Records[2].Flags')[0])

    def test_whole_udt_fill_crosses_a_row_containing_a_custom_string(self):
        from test_numeric_copy import NumericCopyTests

        engine = self.checked(['FLL(3,Catalog.Rows[1],100000);'], NumericCopyTests.nested_string_packets)
        memory = engine.memory
        guard = copy.deepcopy(memory.read('Catalog.Rows[0]'))
        engine.step()
        self.assertEqual(memory.read('Catalog.Rows[1]'), {
            'Code': 3, 'Label': {'LEN': 3, 'DATA': [3, 0, 0, 0, 3]}, 'Result': 3,
        })
        self.assertEqual(memory.read('Catalog.Rows[0]'), guard)
        self.assertEqual(memory.read('Catalog.Tail'), 3)

    def test_whole_member_fill_uses_the_enclosing_layout_inside_an_opaque_record(self):
        from test_numeric_copy import NumericCopyTests

        engine = self.checked(['FLL(3,WrappedLabel,100000);'], NumericCopyTests.qualified_payload_with_pid)
        memory = engine.memory
        memory.write('Wrapped.Loop.CTL', 13)
        first_row = copy.deepcopy(memory.read('Wrapped.Payload.Rows[0]'))
        engine.step()
        self.assertEqual(memory.read('WrappedLabel.LEN'), 3)
        self.assertEqual(memory.read('Wrapped.Payload.Rows[1].Result'), 3)
        self.assertEqual(memory.read('Wrapped.Payload.Caption.LEN'), 3)
        self.assertEqual(memory.read('Wrapped.Payload.Tail'), 3)
        self.assertEqual(memory.read('Wrapped.Payload.Rows[0]'), first_row)
        self.assertEqual(memory.read('Wrapped.Loop.CTL'), 13)
        self.assertEqual(memory.read('Wrapped.Guard'), 801)

    def test_string_consumer_fault_rolls_back_out_of_range_raw_length(self):
        engine = self.checked(['FLL(Zeros[0],Texts[0],1);', 'MOV(Texts[0],Texts[1]);'])
        memory = engine.memory
        memory.write('Texts[0]', 'source')
        memory.write('Texts[1]', 'destination')
        memory.write('Zeros[0]', 83)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'LEN 83 exceeds DATA capacity 82'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)
        memory.write('Zeros[0]', 3)
        engine.step()
        self.assertEqual(memory.string('Texts[1]'), '\x03\x00\x00')

    def test_whole_word_record_pattern_remains_ladder_only(self):
        def fixture(root):
            clipped.ClippedFillTests.mixed_word_record(root)
            routine = root.find('./Controller/Programs/Program/Routines/Routine')
            routine.set('Type', 'ST')
            routine.remove(routine.find('RLLContent'))
            E.SubElement(E.SubElement(routine, 'STContent'), 'Line', Number='0').text = 'FLL(1,Packet1,1);'

        e = self.engine(['NOP();'], fixture)
        self.assertTrue(any('integer zero or -1 only' in entry for entry in e.blockers), e.blockers)

    def test_unsupported_patterns_types_and_operational_members_stay_blocked(self):
        for source in ('TRUE','Records','Records[0].Wide','Records[0].Stamp'):
            self.assertTrue(self.engine([f'AFI()FLL({source},Records[0],1);'], self.temporal_fill_field).blockers,source)
        self.assertTrue(self.engine(['AFI()FLL(0,Records[0].Stamp,1);'], self.temporal_fill_field).blockers)
        def constant(root):root.find('./Controller/Tags/Tag[@Name="Records"]').set('Constant','true')
        self.assertTrue(self.engine(['AFI()FLL(0,Records[0],1);'],constant).blockers)
        def operational(root):root.find('./Controller/DataTypes/DataType[@Name="FillCell"]/Members/Member[@Name="Timer"]').set('DataType','MESSAGE')
        self.assertTrue(self.engine(['AFI()FLL(0,Records[0],1);'],operational).blockers)
        def older(root):root.find('Controller').set('ProcessorType','1756-L75')
        self.assertTrue(self.engine(['AFI()FLL(0,Records[Index],Lengths[0]);'],older).blockers)
        report=self.checked(['AFI()FLL(0,Records[0],1);']).report()['aggregate_fill'];self.assertTrue(report['available']);self.assertFalse(report['native_runtime_parity'])


if __name__=='__main__':unittest.main()
