"""Only for an ephemeral Android emulator. No live auth, provider or network egress."""
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread
import time
from wsgiref.simple_server import WSGIRequestHandler, make_server

from gateway.chat_jobs_api import make_app
from gateway.jobs import Jobs

PORT = 18765
COLLECTION = '/v1/chat/jobs'
OWNER = 'fixtureowner'
OTHER = 'fixtureother'
EXPIRED = 'fixtureexpired'
MODEL = 'fixture'
SUBJECT = 'ci-owner'


def allows(subject, model):
    return subject == SUBJECT and model == MODEL


def eventually(read, deadline_seconds=12):
    deadline = time.monotonic() + deadline_seconds
    while time.monotonic() < deadline:
        value = read()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError('Fixture did not observe the expected event before its deadline')


class QuietHandler(WSGIRequestHandler):
    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def log_message(self, *args):
        pass


class Fixture:
    def __init__(self, path, pool):
        self.path = path
        self.pool = pool
        self.jobs = Jobs(path)
        self.app = make_app(self.jobs, authenticate={OWNER: SUBJECT, OTHER: 'ci-other'}.get, allows=allows)
        self.lock = Lock()
        self.requests = []
        self.ids = []
        self.drop_next_ack = Event()
        self.release = Event()
        self.started = Event()
        self.calls = []

    def __call__(self, environ, start_response):
        method, path = environ['REQUEST_METHOD'], environ['PATH_INFO']
        status = None

        def capture(response, headers, exc_info=None):
            nonlocal status
            status = int(response.split(maxsplit=1)[0])
            return start_response(response, headers, exc_info)

        body = self.app(environ, capture)
        with self.lock:
            self.requests.append((method, path, status))
            if (method, path, status) == ('POST', COLLECTION, 202):
                self.ids.append(json.loads(b''.join(body))['id'])
                if self.drop_next_ack.is_set():
                    self.drop_next_ack.clear()
                    # Persisted job, but the HTTP client gets EOF before the JSON ACK.
                    return []
        return body

    def audit(self):
        with self.lock:
            return self.requests.copy()

    def job_id(self, ordinal):
        def read():
            with self.lock:
                return self.ids[ordinal - 1] if len(self.ids) >= ordinal else None
        return eventually(read)

    def row(self, job_id):
        return self.jobs.get(SUBJECT, job_id)

    def work(self, job_id, prompt):
        self.release.clear()
        self.started.clear()
        self.calls.clear()
        result = f'Hasil asli fixture: {prompt} [{job_id}]'

        def generate(model, messages):
            self.calls.append((model, messages))
            self.started.set()
            if not self.release.wait(180):
                raise TimeoutError('Fixture was not released')
            return result

        # Use a separate connection owner, as the real standalone worker does.
        future = self.pool.submit(Jobs(self.path).run_one, generate, allows=allows, lease_seconds=240)
        assert self.started.wait(12), ('job not claimed', self.row(job_id))
        assert self.row(job_id)['status'] == 'running', self.row(job_id)
        assert self.calls == [(MODEL, [{'role': 'user', 'content': prompt}])], self.calls
        return future, result

    def assert_creates(self, count):
        creates = [status for method, path, status in self.audit() if (method, path) == ('POST', COLLECTION)]
        assert creates == [202] * count, (creates, self.audit())


@contextmanager
def serve():
    with TemporaryDirectory(prefix='nexa-job-fixture-') as directory, ThreadPoolExecutor(max_workers=1) as pool:
        fixture = Fixture(Path(directory) / 'jobs.db', pool)
        with make_server('127.0.0.1', PORT, fixture, handler_class=QuietHandler) as server:
            listener = Thread(target=server.serve_forever, daemon=True)
            listener.start()
            try:
                yield fixture
            finally:
                fixture.release.set()
                server.shutdown()
                listener.join(5)
