"""ASCII case, decimal/REAL exchange, typed calls and whole-advance rollback."""
import copy
import math
import random
import struct
import unittest
from xml.etree import ElementTree as E

import test_string_operations as fixtures
from logixlab.model import ModelError, coerce
from logixlab.string_conversions import parse_real


def conversion_status_fixture(root):
    controller = root.find('Controller')
    controller.set('ReportMinorOverflow', 'false')
    tags = controller.find('Tags')
    byte = E.SubElement(tags, 'Tag', Name='StatusByte', DataType='SINT', TagType='Base')
    E.SubElement(E.SubElement(byte, 'Data', Format='Decorated'),
                 'DataValue', DataType='SINT', Value='0')
    flags = E.SubElement(tags, 'Tag', Name='ConversionFlags', DataType='BOOL',
                         TagType='Base', Dimensions='5')
    array = E.SubElement(E.SubElement(flags, 'Data', Format='Decorated'),
                         'Array', DataType='BOOL', Dimensions='5')
    for index in range(5):
        E.SubElement(array, 'Element', Index=f'[{index}]', Value='0')


class StringConversionTests(unittest.TestCase):
    setUp=fixtures.StringOperationTests.setUp
    checked=fixtures.StringOperationTests.checked

    def engine(self,logic,*,st=False,mutate=None):
        def extra(root):
            for name,value in (('RealSource',15.3001),('RealDest',99.0)):
                tag=E.SubElement(root.find('./Controller/Tags'),'Tag',Name=name,DataType='REAL',TagType='Base')
                E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType='REAL',Value=str(value))
            if mutate:mutate(root)
        return fixtures.StringOperationTests.engine(self,logic,st=st,mutate=extra)

    def test_ascii_case_conversion_preserves_nonletters_and_other_bytes(self):
        text='AzZ09 -_!\0\xc0\xdf\xe9\xff'
        for name,expected in (('LOWER','azz09 -_!\0\xc0\xdf\xe9\xff'),('UPPER','AZZ09 -_!\0\xc0\xdf\xe9\xff')):
            for st in (False,True):
                e=self.checked([f'{name}(SourceA,Dest);'],st=st);e.memory.write('SourceA',text);e.step()
                self.assertEqual(e.memory.string('Dest'),expected);self.assertEqual(e.memory.string('SourceA'),text)
                self.assertEqual(e.memory.read('Dest.LEN'),len(text))

    def test_empty_case_conversion_sets_length_zero_and_preserves_tail(self):
        for name in ('LOWER','UPPER'):
            e=self.checked([f'{name}(SourceA,Dest);']);e.memory.write('SourceA','');e.step()
            self.assertEqual(e.memory.string('Dest'),'');self.assertEqual(e.memory.read('Dest.DATA[0]'),ord('T'))

    def test_in_place_and_alias_case_conversions_snapshot_source(self):
        def alias(root):E.SubElement(root.find('./Controller/Tags'),'Tag',Name='Alias',DataType='STRING',TagType='Alias',AliasFor='SourceA')
        e=self.checked(['LOWER(SourceA,Alias);','UPPER(Alias,SourceA);'],mutate=alias);e.step()
        self.assertEqual(e.memory.string('SourceA'),'ABC123ABC')

    def test_output_overwrites_unknown_active_bytes_and_keeps_unused_bytes(self):
        e=self.checked(['LOWER(SourceA,Dest);']);e.memory.values['dest']['LEN']=None;e.memory.values['dest']['DATA'][0]=None
        e.memory.values['dest']['DATA'][20]=None;e.step()
        self.assertEqual(e.memory.string('Dest'),'abc123abc');self.assertIsNone(e.memory.values['dest']['DATA'][20])

    def test_false_rung_and_prescan_retain_all_outputs_and_rung_power(self):
        e=self.checked(['AFI()LOWER(SourceA,Dest);','AFI()UPPER(SourceA,SourceB);',
                        'AFI()STOR(SourceA,RealDest);','AFI()RTOS(RealSource,Search);'])
        before=copy.deepcopy(e.memory.values);e.memory.values['sourcea']['LEN']=None;before=copy.deepcopy(e.memory.values)
        e.step();self.assertEqual(e.memory.values,before)
        e=self.checked(['LOWER(SourceA,Dest)OTE(RunLatch);']);e.step();self.assertTrue(e.memory.read('RunLatch'))
        e=self.checked('IF FALSE THEN STOR(SourceA,RealDest); RTOS(RealSource,Dest); END_IF;',st=True)
        e.memory.write('SourceA','invalid');e.step();self.assertEqual(e.memory.read('RealDest'),99.0);self.assertEqual(e.memory.string('Dest'),'TAIL')

    def test_stor_first_decimal_run_with_sign_fraction_prefix_and_delimiters(self):
        for source,expected in (('WEIGHT=-12.5 kg / 99',-12.5),('abc +12.25/34',12.25),('\0\x80-.75 rest',-.75),
                                ('+.125',.125),('12.',12.0),('1,234.5',1.0),('A=428.259;B=7',428.259),('000.50',.5)):
            for st in (False,True):
                e=self.checked(['STOR(SourceA,RealDest);'],st=st);e.memory.write('SourceA',source);e.step()
                self.assertEqual(e.memory.read('RealDest'),coerce(expected,'REAL'))

    def test_stor_float32_rounding_matches_the_saved_binary_value(self):
        e=self.checked(['STOR(SourceA,RealDest);']);e.memory.write('SourceA','15.3001');e.step()
        self.assertEqual(e.memory.read('RealDest'),15.300100326538086)

    def test_stor_uses_the_first_decimal_in_exponent_like_text(self):
        for st in (False, True):
            engine = self.checked(['STOR(SourceA,RealDest);'], st=st)
            for source, expected in (('WT=2e+3/99', 2.0), ('-1.25E-3', -1.25), ('-.75e2', -0.75)):
                with self.subTest(source=source, structured_text=st):
                    engine.memory.write('SourceA', source)
                    engine.step()
                    self.assertEqual(engine.memory.read('RealDest'), expected)

    def test_stor_rounds_decimal_midpoints_directly_to_binary32(self):
        cases = (
            ('1.0000000596046447753906249', 0x3F800000),
            ('1.000000059604644775390625', 0x3F800000),
            ('1.0000000596046447753906251', 0x3F800001),
            ('1.0000001788139343261718749', 0x3F800001),
            ('1.000000178813934326171875', 0x3F800002),
            ('-1.0000000596046447753906251', 0xBF800001),
        )
        for st in (False, True):
            engine = self.checked(['STOR(SourceA,RealDest);'], st=st)
            for source, bits in cases:
                with self.subTest(source=source, structured_text=st):
                    engine.memory.write('SourceA', f'WT={source}/99')
                    engine.step()
                    self.assertEqual(struct.pack('>f', engine.memory.read('RealDest')),
                                     struct.pack('>I', bits))

    def test_stor_preserves_signed_zero_and_rounds_at_subnormal_boundaries(self):
        # 2^-150 is the midpoint between zero and the smallest subnormal.
        half_subnormal = 5**150
        half_to_normal = (2**24 - 1) * half_subnormal
        cases = (
            (f'0.{half_subnormal - 1:0150d}', 0),
            (f'0.{half_subnormal:0150d}', 0),
            (f'-0.{half_subnormal:0150d}', 0x80000000),
            (f'0.{half_subnormal + 1:0150d}', 1),
            (f'0.{half_to_normal - 1:0150d}', 0x007FFFFF),
            (f'0.{half_to_normal:0150d}', 0x00800000),
        )
        for source, bits in cases:
            with self.subTest(bits=bits):
                self.assertEqual(struct.pack('>f', parse_real(source)), struct.pack('>I', bits))

    def test_stor_rounds_to_maximum_finite_real_before_overflow_boundary(self):
        boundary = 2**128 - 2**103
        engine = self.checked(['MOV(77,SpeedCommand);', 'STOR(SourceA,RealDest);',
                               'XIC(S:MINOR)OTE(RunLatch);'])
        for sign, bits in ((1, 0x7F7FFFFF), (-1, 0xFF7FFFFF)):
            with self.subTest(sign=sign):
                engine.memory.write('SourceA', str(sign * (boundary - 1)))
                engine.step()
                self.assertEqual(struct.pack('>f', engine.memory.read('RealDest')),
                                 struct.pack('>I', bits))

                engine.memory.write('SourceA', str(sign * boundary))
                engine.memory.write('SpeedCommand', 123)
                engine.step()
                self.assertEqual(struct.pack('>f', engine.memory.read('RealDest')),
                                 struct.pack('>I', bits))
                self.assertEqual(engine.memory.read('SpeedCommand'), 77)
                self.assertTrue(engine.memory.read('RunLatch'))

    def test_successful_string_number_conversions_publish_same_rung_status(self):
        for instruction, dest, values in (
            ('STOD', 'Result', (('WT=-12.5', -12), ('WT=-.7', 0), ('WT=12.5', 12))),
            ('STOR', 'RealDest', (('WT=-12.5', -12.5), ('-0.' + '0' * 50 + '1', -0.0), ('WT=12.5', 12.5))),
        ):
            with self.subTest(instruction=instruction):
                e = self.checked([
                    f'ADD(-1,-128,StatusByte)[XIC(StartPB){instruction}(SourceA,{dest}),XIO(StartPB)]'
                    '[XIC(S:N)OTE(ConversionFlags[0]),XIC(S:Z)OTE(ConversionFlags[1]),'
                    'XIC(S:V)OTE(ConversionFlags[2]),XIC(S:C)OTE(ConversionFlags[3])];',
                    'XIC(S:N)OTE(ConversionFlags[4]);',
                    'CPT(SpeedCommand,1/Count);',
                ], mutate=conversion_status_fixture)
                memory = e.memory
                memory.write('Count', 1)
                memory.write('StartPB', False)
                e.step()
                self.assertEqual(memory.read(dest), 99)
                self.assertEqual(memory.read('ConversionFlags'), [False, False, True, True, False])

                memory.write('StartPB', True)
                for source, expected in values:
                    memory.write('SourceA', source)
                    e.step()
                    self.assertEqual(memory.read(dest), expected)
                    self.assertEqual(memory.read('ConversionFlags'),
                                     [expected < 0, expected == 0, False, True, False])

                memory.write('SourceA', '-1')
                memory.write('Count', 0)
                before = copy.deepcopy(memory.values)
                with self.assertRaisesRegex(ModelError, 'zero'):
                    e.step()
                self.assertEqual(memory.values, before)
                memory.write('Count', 1)
                e.step()
                self.assertEqual(memory.read(dest), -1)
                self.assertEqual(memory.read('ConversionFlags'), [True, False, False, True, False])

    def test_ladder_numeric_conversion_uses_the_first_group_before_missing_bytes(self):
        for instruction, prefix, expected in (
            ('STOD', 'WT=-12.', -12),
            ('STOD', 'OFFSET=-.7', 0),
            ('STOD', 'COUNT=34/', 34),
            ('STOR', 'WT=-12.5/', -12.5),
            ('STOR', 'OFFSET=.75\0', 0.75),
            ('STOR', 'VALUE=34e/', 34.0),
            ('STOR', 'VALUE=2e', 2.0),
            ('STOR', 'VALUE=-1.25E+', -1.25),
        ):
            destination = 'Result' if instruction == 'STOD' else 'RealDest'
            for st in (False, True):
                with self.subTest(instruction=instruction, prefix=prefix, structured_text=st):
                    engine = self.checked([f'{instruction}(SourceA,{destination});'], st=st)
                    memory = engine.memory
                    memory.write('SourceA', prefix + '9')
                    key, parts, _ = memory.resolve(f'SourceA.DATA[{len(prefix)}]')
                    memory.store(key, parts, None)
                    if st:
                        before = copy.deepcopy(memory.values)
                        with self.assertRaisesRegex(ModelError, 'unknown active DATA'):
                            engine.step()
                        self.assertEqual(memory.values, before)
                    else:
                        engine.step()
                        self.assertEqual(memory.read(destination), expected)
                        self.assertEqual(memory.read('SourceA.LEN'), len(prefix) + 1)

    def test_ladder_numeric_conversion_retries_when_missing_bytes_can_change_the_result(self):
        for instruction, prefix, completion, expected in (
            ('STOD', 'COUNT=12', '3', 123),
            ('STOD', 'OFFSET=.', '4', 0),
            ('STOD', 'LABEL/', '7', 7),
            ('STOR', 'WT=-12.', '5', -12.5),
        ):
            with self.subTest(instruction=instruction, prefix=prefix):
                destination = 'Result' if instruction == 'STOD' else 'RealDest'
                engine = self.checked(['MOV(77,SpeedCommand);', f'{instruction}(SourceA,{destination});'])
                memory = engine.memory
                memory.write('SourceA', prefix + completion)
                address = f'SourceA.DATA[{len(prefix)}]'
                key, parts, _ = memory.resolve(address)
                memory.store(key, parts, None)
                before = copy.deepcopy(memory.values)
                with self.assertRaisesRegex(ModelError, 'unknown active DATA'):
                    engine.step()
                self.assertEqual(memory.values, before)
                self.assertEqual(engine.scan_count, 0)
                memory.write(address, ord(completion))
                engine.step()
                self.assertEqual(memory.read(destination), expected)
                self.assertEqual(memory.read('SpeedCommand'), 77)

    def test_confirmed_stod_overflow_with_unknown_suffix(self):
        engine = self.checked(['STOD(SourceA,Result);', 'XIC(S:MINOR)OTE(RunLatch);'])
        memory = engine.memory
        memory.write('SourceA', '2147483648/9')
        key, parts, _ = memory.resolve('SourceA.DATA[11]')
        memory.store(key, parts, None)
        engine.step()
        self.assertEqual(memory.read('Result'), 0)
        self.assertTrue(memory.read('RunLatch'))

    def test_stor_establishes_unknown_destination(self):
        e=self.checked(['STOR(SourceA,RealDest);']);e.memory.values['realdest']=None;e.step()
        self.assertEqual(e.memory.read('RealDest'),123.0)

    def test_stor_no_digits_and_malformed_input_fail_explicitly(self):
        for source in ('','abc','-','.', '--12.5','1.2.3'):
            e=self.checked(['STOR(SourceA,RealDest);']);e.memory.write('SourceA',source);before=copy.deepcopy(e.memory.values)
            with self.assertRaises(ModelError):e.step()
            self.assertEqual(e.memory.values,before)

    def test_stor_st_overflow_rolls_back_and_underflow_uses_float32_rounding(self):
        e=self.checked(['STOR(SourceA,RealDest);'], st=True);e.memory.write('SourceA','9'*40);before=copy.deepcopy(e.memory.values)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(e.memory.values,before)
        e=self.checked(['STOR(SourceA,RealDest);']);e.memory.write('SourceA','0.'+'0'*60+'1');e.step()
        self.assertEqual(e.memory.read('RealDest'),0.0)

    def test_stod_keeps_only_the_integer_part_of_the_first_decimal_in_ladder_and_st(self):
        cases = (('W=-.75/99', 0), ('+.125 234', 0), ('-0.99', 0),
                 ('W=0000012.75 kg / 99', 12), ('W=-12.75 kg', -12),
                 ('-2147483648.99', -2147483648), ('2147483647.99', 2147483647),
                 ('N/A', 0))
        for st in (False, True):
            e = self.checked(['STOD(SourceA,Result);'], st=st)
            for source, expected in cases:
                with self.subTest(st=st, source=source):
                    e.memory.write('SourceA', source)
                    e.memory.write('Result', 99)
                    e.step()
                    self.assertEqual(e.memory.read('Result'), expected)

    def test_stod_range_failure_clears_the_integer_and_continues_in_ladder(self):
        def narrow(root):
            tag = root.find('./Controller/Tags/Tag[@Name="Result"]')
            tag.set('DataType', 'SINT')
            tag.find('Data/DataValue').set('DataType', 'SINT')

        for value in ('128.1', '-129.1', '9' * 82):
            with self.subTest(value=value):
                e = self.checked(['MOV(77,SpeedCommand);', 'STOD(SourceA,Result);',
                                  'XIC(S:MINOR)OTE(RunLatch);'], mutate=narrow)
                e.memory.write('SourceA', value)
                e.step()
                self.assertEqual(e.memory.read('Result'), 0)
                self.assertEqual(e.memory.read('SpeedCommand'), 77)
                self.assertTrue(e.memory.read('RunLatch'))
                self.assertEqual((e.scan_count, e.time_ms), (1, 10))

        e = self.checked(['SpeedCommand := 77;', 'STOD(SourceA,Result);'], st=True, mutate=narrow)
        e.memory.write('SourceA', '128.1')
        before = copy.deepcopy(e.memory.values)
        with self.assertRaisesRegex(ModelError, 'SINT overflow'):
            e.step()
        self.assertEqual(e.memory.values, before)

    def test_dtos_real_rounds_binary32_to_signed_dint_in_ladder_and_st(self):
        for st in (False, True):
            e = self.checked(['DTOS(RealSource,Dest);'], st=st)
            for value, text in ((0.5, '0'), (-0.5, '0'), (2.5, '2'), (3.5, '4'),
                                (-2.5, '-2'), (-3.5, '-4'), (2.50000001, '2'),
                                (2.5000003, '3'), (2147483520, '2147483520'),
                                (-2147483648, '-2147483648')):
                with self.subTest(st=st, value=value):
                    e.memory.write('RealSource', value)
                    e.step()
                    self.assertEqual(e.memory.string('Dest'), text)
                    self.assertEqual(e.memory.read('Dest.LEN'), len(text))

    def test_dtos_real_overflow_or_nonfinite_rolls_back(self):
        for value, pattern in ((2147483648.0, 'DINT overflow'), (-2147483904.0, 'DINT overflow'),
                               (math.inf, 'finite'), (math.nan, 'finite')):
            with self.subTest(value=value):
                e = self.checked(['MOV(77,SpeedCommand);', 'DTOS(RealSource,Dest);'])
                e.memory.values['realsource'] = value
                original_speed = e.memory.read('SpeedCommand')
                with self.assertRaisesRegex(ModelError, pattern):
                    e.step()
                self.assertEqual(e.memory.string('Dest'), 'TAIL')
                self.assertEqual(e.memory.read('SpeedCommand'), original_speed)
                self.assertEqual((e.scan_count, e.time_ms), (0, 0))

    def test_dtos_real_legacy_profile_remains_blocked_and_integer_input_still_works(self):
        def older(root):
            root.find('Controller').set('ProcessorType', '1756-L75')
        self.assertTrue(self.engine(['DTOS(RealSource,Dest);'], mutate=older).blockers)
        for mutate in (None, older):
            e = self.checked(['DTOS(-123,Dest);'], mutate=mutate)
            e.step()
            self.assertEqual(e.memory.string('Dest'), '-123')

    def test_rtos_fixed_nine_digit_profile_matches_reference_example(self):
        e=self.checked(['RTOS(RealSource,Dest);']);e.step();self.assertEqual(e.memory.string('Dest'),'15.3001003')
        for value,text in ((2.75,'2.75'),(-2.75,'-2.75'),(0.0,'0'),(-0.0,'-0'),(100.0,'100')):
            e.memory.write('RealSource',value);e.step();self.assertEqual(e.memory.string('Dest'),text)

    def test_rtos_expands_exponents_to_fixed_decimal_without_locale(self):
        e=self.checked(['RTOS(RealSource,Dest);','STOR(Dest,RealDest);'])
        for value in (1e20,1e-20,3.4028234663852886e38,1.401298464324817e-45,-1.401298464324817e-45):
            e.memory.write('RealSource',value);e.step();text=e.memory.string('Dest')
            self.assertNotIn('e',text.lower());self.assertNotIn(',',text)
            self.assertEqual(struct.pack('<f',e.memory.read('RealDest')),struct.pack('<f',e.memory.read('RealSource')))

    def test_finite_binary32_round_trip_property_across_exponent_range(self):
        e=self.checked(['RTOS(RealSource,Dest);','STOR(Dest,RealDest);']);rng=random.Random(648)
        words=[0,0x80000000,1,0x80000001,0x7f7fffff,0xff7fffff]+[rng.getrandbits(32) for _ in range(256)]
        for word in words:
            value=struct.unpack('<f',struct.pack('<I',word))[0]
            if not math.isfinite(value):continue
            e.memory.write('RealSource',value);e.step()
            self.assertEqual(struct.pack('<f',e.memory.read('RealDest')),struct.pack('<I',word))

    def test_rtos_unknown_nonfinite_source_and_inactive_data_fail_without_output(self):
        for value in (None,float('inf'),float('nan')):
            e=self.checked(['RTOS(RealSource,Dest);']);e.memory.values['realsource']=value
            with self.assertRaises(ModelError):e.step()
            self.assertEqual(e.memory.string('Dest'),'TAIL')

    def test_invalid_source_len_or_active_bytes_fault_and_inactive_tail_is_not_read(self):
        for name in ('LOWER','UPPER','STOR'):
            destination = 'RealDest' if name == 'STOR' else 'Dest'
            for st, length in ((False, -1), (False, None), (True, 83)):
                e = self.checked([f'{name}(SourceA,{destination});'], st=st)
                e.memory.values['sourcea']['LEN'] = length
                with self.assertRaises(ModelError):e.step()
            e=self.checked([f'{name}(SourceA,{"RealDest" if name=="STOR" else "Dest"});']);e.memory.values['sourcea']['DATA'][0]=None
            with self.assertRaisesRegex(ModelError,'unknown'):e.step()
            e=self.checked([f'{name}(SourceA,{"RealDest" if name=="STOR" else "Dest"});']);e.memory.values['sourcea']['DATA'][20]=None;e.step()

    def test_custom_string_elements_udt_members_and_aliases(self):
        for st in (False,True):
            e=self.checked(['LOWER(Texts[Index],Alias);','UPPER(Alias,Texts[1]);','RTOS(RealSource,Alias);','STOR(Alias,RealDest);'],
                           st=st,mutate=fixtures.StringOperationTests.custom_strings)
            e.step();self.assertEqual(e.memory.string('Texts[1]'),'ABCD');self.assertEqual(e.memory.string('Record.Text'),'15.3001003')
            self.assertEqual(e.memory.read('RealDest'),e.memory.read('RealSource'))

    def test_st_string_capacity_failure_rolls_back_earlier_writes(self):
        for name in ('LOWER','UPPER','RTOS'):
            e=self.checked(['SpeedCommand := 77;',f'{name}({"RealSource" if name=="RTOS" else "SourceA"},Record.Text);'],
                           st=True, mutate=fixtures.StringOperationTests.custom_strings)
            if name=='RTOS':e.memory.write('RealSource',1e30)
            else:e.memory.write('SourceA','A'*17)
            before=copy.deepcopy(e.memory.values)
            with self.assertRaisesRegex(ModelError,'capacity'):e.step()
            self.assertEqual(e.memory.values,before);self.assertEqual((e.time_ms,e.scan_count),(0,0))
            self.assertEqual(e.scheduler_description()['tasks'][0]['executions'],0)

    def test_ladder_case_conversions_check_destination_size_before_active_bytes(self):
        for name, expected in (('LOWER', 'abcdefghijklmnop'), ('UPPER', 'ABCDEFGHIJKLMNOP')):
            for st in (False, True):
                with self.subTest(instruction=name, structured_text=st):
                    prefix = 'SpeedCommand := 77;' if st else 'MOV(77,SpeedCommand);'
                    logic = [prefix, f'{name}(SourceA,Alias);']
                    if not st:
                        logic.append('XIC(S:MINOR)OTE(RunLatch);')
                    engine = self.checked(logic, st=st, mutate=fixtures.StringOperationTests.custom_strings)
                    memory = engine.memory
                    memory.write('SourceA', 'AbCdEfGhIjKlMnOpQ')
                    key, parts, _ = memory.resolve('SourceA.DATA[0]')
                    memory.store(key, parts, None)
                    if st:
                        before = copy.deepcopy(memory.values)
                        with self.assertRaisesRegex(ModelError, 'unknown active DATA'):
                            engine.step()
                        self.assertEqual(memory.values, before)
                    else:
                        original = copy.deepcopy(memory.read('Alias'))
                        engine.step()
                        self.assertEqual(memory.read('Alias'), original)
                        self.assertTrue(memory.read('RunLatch'))
                        self.assertEqual(memory.read('SpeedCommand'), 77)
                        memory.write('SourceA.LEN', 83)
                        engine.step()
                        self.assertTrue(memory.read('RunLatch'))
                        self.assertEqual(memory.read('Alias'), original)

                    memory.write('SourceA.LEN', 16)
                    before = copy.deepcopy(memory.values)
                    with self.assertRaisesRegex(ModelError, 'unknown active DATA'):
                        engine.step()
                    self.assertEqual(memory.values, before)
                    self.assertEqual((engine.time_ms, engine.scan_count), (0, 0) if st else (20, 2))
                    memory.write('SourceA.DATA[0]', ord('A'))
                    engine.step()
                    self.assertEqual(memory.string('Alias'), expected)
                    self.assertEqual(memory.read('SpeedCommand'), 77)

    def test_real_aliases_and_constant_sources_are_supported(self):
        def aliases(root):
            tags=root.find('./Controller/Tags');tags.find('Tag[@Name="SourceA"]').set('Constant','true')
            for name,target in (('RealAlias','RealSource'),('DestAlias','RealDest')):
                E.SubElement(tags,'Tag',Name=name,DataType='REAL',TagType='Alias',AliasFor=target)
        e=self.checked(['RTOS(RealAlias,Dest);','STOR(SourceA,DestAlias);'],mutate=aliases);e.step()
        self.assertEqual(e.memory.string('Dest'),'15.3001003');self.assertEqual(e.memory.read('RealDest'),123.0)

    def test_st_executes_calls_after_assignments_and_late_failure_rolls_back(self):
        e=self.checked("SourceA := 'value=-12.5'; STOR(SourceA,RealDest); RTOS(RealDest,Dest); LOWER(Dest,SourceB);",st=True);e.step()
        self.assertEqual(e.memory.string('Dest'),'-12.5');self.assertEqual(e.memory.read('RealDest'),-12.5)
        e=self.checked("SpeedCommand := 77; LOWER(SourceA,Dest); RTOS(RealSource,SourceB); SourceA := 'invalid'; STOR(SourceA,RealDest);",st=True)
        before=copy.deepcopy(e.memory.values)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(e.memory.values,before)

    def test_st_rtos_guards_live_data_and_leaves_tail_available(self):
        engine = self.checked(
            'FOR Dest.DATA[Index] := 0 TO 2 DO RTOS(RealSource,Dest); END_FOR;', st=True,
        )
        memory = engine.memory
        before = copy.deepcopy(memory.values)
        with self.assertRaisesRegex(ModelError, 'FOR body cannot write an active counter'):
            engine.step()
        self.assertEqual(memory.values, before)
        self.assertEqual(engine.scan_count, 0)

        memory.write('Index', 20)
        engine.step()
        self.assertEqual(memory.string('Dest'), '15.3001003')
        self.assertEqual(memory.read('Dest.DATA[20]'), 3)

    def test_st_for_dependency_contract_includes_all_four_destinations(self):
        for name in ('LOWER','UPPER','RTOS'):
            source='RealSource' if name=='RTOS' else 'SourceA'
            e=self.engine(f'FOR Index := 0 TO Dest.LEN DO {name}({source},Dest); END_FOR;',st=True)
            self.assertTrue(e.blockers);self.assertIn('bounds',str(e.blockers))
        e=self.engine('FOR Index := 0 TO TRUNC(RealDest) DO STOR(SourceA,RealDest); END_FOR;',st=True)
        self.assertTrue(e.blockers);self.assertIn('bounds',str(e.blockers))
        e=self.checked('FOR Index := 0 TO Limit DO STOR(SourceA,RealDest); LOWER(SourceA,Dest); END_FOR;',st=True);e.step()
        self.assertEqual(e.memory.read('RealDest'),123.0);self.assertEqual(e.memory.string('Dest'),'abc123abc')

    def test_wrong_types_constants_literals_and_arities_remain_blocked(self):
        for text in ('LOWER(SourceA,RealDest);','UPPER(RealSource,Dest);','STOR(SourceA,Result);','RTOS(Result,Dest);',
                     'RTOS(15.3,Dest);','STOR(SourceA,RealDest,Result);','LOWER(SourceA);','LOWER(SourceA,SourceA.DATA);'):
            self.assertTrue(self.engine([text]).blockers,text)
        for name,dest in (('LOWER','Dest'),('UPPER','Dest'),('STOR','RealDest'),('RTOS','Dest')):
            def constant(root):root.find(f'./Controller/Tags/Tag[@Name="{dest}"]').set('Constant','true')
            source='RealSource' if name=='RTOS' else 'SourceA'
            self.assertTrue(self.engine([f'{name}({source},{dest});'],mutate=constant).blockers)
        for dtype in ('LINT','LREAL','DINT','BOOL'):
            def dtype_change(root):
                tag=root.find('./Controller/Tags/Tag[@Name="RealSource"]');tag.set('DataType',dtype);tag.find('Data/DataValue').set('DataType',dtype)
            self.assertTrue(self.engine(['RTOS(RealSource,Dest);'],mutate=dtype_change).blockers)

    def test_profile_and_report_keep_native_formatting_and_status_unqualified(self):
        def old(root):root.find('Controller').set('ProcessorType','1756-L75')
        self.assertTrue(self.engine(['LOWER(SourceA,Dest);'],mutate=old).blockers)
        report=self.checked(['LOWER(SourceA,Dest);']).report()['string_conversions']
        self.assertEqual(report['instructions'],['LOWER','RTOS','STOR','UPPER']);self.assertEqual(report['languages'],['RLL','ST'])
        for name in ('native_formatting_parity','native_math_status','native_fault_classification'):self.assertFalse(report[name])

    def test_aoi_string_inout_real_input_and_real_output_bindings(self):
        for st in (False,True):
            def aoi(root):
                c=root.find('Controller')
                definition=E.SubElement(c.find('AddOnInstructionDefinitions'),'AddOnInstructionDefinition',Name='ConvertText',Class='Standard',ExecutePrescan='false',ExecutePostscan='false',ExecuteEnableInFalse='false')
                params=E.SubElement(definition,'Parameters')
                for name,dtype,usage,required in (('EnableIn','BOOL','Input','false'),('EnableOut','BOOL','Output','false'),
                                               ('Buffer','STRING','InOut','true'),('Value','REAL','Input','true'),('Result','REAL','Output','true')):
                    E.SubElement(params,'Parameter',Name=name,DataType=dtype,Usage=usage,Required=required,Visible=required,TagType='Base')
                E.SubElement(definition,'LocalTags')
                routine=E.SubElement(E.SubElement(definition,'Routines'),'Routine',Name='Logic',Type='ST' if st else 'RLL')
                content=E.SubElement(routine,'STContent' if st else 'RLLContent')
                for i,text in enumerate(('LOWER(Buffer,Buffer);','UPPER(Buffer,Buffer);','RTOS(Value,Buffer);','STOR(Buffer,Result);')):
                    if st:E.SubElement(content,'Line',Number=str(i)).text=text
                    else:E.SubElement(E.SubElement(content,'Rung',Number=str(i),Type='N'),'Text').text=text
                tag=E.SubElement(c.find('Tags'),'Tag',Name='Instance',DataType='ConvertText',TagType='Base')
                obj=E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'Structure',DataType='ConvertText')
                for name,dtype in (('EnableIn','BOOL'),('EnableOut','BOOL'),('Value','REAL'),('Result','REAL')):
                    E.SubElement(obj,'DataValueMember',Name=name,DataType=dtype,Value='0')
            e=self.checked(['ConvertText(Instance,SourceA,RealSource,RealDest);'],mutate=aoi);e.step()
            self.assertEqual(e.memory.string('SourceA'),'15.3001003');self.assertEqual(e.memory.read('RealDest'),e.memory.read('RealSource'))


    def test_bundled_string_lab_conversion_examples(self):
        from pathlib import Path
        from logixlab.model import Project
        from logixlab.runtime import Engine
        e=Engine(Project(Path(__file__).resolve().parents[1]/'samples/StringLab.L5X'));self.assertEqual(e.blockers,[]);e.step()
        for prefix in ('','St'):
            self.assertEqual(e.memory.string(prefix+'Lowered'),'abc 09')
            self.assertEqual(e.memory.string(prefix+'Uppered'),'ABC 09')
            self.assertEqual(e.memory.read(prefix+'ParsedReal'),-12.5)
            self.assertEqual(e.memory.string(prefix+'FormattedReal'),'15.3001003')


if __name__=='__main__':unittest.main()
