import json
import unittest
from functools import partial
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from uuid import uuid4
from wsgiref.simple_server import WSGIRequestHandler, make_server

from checks.test_gateway_jobs_lucif import DONE, MESSAGES, Response, Transport, delta
from gateway.runtime import create_runtime
from gateway.session import SessionVerifier
from gateway.lucif import Lucif


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *_):
        pass


def catalog():
    return Response(b'{"data":[{"id":"active"},{"id":"unapproved"}]}', media='application/json')


class RuntimeHttpTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.env = {
            'NEXA_OWNER_SUBJECT': 'owner-account', 'NEXA_SESSION_SECRET': 'fixture-secret-' * 3,
            'LUCIF_API_KEY': 'fixture-key', 'NEXA_APPROVED_MODELS': 'active,missing',
            'NEXA_JOBS_DB': str(Path(folder) / 'jobs.db'),
        }
        self.now = 1000
        self.upstream = Transport()
        self.runtime = self.open_runtime()
        server = make_server('127.0.0.1', 0, self.runtime.application, handler_class=QuietHandler)
        self.port = server.server_port
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        self.owner = self.token()

    def open_runtime(self):
        with patch('gateway.runtime.Lucif', partial(Lucif, connect=self.upstream.connect)), \
             patch('gateway.runtime.SessionVerifier', partial(SessionVerifier, now=lambda: self.now)):
            return create_runtime(self.env)

    def token(self, subject='owner-account', scope='owner'):
        return self.runtime.verifier.issue(subject, [scope], ttl=60)

    def request(self, path, token, payload=None):
        headers = {'Authorization': 'Bearer ' + token} if token else {}
        body = None
        if payload is not None:
            headers['Content-Type'] = 'application/json'
            body = json.dumps(payload).encode()
        client = HTTPConnection('127.0.0.1', self.port, timeout=4)
        try:
            client.request('GET' if body is None else 'POST', path, body, headers)
            with client.getresponse() as reply:
                self.assertEqual('no-store', reply.getheader('Cache-Control'))
                return reply.status, reply.read()
        finally:
            client.close()

    def test_owner_catalog_and_stream(self):
        chat = {'model': 'active', 'messages': MESSAGES, 'stream': True}
        for unauthorized in (None, self.token('other-account'), self.token(scope='chat:read')):
            self.assertEqual(401, self.request('/v1/models', unauthorized)[0])
            self.assertEqual(401, self.request('/v1/chat/completions', unauthorized, chat)[0])
        self.assertEqual([], self.upstream.calls)
        # A single catalog lookup now serves the catalog and immediate chat.
        self.upstream.responses.extend([catalog(), Response(delta('Halo') + DONE)])
        code, body = self.request('/v1/models', self.owner)
        self.assertEqual(200, code)
        self.assertEqual({'data': [{'id': 'active'}], 'nexa_usage_quota': None}, json.loads(body))
        code, body = self.request('/v1/chat/completions', self.owner, chat)
        self.assertEqual(200, code)
        data, end = [line[6:] for line in body.splitlines() if line.startswith(b'data: ')]
        self.assertEqual('Halo', json.loads(data)['choices'][0]['delta']['content'])
        self.assertEqual(b'[DONE]', end)
        self.assertEqual(['GET', 'POST'], [call[1] for call in self.upstream.calls])

    def test_job_survives_reopened_worker_and_renewed_owner_session(self):
        collection = '/v1/chat/jobs'
        job = {'id': str(uuid4()), 'model': 'active', 'messages': MESSAGES}
        item = collection + '/' + job['id']
        self.upstream.responses.extend([catalog(), catalog(), Response(delta('Tersimpan') + DONE)])
        code, body = self.request(collection, self.owner, job)
        self.assertEqual((202, 'queued'), (code, json.loads(body)['status']))
        worker = self.open_runtime()
        self.assertTrue(worker.run_one())
        self.now += 60
        self.assertEqual(401, self.request(item, self.owner)[0])
        self.assertEqual(401, self.request(item, self.token('other-account'))[0])
        renewed = self.token()
        code, body = self.request(item, renewed)
        result = {'id': job['id'], 'status': 'succeeded', 'result': 'Tersimpan', 'error': None}
        self.assertEqual((200, result), (code, json.loads(body)))
        self.assertEqual((202, body), self.request(collection, renewed, job))
        self.assertFalse(worker.run_one())
        self.assertEqual(['GET', 'GET', 'POST'], [call[1] for call in self.upstream.calls])
