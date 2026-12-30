"""Short-lived signed sessions verified only at the NeXa gateway.

The token is issued by a trusted control plane. APKs never receive the signing
secret and the verifier never calls the provider.
"""
import base64
import hashlib
import hmac
import re
import time


_TOKEN_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-")
_SCOPE = re.compile(r"[a-z][a-z0-9:_-]{1,63}\\Z", re.ASCII)


def _subject(value):
    return isinstance(value, str) and 1 <= len(value) <= 256 and value.strip() == value


def _encoded(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _decoded(value):
    if not value or any(char not in _TOKEN_CHARS for char in value):
        raise ValueError("Invalid token encoding")
    padded = value + "=" * (-len(value) % 4)
    raw = base64.urlsafe_b64decode(padded.encode("ascii"))
    if _encoded(raw) != value:
        raise ValueError("Non-canonical token encoding")
    return raw


class SessionVerifier:
    """Verifies compact HMAC sessions; it does not mint sessions over HTTP."""

    def __init__(self, secret, *, now=time.time, max_lifetime=86400):
        if isinstance(secret, str):
            secret = secret.encode("utf-8")
        if not isinstance(secret, bytes) or len(secret) < 32:
            raise ValueError("NEXA_SESSION_SECRET must contain at least 32 bytes")
        if not callable(now) or not 60 <= max_lifetime <= 86400:
            raise ValueError("Invalid session clock or lifetime")
        self._secret = secret
        self._now = now
        self._max_lifetime = max_lifetime

    def issue(self, subject, scopes, *, ttl=3600):
        """Issue a token for an already authenticated control-plane session."""
        if not _subject(subject) or not isinstance(scopes, (set, frozenset, list, tuple)):
            raise ValueError("Invalid session subject or scopes")
        if not 60 <= ttl <= self._max_lifetime:
            raise ValueError("Invalid session lifetime")
        normalized = sorted(set(scopes))
        if not normalized or not all(isinstance(scope, str) and _SCOPE.fullmatch(scope) for scope in normalized):
            raise ValueError("Invalid session scope")
        expires = int(self._now()) + ttl
        body = ".".join(("v1", _encoded(subject.encode("utf-8")),
                         _encoded(" ".join(normalized).encode("ascii")), str(expires)))
        signature = hmac.new(self._secret, body.encode("ascii"), hashlib.sha256).hexdigest()
        return body + "." + signature

    def _verify(self, token, required=None):
        if (not isinstance(token, str) or not 32 <= len(token) <= 4096
                or any(char not in _TOKEN_CHARS for char in token)):
            return None
        parts = token.split(".")
        if len(parts) != 5 or parts[0] != "v1" or not re.fullmatch(r"[0-9]{10,12}", parts[3], re.ASCII):
            return None
        body = ".".join(parts[:4])
        expected = hmac.new(self._secret, body.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, parts[4]):
            return None
        try:
            subject = _decoded(parts[1]).decode("utf-8")
            scopes = _decoded(parts[2]).decode("ascii").split(" ")
            expires = int(parts[3])
        except (ValueError, UnicodeError):
            return None
        now = int(self._now())
        if (not _subject(subject) or not scopes or len(set(scopes)) != len(scopes)
                or not all(_SCOPE.fullmatch(scope) for scope in scopes)
                or expires <= now or expires > now + self._max_lifetime):
            return None
        if required is not None and required not in scopes:
            return None
        return subject

    def authenticate(self, token):
        return self._verify(token)

    def authenticate_owner(self, token):
        return self._verify(token, "owner")
