"""Owner-run provisioning on a trusted Linux/macOS computer, never CI.

Requires Python 3, JDK keytool and authenticated GitHub CLI. Private material
stays outside Git checkouts; gh receives secrets through stdin, not argv.
"""
import argparse
import base64
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys

REPO = 'keeyx666/NeXa-Dev'
NAMES = ('NEXA_RELEASE_KEYSTORE_BASE64', 'NEXA_RELEASE_STORE_PASSWORD',
         'NEXA_RELEASE_KEY_ALIAS', 'NEXA_RELEASE_KEY_PASSWORD')


def run(command, *, data=None, env=None):
    result = subprocess.run(command, input=data, capture_output=True, env=env, timeout=120)
    if result.returncode:
        raise RuntimeError(Path(command[0]).name + ' failed; check local access/configuration')
    return result.stdout


def private_file(path, data):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'wb') as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def outside_checkout(path):
    # Resolve existing ancestors, including symlinks, before checking for a checkout.
    path = path.expanduser().resolve()
    for parent in (path, *path.parents):
        if (parent / '.git').exists():
            raise ValueError('Keep the signing backup outside every Git checkout')
    return path


def key_environment(store_password, key_password):
    if not store_password or not key_password or any(c in store_password + key_password for c in '\r\n'):
        raise ValueError('Nonempty single-line passwords are required')
    return {**os.environ, 'NEXA_SETUP_STORE_PASSWORD': store_password,
            'NEXA_SETUP_KEY_PASSWORD': key_password}


def keytool_args(path, alias):
    return ['-keystore', str(path), '-alias', alias, '-storepass:env', 'NEXA_SETUP_STORE_PASSWORD']


def export_certificate(path, alias, env):
    args = keytool_args(path, alias)
    entry = run(['keytool', '-J-Duser.language=en', '-J-Duser.country=US', '-list', '-v', *args], env=env)
    if b'PrivateKeyEntry' not in entry:
        raise ValueError('Alias must identify a private key, not just a trusted certificate')
    # Validate the private-key password by producing a CSR in memory, never uploading it.
    run(['keytool', '-certreq', *args, '-keypass:env', 'NEXA_SETUP_KEY_PASSWORD'], env=env)
    return run(['keytool', '-exportcert', *args], env=env)


def current_pin():
    values = json.loads(run(['gh', 'variable', 'list', '--repo', REPO, '--json', 'name,value']))
    return next((row['value'] for row in values if row['name'] == 'NEXA_RELEASE_CERT_SHA256'), '')


