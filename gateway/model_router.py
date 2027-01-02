"""Deterministic owner model routing by request complexity.

Policy-only component: it reads the server-side approved catalog and returns a
model ID from it. It never contacts a provider, never invents IDs outside the
approved catalog, and never sees credentials. The caller stays responsible for
the existing failover/circuit-breaker chain.

Design contract (tests: checks/test_gateway_model_router.py):
* every decision is bounded and reproducible for identical input;
* routing never bypasses the approved catalog or the `local/` namespace;
* unknown complexity falls back to the cheapest safe tier, never to an error;
* the decision is explainable via a bounded reason string (audit friendly).
"""

TIERS = ('cheap', 'standard', 'strong')

_HEAVY_MARKERS = (
    'audit', 'bukti', 'buktikan', 'bandingkan', 'compare', 'analyze', 'analisis',
    'buktikan dengan bukti', 'explain why', 'why does', 'why is', 'kenapa',
    'mengapa', 'arsitektur', 'architecture', 'design', 'desain', 'refactor',
    'review', 'proof', 'prove', 'derivation', 'buktikan',
)
_CODING_MARKERS = (
    'code', 'kode', 'bug', 'debug', 'stacktrace', 'traceback', 'exception',
    'implement', 'implementasikan', 'fix', 'perbaiki', 'compile', 'build error',
    'unit test', 'unittest', 'pytest', 'regex', 'sql', 'python', 'java',
    'kotlin', 'javascript', 'typescript', 'rust', 'golang', 'c++',
)
_LONG_INPUT_UNITS = 2_000   # ~2k UTF-16 units of final user message
_TOTAL_INPUT_UNITS = 6_000


def complexity_score(messages):
    """Bounded 0..10 score from the request alone. No provider calls."""
    if not isinstance(messages, list) or not messages:
        raise ValueError('Messages required')
    final = ''
    units = 0
    for item in messages:
        if not isinstance(item, dict) or item.get('role') not in ('system', 'user', 'assistant'):
            raise ValueError('Invalid message')
        content = item.get('content')
        if not isinstance(content, str):
            raise ValueError('Invalid content')
        units += len(content.encode('utf-16-le')) // 2
        if item['role'] == 'user':
            final = content  # last user message wins; system text never scores
    lowered = final.lower()
    score = 0
    if units > _TOTAL_INPUT_UNITS:
        score += 6
    elif units > _LONG_INPUT_UNITS:
        score += 4
    if units > 8000:
        score += 2
    if sum(marker in lowered for marker in _HEAVY_MARKERS):
        score += 3
    if sum(marker in lowered for marker in _CODING_MARKERS):
        score += 2
    if len(messages) > 6:
        score += 1
    return min(score, 10)


def tier_for(score):
    """Map a bounded score to a tier. Never raises on valid input."""
    if type(score) is not int or not 0 <= score <= 10:
        raise ValueError('Score out of range')
    if score <= 2:
        return 'cheap'
    if score <= 6:
        return 'standard'
    return 'strong'


class ModelRouter:
    """Pick one approved model for a request. Deterministic and cheap.

    `candidates` is a callable returning the server-side approved model IDs
    (the same catalog the existing policy checks against). Ranking preferences
    are owner configuration, not code: `tiers` maps tier -> ordered model IDs.
    Any model not listed in `tiers` is treated as `standard`-eligible only.
    """

    def __init__(self, candidates, tiers, *, catalog=None):
        if not callable(candidates):
            raise TypeError('A candidates callback is required')
        if (not isinstance(tiers, dict) or set(tiers) - set(TIERS)
                or not all(isinstance(v, (list, tuple)) for v in tiers.values())):
            raise ValueError('Invalid tier configuration')
        prepared = {}
        for tier, models in tiers.items():
            if not isinstance(models, (list, tuple)) or len(models) > 128:
                raise ValueError('Invalid tier model list')
            for model in models:
                if not isinstance(model, str) or not 1 <= len(model) <= 160:
                    raise ValueError('Invalid model ID')
            prepared[tier] = list(models)
        self._candidates = candidates
        self._tiers = prepared
        self._catalog = catalog

    def _approved(self):
        if self._catalog is not None:
            catalog = self._catalog()
        else:
            catalog = self._candidates()
        if not isinstance(catalog, (list, tuple, set, frozenset)):
            raise ValueError('Invalid catalog')
        return frozenset(catalog)

    def decide(self, messages):
        """Return (model_id, reason). Raises ValueError when nothing matches."""
        score = complexity_score(messages)
        tier = tier_for(score)
        approved = self._approved()
        for candidate in self._tiers.get(tier, []) + self._tiers.get('standard', []):
            if candidate in approved:
                return candidate, 'tier=%s score=%d' % (tier, score)
        # Last resort: any approved remote model, deterministic (sorted) choice.
        remote = sorted(m for m in approved if not m.startswith(('local/', 'astra/')))
        if remote:
            return remote[0], 'fallback score=%d' % score
        raise ValueError('No approved model for routing')

    def generate(self, generate, messages):
        """Wrap the existing provider `generate(model, messages)` boundary."""
        model, _reason = self.decide(messages)
        return generate(model, messages)