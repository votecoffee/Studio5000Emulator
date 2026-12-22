"""Common RLL/ST string search/editing with bounded values and write effects."""
import copy
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as E

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine

SAMPLES = Path(__file__).resolve().parents[1] / 'samples'


def string_data(parent, text, capacity=82, dtype='STRING', member=None):
    attrs = dict(DataType=dtype)
    if member is not None: attrs['Name'] = member
    obj = E.SubElement(parent, 'StructureMember' if member is not None else 'Structure', **attrs)
    E.SubElement(obj, 'DataValueMember', Name='LEN', DataType='DINT', Value=str(len(text)))
    data = E.SubElement(obj, 'ArrayMember', Name='DATA', DataType='SINT', Dimensions=str(capacity))
    raw = text.encode('latin-1')
    for i, byte in enumerate(raw + b'\0' * (capacity - len(raw))):
        E.SubElement(data, 'Element', Index=f'[{i}]', Value=str(byte if byte < 128 else byte - 256))
    return obj


def predefined_string_fixture(root):
    controller = root.find('Controller')
    members = E.SubElement(E.SubElement(controller.find('DataTypes'), 'DataType',
                                      Name='PredefinedTextRow', Class='User'), 'Members')
    for name, dtype in (('Brief', 'STRING_16'), ('Detail', 'STRING_32'), ('Sequence', 'DINT')):
        E.SubElement(members, 'Member', Name=name, DataType=dtype, Dimension='0')
    tags = controller.find('Tags')
    short = E.SubElement(tags, 'Tag', Name='ShortText', DataType='STRING_16', TagType='Base')
    E.SubElement(short, 'Data', Format='String', Length='3').text = "'ABC'"
    copied = E.SubElement(tags, 'Tag', Name='ShortCopy', DataType='STRING_16', TagType='Base')
    string_data(E.SubElement(copied, 'Data', Format='Decorated'), 'hold', 16, 'STRING_16')
    rows = E.SubElement(tags, 'Tag', Name='TextRows', DataType='PredefinedTextRow', TagType='Base', Dimensions='2')
    array = E.SubElement(E.SubElement(rows, 'Data', Format='Decorated'),
                         'Array', DataType='PredefinedTextRow', Dimensions='2')
    for index in range(2):
        element = E.SubElement(array, 'Element', Index=f'[{index}]')
        row = E.SubElement(element, 'Structure', DataType='PredefinedTextRow')
        string_data(row, 'low', 16, 'STRING_16', member='Brief')
        string_data(row, 'initial', 32, 'STRING_32', member='Detail')
        E.SubElement(row, 'DataValueMember', Name='Sequence', DataType='DINT', Value=str(99 + index))


class StringOperationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_st_assigns_between_string_types_using_only_the_prefix_that_fits(self):
        engine = self.engine(
            "IF StartPB THEN TextRows[Index].Brief := SourceA; Dest := TextRows[Index].Brief; END_IF;",
            st=True, mutate=predefined_string_fixture,
        )
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('Index', 99)
        engine.step()
        self.assertEqual(memory.string('Dest'), 'TAIL')
        memory.write('StartPB', True)
        memory.write('Index', 1)
        memory.write_string('SourceA', '0123456789abcdefghijkl')
        memory.values['sourcea']['DATA'][17] = None
        memory.write('Dest.DATA[20]', 81)
        engine.step()
        self.assertEqual(memory.string('TextRows[1].Brief'), '0123456789abcdef')
        self.assertEqual(memory.string('Dest'), '0123456789abcdef')
        self.assertEqual(memory.read('Dest.DATA[20]'), 81)
        self.assertEqual(memory.string('TextRows[0].Brief'), 'low')
        self.assertEqual(memory.read('TextRows[1].Sequence'), 100)

    def test_st_text_assignments_protect_only_written_bytes_in_a_live_for_counter(self):
        for expression, expected in (("'xy'", 'xy'), ('ShortText', 'ABC')):
            with self.subTest(expression=expression):
                engine = self.checked(
                    f'FOR Dest.DATA[Index] := 0 TO 2 DO Dest := {expression}; END_FOR;',
                    st=True, mutate=predefined_string_fixture,
                )
                memory = engine.memory
                before = copy.deepcopy(memory.values)
                with self.assertRaisesRegex(ModelError, 'FOR body cannot write an active counter'):
                    engine.step()
                self.assertEqual(memory.values, before)
                self.assertEqual(engine.scan_count, 0)

                memory.write('Index', 20)
                engine.step()
                self.assertEqual(memory.string('Dest'), expected)
                self.assertEqual(memory.read('Dest.DATA[20]'), 3)

    def test_st_same_type_string_assignment_includes_tail_in_for_counter_guard(self):
        engine = self.checked(
            'FOR Dest.DATA[Index] := 0 TO 2 DO Dest := SourceA; END_FOR;',
            st=True,
        )
        memory = engine.memory
        memory.write('Index', 20)
        before = copy.deepcopy(memory.values)
        with self.assertRaisesRegex(ModelError, 'FOR body cannot write an active counter'):
            engine.step()
        self.assertEqual(memory.values, before)
        self.assertEqual(engine.scan_count, 0)

    def test_st_cross_type_assignment_faults_on_unknown_copied_byte_and_rolls_back(self):
        engine = self.engine('Result := 12; ShortCopy := SourceA;',
                             st=True, mutate=predefined_string_fixture)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.values['sourcea']['DATA'][1] = None
        before = copy.deepcopy(memory.values)
        with self.assertRaisesRegex(ModelError, 'unknown active DATA'):
            engine.step()
        self.assertEqual(memory.values, before)
        self.assertEqual(engine.scan_count, 0)
        memory.write('SourceA.DATA[1]', 66)
        engine.step()
        self.assertEqual(memory.string('ShortCopy'), 'ABC123ABC')
        self.assertEqual(memory.read('Result'), 12)

    def engine(self, logic, *, st=False, mutate=None):
        root = E.parse(SAMPLES / 'ConveyorDemo.L5X').getroot()
        tags = root.find('./Controller/Tags')
        for name, text in (('SourceA','ABC123ABC'),('SourceB','XY'),('Search','ABC'),('Dest','TAIL')):
            tag = E.SubElement(tags,'Tag',Name=name,DataType='STRING',TagType='Base')
            string_data(E.SubElement(tag,'Data',Format='Decorated'),text)
        for name, value in (('Start',1),('Qty',3),('Result',99),('Index',0),('Limit',2),('Count',0)):
            tag=E.SubElement(tags,'Tag',Name=name,DataType='DINT',TagType='Base')
            E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType='DINT',Value=str(value))
        routine=root.find('./Controller/Programs/Program/Routines/Routine')
        routine.remove(routine.find('RLLContent'))
        routine.set('Type','ST' if st else 'RLL')
        content=E.SubElement(routine,'STContent' if st else 'RLLContent')
        for i, text in enumerate(logic.split('\n') if isinstance(logic,str) else logic):
            if st:E.SubElement(content,'Line',Number=str(i)).text=text
            else:E.SubElement(E.SubElement(content,'Rung',Number=str(i),Type='N'),'Text').text=text
        if mutate:mutate(root)
        path=Path(self.tmp.name)/'fixture.L5X'
        E.ElementTree(root).write(path,encoding='utf-8',xml_declaration=True)
        return Engine(Project(path))

    def checked(self,*args,**kwargs):
        e=self.engine(*args,**kwargs);self.assertEqual(e.blockers,[]);return e

    def test_grouped_dint_radix_positions_and_quantities(self):
        cases = (
            ('FIND(SourceA,Search,2#0000 0010,Result);', 'Result', 7),
            ('INSERT(SourceA,SourceB,16#0000 0002,Dest);', 'Dest', 'AXYBC123ABC'),
            ('MID(SourceA,8#0000 0003,16#0000_0004,Dest);', 'Dest', '123'),
            ('DELETE(SourceA,2#0000 0011,8#0000 0004,Dest);', 'Dest', 'ABCABC'),
        )
        for st in (False, True):
            for logic, destination, expected in cases:
                with self.subTest(st=st, logic=logic):
                    engine = self.checked(logic if st else [logic], st=st)
                    engine.step()
                    actual = (engine.memory.read(destination) if destination == 'Result'
                              else engine.memory.string(destination))
                    self.assertEqual(actual, expected)

    def test_string_radix_preflight_rejects_invalid_or_out_of_profile_operands(self):
        rejected = ('FIND(SourceA,Search,2#0000 0020,Result);',
                    'FIND(SourceA,Search,16#1 0000 0000,Result);',
                    'INSERT(SourceA,SourceB,16#0000 0002U,Dest);',
                    'MID(SourceA,16#FFFF FFFF,1,Dest);',
                    'MID(SourceA,1,16#0000 0053,Dest);')
        for logic in rejected:
            with self.subTest(logic=logic):
                self.assertTrue(self.engine(['AFI()'+logic]).blockers)
        def earlier_firmware(root):
            root.find('Controller').set('MajorRev', '34')
        self.assertTrue(self.engine(['FIND(SourceA,Search,2#0000 0010,Result);'],
                                    mutate=earlier_firmware).blockers)

    def test_all_six_ladder_string_relations_accept_literals_in_either_position(self):
        for name, left, right, equal in (
            ('EQU', False, False, True), ('NEQ', True, True, False),
            ('LES', True, False, False), ('LEQ', True, False, True),
            ('GRT', False, True, False), ('GEQ', False, True, True),
        ):
            for operands, result in (("'ABC',SourceA", left), ("SourceA,'ABC'", right),
                                     ("SourceA,'ABC123ABC'", equal), ("'ABC123ABC','ABC123ABC'", equal)):
                with self.subTest(instruction=name, operands=operands):
                    engine = self.checked([f'{name}({operands})OTE(RunLatch);'])
                    engine.step()
                    self.assertIs(engine.memory.read('RunLatch'), result)

    def test_ladder_string_literals_compare_case_length_and_unsigned_active_bytes(self):
        for condition in ("NEQ('A','a')", "LES('','A')", "LES('ABC','ABCD')",
                          "GRT('$FF','$7F')", "GRT('A$00B','A$00A')",
                          "EQU('Line [1], (ready); $'OK$' $$','Line [1], (ready); $'OK$' $$')"):
            with self.subTest(condition=condition):
                engine = self.checked([condition+'OTE(RunLatch);'])
                engine.step()
                self.assertTrue(engine.memory.read('RunLatch'))
        engine = self.checked(["EQU(SourceB,'XY')OTE(RunLatch);"])
        engine.memory.values['sourceb']['DATA'][3] = None
        engine.step()
        self.assertTrue(engine.memory.read('RunLatch'))

    def test_indexed_string_literal_relation_skips_false_reads_and_rolls_back_on_unknown(self):
        def array(root):
            tags = root.find('./Controller/Tags')
            tag = E.SubElement(tags, 'Tag', Name='Cells', DataType='STRING', TagType='Base', Dimensions='2')
            E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'Array', DataType='STRING', Dimensions='2')
            E.SubElement(tags, 'Tag', Name='Alias', DataType='STRING', TagType='Alias', AliasFor='Cells[Index]')
        engine = self.checked(["MOV(7,Result);","XIC(StartPB)EQU('READY',Alias)OTE(RunLatch);"], mutate=array)
        engine.memory.write('Index', 99)
        engine.step()
        self.assertFalse(engine.memory.read('RunLatch'))
        engine.memory.write('StartPB', True)
        engine.memory.write('Result', 99)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        engine.memory.write('Index', 1)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'String LEN/DATA unknown'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        engine.memory.write('Cells[1]', 'READY')
        engine.step()
        self.assertTrue(engine.memory.read('RunLatch'))

    def test_ladder_string_literals_keep_type_grammar_and_consumer_guards(self):
        for condition in ("EQU('A',1)","GRT('A',StartPB)","EQU('$Q',SourceA)",
                          "EQU('A' 'B',SourceA)","CMP(SourceA='ABC')","LIM('A',SourceA,'Z')"):
            with self.subTest(condition=condition):
                self.assertTrue(self.engine(['AFI()'+condition+'OTE(RunLatch);']).blockers)
        def old(root):
            root.find('Controller').set('MajorRev', '34')
        self.assertTrue(self.engine(["AFI()EQU(SourceA,'ABC123ABC')OTE(RunLatch);"], mutate=old).blockers)
        from test_control_operations import control_data
        def control(root):
            tag = E.SubElement(root.find('./Controller/Tags'), 'Tag', Name='Ctl', TagType='Base', DataType='CONTROL')
            control_data(E.SubElement(tag, 'Data', Format='Decorated'), 1)
        blocked = self.engine("FSC(Ctl,?,?,ALL,SourceA='ABC123ABC');", mutate=control)
        self.assertTrue(any('Unsupported expression syntax' in item for item in blocked.blockers), blocked.blockers)

    def test_find_first_next_absent_and_case_sensitive(self):
        e=self.checked(['FIND(SourceA,Search,Start,Result);'])
        for start,result in ((1,1),(2,7),(7,7),(8,0),(82,0)):
            e.memory.write('Start',start);e.step();self.assertEqual(e.memory.read('Result'),result)
        e.memory.write('Search','abc');e.step();self.assertEqual(e.memory.read('Result'),0)

    def test_find_returns_one_based_position_and_leaves_sources(self):
        e=self.checked(['FIND(SourceA,SourceB,1,Result);'])
        e.memory.write('SourceB','123');e.step()
        self.assertEqual(e.memory.read('Result'),4)
        self.assertEqual(e.memory.string('SourceA'),'ABC123ABC');self.assertEqual(e.memory.string('SourceB'),'123')

    def test_find_empty_source_records_minor_fault_and_empty_search_still_faults(self):
        e = self.checked(['FIND(SourceA,Search,1,Result);', 'XIC(S:MINOR)OTE(RunLatch);'])
        e.memory.write('SourceA', '')
        e.step()
        self.assertEqual(e.memory.read('Result'), 99)
        self.assertTrue(e.memory.read('RunLatch'))

        e.memory.write('SourceA', 'ABC')
        e.memory.write('Search', '')
        with self.assertRaisesRegex(ModelError, 'nonempty'):
            e.step()

        e = self.checked(['AFI()FIND(SourceA,Search,1,Result);', 'XIC(S:MINOR)OTE(RunLatch);'])
        e.memory.write('SourceA', '')
        e.step()
        self.assertEqual(e.memory.read('Result'), 99)
        self.assertFalse(e.memory.read('RunLatch'))

    def test_find_result_can_establish_unknown_and_reject_narrow_overflow(self):
        e=self.checked(['FIND(SourceA,Search,1,Result);']);e.memory.values['result']=None;e.step()
        self.assertEqual(e.memory.read('Result'),1)
        def narrow(root):
            root.find('./Controller/Tags/Tag[@Name="Result"]').set('DataType','SINT')
            root.find('./Controller/Tags/Tag[@Name="Result"]/Data/DataValue').set('DataType','SINT')
            tag=root.find('./Controller/Tags/Tag[@Name="SourceA"]');tag.set('DataType','LongText')
            members=E.SubElement(E.SubElement(root.find('./Controller/DataTypes'),'DataType',Name='LongText',Class='User',Family='NoFamily'),'Members')
            E.SubElement(members,'Member',Name='LEN',DataType='DINT',Dimension='0');E.SubElement(members,'Member',Name='DATA',DataType='SINT',Dimension='160')
            data=tag.find('Data');data.clear();data.set('Format','Decorated');string_data(data,'X'*129+'ABC',160,'LongText')
        e=self.checked(['FIND(SourceA,Search,1,Result);'],mutate=narrow)
        with self.assertRaisesRegex(ModelError,'overflow'):e.step()
        self.assertEqual(e.memory.read('Result'),99)

    def test_insert_front_middle_and_append(self):
        for start,expected in ((1,'XYABC123ABC'),(4,'ABCXY123ABC'),(10,'ABC123ABCXY')):
            e=self.checked([f'INSERT(SourceA,SourceB,{start},Dest);']);e.step()
            self.assertEqual(e.memory.string('Dest'),expected)
            self.assertEqual(e.memory.string('SourceA'),'ABC123ABC');self.assertEqual(e.memory.string('SourceB'),'XY')

    def test_insert_empty_source_and_empty_addition(self):
        e=self.checked(['INSERT(SourceA,SourceB,1,Dest);']);e.memory.write('SourceA','');e.step()
        self.assertEqual(e.memory.string('Dest'),'XY')
        e.memory.write('SourceB','');e.memory.write('SourceA','ABC');e.step();self.assertEqual(e.memory.string('Dest'),'ABC')

    def test_insert_in_place_and_destination_aliases_either_source(self):
        for destination in ('SourceA','SourceB'):
            e=self.checked([f'INSERT(SourceA,SourceB,4,{destination});']);e.step()
            self.assertEqual(e.memory.string(destination),'ABCXY123ABC')
        def alias(root):E.SubElement(root.find('./Controller/Tags'),'Tag',Name='Alias',DataType='STRING',TagType='Alias',AliasFor='SourceA')
        e=self.checked(['INSERT(SourceA,SourceA,2,Alias);'],mutate=alias);e.step()
        self.assertEqual(e.memory.string('SourceA'),'AABC123ABCBC123ABC')

    def test_delete_front_middle_end_and_whole_text(self):
        for qty,start,expected in ((3,1,'123ABC'),(3,4,'ABCABC'),(3,7,'ABC123'),(9,1,'')):
            e=self.checked([f'DELETE(SourceA,{qty},{start},Dest);']);e.step()
            self.assertEqual(e.memory.string('Dest'),expected);self.assertEqual(e.memory.string('SourceA'),'ABC123ABC')
        e=self.checked(['DELETE(SourceA,Qty,Start,SourceA);']);e.step();self.assertEqual(e.memory.string('SourceA'),'123ABC')

    def test_string_writes_preserve_unused_destination_bytes(self):
        e=self.checked(['DELETE(SourceA,3,1,Dest);']);e.memory.write('Dest','abcdefghijklmnop');e.step()
        self.assertEqual(e.memory.string('Dest'),'123ABC')
        self.assertEqual(e.memory.read('Dest.DATA[6]'),ord('g'))

    def test_string_writes_establish_unknown_active_destination(self):
        for instruction in ('INSERT(SourceA,SourceB,4,Dest);','DELETE(SourceA,3,1,Dest);'):
            e=self.checked([instruction]);e.memory.values['dest']['LEN']=None;e.memory.values['dest']['DATA'][0]=None
            e.step();self.assertTrue(e.memory.string('Dest'))

    def test_false_rungs_and_prescan_retain_outputs_and_rung_out(self):
        e=self.checked(['AFI()INSERT(SourceA,SourceB,0,Dest)OTE(RunLatch);',
                        'AFI()DELETE(SourceA,0,0,Dest);','AFI()FIND(SourceA,Search,0,Result);'])
        self.assertEqual(e.memory.string('Dest'),'TAIL');self.assertEqual(e.memory.read('Result'),99)
        e.step();self.assertEqual(e.memory.string('Dest'),'TAIL');self.assertFalse(e.memory.read('RunLatch'))
        e=self.checked(['INSERT(SourceA,SourceB,1,Dest)OTE(RunLatch);']);e.step();self.assertTrue(e.memory.read('RunLatch'))

    def test_single_byte_nul_and_high_bytes_are_not_c_strings(self):
        e=self.checked(['FIND(SourceA,Search,1,Result);','INSERT(SourceA,SourceB,2,Dest);'])
        e.memory.write('SourceA','A\0\xffZ');e.memory.write('Search','\0\xff');e.memory.write('SourceB','\x80')
        e.step();self.assertEqual(e.memory.read('Result'),2);self.assertEqual(e.memory.string('Dest'),'A\x80\0\xffZ')

    def test_capacity_overflow_rolls_back_previous_data_and_scheduler(self):
        e=self.checked(['MOV(77,SpeedCommand);','INSERT(SourceA,SourceB,1,Dest);'])
        e.memory.write('SourceA','A'*82);before=copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError,'capacity'):e.step()
        self.assertEqual(e.memory.values,before);self.assertEqual(e.scheduler_description()['tasks'][0]['executions'],0)
        self.assertEqual((e.time_ms,e.scan_count),(0,0))

    def test_insert_can_check_lengths_before_active_bytes_in_ladder(self):
        for st in (False, True):
            with self.subTest(structured_text=st):
                prefix = 'SpeedCommand := 77;' if st else 'MOV(77,SpeedCommand);'
                logic = [prefix, 'INSERT(SourceA,SourceB,Start,Alias);']
                if not st:
                    logic.append('XIC(S:MINOR)OTE(RunLatch);')
                engine = self.checked(logic, st=st, mutate=self.custom_strings)
                memory = engine.memory
                memory.write('SourceA', 'ABCDEFGHIJKLMNO')
                memory.write('SourceB', 'XY')
                memory.write('Start', 2)
                key, parts, _ = memory.resolve('SourceA.DATA[0]')
                memory.store(key, parts, None)
                if not st:
                    memory.write('SourceB.LEN', 83)
                    original = copy.deepcopy(memory.read('Alias'))
                    engine.step()
                    self.assertEqual(memory.read('Alias'), original)
                    self.assertTrue(memory.read('RunLatch'))
                    self.assertEqual(memory.read('SpeedCommand'), 77)
                    memory.write('SourceB.LEN', 2)
                before = copy.deepcopy(memory.values)
                diagnostic = 'unknown active DATA' if st else '17 exceeds capacity 16'
                with self.assertRaisesRegex(ModelError, diagnostic):
                    engine.step()
                self.assertEqual(memory.values, before)

                memory.write('SourceB.LEN', 1)
                before = copy.deepcopy(memory.values)
                with self.assertRaisesRegex(ModelError, 'unknown active DATA'):
                    engine.step()
                self.assertEqual(memory.values, before)
                self.assertEqual((engine.time_ms, engine.scan_count), (0, 0) if st else (10, 1))
                memory.write('SourceA.DATA[0]', ord('A'))
                engine.step()
                self.assertEqual(memory.string('Alias'), 'AXBCDEFGHIJKLMNO')
                self.assertEqual(memory.read('SpeedCommand'), 77)

    def test_ranges_rechecked_on_execution_and_unknown_data_not_zeroed(self):
        for instruction,value in (('FIND(SourceA,Search,Start,Result);',0),('FIND(SourceA,Search,Start,Result);',83),
                                  ('INSERT(SourceA,SourceB,Start,Dest);',11),('DELETE(SourceA,Qty,Start,Dest);',8)):
            e=self.checked([instruction], st=True);e.memory.write('Start',value)
            with self.assertRaises(ModelError):e.step()
        for quantity in (0,-1,10):
            e=self.checked(['DELETE(SourceA,Qty,1,Dest);'], st=True);e.memory.write('Qty',quantity)
            with self.assertRaises(ModelError):e.step()
        e=self.checked(['DELETE(SourceA,3,1,Dest);']);e.memory.values['sourcea']['DATA'][3]=None
        with self.assertRaisesRegex(ModelError,'unknown'):e.step()
        self.assertIsNone(e.memory.values['sourcea']['DATA'][3])

    def test_unhandled_source_lengths_and_unknown_positions_preserve_outputs(self):
        for st, length in ((False, -1), (False, None), (True, 83)):
            e = self.checked(['FIND(SourceA,Search,Start,Result);'], st=st)
            e.memory.values['sourcea']['LEN'] = length
            with self.assertRaisesRegex(ModelError,'LEN'):e.step()
            self.assertEqual(e.memory.read('Result'),99)
        e=self.checked(['INSERT(SourceA,SourceB,Start,Dest);']);e.memory.values['start']=None
        with self.assertRaisesRegex(ModelError,'Unknown'):e.step()
        self.assertEqual(e.memory.string('Dest'),'TAIL')

    def test_position_quantity_and_result_narrow_integer_types(self):
        for dtype in ('SINT','INT','DINT'):
            def narrow(root):
                for name in ('Start','Qty','Result'):
                    tag=root.find(f'./Controller/Tags/Tag[@Name="{name}"]');tag.set('DataType',dtype);tag.find('Data/DataValue').set('DataType',dtype)
            e=self.checked(['FIND(SourceA,Search,Start,Result);','DELETE(SourceA,Qty,Start,Dest);'],mutate=narrow)
            e.step();self.assertEqual(e.memory.read('Result'),1);self.assertEqual(e.memory.string('Dest'),'123ABC')

    def test_rejects_wrong_types_constants_literals_and_bad_arities(self):
        for text in ('FIND(SourceA,Search,TRUE,Result);','FIND(SourceA,Search,1.5,Result);',
                     'FIND(SourceA,Search,2147483648,Result);','FIND(SourceA,Search,1,StartPB);',
                     'FIND(S:FS,Search,1,Result);','FIND(SourceA,Search,S:FS,Result);',
                     'INSERT(SourceA,SourceB,1,Result);','INSERT(SourceA,SourceB,1,SourceA.DATA);',
                     'DELETE(SourceA,TRUE,1,Dest);','DELETE(SourceA,3,1,Result);','FIND(SourceA,Search,Result);'):
            self.assertTrue(self.engine([text]).blockers,text)
        for dtype in ('REAL','LINT','UDINT','BOOL'):
            def change(root):
                tag=root.find('./Controller/Tags/Tag[@Name="Start"]');tag.set('DataType',dtype);tag.find('Data/DataValue').set('DataType',dtype)
            self.assertTrue(self.engine(['FIND(SourceA,Search,Start,Result);'],mutate=change).blockers)
        for instruction,tag in (('FIND(SourceA,Search,1,Result);','Result'),('INSERT(SourceA,SourceB,1,Dest);','Dest'),('DELETE(SourceA,1,1,Dest);','Dest')):
            def constant(root):root.find(f'./Controller/Tags/Tag[@Name="{tag}"]').set('Constant','true')
            self.assertTrue(self.engine([instruction],mutate=constant).blockers)

    def test_st_calls_execute_after_assignments_without_placeholder_range_faults(self):
        e=self.checked('Start := 4; Qty := 3;\nINSERT(SourceA,SourceB,Start,Dest);\nFIND(Dest,SourceB,1,Result);\nDELETE(Dest,Qty,Start,Dest);',st=True)
        e.step();self.assertEqual(e.memory.read('Result'),4);self.assertEqual(e.memory.string('Dest'),'ABC23ABC')
        self.assertTrue(any(t.get('language')=='ST' for t in e.trace))

    def test_st_false_branch_does_not_execute_but_invalid_types_still_block(self):
        e=self.checked('IF FALSE THEN FIND(SourceA,Search,0,Result); INSERT(SourceA,SourceB,0,Dest); DELETE(SourceA,0,0,Dest); END_IF;',st=True)
        e.step();self.assertEqual(e.memory.read('Result'),99);self.assertEqual(e.memory.string('Dest'),'TAIL')
        self.assertTrue(self.engine('IF FALSE THEN FIND(SourceA,Search,TRUE,Result); END_IF;',st=True).blockers)

    def test_st_for_bounds_cannot_be_modified_by_find_result(self):
        for result in ('Limit','Start'):
            e=self.engine(f'FOR Index := 0 TO Limit BY Start DO FIND(SourceA,Search,1,{result}); END_FOR;',st=True)
            self.assertTrue(e.blockers)

    def test_st_for_bound_string_member_cannot_be_modified_by_insert_delete(self):
        for statement in ('INSERT(SourceA,SourceB,1,Dest);','DELETE(SourceA,1,1,Dest);'):
            self.assertTrue(self.engine('FOR Index := 0 TO Dest.LEN DO '+statement+' END_FOR;',st=True).blockers)

    def test_st_string_calls_protect_active_data_byte_without_blocking_unused_tail(self):
        calls = (
            ('CONCAT(SourceA,SourceB,Dest)', 'ABC123ABCXY'),
            ('MID(SourceA,3,1,Dest)', 'ABC'),
            ('LOWER(SourceA,Dest)', 'abc123abc'),
            ('UPPER(SourceA,Dest)', 'ABC123ABC'),
            ('INSERT(SourceA,SourceB,1,Dest)', 'XYABC123ABC'),
            ('DELETE(SourceA,3,1,Dest)', '123ABC'),
            ('DTOS(Result,Dest)', '99'),
        )
        for call, expected in calls:
            with self.subTest(call=call):
                engine = self.checked(
                    'FOR Dest.DATA[Index] := 0 TO 2 DO ' + call + '; END_FOR;', st=True,
                )
                memory = engine.memory
                before = copy.deepcopy(memory.values)
                with self.assertRaisesRegex(ModelError, 'FOR body cannot write an active counter'):
                    engine.step()
                self.assertEqual(memory.values, before)
                self.assertEqual(engine.scan_count, 0)

                memory.write('Index', 20)
                engine.step()
                self.assertEqual(memory.string('Dest'), expected)
                self.assertEqual(memory.read('Dest.DATA[20]'), 3)

    def test_st_late_string_failure_rolls_back_earlier_writes(self):
        e=self.checked('SpeedCommand:=77; INSERT(SourceA,SourceB,1,Dest); DELETE(Dest,99,1,Dest);',st=True)
        before=copy.deepcopy(e.memory.values)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(e.memory.values,before)

    def test_report_scope_keeps_native_faults_and_special_cases_unqualified(self):
        e=self.checked(['FIND(SourceA,Search,1,Result);']);report=e.report()['string_operations']
        self.assertEqual(report['instructions'],['DELETE','FIND','INSERT']);self.assertEqual(report['languages'],['RLL','ST'])
        self.assertIn('Native minor faults and math/status parity',report['remaining'])

    @staticmethod
    def custom_strings(root):
        c=root.find('Controller');types=c.find('DataTypes');tags=c.find('Tags')
        members=E.SubElement(E.SubElement(types,'DataType',Name='UserText',Class='User',Family='NoFamily'),'Members')
        E.SubElement(members,'Member',Name='LEN',DataType='DINT',Dimension='0')
        E.SubElement(members,'Member',Name='DATA',DataType='SINT',Dimension='16')
        members=E.SubElement(E.SubElement(types,'DataType',Name='TextRecord',Class='User',Family='NoFamily'),'Members')
        E.SubElement(members,'Member',Name='Text',DataType='UserText',Dimension='0')
        tag=E.SubElement(tags,'Tag',Name='Texts',DataType='UserText',TagType='Base',Dimensions='2')
        array=E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'Array',DataType='UserText',Dimensions='2')
        for i,text in enumerate(('ABCD','zz')):string_data(E.SubElement(array,'Element',Index=f'[{i}]'),text,16,'UserText')
        tag=E.SubElement(tags,'Tag',Name='Record',DataType='TextRecord',TagType='Base')
        obj=E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'Structure',DataType='TextRecord')
        string_data(obj,'old',16,'UserText',member='Text')
        E.SubElement(tags,'Tag',Name='Alias',DataType='UserText',TagType='Alias',AliasFor='Record.Text')

    def test_custom_strings_array_elements_udt_members_aliases_and_indirect_index(self):
        rungs=['INSERT(Texts[Index],SourceB,3,Record.Text);','FIND(Alias,SourceB,1,Result);','DELETE(Alias,2,3,Texts[1]);']
        for st in (False,True):
            e=self.checked(rungs,st=st,mutate=self.custom_strings);e.step()
            self.assertEqual(e.memory.string('Record.Text'),'ABXYCD')
            self.assertEqual(e.memory.read('Result'),3);self.assertEqual(e.memory.string('Texts[1]'),'ABCD')
        for rung in ('FIND(Texts,Search,1,Result);','INSERT(SourceA,SourceB,1,Texts);'):
            self.assertTrue(self.engine([rung],mutate=self.custom_strings).blockers)

    def test_custom_capacity_is_enforced_and_unrepresented_tail_remains_unknown(self):
        e=self.checked(['INSERT(SourceA,SourceB,1,Record.Text);'],mutate=self.custom_strings)
        e.memory.write('SourceA','A'*15)
        with self.assertRaisesRegex(ModelError,'capacity'):e.step()
        self.assertEqual(e.memory.string('Record.Text'),'old')
        e=self.checked(['DELETE(SourceA,3,1,Dest);'])
        e.memory.values['sourcea']['DATA'][9:]=[None]*73
        e.memory.values['dest']['DATA'][10:]=[None]*72
        e.step();self.assertEqual(e.memory.string('Dest'),'123ABC')
        self.assertIsNone(e.memory.values['sourcea']['DATA'][9]);self.assertIsNone(e.memory.values['dest']['DATA'][10])

    def test_predefined_short_strings_share_text_and_aligned_record_operations(self):
        from test_numeric_copy import tag

        def fixture(root):
            predefined_string_fixture(root)
            tag(root.find('Controller/Tags'), 'RawText', 'SINT', [99] * 61, dims=(61,))

        engine = self.checked([
            'CONCAT(ShortText,TextRows[1].Brief,TextRows[1].Detail);',
            'CPS(TextRows[1],RawText[0],61);',
            'COP(ShortText,ShortCopy,1);',
            'FLL(3,TextRows[0].Brief,1);',
        ], mutate=fixture)
        memory = engine.memory
        self.assertEqual(engine.project.string_capacity('STRING_16'), 16)
        self.assertEqual(engine.project.string_capacity('STRING_32'), 32)
        memory.write('TextRows[1].Detail.DATA[31]', 88)
        engine.step()
        self.assertEqual(memory.string('ShortCopy'), 'ABC')
        self.assertEqual(memory.string('TextRows[1].Detail'), 'ABClow')
        self.assertEqual(memory.read('TextRows[0].Brief'), {'LEN': 3, 'DATA': [3, 0, 0, 0] * 4})
        self.assertEqual(memory.string('TextRows[0].Detail'), 'initial')
        image = memory.read('RawText')
        self.assertEqual(image[:7], [3, 0, 0, 0, *b'low'])
        self.assertEqual(image[20:30], [6, 0, 0, 0, *b'ABClow'])
        self.assertEqual(image[55:], [88, 100, 0, 0, 0, 99])

    def test_predefined_short_string_capacity_fault_rolls_back_earlier_edit(self):
        engine = self.checked(['CONCAT(ShortText,ShortText,TextRows[0].Detail);',
                               'INSERT(ShortText,ShortText,1,TextRows[0].Brief);'],
                              mutate=predefined_string_fixture)
        memory = engine.memory
        memory.write('ShortText', 'A' * 16)
        before = copy.deepcopy(memory.read('TextRows'))
        with self.assertRaisesRegex(ModelError, 'exceeds capacity 16'):
            engine.step()
        self.assertEqual(memory.read('TextRows'), before)
        memory.write('ShortText', 'A' * 8)
        engine.step()
        self.assertEqual(memory.string('TextRows[0].Brief'), 'A' * 16)
        self.assertEqual(memory.string('TextRows[0].Detail'), 'A' * 16)

    def test_predefined_short_string_binds_before_a_same_named_custom_type_on_5580(self):
        for processor, capacity in (('1756-L85E', 16), ('1756-L73', 8)):
            with self.subTest(processor=processor):
                def fixture(root):
                    controller = root.find('Controller')
                    controller.set('ProcessorType', processor)
                    members = E.SubElement(E.SubElement(controller.find('DataTypes'), 'DataType',
                                                      Name='STRING_16', Class='User'), 'Members')
                    E.SubElement(members, 'Member', Name='LEN', DataType='DINT', Dimension='0')
                    E.SubElement(members, 'Member', Name='DATA', DataType='SINT', Dimension='8')
                    tag = E.SubElement(controller.find('Tags'), 'Tag', Name='Text', DataType='STRING_16', TagType='Base')
                    E.SubElement(tag, 'Data', Format='String', Length='3').text = "'ABC'"

                engine = self.checked(['NOP();'], mutate=fixture)
                self.assertEqual(engine.memory.string('Text'), 'ABC')
                self.assertEqual(len(engine.memory.read('Text.DATA')), capacity)

    def test_full_source_append_beyond_capacity_and_invalid_indirect_index_fault(self):
        e = self.checked(['INSERT(SourceA,SourceB,Start,Dest);', 'XIC(S:MINOR)OTE(RunLatch);'])
        e.memory.write('SourceA', 'A' * 82)
        e.memory.write('Start', 83)
        e.step()
        self.assertTrue(e.memory.read('RunLatch'))
        self.assertEqual(e.memory.string('Dest'), 'TAIL')
        e=self.checked(['FIND(Texts[Index],Search,1,Result);'],mutate=self.custom_strings)
        e.memory.write('Index',2)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(e.memory.read('Result'),99)

    def test_aoi_string_inout_and_scalar_result_in_rll_and_st(self):
        for st in (False,True):
            def aoi(root):
                c=root.find('Controller')
                definition=E.SubElement(c.find('AddOnInstructionDefinitions'),'AddOnInstructionDefinition',Name='TextEdit',Class='Standard',ExecutePrescan='false',ExecutePostscan='false',ExecuteEnableInFalse='false')
                params=E.SubElement(definition,'Parameters')
                for name,dtype,usage,required in (('EnableIn','BOOL','Input','false'),('EnableOut','BOOL','Output','false'),
                                               ('Buffer','STRING','InOut','true'),('Position','DINT','Input','true'),('Match','DINT','Output','true')):
                    E.SubElement(params,'Parameter',Name=name,DataType=dtype,Usage=usage,Required=required,Visible=required,TagType='Base')
                E.SubElement(definition,'LocalTags')
                routine=E.SubElement(E.SubElement(definition,'Routines'),'Routine',Name='Logic',Type='ST' if st else 'RLL')
                content=E.SubElement(routine,'STContent' if st else 'RLLContent')
                for i,text in enumerate(('FIND(Buffer,Buffer,1,Match);','DELETE(Buffer,1,Position,Buffer);')):
                    if st:E.SubElement(content,'Line',Number=str(i)).text=text
                    else:E.SubElement(E.SubElement(content,'Rung',Number=str(i),Type='N'),'Text').text=text
                tag=E.SubElement(c.find('Tags'),'Tag',Name='Instance',DataType='TextEdit',TagType='Base')
                obj=E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'Structure',DataType='TextEdit')
                for name,dtype,value in (('EnableIn','BOOL',0),('EnableOut','BOOL',0),('Position','DINT',1),('Match','DINT',0)):
                    E.SubElement(obj,'DataValueMember',Name=name,DataType=dtype,Value=str(value))
            e=self.checked(['TextEdit(Instance,SourceA,Start,Result);'],mutate=aoi)
            e.step();self.assertEqual(e.memory.string('SourceA'),'BC123ABC');self.assertEqual(e.memory.read('Result'),1)

    def test_bundled_string_lab_combines_rll_st_and_custom_capacity(self):
        from logixlab.server import SAMPLES as names
        self.assertIn('StringLab',names)
        e=Engine(Project(SAMPLES/'StringLab.L5X'));self.assertEqual(e.blockers,[]);e.step()
        self.assertEqual(e.memory.read('Location'),10);self.assertEqual(e.memory.read('StPosition'),10)
        self.assertEqual(e.memory.read('MissingPos'),0);self.assertTrue(e.memory.read('AllOK'))
        self.assertEqual(e.memory.string('RllEdited'),'PART=ABC;<OK>STATE=IDLE')
        self.assertEqual(e.memory.string('Cleaned'),e.memory.string('SourceText'))
        self.assertEqual(e.memory.string('StEdited'),e.memory.string('SourceText'))
        self.assertEqual(e.project.string_capacity('LabText32'),32)


if __name__=='__main__':unittest.main()
