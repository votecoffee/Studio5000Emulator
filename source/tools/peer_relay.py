"""Relay one Produced tag between local LogixLab sessions."""
import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
import re
import sys
import time
from urllib.error import HTTPError

if __package__:
    from .device_http_client import HTTPSource
else:
    from device_http_client import HTTPSource


TAG_NAME = re.compile(r'[A-Za-z_][A-Za-z_0-9]{0,39}')


def generation(session):
    return session['instance_id'], session['project_generation']


@dataclass(frozen=True)
class Route:
    producer_name: str
    produced_tag: str
    consumed_tag: str

    def __post_init__(self):
        for name in (self.producer_name, self.produced_tag, self.consumed_tag):
            if not TAG_NAME.fullmatch(name):
                raise ValueError('A relay route requires whole Logix names for producer and both tags')

    def capture(self, snapshot):
        return next((row for row in snapshot.get('immediate_outputs', ())
                     if row.get('source') == 'Produced Tag' and row.get('event_trigger') is True
                     and row['tag'].casefold() == self.produced_tag.casefold()), None)

    def produced_value(self, snapshot):
        return self._find(snapshot, 'produced_tags', self.produced_tag)

    def consumed_tag_info(self, snapshot):
        entry = self._find(snapshot, 'consumed_tags', self.consumed_tag)
        if entry is not None and (entry['producer'], entry['remote_tag']) != (
                self.producer_name.casefold(), self.produced_tag.casefold()):
            raise ValueError('Relay producer name or tag does not match the receiver ConsumeInfo')
        return entry

    @staticmethod
    def _find(snapshot, section, tag):
        return next((row for row in snapshot.get(section, ()) if row['tag'].casefold() == tag.casefold()), None)

    def request(self, source, receiver, capture):
        event = capture.get('event_trigger', False)
        position = capture['sequence'] if event else capture['due_us']
        kind = 'iot' if event else 'rpi'
        identity = (*source, *receiver, self.producer_name.casefold(),
                    self.produced_tag.casefold(), self.consumed_tag.casefold(), position)
        digest = sha256(json.dumps(identity, separators=(',', ':')).encode()).hexdigest()[:48]
        return {
            'request_id': f'{kind}-{digest}', 'instance_id': receiver[0], 'project_generation': receiver[1],
            'consume': {'tag': self.consumed_tag, 'producer': self.producer_name,
                        'remote_tag': self.produced_tag, 'data_type': capture['data_type'],
                        'value': capture['value'], 'event_trigger': event},
        }


