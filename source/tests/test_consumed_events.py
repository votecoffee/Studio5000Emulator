"""Device delivery of whole Consumed tags and their Event-task notifications."""
from base64 import b64encode
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

from logixlab.device_io import DeviceIOError
from logixlab.model import ModelError
from logixlab.server import Application
from test_module_input_events import project_source


def consumed_project(*, array=False, fault=False, mutate=None):
    root = ET.fromstring(project_source(fault=fault))
    controller = root.find('Controller')
    tag = controller.find('./Tags/Tag[@Name="Local:2:I"]')
    tag.attrib.update(Name='PeerInput', TagType='Consumed', ExternalAccess='Read Only')
    ET.SubElement(tag, 'ConsumeInfo', Producer='PeerPLC', RemoteTag='PeerValue', RPI='10')
    controller.find('.//ParameterConnection').set('EndPoint1', 'PeerInput')
    info = controller.find('.//EventInfo')
    info.attrib.update(EventTrigger='Consumed Tag', EventTag='PeerInput')
    if array:
        for item in (tag, controller.find('.//Tag[@Name="Image"]')):
            item.attrib.update(DataType='REAL', Dimensions='2')
            data = item.find('Data')
            data.remove(data[0])
            value = ET.SubElement(data, 'Array', DataType='REAL', Dimensions='2')
            for index in range(2):
                ET.SubElement(value, 'Element', Index=f'[{index}]', Value='0')
        observed = controller.find('.//Tag[@Name="Observed"]')
        observed.set('DataType', 'REAL')
        observed.find('Data/DataValue').set('DataType', 'REAL')
        controller.find('./Programs/Program[@Name="InputProgram"]//STContent/Line').text = (
            'Observed := Image[0] + Image[1];'
        )
    if mutate:
        mutate(controller, tag, info)
    return ET.tostring(root)


class ConsumedEventTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.app = Application(work.name)
        self.addCleanup(self.app.close)
        self.app.command('device-io-configure', {'allow_writes': True})

    def load(self, **options):
        return self.app.command('load', {
            'name': 'ConsumedTest.L5X', 'content': b64encode(consumed_project(**options)).decode(),
        })

    def delivery(self, identity, values, **options):
        packet = dict(tag='PeerInput', producer='PeerPLC', remote_tag='PeerValue',
                      data_type='DINT', value=values, event_trigger=True)
        packet.update(options)
        return dict(request_id=identity, instance_id=self.app.instance_id,
                    project_generation=self.app.generation, consume=packet)

    def step(self):
        return self.app.command('step', {'dt': 10})

    def values(self, *tags):
        return [self.app.engine.memory.read(tag) for tag in tags]

    def test_explicit_notification_releases_same_value_only_once_per_request(self):
        self.assertEqual(self.load()['blockers'], [])
        passive = self.delivery('passive', 7, event_trigger=False)
        self.app.device_io.enqueue(passive)
        self.step()
        self.assertEqual(self.values('PeerInput', 'Observed', 'Count'), [7, 0, 0])
        for index in (1, 2):
            packet = self.delivery(f'send-{index}', 7, producer='peerplc')
            self.assertEqual(self.app.device_io.enqueue(packet)['status'], 'queued')
            self.step()
            self.assertEqual(self.values('Observed', 'Count', 'AtPeriodic', 'Cause'), [7, index, index, 0])
            self.assertEqual(self.app.device_io.enqueue(packet)['status'], 'applied')
            self.step()
            self.assertEqual(self.values('Count'), [index])

    def test_real_array_delivery_is_atomic_and_rejects_mismatches(self):
        self.assertEqual(self.load(array=True)['blockers'], [])
        for index, (value, options) in enumerate((
            ([3, 4], {'data_type': 'DINT'}),
            ([3, 4], {'data_type': 'REAL', 'remote_tag': 'OtherTag'}),
            ([3], {'data_type': 'REAL'}),
            ([3, 1e100], {'data_type': 'REAL'}),
        )):
            identity = f'invalid-{index}'
            self.app.device_io.enqueue(self.delivery(identity, value, **options))
            self.step()
            self.assertEqual(self.app.device_io.receipt(identity)['status'], 'rejected')
            self.assertEqual(self.values('PeerInput', 'Count'), [[0.0, 0.0], 0])
        packet = self.delivery('array', [2.5, -7.25], data_type='REAL')
        self.app.device_io.enqueue(packet)
        packet['consume']['value'][0] = 100
        self.step()
        self.assertEqual(self.values('PeerInput', 'Observed', 'Count'), [[2.5, -7.25], -4.75, 1])

    def test_fault_preserves_applied_delivery_and_retries_event(self):
        self.assertEqual(self.load(fault=True)['blockers'], [])
        self.app.device_io.enqueue(self.delivery('faulting', 9))
        with self.assertRaisesRegex(ModelError, 'zero'):
            self.step()
        self.assertEqual(self.values('PeerInput', 'Observed', 'Count'), [9, 0, 0])
        self.assertEqual(self.app.device_io.receipt('faulting')['status'], 'applied')
        self.app.command('write', {'tag': 'OutputCommand', 'value': 1})
        self.step()
        self.step()
        self.assertEqual(self.values('Observed', 'Count'), [9, 1])

    def test_consumed_storage_rejects_normal_logic_and_device_writes(self):
        def writable_source(controller, tag, info):
            tag.set('ExternalAccess', 'Read/Write')

        self.assertEqual(self.load(mutate=writable_source)['blockers'], [])
        with self.assertRaisesRegex(ModelError, 'Read-only destination'):
            self.app.command('write', {'tag': 'PeerInput', 'value': 5})
        ordinary = self.delivery('ordinary', 5)
        del ordinary['consume']
        ordinary['writes'] = [dict(tag='PeerInput', value=5)]
        self.app.device_io.enqueue(ordinary)
        self.step()
        self.assertEqual(self.app.device_io.receipt('ordinary')['status'], 'rejected')
        self.assertEqual(self.values('PeerInput', 'Count'), [0, 0])

        def ladder_store(controller, tag, info):
            controller.find('.//Rung/Text').text = 'MOV(5,PeerInput);'

        self.assertIn('Read-only destination', ' '.join(self.load(mutate=ladder_store)['blockers']))

    def test_declared_consumer_and_whole_delivery_are_required(self):
        def invalid_wiring(controller, tag, info):
            info.set('EventTag', 'PeerInput.0')

        self.assertIn('whole configured Consumed tag', ' '.join(self.load(mutate=invalid_wiring)['blockers']))
        self.assertEqual(self.load()['blockers'], [])
        for changes in ({'tag': 'PeerInput.0'}, {'event_trigger': 1}, {'value': [True]}):
            with self.subTest(changes=changes), self.assertRaises(DeviceIOError):
                self.app.device_io.enqueue(self.delivery('invalid', 1, **changes))
