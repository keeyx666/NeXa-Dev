"""Owner-only NeXa Dev runtime. Importing this module does not start a service."""
import os
import re

from .dev_access import DevGateway
from .jobs import Jobs
from .operations import with_health
from .session import SessionVerifier
from .xemarux import Xemarux


class GatewayRuntime:
    def __init__(self, *, owner_subject, verifier, provider, jobs, policy_models=None):
        self.owner_subject = owner_subject
        self.verifier = verifier
        self.provider = provider
        self.jobs = jobs
        self.gateway = DevGateway(
            jobs,
            owner_subject=owner_subject,
            authenticate=self._authenticate_owner,
            active_models=provider.active_models,
            public_allows=lambda subject, model: False,
            stream=provider.stream,
        )
        app = self.gateway
        self.public_policy = None
        if policy_models is not None:
            from .public_policy import PublicPolicy, with_public_policy
            self.public_policy = PublicPolicy(jobs, policy_models)
            app = with_public_policy(app, self.public_policy, authorize=self._authenticate_owner)
        self.application = with_health(app, jobs.path)

    def _authenticate_owner(self, token):
        subject = self.verifier.authenticate_owner(token)
        return subject if subject == self.owner_subject else None

    def run_one(self, *, lease_seconds=120):
        return self.gateway.run_one(self.provider.generate, lease_seconds=lease_seconds)


def _required(environ, name):
    value = environ.get(name)
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise RuntimeError(name + ' is required')
    return value


def _optional_int(environ, name, default, minimum, maximum):
    value = environ.get(name)
    if value is None:
        return default
    if not re.fullmatch(r'[0-9]{1,5}', value):
        raise RuntimeError(name + ' must be a decimal integer')
    number = int(value)
    if not minimum <= number <= maximum:
        raise RuntimeError(name + ' is outside the allowed range')
    return number


def create_runtime(environ=None):
    """Build the HTTP and worker components from server-only configuration."""
    environ = os.environ if environ is None else environ
    owner = _required(environ, 'NEXA_OWNER_SUBJECT')
    if len(owner) > 256 or not owner.isprintable():
        raise RuntimeError('NEXA_OWNER_SUBJECT is invalid')
    verifier = SessionVerifier(_required(environ, 'NEXA_SESSION_SECRET'))
    raw_models = _required(environ, 'NEXA_APPROVED_MODELS')
    models = sorted({item.strip() for item in raw_models.split(',') if item.strip()})
    if not models:
        raise RuntimeError('NEXA_APPROVED_MODELS is required')
    flag = environ.get('NEXA_OWNER_POLICY', '0')
    if flag not in ('0', '1'):
        raise RuntimeError('NEXA_OWNER_POLICY must be 0 or 1')
    provider = Xemarux(_required(environ, 'XEMARUX_API_KEY'), models)
    database = _required(environ, 'NEXA_JOBS_DB')
    if not os.path.isabs(database):
        raise RuntimeError('NEXA_JOBS_DB must be an absolute file path')
    max_active = _optional_int(environ, 'NEXA_MAX_ACTIVE_JOBS', 64, 1, 10000)
    return GatewayRuntime(owner_subject=owner, verifier=verifier, provider=provider,
                          jobs=Jobs(database, max_active=max_active),
                          policy_models=models if flag == '1' else None)


def create_application():
    """Factory for the host's WSGI server after configuration is injected."""
    return create_runtime().application
