import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from gateway.runtime import create_runtime


class RuntimeProviderTests(unittest.TestCase):
    def test_optional_local_provider_requires_pair_and_is_owner_only(self):
        base = {
            'NEXA_OWNER_SUBJECT': 'owner-1', 'NEXA_SESSION_SECRET': 's' * 32,
            'LUCIF_API_KEY': 'provider-key', 'NEXA_APPROVED_MODELS': 'remote-a',
        }
        with tempfile.TemporaryDirectory() as folder:
            base['NEXA_JOBS_DB'] = str(Path(folder) / 'jobs.sqlite3')
            with self.assertRaises(RuntimeError): create_runtime({**base, 'NEXA_LOCAL_PROVIDER_URL': 'http://127.0.0.1:8790'})
            runtime = create_runtime({**base, 'NEXA_LOCAL_PROVIDER_URL': 'http://127.0.0.1:8790', 'NEXA_LOCAL_MODELS': 'qwen2.5-coder-14b-instruct'})
            self.assertIsNotNone(runtime.provider._local)
            runtime.provider._local.active_models = Mock(return_value={'qwen2.5-coder-14b-instruct'})
            runtime.provider._remote.active_models = Mock(return_value={'remote-a'})
            self.assertEqual({'remote-a', 'local/qwen2.5-coder-14b-instruct'}, set(runtime.gateway.catalog()))
            self.assertEqual({'remote-a'}, set(runtime._public_models()))
            self.assertFalse(runtime._public_allows('public-1', 'local/qwen2.5-coder-14b-instruct'))

    def test_invalid_local_model_id_fails_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            base = {'NEXA_OWNER_SUBJECT': 'owner-1', 'NEXA_SESSION_SECRET': 's' * 32,
                    'LUCIF_API_KEY': 'provider-key', 'NEXA_APPROVED_MODELS': 'remote-a',
                    'NEXA_JOBS_DB': str(Path(folder) / 'jobs.sqlite3'),
                    'NEXA_LOCAL_PROVIDER_URL': 'http://127.0.0.1:8790'}
            with self.assertRaises(RuntimeError): create_runtime({**base, 'NEXA_LOCAL_MODELS': 'bad model'})
