"""Program scan boundaries for L5X parameter connections."""
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine
import test_task_scheduler as fixtures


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
            (('StartPB', r'\Program0.Command'), 'matching scalar data types'),
            ((r'\Program0.Result', 'Nonexistent'), 'Unknown endpoint'),
            ((r'\Program0.Result.0', 'Mirrored'), 'whole tag'),
            (('Mirrored', 'SpeedSetpoint'), 'Input or Output'),
        ):
            def invalid(_root, rows):
                if expected == 'matching scalar data types':
                    rows.remove(rows[0])
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=endpoints[0], EndPoint2=endpoints[1])

            with self.subTest(endpoints=endpoints):
                self.assertIn(expected, ' '.join(self.engine(mutate=invalid).blockers))

    def test_isolated_routine_does_not_run_program_connections(self):
        project = self.engine().project
        engine = Engine(project, mode='routine', routine='Program0/Main')
        self.assertEqual(engine.blockers, [])
        engine.memory.write('SpeedSetpoint', 10)
        engine.step()
        self.assertEqual(self.observed(engine), (0, 2, 0, 0, 0, -1))

    def test_ladder_st_fbd_and_sfc_share_the_program_pipeline(self):
        def configure(root):
            controller = root.find('Controller')
            producer, text, diagram, chart = controller.findall('./Programs/Program')
            tag(producer.find('Tags'), 'Ready', 'Output', 0, 'BOOL')
            tag(text.find('Tags'), 'ReadyIn', 'Input', 0, 'BOOL')
            tag(text.find('Tags'), 'TextReady', 'Output', 0, 'BOOL')
            tag(diagram.find('Tags'), 'Signal', 'Input', 0, 'BOOL')
            tag(diagram.find('Tags'), 'DiagramReady', 'Output', 0, 'BOOL')
            tag(chart.find('Tags'), 'Proceed', 'Input', 0, 'BOOL')

            routine = text.find('.//Routine')
            routine.remove(routine.find('RLLContent'))
            routine.set('Type', 'ST')
            ET.SubElement(ET.SubElement(routine, 'STContent'), 'Line',
                          Number='0').text = 'TextReady := ReadyIn;'

            routine = diagram.find('.//Routine')
            routine.remove(routine.find('RLLContent'))
            routine.set('Type', 'FBD')
            sheet = ET.SubElement(ET.SubElement(routine, 'FBDContent'), 'Sheet', Number='1')
            ET.SubElement(sheet, 'IRef', ID='1', Operand='Signal')
            ET.SubElement(sheet, 'ORef', ID='2', Operand='DiagramReady')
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
            flow.find('.//Transition[@ID="1"]//Line').text = 'Proceed'
            flow.find('.//Transition[@ID="3"]//Line').text = 'FinishRequest'
            routine.append(flow)
            rows = ET.SubElement(controller.find('Tasks'), 'ParameterConnections')
            for first, second in (
                (r'\Program0.Ready', r'\Program1.ReadyIn'),
                (r'\Program1.TextReady', r'\Program2.Signal'),
                (r'\Program2.DiagramReady', r'\Program3.Proceed'),
            ):
                ET.SubElement(rows, 'ParameterConnection', EndPoint1=first, EndPoint2=second)

        specs = [dict(Priority=str(priority)) for priority in range(1, 5)]
        engine = fixtures.TaskSchedulerTests.engine(
            self, specs, [['XIC(StartPB)OTE(Ready);'], ['NOP();'], ['NOP();'], ['NOP();']],
            mutate=configure,
        )
        self.assertEqual(engine.blockers, [])
        engine.step()
        self.assertTrue(engine.memory.read('Waiting.X'))
        engine.memory.write('StartPB', True)
        engine.step()
        self.assertTrue(engine.memory.read('StartResult'))
        engine.step()
        self.assertTrue(engine.memory.read('Running.X'))
