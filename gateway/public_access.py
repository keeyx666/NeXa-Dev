"""Opt-in public durable jobs. No anonymous inference, tool execution or client grants."""
from .chat_jobs_api import _BEARER, make_app
from .dev_access import _reply, _valid_subject

PREFIX = '/v1/public'
SCOPE = 'public:chat'


def permits(store, subject, model=None):
    policy = store.current()['policy']
    return (subject in policy['subjects'] and policy['features']['chat'] is True
            and (model is None or model in policy['models']))


def with_public_jobs(application, *, jobs, verifier, store, active_models):
    def authenticate(token):
        # Reuse the existing session verifier; no independent token format/issuer.
        return verifier._verify(token, SCOPE)

    def allows(subject, model):
        return permits(store, subject, model) and model in active_models()

    jobs_app = make_app(jobs, authenticate=authenticate, allows=allows)

    def wrapped(env, start):
        path = env.get('PATH_INFO', '')
        if path != PREFIX and not path.startswith(PREFIX + '/'):
            return application(env, start)
        match = _BEARER.fullmatch(env.get('HTTP_AUTHORIZATION', ''))
        try:
            subject = authenticate(match[1]) if match else None
            if not _valid_subject(subject):
                return _reply(start, 401, {'error': 'public_session_required'})
            # Revocation affects reads and replays too, before accessing a stored result.
            if not permits(store, subject):
                return _reply(start, 403, {'error': 'public_access_denied'})
            if path == PREFIX + '/models':
                if env.get('REQUEST_METHOD') != 'GET':
                    return _reply(start, 405, {'error': 'method_not_allowed'})
                models = sorted(set(store.current()['policy']['models']).intersection(active_models()))
                return _reply(start, 200, {'data': [{'id': model} for model in models],
                    'capabilities': {'chat': True, 'attachments': False, 'workspaces': False}})
        except Exception:
            return _reply(start, 503, {'error': 'public_policy_unavailable'})
        # Only the existing strict jobs routes are remapped; no public owner/SSE routes.
        rewritten = dict(env)
        rewritten['PATH_INFO'] = '/v1' + path[len(PREFIX):]
        return jobs_app(rewritten, start)
    return wrapped
