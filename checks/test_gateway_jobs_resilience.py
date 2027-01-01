"""Provider failover, breaker and backoff behaviour (no network, no secrets)."""
import unittest
from unittest.mock import Mock, patch

from gateway.jobs import ProviderUnavailable
from gateway.provider_router import LOCAL_PREFIX, OwnerModels
from gateway.resilience import CircuitBreaker, ProviderHealth, backoff_delay

MESSAGES = [{'role': 'user', 'content': 'fixture'}]


def adapter(models, *, answer='ok', fail=False):
    mock = Mock()
    mock.active_models.return_value = set(models)
    if fail:
        mock.generate.side_effect = ProviderUnavailable('upstream down')
        mock.stream.side_effect = ProviderUnavailable('upstream down')
    else:
        mock.generate.return_value = answer
    return mock


class BackoffTests(unittest.TestCase):
    def test_backoff_is_bounded_and_positive(self):
        for attempt in range(1, 40):
            for value in (0.0, 0.5, 1.0):
                delay = backoff_delay(attempt, base=0.5, cap=8.0, jitter=0.2,
                                      rng=lambda v=value: v)
                self.assertGreaterEqual(delay, 0.0)
                self.assertLessEqual(delay, 8.0)
        with self.assertRaises(ValueError):
            backoff_delay(0)
        with self.assertRaises(ValueError):
            backoff_delay(1, base=0)
        with self.assertRaises(ValueError):
            backoff_delay(1, base=10, cap=8)


class CircuitBreakerTests(unittest.TestCase):
    def test_opens_after_threshold_and_recovers_after_reset(self):
        now = [100.0]
        breaker = CircuitBreaker(failure_threshold=2, reset_seconds=30, clock=lambda: now[0])
        self.assertTrue(breaker.allows())
        breaker.record_failure()
        self.assertTrue(breaker.allows())
        breaker.record_failure()
        self.assertFalse(breaker.allows())
        self.assertEqual('open', breaker.snapshot()['state'])
        now[0] += 31
        self.assertTrue(breaker.allows())
        self.assertEqual('half_open', breaker.snapshot()['state'])
        breaker.record_success()
        self.assertEqual('closed', breaker.snapshot()['state'])
        self.assertEqual(0, breaker.snapshot()['failures'])

    def test_half_open_failure_reopens_immediately(self):
        now = [0.0]
        breaker = CircuitBreaker(failure_threshold=1, reset_seconds=10, clock=lambda: now[0])
        breaker.record_failure()
        now[0] += 11
        self.assertTrue(breaker.allows())
        breaker.record_failure()
        self.assertFalse(breaker.allows())
        self.assertEqual('open', breaker.snapshot()['state'])


class ProviderHealthTests(unittest.TestCase):
    def test_records_rates_and_latency_without_payloads(self):
        health = ProviderHealth()
        health.record(ok=True, latency=10)
        health.record(ok=False)
        health.record(ok=True, latency=30)
        snapshot = health.snapshot()
        self.assertEqual(3, snapshot['attempts'])
        self.assertEqual(1, snapshot['failures'])
        self.assertAlmostEqual(1 / 3, snapshot['error_rate'])
        self.assertEqual(20, snapshot['latency_ms_p50'])


class OwnerFailoverTests(unittest.TestCase):
    def test_failover_only_to_explicit_adapter_that_offers_the_model(self):
        primary = adapter(['alpha'], fail=True)
        backup = adapter(['alpha'], answer='backup answer')
        router = OwnerModels(primary, fallback=[(backup, '')])
        self.assertEqual('backup answer', router.generate('alpha', MESSAGES))
        primary.generate.assert_called_once()
        backup.generate.assert_called_once()

    def test_failover_does_not_switch_to_another_model(self):
        primary = adapter(['alpha'], fail=True)
        backup = adapter(['beta'], answer='wrong model')
        router = OwnerModels(primary, fallback=[(backup, '')])
        with self.assertRaises(ProviderUnavailable):
            router.generate('alpha', MESSAGES)
        backup.generate.assert_not_called()

    def test_no_replay_after_partial_stream(self):
        primary = adapter(['alpha'])
        emitted = []

        def stream(model, messages):
            emitted.append('delta')
            yield 'delta'
            raise ProviderUnavailable('connection dropped')

        primary.stream.side_effect = stream
        backup = adapter(['alpha'], answer='should not run')
        router = OwnerModels(primary, fallback=[(backup, '')])
        with self.assertRaises(ProviderUnavailable):
            list(router.stream('alpha', MESSAGES))
        backup.stream.assert_not_called()
        self.assertEqual(['delta'], emitted)
        self.assertEqual(1, router.diagnostics()['adapters'][0]['health']['failures'])

    def test_lazy_stream_observes_completion_and_records_milliseconds(self):
        primary = adapter(['alpha'])
        primary.stream.return_value = iter(['first', 'second'])
        router = OwnerModels(primary)
        with patch('gateway.provider_router.monotonic', side_effect=[5.0, 5.025]):
            source = router.stream('alpha', MESSAGES)
            self.assertEqual(0, router.diagnostics()['adapters'][0]['health']['attempts'])
            self.assertEqual(['first', 'second'], list(source))
        health = router.diagnostics()['adapters'][0]['health']
        self.assertEqual(1, health['successes'])
        self.assertAlmostEqual(25.0, health['latency_ms_p50'])

    def test_failed_lazy_stream_trips_breaker_without_replay(self):
        primary = adapter(['alpha'])
        backup = adapter(['alpha'])
        def fail():
            yield 'partial'
            raise ProviderUnavailable('fixture')
        primary.stream.side_effect = lambda *_: fail()
        router = OwnerModels(primary, fallback=[(backup, '')],
                             breaker=lambda: CircuitBreaker(failure_threshold=1, reset_seconds=60))
        response = router.stream('alpha', MESSAGES)
        self.assertEqual('partial', next(response))
        with self.assertRaises(ProviderUnavailable):
            next(response)
        self.assertEqual('open', router.diagnostics()['adapters'][0]['breaker']['state'])
        backup.stream.assert_not_called()

    def test_local_namespace_never_uses_remote_adapter(self):
        remote = adapter(['alpha'], answer='remote')
        local = adapter(['one'], answer='local')
        router = OwnerModels(remote, local)
        self.assertEqual('local', router.generate(LOCAL_PREFIX + 'one', MESSAGES))
        remote.generate.assert_not_called()

    def test_breaker_skips_failing_adapter_on_next_call(self):
        primary = adapter(['alpha'], fail=True)
        backup = adapter(['alpha'], answer='backup')
        router = OwnerModels(primary, fallback=[(backup, '')],
                             breaker=lambda: CircuitBreaker(failure_threshold=1, reset_seconds=60))
        self.assertEqual('backup', router.generate('alpha', MESSAGES))
        self.assertEqual('backup', router.generate('alpha', MESSAGES))
        self.assertEqual(1, primary.generate.call_count)
        self.assertEqual(2, backup.generate.call_count)


if __name__ == '__main__':
    unittest.main()
