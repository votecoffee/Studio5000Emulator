"""Exact typed AOI Inputs with existing copied-parameter lifecycle and rollback."""
import copy
import math
import unittest
from pathlib import Path
from xml.etree import ElementTree as E

import test_addons as fixtures
from logixlab.model import ModelError

SAMPLE=Path(__file__).resolve().parents[1]/'samples/AOIConstantsLab.L5X'
VALUES={'Signed':9007199254740993,'Unsigned':4294967295,'Largest':18446744073709551615,'Precise':1.0000000000000002}
LITERALS=dict(zip(VALUES,('9007199254740993L','4294967295U','18446744073709551615UL','1.0000000000000002L')))


TEMPORAL_CASES = (
    ('ShortDelay', 'TIME32', 'T32#-1ms_2us', -1002),
    ('MicroDelay', 'TIME', 'T#1s_3us', 1000003),
    ('FineDelay', 'LTIME', 'LT#1s_1ns', 1000000001),
    ('DateStamp', 'DT', 'DT#2026-01-01-05:30:00.000_001(UTC+05:30)', 1767225600000001),
    ('FineStamp', 'LDT', 'LDT#2026-01-01-00:00:00.000_000_001', 1767225600000000001),
)


def temporal_project(*, st=False, overrides=None, outputs=None):
    root = E.parse(SAMPLE).getroot()
    controller = root.find('Controller')
    definition = controller.find('./AddOnInstructionDefinitions/AddOnInstructionDefinition')
    definition.set('Name', 'LabTemporalTransfer')
    parameters = definition.find('Parameters')
    for parameter in list(parameters)[2:]:
        parameters.remove(parameter)
    tags = controller.find('Tags')
    instance = tags.find('Tag[@Name="TypedInputs"]')
    instance.set('Name', 'Temporal')
    instance.set('DataType', 'LabTemporalTransfer')
    state = instance.find('Data/Structure')
    state.set('DataType', 'LabTemporalTransfer')
    for member in list(state)[2:]:
        state.remove(member)

    for usage, suffix in (('Input', ''), ('Output', 'Out')):
        for name, dtype, _, _ in TEMPORAL_CASES:
            E.SubElement(parameters, 'Parameter', Name=name+suffix, DataType=dtype,
                         Usage=usage, Required='true', Visible='true')
            E.SubElement(state, 'DataValueMember', Name=name+suffix, DataType=dtype, Value='0')

    for name, dtype, _, ticks in TEMPORAL_CASES:
        for suffix, value in (('Tag', ticks), ('Result', 0)):
            tag = E.SubElement(tags, 'Tag', Name=name+suffix, TagType='Base', DataType=dtype)
            E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'DataValue',
                         DataType=dtype, Value=str(value))

    args = [str((overrides or {}).get(name, literal)) for name, _, literal, _ in TEMPORAL_CASES]
    dests = [(outputs or {}).get(name, name+'Result') for name, _, _, _ in TEMPORAL_CASES]
    call = 'LabTemporalTransfer(' + ','.join(['Temporal', *args, *dests]) + ');'
    main = controller.find('./Programs/Program/Routines/Routine')
    body = definition.find('./Routines/Routine')
    if st:
        main.remove(main.find('RLLContent'))
        main.set('Type', 'ST')
        E.SubElement(E.SubElement(main, 'STContent'), 'Line', Number='0').text = (
            f'IF Enabled THEN {call} ParameterLateGuard := 1/ParameterLateDivisor; END_IF;')
        body.remove(body.find('RLLContent'))
        body.set('Type', 'ST')
        E.SubElement(E.SubElement(body, 'STContent'), 'Line', Number='0').text = ' '.join(
            f'{name}Out := {name};' for name, _, _, _ in TEMPORAL_CASES)
    else:
        main.find('./RLLContent/Rung/Text').text = 'XIC(Enabled)' + call
        body.find('./RLLContent/Rung/Text').text = ''.join(
            f'MOV({name},{name}Out)' for name, _, _, _ in TEMPORAL_CASES) + ';'
    return root


