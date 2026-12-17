"""Program scan boundaries for L5X parameter connections."""
from copy import deepcopy
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

from logixlab.gsv_configuration import configure_module_connection
from logixlab.model import ModelError, Project
from logixlab.runtime import Engine
import test_task_scheduler as fixtures
from test_st_counter import record as counter_record
from test_st_oneshot import record as oneshot_record
from test_st_timers import logic as st_logic, record as timer_record


def tag(tags, name, usage='Local', value=0, dtype='DINT'):
    node = ET.SubElement(tags, 'Tag', Name=name, Usage=usage, TagType='Base', DataType=dtype)
    ET.SubElement(ET.SubElement(node, 'Data', Format='Decorated'), 'DataValue',
                  DataType=dtype, Value=str(value))
    return node


def connections(root, *, event=False, fault=False):
    controller = root.find('Controller')
    producer, consumer = controller.findall('./Programs/Program')
    tag(producer.find('Tags'), 'Command', 'Input')
    tag(producer.find('Tags'), 'Result', 'Output', 5)
    tag(consumer.find('Tags'), 'Sample', 'Input')
    tag(consumer.find('Tags'), 'Published', 'Public', -1)
    tag(controller.find('Tags'), 'Mirrored')
    tag(controller.find('Tags'), 'Observed')
    tag(controller.find('Tags'), 'Divisor', value=0 if fault else 1)
    producer_logic = producer.find('.//RLLContent')
    if event:
        ET.SubElement(ET.SubElement(producer_logic, 'Rung', Number='1', Type='N'),
                      'Text').text = 'EVENT(Task1);'
        task = controller.find('./Tasks/Task[2]')
        task.set('Watchdog', '500')
        ET.SubElement(task, 'EventInfo', EventTrigger='EVENT Instruction Only', EnableTimeout='false')
    routine = consumer.find('.//Routine')
    routine.remove(routine.find('RLLContent'))
    routine.set('Type', 'ST')
    st = ET.SubElement(routine, 'STContent')
    ET.SubElement(st, 'Line', Number='0').text = 'Observed := Sample / Divisor;'
    rows = ET.SubElement(controller, 'ParameterConnections')
    for source, destination in (
        ('SpeedSetpoint', r'\Program0.Command'),
        (r'\Program0.Result', r'\Program1.Sample'),
        ('Mirrored', r'\Program0.Result'),
        (r'\Program0.Result', r'\Program1.Published'),
    ):
        ET.SubElement(rows, 'ParameterConnection', EndPoint1=source, EndPoint2=destination)
    return rows



def io_endpoint_fixture(root, rows, *, input_ref='RemoteRack:4:I.Data.3',
                        output_ref='Local:2:O.1', constant_inout=True):
    controller = root.find('Controller')
    module_lab = ET.parse(Path(__file__).resolve().parents[1] / 'samples/ModuleStatusLab.L5X')
    controller.remove(controller.find('Modules'))
    modules = module_lab.find('./Controller/Modules')
    modules.find('Module[@Name="RackOutput"]').set('Inhibited', 'false')
    controller.append(modules)
    controller.find('./Tasks/Task').set('DisableUpdateOutputs', 'false')
    rows.clear()
    tags = controller.find('Tags')
    members = ET.SubElement(ET.SubElement(controller.find('DataTypes'), 'DataType',
                                          Name='InputImage', Class='User'), 'Members')
    ET.SubElement(members, 'Member', Name='Data', DataType='DINT', Dimension='0')
    image = ET.SubElement(tags, 'Tag', Name='RemoteRack:4:I', DataType='InputImage', TagType='Base')
    data = ET.SubElement(ET.SubElement(image, 'Data', Format='Decorated'),
                         'Structure', DataType='InputImage')
    ET.SubElement(data, 'DataValueMember', Name='Data', DataType='DINT', Value='8')
    tag(tags, 'Local:2:O', value=16)
    tag(tags, 'LiveInputBit', dtype='BOOL')
    ET.SubElement(tags, 'Tag', Name='OutputImage', TagType='Alias',
                  DataType='BOOL', AliasFor=output_ref)
    producer, consumer = controller.findall('./Programs/Program')
    tag(producer.find('Tags'), 'Sensor', 'Input', dtype='BOOL')
    tag(producer.find('Tags'), 'Actuate', 'Output', dtype='BOOL')
    ET.SubElement(consumer.find('Tags'), 'Tag', Name='LiveSensor', Usage='InOut',
                  TagType='Base', DataType='BOOL', Constant=str(constant_inout).lower())
    for first, second in (
        (input_ref, r'\Program0.Sensor'),
        (r'\Program0.Actuate', 'OutputImage'),
        (r'\Program1.LiveSensor', 'RemoteRack:4:I.Data.3'),
    ):
        ET.SubElement(rows, 'ParameterConnection', EndPoint1=first, EndPoint2=second)
    producer.find('.//Rung/Text').text = 'XIC(Sensor)OTE(Actuate);'
    consumer.find('.//STContent/Line').text = (
        'LiveInputBit := LiveSensor; Observed := 1 / Divisor;'
    )


def instruction_inout_fixture(root, *, language, constant=False, fault=False):
    controller = root.find('Controller')
    controller_tags = controller.find('Tags')
    producer, consumer = controller.findall('./Programs/Program')
    rows = ET.SubElement(controller, 'ParameterConnections')
    blocks = (
        ('Timing', 'SharedTimer', 'FBD_TIMER', 'TONR', timer_record, {'PRE': 20, 'TimerEnable': True}),
        ('Counting', 'SharedCounter', 'FBD_COUNTER', 'CTUD', counter_record, {'PRE': 1}),
        ('Pulsing', 'SharedPulse', 'FBD_ONESHOT', 'OSRI', oneshot_record, {}),
    )
    for name, base, dtype, _, add_record, values in blocks:
        add_record(controller_tags, base, values)
        add_record(producer.find('Tags'), base, values)
        ET.SubElement(producer.find('Tags'), 'Tag', Name=name, Usage='InOut',
                      TagType='Base', DataType=dtype, Constant=str(constant).lower())
        ET.SubElement(rows, 'ParameterConnection', EndPoint1=base,
                      EndPoint2=rf'\{producer.get("Name")}.{name}')

    routine = producer.find('./Routines/Routine')
    if language == 'ST':
        st_logic(routine, [f'{instruction}({name});' for name, _, _, instruction, _, _ in blocks])
    else:
        routine.remove(routine.find('RLLContent'))
        routine.set('Type', 'FBD')
        sheet = ET.SubElement(ET.SubElement(routine, 'FBDContent'), 'Sheet', Number='1')
        for identity, (name, _, _, instruction, _, _) in enumerate(blocks, start=1):
            ET.SubElement(sheet, 'Block', ID=str(identity), Type=instruction, Operand=name)

    if fault:
        tag(controller_tags, 'AdvanceDivisor', value=1)
        st_logic(consumer.find('./Routines/Routine'), ['Count1 := 1 / AdvanceDivisor;'])


def nested_instruction_inout_fixture(root, *, buffered=False):
    controller = root.find('Controller')
    types = controller.find('DataTypes')
    for name, fields in (
        ('StationState', (('Delay', 'FBD_TIMER', '0'), ('Counter', 'FBD_COUNTER', '0'))),
        ('BankState', (('Stations', 'StationState', '2'),)),
    ):
        members = ET.SubElement(ET.SubElement(types, 'DataType', Name=name, Class='User'), 'Members')
        for member, dtype, size in fields:
            ET.SubElement(members, 'Member', Name=member, DataType=dtype, Dimension=size)

    tags = controller.find('Tags')
    state = ET.SubElement(tags, 'Tag', Name='Bank', DataType='BankState', TagType='Base')
    root_value = ET.SubElement(ET.SubElement(state, 'Data', Format='Decorated'),
                               'Structure', DataType='BankState')
    stations = ET.SubElement(root_value, 'ArrayMember', Name='Stations',
                             DataType='StationState', Dimensions='2')
    for index in range(2):
        item = ET.SubElement(ET.SubElement(stations, 'Element', Index=f'[{index}]'),
                             'Structure', DataType='StationState')
        # Use the complete saved records from the existing instruction fixtures.
        temporary = ET.Element('Tags')
        timer_record(temporary, 'Delay', {'PRE': 20, 'TimerEnable': True})
        counter_record(temporary, 'Counter', {'PRE': 1})
        for saved in temporary:
            record = saved.find('Data/Structure')
            record.tag = 'StructureMember'
            record.set('Name', saved.get('Name'))
            item.append(record)
    tag(tags, 'StationIndex')

    producer, consumer = controller.findall('./Programs/Program')
    parameter = ET.SubElement(producer.find('Tags'), 'Tag', Name='State', DataType='BankState',
                              Usage='Input' if buffered else 'InOut', TagType='Base')
    if buffered:
        parameter.append(deepcopy(state.find('Data')))
    ET.SubElement(producer.find('Tags'), 'Tag', Name='BankView', DataType='BankState',
                  Usage='Public', TagType='Alias', AliasFor='Bank')
    ET.SubElement(consumer.find('Tags'), 'Tag', Name='CounterState', DataType='FBD_COUNTER',
                  Usage='InOut', TagType='Base')
    rows = ET.SubElement(controller, 'ParameterConnections')
    ET.SubElement(rows, 'ParameterConnection', EndPoint1='Bank', EndPoint2=r'\Program0.State')
    ET.SubElement(rows, 'ParameterConnection', EndPoint1=r'\Program0.BankView.Stations[1].Counter',
                  EndPoint2=r'\Program1.CounterState')

    st_logic(producer.find('./Routines/Routine'), ['TONR(State.Stations[StationIndex].Delay);'])
    routine = consumer.find('./Routines/Routine')
    routine.remove(routine.find('RLLContent'))
    routine.set('Type', 'FBD')
    sheet = ET.SubElement(ET.SubElement(routine, 'FBDContent'), 'Sheet', Number='1')
    ET.SubElement(sheet, 'IRef', ID='1', Operand='Bank.Stations[1].Delay.DN')
    ET.SubElement(sheet, 'Block', ID='2', Type='CTUD', Operand='CounterState')
    ET.SubElement(sheet, 'Wire', FromID='1', ToID='2', ToParam='CUEnable')


