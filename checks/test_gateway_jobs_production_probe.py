import unittest
from scripts.gateway_probe import probe


class ProductionProbeTests(unittest.TestCase):
    def fetch(self, path, token):
        if path in ('/healthz', '/readyz'):
            return 200, {'status': 'ok'}
        return (200, {'data': [{'id': 'fixture'}]}) if token == 'fixture-owner' else (401, {'error': 'authentication_required'})

    def test_default_readonly_checks_do_not_imply_inference_or_owner_verified(self):
        result = probe(self.fetch)
        self.assertTrue(result['ok'])
        self.assertFalse(result['owner_catalog_checked'])
        self.assertFalse(result['live_inference_checked'])

    def test_optional_owner_catalog_is_read_only(self):
        result = probe(self.fetch, owner_token='fixture-owner')
        self.assertTrue(result['ok'])
        self.assertTrue(result['owner_catalog_checked'])
        self.assertNotIn('fixture-owner', str(result))
        self.assertFalse(result['live_inference_checked'])

    def test_redirects_auth_bypass_or_network_failure_never_pass(self):
        for fetch in (lambda *_: (301, {'status': 'ok'}), lambda *_: (200, {'status': 'ok'}),
                      lambda *_: (_ for _ in ()).throw(OSError('private diagnostic'))):
            result = probe(fetch)
            self.assertFalse(result['ok'])
            self.assertNotIn('private diagnostic', str(result))