def floating_project(*, st=False, output_type='REAL', result_type='LREAL',
                     input_type='REAL', source_type='LREAL'):
    root = E.parse(SAMPLE).getroot()
    controller = root.find('Controller')
    definition = controller.find('./AddOnInstructionDefinitions/AddOnInstructionDefinition')
    parameters = definition.find('Parameters')
    instance = controller.find('./Tags/Tag[@Name="TypedInputs"]/Data/Structure')
    for collection in (parameters, instance):
        for member in list(collection)[2:]:
            collection.remove(member)
    for name, dtype, usage in (('Source', source_type, 'Input'), ('Result', result_type, 'Output')):
        E.SubElement(parameters, 'Parameter', Name=name, DataType=dtype, Usage=usage,
                     Required='true', Visible='true')
        E.SubElement(instance, 'DataValueMember', Name=name, DataType=dtype, Value='0')
    for name, dtype in (('Incoming', input_type), ('Published', output_type)):
        tag = E.SubElement(controller.find('Tags'), 'Tag', Name=name, DataType=dtype)
        E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'DataValue', DataType=dtype, Value='0')
    main = controller.find('./Programs/Program/Routines/Routine')
    call = 'LabTypedInputs(TypedInputs,Incoming,Published);'
    if st:
        main.remove(main.find('RLLContent'))
        main.set('Type', 'ST')
        E.SubElement(E.SubElement(main, 'STContent'), 'Line', Number='0').text = call
    else:
        main.find('RLLContent/Rung/Text').text = call
    definition.find('./Routines/Routine/RLLContent/Rung/Text').text = 'NOP();'
    return root


