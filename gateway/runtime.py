"""Owner-only NeXa Dev runtime. Importing this module does not start a service."""
import os

from .dev_access import DevGateway
from .jobs import Jobs
from .operations import with_health
from .session import SessionVerifier
from .xemarux import Xemarux


class GatewayRuntime:
    def __init__(self, *, owner_subject, verifier, provider, jobs):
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
        self.application = with_health(self.gateway, jobs.path)

    def _authenticate_owner(self, token):
        # An owner scope alone is not enough for this single-account service.
        subject = self.verifier.authenticate_owner(token)
        return subject if subject == self.owner_subject else None

    def run_one(self, *, lease_seconds=120):
        return self.gateway.run_one(self.provider.generate, lease_seconds=lease_seconds)


def _required(environ, name):
    value = environ.get(name)
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise RuntimeError(name + ' is required')
    return value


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
    provider = Xemarux(_required(environ, 'XEMARUX_API_KEY'), models)
    database = _required(environ, 'NEXA_JOBS_DB')
    # Jobs opens separate connections. An in-memory or CWD-relative database
    # cannot reliably be shared by the HTTP and worker processes.
    if not os.path.isabs(database):
        raise RuntimeError('NEXA_JOBS_DB must be an absolute file path')
    return GatewayRuntime(owner_subject=owner, verifier=verifier,
                          provider=provider, jobs=Jobs(database))


def create_application():
    """Factory for the host's WSGI server after configuration is injected."""
    return create_runtime().application
