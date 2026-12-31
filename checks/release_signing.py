"""Prepare owner-provided signing material; never generate a distribution key in CI."""
import argparse
import base64
import binascii
import os
from pathlib import Path
import re

SECRET_NAMES = ('KEYSTORE_B64', 'STORE_PASSWORD', 'KEY_ALIAS', 'KEY_PASSWORD')


def fingerprint(value):
    if not isinstance(value, str):
        raise ValueError('Expected a public SHA-256 certificate fingerprint')
    value = value.strip().replace(':', '').lower()
    if not re.fullmatch('[0-9a-f]{64}', value, re.ASCII):
        raise ValueError('Expected a public SHA-256 certificate fingerprint')
    return value


def prepare(environ, *, require_signed=False):
    values = [environ.get(key, '') for key in SECRET_NAMES]
    count = sum(bool(value) for value in values)
    if count not in (0, 4):
        raise ValueError('Incomplete signing secrets; no fallback is permitted')
    if count == 0:
        # After the owner pins an identity, loss of secrets is an error even on
        # push. Never silently downgrade an established release path to unsigned.
        if require_signed or environ.get('EXPECTED_CERT_SHA256', ''):
            raise ValueError('Installable or pinned release requires all four NEXA_RELEASE_* secrets')
        return False
    fingerprint(environ.get('EXPECTED_CERT_SHA256', ''))
    if len(values[0]) > 128 * 1024:
        raise ValueError('Signing keystore exceeds the supported secret size')
    try:
        data = base64.b64decode(values[0], validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError('Invalid signing keystore encoding') from error
    if not data or len(data) > 65536:
        raise ValueError('Invalid signing keystore size')
    if any('\n' in value or '\r' in value for value in values[1:]):
        raise ValueError('Signing credentials must not contain line breaks')
    directory = Path(environ['RUNNER_TEMP']) / 'nexa-release-signing'
    directory.mkdir(mode=0o700)
    directory.chmod(0o700)
    path = directory / 'distribution.keystore'
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'wb') as handle:
        handle.write(data)
    with open(environ['GITHUB_ENV'], 'a', encoding='utf-8') as output:
        output.write('NEXA_RELEASE_STORE_FILE=' + str(path) + '\n')
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-signed', action='store_true')
    options = parser.parse_args()
    try:
        signed = prepare(os.environ, require_signed=options.require_signed)
    except (ValueError, OSError, KeyError):
        parser.exit(1, 'Signing preflight failed. Check completeness, Base64 encoding and public certificate pin; secret values are never printed.\n')
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
        output.write('signed=' + str(signed).lower() + '\n')
    print('Owner distribution key prepared.' if signed else
          '::warning::UNSIGNED build only: not installable. No debug or temporary distribution signing fallback.')


if __name__ == '__main__':
    main()
