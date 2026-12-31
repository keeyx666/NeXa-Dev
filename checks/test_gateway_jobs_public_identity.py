from checks import test_gateway_jobs_public_access as fixtures
import unittest


class PublicIdentityTests(unittest.TestCase):
    def test_owner_cannot_enter_public_queue_with_a_public_scope(self):
        fixture = fixtures.PublicAccessTests(methodName='test_default_disabled_and_zero_revision_denies')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.store.save('owner', 0, policy={**fixture.policy, 'subjects': ['owner']})
        token = fixture.runtime.verifier.issue('owner', ['public:chat'], ttl=600)
        self.assertEqual(401, fixture.request('/v1/public/models', token)[0])
        self.assertEqual(401, fixture.request('/v1/public/chat/jobs', token, fixture.submission())[0])
        self.assertFalse(fixture.runtime.run_one())
        fixture.provider.generate.assert_not_called()
