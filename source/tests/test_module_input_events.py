"""Simulated input production and Event task releases at the scan boundary."""
from base64 import b64encode
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

from logixlab.model import ModelError
from logixlab.server import Application


SAMPLE = Path(__file__).resolve().parents[1] / 'samples/ModuleStatusLab.L5X'


def project_source(*, event_tag='Local:2:I', timeout=False, priority='1', fault=False):
    root = ET.parse(SAMPLE).getroot()
    controller = root.find('Controller')
    controller.find('./Modules/Module[@Name="RackOutput"]').set('Inhibited', 'false')
    tags = controller.find('Tags')
    for name in ('Local:2:I', 'Observed', 'Count', 'Cause', 'AtPeriodic'):
        tag = ET.SubElement(tags, 'Tag', Name=name, TagType='Base', DataType='DINT')
        ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                      'DataValue', DataType='DINT', Value='0')
    owner = controller.find('./Programs/Program')
    rungs = owner.find('.//RLLContent')
    rungs.clear()
    for index, line in enumerate(('XIC(SendImmediate)EVENT(OnInput);', 'MOV(Count,AtPeriodic);')):
        ET.SubElement(ET.SubElement(rungs, 'Rung', Number=str(index), Type='N'), 'Text').text = line
    event = ET.SubElement(controller.find('Programs'), 'Program', Name='InputProgram',
                          MainRoutineName='Main', Class='Standard')
    params = ET.SubElement(event, 'Tags')
    tag = ET.SubElement(params, 'Tag', Name='Image', TagType='Base', DataType='DINT', Usage='Input')
    ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                  'DataValue', DataType='DINT', Value='0')
    routine = ET.SubElement(ET.SubElement(event, 'Routines'), 'Routine', Name='Main', Type='ST')
    logic = ET.SubElement(routine, 'STContent')
    lines = ['Observed := Image;', 'Count := Count + 1;', 'GSV(Task,THIS,Status,Cause);']
    if fault:
        lines.append('Observed := Observed / OutputCommand;')
        tags.find('Tag[@Name="OutputCommand"]/Data/DataValue').set('Value', '0')
    for index, line in enumerate(lines):
        ET.SubElement(logic, 'Line', Number=str(index)).text = line
    connections = ET.SubElement(controller, 'ParameterConnections')
    ET.SubElement(connections, 'ParameterConnection', EndPoint1='Local:2:I',
                  EndPoint2=r'\InputProgram.Image')
    tasks = controller.find('Tasks')
    tasks[0].attrib.update(Type='PERIODIC', Rate='10', Priority='5', DisableUpdateOutputs='true')
    task = ET.SubElement(tasks, 'Task', Name='OnInput', Type='EVENT', Class='Standard',
                         Priority=priority, Rate='10', Watchdog='500', InhibitTask='false',
                         DisableUpdateOutputs='true')
    ET.SubElement(task, 'EventInfo', EventTrigger='Module Input Data State Change',
                  EventTag=event_tag, EnableTimeout=str(timeout).lower())
    ET.SubElement(ET.SubElement(task, 'ScheduledPrograms'), 'ScheduledProgram', Name='InputProgram')
    return ET.tostring(root)


class ModuleInputEventTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.app = Application(work.name)
        self.addCleanup(self.app.close)

    def load(self, **options):
        data = {'name': 'ModuleInputTest.L5X', 'content': b64encode(project_source(**options)).decode()}
        return self.app.command('load', data)['blockers']

    def connect(self, state='running'):
        fields = dict(module='RackOutput', state=state, project_generation=self.app.generation)
        if state == 'faulted':
            fields.update(fault_code=5, fault_info=0)
        self.app.command('module-connection', fields)

    def queue(self, identity, *writes):
        self.app.command('device-io-configure', {'allow_writes': True})
        self.app.device_io.enqueue({
            'request_id': identity, 'instance_id': self.app.instance_id,
            'project_generation': self.app.generation,
            'writes': [dict(tag=tag, value=value) for tag, value in writes],
        })

    def step(self, dt=10):
        self.app.command('step', {'dt': dt})

    def values(self, *names):
        return [self.app.engine.memory.read(name) for name in names]

    def event(self):
        return self.app.engine.scheduler_description()['tasks'][1]

    def test_device_changes_release_st_and_refresh_its_program_input(self):
        self.assertEqual(self.load(), [])
        self.connect()
        self.step(5)
        self.assertEqual(self.event()['executions'], 0)
        self.queue('rising', ('local:2:i.1', True))
        self.queue('otherbit', ('Local:2:I.2', True))
        self.step(5)
        self.assertEqual(self.values('Observed', 'Count', 'Cause', 'AtPeriodic'), [6, 1, 0, 1])
        self.assertEqual(self.event()['last_release_ms'], 6)
        self.queue('unchanged', ('Local:2:I', 6))
        self.step()
        self.assertEqual(self.values('Count'), [1])
        self.queue('falling', ('Local:2:I', 0))
        self.step()
        self.assertEqual(self.values('Observed', 'Count'), [0, 2])

    def test_disconnected_and_rejected_writes_do_not_trigger(self):
        self.assertEqual(self.load(), [])
        self.queue('disconnected', ('Local:2:I', 1))
        self.step()
        self.connect()
        self.queue('rejected', ('Local:2:I', 2), ('OutputCommand', 1 << 32))
        self.step()
        self.assertEqual(self.values('Local:2:I', 'Count'), [1, 0])
        self.assertEqual(self.app.device_io.receipt('rejected')['status'], 'rejected')
        self.app.command('write', {'tag': 'Local:2:I', 'value': 3})
        self.step()
        self.assertEqual(self.values('Local:2:I', 'Count'), [3, 0])
        self.connect('faulted')
        self.queue('faulted', ('Local:2:I', 0))
        self.step()
        self.assertEqual(self.values('Local:2:I', 'Count'), [0, 0])

    def test_event_rollback_retries_existing_input_delivery(self):
        self.assertEqual(self.load(fault=True), [])
        self.connect()
        self.queue('input', ('Local:2:I', 9))
        with self.assertRaisesRegex(ModelError, 'zero'):
            self.step()
        self.assertEqual(self.values('Local:2:I', 'Observed', 'Count', 'Program:InputProgram.Image'),
                         [9, 0, 0, 0])
        self.assertEqual((self.app.engine.time_ms, self.event()['executions']), (0, 0))
        self.app.command('write', {'tag': 'OutputCommand', 'value': 1})
        self.step()
        self.assertEqual(self.values('Observed', 'Count'), [9, 1])
        self.step()
        self.assertEqual(self.values('Count'), [1])

    def test_coincident_input_and_periodic_release_share_priority_rules(self):
        for priority, observed in (('1', 1), ('5', 0), ('10', 0)):
            with self.subTest(priority=priority):
                self.assertEqual(self.load(priority=priority), [])
                self.connect()
                self.step(9)
                self.queue(f'input-{priority}', ('Local:2:I', 7))
                self.step(1)
                self.assertEqual(self.values('AtPeriodic', 'Count'), [observed, 1])

    def test_module_event_keeps_timeout_and_instruction_causes(self):
        self.assertEqual(self.load(timeout=True), [])
        self.connect()
        self.queue('input', ('Local:2:I', 8))
        self.step(10)
        self.assertEqual(self.values('Count', 'Cause'), [1, 0])
        self.step(1)
        self.assertEqual(self.values('Count', 'Cause'), [2, 2])
        self.app.command('write', {'tag': 'SendImmediate', 'value': True})
        self.step(9)
        self.assertEqual(self.values('Count', 'Cause'), [3, 3])

    def test_requires_whole_input_image_with_imported_route(self):
        for source in ('Local:2:I.0', 'Local:2:O', 'Local:4:I', 'Missing', ''):
            with self.subTest(source=source):
                self.assertIn('whole modeled Standard input image', ' '.join(self.load(event_tag=source)))
