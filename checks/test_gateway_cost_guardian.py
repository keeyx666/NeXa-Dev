"""Batch 14: cost guardian — metering, budgets, enforcement, retention."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gateway.cost_guardian import CostGuardian
from gateway.jobs import Jobs


class CostGuardianTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.jobs = Jobs(self.root / 'jobs.db')
        self.clock = [1000.0]
        self.guardian = CostGuardian(self.jobs, clock=lambda: self.clock[0],
                                     pricing={'model-a': 2000.0, 'model-b': 500.0})

    def test_unknown_model_is_free(self):
        self.assertEqual(0, self.guardian.price_micros('unknown', 1000))

    def test_price_scales_with_units(self):
        self.assertEqual(2000, self.guardian.price_micros('model-a', 1000))
        self.assertEqual(1000, self.guardian.price_micros('model-a', 500))
        self.assertEqual(0, self.guardian.price_micros('model-a', 0))

    def test_invalid_units_are_refused(self):
        with self.assertRaises(ValueError):
            self.guardian.price_micros('model-a', -1)
        with self.assertRaises(ValueError):
            self.guardian.price_micros('model-a', 10**9)

    def test_record_returns_cost_and_is_aggregated(self):
        cost = self.guardian.record('owner-1', 'model-a', 1000)
        self.assertEqual(2000, cost)
        summary = self.guardian.summary('owner-1')
        self.assertEqual(1, len(summary['subjects']))
        self.assertEqual(1, summary['subjects'][0]['requests'])
        self.assertEqual(1000, summary['subjects'][0]['units'])
        self.assertEqual(2000, summary['subjects'][0]['cost_micros'])

    def test_no_budget_means_unlimited(self):
        self.assertIsNone(self.guardian.budget('owner-1'))
        self.assertIsNone(self.guardian.remaining_micros('owner-1'))
        self.assertTrue(self.guardian.allows('owner-1', 'model-a', 1000))

    def test_budget_blocks_request_over_limit(self):
        self.guardian.set_budget('owner-1', 'day', 5000)
        self.assertTrue(self.guardian.allows('owner-1', 'model-a', 1000))
        self.guardian.record('owner-1', 'model-a', 1000)
        self.assertTrue(self.guardian.allows('owner-1', 'model-a', 1000))
        self.guardian.record('owner-1', 'model-a', 1000)
        self.assertFalse(self.guardian.allows('owner-1', 'model-a', 1000))
        self.assertEqual(1000, self.guardian.remaining_micros('owner-1'))

    def test_denied_request_never_writes_usage(self):
        self.guardian.set_budget('owner-1', 'day', 100)
        self.assertFalse(self.guardian.allows('owner-1', 'model-a', 1000))
        self.assertEqual(0, self.guardian.spent_micros('owner-1'))

    def test_budget_window_rolls_over(self):
        self.guardian.set_budget('owner-1', 'day', 2000)
        self.guardian.record('owner-1', 'model-a', 1000)
        self.assertFalse(self.guardian.allows('owner-1', 'model-a', 1000))
        self.clock[0] += 86401
        self.assertTrue(self.guardian.allows('owner-1', 'model-a', 1000))

    def test_month_budget_uses_longer_window(self):
        self.guardian.set_budget('owner-1', 'month', 2000)
        self.guardian.record('owner-1', 'model-a', 1000)
        self.clock[0] += 86401
        self.assertFalse(self.guardian.allows('owner-1', 'model-a', 1000))
        self.clock[0] += 30 * 86400
        self.assertTrue(self.guardian.allows('owner-1', 'model-a', 1000))

    def test_invalid_budget_is_refused(self):
        with self.assertRaises(ValueError):
            self.guardian.set_budget('owner-1', 'week', 1000)
        with self.assertRaises(ValueError):
            self.guardian.set_budget('owner-1', 'day', -1)
        with self.assertRaises(ValueError):
            self.guardian.set_budget('', 'day', 1000)

    def test_summary_contains_no_prompt_or_credential_fields(self):
        self.guardian.record('owner-1', 'model-a', 1000)
        summary = self.guardian.summary()
        self.assertEqual({'generated_at', 'subjects'}, set(summary))
        self.assertEqual({'subject', 'requests', 'units', 'cost_micros'},
                         set(summary['subjects'][0]))

    def test_prune_drops_old_rows_but_keeps_budgets(self):
        self.guardian.set_budget('owner-1', 'day', 1000)
        self.guardian.record('owner-1', 'model-a', 1000)
        self.clock[0] += 91 * 86400
        removed = self.guardian.prune(days=90)
        self.assertEqual(1, removed)
        self.assertEqual(0, self.guardian.spent_micros('owner-1'))
        self.assertIsNotNone(self.guardian.budget('owner-1'))

    def test_prune_rejects_invalid_window(self):
        with self.assertRaises(ValueError):
            self.guardian.prune(days=0)

    def test_allows_rejects_invalid_units(self):
        self.assertFalse(self.guardian.allows('owner-1', 'model-a', -1))
        self.assertFalse(self.guardian.allows('owner-1', 'model-a', 10**9))


if __name__ == '__main__':
    unittest.main()
