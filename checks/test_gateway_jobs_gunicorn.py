from http.client import HTTPConnection
import os
from pathlib import Path
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
import time
import unittest


@unittest.skipUnless(shutil.which('gunicorn'), 'Dedicated deployment CI installs pinned Gunicorn')
class GunicornEntrypointTests(unittest.TestCase):
    def test_managed_wsgi_entrypoint_uses_real_auth_and_private_persistent_db(self):
        with TemporaryDirectory() as folder:
            with socket.socket() as reservation:
                reservation.bind(('127.0.0.1', 0))
                port = reservation.getsockname()[1]
            env = {**os.environ, 'NEXA_OWNER_SUBJECT': 'fixture-owner',
                   'NEXA_SESSION_SECRET': 'fixture-local-session-' * 3,
                   'NEXA_APPROVED_MODELS': 'fixture-model', 'XEMARUX_API_KEY': 'fixture-unused',
                   'NEXA_JOBS_DB': str(Path(folder) / 'jobs.db'), 'NEXA_OWNER_POLICY': '0', 'NEXA_PUBLIC_API': '0'}
            process = subprocess.Popen(['gunicorn', '--config', 'deploy/gunicorn.conf.py',
                        '--bind', f'127.0.0.1:{port}', 'gateway.runtime:create_application()'],
                        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + 12
                while True:
                    try:
                        connection = HTTPConnection('127.0.0.1', port, timeout=2)
                        connection.request('GET', '/healthz')
                        response = connection.getresponse()
                        self.assertEqual((200, b'{"status":"ok"}'), (response.status, response.read()))
                        connection.close()
                        break
                    except (OSError, ConnectionError):
                        self.assertIsNone(process.poll(), 'WSGI server exited before accepting requests')
                        if time.monotonic() >= deadline:
                            self.fail('WSGI startup deadline exceeded')
                        time.sleep(0.1)
                for route, expected in (('/readyz', 200), ('/v1/models', 401),
                                        ('/v1/chat/jobs', 401), ('/v1/public/models', 404)):
                    connection = HTTPConnection('127.0.0.1', port, timeout=2)
                    try:
                        connection.request('GET', route)
                        response = connection.getresponse()
                        self.assertEqual(expected, response.status, route)
                        self.assertEqual('no-store', response.getheader('Cache-Control'))
                        response.read()
                    finally:
                        connection.close()
                self.assertTrue(Path(env['NEXA_JOBS_DB']).is_file())
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=3)