class AOILiteralTests(unittest.TestCase):
    setUp=fixtures.AddOnTests.setUp
    engine=fixtures.AddOnTests.engine

    def typed(self,values=None,*,mutate=None,logic=None,tail=(),checked=True):
        self.root=E.parse(SAMPLE).getroot();c=self.root.find('Controller')
        args=['TypedInputs',*(LITERALS|dict(values or {})).values(),*(name+'Result' for name in VALUES)]
        content=c.find('./Programs/Program/Routines/Routine/RLLContent');content.clear()
        for i,text in enumerate(['XIC(Enabled)LabTypedInputs('+','.join(args)+');',*tail]):
            E.SubElement(E.SubElement(content,'Rung',Number=str(i),Type='N'),'Text').text=text
        for name,value in (('TestDivisor',1),('TestGuard',0)):
            tag=E.SubElement(c.find('Tags'),'Tag',Name=name,DataType='DINT',TagType='Base')
            E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType='DINT',Value=str(value))
        if logic is not None:
            c.find('.//AddOnInstructionDefinition/Routines/Routine/RLLContent/Rung/Text').text=logic
        if mutate:mutate(self.root)
        e=self.engine()
        if checked:self.assertEqual(e.blockers,[])
        return e

    def snapshot(self,e):
        return copy.deepcopy((e.memory.values,e.memory.frames,e.addons.instances,e.last_timer,
                              e.scan_count,e.time_ms,e.trace,e.scheduler_description()))

    def enabled(self,e):e.memory.write('Enabled',True);e.step()

    def test_floating_inputs_and_outputs_preserve_runtime_exceptions(self):
        for st in (False, True):
            with self.subTest(st=st):
                self.root = floating_project(st=st)
                engine = self.engine()
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                for value in (math.inf, -math.inf, math.nan):
                    memory.write_floating_exception('Incoming', value)
                    memory.write_floating_exception('TypedInputs.Result', value)
                    engine.step()
                    for ref in ('TypedInputs.Source', 'Published'):
                        actual = memory.read(ref)
                        if math.isnan(value):
                            self.assertTrue(math.isnan(actual), ref)
                        else:
                            self.assertEqual(actual, value, ref)
                memory.write('Incoming', 1.25)
                memory.write('TypedInputs.Result', 1.0000000000000002)
                engine.step()
                self.assertEqual(memory.read('Published'), 1.0)
                self.assertEqual(memory.read('TypedInputs.Result'), 1.0000000000000002)
                memory.write('Incoming', 9.0)
                memory.write('TypedInputs.Result', 1e100)
                with self.assertRaisesRegex(ModelError, 'REAL.*(range|overflow|finite)|too large'):
                    engine.step()
                self.assertEqual(engine.scan_count, 4)
                self.assertEqual(memory.read('TypedInputs.Source'), 1.25)
                self.assertEqual(memory.read('Published'), 1.0)

    def test_wide_numeric_outputs_convert_with_checked_range_and_direct_real_rounding(self):
        for st in (False, True):
            for source, dest, value, expected, overflow in (
                ('ULINT', 'REAL', (1 << 60) + (1 << 36) + 1, float((1 << 60) + (1 << 37)), None),
                ('LINT', 'UDINT', 4294967295, 4294967295, -1),
                ('LREAL', 'ULINT', 3.5, 4, -1.0),
                ('ULINT', 'LINT', (1 << 63) - 1, (1 << 63) - 1, 1 << 63),
            ):
                with self.subTest(st=st, source=source, dest=dest):
                    self.root = floating_project(st=st, output_type=dest, result_type=source)
                    engine = self.engine()
                    self.assertEqual(engine.blockers, [])
                    memory = engine.memory
                    memory.write('TypedInputs.Result', value)
                    engine.step()
                    self.assertEqual(memory.read('Published'), expected)

                    if overflow is not None:
                        memory.write('Incoming', 1.25)
                        memory.write('TypedInputs.Result', overflow)
                        with self.assertRaisesRegex(ModelError, f'{dest} overflow'):
                            engine.step()
                        self.assertEqual(engine.scan_count, 1)
                        self.assertEqual(memory.read('TypedInputs.Source'), 0)
                        self.assertEqual(memory.read('Published'), expected)

    def test_wide_numeric_input_tags_convert_with_checked_range_and_direct_real_rounding(self):
        for st in (False, True):
            for source, dest, value, expected, overflow in (
                ('ULINT', 'REAL', (1 << 60) + (1 << 36) + 1, float((1 << 60) + (1 << 37)), None),
                ('LINT', 'UDINT', 4294967295, 4294967295, -1),
                ('LREAL', 'ULINT', 3.5, 4, -1.0),
                ('ULINT', 'LINT', (1 << 63) - 1, (1 << 63) - 1, 1 << 63),
            ):
                with self.subTest(st=st, source=source, dest=dest):
                    self.root = floating_project(st=st, input_type=source, source_type=dest)
                    engine = self.engine()
                    self.assertEqual(engine.blockers, [])
                    memory = engine.memory
                    memory.write('Incoming', value)
                    engine.step()
                    self.assertEqual(memory.read('TypedInputs.Source'), expected)

                    if overflow is not None:
                        memory.write('Incoming', overflow)
                        with self.assertRaisesRegex(ModelError, f'{dest} overflow'):
                            engine.step()
                        self.assertEqual(engine.scan_count, 1)
                        self.assertEqual(memory.read('TypedInputs.Source'), expected)

    def test_temporal_inputs_and_outputs_preserve_exact_ticks_in_ladder_and_st(self):
        for st in (False, True):
            with self.subTest(st=st):
                overrides = None if st else {'MicroDelay': 'MicroDelayTag'}
                self.root = temporal_project(st=st, overrides=overrides)
                e = self.engine()
                self.assertEqual(e.blockers, [])
                e.memory.write('MicroDelayTag', -7)
                e.step()
                self.assertEqual(e.memory.read('FineStampResult', allow_time=True), 0)
                if not st:
                    self.assertEqual(e.memory.read('Temporal.MicroDelay', allow_time=True), -7)
                    self.assertEqual(e.memory.read('Temporal.FineStamp', allow_time=True), 1767225600000000001)
                self.enabled(e)
                for name, _, _, ticks in TEMPORAL_CASES:
                    expected = -7 if not st and name == 'MicroDelay' else ticks
                    self.assertEqual(e.memory.read(name+'Result', allow_time=True), expected)
                report = e.report()['add_on_instructions']['temporal_parameters']
                self.assertEqual(set(report['types']), {dtype for _, dtype, _, _ in TEMPORAL_CASES})

    def test_temporal_aoi_copies_roll_back_with_a_later_fault(self):
        self.root = temporal_project(overrides={'FineStamp': 'FineStampTag'})
        e = self.engine()
        self.assertEqual(e.blockers, [])
        self.assertEqual(e.memory.read('Temporal.FineStamp', allow_time=True), 1767225600000000001)
        e.memory.write('FineStampTag', 1767225600000000002)
        e.memory.write('Enabled', True)
        e.memory.write('ParameterLateDivisor', 0)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'zero'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        e.memory.write('ParameterLateDivisor', 1)
        e.step()
        self.assertEqual(e.memory.read('FineStampResult', allow_time=True), 1767225600000000002)

    def test_temporal_aoi_converts_precision_and_bridges_date_ticks(self):
        for st in (False, True):
            with self.subTest(st=st):
                self.root = temporal_project(st=st, overrides={
                    'MicroDelay': 'FineDelayTag', 'FineStamp': 'RawDateTicks'},
                    outputs={'MicroDelay': 'PublishedDelay', 'FineStamp': 'PublishedDateTicks'})
                tags = self.root.find('./Controller/Tags')
                for name, kind, value in (('RawDateTicks', 'LINT', 1767225600000000001),
                                          ('PublishedDelay', 'LTIME', 0), ('PublishedDateTicks', 'LINT', 0)):
                    tag = E.SubElement(tags, 'Tag', Name=name, DataType=kind)
                    E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'),
                                 'DataValue', DataType=kind, Value=str(value))
                tags.find('Tag[@Name="FineDelayTag"]/Data/DataValue').set('Value', '25001000')
                engine = self.engine()
                self.assertEqual(engine.blockers, [])
                self.enabled(engine)
                self.assertEqual(engine.memory.read('Temporal.MicroDelay', allow_time=True), 25001)
                self.assertEqual(engine.memory.read('PublishedDelay', allow_time=True), 25001000)
                self.assertEqual(engine.memory.read('PublishedDateTicks'), 1767225600000000001)
                engine.memory.write('FineDelayTag', 25001001)
                with self.assertRaisesRegex(ModelError, 'would discard fractional ticks'):
                    engine.step()
                self.assertEqual(engine.scan_count, 1)
                self.assertEqual(engine.memory.read('PublishedDelay', allow_time=True), 25001000)

    def test_temporal_aoi_rejects_mismatched_immediates_and_copied_tags(self):
        invalid_inputs = (
            '1', '1L', 'T#1us', 'MicroDelayTag',
            'LDT#2026-01-01-00:00:00.000_000_0001',
        )
        for argument in invalid_inputs:
            with self.subTest(argument=argument):
                self.root = temporal_project(overrides={'FineStamp': argument})
                self.assertTrue(self.engine().blockers)
        for destination in ('MicroDelayResult', 'UnsignedResult', 'LT#1ns'):
            with self.subTest(destination=destination):
                self.root = temporal_project(outputs={'FineStamp': destination})
                self.assertTrue(self.engine().blockers)

    def test_prescan_copies_all_typed_inputs_without_running_logic(self):
        e=self.typed()
        for name,value in VALUES.items():
            self.assertEqual(e.memory.read('TypedInputs.'+name),value)
            self.assertEqual(e.memory.read(name+'Result'),0)
        self.assertFalse(e.memory.read('TypedInputs.EnableIn'));self.assertFalse(e.memory.read('TypedInputs.EnableOut'))

    def test_enabled_logic_copies_exact_inputs_and_outputs(self):
        e=self.typed();self.enabled(e)
        for name,value in VALUES.items():self.assertEqual(e.memory.read(name+'Result'),value)
        self.assertNotEqual(e.memory.read('PreciseResult'),1.0)
        self.assertIs(type(e.memory.read('LargestResult')),int)

    def test_false_calls_refresh_inputs_but_retain_external_outputs(self):
        e=self.typed();e.memory.write('TypedInputs.Signed',-7);e.memory.write('SignedResult',-9);e.step()
        self.assertEqual(e.memory.read('TypedInputs.Signed'),VALUES['Signed'])
        self.assertEqual(e.memory.read('SignedResult'),-9);self.assertFalse(e.memory.read('TypedInputs.EnableOut'))

    def test_enableinfalse_routine_uses_existing_output_copy_rules(self):
        def false_mode(root):
            d=root.find('.//AddOnInstructionDefinition');d.set('ExecuteEnableInFalse','true')
            routine=E.SubElement(d.find('Routines'),'Routine',Name='EnableInFalse',Type='RLL')
            E.SubElement(E.SubElement(E.SubElement(routine,'RLLContent'),'Rung',Number='0',Type='N'),'Text').text='MOV(-1L,SignedOut);'
        e=self.typed(mutate=false_mode);e.step()
        self.assertEqual(e.memory.read('SignedResult'),-1);self.assertFalse(e.memory.read('TypedInputs.EnableOut'))

    def test_input_parameter_writes_do_not_change_the_configured_constant(self):
        e=self.typed(logic='MOV(Signed,SignedOut)MOV(7L,Signed);');self.enabled(e)
        self.assertEqual(e.memory.read('SignedResult'),VALUES['Signed']);self.assertEqual(e.memory.read('TypedInputs.Signed'),7)
        e.step();self.assertEqual(e.memory.read('SignedResult'),VALUES['Signed'])

    def test_signs_suffixes_and_declared_ranges(self):
        e=self.typed({'Signed':'-9223372036854775808l','Unsigned':'+4294967295u','Largest':'18446744073709551615uL','Precise':'-1.5e2l'})
        self.enabled(e)
        for name,value in {'Signed':-(1<<63),'Unsigned':(1<<32)-1,'Largest':(1<<64)-1,'Precise':-150.0}.items():
            self.assertEqual(e.memory.read(name+'Result'),value)

    def test_invalid_or_mismatched_typed_values_block_while_false(self):
        for name,text in [('Signed','9223372036854775808L'),('Unsigned','-1U'),
                          ('Largest','18446744073709551616UL'),('Precise','1e309L'),
                          ('Signed','1U'),('Unsigned','1L'),('Largest','1U'),('Precise','1L'),
                          ('Signed','16#1_0000_0000_0000_0000L')]:
            e=self.typed({name:text},checked=False);self.assertTrue(e.blockers,(name,text))

    def test_outputs_and_inout_parameters_still_reject_constants(self):
        def output(root):
            text=root.find('./Controller/Programs/Program/Routines/Routine/RLLContent/Rung/Text')
            text.text=text.text.replace(',SignedResult,',',0L,')
        self.assertTrue(self.typed(mutate=output,checked=False).blockers)
        def inout(root):root.find('.//Parameter[@Name="Signed"]').set('Usage','InOut')
        self.assertTrue(self.typed(mutate=inout,checked=False).blockers)

    def test_ordinary_real_literal_keeps_float32_before_lreal_copy(self):
        e=self.typed({'Precise':'16777217.0'});self.enabled(e)
        self.assertEqual(e.memory.read('PreciseResult'),16777216.0)
        e=self.typed({'Precise':'16777217.0L'});self.enabled(e)
        self.assertEqual(e.memory.read('PreciseResult'),16777217.0)

    def test_missing_saved_required_input_is_established_from_literal(self):
        def missing(root):
            obj=root.find('./Controller/Tags/Tag[@Name="TypedInputs"]/Data/Structure')
            obj.remove(obj.find('DataValueMember[@Name="Precise"]'))
        e=self.typed(mutate=missing);self.assertEqual(e.memory.read('TypedInputs.Precise'),VALUES['Precise'])
        self.enabled(e);self.assertEqual(e.memory.read('PreciseResult'),VALUES['Precise'])

    def test_later_fault_restores_copied_inputs_outputs_and_bindings(self):
        e=self.typed(tail=['CPT(TestGuard,1/TestDivisor);']);e.memory.write('Enabled',True)
        e.memory.write('TestDivisor',0);before=self.snapshot(e)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(self.snapshot(e),before)
        e.memory.write('TestDivisor',1);e.step();self.assertEqual(e.memory.read('LargestResult'),VALUES['Largest'])

    def test_nested_aoi_can_use_typed_constants_in_its_own_call(self):
        def nested(root):
            c=root.find('Controller');defs=c.find('AddOnInstructionDefinitions')
            d=E.SubElement(defs,'AddOnInstructionDefinition',Name='TypedWrapper',Class='Standard',ExecutePrescan='false',ExecutePostscan='false',ExecuteEnableInFalse='false')
            params=E.SubElement(d,'Parameters')
            for name,usage,dtype,required in [('EnableIn','Input','BOOL','false'),('EnableOut','Output','BOOL','false'),('Result','Output','LINT','true')]:
                E.SubElement(params,'Parameter',Name=name,DataType=dtype,Usage=usage,Required=required,Visible=required)
            locals=E.SubElement(d,'LocalTags')
            for name,dtype in [('Core','LabTypedInputs'),('U','UDINT'),('UL','ULINT'),('R','LREAL')]:E.SubElement(locals,'LocalTag',Name=name,DataType=dtype)
            content=E.SubElement(E.SubElement(E.SubElement(d,'Routines'),'Routine',Name='Logic',Type='RLL'),'RLLContent')
            E.SubElement(E.SubElement(content,'Rung',Number='0',Type='N'),'Text').text='LabTypedInputs(Core,16#0020000000000001L,8#37777777777U,2#1111111111111111111111111111111111111111111111111111111111111111UL,1.0000000000000002L,Result,U,UL,R);'
            obj=E.SubElement(E.SubElement(E.SubElement(c.find('Tags'),'Tag',Name='Wrapped',DataType='TypedWrapper',TagType='Base'),'Data',Format='Decorated'),'Structure',DataType='TypedWrapper')
            core=copy.deepcopy(c.find('./Tags/Tag[@Name="TypedInputs"]/Data/Structure'));core.tag='StructureMember';core.set('Name','Core');obj.append(core)
            for name,dtype in [('EnableIn','BOOL'),('EnableOut','BOOL'),('Result','LINT'),('U','UDINT'),('UL','ULINT'),('R','LREAL')]:
                E.SubElement(obj,'DataValueMember',Name=name,DataType=dtype,Value='0')
            c.find('./Programs/Program/Routines/Routine/RLLContent/Rung/Text').text='XIC(Enabled)TypedWrapper(Wrapped,SignedResult);'
        e=self.typed(mutate=nested);self.enabled(e)
        self.assertEqual(e.memory.read('SignedResult'),VALUES['Signed'])
        self.assertEqual(e.memory.read('Wrapped.Core.Precise'),VALUES['Precise'])

    def test_existing_st_call_and_definition_use_typed_inputs(self):
        def st(root):
            main=root.find('./Controller/Programs/Program/Routines/Routine');call=main.find('RLLContent/Rung/Text').text.partition(')')[2]
            main.remove(main.find('RLLContent'));main.set('Type','ST')
            E.SubElement(E.SubElement(main,'STContent'),'Line',Number='0').text='IF Enabled THEN '+call+' END_IF;'
            routine=root.find('.//AddOnInstructionDefinition/Routines/Routine');routine.remove(routine.find('RLLContent'));routine.set('Type','ST')
            E.SubElement(E.SubElement(routine,'STContent'),'Line',Number='0').text='SignedOut:=Signed; UnsignedOut:=Unsigned; LargestOut:=Largest; CPS(Precise,PreciseOut,1);'
        e=self.typed(mutate=st);self.enabled(e)
        self.assertEqual(e.memory.read('PreciseResult'),VALUES['Precise']);self.assertEqual(e.memory.read('LargestResult'),VALUES['Largest'])

    def test_public_sample_temporal_inout_and_output_restore_on_fault(self):
        self.root = E.parse(SAMPLE).getroot()
        e = self.engine()
        self.assertEqual(e.blockers, [])

        def results():
            return tuple(e.memory.read(ref, allow_time=True) for ref in ('ElapsedDelay', 'OffsetStamp'))

        e.step()
        self.assertEqual(results(), (0, 0))
        e.memory.write('RunTimeExample', True)
        e.step()
        self.assertEqual(results(), (1, 1767225600000000002))
        e.memory.write('ParameterLateDivisor', 0)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'zero'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        e.memory.write('ParameterLateDivisor', 1)
        e.step()
        self.assertEqual(results(), (2, 1767225600000000003))
        e.memory.write('RunTimeExample', False)
        e.step()
        self.assertEqual(results(), (2, 1767225600000000003))

    def test_public_sample_registration_menu_and_report(self):
        from logixlab.server import SAMPLES
        self.assertIn('AOIConstantsLab',SAMPLES)
        self.root=E.parse(SAMPLE).getroot();e=self.engine();self.assertEqual(e.blockers,[]);self.enabled(e)
        report=e.report()['add_on_instructions']['typed_inputs']
        self.assertEqual(set(report['types']),{'LINT','UDINT','ULINT','LREAL'});self.assertFalse(report['native_runtime_parity'])
        html=(SAMPLE.parents[1]/'web/index.html').read_text(encoding='utf8')
        app=(SAMPLE.parents[1]/'web/app.js').read_text(encoding='utf8')
        self.assertIn('id="aoi-constants-demo"',html);self.assertIn("loadDemo('AOIConstantsLab')",app)


if __name__=='__main__':unittest.main()
