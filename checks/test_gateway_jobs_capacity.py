from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from gateway.jobs import Conflict, Jobs, QueueFull
from gateway.runtime import create_runtime


MODEL = 'fixture'
SUBJECT = 'ci-owner'
COLLECTION = '/v1/chat/jobs'
MESSAGES = [{'role': 'user', 'content': 'fixture prompt'}]


class CapacityTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / 'jobs.db'

    def test_concurrent_submissions_do_not_exceed_capacity(self):
        store = Jobs(self.path, max_active=3)
        ids = [str(uuid4()) for _ in range(8)]
        ready = Barrier(len(ids), timeout=8)

        def submit(job_id):
            ready.wait()
            try:
                store.create(SUBJECT, job_id, MODEL, MESSAGES, allows=lambda *_: True)
            except QueueFull:
                return False
            return True

        with ThreadPoolExecutor(max_workers=len(ids)) as pool:
            results = list(pool.map(submit, ids, timeout=15))
        self.assertEqual(3, sum(results))
        accepted = [job_id for job_id, admitted in zip(ids, results) if admitted]
        for job_id, admitted in zip(ids, results):
            self.assertEqual(admitted, store.get(SUBJECT, job_id) is not None)
        row = store.create(SUBJECT, accepted[0], MODEL, MESSAGES,
                           allows=lambda *_: self.fail('An exact replay must not request catalog access'))
        self.assertEqual('queued', row['status'])
        with self.assertRaises(Conflict):
            store.create(SUBJECT, accepted[0], 'different', MESSAGES, allows=lambda *_: True)

    def test_running_jobs_count_and_releasing_a_slot_allows_new_work(self):
        store = Jobs(self.path, max_active=1)
        first, second = str(uuid4()), str(uuid4())
        started, release = Event(), Event()
        store.create(SUBJECT, first, MODEL, MESSAGES, allows=lambda *_: True)
        worker = Jobs(self.path)

        def generate(*_):
            started.set()
            if not release.wait(10):
                raise TimeoutError
            return 'fixture reply'

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(worker.run_one, generate, allows=lambda *_: True)
            try:
                self.assertTrue(started.wait(5))
                self.assertEqual('running', store.get(SUBJECT, first)['status'])
                with self.assertRaises(QueueFull):
                    store.create(SUBJECT, second, MODEL, MESSAGES, allows=lambda *_: True)
                self.assertIsNone(store.get(SUBJECT, second))
            finally:
                release.set()
            self.assertTrue(future.result(timeout=5))
        self.assertEqual('succeeded', store.get(SUBJECT, first)['status'])
        self.assertEqual('queued', store.create(SUBJECT, second, MODEL, MESSAGES,
                                                allows=lambda *_: True)['status'])

    def test_runtime_http_admission_and_configuration(self):
        env = {'NEXA_OWNER_SUBJECT': SUBJECT, 'NEXA_SESSION_SECRET': 'synthetic-fixture-' * 3,
               'XEMARUX_API_KEY': 'fixture-only', 'NEXA_APPROVED_MODELS': MODEL,
               'NEXA_JOBS_DB': str(self.path)}
        provider = Mock(active_models=lambda: [MODEL])
        with patch('gateway.runtime.Xemarux', return_value=provider):
            self.assertEqual(64, create_runtime(env).jobs.max_active)
            for invalid in ('', '0', '10001', ' 2', '-1', 'yes'):
                with self.subTest(value=invalid), self.assertRaisesRegex(RuntimeError, 'NEXA_MAX_ACTIVE_JOBS'):
                    create_runtime({**env, 'NEXA_MAX_ACTIVE_JOBS': invalid})
            runtime = create_runtime({**env, 'NEXA_MAX_ACTIVE_JOBS': '1'})
        token = runtime.verifier.issue(SUBJECT, ['owner'])

        def request(method, path, value=None, bearer=token):
            raw = json.dumps(value).encode() if value is not None else b''
            env = {'REQUEST_METHOD': method, 'PATH_INFO': path, 'wsgi.input': BytesIO(raw),
                   'CONTENT_TYPE': 'application/json', 'CONTENT_LENGTH': str(len(raw)),
                   'HTTP_AUTHORIZATION': 'Bearer ' + bearer}
            head = []
            body = b''.join(runtime.application(env, lambda status, headers: head.extend((status, dict(headers)))))
            self.assertEqual('no-store', head[1]['Cache-Control'])
            return int(head[0].split()[0]), head[1], json.loads(body)

        first = {'id': str(uuid4()), 'model': MODEL, 'messages': MESSAGES}
        second = {**first, 'id': str(uuid4())}
        self.assertEqual(401, request('POST', COLLECTION, first, bearer='invalid')[0])
        self.assertEqual(202, request('POST', COLLECTION, first)[0])
        status, headers, payload = request('POST', COLLECTION, second)
        self.assertEqual((429, '3', {'error': 'queue_full'}), (status, headers.get('Retry-After'), payload))
        self.assertEqual(404, request('GET', COLLECTION + '/' + second['id'])[0])
        self.assertEqual(202, request('POST', COLLECTION, first)[0])
        self.assertEqual('cancelled', request('POST', COLLECTION + '/' + first['id'] + '/cancel')[2]['status'])
        self.assertEqual(202, request('POST', COLLECTION, second)[0])
        provider.generate.assert_not_called()
        provider.stream.assert_not_called()
