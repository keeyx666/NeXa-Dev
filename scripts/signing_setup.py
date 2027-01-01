"""Owner-run provisioning on trusted Linux/macOS or Android Termux, never CI.

Requires Python 3, JDK keytool and authenticated GitHub CLI. Private material
stays outside Git checkouts; gh receives secrets through stdin, not argv.
"""
import argparse
import base64
import getpass
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tarfile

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


def encrypted_backup(destination, store_data, alias, store_password, key_password, pin):
    """Create and decrypt-verify an age passphrase-encrypted archive; plaintext stays in memory."""
    destination = outside_checkout(destination)
    if destination.exists() or not destination.parent.is_dir():
        raise ValueError('Choose a new backup filename in an existing directory')
    if not shutil.which('age'):
        raise ValueError('Install age to create an encrypted backup')
    if not sys.stdin.isatty():
        raise ValueError('Encrypted backup requires an interactive terminal')
    credentials = json.dumps({
        'alias': alias, 'store_password': store_password, 'key_password': key_password,
    }).encode('utf-8')
    metadata = (json.dumps({
        'package': 'com.nexa.dev', 'certificate_sha256': pin, 'alias': alias,
    }, indent=2) + '\n').encode('utf-8')
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode='w', format=tarfile.USTAR_FORMAT) as tar:
        for name, content in [('nexa-dev-release.p12', store_data),
                              ('credentials.json', credentials), ('signing-public.json', metadata)]:
            info = tarfile.TarInfo(name)
            info.size = len(content)
            info.mode = 0o600
            tar.addfile(info, io.BytesIO(content))
    plaintext = archive.getvalue()
    print('Create a separate backup passphrase at the age prompt. Save it securely; never send it in chat.', flush=True)
    # Let age interact with /dev/tty. Never pass the passphrase through argv or environment.
    encrypted = subprocess.run(['age', '-p'], input=plaintext, stdout=subprocess.PIPE,
                               check=True, timeout=600).stdout
    if not encrypted.startswith(b'age-encryption.org/v1\n'):
        raise ValueError('age did not produce a valid encrypted backup')
    private_file(destination, encrypted)
    print('Re-enter the backup passphrase to verify decryption.', flush=True)
    verified = subprocess.run(['age', '-d', str(destination)], stdout=subprocess.PIPE,
                              check=True, timeout=600).stdout
    if verified != plaintext:
        raise ValueError('Encrypted backup verification failed; no Secrets uploaded')
    print('Verified encrypted backup: ' + str(destination))


def load_local_key(directory):
    directory = outside_checkout(directory).resolve(strict=True)
    store = directory / 'nexa-dev-release.p12'
    credentials = directory / 'credentials.json'
    if not directory.is_dir() or directory.stat().st_mode & 0o077:
        raise ValueError('Local signing directory must be private (chmod 700)')
    for path in (store, credentials):
        if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
            raise ValueError('Local signing material must be a private regular file (chmod 600)')
    saved = json.loads(credentials.read_text(encoding='utf-8'))
    if not isinstance(saved, dict) or any(not isinstance(saved.get(k), str) or not saved[k]
                                          for k in ('alias', 'store_password', 'key_password')):
        raise ValueError('Incomplete local signing credentials')
    return store, saved['alias'], saved['store_password'], saved['key_password']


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
    mode.add_argument('--resume', action='store_true', help='Reuse a key and credentials already saved in --directory')
    mode.add_argument('--status', action='store_true', help='Read-only: report which signing secrets and pin are set, then exit')
    parser.add_argument('--directory', type=Path, default=Path.home() / '.local/share/nexa-signing/permanent-v1')
    parser.add_argument('--alias', default='nexa-dev-release')
    parser.add_argument('--replace-secrets', action='store_true', help='Explicitly replace existing secrets with the SAME pinned key')
    parser.add_argument('--encrypted-backup', type=Path, help='Create and verify a new age-encrypted recovery archive before upload')
    options = parser.parse_args()
    try:
        if os.name != 'posix' or os.environ.get('CI') or os.environ.get('GITHUB_ACTIONS'):
            raise ValueError('Run on the owner Linux/macOS computer or trusted Android Termux, not CI')
        if not all(shutil.which(tool) for tool in ('keytool', 'gh')):
            raise ValueError('Install JDK keytool and GitHub CLI; run gh auth login')
        if options.encrypted_backup:
            backup = outside_checkout(options.encrypted_backup)
            if backup.exists() or not backup.parent.is_dir() or not shutil.which('age') or not sys.stdin.isatty():
                raise ValueError('A new writable backup filename, age and interactive terminal are required')
        existing = json.loads(run(['gh', 'secret', 'list', '--repo', REPO, '--json', 'name']))
        if options.status:
            present = {item['name'] for item in existing}
            for name in NAMES:
                print(name + ': ' + ('configured' if name in present else 'MISSING'))
            pin = current_pin()
            print('NEXA_RELEASE_CERT_SHA256: ' + (pin if pin else 'MISSING'))
            complete = all(name in present for name in NAMES) and bool(pin)
            print('status: ' + ('READY (signed release possible)' if complete else 'NOT READY'))
            return 0 if complete else 1
        replacing = set(NAMES).intersection(item['name'] for item in existing)
        original_pin = current_pin()
        if options.new and (original_pin or replacing):
            raise ValueError('Signing metadata already exists; reuse the original keystore, even after a partial upload')
        if replacing and not options.replace_secrets:
            raise ValueError('Secrets already exist; inspect and reuse the original key before replacing')
        if options.resume:
            store, options.alias, password, key_password = load_local_key(options.directory)
        if not options.alias or options.alias != options.alias.strip() or any(c in options.alias for c in '\r\n'):
            raise ValueError('Invalid key alias')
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
        elif options.existing:
            store = outside_checkout(options.existing).resolve(strict=True)
            if not store.is_file() or store.stat().st_mode & 0o077:
                raise ValueError('Original keystore must be a private file (chmod 600)')
            password = getpass.getpass('Original keystore password: ')
            key_password = getpass.getpass('Original key password (Enter = keystore password): ') or password
            env = key_environment(password, key_password)
            directory = None
        else:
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
        if options.encrypted_backup:
            encrypted_backup(options.encrypted_backup, data, options.alias, password, key_password, pin)
            print('Copy the encrypted archive to a separate trusted device/offline storage. Keep its passphrase separately.')
        elif directory or options.resume:
            print('Copy the private signing directory to encrypted OFFLINE storage before continuing.')
        if directory or options.resume or options.encrypted_backup:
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

