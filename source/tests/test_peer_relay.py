"""Relay sequencing, project replacement, and idempotent receiver acknowledgements."""
import json
from urllib.error import HTTPError
import unittest

from tools.peer_relay import PeerRelay, Route


class Endpoint:
    def __init__(self, port):
        self.url = f'http://127.0.0.1:{port}'
        self.session = {'instance_id': f'instance-{port}', 'project_generation': 1,
                        'writes_enabled': True}
        self.etag = None
        self.captures = []
        self.simulation_ms = 0
        self.produced_tags = []
        self.consumed_tags = []
        self.calls = []
        self.receipts = {}
        self.lose_response = False

    def refresh(self):
        pass

    def snapshot(self):
        result = json.dumps(dict(self.session, loaded=True, immediate_outputs=self.captures,
                                 simulation_ms=self.simulation_ms, produced_tags=self.produced_tags,
                                 consumed_tags=self.consumed_tags))
        if self.etag == result:
            return None
        self.etag = result
        return result

    def enqueue(self, body):
        self.calls.append(body)
        request_id = body['request_id']
        result = self.receipts.setdefault(request_id, {'status': 'queued'})
        if self.lose_response:
            self.lose_response = False
            raise OSError('Receiver accepted delivery but response was lost')
        return result

    def receipt(self, request_id):
        if request_id not in self.receipts:
            raise HTTPError(self.url, 404, 'Missing receipt', {}, None)
        return self.receipts[request_id]

    def produce(self, number, value=7, dtype='DINT'):
        self.captures = [dict(tag='PeerValue', source='Produced Tag', sequence=number,
                              event_trigger=True, data_type=dtype, value=value)]

    def apply_last_delivery(self):
        self.receipts[self.calls[-1]['request_id']] = {'status': 'applied'}


