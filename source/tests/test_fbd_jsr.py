"""FBD JSR/SBR/RET admission and reached cross-language parameter transfers."""
import copy
import math
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as E

from logixlab.model import ModelError, Project
from logixlab.routine_edits import record_revision
from logixlab.runtime import Engine


SAMPLES = Path(__file__).resolve().parents[1] / 'samples'
MAIN = 'MainProgram/MainRoutine'


class FunctionBlockCallTests(unittest.TestCase):
    def engine(self, mutate=None, *, sample='FBDCallLab', routine=''):
        source = SAMPLES / (sample + '.L5X')
        mode = 'routine' if routine else 'project'
        if mutate is None:
            return Engine(Project(source), mode, routine)
        root = E.parse(source)
        mutate(root)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'caller.L5X'
            root.write(path, encoding='utf-8', xml_declaration=True)
            return Engine(Project(path), mode, routine)

    @staticmethod
    def call_trace(engine):
        return [(visit['number'], visit['power']) for visit in engine.trace if visit.get('detail') == 'JSR'
                and visit.get('language') == 'FBD']

    def test_enabled_caller_copies_inputs_and_return_and_visits_nested_ladder(self):
        for routine in ('', MAIN):
            with self.subTest(routine=routine):
                engine = self.engine(routine=routine)
                self.assertEqual(engine.blockers, [])
                self.assertEqual(engine.project.instruction_counts['JSR'], 3)
                self.assertIn('mainprogram/computescale', engine.active)
                self.assertIn('mainprogram/countcalls', engine.active)
                self.assertIn('mainprogram/publishvalue', engine.active)
                self.assertEqual(engine.memory.read('CompletedCalls'), 0)
                self.assertEqual(engine.memory.read('Program:MainProgram.DiagramOutput'), 0)
                engine.step()
                self.assertEqual(engine.memory.read('ScaledValue'), 21)
                self.assertEqual(engine.memory.read('CompletedCalls'), 1)
                self.assertEqual(self.call_trace(engine), [('10', True)])
                boundaries = [(visit['number'], visit['detail']) for visit in engine.trace
                              if visit['routine'].lower().endswith('/publishvalue')]
                self.assertEqual(boundaries, [('20', 'SBR'), ('1', 'RET')])
                self.assertEqual(engine.memory.read('Program:MainProgram.DiagramOutput'), 21)
                engine.memory.write('RawValue', 10)
                engine.memory.write('Gain', -2)
                engine.step()
                self.assertEqual(engine.memory.read('ScaledValue'), -20)
                self.assertEqual(engine.memory.read('CompletedCalls'), 2)

    def test_false_enable_skips_unknown_inputs_and_preserves_result(self):
        engine = self.engine()
        engine.step()
        engine.memory.write('ExecuteCall', False)
        key, parts, _ = engine.memory.resolve('RawValue')
        engine.memory.store(key, parts, None)
        engine.step()
        self.assertEqual(engine.memory.read('ScaledValue'), 21)
        self.assertEqual(engine.memory.read('CompletedCalls'), 1)
        self.assertEqual(self.call_trace(engine), [('10', False)])

    def test_unwired_caller_is_enabled_and_reached_fault_rolls_back_nested_writes(self):
        def edit(root):
            sheet = root.find('.//Sheet')
            sheet.remove(sheet.find('Wire'))
            routine = root.find('.//STContent')
            routine[1].text = 'JSR(CountCalls,0);'
            routine[2].text = 'Product := Sample / Factor;'
            routine[3].text = 'JSR(PublishValue,1,Product,Product);'
        engine = self.engine(edit)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('ExecuteCall', False)
        engine.memory.write('Gain', 0)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.read('CompletedCalls'), 0)
        self.assertEqual(engine.memory.read('ScaledValue'), 0)
        self.assertEqual(engine.calls.stack, [])
        engine.memory.write('Gain', 1)
        engine.step()
        self.assertEqual(engine.memory.read('ScaledValue'), 7)
        self.assertEqual(engine.memory.read('CompletedCalls'), 1)

    def test_parameterless_call_into_fbd_and_sfc(self):
        def route(root):
            routines = root.find('.//Routines')
            caller = E.SubElement(routines, 'Routine', Name='Route', Type='FBD')
            sheet = E.SubElement(E.SubElement(caller, 'FBDContent'), 'Sheet', Number='1')
            E.SubElement(sheet, 'JSR', ID='1', Routine='Permissive')
            E.SubElement(sheet, 'JSR', ID='2', Routine='Cycle', In='', Ret='')
        engine = self.engine(route, sample='LanguageLab', routine='MainProgram/Route')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('StartRequest', True)
        engine.step()
        self.assertTrue(engine.memory.read('StartPermissive'))
        self.assertEqual(engine.sequential_charts.active_steps(engine.project.routines['mainprogram/cycle']), ('2',))
        self.assertEqual(self.call_trace(engine), [('1', True), ('2', True)])
        revised = copy.copy(engine.project)
        record_revision(engine.project, revised, MAIN.lower(), 0)
        self.assertEqual(revised.instruction_counts['JSR'], engine.project.instruction_counts['JSR'])

    def test_direct_ladder_call_and_unknown_enable(self):
        def route(root):
            root.find('.//JSR').attrib.update(Routine='CountCalls', In='', Ret='')
        engine = self.engine(route, routine=MAIN)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('CompletedCalls'), 1)
        key, parts, _ = engine.memory.resolve('ExecuteCall')
        engine.memory.store(key, parts, None)
        with self.assertRaisesRegex(ModelError, 'JSR EnableIn is unknown'):
            engine.step()
        self.assertEqual(engine.memory.read('CompletedCalls'), 1)

    def test_fbd_caller_uses_the_documented_alternate_transfer_attributes(self):
        def route(root):
            root.find('.//JSR').attrib.update(Routine='PublishValue', In='RawValue', Ret='ScaledValue')
            receive = root.find('.//SBR')
            receive.attrib.update(Routine='PublishValue', Ret=receive.attrib.pop('In'))
            returned = root.find('.//RET')
            returned.attrib.update(Routine='PublishValue', In=returned.attrib.pop('Ret'))
        engine = self.engine(route, routine=MAIN)
        self.assertEqual(engine.blockers, [])
        for raw in (7, -16):
            engine.memory.write('RawValue', raw)
            engine.step()
            self.assertEqual(engine.memory.read('ScaledValue'), raw)
            self.assertEqual(engine.memory.read('Program:MainProgram.DiagramInput'), raw)
        self.assertEqual(engine.project.instruction_counts['SBR'], 2)
        self.assertEqual(engine.project.instruction_counts['RET'], 2)

    def test_late_caller_fault_rolls_back_completed_fbd_transfer(self):
        def route(root):
            routines = root.find('.//Routines')
            routines.find('Routine[@Name="MainRoutine"]').set('Name', 'UnusedCaller')
            caller = E.SubElement(routines, 'Routine', Name='MainRoutine', Type='RLL')
            content = E.SubElement(caller, 'RLLContent')
            for number, source in enumerate(('JSR(PublishValue,1,RawValue,ScaledValue);', 'CPT(Gain,1/(Gain-3));')):
                E.SubElement(E.SubElement(content, 'Rung', Number=str(number), Type='N'), 'Text').text = source
        engine = self.engine(route)
        self.assertEqual(engine.blockers, [])
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.read('ScaledValue'), 0)
        self.assertEqual(engine.memory.read('Program:MainProgram.DiagramInput'), 0)
        self.assertEqual(engine.memory.read('Program:MainProgram.DiagramOutput'), 0)
        self.assertEqual(engine.calls.stack, [])
        engine.memory.write('Gain', 4)
        engine.step()
        self.assertEqual(engine.memory.read('ScaledValue'), 7)

    def test_fbd_transfer_boundary_validation(self):
        name = 'MainProgram/PublishValue'
        self.assertIn('requires a JSR caller', ' '.join(self.engine(routine=name).blockers))

        def duplicate(root):
            sheet = root.find('.//SBR/..')
            E.SubElement(sheet, 'RET', ID='25', Ret='DiagramOutput')

        def ambiguous(root):
            root.find('.//SBR').set('Ret', 'DiagramInput')

        def wire_boundary(root):
            sheet = root.find('.//SBR/..')
            E.SubElement(sheet, 'Wire', FromID='11', FromParam='In', ToID='1', ToParam='EnableIn')

        def main_ret(root):
            root.find('.//Program').set('MainRoutineName', 'PublishValue')

        for edit, expected in (
            (duplicate, 'Only one FBD RET'),
            (ambiguous, 'Ambiguous FBD SBR'),
            (wire_boundary, 'Invalid FBD destination pin'),
            (main_ret, 'RET in a main routine'),
        ):
            with self.subTest(edit=edit.__name__):
                self.assertIn(expected, ' '.join(self.engine(edit).blockers))

    def test_wired_call_samples_inputs_and_retains_output_while_disabled(self):
        engine = self.engine(sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        self.assertEqual(engine.trace, [])
        memory = engine.memory
        self.assertEqual(memory.read('Program:MainProgram.CallValue'), 0)
        for raw, enabled, result in ((7, True, 21), (8, False, 21), (9, True, 27)):
            with self.subTest(raw=raw):
                memory.write('RawValue', raw)
                memory.write('ExecuteCall', enabled)
                engine.step()
                self.assertEqual(memory.read('Published'), result)
                visits = {visit['detail']: visit for visit in engine.trace}
                jsr = visits['JSR']['pin_samples']
                self.assertEqual(jsr['CallResult'], {'type': 'DINT', 'value': result})
                if enabled:
                    self.assertEqual(visits['SBR']['pin_samples']['Sample']['value'], raw)
                    self.assertEqual(visits['RET']['pin_samples']['Scaled']['value'], result)
                else:
                    self.assertNotIn('SBR', visits)
                    self.assertNotIn('CallValue', jsr)
                    self.assertEqual(memory.read('Program:MainProgram.CallValue'), 7)

    def test_wired_call_passes_a_timestamp_with_exact_trace_values(self):
        def timestamp(root):
            for name in ('RawValue', 'CallValue', 'CallResult', 'Sample', 'Scaled', 'Published'):
                tag = root.find(f'.//Tag[@Name="{name}"]')
                tag.set('DataType', 'LDT')
                scalar = tag.find('./Data/DataValue')
                scalar.set('DataType', 'LDT')
                if name == 'RawValue':
                    scalar.set('Value', 'LDT#2026-01-01-00:00:00.000_000_001')
            sheet = root.find('.//Routine[@Name="ScaleSample"]/FBDContent/Sheet')
            for element in list(sheet):
                if element.tag in ('IRef', 'Function', 'Wire'):
                    sheet.remove(element)
            E.SubElement(sheet, 'Wire', FromID='1', FromParam='Sample', ToID='20', ToParam='Scaled')

        engine = self.engine(timestamp, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        expected = 1_767_225_600_000_000_001
        self.assertEqual(engine.memory.read('Published', allow_time=True), expected)
        visits = {visit['detail']: visit for visit in engine.trace}
        for op, pin in (('JSR', 'CallValue'), ('SBR', 'Sample'), ('RET', 'Scaled'), ('JSR', 'CallResult')):
            self.assertEqual(visits[op]['pin_samples'][pin], {'type': 'LDT', 'value': str(expected)})

    def test_wired_jsr_and_ret_convert_temporal_precision_exactly(self):
        def edit(root):
            for name, dtype in (('RawValue', 'LDT'), ('CallValue', 'DT'), ('Sample', 'DT'),
                                ('Scaled', 'LDT'), ('CallResult', 'LDT'), ('Published', 'LDT')):
                tag = root.find(f'.//Tag[@Name="{name}"]')
                tag.set('DataType', dtype)
                scalar = tag.find('Data/DataValue')
                scalar.attrib.update(DataType=dtype, Value='0')
            sheet = root.find('.//Routine[@Name="ScaleSample"]/FBDContent/Sheet')
            for element in list(sheet):
                if element.tag in ('IRef', 'Function', 'Wire'):
                    sheet.remove(element)
            E.SubElement(sheet, 'Wire', FromID='1', FromParam='Sample', ToID='20', ToParam='Scaled')

        engine = self.engine(edit, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        ticks = 1_767_225_600_000_001_000
        memory.write('RawValue', ticks)
        engine.step(10)
        self.assertEqual(memory.read('Program:MainProgram.CallValue', allow_time=True), ticks // 1000)
        self.assertEqual(memory.read('Published', allow_time=True), ticks)
        visits = {visit['detail']: visit for visit in engine.trace}
        self.assertEqual(visits['JSR']['pin_samples']['CallValue'], {'type': 'DT', 'value': str(ticks // 1000)})
        self.assertEqual(visits['RET']['pin_samples']['Scaled'], {'type': 'LDT', 'value': str(ticks)})

        memory.write('RawValue', ticks + 1)
        with self.assertRaisesRegex(ModelError, 'FBD wire to CallValue: .*would discard fractional ticks'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(memory.read('Published', allow_time=True), ticks)

    def test_wired_sbr_and_jsr_outputs_publish_exact_temporal_conversions(self):
        def edit(root):
            for name, dtype in (('RawValue', 'LDT'), ('CallValue', 'LDT'), ('Sample', 'LDT'),
                                ('Scaled', 'LDT'), ('CallResult', 'LDT'), ('Published', 'DT'),
                                ('Observed', 'LINT')):
                tag = root.find(f'.//Tag[@Name="{name}"]')
                if tag is None:
                    tag = E.SubElement(root.find('./Controller/Tags'), 'Tag', Name=name, TagType='Base')
                    E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'DataValue')
                tag.set('DataType', dtype)
                tag.find('Data/DataValue').attrib.update(DataType=dtype, Value='0')
            sheet = root.find('.//Routine[@Name="ScaleSample"]/FBDContent/Sheet')
            for element in list(sheet):
                if element.tag in ('IRef', 'Function', 'Wire'):
                    sheet.remove(element)
            E.SubElement(sheet, 'ORef', ID='21', Operand='Observed')
            E.SubElement(sheet, 'Wire', FromID='1', FromParam='Sample', ToID='21')
            E.SubElement(sheet, 'Wire', FromID='1', FromParam='Sample', ToID='20', ToParam='Scaled')

        engine = self.engine(edit, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        ticks = 1_767_225_600_000_001_000
        memory.write('RawValue', ticks)
        engine.step(10)
        self.assertEqual(memory.read('Observed'), ticks)
        self.assertEqual(memory.read('Published', allow_time=True), ticks // 1000)

        memory.write('RawValue', ticks + 1)
        with self.assertRaisesRegex(ModelError, 'FBD wire to Published: .*would discard fractional ticks'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(memory.read('Observed'), ticks)
        self.assertEqual(memory.read('Program:MainProgram.CallResult', allow_time=True), ticks)
        self.assertEqual(memory.read('Published', allow_time=True), ticks // 1000)

    @staticmethod
    def add_feedback_block(root, sheet, ident, name, opcode, dtype, inputs, output, saved):
        tag = E.SubElement(root.find('./Controller/Tags'), 'Tag', Name=name, TagType='Base', DataType=dtype)
        record = E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'Structure', DataType=dtype)
        for member, kind, value in (('EnableIn', 'BOOL', '1'), ('EnableOut', 'BOOL', '0'), *inputs,
                                    (output[0], output[1], saved)):
            E.SubElement(record, 'DataValueMember', Name=member, DataType=kind, Value=value)
        E.SubElement(sheet, 'Block', ID=ident, Type=opcode, Operand=name)

    @staticmethod
    def feedback_call_inputs(root):
        sheet = root.find('.//JSR/..')
        FunctionBlockCallTests.add_feedback_block(
            root, sheet, '3', 'CallGate', 'BNOT', 'FBD_BOOLEAN_NOT',
            (('In', 'BOOL', '0'),), ('Out', 'BOOL'), '0',
        )
        FunctionBlockCallTests.add_feedback_block(
            root, sheet, '4', 'PreviousRaw', 'TRN', 'FBD_TRUNCATE',
            (('Source', 'REAL', '0.0'),), ('Dest', 'DINT'), '4',
        )
        for arg, source, pin, current in (('EnableIn', '3', 'Out', 'In'),
                                           ('CallValue', '4', 'Dest', 'Source')):
            wire = sheet.find(f'Wire[@ToParam="{arg}"]')
            E.SubElement(sheet, 'Wire', FromID=wire.get('FromID'), ToID=source, ToParam=current)
            wire.tag = 'FeedbackWire'
            wire.attrib.update(FromID=source, FromParam=pin)

    def test_feedback_controls_jsr_enable_and_input_using_entry_values(self):
        engine = self.engine(self.feedback_call_inputs, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        for enable, raw, called, published in ((False, 7, False, 0),
                                               (True, 8, True, 21),
                                               (False, 9, False, 21),
                                               (False, 10, True, 27)):
            memory.write('ExecuteCall', enable)
            memory.write('RawValue', raw)
            engine.step()
            self.assertIs(memory.read('CallGate.Out'), not enable)
            self.assertEqual(memory.read('PreviousRaw.Dest'), raw)
            self.assertEqual(memory.read('Published'), published)
            self.assertEqual(self.call_trace(engine), [('10', called)])

    def test_feedback_into_ret_uses_saved_then_previous_output_across_sheets(self):
        def edit(root):
            sheet = root.find('.//RET/..')
            FunctionBlockCallTests.add_feedback_block(
                root, sheet, '3', 'ReturnDelay', 'TRN', 'FBD_TRUNCATE',
                (('Source', 'REAL', '0.0'),), ('Dest', 'DINT'), '4',
            )
            current = sheet.find('Wire[@ToParam="Scaled"]')
            current.attrib.update(ToID='3', ToParam='Source')
            E.SubElement(sheet, 'OCon', ID='23', Name='DelayedResult')
            E.SubElement(sheet, 'Wire', FromID='3', FromParam='Dest', ToID='23')
            body = root.find('.//Routine[@Name="ScaleSample"]/FBDContent')
            late = E.SubElement(body, 'Sheet', Number='2')
            ret = sheet.find('RET')
            sheet.remove(ret)
            late.append(ret)
            E.SubElement(late, 'ICon', ID='24', Name='delayedresult')
            E.SubElement(late, 'FeedbackWire', FromID='24', ToID='20', ToParam='Scaled')
        engine = self.engine(edit, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        for raw, expected in ((7, 4), (8, 21), (9, 24)):
            engine.memory.write('RawValue', raw)
            engine.step()
            self.assertEqual(engine.memory.read('ReturnDelay.Dest'), raw * 3)
            self.assertEqual(engine.memory.read('Published'), expected)

    def test_transfer_pins_connect_across_sheets(self):
        def layout(root):
            graph = root.find('.//Routine[@Name="ScaleSample"]/FBDContent')
            sheet = graph.find('Sheet')
            late = E.SubElement(graph, 'Sheet', Number='2')
            sbr = sheet.find('SBR')
            sheet.remove(sbr)
            late.append(sbr)
            E.SubElement(late, 'OCon', ID='7', Name='Received')
            E.SubElement(late, 'Wire', FromID='1', FromParam='sample', ToID='7')
            E.SubElement(sheet, 'ICon', ID='1', Name='received')
            del sheet.find('Wire[@FromID="1"]').attrib['FromParam']
        engine = self.engine(layout, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('Published'), 21)

    def test_disabled_wired_input_is_not_read_and_late_fault_rolls_back_transfers(self):
        def omitted(root):
            tags = root.find('./Controller/Tags')
            tag = E.SubElement(tags, 'Tag', Name='Omitted', TagType='Base', DataType='DINT', Dimensions='2')
            data = E.SubElement(tag, 'Data', Format='Decorated')
            array = E.SubElement(data, 'Array', DataType='DINT', Dimensions='2')
            E.SubElement(array, 'Element', Index='[0]', Value='0')
            root.find('.//IRef[@Operand="RawValue"]').set('Operand', 'Omitted[1]')
        engine = self.engine(omitted, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('ExecuteCall', False)
        engine.step()
        self.assertEqual(engine.memory.read('Published'), 0)
        engine.memory.write('ExecuteCall', True)
        with self.assertRaisesRegex(ModelError, 'parameter input is unknown'):
            engine.step()
        engine.memory.write('Omitted[1]', 2147483647)
        with self.assertRaisesRegex(ModelError, 'DINT overflow'):
            engine.step()
        self.assertEqual(engine.scan_count, 1)
        for name in ('CallValue', 'CallResult', 'Sample', 'Scaled'):
            self.assertEqual(engine.memory.read(f'Program:MainProgram.{name}'), 0)
        self.assertEqual(engine.calls.stack, [])

    def test_wired_jsr_and_ret_convert_numeric_values_before_transfer(self):
        def convert_wires(root):
            tag = root.find('.//Tag[@Name="RawValue"]')
            tag.set('DataType', 'REAL')
            tag.find('Data/DataValue').attrib.update(DataType='REAL', Value='2.5')
            root.find('.//IRef[@Operand="3"]').set('Operand', '1.25')

        engine = self.engine(convert_wires, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        engine.step()
        self.assertEqual(memory.read('Program:MainProgram.CallValue'), 2)
        self.assertEqual(memory.read('Published'), 2)
        memory.write('RawValue', 3.5)
        engine.step()
        self.assertEqual(memory.read('Program:MainProgram.CallValue'), 4)
        self.assertEqual(memory.read('Published'), 5)

        memory.write('RawValue', 2147483520.0)
        with self.assertRaisesRegex(ModelError, 'FBD wire to Scaled: DINT overflow'):
            engine.step()
        self.assertEqual(engine.scan_count, 2)
        self.assertEqual(memory.read('Program:MainProgram.CallValue'), 4)
        self.assertEqual(memory.read('Published'), 5)

        memory.write('RawValue', 2147483648.0)
        memory.write('ExecuteCall', False)
        engine.step()
        self.assertEqual(memory.read('Published'), 5)
        memory.write('ExecuteCall', True)
        with self.assertRaisesRegex(ModelError, 'FBD wire to CallValue: DINT overflow'):
            engine.step()
        self.assertEqual(engine.scan_count, 3)

    def test_wired_jsr_reports_nonfinite_conversion_to_integer(self):
        def edit(root):
            tag = root.find('.//Tag[@Name="RawValue"]')
            tag.set('DataType', 'REAL')
            tag.find('Data/DataValue').attrib.update(DataType='REAL', Value='2.5')

        engine = self.engine(edit, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        engine.step()
        memory = engine.memory
        before = [memory.read(name) for name in ('Program:MainProgram.CallValue', 'Published')]
        for value in (math.inf, -math.inf, math.nan):
            with self.subTest(value=value):
                memory.write_floating_exception('RawValue', value)
                with self.assertRaisesRegex(ModelError, 'FBD wire to CallValue: Nonfinite REAL cannot be stored in DINT'):
                    engine.step()
                self.assertEqual([memory.read(name) for name in ('Program:MainProgram.CallValue', 'Published')], before)
                self.assertEqual(engine.scan_count, 1)
                self.assertEqual(engine.calls.stack, [])

    def test_wired_jsr_and_ret_forward_floating_exceptions(self):
        def edit(root):
            for name, dtype in (('RawValue', 'REAL'), ('CallValue', 'LREAL'), ('Sample', 'LREAL'),
                                ('Scaled', 'REAL'), ('CallResult', 'REAL'), ('Published', 'REAL')):
                tag = root.find(f'.//Tag[@Name="{name}"]')
                tag.set('DataType', dtype)
                tag.find('Data/DataValue').attrib.update(DataType=dtype, Value='0')
            sheet = root.find('.//Routine[@Name="ScaleSample"]/FBDContent/Sheet')
            for element in list(sheet):
                if element.tag in ('IRef', 'Function', 'Wire'):
                    sheet.remove(element)
            E.SubElement(sheet, 'Wire', FromID='1', FromParam='Sample', ToID='20', ToParam='Scaled')

        engine = self.engine(edit, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        for value in (float('inf'), float('-inf'), float('nan')):
            with self.subTest(value=value):
                memory.write_floating_exception('RawValue', value)
                engine.step(10)
                for tag in ('Published', 'Program:MainProgram.CallValue', 'Program:MainProgram.Scaled'):
                    actual = memory.read(tag)
                    if math.isnan(value):
                        self.assertTrue(math.isnan(actual))
                    else:
                        self.assertEqual(actual, value)
        self.assertEqual(engine.scan_count, 3)

    def test_wired_calls_require_valid_pin_directions_types_and_nonoverlap(self):
        for message, edit in (
                ('Invalid FBD source pin', lambda r: r.find('.//Wire[@FromParam="Sample"]').set('FromParam', 'None')),
                ('matching scalar types', lambda r: r.find('.//IRef[@Operand="RawValue"]').set('Operand', 'TRUE')),
                ('routine boundaries', lambda r: r.find('.//Wire[@FromParam="Sample"]').set('ToID', '1')),
                ('overlap', lambda r: r.find('.//ORef').set('Operand', 'CallValue')),
        ):
            with self.subTest(message=message):
                engine = self.engine(edit, sample='FBDWiredCallLab')
                self.assertIn(message, str(engine.blockers))
                self.assertEqual(engine.prescan_count, 0)

    def test_wired_jsr_uses_common_transfer_with_st_callee(self):
        def structured(root):
            routine = root.find('.//Routine[@Name="ScaleSample"]')
            routine.set('Type', 'ST')
            routine.remove(routine.find('FBDContent'))
            content = E.SubElement(routine, 'STContent')
            for index, text in enumerate(('SBR(Sample);', 'Scaled := Sample * 3;', 'RET(Scaled);')):
                E.SubElement(content, 'Line', Number=str(index)).text = text
        engine = self.engine(structured, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('Published'), 21)

    @staticmethod
    def indexed_calls(root):
        tags = root.find('./Controller/Tags')
        for name, value in (('Slot', '0'), ('NextSlot', '1')):
            tag = E.SubElement(tags, 'Tag', Name=name, DataType='DINT', TagType='Base')
            E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'),
                         'DataValue', DataType='DINT', Value=value)
        for name, saved in (('Received', ('101', '102')), ('Results', ('201', '202'))):
            tag = E.SubElement(tags, 'Tag', Name=name, DataType='DINT', TagType='Base', Dimensions='2')
            array = E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'),
                                 'Array', DataType='DINT', Dimensions='2')
            for index, value in enumerate(saved):
                E.SubElement(array, 'Element', Index=f'[{index}]', Value=value)
        root.find('.//JSR').attrib.update(In='NextSlot CallValue', Ret='Results[Slot]')
        root.find('.//Wire[@FromParam="CallResult"]').set('FromParam', 'Results[Slot]')
        root.find('.//SBR').set('In', 'Slot Received[Slot]')
        root.find('.//Wire[@FromParam="Sample"]').set('FromParam', 'Received[Slot]')

    def test_indexed_source_pins_follow_captured_cells_after_the_callee_changes_the_index(self):
        engine = self.engine(self.indexed_calls, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        for before, after, sample, result in ((0, 1, 7, 21), (1, 0, 8, 24)):
            with self.subTest(before=before):
                self.assertEqual(memory.read('Slot'), before)
                memory.write('NextSlot', after)
                memory.write('RawValue', sample)
                engine.step()
                self.assertEqual(memory.read('Slot'), after)
                self.assertEqual(memory.read(f'Received[{before}]'), sample)
                self.assertEqual(memory.read(f'Results[{before}]'), result)
                self.assertEqual(memory.read('Published'), result)
                visits = {visit['detail']: visit for visit in engine.trace}
                self.assertEqual(visits['SBR']['pin_samples']['Received[Slot]']['value'], sample)
                self.assertEqual(visits['JSR']['pin_samples']['Results[Slot]']['value'], result)
        self.assertEqual(memory.read('Received'), [7, 8])
        self.assertEqual(memory.read('Results'), [21, 24])
        memory.write('ExecuteCall', False)
        memory.write('Slot', 1)
        engine.step()
        self.assertEqual(memory.read('Published'), 24)
        self.assertEqual(memory.read('Received'), [7, 8])
        self.assertEqual(self.call_trace(engine), [('10', False)])

    def test_indexed_return_bounds_roll_back_earlier_wire_input_and_recover(self):
        def out_of_range(root):
            self.indexed_calls(root)
            root.find('.//Tag[@Name="Slot"]/Data/DataValue').set('Value', '2')

        engine = self.engine(out_of_range, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        with self.assertRaisesRegex(ModelError, 'Array index outside bounds'):
            engine.step()
        self.assertEqual(engine.scan_count, 0)
        self.assertEqual(engine.calls.stack, [])
        self.assertEqual(memory.read('Results'), [201, 202])
        self.assertEqual(memory.read('Received'), [101, 102])
        self.assertEqual(memory.read('Program:MainProgram.CallValue'), 0)
        memory.write('Slot', 0)
        engine.step()
        self.assertEqual(memory.read('Published'), 21)

    def test_unwired_indexed_ret_selects_at_return_time(self):
        def return_selected_cell(root):
            self.indexed_calls(root)
            ret = root.find('.//RET')
            ret.set('Ret', 'Received[Slot]')
            sheet = root.find('.//RET/..')
            for element in list(sheet):
                if element.tag in ('IRef', 'Function', 'Wire'):
                    sheet.remove(element)

        engine = self.engine(return_selected_cell, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('Slot'), 1)
        self.assertEqual(engine.memory.read('Received'), [7, 102])
        self.assertEqual(engine.memory.read('Results'), [102, 202])
        self.assertEqual(engine.memory.read('Published'), 102)

    @staticmethod
    def indexed_wire_destinations(root):
        FunctionBlockCallTests.indexed_calls(root)
        tags = root.find('./Controller/Tags')
        for source, name in (('Received', 'WiredInputs'), ('Results', 'WiredReturns')):
            tag = copy.deepcopy(tags.find(f'Tag[@Name="{source}"]'))
            tag.set('Name', name)
            tags.append(tag)
        jsr = root.find('.//JSR')
        jsr.attrib.update(In='CallValue WiredInputs[CallValue]', Ret='CallResult Results[Slot]')
        caller = root.find('.//JSR/..')
        caller.find('Wire[@ToParam="CallValue"]').set('ToParam', 'WiredInputs[CallValue]')
        E.SubElement(caller, 'IRef', ID='3', Operand='NextSlot')
        # Put the selector wire first so an eager write would redirect the second.
        caller.insert(0, E.Element('Wire', FromID='3', ToID='10', ToParam='CallValue'))

        callee = root.find('.//RET/..')
        callee.find('RET').set('Ret', 'Scaled WiredReturns[Scaled]')
        callee.find('Wire[@ToParam="Scaled"]').set('ToParam', 'WiredReturns[Scaled]')
        E.SubElement(callee, 'IRef', ID='3', Operand='NextSlot')
        callee.insert(0, E.Element('Wire', FromID='3', ToID='20', ToParam='Scaled'))

    def test_indexed_wired_jsr_and_ret_capture_before_their_wires_change_indices(self):
        engine = self.engine(self.indexed_wire_destinations, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        for before, after, raw, result in ((0, 1, 7, 21), (1, 0, 8, 24)):
            memory.write('NextSlot', after)
            memory.write('RawValue', raw)
            engine.step()
            self.assertEqual(memory.read('Program:MainProgram.CallValue'), after)
            self.assertEqual(memory.read('Program:MainProgram.Scaled'), after)
            self.assertEqual(memory.read(f'WiredInputs[{before}]'), raw)
            self.assertEqual(memory.read(f'WiredReturns[{before}]'), result)
            self.assertEqual(memory.read('Published'), result)
            visits = {visit['detail']: visit for visit in engine.trace}
            self.assertEqual(visits['JSR']['pin_samples']['WiredInputs[CallValue]']['value'], raw)
            self.assertEqual(visits['RET']['pin_samples']['WiredReturns[Scaled]']['value'], result)
        self.assertEqual(memory.read('WiredInputs'), [7, 8])
        self.assertEqual(memory.read('WiredReturns'), [21, 24])

    def test_disabled_jsr_skips_indexed_wire_destination_until_enabled(self):
        engine = self.engine(self.indexed_wire_destinations, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('Program:MainProgram.CallValue', 2)
        memory.write('ExecuteCall', False)
        engine.step()
        self.assertEqual(memory.read('WiredInputs'), [101, 102])
        self.assertEqual(memory.read('Published'), 201)
        memory.write('ExecuteCall', True)
        with self.assertRaisesRegex(ModelError, 'Array index outside bounds'):
            engine.step()
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(memory.read('Program:MainProgram.CallValue'), 2)
        memory.write('Program:MainProgram.CallValue', 0)
        engine.step()
        self.assertEqual(memory.read('Published'), 21)

    def test_indexed_wire_overlap_rolls_back_the_caller_and_recovers_at_a_distinct_slot(self):
        def overlap(root):
            self.indexed_wire_destinations(root)
            root.find('.//RET').set('Ret', 'WiredReturns[0] WiredReturns[Scaled]')
            root.find('.//Wire[@ToParam="Scaled"]').set('ToParam', 'WiredReturns[0]')

        engine = self.engine(overlap, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        with self.assertRaisesRegex(ModelError, r'FBD wired parameter overlap at WiredReturns\[0\]'):
            engine.step()
        self.assertEqual(engine.scan_count, 0)
        self.assertEqual(memory.read('WiredInputs'), [101, 102])
        self.assertEqual(memory.read('WiredReturns'), [201, 202])
        memory.write('Program:MainProgram.Scaled', 1)
        engine.step()
        self.assertEqual(memory.read('WiredReturns'), [1, 21])
        self.assertEqual(memory.read('Published'), 21)

    @staticmethod
    def shared_wire_output_array(root):
        FunctionBlockCallTests.indexed_wire_destinations(root)
        root.find('.//ORef[@Operand="Published"]').set('Operand', 'WiredInputs[NextSlot]')

    def test_indexed_jsr_input_and_output_reference_can_write_distinct_cells(self):
        engine = self.engine(self.shared_wire_output_array, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        engine.step()
        self.assertEqual(memory.read('WiredInputs'), [7, 21])
        memory.write('NextSlot', 0)
        memory.write('RawValue', 8)
        engine.step()
        self.assertEqual(memory.read('WiredInputs'), [24, 8])
        memory.write('ExecuteCall', False)
        engine.step()
        self.assertEqual(memory.read('WiredInputs'), [21, 8])

    def test_output_reference_overlap_rolls_back_jsr_and_uses_the_captured_parameter_cell(self):
        engine = self.engine(self.shared_wire_output_array, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('NextSlot', 0)
        with self.assertRaisesRegex(ModelError, r'FBD ORef and wired parameter overlap at WiredInputs\[0\]'):
            engine.step()
        self.assertEqual(engine.scan_count, 0)
        self.assertEqual(memory.read('WiredInputs'), [101, 102])
        self.assertEqual(memory.read('WiredReturns'), [201, 202])
        self.assertEqual(engine.calls.stack, [])
        memory.write('NextSlot', 1)
        engine.step()
        self.assertEqual(memory.read('WiredInputs'), [7, 21])

    @staticmethod
    def latched_wire_parameter_inputs(root, *, indexed=True):
        if indexed:
            FunctionBlockCallTests.indexed_wire_destinations(root)
            caller_ref = 'WiredInputs[CallValue]'
            callee_ref = 'WiredReturns[Scaled]'
        else:
            caller_ref = 'CallValue'
            callee_ref = 'Scaled'

        tags = root.find('./Controller/Tags')
        for name, value in (('BeforeCall', '0'), ('BeforeReturn', '0')):
            tag = E.SubElement(tags, 'Tag', Name=name, TagType='Base', DataType='DINT')
            E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'),
                         'DataValue', DataType='DINT', Value=value)
        for sheet, operand, dest in (
            (root.find('.//JSR/..'), caller_ref, 'BeforeCall'),
            (root.find('.//RET/..'), callee_ref, 'BeforeReturn'),
        ):
            E.SubElement(sheet, 'IRef', ID='31', Operand=operand)
            E.SubElement(sheet, 'ORef', ID='32', Operand=dest)
            E.SubElement(sheet, 'Wire', FromID='31', ToID='32')

    def test_fixed_iref_keeps_value_from_before_jsr_or_ret_wire_updates(self):
        engine = self.engine(lambda root: self.latched_wire_parameter_inputs(root, indexed=False),
                             sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        engine.step()
        self.assertEqual(memory.read('BeforeCall'), 0)
        self.assertEqual(memory.read('BeforeReturn'), 0)
        self.assertEqual(memory.read('Published'), 21)
        memory.write('RawValue', 8)
        engine.step()
        self.assertEqual(memory.read('BeforeCall'), 7)
        self.assertEqual(memory.read('BeforeReturn'), 21)
        self.assertEqual(memory.read('Published'), 24)

    def test_indexed_iref_latches_selected_cell_before_jsr_or_ret_updates_array_and_index(self):
        engine = self.engine(self.latched_wire_parameter_inputs, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        for next_slot, raw, latched_call, latched_return, published in (
            (1, 7, 101, 201, 21),
            (0, 8, 102, 202, 24),
            (1, 9, 7, 21, 27),
        ):
            memory.write('NextSlot', next_slot)
            memory.write('RawValue', raw)
            engine.step()
            self.assertEqual(memory.read('BeforeCall'), latched_call)
            self.assertEqual(memory.read('BeforeReturn'), latched_return)
            self.assertEqual(memory.read('Published'), published)

    def test_ret_checks_cells_published_by_output_references_before_returning(self):
        def edit(root):
            self.indexed_wire_destinations(root)
            sheet = root.find('.//RET/..')
            E.SubElement(sheet, 'ORef', ID='21', Operand='WiredReturns[NextSlot]')
            E.SubElement(sheet, 'Wire', FromID='3', ToID='21')

        engine = self.engine(edit, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('NextSlot', 0)
        with self.assertRaisesRegex(ModelError, r'FBD ORef and wired parameter overlap at WiredReturns\[0\]'):
            engine.step()
        self.assertEqual(memory.read('WiredInputs'), [101, 102])
        self.assertEqual(memory.read('WiredReturns'), [201, 202])
        memory.write('NextSlot', 1)
        engine.step()
        self.assertEqual(memory.read('WiredReturns'), [21, 1])
        self.assertEqual(memory.read('Published'), 21)

    def test_wired_ret_can_use_an_operand_named_enablein(self):
        def return_name(root):
            tag = root.find('.//Tag[@Name="Scaled"]')
            tag.set('Name', 'EnableIn')
            root.find('.//RET').set('Ret', 'EnableIn')
            root.find('.//Wire[@ToParam="Scaled"]').set('ToParam', 'EnableIn')
        engine = self.engine(return_name, sample='FBDWiredCallLab')
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('Published'), 21)

    def test_call_target_parameter_pin_and_recursion_errors(self):
        for attribute, value, expected in (
            ('Routine', 'Missing', 'is missing'),
            ('Routine', 'MainRoutine', 'cannot call a main routine'),
            ('In', 'RawValue', 'counts must match'),
            ('In', 'RawValue ExecuteCall', 'types and array dimensions must match'),
            ('Ret', 'Gain ScaledValue', 'counts must match'),
            ('EnablePin', 'In', 'Invalid FBD destination pin'),
        ):
            def change(root):
                if attribute == 'EnablePin':
                    root.find('.//Wire').set('ToParam', value)
                else:
                    root.find('.//JSR').set(attribute, value)
            with self.subTest(attribute=attribute, value=value):
                self.assertIn(expected, ' '.join(self.engine(change).blockers))

        def recursive(root):
            routines = root.find('.//Routines')
            route = E.SubElement(routines, 'Routine', Name='Route', Type='FBD')
            sheet = E.SubElement(E.SubElement(route, 'FBDContent'), 'Sheet', Number='1')
            E.SubElement(sheet, 'JSR', ID='1', Routine='ComputeScale', In='RawValue Gain', Ret='ScaledValue')
            root.find('.//STContent')[3].text = 'JSR(Route,0);'
        self.assertIn('Recursive JSR/FOR cycle', ' '.join(self.engine(recursive, routine=MAIN).blockers))


if __name__ == '__main__':
    unittest.main()
