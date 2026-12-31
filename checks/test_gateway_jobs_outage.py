from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from gateway.jobs import Jobs, ProviderUnavailable


class ProviderOutageTest(unittest.TestCase):
    def test_outage_is_queryable_and_never_replayed(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'jobs.db'
            store = Jobs(path)
            request_id = str(uuid4())
            messages = [{'role': 'user', 'content': 'synthetic message'}]
            allows = lambda account, model: (account, model) == ('tester', 'primary')
            self.assertEqual('queued', store.create('tester', request_id, 'primary', messages, allows=allows)['status'])
            calls = []

            def fail(model, context):
                calls.append((model, context))
                raise ProviderUnavailable('private upstream diagnostic')

            self.assertTrue(store.run_one(fail, allows=allows))
            expected = {'id': request_id, 'status': 'failed', 'result': None, 'error': 'provider_unavailable'}
            reopened = Jobs(path)
            self.assertEqual(expected, reopened.get('tester', request_id))
            self.assertEqual(expected, reopened.create('tester', request_id, 'primary', messages, allows=allows))
            self.assertFalse(reopened.run_one(lambda *_: self.fail('unexpected replay or fallback'), allows=allows))
            self.assertEqual([('primary', messages)], calls)
            # Recovery needs a new, explicitly submitted request.
            next_id = str(uuid4())
            reopened.create('tester', next_id, 'primary', messages, allows=allows)
            self.assertTrue(reopened.run_one(lambda *_: 'back online', allows=allows))
            self.assertEqual('back online', reopened.get('tester', next_id)['result'])
            self.assertEqual(expected, reopened.get('tester', request_id))


if __name__ == '__main__':
    unittest.main()
