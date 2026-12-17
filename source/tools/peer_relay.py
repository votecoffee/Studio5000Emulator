"""Relay one Produced tag's committed IOT snapshots between local LogixLab sessions."""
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

    def request(self, source, receiver, capture):
        identity = (*source, *receiver, self.producer_name.casefold(),
                    self.produced_tag.casefold(), self.consumed_tag.casefold(), capture['sequence'])
        digest = sha256(json.dumps(identity, separators=(',', ':')).encode()).hexdigest()[:48]
        return {
            'request_id': f'iot-{digest}', 'instance_id': receiver[0], 'project_generation': receiver[1],
            'consume': {'tag': self.consumed_tag, 'producer': self.producer_name,
                        'remote_tag': self.produced_tag, 'data_type': capture['data_type'],
                        'value': capture['value'], 'event_trigger': True},
        }


class PeerRelay:
    """One in-flight delivery, with a sequence cursor for each pair of project generations."""

    def __init__(self, source, receiver, route):
        if source.url == receiver.url:
            raise ValueError('Use different URLs for the producer and consumer sessions')
        self.source = source
        self.receiver = receiver
        self.route = route
        self.binding = None
        self.sequence = 0
        self.pending = None
        self.accepted = False
        self.skipped = 0

    def tick(self):
        self.source.refresh()
        self.receiver.refresh()
        identities = generation(self.source.session), generation(self.receiver.session)
        if identities[0][0] == identities[1][0]:
            raise ValueError('Producer and consumer must be different LogixLab instances')
        if identities != self.binding:
            snapshot = self.snapshot(identities[0], refresh=True)
            if snapshot is None:
                return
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
            return {'status': 'ready', 'sequence': self.sequence}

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
        snapshot = self.snapshot(identities[0])
        if snapshot is None:
            return
        capture = self.route.capture(snapshot)
        if capture is None or capture['sequence'] <= self.sequence:
            return
        if capture.get('data_type') not in ('DINT', 'REAL'):
            raise ValueError('Producer snapshot needs a DINT or REAL data_type. Update the producer app.')
        self.pending = self.route.request(*identities, capture)
        self.skipped += capture['sequence'] - self.sequence - 1
        self.sequence = capture['sequence']
        return self.submit()

    def snapshot(self, source, *, refresh=False):
        if refresh:
            self.source.etag = None
        raw = self.source.snapshot()
        if raw is None:
            return None
        snapshot = json.loads(raw)
        if not snapshot.get('loaded') or generation(snapshot) != source:
            # The project may have changed since the session read. Fetch again.
            self.source.etag = None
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
        return dict(status='queued', sequence=self.sequence, request_id=self.pending['request_id'])

    def finish(self, receipt):
        result = dict(receipt, sequence=self.sequence, request_id=self.pending['request_id'])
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
    args = parser.parse_args()
    if not 20 <= args.interval_ms <= 60000:
        parser.error('Poll interval must be 20..60000 ms')
    try:
        relay = PeerRelay(HTTPSource(args.source), HTTPSource(args.receiver),
                          Route(args.producer_name, args.produced_tag, args.consumed_tag))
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
