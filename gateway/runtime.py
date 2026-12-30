"""Production-shaped NeXa Dev gateway wiring.

This module deliberately has no module-level app that silently starts in CI.
The host must call ``create_runtime(os.environ)`` after injecting secrets from
its secret manager, then expose ``runtime.application`` through a TLS WSGI
server and run ``runtime.run_one`` in a separate worker process.
"""
import os

from .dev_access import DevGateway
from .jobs import Jobs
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
            authenticate=verifier.authenticate_owner,
            active_models=provider.active_models,
            public_allows=lambda subject, model: False,
            stream=provider.stream,
        )
        self.application = self.gateway

    def run_one(self, *, lease_seconds=120):
        return self.gateway.run_one(self.provider.generate, lease_seconds=lease_seconds)


def _required(environ, name):
    value = environ.get(name)
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise RuntimeError(name + " is required")
    return value


def _approved_models(environ):
    raw = _required(environ, "NEXA_APPROVED_MODELS")
    values = sorted({item.strip() for item in raw.split(",") if item.strip()})
    if not values:
        raise RuntimeError("NEXA_APPROVED_MODELS is required")
    return values


def create_runtime(environ=None):
    """Build one gateway instance from server environment and secret-manager values."""
    environ = os.environ if environ is None else environ
    owner = _required(environ, "NEXA_OWNER_SUBJECT")
    verifier = SessionVerifier(_required(environ, "NEXA_SESSION_SECRET"))
    provider = Xemarux(_required(environ, "XEMARUX_API_KEY"), _approved_models(environ))
    database = _required(environ, "NEXA_JOBS_DB")
    return GatewayRuntime(owner_subject=owner, verifier=verifier,
                          provider=provider, jobs=Jobs(database))
