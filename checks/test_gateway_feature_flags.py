"""Batch 15: feature flag engine — revision, rollout, kill switch, audit, rollback."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from gateway.feature_flags import (FeatureFlags, StaleRevision, bucket, evaluate,
                                   with_feature_flags)
from gateway.jobs import Jobs


def _call(app, method, path, body=None, token='owner-token'):
    raw = b'' if body is None else json.dumps(body).encode('utf-8')
    env = {'PATH_INFO': path, 'REQUEST_METHOD': method,
           'CONTENT_TYPE': 'application/json', 'CONTENT_LENGTH': str(len(raw)),
           'HTTP_AUTHORIZATION': 'Bearer ' + token, 'wsgi.input': __import__('io').BytesIO(raw)}
    captured = {}

    def start(status, headers):
        captured['status'] = int(status.split()[0])
        captured['headers'] = dict(headers)

    payload = b''.join(app(env, start))
    return captured['status'], json.loads(payload.decode('utf-8'))


class FeatureFlagTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.jobs = Jobs(self.root / 'jobs.db')
        self.clock = [1000.0]
        self.store = FeatureFlags(self.jobs, clock=lambda: self.clock[0])

    def test_initial_state_is_empty_and_revision_zero(self):
        self.assertEqual({'revision': 0, 'flags': {}}, self.store.current())

    def test_save_is_revisioned_and_audited(self):
        saved = self.store.save('owner-1', 0, flags={
            'chat_gateway': {'enabled': True, 'rollout': 100, 'segments': []}})
        self.assertEqual(1, saved['revision'])
        self.assertEqual(1, self.store.current()['revision'])
        events = self.store.audit(10**15)['events']
        self.assertEqual(1, len(events))
        self.assertEqual('update', events[0]['action'])
        self.assertEqual('owner-1', events[0]['actor'])

    def test_stale_revision_is_refused(self):
        self.store.save('owner-1', 0, flags={})
        with self.assertRaises(StaleRevision):
            self.store.save('owner-1', 0, flags={})

    def test_rollback_restores_previous_flags(self):
        self.store.save('owner-1', 0, flags={
            'a': {'enabled': True, 'rollout': 100, 'segments': []}})
        self.store.save('owner-1', 1, flags={
            'a': {'enabled': False, 'rollout': 0, 'segments': []}})
        restored = self.store.save('owner-1', 2, restore=1)
        self.assertEqual(3, restored['revision'])
        self.assertTrue(restored['flags']['a']['enabled'])
        self.assertEqual('rollback', self.store.audit(10**15)['events'][0]['action'])

    def test_rollback_to_zero_clears_flags(self):
        self.store.save('owner-1', 0, flags={
            'a': {'enabled': True, 'rollout': 100, 'segments': []}})
        restored = self.store.save('owner-1', 1, restore=0)
        self.assertEqual({}, restored['flags'])

    def test_rollback_target_must_be_older(self):
        self.store.save('owner-1', 0, flags={})
        with self.assertRaises(ValueError):
            self.store.save('owner-1', 1, restore=1)

    def test_invalid_flag_shapes_are_refused(self):
        for bad in ({'a': {'enabled': 'yes', 'rollout': 0, 'segments': []}},
                    {'a': {'enabled': True, 'rollout': 101, 'segments': []}},
                    {'a': {'enabled': True, 'rollout': 0, 'segments': ['x', 'x']}},
                    {'A': {'enabled': True, 'rollout': 0, 'segments': []}},
                    {'a': {'enabled': True, 'rollout': 0}}):
            with self.assertRaises(ValueError):
                self.store.save('owner-1', 0, flags=bad)

    def test_evaluate_requires_enabled_flag(self):
        flags = {'a': {'enabled': False, 'rollout': 100, 'segments': ['s1']}}
        self.assertFalse(evaluate(flags, 'a', 's1'))
        self.assertFalse(evaluate(flags, 'missing', 's1'))

    def test_segment_subject_is_always_included(self):
        flags = {'a': {'enabled': True, 'rollout': 0, 'segments': ['s1']}}
        self.assertTrue(evaluate(flags, 'a', 's1'))
        self.assertFalse(evaluate(flags, 'a', 's2'))

    def test_rollout_is_deterministic_per_subject(self):
        flags = {'a': {'enabled': True, 'rollout': 50, 'segments': []}}
        first = evaluate(flags, 'a', 'subject-1')
        for _ in range(20):
            self.assertEqual(first, evaluate(flags, 'a', 'subject-1'))
        self.assertEqual(bucket('a', 'subject-1') < 50, first)

    def test_rollout_zero_and_hundred_are_bounds(self):
        zero = {'a': {'enabled': True, 'rollout': 0, 'segments': []}}
        full = {'a': {'enabled': True, 'rollout': 100, 'segments': []}}
        self.assertFalse(evaluate(zero, 'a', 's'))
        self.assertTrue(evaluate(full, 'a', 's'))

    def test_kill_switch_disables_flag_and_keeps_segments(self):
        self.store.save('owner-1', 0, flags={
            'a': {'enabled': True, 'rollout': 100, 'segments': ['s1']}})
        killed = self.store.kill('owner-1', 1, 'a')
        self.assertFalse(killed['flags']['a']['enabled'])
        self.assertEqual(0, killed['flags']['a']['rollout'])
        self.assertEqual(['s1'], killed['flags']['a']['segments'])
        self.assertFalse(self.store.enabled('a', 's1'))

    def test_enabled_never_raises_on_bad_input(self):
        self.assertFalse(self.store.enabled('a', None))
        self.assertFalse(self.store.enabled(None, 's'))

    def test_http_routes_require_owner_session(self):
        app = with_feature_flags(lambda e, s: (s('404 Not Found', []), [b''])[1],
                                 self.store, authorize=lambda t: 'owner-1' if t == 'owner-token' else None)
        status, payload = _call(app, 'GET', '/v1/owner/feature-flags', token='bad')
        self.assertEqual(401, status)
        self.assertEqual('owner_flag_session_required', payload['error'])

    def test_http_put_get_rollback_and_kill(self):
        app = with_feature_flags(lambda e, s: (s('404 Not Found', []), [b''])[1],
                                 self.store, authorize=lambda t: 'owner-1' if t == 'owner-token' else None)
        status, payload = _call(app, 'PUT', '/v1/owner/feature-flags', {
            'expected_revision': 0,
            'flags': {'a': {'enabled': True, 'rollout': 100, 'segments': []}}})
        self.assertEqual(200, status)
        self.assertEqual(1, payload['revision'])
        status, payload = _call(app, 'GET', '/v1/owner/feature-flags')
        self.assertEqual(200, status)
        self.assertTrue(payload['flags']['a']['enabled'])
        status, payload = _call(app, 'POST', '/v1/owner/feature-flags/kill',
                                {'expected_revision': 1, 'name': 'a'})
        self.assertEqual(200, status)
        self.assertFalse(payload['flags']['a']['enabled'])
        status, payload = _call(app, 'POST', '/v1/owner/feature-flags/rollback',
                                {'expected_revision': 2, 'target_revision': 1})
        self.assertEqual(200, status)
        self.assertTrue(payload['flags']['a']['enabled'])

    def test_http_stale_revision_returns_409(self):
        app = with_feature_flags(lambda e, s: (s('404 Not Found', []), [b''])[1],
                                 self.store, authorize=lambda t: 'owner-1' if t == 'owner-token' else None)
        _call(app, 'PUT', '/v1/owner/feature-flags', {'expected_revision': 0, 'flags': {}})
        status, payload = _call(app, 'PUT', '/v1/owner/feature-flags',
                                {'expected_revision': 0, 'flags': {}})
        self.assertEqual(409, status)
        self.assertEqual('stale_revision', payload['error'])

    def test_http_rejects_unknown_method_and_bad_body(self):
        app = with_feature_flags(lambda e, s: (s('404 Not Found', []), [b''])[1],
                                 self.store, authorize=lambda t: 'owner-1' if t == 'owner-token' else None)
        status, _ = _call(app, 'DELETE', '/v1/owner/feature-flags')
        self.assertEqual(405, status)
        status, _ = _call(app, 'PUT', '/v1/owner/feature-flags', {'expected_revision': 0})
        self.assertEqual(400, status)

    def test_audit_pagination(self):
        for index in range(3):
            self.store.save('owner-1', index, flags={})
        page = self.store.audit(10**15)
        self.assertEqual(3, len(page['events']))
        self.assertIsNone(page['next_before'])
        older = self.store.audit(page['events'][-1]['revision'])
        self.assertEqual(0, len(older['events']))


if __name__ == '__main__':
    unittest.main()