def upload(payload, cert_sha256):
    if (len(payload) != 4 or any(not isinstance(value, str) or not value for value in payload)
            or not re.fullmatch('[0-9a-f]{64}', cert_sha256)):
        raise ValueError('Complete payload and a public certificate digest required')
    for name, value in zip(NAMES, payload):
        run(['gh', 'secret', 'set', name, '--repo', REPO], data=value.encode('utf-8'))
        print(name + ': configured')
    run(['gh', 'variable', 'set', 'NEXA_RELEASE_CERT_SHA256', '--repo', REPO, '--body', cert_sha256])
    listing = json.loads(run(['gh', 'secret', 'list', '--repo', REPO, '--json', 'name']))
    if not set(NAMES).issubset({item['name'] for item in listing}) or current_pin() != cert_sha256:
        raise RuntimeError('Signing metadata verification failed; inspect repository settings')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--new', action='store_true', help='Create FIRST permanent key only, not a replacement')
    mode.add_argument('--existing', type=Path, help='Reuse the ORIGINAL distribution keystore')
    parser.add_argument('--directory', type=Path, default=Path.home() / '.local/share/nexa-signing/permanent-v1')
    parser.add_argument('--alias', default='nexa-dev-release')
    parser.add_argument('--replace-secrets', action='store_true', help='Explicitly replace existing secrets with the SAME pinned key')
    options = parser.parse_args()
    try:
        if os.name != 'posix' or os.environ.get('CI') or os.environ.get('GITHUB_ACTIONS'):
            raise ValueError('Run on the owner Linux/macOS computer, not CI')
        if not all(shutil.which(tool) for tool in ('keytool', 'gh')):
            raise ValueError('Install JDK keytool and GitHub CLI; run gh auth login')
        if not options.alias or options.alias != options.alias.strip() or any(c in options.alias for c in '\r\n'):
            raise ValueError('Invalid key alias')
        existing = json.loads(run(['gh', 'secret', 'list', '--repo', REPO, '--json', 'name']))
        replacing = set(NAMES).intersection(item['name'] for item in existing)
        original_pin = current_pin()
        if options.new and original_pin:
            raise ValueError('A distribution certificate is already pinned; reuse its original keystore')
        if replacing and not options.replace_secrets:
            raise ValueError('Secrets already exist; inspect and reuse the original key before replacing')
        print('Target: ' + REPO + ' / com.nexa.dev')
        print('A different key CANNOT update an existing installation. Never uninstall to force an update.')
        confirmation = 'CREATE FIRST PERMANENT KEY' if options.new else 'REUSE ORIGINAL KEY'
        if input('Type ' + confirmation + ' to continue: ').strip() != confirmation:
            raise ValueError('Cancelled')
        if options.new:
            directory = outside_checkout(options.directory)
            directory.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            directory.mkdir(mode=0o700)
            directory.chmod(0o700)
            store = directory / 'nexa-dev-release.p12'
            password = secrets.token_urlsafe(48)
            env = key_environment(password, password)
            private_file(directory / 'credentials.json', json.dumps({
                'alias': options.alias, 'store_password': password, 'key_password': password,
            }).encode('utf-8'))
            run(['keytool', '-genkeypair', '-storetype', 'PKCS12', *keytool_args(store, options.alias),
                 '-keypass:env', 'NEXA_SETUP_KEY_PASSWORD', '-keyalg', 'RSA', '-keysize', '3072',
                 '-validity', '36500', '-dname', 'CN=NeXa Dev Distribution, O=NeXa', '-noprompt'], env=env)
            store.chmod(0o600)
            key_password = password
        else:
            store = outside_checkout(options.existing).resolve(strict=True)
            if not store.is_file() or store.stat().st_mode & 0o077:
                raise ValueError('Original keystore must be a private file (chmod 600)')
            password = getpass.getpass('Original keystore password: ')
            key_password = getpass.getpass('Original key password (Enter = keystore password): ') or password
            env = key_environment(password, key_password)
            directory = None
        data = store.read_bytes()
        if not data or len(base64.b64encode(data)) > 48 * 1024:
            raise ValueError('Keystore empty or too large for a GitHub secret')
        certificate = export_certificate(store, options.alias, env)
        pin = hashlib.sha256(certificate).hexdigest()
        if original_pin and original_pin.strip().replace(':', '').lower() != pin:
            raise ValueError('Certificate mismatch. This tool never rotates the owner signing identity')
        if directory:
            private_file(directory / 'signing-public.json', (json.dumps({
                'package': 'com.nexa.dev', 'certificate_sha256': pin, 'alias': options.alias,
            }, indent=2) + '\n').encode('utf-8'))
            print('Private backup created in: ' + str(directory))
            print('Copy this entire directory to encrypted OFFLINE storage before continuing.')
            if input('Type BACKUP VERIFIED after checking your private backup: ').strip() != 'BACKUP VERIFIED':
                raise ValueError('Stopped before upload; reuse the existing key next time')
        print('Public certificate SHA-256: ' + pin)
        upload((base64.b64encode(data).decode('ascii'), password, options.alias, key_password), pin)
        print('Signing names and public pin verified. Secret values cannot be read back. Build require_signed=true.')
    except (ValueError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        print('STOP: inspect repository state before another write. Keep the local backup; never regenerate blindly.', file=sys.stderr)
        return 1
    except (OSError, subprocess.SubprocessError, EOFError, KeyboardInterrupt):
        print('Provisioning interrupted. Inspect secret NAMES and public pin; keep the backup and original key. No automatic retry.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
