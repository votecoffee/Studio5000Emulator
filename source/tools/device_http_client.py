"""Loopback client shared by the standalone Device I/O bridges."""
import json
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


MAX_SNAPSHOT = 8_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, url):
        return None


class HTTPSource:
    def __init__(self, url):
        parts = urlsplit(url)
        if (parts.scheme != 'http' or parts.hostname != '127.0.0.1' or not parts.port
                or parts.username or parts.password or parts.path not in ('', '/')
                or parts.query or parts.fragment):
            raise ValueError('Device I/O URL must be http://127.0.0.1:<port>')
        self.url = f'http://127.0.0.1:{parts.port}'
        self.session = {}
        self.etag = None
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def refresh(self):
        with self.request('session') as response:
            value = json.load(response)
        if self.session.get('instance_id') != value['instance_id']:
            self.etag = None
        self.session = value

    def request(self, path, body=None, *, write=False, headers=None):
        token = self.session.get('write_token' if write else 'read_token')
        request = Request(
            self.url + '/api/device-io/' + path,
            json.dumps(body, allow_nan=False).encode() if body is not None else None,
            {'X-Logix-Device-Token': token or '', 'Content-Type': 'application/json', **(headers or {})},
        )
        return self.opener.open(request, timeout=2)

    def snapshot(self):
        try:
            with self.request('snapshot', headers={'If-None-Match': self.etag} if self.etag else {}) as response:
                raw = response.read(MAX_SNAPSHOT + 1)
                if len(raw) > MAX_SNAPSHOT:
                    raise ValueError('Snapshot exceeds bridge byte limit')
                self.etag = response.headers.get('ETag')
                return raw
        except HTTPError as error:
            if error.code == 304:
                return None
            raise

    def enqueue(self, body):
        with self.request('write', body, write=True) as response:
            return json.load(response)

    def receipt(self, request_id):
        with self.request('requests/' + request_id) as response:
            return json.load(response)
