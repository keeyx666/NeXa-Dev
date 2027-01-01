"""Short-lived signed sessions for use only by a trusted NeXa control plane."""
import base64
import hashlib
import hmac
import re
import time


_TOKEN_CHARS = frozenset('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-')
# fullmatch already anchors both ends. Do not append a literal backslash-Z.
_SCOPE = re.compile('[a-z][a-z0-9:_-]{1,63}', re.ASCII)
# Canonical positive epoch seconds. A deterministic test clock may be near epoch zero.
_EXPIRY = re.compile('[1-9][0-9]{0,11}', re.ASCII)
# Device identifiers are opaque, bounded and URL-safe.
_DEVICE = re.compile('[A-Za-z0-9_-]{1,64}', re.ASCII)


def _subject(value):
    return (isinstance(value, str) and 1 <= len(value) <= 256
            and value.strip() == value and value.isprintable())


def _encoded(value):
    return base64.urlsafe_b64encode(value).rstrip(b'=').decode('ascii')


def _decoded(value):
    if not value or any(char not in _TOKEN_CHARS for char in value):
        raise ValueError('Invalid token encoding')
    padded = value + '=' * (-len(value) % 4)
    raw = base64.urlsafe_b64decode(padded.encode('ascii'))
    if _encoded(raw) != value:
        raise ValueError('Non-canonical token encoding')
    return raw


class SessionVerifier:
    """Verify compact HMAC sessions. Never expose issue() as an HTTP endpoint.

    Token layout (v2, with a device identifier):

        v2.<subject>.<scopes>.<expiry>.<device>.<signature>

    The v1 layout (without a device) is still accepted so existing operator
    sessions keep working. A verifier may be given a revocation store; when it
    is present, a revoked token or device is rejected on the next request.
    """

    def __init__(self, secret, *, now=time.time, max_lifetime=86400, revocations=None):
        if isinstance(secret, str):
            secret = secret.encode('utf-8')
        if not isinstance(secret, bytes) or len(secret) < 32:
            raise ValueError('NEXA_SESSION_SECRET must contain at least 32 bytes')
        if not callable(now) or type(max_lifetime) is not int or not 60 <= max_lifetime <= 86400:
            raise ValueError('Invalid session clock or lifetime')
        if revocations is not None and not callable(getattr(revocations, 'is_token_revoked', None)):
            raise ValueError('Expected a revocation store')
        self._secret = secret
        self._now = now
        self._max_lifetime = max_lifetime
        self._revocations = revocations

    def issue(self, subject, scopes, *, ttl=3600, device=None):
        """Issue a token for an already authenticated control-plane session."""
        if not _subject(subject) or not isinstance(scopes, (set, frozenset, list, tuple)):
            raise ValueError('Invalid session subject or scopes')
        if type(ttl) is not int or not 60 <= ttl <= self._max_lifetime:
            raise ValueError('Invalid session lifetime')
        if not scopes or not all(isinstance(scope, str) and _SCOPE.fullmatch(scope) for scope in scopes):
            raise ValueError('Invalid session scope')
        if device is not None and not (isinstance(device, str) and _DEVICE.fullmatch(device)):
            raise ValueError('Invalid device identifier')
        expires = str(int(self._now()) + ttl)
        if not _EXPIRY.fullmatch(expires):
            raise ValueError('Invalid session expiry')
        parts = ['v2', _encoded(subject.encode('utf-8')),
                 _encoded(' '.join(sorted(set(scopes))).encode('ascii')), expires]
        if device is not None:
            parts.append(_encoded(device.encode('ascii')))
        body = '.'.join(parts)
        if len(body) + 65 > 4096:
            raise ValueError('Session is too large')
        signature = hmac.new(self._secret, body.encode('ascii'), hashlib.sha256).hexdigest()
        return body + '.' + signature

    def _verify(self, token, required=None):
        if (not isinstance(token, str) or not 32 <= len(token) <= 4096
                or any(char not in _TOKEN_CHARS for char in token)):
            return None
        parts = token.split('.')
        if len(parts) not in (5, 6) or parts[0] not in ('v1', 'v2'):
            return None
        if not _EXPIRY.fullmatch(parts[3]):
            return None
        body = '.'.join(parts[:-1])
        expected = hmac.new(self._secret, body.encode('ascii'), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, parts[-1]):
            return None
        try:
            subject = _decoded(parts[1]).decode('utf-8')
            scopes = _decoded(parts[2]).decode('ascii').split(' ')
            expires = int(parts[3])
            device = _decoded(parts[4]).decode('ascii') if len(parts) == 6 else None
        except (ValueError, UnicodeError):
            return None
        now = int(self._now())
        if (not _subject(subject) or len(set(scopes)) != len(scopes)
                or not all(_SCOPE.fullmatch(scope) for scope in scopes)
                or not now < expires <= now + self._max_lifetime):
            return None
        if device is not None and not _DEVICE.fullmatch(device):
            return None
        if required is not None and required not in scopes:
            return None
        if self._revocations is not None:
            if self._revocations.is_token_revoked(parts[-1]):
                return None
            if device is not None and self._revocations.is_device_revoked(device):
                return None
        return subject

    def authenticate(self, token):
        return self._verify(token)

    def authenticate_owner(self, token):
        return self._verify(token, 'owner')

    def device_of(self, token):
        """Return the device identifier of a valid token, or None."""
        if self._verify(token) is None:
            return None
        parts = token.split('.')
        if len(parts) != 6:
            return None
        try:
            return _decoded(parts[4]).decode('ascii')
        except (ValueError, UnicodeError):
            return None

    def token_id(self, token):
        """Return the public signature of a token, used as its revocation key."""
        if not isinstance(token, str):
            return None
        parts = token.split('.')
        if len(parts) not in (5, 6):
            return None
        return parts[-1]
