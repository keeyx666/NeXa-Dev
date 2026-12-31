"""Trusted HOST OPERATOR bootstrap, never an HTTP login or an APK token issuer.

Run interactively over an authenticated admin shell on the host. Session output
is a new private file, never stdout. The existing server secret is not rotated.
"""
import argparse
import os
from pathlib import Path
import stat
import sys

from .session import SessionVerifier, _subject


def issue_private_owner_session(environ, destination, *, ttl=900):
    owner = environ.get('NEXA_OWNER_SUBJECT')
    if not _subject(owner) or type(ttl) is not int or not 60 <= ttl <= 3600:
        raise ValueError('Invalid owner or session lifetime')
    secret = environ.get('NEXA_SESSION_SECRET')
    if not isinstance(secret, str) or secret != secret.strip():
        raise ValueError('Server session secret is required')
    destination = Path(destination).expanduser()
    if not destination.is_absolute() or destination.parent.is_symlink():
        raise ValueError('Use an absolute private path with a nonsymlink parent')
    parent = destination.parent.stat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid() or parent.st_mode & 0o077:
        raise PermissionError('Output parent must be owned by this operator with mode 0700')
    token = SessionVerifier(secret).issue(owner, ['owner'], ttl=ttl)
    # No overwrite or symlink following. Publish once and do not retry on ambiguous I/O.
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'wb') as output:
        os.fchmod(output.fileno(), 0o600)
        output.write((token + '\n').encode('ascii'))
        output.flush()
        os.fsync(output.fileno())
    directory = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--ttl', type=int, default=900)
    options = parser.parse_args()
    if (os.name != 'posix' or not sys.stdin.isatty() or not sys.stdout.isatty()
            or os.environ.get('CI') or os.environ.get('GITHUB_ACTIONS')):
        parser.exit(1, 'Run interactively in the trusted host operator shell, not CI or a pipeline.\n')
    print('Owner administration session: short-lived, full owner privileges. Keep the output file private.')
    try:
        if input('Type ISSUE OWNER SESSION to continue: ').strip() != 'ISSUE OWNER SESSION':
            return 1
        issue_private_owner_session(os.environ, options.output, ttl=options.ttl)
    except (OSError, ValueError, EOFError, KeyboardInterrupt):
        parser.exit(1, 'Session issuance stopped. Inspect the private output path before any retry. No token or server secret was logged.\n')
    print('Private session file created. Transfer only through an approved confidential channel; remove it after use.')
    print('This is operator bootstrap, not a deployed account login or production acceptance test.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
