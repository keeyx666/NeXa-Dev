"""Owner model routing: complexity scoring, tier selection, catalog safety."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gateway.jobs import Jobs
from gateway.model_router import ModelRouter, complexity_score, tier_for


def user(text):
    return [{'role': 'user', 'content': text}]


class ComplexityTests(unittest.TestCase):
    def test_simple_question_is_cheap(self):
        self.assertLessEqual(complexity_score(user('halo, apa kabar?')), 2)

    def test_coding_request_scores_higher(self):
        self.assertGreaterEqual(complexity_score(user('tolong perbaiki bug di fungsi ini')),
                                complexity_score(user('apa kabar')))

    def test_heavy_markers_increase_score(self):
        self.assertGreater(complexity_score(user('audit arsitektur dan buktikan dengan bukti')),
                           complexity_score(user('tolong tolong')))

    def test_long_input_raises_score(self):
        self.assertEqual(4, complexity_score(user('x' * 5000)))
        self.assertEqual(6, complexity_score(user('x' * 7000)))
        self.assertEqual(8, complexity_score(user('x' * 9000)))

    def test_invalid_messages_raise(self):
        with self.assertRaises(ValueError):
            complexity_score([])
        with self.assertRaises(ValueError):
            complexity_score([{'role': 'tool', 'content': 'x'}])
        with self.assertRaises(ValueError):
            complexity_score([{'role': 'user', 'content': 5}])

    def test_system_prompt_is_scored_as_context_only(self):
        messages = [{'role': 'system', 'content': 'audit arsitektur ' * 200},
                    {'role': 'user', 'content': 'halo'}]
        self.assertLessEqual(complexity_score(messages), 6)

    def test_tier_boundaries(self):
        self.assertEqual('cheap', tier_for(0))
        self.assertEqual('cheap', tier_for(2))
        self.assertEqual('standard', tier_for(3))
        self.assertEqual('standard', tier_for(6))
        self.assertEqual('strong', tier_for(7))
        self.assertEqual('strong', tier_for(10))
        for invalid in (-1, 11, '3', None, 3.5):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                tier_for(invalid)


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.catalog = {'cheap-1', 'cheap-2', 'strong-1', 'lucif', 'nexa-local/qwen'}
        self.tiers = {
            'cheap': ['cheap-1', 'cheap-2'],
            'standard': ['lucif'],
            'strong': ['strong-1', 'lucif'],
        }
        self.router = ModelRouter(lambda: self.catalog, self.tiers)

    def test_decide_picks_tier_model(self):
        model, reason = self.router.decide(user('tolong audit arsitektur ini dan buktikan'))
        self.assertIn(model, {'strong-1', 'lucif'})
        self.assertIn('score=', reason)

    def test_decide_is_deterministic(self):
        first = self.router.decide(user('halo'))
        self.assertEqual(first, self.router.decide(user('halo')))

    def test_unknown_tier_model_falls_back_to_standard(self):
        router = ModelRouter(lambda: {'only-lucif'}, {'cheap': ['missing'], 'standard': ['only-lucif']})
        model, _ = router.decide(user('apa kabar'))
        self.assertEqual('only-lucif', model)

    def test_never_returns_unapproved_model(self):
        router = ModelRouter(lambda: set(), {'cheap': ['a'], 'standard': ['b'], 'strong': ['c']})
        with self.assertRaises(ValueError):
            router.decide(user('apa saja'))

    def test_local_namespace_is_never_auto_selected(self):
        router = ModelRouter(lambda: {'nexa-local/qwen'}, {})
        with self.assertRaises(ValueError):
            router.decide(user('tolong perbaiki bug'))

    def test_invalid_configuration_raises(self):
        with self.assertRaises(TypeError):
            ModelRouter(None, {})
        with self.assertRaises(ValueError):
            ModelRouter(lambda: set(), {'wrong': ['a']})
        with self.assertRaises(ValueError):
            ModelRouter(lambda: set(), {'cheap': 'not-a-list'})

    def test_generate_wraps_provider_boundary(self):
        calls = []

        def generate(model, messages):
            calls.append(model)
            return 'ok'

        self.assertEqual('ok', self.router.generate(generate, user('halo')))
        self.assertEqual(1, len(calls))


class RuntimeIntegrationTests(unittest.TestCase):
    """The runtime must build a router from configuration and expose it."""

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_router_available_when_configured(self):
        from gateway.runtime import GatewayRuntime
        from unittest.mock import Mock
        jobs = Jobs(self.root / 'jobs.db')
        runtime = GatewayRuntime(owner_subject='owner-1', verifier=Mock(), provider=Mock(),
                                 jobs=jobs,
                                 model_tiers={'cheap': ['cheap-1'], 'standard': ['lucif'],
                                              'strong': ['strong-1']})
        self.assertIsNotNone(runtime.model_router)

    def test_router_absent_without_configuration(self):
        from gateway.runtime import GatewayRuntime
        from unittest.mock import Mock
        jobs = Jobs(self.root / 'jobs.db')
        runtime = GatewayRuntime(owner_subject='owner-1', verifier=Mock(), provider=Mock(),
                                 jobs=jobs)
        self.assertIsNone(runtime.model_router)

class OrchestratorRoutingTests(unittest.TestCase):
    """The autonomous lifecycle must route through policy, then the catalog."""

    def setUp(self):
        from gateway.jobs import Jobs
        from gateway.orchestrator import Orchestrator
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.jobs = Jobs(self.root / 'jobs.db')
        catalog = {'cheap-1', 'lucif', 'strong-1'}
        self.router = ModelRouter(lambda: catalog,
                                  {'cheap': ['cheap-1'], 'standard': ['lucif'], 'strong': ['strong-1']})
        self.orchestrator = Orchestrator(self.jobs, router=self.router)

    def plan(self, goal, agent='developer'):
        return [{'id': 'step-1', 'agent': agent, 'goal': goal, 'depends_on': []}]

    def test_step_uses_routed_model(self):
        from uuid import uuid4
        task_id = str(uuid4())
        self.orchestrator.create('owner-1', task_id, 'audit arsitektur dan buktikan',
                                 self.plan('audit arsitektur ' * 200 + 'bukti panjang'), 50000,
                                 allows=lambda *_: True)
        seen = []

        def generate(model, messages):
            seen.append(model)
            return 'hasil'

        self.assertTrue(self.orchestrator.run_next(generate=generate, allows=lambda *_: True))
        self.assertEqual('succeeded', self.orchestrator.get(task_id)['status'])
        self.assertEqual(['strong-1'], seen)

    def test_moderate_task_uses_standard_tier(self):
        from uuid import uuid4
        task_id = str(uuid4())
        self.orchestrator.create('owner-1', task_id, 'audit arsitektur',
                                 self.plan('audit arsitektur'), 50000, allows=lambda *_: True)
        seen = []
        self.orchestrator.run_next(generate=lambda model, messages: seen.append(model) or 'ok',
                                   allows=lambda *_: True)
        self.assertEqual(['lucif'], seen)

    def test_policy_denial_falls_back_to_agent_label(self):
        from uuid import uuid4
        task_id = str(uuid4())
        self.orchestrator.create('owner-1', task_id, 'audit arsitektur',
                                 self.plan('audit arsitektur'), 50000,
                                 allows=lambda *_: True)
        seen = []

        def generate(model, messages):
            seen.append(model)
            return 'hasil'

        # The router may propose a model, but the policy boundary still decides.
        self.orchestrator.run_next(generate=generate,
                                   allows=lambda subject, model: model == 'orchestrator')
        self.assertEqual(['orchestrator'], seen)

    def test_without_router_keeps_legacy_label(self):
        from gateway.orchestrator import Orchestrator
        from uuid import uuid4
        orchestrator = Orchestrator(self.jobs)
        task_id = str(uuid4())
        orchestrator.create('owner-1', task_id, 'langkah sederhana',
                            self.plan('langkah sederhana'), 50000, allows=lambda *_: True)
        seen = []
        orchestrator.run_next(generate=lambda model, messages: seen.append(model) or 'ok',
                              allows=lambda *_: True)
        self.assertEqual(['orchestrator'], seen)