class PeerRelayTests(unittest.TestCase):
    def setUp(self):
        self.producer = Endpoint(8786)
        self.consumer = Endpoint(8787)
        self.relay = PeerRelay(self.producer, self.consumer, Route('PeerPLC', 'PeerValue', 'PeerInput'))

    def cyclic_relay(self, *, rpi_us=7500):
        self.producer.produced_tags = [dict(tag='PeerValue', data_type='DINT', value=7)]
        self.consumer.consumed_tags = [dict(tag='PeerInput', data_type='DINT', producer='peerplc',
                                            remote_tag='peervalue', rpi_us=rpi_us)]
        self.relay = PeerRelay(self.producer, self.consumer, Route('PeerPLC', 'PeerValue', 'PeerInput'),
                               cyclic=True)

    def test_cyclic_updates_follow_producer_time_and_keep_fractional_rpi_phase(self):
        self.cyclic_relay()
        self.assertEqual(self.relay.tick()['rpi_us'], 7500)
        self.producer.simulation_ms = 7
        self.assertIsNone(self.relay.tick())
        self.producer.simulation_ms = 8
        self.assertEqual(self.relay.tick()['cyclic_due_us'], 7500)
        self.assertEqual(self.consumer.calls[-1]['consume']['value'], 7)
        self.assertFalse(self.consumer.calls[-1]['consume']['event_trigger'])
        self.consumer.apply_last_delivery()
        self.assertEqual(self.relay.tick()['status'], 'applied')
        self.producer.simulation_ms = 14
        self.assertIsNone(self.relay.tick())
        self.producer.simulation_ms = 15
        self.assertEqual(self.relay.tick()['cyclic_due_us'], 15000)
        self.assertNotEqual(self.consumer.calls[0]['request_id'], self.consumer.calls[1]['request_id'])

    def test_iot_precedes_due_cyclic_data_and_late_deadlines_coalesce(self):
        self.cyclic_relay(rpi_us=10000)
        self.relay.tick()
        self.producer.produce(1, value=17)
        self.producer.produced_tags[0]['value'] = 29
        self.producer.simulation_ms = 31
        self.assertEqual(self.relay.tick()['sequence'], 1)
        self.assertTrue(self.consumer.calls[-1]['consume']['event_trigger'])
        self.assertEqual(self.consumer.calls[-1]['consume']['value'], 17)
        self.consumer.apply_last_delivery()
        self.relay.tick()
        # There may be a newer committed image when the previous send is acknowledged.
        self.assertEqual(self.relay.tick()['cyclic_due_us'], 30000)
        self.assertFalse(self.consumer.calls[-1]['consume']['event_trigger'])
        self.assertEqual(self.consumer.calls[-1]['consume']['value'], 29)

    def test_unknown_cyclic_image_leaves_the_receiver_untouched(self):
        self.cyclic_relay(rpi_us=10000)
        self.relay.tick()
        self.producer.produced_tags[0]['value'] = None
        self.producer.simulation_ms = 10
        self.assertEqual(self.relay.tick()['status'], 'skipped')
        self.assertEqual(self.consumer.calls, [])
        self.producer.produced_tags[0]['value'] = 5
        self.producer.simulation_ms = 20
        self.assertEqual(self.relay.tick()['cyclic_due_us'], 20000)
        self.assertEqual(self.consumer.calls[-1]['consume']['value'], 5)

    def test_cyclic_route_uses_declared_receiver_binding(self):
        self.cyclic_relay()
        self.consumer.consumed_tags[0]['producer'] = 'otherplc'
        with self.assertRaisesRegex(ValueError, 'receiver ConsumeInfo'):
            self.relay.tick()

    def test_starts_at_current_sequence_then_forwards_each_new_capture_once(self):
        self.producer.produce(4)
        self.assertEqual(self.relay.tick(), {'status': 'ready', 'sequence': 4})
        self.assertIsNone(self.relay.tick())
        self.assertEqual(self.consumer.calls, [])
        ids = []
        for sequence in (5, 6):
            self.producer.produce(sequence)
            receipt = self.relay.tick()
            self.assertEqual((receipt['status'], receipt['sequence']), ('queued', sequence))
            self.assertEqual(self.consumer.calls[-1]['consume'], {
                'tag': 'PeerInput', 'producer': 'PeerPLC', 'remote_tag': 'PeerValue',
                'data_type': 'DINT', 'value': 7, 'event_trigger': True,
            })
            ids.append(receipt['request_id'])
            self.assertIsNone(self.relay.tick())
            self.consumer.apply_last_delivery()
            self.assertEqual(self.relay.tick()['status'], 'applied')
            self.assertIsNone(self.relay.tick())
        self.assertEqual(len(set(ids)), 2)
        self.assertEqual(len(self.consumer.calls), 2)

    def test_only_one_pending_and_gaps_count_coalesced_source_sequences(self):
        self.relay.tick()
        self.producer.produce(1, [1.5, 2.5], 'REAL')
        self.relay.tick()
        self.producer.produce(4, [4.5, 5.5], 'REAL')
        self.relay.tick()
        self.assertEqual(len(self.consumer.calls), 1)
        self.consumer.apply_last_delivery()
        self.relay.tick()
        self.relay.tick()
        self.assertEqual(self.consumer.calls[-1]['consume']['value'], [4.5, 5.5])
        self.assertEqual(self.relay.skipped, 2)

    def test_lost_write_response_uses_receipt_without_resending_event(self):
        self.relay.tick()
        self.producer.produce(1)
        self.consumer.lose_response = True
        with self.assertRaises(OSError):
            self.relay.tick()
        self.assertIsNone(self.relay.tick())
        self.consumer.apply_last_delivery()
        self.assertEqual(self.relay.tick()['status'], 'applied')
        self.assertEqual(len(self.consumer.calls), 1)

    def test_evicted_or_missing_receipt_is_reported_without_replay(self):
        self.relay.tick()
        self.producer.produce(1)
        queued = self.relay.tick()
        self.consumer.receipts.clear()
        unknown = self.relay.tick()
        self.assertEqual((unknown['status'], unknown['request_id']), ('unknown', queued['request_id']))
        self.assertIsNone(self.relay.tick())
        self.assertEqual(len(self.consumer.calls), 1)

    def test_project_replacement_rebaselines_and_reports_inflight_uncertainty(self):
        self.relay.tick()
        self.producer.produce(1)
        queued = self.relay.tick()
        self.consumer.session['project_generation'] += 1
        report = self.relay.tick()
        self.assertEqual((report['status'], report['request_id']), ('unknown', queued['request_id']))
        self.assertIsNone(self.relay.tick())
        self.producer.produce(2)
        self.assertEqual(self.relay.tick()['sequence'], 2)
        self.assertEqual(self.consumer.calls[-1]['project_generation'], 2)

    def test_read_only_receiver_never_queues_a_delivery(self):
        self.consumer.session['writes_enabled'] = False
        self.relay.tick()
        self.producer.produce(2)
        self.assertIsNone(self.relay.tick())
        self.assertEqual(self.consumer.calls, [])
        self.consumer.session['writes_enabled'] = True
        self.assertEqual(self.relay.tick()['sequence'], 2)

    def test_cannot_relay_to_same_instance(self):
        self.consumer.session['instance_id'] = self.producer.session['instance_id']
        with self.assertRaisesRegex(ValueError, 'different LogixLab instances'):
            self.relay.tick()
