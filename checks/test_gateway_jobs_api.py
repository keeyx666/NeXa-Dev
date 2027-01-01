from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from uuid import uuid4
from wsgiref.simple_server import WSGIRequestHandler, make_server

from gateway.chat_jobs_api import make_app
from gateway.jobs import Jobs


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *_):
        pass


class HttpJobsTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'jobs.db'
        self.tokens = {'fixture-a': 'account-a', 'fixture-a-new': 'account-a', 'fixture-b': 'account-b'}
        self.allows = lambda subject, model: subject == 'account-a' and model == 'fixture'
        app = make_app(Jobs(self.path), authenticate=self.tokens.get, allows=self.allows)
        self.server = make_server('127.0.0.1', 0, app, handler_class=QuietHandler)
        self.addCleanup(self.server.server_close)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
        self.thread.start()
        self.addCleanup(self.thread.join, 3)
        self.addCleanup(self.server.shutdown)
        self.path_prefix = '/v1/chat/jobs'
        self.id = str(uuid4())
        self.item_path = self.path_prefix + '/' + self.id
        self.submission = {'id': self.id, 'model': 'fixture', 'messages': [{'role': 'user', 'content': 'Uji balasan'}]}

    def request(self, method, path, *, token='fixture-a', body=None, raw=None, media='application/json', declared_length=None):
        headers = {'Content-Type': media}
        if declared_length is not None:
            headers['Content-Length'] = str(declared_length)
        if token is not None:
            headers['Authorization'] = 'Bearer ' + token
        if body is not None:
            raw = json.dumps(body).encode('utf-8')
        with closing(HTTPConnection('127.0.0.1', self.server.server_port, timeout=4)) as client:
            client.request(method, path, body=raw, headers=headers)
            with client.getresponse() as response:
                self.assertEqual('no-store', response.getheader('Cache-Control'))
                return response.status, json.loads(response.read())

    def test_result_from_a_new_session_without_resubmission(self):
        self.assertEqual((202, {'id': self.id, 'status': 'queued', 'result': None, 'error': None}),
                         self.request('POST', self.path_prefix, body=self.submission))
        # The posting connection is closed. Only the separate worker reads the scheduled job.
        calls = []

        def generate(model, messages):
            calls.append((model, messages))
            return 'Jawaban tersimpan'

        worker = Jobs(self.path)
        self.assertTrue(worker.run_one(generate, allows=self.allows))
        del self.tokens['fixture-a']
        self.assertEqual(401, self.request('GET', self.item_path)[0])
        status, result = self.request('GET', self.item_path, token='fixture-a-new')
        self.assertEqual(200, status)
        self.assertEqual(('succeeded', 'Jawaban tersimpan'), (result['status'], result['result']))
        self.assertEqual(result, self.request('POST', self.path_prefix, token='fixture-a-new', body=self.submission)[1])
        self.assertFalse(worker.run_one(generate, allows=self.allows))
        self.assertEqual([('fixture', self.submission['messages'])], calls)

    def test_ownership_and_cancel(self):
        self.assertEqual(401, self.request('POST', self.path_prefix, token=None, body=self.submission)[0])
        self.assertEqual(403, self.request('POST', self.path_prefix, token='fixture-b', body=self.submission)[0])
        self.assertEqual(202, self.request('POST', self.path_prefix, body=self.submission)[0])
        self.assertEqual((404, {'error': 'not_found'}), self.request('GET', self.item_path, token='fixture-b'))
        self.assertEqual(404, self.request('POST', self.item_path + '/cancel', token='fixture-b')[0])
        self.assertEqual('queued', self.request('GET', self.item_path)[1]['status'])
        self.assertEqual('cancelled', self.request('POST', self.item_path + '/cancel')[1]['status'])
        self.assertEqual('cancelled', self.request('POST', self.item_path + '/cancel')[1]['status'])
        self.assertFalse(Jobs(self.path).run_one(lambda *_: self.fail('cancelled job must not execute'), allows=self.allows))

    def test_invalid_payloads_are_not_dispatched(self):
        for raw in (b'{', b'\xff'):
            with self.subTest(size=len(raw)):
                self.assertEqual(400, self.request('POST', self.path_prefix, raw=raw)[0])
        # The server rejects an oversized declared length before reading the
        # body. Do not send 256 KiB to an already-closing HTTP socket.
        self.assertEqual(413, self.request('POST', self.path_prefix, raw=b'',
                                           declared_length=256 * 1024 + 1)[0])
        self.assertEqual(415, self.request('POST', self.path_prefix, body=self.submission, media='text/plain')[0])
        self.assertEqual(400, self.request('POST', self.path_prefix, body={**self.submission, 'subject': 'account-b'})[0])
        self.assertEqual(405, self.request('GET', self.path_prefix)[0])
        self.assertEqual(404, self.request('GET', self.item_path)[0])
        self.assertEqual(202, self.request('POST', self.path_prefix, body=self.submission)[0])
        changed = {**self.submission, 'messages': [{'role': 'user', 'content': 'berbeda'}]}
        self.assertEqual(409, self.request('POST', self.path_prefix, body=changed)[0])


if __name__ == '__main__':
    unittest.main()
