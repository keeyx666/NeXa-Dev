"""The offline assistant is never a network model."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock
from gateway.provider_router import OwnerModels
from gateway.runtime import create_runtime
from gateway.jobs import ProviderUnavailable


class AstraBoundary(TestCase):
    def test_no_legacy_router_or_remote_alias(self):
        with TemporaryDirectory() as d:
            env = {'NEXA_OWNER_SUBJECT':'owner','NEXA_SESSION_SECRET':'fixture-'*5,
                   'NEXA_JOBS_DB':str(Path(d)/'test.db'),'LUCIF_API_KEY':'fixture', 'NEXA_APPROVED_MODELS':'lucif'}
            for config in [{'NEXA_ASTRA_ROUTER_URL':'http://127.0.0.1:8790'},
                           {'NEXA_APPROVED_MODELS':'astra/test'}, {'NEXA_APPROVED_MODELS':'ASTRA'}]:
                with self.assertRaises(RuntimeError):
                    create_runtime(dict(env, **config))

    def test_no_provider_touch_even_with_explicit_fallback(self):
        remote, local, backup = Mock(), Mock(), Mock()
        models = OwnerModels(remote,local,fallback=[(backup,'')])
        for name in ('astra', 'ASTRA/test', 'astra/qwen3'):
            self.assertFalse(models.active(name))
            with self.assertRaises(ProviderUnavailable): models.stream(name, [])
            with self.assertRaises(ProviderUnavailable): models.generate(name, [])
        for adapter in [remote, local, backup]: self.assertFalse(adapter.mock_calls)
