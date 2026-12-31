"""Opt-in public durable jobs. No anonymous inference, tool execution or client grants."""
from .chat_jobs_api import _BEARER, make_app
from .dev_access import _reply, _valid_subject

PREFIX = '/v1/public'
SCOPE = 'public:chat'


def permits(store, subject, model=None):
    """An empty model list means every server-approved model is free."""
    policy = store.current()['policy']
    if subject not in policy['subjects'] or policy['features']['chat'] is not True:
        return False
    return model is None or True


def with_public_jobs(application, *, jobs, verifier, store, active_models, owner_subject):
    def authenticate(token):
        subject = verifier._verify(token, SCOPE)
        # A public-scoped session must never inherit DevGateway's owner exemption.
        return subject if subject != owner_subject else None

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
            if not permits(store, subject):
                return _reply(start, 403, {'error': 'public_access_denied'})
            if path == PREFIX + '/models':
                if env.get('REQUEST_METHOD') != 'GET':
                    return _reply(start, 405, {'error': 'method_not_allowed'})
                active = active_models()
                policy_models = store.current()['policy']['models']
                models = sorted(set(active) if not policy_models else set(policy_models) & set(active))
                return _reply(start, 200, {'data': [{'id': model} for model in models],
                    'capabilities': {'chat': True, 'attachments': False, 'workspaces': False}})
        except Exception:
            return _reply(start, 503, {'error': 'public_policy_unavailable'})
        rewritten = dict(env)
        rewritten['PATH_INFO'] = '/v1' + path[len(PREFIX):]
        return jobs_app(rewritten, start)
    return wrapped
