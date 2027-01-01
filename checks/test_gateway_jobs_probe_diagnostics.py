import socket
import ssl
import unittest
from scripts.gateway_probe import category, probe


class ProbeDiagnosticsTests(unittest.TestCase):
    def test_failure_categories_do_not_disclose_diagnostics(self):
        for error, expected in ((socket.gaierror('private'), 'dns_resolution_failed'),
                                 (ssl.SSLCertVerificationError('private'), 'tls_certificate_failed'),
                                 (ssl.SSLError('private'), 'tls_handshake_failed'),
                                 (TimeoutError('private'), 'connection_timed_out'),
                                 (ValueError('private'), 'invalid_response_envelope'),
                                 (OSError('private'), 'http_connection_failed')):
            with self.subTest(expected=expected):
                self.assertEqual(expected, category(error))
                def failed(*_):
                    raise error
                result = probe(failed)
                self.assertFalse(result['ok'])
                self.assertEqual({expected}, {check['error'] for check in result['checks']})
                self.assertNotIn('private', str(result))