class ProgramParameterTests(unittest.TestCase):
    setUp = fixtures.TaskSchedulerTests.setUp

    def engine(self, *, event=False, fault=False, reverse=False, mutate=None):
        def configure(root):
            rows = connections(root, event=event, fault=fault)
            if mutate:
                mutate(root, rows)

        producer_priority, consumer_priority = ('10', '1') if reverse else ('5', '10')
        specs = [dict(Priority=producer_priority),
                 dict(Type='EVENT' if event else 'PERIODIC', Priority='1' if event else consumer_priority)]
        bodies = [['ADD(Command,2,Result);'], ['NOP();']]
        return fixtures.TaskSchedulerTests.engine(self, specs, bodies, mutate=configure)

    def observed(self, engine):
        return tuple(engine.memory.read(name) for name in (
            'Program:Program0.Command', 'Program:Program0.Result', 'Program:Program1.Sample',
            'Observed', 'Mirrored', 'Program:Program1.Published'))

    def instruction_inout_engine(self, **options):
        return fixtures.TaskSchedulerTests.engine(
            self, [dict(Priority='5'), dict(Priority='10')], [['NOP();'], ['NOP();']],
            mutate=lambda root: instruction_inout_fixture(root, **options),
        )

    def test_instruction_records_execute_through_inouts_in_st_and_fbd(self):
        for language in ('ST', 'FBD'):
            with self.subTest(language=language):
                engine = self.instruction_inout_engine(language=language)
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertFalse(memory.read('SharedTimer.EnableOut'))
                self.assertFalse(memory.read('SharedCounter.EnableOut'))
                engine.step()
                memory.write('SharedCounter.CUEnable', True)
                memory.write('SharedPulse.InputBit', True)
                engine.step()
                self.assertEqual(memory.read('SharedTimer.ACC'), 10)
                self.assertEqual(memory.read('SharedCounter.ACC'), 1)
                self.assertTrue(memory.read('SharedPulse.OutputBit'))
                self.assertEqual(memory.read('Program:Program0.Counting.ACC'), 1)
                engine.step()
                self.assertTrue(memory.read('SharedTimer.DN'))
                self.assertFalse(memory.read('SharedPulse.OutputBit'))
                self.assertEqual(memory.read('Program:Program0.SharedTimer.ACC'), 0)
                self.assertEqual(memory.read('Program:Program0.SharedCounter.ACC'), 0)

    def test_instruction_inout_rollback_restores_timer_and_edges_for_retry(self):
        engine = self.instruction_inout_engine(language='FBD', fault=True)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        engine.step()
        memory.write('SharedCounter.CUEnable', True)
        memory.write('SharedPulse.InputBit', True)
        memory.write('AdvanceDivisor', 0)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.time_ms, 10)
        self.assertEqual(memory.read('SharedTimer.ACC'), 0)
        self.assertEqual(memory.read('SharedCounter.ACC'), 0)
        self.assertFalse(memory.read('SharedPulse.OutputBit'))
        memory.write('AdvanceDivisor', 1)
        engine.step()
        self.assertEqual(memory.read('SharedTimer.ACC'), 10)
        self.assertEqual(memory.read('SharedCounter.ACC'), 1)
        self.assertTrue(memory.read('SharedPulse.OutputBit'))

    def test_instruction_inout_preserves_constant_write_protection(self):
        for language in ('ST', 'FBD'):
            with self.subTest(language=language):
                engine = self.instruction_inout_engine(language=language, constant=True)
                self.assertIn('Constant Program InOut is read-only', ' '.join(engine.blockers))

    def nested_instruction_inout_engine(self, *, buffered=False):
        return fixtures.TaskSchedulerTests.engine(
            self, [dict(Priority='5'), dict(Priority='10')], [['NOP();'], ['NOP();']],
            mutate=lambda root: nested_instruction_inout_fixture(root, buffered=buffered),
        )

    def test_nested_instruction_records_share_live_udt_and_fixed_member_bindings(self):
        engine = self.nested_instruction_inout_engine()
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        engine.step()
        engine.step()
        self.assertEqual(memory.read('Bank.Stations[0].Delay.ACC'), 10)
        self.assertEqual(memory.read('Bank.Stations[1].Delay.ACC'), 0)

        memory.write('StationIndex', 1)
        for elapsed in (0, 10, 20, 20):
            engine.step()
            self.assertEqual(memory.read('Bank.Stations[1].Delay.ACC'), elapsed)
            self.assertEqual(memory.read('Bank.Stations[1].Counter.ACC'), int(elapsed == 20))
        self.assertEqual(memory.read('Program:Program1.CounterState.ACC'), 1)
        self.assertEqual(memory.read('Bank.Stations[0].Counter.ACC'), 0)
        self.assertEqual(memory.read('Bank.Stations[0].Delay.ACC'), 10)

    def test_nested_live_instruction_records_still_require_a_supported_buffered_schema(self):
        engine = self.nested_instruction_inout_engine(buffered=True)
        self.assertEqual(len(engine.blockers), 1)
        self.assertIn('BankState lacks a supported logical value-copy schema', engine.blockers[0])

    def controller_alias_engine(self, *, overlapping=False, protected='', target=None, fault=False, via_public=False):
        if target is None:
            target = 'AliasBuffer' if via_public else 'AliasBuffer[1]'

        def configure(root, rows):
            controller = root.find('Controller')
            tags = controller.find('Tags')
            array = ET.SubElement(tags, 'Tag', Name='AliasBuffer', DataType='DINT',
                                  TagType='Base', Dimensions='3')
            values = ET.SubElement(ET.SubElement(array, 'Data', Format='Decorated'), 'Array',
                                   DataType='DINT', Dimensions='3')
            for index, value in enumerate((99, -1, 77)):
                ET.SubElement(values, 'Element', Index=f'[{index}]', Value=str(value))
            for name, ref in (('CommandLine', 'SpeedSetpoint'), ('CommandView', 'CommandLine'),
                              ('PublishCell', target), ('PublishedView', 'PublishCell')):
                ET.SubElement(tags, 'Tag', Name=name, DataType='DINT', TagType='Alias', AliasFor=ref,
                              Constant=str(name == protected).lower())
            producer, consumer = controller.findall('./Programs/Program')
            command, published, inout_target = 'CommandView', 'PublishedView', 'PublishedView'
            if via_public:
                for owner, name, backing in (
                    (consumer, 'PublicCommand', 'CommandView'),
                    (consumer, 'PublicBuffer', 'PublishedView'),
                    (producer, 'LiveBuffer', 'PublishedView'),
                ):
                    ET.SubElement(owner.find('Tags'), 'Tag', Name=name, TagType='Alias',
                                  Usage='Public', AliasFor=backing)
                # The controller chain stays at controller scope on each hop.
                tag(consumer.find('Tags'), 'AliasBuffer', value=88)
                command = r'\Program1.PublicCommand'
                published, inout_target = r'\Program1.PublicBuffer[1]', r'\Program0.LiveBuffer[1]'
            rows[0].set('EndPoint1', command)
            rows[2].set('EndPoint1', published)
            ET.SubElement(consumer.find('Tags'), 'Tag', Name='LiveCell', DataType='DINT',
                          TagType='Base', Usage='InOut')
            ET.SubElement(rows, 'ParameterConnection', EndPoint1=inout_target, EndPoint2=r'\Program1.LiveCell')
            consumer.find('.//STContent/Line').text += ' LiveCell := LiveCell + 100;'
            if overlapping:
                tag(producer.find('Tags'), 'OtherResult', 'Output', 23)
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=r'\Program0.OtherResult',
                              EndPoint2='AliasBuffer[1]')

        return self.engine(mutate=configure, fault=fault)

    def test_controller_alias_chains_supply_inputs_publish_outputs_and_bind_live_inouts(self):
        engine = self.controller_alias_engine()
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        for value in (10, 25):
            memory.write('SpeedSetpoint', value)
            engine.step()
            self.assertEqual(memory.read('Observed'), value + 2)
            self.assertEqual(memory.read('Program:Program1.LiveCell'), value + 102)
            self.assertEqual(memory.read('AliasBuffer'), [99, value + 102, 77])

    def test_controller_alias_destinations_detect_overlap_constants_and_invalid_targets(self):
        for options, reason in (
            ({'overlapping': True}, 'Outputs overlap at AliasBuffer[1]'),
            ({'protected': 'PublishCell'}, 'Destination PublishCell is constant'),
            ({'protected': 'PublishCell'}, 'requires a writable target'),
            ({'target': 'PublishedView'}, 'Controller alias cycle'),
            ({'target': 'AliasBuffer[SpeedSetpoint]'}, 'requires a fixed controller target'),
        ):
            with self.subTest(options=options, reason=reason):
                self.assertIn(reason, ' '.join(self.controller_alias_engine(**options).blockers))

    def test_controller_alias_output_publication_rolls_back_at_the_backing_address(self):
        engine = self.controller_alias_engine(fault=True)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('SpeedSetpoint', 10)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.read('AliasBuffer'), [99, -1, 77])
        engine.memory.write('Divisor', 1)
        engine.step()
        self.assertEqual(engine.memory.read('AliasBuffer'), [99, 112, 77])

    def test_public_parameters_follow_controller_alias_chains_for_all_connection_directions(self):
        engine = self.controller_alias_engine(via_public=True, fault=True)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('SpeedSetpoint', 10)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(memory.read('AliasBuffer'), [99, -1, 77])

        memory.write('Divisor', 1)
        engine.step()
        self.assertEqual(memory.read('Observed'), 12)
        self.assertEqual(memory.read('Program:Program1.LiveCell'), 112)
        self.assertEqual(memory.read('AliasBuffer'), [99, 112, 77])
        self.assertEqual(memory.read('Program:Program1.AliasBuffer'), 88)

    def test_public_parameters_follow_controller_alias_overlap_constants_and_cycles(self):
        for options, reasons in (
            ({'overlapping': True}, ('Outputs overlap at AliasBuffer[1]',)),
            ({'protected': 'PublishCell'}, ('Destination PublishCell is constant', 'requires a writable target')),
            ({'target': 'PublishedView'}, ('Controller alias cycle',)),
        ):
            with self.subTest(options=options):
                blockers = ' '.join(self.controller_alias_engine(via_public=True, **options).blockers)
                for reason in reasons:
                    self.assertIn(reason, blockers)

    def test_module_input_and_output_images_follow_program_and_task_boundaries(self):
        engine = self.engine(mutate=io_endpoint_fixture)
        self.assertEqual(engine.blockers, [])
        configure_module_connection(engine, dict(project_generation=1, module='RackOutput', state='running'))
        for input_word, output_word in ((8, 18), (0, 16)):
            engine.memory.write('RemoteRack:4:I.Data', input_word)
            engine.step()
            self.assertEqual(engine.memory.read('Program:Program0.Sensor'), bool(input_word))
            self.assertEqual(engine.memory.read('LiveInputBit'), bool(input_word))
            self.assertEqual(engine.memory.read('Local:2:O'), output_word)
            self.assertEqual(engine.task_outputs['local:2:o']['value'], output_word)

    def test_failed_advance_restores_program_module_outputs_and_task_samples(self):
        engine = self.engine(mutate=io_endpoint_fixture, fault=True)
        self.assertEqual(engine.blockers, [])
        configure_module_connection(engine, dict(project_generation=1, module='RackOutput', state='running'))
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.read('Local:2:O'), 16)
        self.assertFalse(engine.memory.read('Program:Program0.Sensor'))
        self.assertEqual(engine.task_outputs, {})
        engine.memory.write('Divisor', 1)
        engine.step()
        self.assertEqual(engine.memory.read('Local:2:O'), 18)
        self.assertTrue(engine.memory.read('Program:Program0.Sensor'))
        self.assertEqual(engine.task_outputs['local:2:o']['sequence'], 1)

    def test_module_endpoints_validate_direction_and_fixed_selection(self):
        for options, reason in (
            ({'input_ref': 'RemoteRack:4:I.Data.[Divisor]'}, 'Expected a fixed tag endpoint'),
            ({'input_ref': 'Missing:4:I.Data.3'}, 'Unknown endpoint'),
            ({'output_ref': 'RemoteRack:4:I.Data.3'}, 'Module Input image is read-only'),
            ({'constant_inout': False}, 'Module Input image is read-only'),
        ):
            with self.subTest(**options):
                engine = self.engine(mutate=lambda root, rows: io_endpoint_fixture(root, rows, **options))
                self.assertIn(reason, ' '.join(engine.blockers))

    def output_snapshot_engine(self, *, reverse_rows=False, fault=False):
        def configure(root, rows):
            controller = root.find('Controller')
            producer, consumer = controller.findall('./Programs/Program')
            tags = producer.find('Tags')
            tag(tags, 'LocalWord', value=4)
            for name, dtype, target in (
                ('RunFlag', 'BOOL', 'LocalWord.0'),
                ('StatusWord', 'DINT', 'LocalWord'),
            ):
                ET.SubElement(tags, 'Tag', Name=name, DataType=dtype,
                              Usage='Output' if name == 'RunFlag' else 'Public',
                              TagType='Alias', AliasFor=target)
            # The scalar Output reads the bit. A second Output publishes to its host word.
            tag(controller.find('Tags'), 'FlagMirror', dtype='BOOL')
            ET.SubElement(consumer.find('Tags'), 'Tag', Name='PriorFlag', Usage='InOut',
                          DataType='BOOL', TagType='Base', Constant='true')
            paths = [
                (r'\Program0.Result', r'\Program0.StatusWord'),
                (r'\Program0.RunFlag', 'FlagMirror'),
                (r'\Program0.RunFlag', r'\Program1.PriorFlag'),
            ]
            for source, dest in reversed(paths) if reverse_rows else paths:
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=source, EndPoint2=dest)
            routine = producer.find('.//Rung/Text')
            routine.text = 'ADD(Command,2,Result)OTL(LocalWord.0);'

        return self.engine(mutate=configure, fault=fault)

    def test_output_publications_sample_before_an_overlapping_write_in_either_row_order(self):
        for reverse_rows in (False, True):
            with self.subTest(reverse_rows=reverse_rows):
                engine = self.output_snapshot_engine(reverse_rows=reverse_rows)
                self.assertEqual(engine.blockers, [])
                for setpoint in (10, 20):
                    engine.memory.write('SpeedSetpoint', setpoint)
                    engine.step()
                    self.assertTrue(engine.memory.read('FlagMirror'))
                    self.assertTrue(engine.memory.read('Program:Program1.PriorFlag'))
                    self.assertEqual(engine.memory.read('Program:Program0.LocalWord'), setpoint + 2)

    def test_captured_output_publications_roll_back_with_a_later_fault(self):
        engine = self.output_snapshot_engine(fault=True)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('SpeedSetpoint', 10)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertFalse(memory.read('FlagMirror'))
        self.assertFalse(memory.read('Program:Program1.PriorFlag'))
        self.assertEqual(memory.read('Program:Program0.LocalWord'), 4)
        memory.write('Divisor', 1)
        engine.step()
        self.assertTrue(memory.read('FlagMirror'))
        self.assertTrue(memory.read('Program:Program1.PriorFlag'))

    def input_snapshot_engine(self, *, reverse_rows=False, fault=False):
        def configure(root, rows):
            controller = root.find('Controller')
            producer, _ = controller.findall('./Programs/Program')
            tags = producer.find('Tags')
            tag(tags, 'LocalWord', value=5)
            tag(tags, 'Remembered', 'Input', 0, 'BOOL')
            for name, usage, dtype, target in (
                ('WordInput', 'Input', 'DINT', 'LocalWord'),
                ('LiveBit', 'Public', 'BOOL', 'LocalWord.0'),
            ):
                ET.SubElement(tags, 'Tag', Name=name, Usage=usage, DataType=dtype,
                              TagType='Alias', AliasFor=target)
            tag(controller.find('Tags'), 'RecordedBit', dtype='BOOL')
            paths = [
                ('SpeedSetpoint', r'\Program0.WordInput'),
                (r'\Program0.LiveBit', r'\Program0.Remembered'),
            ]
            for source, dest in reversed(paths) if reverse_rows else paths:
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=source, EndPoint2=dest)
            rung = ET.SubElement(producer.find('.//RLLContent'), 'Rung', Number='1', Type='N')
            ET.SubElement(rung, 'Text').text = 'XIC(Remembered)OTE(RecordedBit);'

        return self.engine(mutate=configure, fault=fault)

    def test_input_refresh_reads_entry_values_before_overlapping_stores_in_either_order(self):
        for reverse_rows in (False, True):
            with self.subTest(reverse_rows=reverse_rows):
                engine = self.input_snapshot_engine(reverse_rows=reverse_rows)
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                for requested, remembered in ((8, True), (9, False)):
                    memory.write('SpeedSetpoint', requested)
                    engine.step()
                    self.assertEqual(memory.read('Program:Program0.LocalWord'), requested)
                    self.assertEqual(memory.read('Program:Program0.Remembered'), remembered)
                    self.assertEqual(memory.read('RecordedBit'), remembered)

    def test_input_entry_captures_roll_back_after_a_failed_advance(self):
        engine = self.input_snapshot_engine(fault=True)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('SpeedSetpoint', 8)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(memory.read('Program:Program0.LocalWord'), 5)
        self.assertFalse(memory.read('Program:Program0.Remembered'))
        self.assertFalse(memory.read('RecordedBit'))

        memory.write('Divisor', 1)
        engine.step()
        self.assertEqual(memory.read('Program:Program0.LocalWord'), 8)
        self.assertTrue(memory.read('RecordedBit'))

    def test_ladder_output_fans_out_and_structured_text_pulls_at_entry(self):
        engine = self.engine()
        self.assertEqual(engine.blockers, [])
        self.assertEqual(self.observed(engine), (0, 5, 0, 0, 0, -1))
        for value in (10, 20):
            engine.memory.write('SpeedSetpoint', value)
            engine.step()
            self.assertEqual(self.observed(engine), (value,) + (value + 2,) * 5)

    def test_consumer_runs_before_producer_without_eager_transfer(self):
        engine = self.engine(reverse=True)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('SpeedSetpoint', 10)
        engine.step()
        self.assertEqual(self.observed(engine), (10, 12, 5, 5, 12, 12))
        engine.memory.write('SpeedSetpoint', 20)
        engine.step()
        self.assertEqual(self.observed(engine), (20, 22, 12, 12, 22, 22))

    def test_event_preempting_the_producer_sees_its_last_completed_output(self):
        engine = self.engine(event=True)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('SpeedSetpoint', 10)
        engine.step()
        self.assertEqual(self.observed(engine), (10, 12, 5, 5, 12, 12))
        engine.memory.write('SpeedSetpoint', 20)
        engine.step()
        self.assertEqual(self.observed(engine), (20, 22, 12, 12, 22, 22))

    def test_failed_consumer_rolls_back_earlier_input_and_output_transfers(self):
        engine = self.engine(fault=True)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('SpeedSetpoint', 10)
        before = self.observed(engine)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(self.observed(engine), before)
        self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))
        engine.memory.write('Divisor', 1)
        engine.step()
        self.assertEqual(self.observed(engine), (10, 12, 12, 12, 12, 12))

    def test_unsupported_connections_are_reported(self):
        for endpoints, expected in (
            (('SpeedSetpoint', r'\Program1.Sample'), 'one sourcing connection'),
            (('StartPB', r'\Program0.Command'), 'matching data types'),
            ((r'\Program0.Result', 'Nonexistent'), 'Unknown endpoint'),
            ((r'\Program0.Result.0', 'Mirrored'), 'matching data types'),
            (('Mirrored', 'SpeedSetpoint'), 'Input or Output'),
        ):
            def invalid(_root, rows):
                if expected == 'matching data types':
                    rows.remove(rows[0])
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=endpoints[0], EndPoint2=endpoints[1])

            with self.subTest(endpoints=endpoints):
                self.assertIn(expected, ' '.join(self.engine(mutate=invalid).blockers))

    def test_outputs_of_one_program_cannot_publish_to_the_same_address(self):
        for address in ('mirrored', r'\PROGRAM1.published'):
            with self.subTest(address=address):
                def configure(root, rows):
                    tag(root.find('./Controller/Programs/Program[1]/Tags'), 'OtherResult', 'Output', 31)
                    ET.SubElement(rows, 'ParameterConnection', EndPoint1=r'\Program0.OtherResult',
                                  EndPoint2=address)

                engine = self.engine(mutate=configure)
                self.assertRegex(' '.join(engine.blockers), r'Outputs overlap at .+ in Program Program0')
                before = self.observed(engine)
                with self.assertRaisesRegex(ModelError, 'Execution blocked'):
                    engine.step()
                self.assertEqual(self.observed(engine), before)

    def test_outputs_from_distinct_programs_can_share_a_destination(self):
        def configure(root, rows):
            tag(root.find('./Controller/Programs/Program[2]/Tags'), 'OtherResult', 'Output', 31)
            for address in ('Mirrored', r'\Program1.Published'):
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=r'\Program1.OtherResult',
                              EndPoint2=address)

        for reverse, expected in ((False, 31), (True, 12)):
            with self.subTest(reverse=reverse):
                engine = self.engine(reverse=reverse, mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.memory.write('SpeedSetpoint', 10)
                engine.step()
                self.assertEqual(self.observed(engine)[-2:], (expected, expected))

    def test_isolated_routine_does_not_run_program_connections(self):
        project = self.engine().project
        engine = Engine(project, mode='routine', routine='Program0/Main')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('SpeedSetpoint', 10)
        engine.step()
        self.assertEqual(self.observed(engine), (0, 2, 0, 0, 0, -1))

    def aggregate_engine(self, *, fault=False, input_length=2, partial=False, mutate=None):
        def configure(root, rows):
            controller = root.find('Controller')
            types = controller.find('DataTypes')
            string_type = ET.SubElement(types, 'DataType', Name='PacketText', Class='User', Family='String')
            string_fields = ET.SubElement(string_type, 'Members')
            ET.SubElement(string_fields, 'Member', Name='LEN', DataType='DINT')
            ET.SubElement(string_fields, 'Member', Name='DATA', DataType='SINT', Dimension='8')
            udt = ET.SubElement(types, 'DataType', Name='PacketData', Class='User')
            members = ET.SubElement(udt, 'Members')
            ET.SubElement(members, 'Member', Name='Codes', DataType='DINT', Dimension='2')
            ET.SubElement(members, 'Member', Name='Label', DataType='PacketText')
            if partial:
                ET.SubElement(members, 'Member', Name='Flags', DataType='DINT')
            udt_tags = (
                ('./Programs/Program[1]/Tags', 'Packet', 'Output', 7),
                ('./Programs/Program[2]/Tags', 'PacketIn', 'Input', 1),
                ('./Tags', 'PacketMirror', 'Local', 2),
            )
            for path, name, usage, first_code in udt_tags:
                node = ET.SubElement(controller.find(path), 'Tag', Name=name, DataType='PacketData',
                                     Usage=usage, TagType='Base')
                data = ET.SubElement(ET.SubElement(node, 'Data', Format='Decorated'),
                                     'Structure', DataType='PacketData')
                codes = ET.SubElement(data, 'ArrayMember', Name='Codes', DataType='DINT', Dimensions='2')
                ET.SubElement(codes, 'Element', Index='[0]', Value=str(first_code))
                if partial:
                    ET.SubElement(data, 'DataValueMember', Name='Flags', DataType='DINT', Value='18')

            for path, name, usage, length in (
                ('./Tags', 'Codes', 'Local', 2),
                ('./Programs/Program[1]/Tags', 'ArrayIn', 'Input', input_length),
            ):
                node = ET.SubElement(controller.find(path), 'Tag', Name=name, DataType='DINT',
                                     Usage=usage, TagType='Base', Dimensions=str(length))
                values = ET.SubElement(ET.SubElement(node, 'Data', Format='Decorated'),
                                       'Array', DataType='DINT', Dimensions=str(length))
                ET.SubElement(values, 'Element', Index='[0]', Value='41')

            if partial:
                tag(controller.find('Tags'), 'ConnectionFlags', value=5)
                tag(controller.find('Tags'), 'PublishedFlags', value=8)
                pairs = (
                    (r'\Program0.Packet.Codes[0]', r'\Program1.PacketIn.Codes[0]'),
                    ('Codes[0]', r'\Program1.PacketIn.Codes[1]'),
                    ('ConnectionFlags.2', r'\Program1.PacketIn.Flags.0'),
                    ('ConnectionFlags.1', r'\Program1.PacketIn.Flags.1'),
                    (r'\Program0.Packet.Codes[0]', 'PacketMirror.Codes[0]'),
                    (r'\Program0.Packet.Flags.1', 'PublishedFlags.0'),
                )
            else:
                pairs = (
                    (r'\Program0.Packet', r'\Program1.PacketIn'),
                    (r'\Program0.Packet', 'PacketMirror'),
                    ('Codes', r'\Program0.ArrayIn'),
                )
            for first, second in pairs:
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=first, EndPoint2=second)

            rungs = controller.find('./Programs/Program[1]//RLLContent')
            rungs.find('Rung[1]/Text').text = "ADD(Packet.Codes[0],1,Packet.Codes[0])MOV('Run',Packet.Label);"
            text = controller.find('./Programs/Program[2]//STContent/Line')
            text.text = 'Observed := PacketIn.Codes[0] / Divisor; PacketIn.Codes[0] := 99;'
            if mutate is not None:
                mutate(root, rows)

        return self.engine(event=True, fault=fault, mutate=configure)

    def test_aggregate_input_is_independent_of_producer_and_preserves_unknowns(self):
        engine = self.aggregate_engine()
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        for prior, output in ((7, 8), (8, 9)):
            engine.step()
            self.assertEqual(memory.read('Observed'), prior)
            self.assertEqual(memory.read('Program:Program1.PacketIn.Codes[0]'), 99)
            self.assertEqual(memory.read('Program:Program0.Packet.Codes[0]'), output)
            self.assertEqual(memory.read('PacketMirror.Codes[0]'), output)
            self.assertEqual(memory.read('PacketMirror.Label.LEN'), 3)
        self.assertEqual(memory.values['program:program0.arrayin'], [41, None])
        self.assertEqual(memory.values['packetmirror']['Codes'], [9, None])
        self.assertEqual(memory.values['packetmirror']['Label']['DATA'][:3], [82, 117, 110])

    def test_aggregate_input_requires_matching_dimensions(self):
        engine = self.aggregate_engine(input_length=3)
        self.assertIn('matching array dimensions', ' '.join(engine.blockers))

    def test_aggregate_connections_restore_previous_values_after_a_fault(self):
        engine = self.aggregate_engine(fault=True)
        self.assertEqual(engine.blockers, [])
        previous = deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.values, previous)
        self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_copy_work_shares_the_advance_budget(self):
        engine = self.aggregate_engine()
        self.assertEqual(engine.blockers, [])
        engine.instruction_limit = 25
        previous = deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'Program connection scalar-member budget'):
            engine.step()
        self.assertEqual(engine.memory.values, previous)

    def test_separate_input_fields_and_bits_copy_without_touching_siblings(self):
        engine = self.aggregate_engine(partial=True)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        for lagged, published in ((7, 8), (8, 9)):
            engine.step()
            self.assertEqual(memory.read('Observed'), lagged)
            self.assertEqual(memory.read('Program:Program1.PacketIn.Codes[1]'), 41)
            self.assertEqual(memory.read('Program:Program1.PacketIn.Flags'), 17)
            self.assertEqual(memory.read('PacketMirror.Codes[0]'), published)
            self.assertEqual(memory.read('PacketMirror.Flags'), 18)
            self.assertEqual(memory.read('PublishedFlags'), 9)
        self.assertIsNone(memory.values['packetmirror']['Codes'][1])

    def test_overlapping_input_connections_and_dynamic_selections_are_rejected(self):
        for source, dest, problem in (
            (r'\Program0.Packet', r'\Program1.PacketIn', 'one sourcing connection'),
            ('ConnectionFlags', r'\Program1.PacketIn.Flags', 'one sourcing connection'),
            ('ConnectionFlags.0', r'\PROGRAM1.packetin.flags.0', 'one sourcing connection'),
            ('Codes[SpeedSetpoint]', r'\Program0.ArrayIn[0]', 'fixed tag endpoint'),
            ('Codes[2]', r'\Program0.ArrayIn[0]', 'outside bounds'),
        ):
            def configure(_root, rows):
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=source, EndPoint2=dest)

            with self.subTest(source=source, dest=dest):
                engine = self.aggregate_engine(partial=True, mutate=configure)
                self.assertIn(problem, ' '.join(engine.blockers))

    def test_output_overlap_catches_both_whole_and_partial_destinations(self):
        for partial, dest in ((False, 'packetmirror.Codes[0]'), (True, 'PublishedFlags')):
            for first in (False, True):
                with self.subTest(dest=dest, first=first):
                    def configure(root, rows):
                        tag(root.find('./Controller/Programs/Program[1]/Tags'), 'Extra', 'Output')
                        row = ET.Element('ParameterConnection', EndPoint1=r'\Program0.Extra', EndPoint2=dest)
                        rows.insert(0 if first else len(rows), row)

                    engine = self.aggregate_engine(partial=partial, mutate=configure)
                    self.assertRegex(' '.join(engine.blockers), r'Outputs overlap at .+ in Program Program0')

    def test_outputs_from_one_program_can_publish_to_disjoint_elements_and_bits(self):
        def configure(root, rows):
            tags = root.find('./Controller/Programs/Program[1]/Tags')
            tag(tags, 'OtherCode', 'Output', 37)
            tag(tags, 'OtherFlag', 'Output', 1, dtype='BOOL')
            for source, dest in ((r'\Program0.OtherCode', 'PacketMirror.Codes[1]'),
                                 (r'\Program0.OtherFlag', 'PublishedFlags.1')):
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=source, EndPoint2=dest)

        engine = self.aggregate_engine(partial=True, mutate=configure)
        self.assertEqual(engine.blockers, [])
        engine.step()
        memory = engine.memory
        self.assertEqual(memory.values['packetmirror']['Codes'], [8, 37])
        self.assertEqual(memory.read('PublishedFlags'), 0b1011)

    def test_failed_partial_transfers_restore_both_bits_in_the_input_word(self):
        engine = self.aggregate_engine(partial=True, fault=True)
        self.assertEqual(engine.blockers, [])
        previous = deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.values, previous)

    def test_unknown_bit_copies_to_bool_but_cannot_overwrite_a_packed_bit(self):
        def connect(dest):
            def configure(root, rows):
                tag(root.find('./Controller/Tags'), 'UnknownFlag', dtype='BOOL')
                ET.SubElement(rows, 'ParameterConnection',
                              EndPoint1='Program0.Packet.Codes[1].0', EndPoint2=dest)
            return configure

        engine = self.aggregate_engine(partial=True, mutate=connect('UnknownFlag'))
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertIsNone(engine.memory.values['unknownflag'])

        engine = self.aggregate_engine(partial=True, mutate=connect('PublishedFlags.3'))
        self.assertEqual(engine.blockers, [])
        previous = deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'Unknown source for Program connection to packed bit'):
            engine.step()
        self.assertEqual(engine.memory.values, previous)

    def live_inout_engine(self, *, fault=False, mutate=None):
        def configure(root, rows):
            controller = root.find('Controller')
            producer, consumer = controller.findall('./Programs/Program')
            tag(controller.find('Tags'), 'LiveValue', value=10)
            tag(producer.find('Tags'), 'LiveValue', value=100)
            tag(consumer.find('Tags'), 'StatusWord', 'Public', 16)
            for program, name, dtype in (
                (producer, 'Shared', 'DINT'), (consumer, 'Shared', 'DINT'),
                (producer, 'Ready', 'BOOL'),
            ):
                ET.SubElement(program.find('Tags'), 'Tag', Name=name, Usage='InOut',
                              TagType='Base', DataType=dtype)
            for first, second in (
                ('LiveValue', r'\Program0.Shared'),
                (r'\Program1.Shared', 'LiveValue'),
                (r'\Program0.Ready', r'\Program1.StatusWord.0'),
            ):
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=first, EndPoint2=second)
            rung = producer.find('.//RLLContent/Rung[1]/Text')
            rung.text = 'ADD(Shared,1,Shared)OTL(Ready);'
            consumer.find('.//STContent/Line').text = 'Observed := Shared / Divisor; Shared := Shared + 10;'
            if mutate:
                mutate(root, rows)

        return self.engine(event=True, fault=fault, mutate=configure)

    def test_inout_reads_and_writes_live_storage_across_ladder_and_event_st(self):
        engine = self.live_inout_engine()
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        for read, final in ((11, 21), (22, 32)):
            engine.step()
            self.assertEqual(memory.read('Observed'), read)
            self.assertEqual(memory.read('LiveValue'), final)
            self.assertEqual(memory.read('Program:Program0.Shared'), final)
            self.assertEqual(memory.read('Program:Program0.LiveValue'), 100)
            self.assertEqual(memory.read('Program:Program1.StatusWord'), 17)

    def test_inout_writes_roll_back_with_the_advance(self):
        engine = self.live_inout_engine(fault=True)
        self.assertEqual(engine.blockers, [])
        before = deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def constant_inout_engine(self, *, write_through=None, ladder_write=False, fault=False):
        def configure(root, rows):
            controller = root.find('Controller')
            producer, consumer = controller.findall('./Programs/Program')
            consumer.find('./Tags/Tag[@Name="Shared"]').set('Constant', 'true')
            producer.find('./Tags/Tag[@Name="Ready"]').set('Constant', 'true')
            ET.SubElement(consumer.find('Tags'), 'Tag', Name='SharedView', TagType='Alias',
                          AliasFor='Shared', DataType='DINT')
            tag(consumer.find('Tags'), 'Fixed', 'Public', 2).set('Constant', 'true')
            ET.SubElement(producer.find('Tags'), 'Tag', Name='FixedView', TagType='Base',
                          DataType='DINT', Usage='InOut', Constant='true')
            ET.SubElement(rows, 'ParameterConnection', EndPoint1=r'\Program0.FixedView',
                          EndPoint2=r'\Program1.Fixed')
            rung = producer.find('.//RLLContent/Rung[1]/Text')
            rung.text = 'ADD(Shared,FixedView,Shared)OTL(Ready);' if ladder_write else 'ADD(Shared,FixedView,Shared);'
            line = consumer.find('.//STContent/Line')
            line.text = 'Observed := SharedView / Divisor;'
            if write_through:
                line.text += f' {write_through} := 0;'

        return self.live_inout_engine(fault=fault, mutate=configure)

    def test_constant_inout_reads_the_live_target_without_freezing_it(self):
        engine = self.constant_inout_engine()
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        engine.step()
        self.assertEqual(memory.read('Observed'), 12)
        self.assertEqual(memory.read('Program:Program0.FixedView'), 2)
        memory.write('LiveValue', 20)
        memory.write('Program:Program1.StatusWord', 17)
        engine.step()
        self.assertEqual(memory.read('Observed'), 22)
        self.assertIs(memory.read('Program:Program0.Ready'), True)
        self.assertEqual(memory.read('Program:Program1.SharedView'), 22)

    def test_constant_inout_write_protection_follows_aliases_after_reads(self):
        for operand in ('Shared', 'SharedView', 'SharedView.0'):
            engine = self.constant_inout_engine()
            self.assertEqual(engine.blockers, [])
            with self.subTest(operand=operand):
                engine.memory.resolve(operand, 'Program1')
                with self.assertRaisesRegex(ModelError, 'Constant Program InOut is read-only'):
                    engine.memory.write(operand, 0, 'Program1')
                self.assertEqual(engine.memory.read('LiveValue'), 10)
                engine = self.constant_inout_engine(write_through=operand)
                self.assertIn('Constant Program InOut is read-only', ' '.join(engine.blockers))
        engine = self.constant_inout_engine(ladder_write=True)
        self.assertIn('Constant Program InOut is read-only', ' '.join(engine.blockers))

    def test_constant_inout_target_is_restored_when_the_event_faults(self):
        engine = self.constant_inout_engine(fault=True)
        self.assertEqual(engine.blockers, [])
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.read('Program:Program1.SharedView'), 10)
        self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def output_inout_engine(self, *, event=True, fault=False, constant=True):
        def configure(root, rows):
            tags = root.find('./Controller/Programs/Program[2]/Tags')
            ET.SubElement(tags, 'Tag', Name='LastResult', TagType='Base', DataType='DINT',
                          Usage='InOut', Constant=str(constant).lower())
            ET.SubElement(tags, 'Tag', Name='ResultView', TagType='Alias', DataType='DINT',
                          AliasFor='LastResult')
            ET.SubElement(rows, 'ParameterConnection', EndPoint1=r'\Program1.LastResult',
                          EndPoint2=r'\Program0.Result')
            line = root.find('./Controller/Programs/Program[2]//STContent/Line')
            line.text = 'Observed := ResultView / Divisor;'

        return self.engine(event=event, fault=fault, mutate=configure)

    def test_constant_inout_reads_last_completed_output_during_preemption(self):
        engine = self.output_inout_engine()
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        self.assertEqual(memory.read('Program:Program1.LastResult'), 5)
        for setpoint, observed, published in ((10, 5, 12), (20, 12, 22)):
            memory.write('SpeedSetpoint', setpoint)
            engine.step()
            self.assertEqual(memory.read('Observed'), observed)
            self.assertEqual(memory.read('Program:Program1.ResultView'), published)
        with self.assertRaisesRegex(ModelError, 'read-only|Read-only'):
            memory.write('Program:Program1.ResultView', 99)
        self.assertEqual(memory.read('Program:Program0.Result'), 22)

    def test_output_publication_rolls_back_after_a_later_program_fault(self):
        engine = self.output_inout_engine(event=False, fault=True)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('SpeedSetpoint', 10)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(memory.read('Program:Program0.Result'), 5)
        self.assertEqual(memory.read('Program:Program1.LastResult'), 5)
        self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))
        memory.write('Divisor', 1)
        engine.step()
        self.assertEqual(memory.read('Observed'), 12)

    def test_writable_inout_cannot_bind_to_output(self):
        engine = self.output_inout_engine(constant=False)
        self.assertIn('Output target requires a constant Program InOut', ' '.join(engine.blockers))

    def test_constant_inout_publishes_detached_records_and_bits(self):
        def configure(root, rows):
            tags = root.find('./Controller/Programs/Program[2]/Tags')
            for name, dtype, reference in (
                ('LastPacket', 'PacketData', r'\Program0.Packet'),
                ('LastFlag', 'BOOL', r'\Program0.Packet.Flags.1'),
            ):
                ET.SubElement(tags, 'Tag', Name=name, TagType='Base', DataType=dtype,
                              Usage='InOut', Constant='true')
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=rf'\Program1.{name}',
                              EndPoint2=reference)
            line = root.find('./Controller/Programs/Program[2]//STContent/Line')
            line.text = 'Observed := LastPacket.Codes[0]; IF LastFlag THEN Observed := Observed + 100; END_IF;'
            rung = root.find('./Controller/Programs/Program[1]//RLLContent/Rung[1]/Text')
            rung.text = rung.text.removesuffix(';') + 'OTU(Packet.Flags.1);'

        engine = self.aggregate_engine(partial=True, mutate=configure)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        self.assertIs(memory.read('Program:Program1.LastFlag'), True)
        engine.step()
        self.assertEqual(memory.read('Observed'), 107)
        self.assertEqual(memory.read('Program:Program1.LastPacket.Codes[0]'), 8)
        self.assertIs(memory.read('Program:Program1.LastFlag'), False)
        engine.step()
        self.assertEqual(memory.read('Observed'), 8)
        self.assertEqual(memory.read('Program:Program1.LastPacket.Codes[0]'), 9)
        self.assertIsNone(memory.values['program:program1.lastpacket']['Codes'][1])

    def test_inout_array_indices_use_the_accessing_program_scope(self):
        def configure(root, rows):
            controller = root.find('Controller')
            program = controller.find('./Programs/Program')
            array = ET.SubElement(controller.find('Tags'), 'Tag', Name='Buffer', DataType='DINT',
                                  Dimensions='2', TagType='Base')
            data = ET.SubElement(ET.SubElement(array, 'Data', Format='Decorated'),
                                 'Array', DataType='DINT', Dimensions='2')
            ET.SubElement(data, 'Element', Index='[0]', Value='4')
            ET.SubElement(data, 'Element', Index='[1]', Value='99')
            ET.SubElement(program.find('Tags'), 'Tag', Name='Samples', Usage='InOut',
                          TagType='Base', DataType='DINT', Dimensions='2')
            tag(controller.find('Tags'), 'ItemIndex', value=1)
            tag(program.find('Tags'), 'ItemIndex', value=0)
            ET.SubElement(rows, 'ParameterConnection', EndPoint1=r'\Program0.Samples',
                          EndPoint2='Buffer')
            program.find('.//RLLContent/Rung[1]/Text').text = 'ADD(Samples[ItemIndex],1,Samples[ItemIndex]);'

        engine = self.live_inout_engine(mutate=configure)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.values['buffer'], [5, 99])
        self.assertEqual(engine.memory.read('Program:Program0.Samples[0]'), 5)

    def test_invalid_inout_connections_fail_closed(self):
        for replacement, expected in (
            (None, 'Unbound Program InOut'),
            (('LiveValue', r'\Program0.Shared'), 'one binding'),
            (('StartPB', r'\Program0.Shared'), 'matching data types'),
            (('LiveValue', r'\Program0.Shared.0'), 'entire InOut'),
            ((r'\Program0.MainLocal', r'\Program0.Shared'), 'controller tag, Input or Public parameter'),
        ):
            def configure(root, rows):
                tag(root.find('./Controller/Programs/Program[1]/Tags'), 'MainLocal')
                if expected != 'one binding':
                    rows.remove(rows[4])
                if replacement:
                    ET.SubElement(rows, 'ParameterConnection',
                                  EndPoint1=replacement[0], EndPoint2=replacement[1])

            with self.subTest(replacement=replacement):
                engine = self.live_inout_engine(mutate=configure)
                self.assertIn(expected, ' '.join(engine.blockers))

    def input_inout_engine(self, *, write_connected=False, fault=False, copy_across=False):
        def configure(root, rows):
            programs = root.findall('./Controller/Programs/Program')
            tags = programs[1].find('Tags')
            for name, data_type, attrs in (
                ('PacketView', 'PacketData', {}),
                ('CodeView', 'DINT', {}),
                ('FreeCode', 'DINT', {}),
                ('ConstantCode', 'DINT', {'Constant': 'true'}),
            ):
                ET.SubElement(tags, 'Tag', Name=name, TagType='Base', DataType=data_type,
                              Usage='InOut', **attrs)
            ET.SubElement(tags, 'Tag', Name='InView', TagType='Alias', DataType='DINT',
                          AliasFor='CodeView')
            for name, target in (
                ('PacketView', r'\Program0.PacketIn'),
                ('CodeView', r'\Program0.PacketIn.Codes[0]'),
                ('FreeCode', r'\Program0.PacketIn.Codes[1]'),
                ('ConstantCode', r'\Program0.PacketIn.Codes[0]'),
            ):
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=target,
                              EndPoint2=rf'\Program1.{name}')

            # Move the record Input and its buffered connection into the
            # outer Program so the Event observes it before that Program ends.
            packet = tags.find('Tag[@Name="PacketIn"]')
            tags.remove(packet)
            programs[0].find('Tags').append(packet)
            for entry in list(rows):
                destination = entry.get('EndPoint2')
                if destination.startswith(r'\Program1.PacketIn'):
                    rows.remove(entry)
            connected_element = 1 if copy_across else 0
            ET.SubElement(rows, 'ParameterConnection', EndPoint1='Codes[0]',
                          EndPoint2=rf'\Program0.PacketIn.Codes[{connected_element}]')
            rungs = programs[0].find('.//RLLContent')
            rungs.find('Rung[1]/Text').text = 'ADD(PacketIn.Codes[0],1,PacketIn.Codes[0]);'
            action = programs[1].find('.//STContent/Line')
            action.text = 'FreeCode := InView + 3; Observed := ConstantCode / Divisor;'
            if write_connected:
                action.text = 'InView := 99;'
            if copy_across:
                action.text = 'FLL(1,CodeView,2);'

        return self.aggregate_engine(partial=True, fault=fault, mutate=configure)

    def test_inout_sees_refreshed_input_and_can_write_unconnected_member(self):
        engine = self.input_inout_engine()
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        for source, observed in ((41, 42), (50, 51)):
            memory.write('Codes[0]', source)
            engine.step()
            self.assertEqual(memory.read('Observed'), observed)
            self.assertEqual(memory.read('Program:Program1.PacketView.Codes[1]'), observed + 3)
            self.assertEqual(memory.read('Codes[0]'), source)

    def test_inout_write_to_connected_member_blocks_while_same_owner_can_write(self):
        engine = self.input_inout_engine(write_connected=True)
        self.assertIn('Connected Program Input is read-only outside its Program', ' '.join(engine.blockers))
        engine = self.input_inout_engine()
        self.assertEqual(engine.blockers, [])
        with self.assertRaisesRegex(ModelError, 'Connected Program Input is read-only'):
            engine.memory.write('Program:Program1.PacketView.Codes[0]', 99)

    def test_inout_writes_and_input_refresh_roll_back_together(self):
        engine = self.input_inout_engine(fault=True)
        self.assertEqual(engine.blockers, [])
        prior = deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.values, prior)

    def test_inout_array_fill_cannot_cross_into_connected_element(self):
        engine = self.input_inout_engine(copy_across=True)
        self.assertEqual(engine.blockers, [])
        prior = deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'Connected Program Input is read-only'):
            engine.step()
        self.assertEqual(engine.memory.values, prior)

    def input_alias_engine(self, *, fault=False, conflict=False, target='PacketIn.Codes[0]'):
        def configure(root, rows):
            controller = root.find('Controller')
            producer, consumer = controller.findall('./Programs/Program')
            tags = consumer.find('Tags')
            tags.find("Tag[@Name='PacketIn']").set('Usage', 'Local')
            for name, alias_for, dtype, source in (
                ('Requested', target, 'DINT', r'\Program0.Packet.Codes[0]'),
                ('RequestBit', 'PacketIn.Flags.0', 'BOOL', 'ConnectionFlags.2'),
            ):
                ET.SubElement(tags, 'Tag', Name=name, Usage='Input', TagType='Alias',
                              DataType=dtype, AliasFor=alias_for)
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=source,
                              EndPoint2=rf'\Program1.{name}')
            for row in list(rows):
                if row.get('EndPoint2').startswith(r'\Program1.PacketIn'):
                    rows.remove(row)
            ET.SubElement(tags, 'Tag', Name='Recipe', Usage='Public', TagType='Alias',
                          DataType='PacketData', AliasFor='PacketIn')
            ET.SubElement(producer.find('Tags'), 'Tag', Name='Readback', Usage='InOut',
                          TagType='Base', DataType='DINT', Constant='true')
            ET.SubElement(rows, 'ParameterConnection', EndPoint1=r'\Program1.Requested',
                          EndPoint2=r'\Program0.Readback')
            tag(controller.find('Tags'), 'SawRequestBit', dtype='BOOL')
            consumer.find('.//STContent/Line').text = (
                'PacketIn.Codes[0] := Requested + 10; SawRequestBit := RequestBit; '
                'Observed := Requested / Divisor;'
            )
            if conflict:
                producer.find('.//Rung/Text').text = r'MOV(61,\Program1.Recipe.Codes[0]);'

        return self.aggregate_engine(partial=True, fault=fault, mutate=configure)

    def test_connected_input_alias_refreshes_fixed_member_and_bit(self):
        engine = self.input_alias_engine()
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write(r'\Program1.Recipe.Codes[1]', 31, 'Program0')
        for observed in (17, 18):
            engine.step()
            self.assertEqual(memory.read('Observed'), observed)
            self.assertEqual(memory.read('Program:Program0.Readback'), observed)
            self.assertEqual(memory.read('Program:Program1.PacketIn.Codes[1]'), 31)
            self.assertEqual(memory.read('Program:Program1.PacketIn.Flags'), 19)
            self.assertTrue(memory.read('SawRequestBit'))

    def test_connected_input_alias_protects_storage_and_rolls_back(self):
        self.assertIn('Connected Program Input is read-only',
                      ' '.join(self.input_alias_engine(conflict=True).blockers))
        engine = self.input_alias_engine(fault=True)
        self.assertEqual(engine.blockers, [])
        before = deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.values, before)

    def test_input_alias_requires_fixed_local_scalar_storage(self):
        for target, error in (
            ('SpeedSetpoint', 'must target a Standard Local tag'),
            ('PacketIn.Codes', 'requires a supported BOOL'),
            ('PacketIn.Codes[SpeedSetpoint]', 'requires a fixed local target'),
        ):
            with self.subTest(target=target):
                self.assertIn(error, ' '.join(self.input_alias_engine(target=target).blockers))

    def output_alias_engine(self, *, fault=False, writable=False, target='LocalResult', direct=False):
        def configure(root, rows):
            controller = root.find('Controller')
            producer, consumer = controller.findall('./Programs/Program')
            tag(producer.find('Tags'), 'LocalResult', value=5)
            result = producer.find("./Tags/Tag[@Name='Result']")
            result.set('TagType', 'Alias')
            result.set('AliasFor', target)
            result.remove(result.find('Data'))
            ET.SubElement(consumer.find('Tags'), 'Tag', Name='Completed', Usage='InOut',
                          TagType='Base', DataType='DINT', Constant='true')
            ET.SubElement(rows, 'ParameterConnection', EndPoint1=r'\Program0.Result',
                          EndPoint2=r'\Program1.Completed')
            tag(controller.find('Tags'), 'ObservedCompleted')
            consumer.find('.//STContent/Line').text += ' ObservedCompleted := Completed;'
            if target != 'LocalResult':
                producer.find('.//Rung/Text').text = 'NOP();'
            else:
                producer.find('.//Rung/Text').text = 'ADD(LocalResult,10,LocalResult);'
            if direct:
                ET.SubElement(producer.find('Tags'), 'Tag', Name='LiveView', Usage='Public',
                              TagType='Alias', DataType='DINT', AliasFor='LocalResult')
                tag(controller.find('Tags'), 'ObservedDirect')
                tag(controller.find('Tags'), 'ObservedLive')
                consumer.find('.//STContent/Line').text += (
                    r' ObservedDirect := \Program0.Result; ObservedLive := \Program0.LiveView;'
                )
            if writable:
                consumer.find('.//STContent/Line').text = r'\Program0.Result := 111;'

        return self.engine(event=True, fault=fault, mutate=configure)

    def aliased_preemption_engine(self, *, fault=False):
        def configure(root, rows):
            controller = root.find('Controller')
            producer, consumer = controller.findall('./Programs/Program')
            tags = producer.find('Tags')
            tag(tags, 'LocalResult', value=5)
            result = tags.find('Tag[@Name="Result"]')
            result.set('TagType', 'Alias')
            result.set('AliasFor', 'LocalResult')
            result.remove(result.find('Data'))
            ET.SubElement(tags, 'Tag', Name='LiveView', Usage='Public', DataType='DINT',
                          TagType='Alias', AliasFor='LocalResult')
            tag(consumer.find('Tags'), 'LiveSample', 'Input')
            tag(controller.find('Tags'), 'PublicObserved')
            ET.SubElement(rows, 'ParameterConnection', EndPoint1=r'\Program0.LiveView',
                          EndPoint2=r'\Program1.LiveSample')
            producer.find('.//Rung/Text').text = 'ADD(LocalResult,10,LocalResult);'
            consumer.find('.//STContent/Line').text += ' PublicObserved := LiveSample;'

        return self.engine(event=True, fault=fault, mutate=configure)

    def test_preempting_input_distinguishes_live_public_and_completed_output_aliases(self):
        engine = self.aliased_preemption_engine()
        self.assertEqual(engine.blockers, [])
        for prior, live in ((5, 15), (15, 25)):
            engine.step()
            self.assertEqual(engine.memory.read('Observed'), prior)
            self.assertEqual(engine.memory.read('PublicObserved'), live)
            self.assertEqual(engine.memory.read('Mirrored'), live)

    def test_preempting_public_and_output_input_samples_roll_back_together(self):
        engine = self.aliased_preemption_engine(fault=True)
        self.assertEqual(engine.blockers, [])
        before = deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.values, before)

        engine.memory.write('Divisor', 1)
        engine.step()
        self.assertEqual(engine.memory.read('Observed'), 5)
        self.assertEqual(engine.memory.read('PublicObserved'), 15)

    def test_connected_output_alias_publishes_after_program_completion(self):
        engine = self.output_alias_engine()
        self.assertEqual(engine.blockers, [])
        for previous, published in ((5, 15), (15, 25)):
            engine.step()
            self.assertEqual(self.observed(engine)[2:], (previous, previous, published, published))
            self.assertEqual(engine.memory.read('Program:Program0.LocalResult'), published)
            self.assertEqual(engine.memory.read('ObservedCompleted'), previous)
            self.assertEqual(engine.memory.read('Program:Program1.Completed'), published)

    def test_direct_output_alias_preserves_completed_value_without_freezing_local_storage(self):
        engine = self.output_alias_engine(direct=True)
        self.assertEqual(engine.blockers, [])
        for previous, current in ((5, 15), (15, 25)):
            engine.step()
            self.assertEqual(engine.memory.read('ObservedDirect'), previous)
            self.assertEqual(engine.memory.read('ObservedLive'), current)
            self.assertEqual(engine.memory.read(r'\Program0.Result', 'Program1'), current)

    def test_connected_output_alias_restores_backing_value_after_event_fault(self):
        engine = self.output_alias_engine(fault=True)
        self.assertEqual(engine.blockers, [])
        before = deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        engine.memory.write('Divisor', 1)
        engine.step()
        self.assertEqual(self.observed(engine)[2:], (5, 5, 15, 15))

    def test_connected_output_alias_requires_fixed_local_scalar_storage(self):
        for target, error in (
            ('SpeedSetpoint', 'must target a Standard Local tag'),
            ('LocalResult[SpeedSetpoint]', 'requires a fixed local target'),
        ):
            with self.subTest(target=target):
                self.assertIn(error, ' '.join(self.output_alias_engine(target=target).blockers))
        self.assertIn('Direct Program Output is read-only',
                      ' '.join(self.output_alias_engine(writable=True).blockers))

    def test_packed_output_alias_shares_backing_storage_with_the_owner(self):
        def configure(root, rows):
            controller = root.find('Controller')
            producer, consumer = controller.findall('./Programs/Program')
            tag(producer.find('Tags'), 'LocalWord', value=4)
            ET.SubElement(producer.find('Tags'), 'Tag', Name='Ready', Usage='Output',
                          TagType='Alias', DataType='BOOL', AliasFor='LocalWord.1')
            tag(consumer.find('Tags'), 'ReadyIn', 'Input', dtype='BOOL')
            tag(controller.find('Tags'), 'PreviousReady', dtype='BOOL')
            tag(controller.find('Tags'), 'DirectReady', dtype='BOOL')
            tag(controller.find('Tags'), 'PublishedWord', value=8)
            for dest in (r'\Program1.ReadyIn', 'PublishedWord.0'):
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=r'\Program0.Ready', EndPoint2=dest)
            producer.find('.//Rung/Text').text = 'OTL(LocalWord.1);'
            consumer.find('.//STContent/Line').text = (
                r'PreviousReady := ReadyIn; DirectReady := \Program0.Ready;'
            )

        engine = self.engine(event=True, mutate=configure)
        self.assertEqual(engine.blockers, [])
        for previous in (False, True):
            engine.step()
            self.assertEqual(engine.memory.read('PreviousReady'), previous)
            self.assertEqual(engine.memory.read('DirectReady'), previous)
            self.assertEqual(engine.memory.read('PublishedWord'), 9)
            self.assertEqual(engine.memory.read('Program:Program0.LocalWord'), 6)

    def alias_claim_engine(self, *, usage=None, first='LocalWord.0', second='LocalWord.0'):
        def configure(root, rows):
            controller = root.find('Controller')
            producer = controller.find('./Programs/Program')
            tags = producer.find('Tags')
            tag(tags, 'LocalWord', value=4)
            if usage is None:
                for name, kind, target in (
                    ('LowIn', 'Input', 'LocalWord.0'),
                    ('LowOut', 'Output', 'LocalWord.0'),
                    ('HighIn', 'Input', 'localword.1'),
                    ('HighOut', 'Output', 'LocalWord.1'),
                ):
                    ET.SubElement(tags, 'Tag', Name=name, Usage=kind, TagType='Alias',
                                  DataType='BOOL', AliasFor=target)
                for name, value in (('Requested', 1), ('LowPublished', 0), ('HighPublished', 0)):
                    tag(controller.find('Tags'), name, value=value, dtype='BOOL')
                for source, dest in (
                    ('Requested', r'\Program0.LowIn'),
                    (r'\Program0.LowOut', 'LowPublished'),
                    (r'\Program0.HighOut', 'HighPublished'),
                ):
                    ET.SubElement(rows, 'ParameterConnection', EndPoint1=source, EndPoint2=dest)
                producer.find('.//Rung/Text').text = 'OTL(LocalWord.1);'
            else:
                controller.remove(rows)
                for name, target in (('FirstAlias', first), ('SecondAlias', second)):
                    ET.SubElement(tags, 'Tag', Name=name, Usage=usage, TagType='Alias',
                                  DataType='BOOL' if '.' in target else 'DINT', AliasFor=target)

        return self.engine(mutate=configure)

    def test_duplicate_input_or_output_aliases_are_blocked_without_connections(self):
        for usage in ('Input', 'Output'):
            with self.subTest(usage=usage):
                engine = self.alias_claim_engine(usage=usage, second='localword.00')
                self.assertEqual(engine.blockers, [
                    f'Program:Program0.SecondAlias: {usage} alias overlaps another '
                    f'{usage} alias at Program:Program0.LocalWord.0',
                ])
                with self.assertRaisesRegex(ModelError, 'Execution blocked'):
                    engine.step()
                self.assertEqual(engine.time_ms, 0)

    def test_word_and_packed_bit_aliases_overlap_in_either_order(self):
        for usage in ('Input', 'Output'):
            for first, second in (('LocalWord', 'LocalWord.0'), ('LocalWord.0', 'LocalWord')):
                with self.subTest(usage=usage, first=first, second=second):
                    engine = self.alias_claim_engine(usage=usage, first=first, second=second)
                    self.assertEqual(engine.blockers, [
                        f'Program:Program0.SecondAlias: {usage} alias overlaps another '
                        f'{usage} alias at Program:Program0.{second}',
                    ])

    def test_opposite_usage_aliases_can_share_storage_and_sibling_bits_are_independent(self):
        engine = self.alias_claim_engine()
        self.assertEqual(engine.blockers, [])
        for requested, word in ((True, 7), (False, 6)):
            engine.memory.write('Requested', requested)
            engine.step()
            self.assertEqual(engine.memory.read('LowPublished'), requested)
            self.assertTrue(engine.memory.read('HighPublished'))
            self.assertEqual(engine.memory.read('Program:Program0.LocalWord'), word)

    def typed_alias_engine(self, dtype, initial, requested, *, fault=False):
        def configure(root, rows):
            controller = root.find('Controller')
            producer, consumer = controller.findall('./Programs/Program')
            producer_tags = producer.find('Tags')
            consumer_tags = consumer.find('Tags')
            for tags, name in ((producer_tags, 'Command'), (producer_tags, 'Result'),
                               (consumer_tags, 'Sample'), (consumer_tags, 'Published'),
                               (controller.find('Tags'), 'Mirrored')):
                tags.remove(tags.find(f"Tag[@Name='{name}']"))
            tag(controller.find('Tags'), 'TypedRequest', value=requested, dtype=dtype)
            tag(controller.find('Tags'), 'Mirrored', value=initial, dtype=dtype)
            tag(controller.find('Tags'), 'ObservedDirect', value=initial, dtype=dtype)
            tag(controller.find('Tags'), 'ObservedLatched', value=initial, dtype=dtype)
            tag(producer_tags, 'LocalCommand', value=initial, dtype=dtype)
            tag(producer_tags, 'LocalResult', value=initial, dtype=dtype)
            tag(consumer_tags, 'Sample', 'Input', initial, dtype)
            tag(consumer_tags, 'Published', 'Public', initial, dtype)
            for name, usage, target in (('Command', 'Input', 'LocalCommand'),
                                        ('Result', 'Output', 'LocalResult')):
                ET.SubElement(producer_tags, 'Tag', Name=name, Usage=usage, TagType='Alias',
                              DataType=dtype, AliasFor=target)
            rows[0].set('EndPoint1', 'TypedRequest')
            routine = producer.find('.//Routine')
            routine.remove(routine.find('RLLContent'))
            routine.set('Type', 'ST')
            ET.SubElement(ET.SubElement(routine, 'STContent'), 'Line', Number='0').text = (
                'LocalResult := Command; EVENT(Task1);'
            )
            consumer.find('.//STContent/Line').text = (
                r'ObservedDirect := \Program0.Result; ObservedLatched := Sample;'
                ' Observed := 1 / Divisor;'
            )

        return self.engine(event=True, fault=fault, mutate=configure)

    def test_program_aliases_keep_exact_wide_integer_and_time_values(self):
        for dtype, initial, requested in (
            ('USINT', 3, 255),
            ('UINT', 3, 65_535),
            ('UDINT', 3, 4_294_967_295),
            ('LINT', -9_007_199_254_740_993, -9_007_199_254_740_991),
            ('ULINT', 18_446_744_073_709_551_614, 18_446_744_073_709_551_615),
            ('TIME32', -1_001, 1001),
            ('TIME', -2_700_000_001, 2_700_000_001),
            ('LTIME', -1_001, 1001),
            ('DT', 1_767_225_600_123_456, 1_767_225_600_123_457),
            ('LDT', 1_767_225_600_123_456_789, 1_767_225_600_123_456_790),
        ):
            with self.subTest(dtype=dtype):
                engine = self.typed_alias_engine(dtype, initial, requested)
                self.assertEqual(engine.blockers, [])
                for previous in (initial, requested):
                    engine.step()
                    values = tuple(engine.memory.read(name, allow_time=True) for name in (
                        'ObservedDirect', 'ObservedLatched', 'Mirrored', 'Program:Program1.Published',
                    ))
                    self.assertEqual(values, (previous, previous, requested, requested))

    def test_time_alias_fault_rolls_back_buffered_and_backing_values(self):
        engine = self.typed_alias_engine('LDT', 1_767_225_600_123_456_789,
                                         1_767_225_600_123_456_790, fault=True)
        self.assertEqual(engine.blockers, [])
        before = deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.values, before)

    def public_alias_engine(self, *, fault=False, writable=True, target='SharedValue', constant=False):
        def configure(root, rows):
            controller = root.find('Controller')
            producer, consumer = controller.findall('./Programs/Program')
            tag(controller.find('Tags'), 'SharedValue', value=11).set('Constant', str(constant).lower())
            tag(consumer.find('Tags'), 'Requested', 'Input')
            ET.SubElement(producer.find('Tags'), 'Tag', Name='SharedPublic', Usage='Public',
                          TagType='Alias', DataType='DINT', AliasFor=target)
            ET.SubElement(consumer.find('Tags'), 'Tag', Name='LiveView', Usage='InOut',
                          TagType='Base', DataType='DINT', Constant=str(not writable).lower())
            ET.SubElement(rows, 'ParameterConnection', EndPoint1=r'\Program0.SharedPublic',
                          EndPoint2=r'\Program1.Requested')
            ET.SubElement(rows, 'ParameterConnection', EndPoint1=r'\Program1.LiveView',
                          EndPoint2=r'\Program0.SharedPublic')
            producer.find('.//Rung/Text').text = 'ADD(SharedValue,3,SharedValue);' if not constant else 'NOP();'
            line = consumer.find('.//STContent/Line')
            line.text = 'Observed := Requested;'
            if writable:
                line.text += ' LiveView := LiveView + 2;'
            line.text += ' Observed := Observed / Divisor;'

        return self.engine(event=True, fault=fault, mutate=configure)

    def test_public_alias_sources_a_buffered_input_and_live_inout(self):
        engine = self.public_alias_engine()
        self.assertEqual(engine.blockers, [])
        for observed, shared in ((14, 16), (19, 21)):
            engine.step()
            self.assertEqual(engine.memory.read('Observed'), observed)
            self.assertEqual(engine.memory.read('SharedValue'), shared)

    def test_public_alias_resolves_constant_target_and_rolls_back_writes(self):
        read_only = self.public_alias_engine(writable=False, constant=True)
        self.assertEqual(read_only.blockers, [])
        read_only.step()
        self.assertEqual(read_only.memory.read('Observed'), 11)
        self.assertIn('requires a writable target',
                      ' '.join(self.public_alias_engine(constant=True).blockers))

        engine = self.public_alias_engine(fault=True)
        self.assertEqual(engine.blockers, [])
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.read('SharedValue'), 11)
        self.assertEqual(engine.memory.read('Program:Program1.Requested'), 0)
        engine.memory.write('Divisor', 1)
        engine.step()
        self.assertEqual(engine.memory.read('Observed'), 14)

    def test_output_public_alias_resolves_real_destination_and_detects_overlap(self):
        def engine(target, *, constant=False):
            def configure(root, rows):
                controller = root.find('Controller')
                tag(controller.find('Tags'), 'Separate', value=-3).set('Constant', str(constant).lower())
                consumer = controller.find('./Programs/Program[2]/Tags')
                ET.SubElement(consumer, 'Tag', Name='ExternalView', Usage='Public', TagType='Alias',
                              AliasFor=target)
                tag(controller.find('./Programs/Program[1]/Tags'), 'OtherResult', 'Output', 23)
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=r'\Program0.OtherResult',
                              EndPoint2=r'\Program1.ExternalView')
            return self.engine(mutate=configure)

        accepted = engine('Separate')
        self.assertEqual(accepted.blockers, [])
        accepted.memory.write('SpeedSetpoint', 10)
        accepted.step()
        self.assertEqual(accepted.memory.read('Separate'), 23)
        self.assertIn('Outputs overlap at Mirrored', ' '.join(engine('Mirrored').blockers))
        self.assertIn('Destination Separate is constant', ' '.join(engine('Separate', constant=True).blockers))

    def test_public_alias_endpoints_use_resolved_array_members_and_packed_bits(self):
        def configure(root, rows):
            producer, consumer = root.findall('./Controller/Programs/Program')
            ET.SubElement(consumer.find('Tags'), 'Tag', Name='MirrorCodes', Usage='Public',
                          TagType='Alias', DataType='DINT', AliasFor='PacketMirror.Codes')
            ET.SubElement(producer.find('Tags'), 'Tag', Name='ReadyBit', Usage='Public',
                          TagType='Alias', DataType='BOOL', AliasFor='ConnectionFlags.2')
            for row in rows:
                if row.get('EndPoint1') == 'ConnectionFlags.2':
                    row.set('EndPoint1', r'\Program0.ReadyBit')
                elif row.get('EndPoint2') == 'PacketMirror.Codes[0]':
                    row.set('EndPoint2', r'\Program1.MirrorCodes[0]')

        engine = self.aggregate_engine(partial=True, mutate=configure)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertEqual(engine.memory.read('PacketMirror.Codes[0]'), 8)
        self.assertEqual(engine.memory.read('Program:Program1.PacketIn.Flags'), 17)
        self.assertIsNone(engine.memory.values['packetmirror']['Codes'][1])

    def test_public_alias_requires_fixed_local_or_controller_base_storage(self):
        for target, error in (
            ('Missing', 'Unknown Public alias target'),
            (r'\Program0.Result', 'fixed local or controller target'),
            ('SharedValue[SpeedSetpoint]', 'fixed local or controller target'),
            ('Result', 'must target a Local tag or controller tag'),
        ):
            with self.subTest(target=target):
                self.assertIn(error, ' '.join(self.public_alias_engine(target=target).blockers))

    def direct_access_engine(self, *, observe=r'\Program0.Register', write=r'\Program1.Request',
                             connected=False, fault=False):
        def configure(root, rows):
            controller = root.find('Controller')
            producer, consumer = controller.findall('./Programs/Program')
            tag(producer.find('Tags'), 'Register', 'Public', 6)
            tag(producer.find('Tags'), 'Private', 'Local', 99)
            tag(consumer.find('Tags'), 'Request', 'Input', 2)
            tag(consumer.find('Tags'), 'Feedback', 'Public')
            text = consumer.find('.//STContent/Line')
            text.text = rf'Observed := {observe} + \Program1.Request; Feedback := Observed / Divisor;'
            rungs = producer.find('.//RLLContent')
            rungs.find('Rung[1]/Text').text = rf'ADD({observe},1,Register)MOV(Register,{write});'
            if connected:
                ET.SubElement(rows, 'ParameterConnection', EndPoint1='SpeedSetpoint',
                              EndPoint2=r'\Program1.Request')

        return self.engine(event=True, fault=fault, mutate=configure)

    def test_direct_parameters_visible_to_an_event_before_the_producer_completes(self):
        engine = self.direct_access_engine()
        self.assertEqual(engine.blockers, [])
        for expected in (14, 16):
            engine.step()
            self.assertEqual(engine.memory.read('Observed'), expected)
            self.assertEqual(engine.memory.read('Program:Program1.Feedback'), expected)

    def test_direct_read_of_connected_input_and_rejected_direct_write(self):
        engine = self.direct_access_engine(connected=True, write=r'\Program1.Feedback')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('SpeedSetpoint', 21)
        engine.step()
        self.assertEqual(engine.memory.read('Observed'), 28)
        reader = Engine(engine.project, mode='routine', routine='Program1/Main')
        self.assertEqual(reader.memory.read(r'\program1.Request', 'Program0'), 2)
        self.assertIn('Connected Program Input is read-only',
                      ' '.join(self.direct_access_engine(connected=True).blockers))

    def test_direct_subscripts_use_the_calling_programs_live_index(self):
        def configure(root, rows):
            producer, consumer = root.findall('./Controller/Programs/Program')
            tag(producer.find('Tags'), 'SelectCode', value=1)
            tag(consumer.find('Tags'), 'SelectCode', value=0)
            tag(producer.find('Tags'), 'PublishedCode', 'Public')
            tag(producer.find('Tags'), 'CodeMatches', dtype='BOOL')
            producer.find('.//Rung/Text').text = (
                r'CMP(\Program0.Packet.Codes[SelectCode] = 7)OTE(CodeMatches);'
            )
            consumer.find('.//STContent/Line').text = (
                r'\Program0.PublishedCode := \Program0.Packet.Codes[SelectCode];'
            )
            producer.find("./Tags/Tag[@Name='Packet']").set('Usage', 'Public')
            array = producer.find("./Tags/Tag[@Name='Packet']//ArrayMember[@Name='Codes']")
            ET.SubElement(array, 'Element', Index='[1]', Value='43')
            for row in list(rows):
                if 'Packet' in (row.get('EndPoint1') + row.get('EndPoint2')):
                    rows.remove(row)
            producer.find('.//Rung[@Number="1"]/Text').text = 'EVENT(Task1);'

        engine = self.aggregate_engine(mutate=configure)
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertFalse(engine.memory.read('Program:Program0.CodeMatches'))
        self.assertEqual(engine.memory.read('Program:Program0.PublishedCode'), 7)
        engine.memory.write('Program:Program1.SelectCode', 1)
        engine.step()
        self.assertEqual(engine.memory.read('Program:Program0.PublishedCode'), 43)

    def test_direct_parameters_do_not_fall_back_or_expose_locals(self):
        for observe, error in ((r'\Missing.SpeedSetpoint', 'Unknown Program parameter'),
                               (r'\Program0.Private', 'Input, Output or Public')):
            with self.subTest(observe=observe):
                self.assertIn(error, ' '.join(self.direct_access_engine(observe=observe).blockers))

    def test_fault_rolls_back_direct_parameter_writes(self):
        engine = self.direct_access_engine(fault=True)
        self.assertEqual(engine.blockers, [])
        previous = deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.values, previous)

    def direct_output_engine(self, *, fault=False, writable=False, event=True):
        def configure(root, _rows):
            producer, consumer = root.findall('./Controller/Programs/Program')
            tag(producer.find('Tags'), 'LiveResult', 'Public')
            content = producer.find('.//RLLContent')
            content.find('./Rung[1]/Text').text = 'ADD(Result,10,Result)MOV(Result,LiveResult);'
            text = consumer.find('.//STContent/Line')
            text.text = r'Observed := \Program0.Result / Divisor;'
            if writable:
                text.text += r' \Program0.Result := 111;'
        return self.engine(event=event, fault=fault, mutate=configure)

    def test_direct_output_samples_last_completion_across_event_preemption(self):
        engine = self.direct_output_engine()
        self.assertEqual(engine.blockers, [])
        for previous, completed in ((5, 15), (15, 25)):
            engine.step()
            self.assertEqual(engine.memory.read('Observed'), previous)
            self.assertEqual(engine.memory.read('Program:Program0.LiveResult'), completed)
            self.assertEqual(engine.memory.read(r'\Program0.Result', 'Program1'), completed)

        serial = self.direct_output_engine(event=False)
        self.assertEqual(serial.blockers, [])
        serial.step()
        self.assertEqual(serial.memory.read('Observed'), 15)

    def test_direct_output_write_is_rejected(self):
        self.assertIn('Direct Program Output is read-only',
                      ' '.join(self.direct_output_engine(writable=True).blockers))

    def test_direct_output_completion_rolls_back_when_a_later_program_faults(self):
        engine = self.direct_output_engine(fault=True, event=False)
        self.assertEqual(engine.blockers, [])
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(engine.memory.read(r'\Program0.Result', 'Program1'), 5)
        engine.memory.write('Divisor', 1)
        engine.step()
        self.assertEqual(engine.memory.read('Observed'), 15)

    def test_preempting_fbd_reads_completed_output_array_elements_and_bits(self):
        def configure(root, _rows):
            controller = root.find('Controller')
            tags = controller.find('Tags')
            tag(tags, 'SeenBit', dtype='BOOL')
            tag(tags, 'SeenCode')
            routine = controller.find('./Programs/Program[2]//Routine')
            routine.set('Type', 'FBD')
            routine.remove(routine.find('STContent'))
            sheet = ET.SubElement(ET.SubElement(routine, 'FBDContent'), 'Sheet', Number='1')
            for ident, source, dest in (
                (1, r'\Program0.Packet.Codes[0]', 'SeenCode'),
                (3, r'\Program0.Packet.Flags.0', 'SeenBit'),
            ):
                ET.SubElement(sheet, 'IRef', ID=str(ident), Operand=source)
                ET.SubElement(sheet, 'ORef', ID=str(ident + 1), Operand=dest)
                ET.SubElement(sheet, 'Wire', FromID=str(ident), ToID=str(ident + 1))
            rung = controller.find('./Programs/Program[1]//Rung/Text')
            rung.text = 'ADD(Packet.Codes[0],1,Packet.Codes[0])OTL(Packet.Flags.0);'

        engine = self.aggregate_engine(partial=True, mutate=configure)
        self.assertEqual(engine.blockers, [])
        for code, bit in ((7, False), (8, True)):
            engine.step()
            self.assertEqual(engine.memory.read('SeenCode'), code)
            self.assertEqual(engine.memory.read('SeenBit'), bit)

    def all_languages_engine(self, *, direct=False):
        def configure(root):
            controller = root.find('Controller')
            producer, text, diagram, chart = controller.findall('./Programs/Program')
            tag(producer.find('Tags'), 'Ready', 'Output', 0, 'BOOL')
            if direct:
                tag(producer.find('Tags'), 'ChartGate', 'Public', 0, 'BOOL')
            tag(text.find('Tags'), 'ReadyIn', 'Input', 0, 'BOOL')
            tag(text.find('Tags'), 'TextReady', 'Public' if direct else 'Output', 0, 'BOOL')
            tag(diagram.find('Tags'), 'Signal', 'Input', 0, 'BOOL')
            tag(diagram.find('Tags'), 'DiagramReady', 'Output', 0, 'BOOL')
            tag(chart.find('Tags'), 'Proceed', 'Input', 0, 'BOOL')

            routine = text.find('.//Routine')
            routine.remove(routine.find('RLLContent'))
            routine.set('Type', 'ST')
            ET.SubElement(ET.SubElement(routine, 'STContent'), 'Line',
                          Number='0').text = r'TextReady := \Program0.Ready;' if direct else 'TextReady := ReadyIn;'

            routine = diagram.find('.//Routine')
            routine.remove(routine.find('RLLContent'))
            routine.set('Type', 'FBD')
            sheet = ET.SubElement(ET.SubElement(routine, 'FBDContent'), 'Sheet', Number='1')
            ET.SubElement(sheet, 'IRef', ID='1', Operand=r'\Program1.TextReady' if direct else 'Signal')
            ET.SubElement(sheet, 'ORef', ID='2', Operand=r'\Program0.ChartGate' if direct else 'DiagramReady')
            ET.SubElement(sheet, 'Wire', FromID='1', ToID='2')

            reference = ET.parse(Path(__file__).resolve().parents[1] / 'samples/SFCTransitionCallLab.L5X')
            for saved in reference.findall('./Controller/Tags/Tag'):
                name = saved.get('Name')
                if name in ('Waiting', 'Running', 'Complete', 'StartResult', 'FinishResult', 'FinishRequest'):
                    controller.find('Tags').append(saved)
            routine = chart.find('.//Routine')
            routine.remove(routine.find('RLLContent'))
            routine.set('Type', 'SFC')
            flow = reference.find('.//SFCContent')
            flow.find('.//Transition[@ID="1"]//Line').text = r'\Program0.ChartGate' if direct else 'Proceed'
            flow.find('.//Transition[@ID="3"]//Line').text = 'FinishRequest'
            routine.append(flow)
            if not direct:
                rows = ET.SubElement(controller.find('Tasks'), 'ParameterConnections')
                for first, second in (
                    (r'\Program0.Ready', r'\Program1.ReadyIn'),
                    (r'\Program1.TextReady', r'\Program2.Signal'),
                    (r'\Program2.DiagramReady', r'\Program3.Proceed'),
                ):
                    ET.SubElement(rows, 'ParameterConnection', EndPoint1=first, EndPoint2=second)

        specs = [dict(Priority=str(priority)) for priority in range(1, 5)]
        return fixtures.TaskSchedulerTests.engine(
            self, specs, [['XIC(StartPB)OTE(Ready);'], ['NOP();'], ['NOP();'], ['NOP();']],
            mutate=configure,
        )
    def test_ladder_st_fbd_and_sfc_share_the_program_pipeline(self):
        for direct in (False, True):
            with self.subTest(direct=direct):
                engine = self.all_languages_engine(direct=direct)
                self.assertEqual(engine.blockers, [])
                engine.step()
                self.assertTrue(engine.memory.read('Waiting.X'))
                engine.memory.write('StartPB', True)
                engine.step()
                self.assertTrue(engine.memory.read('StartResult'))
                engine.step()
                self.assertTrue(engine.memory.read('Running.X'))
