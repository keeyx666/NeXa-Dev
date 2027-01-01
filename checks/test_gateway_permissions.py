"""Batch 10/16: permission center — scoped grants, expiry, revocation, approval."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gateway.jobs import Jobs
from gateway.permissions import (ApprovalRequired, PermissionCenter, PermissionDenied)


class PermissionCenterTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.jobs = Jobs(self.root / 'jobs.db')
        self.clock = [1000.0]
        self.center = PermissionCenter(self.jobs, clock=lambda: self.clock[0])

    def test_grant_allows_exact_scope_only(self):
        self.center.grant('developer', 'write_file', 'repo:nexa-dev',
                          granted_by='owner-1', ttl_seconds=600)
        self.assertTrue(self.center.allows('developer', 'write_file', 'repo:nexa-dev'))
        self.assertFalse(self.center.allows('developer', 'write_file', 'repo:other'))
        self.assertFalse(self.center.allows('developer', 'push', 'repo:nexa-dev'))
        self.assertFalse(self.center.allows('other-agent', 'write_file', 'repo:nexa-dev'))

    def test_grant_expires(self):
        self.center.grant('developer', 'read', 'repo:nexa-dev',
                          granted_by='owner-1', ttl_seconds=60)
        self.assertTrue(self.center.allows('developer', 'read', 'repo:nexa-dev'))
        self.clock[0] += 61
        self.assertFalse(self.center.allows('developer', 'read', 'repo:nexa-dev'))

    def test_revoke_is_immediate(self):
        grant = self.center.grant('developer', 'read', 'repo:nexa-dev',
                                  granted_by='owner-1', ttl_seconds=600)
        self.center.revoke(grant['grant_id'], revoked_by='owner-1')
        self.assertFalse(self.center.allows('developer', 'read', 'repo:nexa-dev'))

    def test_revoke_actor_is_emergency_stop(self):
        self.center.grant('developer', 'read', 'repo:a', granted_by='owner-1', ttl_seconds=600)
        self.center.grant('developer', 'write_file', 'repo:a', granted_by='owner-1', ttl_seconds=600)
        self.center.grant('qa', 'read', 'repo:a', granted_by='owner-1', ttl_seconds=600)
        result = self.center.revoke_actor('developer', revoked_by='owner-1')
        self.assertEqual(2, result['revoked'])
        self.assertFalse(self.center.allows('developer', 'read', 'repo:a'))
        self.assertTrue(self.center.allows('qa', 'read', 'repo:a'))

    def test_invalid_grant_inputs_are_refused(self):
        with self.assertRaises(ValueError):
            self.center.grant('developer', 'unknown_action', 'repo:a',
                              granted_by='owner-1', ttl_seconds=600)
        with self.assertRaises(ValueError):
            self.center.grant('developer', 'read', 'repo:a',
                              granted_by='owner-1', ttl_seconds=10)
        with self.assertRaises(ValueError):
            self.center.grant('developer', 'read', 'repo:a',
                              granted_by='owner-1', ttl_seconds=10**9)
        with self.assertRaises(ValueError):
            self.center.grant('bad actor', 'read', 'repo:a',
                              granted_by='owner-1', ttl_seconds=600)

    def test_sensitive_action_requires_approval(self):
        self.center.grant('devops', 'deploy', 'env:staging',
                          granted_by='owner-1', ttl_seconds=600)
        with self.assertRaises(ApprovalRequired):
            self.center.require('devops', 'deploy', 'env:staging')
        self.center.approve('devops', 'deploy', 'env:staging',
                            approved_by='owner-1', ttl_seconds=300)
        self.assertTrue(self.center.require('devops', 'deploy', 'env:staging'))

    def test_approval_is_bound_to_scope(self):
        self.center.grant('devops', 'deploy', 'env:staging',
                          granted_by='owner-1', ttl_seconds=600)
        self.center.approve('devops', 'deploy', 'env:staging',
                            approved_by='owner-1', ttl_seconds=300)
        self.assertFalse(self.center.approved('devops', 'deploy', 'env:production'))

    def test_approval_expires(self):
        self.center.grant('devops', 'deploy', 'env:staging',
                          granted_by='owner-1', ttl_seconds=600)
        self.center.approve('devops', 'deploy', 'env:staging',
                            approved_by='owner-1', ttl_seconds=60)
        self.clock[0] += 61
        with self.assertRaises(ApprovalRequired):
            self.center.require('devops', 'deploy', 'env:staging')

    def test_require_denies_without_grant(self):
        with self.assertRaises(PermissionDenied):
            self.center.require('developer', 'write_file', 'repo:a')

    def test_approve_rejects_non_sensitive_action(self):
        with self.assertRaises(ValueError):
            self.center.approve('developer', 'read', 'repo:a',
                                approved_by='owner-1', ttl_seconds=300)

    def test_audit_records_grant_revoke_and_approve(self):
        grant = self.center.grant('developer', 'read', 'repo:a',
                                  granted_by='owner-1', ttl_seconds=600)
        self.center.revoke(grant['grant_id'], revoked_by='owner-1')
        events = self.center.audit()['events']
        self.assertEqual(['grant', 'revoke'], [e['event'] for e in events])

    def test_audit_pagination(self):
        for index in range(3):
            self.center.grant('developer', 'read', 'repo:%d' % index,
                              granted_by='owner-1', ttl_seconds=600)
        page = self.center.audit(limit=2)
        self.assertEqual(2, len(page['events']))
        self.assertIsNotNone(page['next_before'])
        rest = self.center.audit(before=page['next_before'], limit=2)
        self.assertEqual(1, len(rest['events']))

    def test_prune_drops_expired_but_keeps_audit(self):
        self.center.grant('developer', 'read', 'repo:a', granted_by='owner-1', ttl_seconds=60)
        self.clock[0] += 61
        result = self.center.prune()
        self.assertEqual(1, result['grants'])
        self.assertEqual(1, len(self.center.audit()['events']))

    def test_grants_listing_marks_expiry(self):
        self.center.grant('developer', 'read', 'repo:a', granted_by='owner-1', ttl_seconds=60)
        self.clock[0] += 61
        listed = self.center.grants('developer')
        self.assertEqual(1, len(listed))
        self.assertTrue(listed[0]['expired'])

    def test_allows_rejects_bad_input(self):
        self.assertFalse(self.center.allows(None, 'read', 'repo:a'))
        self.assertFalse(self.center.allows('developer', 'nope', 'repo:a'))
        self.assertFalse(self.center.allows('developer', 'read', 'bad scope!'))


if __name__ == '__main__':
    unittest.main()
