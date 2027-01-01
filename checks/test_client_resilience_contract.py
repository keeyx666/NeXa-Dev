"""Static contract checks for the Android client resilience layer.

These assert the source invariants that the CI emulator cannot cheaply prove:
the network gate needs both capabilities, reconnects are debounced, submits are
never replayed, and the SSE reader carries a character cursor.
"""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / 'app' / 'src' / 'main' / 'java' / 'com' / 'nexa' / 'dev'
FIXTURE = ROOT / 'app' / 'src' / 'jobFixture' / 'java' / 'com' / 'nexa' / 'dev'
MANIFEST = ROOT / 'app' / 'src' / 'main' / 'AndroidManifest.xml'


def read(root, name):
    return (root / name).read_text(encoding='utf-8')


class NetworkMonitorContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = read(JAVA, 'NetworkMonitor.java')
        cls.manifest = MANIFEST.read_text(encoding='utf-8')

    def test_usability_requires_internet_and_validation(self):
        body = self.source[self.source.index('static boolean usable('):]
        body = body[:body.index('boolean currentUsable')]
        # A single capability check must not be enough to declare a network usable.
        self.assertIn('NET_CAPABILITY_INTERNET', body)
        self.assertIn('NET_CAPABILITY_VALIDATED', body)
        self.assertIn('&&', body)
        self.assertNotIn('||', body)

    def test_callback_driven_without_a_polling_loop(self):
        self.assertIn('registerNetworkCallback', self.source)
        self.assertIn('unregisterNetworkCallback', self.source)
        self.assertNotIn('while (true)', self.source)
        # No wall-clock scheduling: the monitor must not wake the device on its own.
        self.assertNotIn('postDelayed', self.source)

    def test_debounce_and_bounded_backoff_are_present(self):
        self.assertIn('MIN_RECONNECT_INTERVAL_MS', self.source)
        self.assertIn('MAX_RECONNECT_DELAY_MS', self.source)
        self.assertIn('Math.min(delay, MAX_RECONNECT_DELAY_MS)', self.source)
        self.assertIn('canReconnectNow', self.source)

    def test_declares_network_state_permission(self):
        self.assertIn('android.permission.ACCESS_NETWORK_STATE', self.manifest)
        self.assertIn('android.permission.INTERNET', self.manifest)


class ChatResilienceContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.activity = read(JAVA, 'ChatActivity.java')
        cls.flow = read(JAVA, 'ChatJobFlow.java')
        cls.reader = read(JAVA, 'SseReader.java')

    def test_monitor_is_started_and_stopped_with_the_screen(self):
        self.assertIn('network.start()', self.activity)
        self.assertIn('network.stop()', self.activity)
        self.assertIn('this::onConnectivity', self.activity)

    def test_recovery_resumes_tracking_without_resubmitting(self):
        self.assertIn('resumePending', self.activity)
        # A durable job is only polled again; the submit body is not recreated.
        self.assertIn('startJob(pending, null, false)', self.activity)

    def test_only_read_only_polls_are_retried(self):
        self.assertIn('pollWithRetry(fetch, 3)', self.flow)
        self.assertIn('Math.max(1, Math.min(maxAttempts, 5))', self.flow)
        # A submit is never retried: only fetch.send() is wrapped in the retry.
        self.assertNotIn('pollWithRetry(submit', self.flow)

    def test_sse_reader_carries_a_character_cursor(self):
        self.assertIn('int startChars, int[] consumed', self.reader)
        self.assertIn('consumed[0]=chars', self.reader)
        # The budget check still applies after a resumed stream starts.
        self.assertIn('ChatState.MAX_TEXT', self.reader)

    def test_stop_button_still_detaches_the_active_operation(self):
        self.assertIn('stopStream', self.activity)
        self.assertIn('op.detach()', self.activity)


class FixtureCoverageTests(unittest.TestCase):
    def test_network_monitor_has_fixture_instrumentation(self):
        path = FIXTURE / 'NetworkMonitorInstrumentation.java'
        self.assertTrue(path.exists(), 'CI needs a fixture harness for NetworkMonitor')
        source = path.read_text(encoding='utf-8')
        self.assertIn('NetworkMonitor.usable(', source)
        self.assertIn('reconnectDelay(', source)


if __name__ == '__main__':
    unittest.main()