class PeerRelay:
    """One in-flight delivery, with a sequence cursor for each pair of project generations."""

    def __init__(self, source, receiver, route, *, cyclic=False):
        if source.url == receiver.url:
            raise ValueError('Use different URLs for the producer and consumer sessions')
        self.source = source
        self.receiver = receiver
        self.route = route
        self.cyclic = cyclic
        self.binding = None
        self.sequence = 0
        self.pending = None
        self.pending_position = {}
        self.accepted = False
        self.skipped = 0
        self.period_us = None
        self.next_due_us = None

    def tick(self):
        self.source.refresh()
        self.receiver.refresh()
        identities = generation(self.source.session), generation(self.receiver.session)
        if identities[0][0] == identities[1][0]:
            raise ValueError('Producer and consumer must be different LogixLab instances')
        if identities != self.binding:
            snapshot = self.snapshot(self.source, identities[0], refresh=True)
            if snapshot is None:
                return
            if self.cyclic:
                receiving = self.snapshot(self.receiver, identities[1], refresh=True)
                if receiving is None:
                    return
                tag = self.route.consumed_tag_info(receiving)
                produced = self.route.produced_value(snapshot)
                if tag is None or produced is None:
                    raise ValueError('Cyclic relay requires a declared Produced and Consumed tag in current app builds')
                if tag['data_type'] != produced['data_type']:
                    raise ValueError('Produced and Consumed data types differ')
                self.period_us = tag['rpi_us']
                self.next_due_us = snapshot['simulation_ms'] * 1000 + self.period_us
            latest = self.route.capture(snapshot)
            interrupted = self.pending
            self.binding = identities
            self.sequence = latest['sequence'] if latest else 0
            self.pending = None
            self.accepted = False
            self.skipped = 0
            if interrupted is not None:
                return {'status': 'unknown', 'request_id': interrupted['request_id'],
                        'error': 'A project changed while delivery was pending'}
            ready = {'status': 'ready', 'sequence': self.sequence}
            if self.cyclic:
                ready['rpi_us'] = self.period_us
            return ready

        if self.pending is not None:
            if self.accepted:
                try:
                    receipt = self.receiver.receipt(self.pending['request_id'])
                except HTTPError as error:
                    if error.code != 404:
                        raise
                    return self.finish({'status': 'unknown', 'error': 'Receiver evicted the receipt'})
                if receipt['status'] != 'queued':
                    return self.finish(receipt)
            elif self.receiver.session.get('writes_enabled'):
                return self.submit()
            return

        if not self.receiver.session.get('writes_enabled'):
            return
        snapshot = self.snapshot(self.source, identities[0])
        if snapshot is None:
            return
        capture = self.route.capture(snapshot)
        if capture is not None and capture['sequence'] > self.sequence:
            if capture.get('data_type') not in ('DINT', 'REAL'):
                raise ValueError('Producer snapshot needs a DINT or REAL data_type. Update the producer app.')
            self.skipped += capture['sequence'] - self.sequence - 1
            self.sequence = capture['sequence']
            if self.cyclic and snapshot['simulation_ms'] * 1000 >= self.next_due_us:
                # Revisit this snapshot after the IOT receipt if cyclic data was also due.
                self.source.etag = None
        elif self.cyclic:
            capture = self.cyclic_capture(snapshot)
        else:
            return
        if capture is None:
            return
        if capture.get('skipped'):
            return {'status': 'skipped', 'cyclic_due_us': capture['due_us'],
                    'error': 'Producer value contains unknown cells'}
        self.pending = self.route.request(*identities, capture)
        self.pending_position = ({'sequence': capture['sequence']} if capture.get('event_trigger')
                                 else {'cyclic_due_us': capture['due_us']})
        return self.submit()

    def cyclic_capture(self, snapshot):
        if snapshot.get('fault') or snapshot.get('blocked'):
            return None
        now_us = snapshot['simulation_ms'] * 1000
        if now_us < self.next_due_us:
            return None
        value = self.route.produced_value(snapshot)
        if value is None:
            return None
        data = value['value']
        cells = data if isinstance(data, list) else (data,)
        due_us = self.next_due_us + (now_us - self.next_due_us) // self.period_us * self.period_us
        self.next_due_us = due_us + self.period_us
        if any(cell is None for cell in cells):
            return {'skipped': True, 'due_us': due_us}  # No known image at this deadline.
        return dict(value, due_us=due_us)

    @staticmethod
    def snapshot(client, identity, *, refresh=False):
        if refresh:
            client.etag = None
        raw = client.snapshot()
        if raw is None:
            return None
        snapshot = json.loads(raw)
        if not snapshot.get('loaded') or generation(snapshot) != identity:
            # The project may have changed since the session read. Fetch again.
            client.etag = None
            return None
        return snapshot

    def submit(self):
        try:
            receipt = self.receiver.enqueue(self.pending)
        except HTTPError as error:
            if error.code in (400, 409, 413):
                return self.finish({'status': 'rejected', 'error': f'Receiver returned HTTP {error.code}'})
            if error.code in (403, 429):
                return  # Refresh write permission or wait for the receiver to make room.
            self.accepted = True  # Look for a receipt before taking any further action.
            raise
        except OSError:
            self.accepted = True
            raise
        if receipt['status'] != 'queued':
            return self.finish(receipt)
        self.accepted = True
        return dict(status='queued', request_id=self.pending['request_id'], **self.pending_position)

    def finish(self, receipt):
        result = dict(receipt, request_id=self.pending['request_id'], **self.pending_position)
        self.pending = None
        self.accepted = False
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, help='Producer LogixLab loopback URL')
    parser.add_argument('--receiver', required=True, help='Consumer LogixLab loopback URL')
    parser.add_argument('--producer-name', required=True, help='Producer name in the receiving ConsumeInfo')
    parser.add_argument('--produced-tag', required=True)
    parser.add_argument('--consumed-tag', required=True)
    parser.add_argument('--interval-ms', type=int, default=100)
    parser.add_argument('--cyclic', action='store_true', help='Also deliver data-only updates at the receiver tag RPI')
    args = parser.parse_args()
    if not 20 <= args.interval_ms <= 60000:
        parser.error('Poll interval must be 20..60000 ms')
    try:
        relay = PeerRelay(HTTPSource(args.source), HTTPSource(args.receiver),
                          Route(args.producer_name, args.produced_tag, args.consumed_tag), cyclic=args.cyclic)
    except ValueError as error:
        parser.error(str(error))
    last_error = None
    try:
        while True:
            try:
                result = relay.tick()
            except OSError as error:
                message = str(error)
                if message != last_error:
                    print(message, file=sys.stderr, flush=True)
                    last_error = message
            except ValueError as error:
                parser.exit(1, f'{error}\n')
            else:
                last_error = None
                if result is not None:
                    print(json.dumps(dict(result, skipped_sequences=relay.skipped)), flush=True)
            time.sleep(args.interval_ms / 1000)
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
