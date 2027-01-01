"""Verify the actual release APK rather than trusting its filename or Gradle task."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import zipfile

from release_signing import fingerprint


def command(*args, allow_failure=False):
    result = subprocess.run([str(arg) for arg in args], capture_output=True, text=True, timeout=90)
    if result.returncode and not allow_failure:
        raise RuntimeError(f'{Path(str(args[0])).name} failed: {result.stdout}\n{result.stderr}')
    return result


def application_flags(xmltree):
    lines = xmltree.splitlines()
    for index, line in enumerate(lines):
        if re.match(r'\s*E: application(?:\s|$)', line):
            flags = {}
            for attribute in lines[index + 1:]:
                if attribute.lstrip().startswith('E:'):
                    break
                match = re.search(r'A: android:(\w+)\([^)]*\)=\(type 0x12\)0x([0-9a-fA-F]+)', attribute)
                if match:
                    flags[match[1]] = int(match[2], 16) != 0
            return flags
    raise ValueError('Application element missing from compiled manifest')


def verify_manifest(badging, xmltree):
    expected = (
        "package: name='com.nexa.dev' ", "application-label:'NeXa Dev'",
        "sdkVersion:'26'", "targetSdkVersion:'35'",
        "launchable-activity: name='com.nexa.dev.ChatActivity'",
    )
    for item in expected:
        if item not in badging:
            raise ValueError('Release APK metadata mismatch: ' + item)
    flags = application_flags(xmltree)
    if 'application-debuggable' in badging:
        raise ValueError('APK is debuggable')
    for key in ('debuggable', 'testOnly', 'usesCleartextTraffic'):
        if flags.get(key, False):
            raise ValueError('Unsafe release application flag: ' + key)
    if flags.get('allowBackup') is not False:
        raise ValueError('Release must explicitly disable backup')
    if flags.get('usesCleartextTraffic') is not False:
        raise ValueError('Release must explicitly disable cleartext')
    return flags


def verify_signer(report, expected):
    pin = fingerprint(expected)
    if any(value in report.casefold() for value in ('android debug', 'ci qa only', 'qa-only')):
        raise ValueError('Test/debug certificate must not sign a distribution release')
    digests = re.findall(r'^Signer #[0-9]+ certificate SHA-256 digest: ([0-9a-fA-F:]+)\s*$', report, re.MULTILINE)
    if len(digests) != 1 or fingerprint(digests[0]) != pin:
        raise ValueError('APK signer does not match the single pinned owner certificate')
    if not re.search(r'^Verified using v2 scheme .*: true\s*$', report, re.MULTILINE):
        raise ValueError('APK Signature Scheme v2 is required for API 26 distribution')
    return pin


def contains_signature(apk):
    with zipfile.ZipFile(apk) as archive:
        if archive.testzip() is not None:
            raise ValueError('Corrupt APK ZIP entry')
        if any(re.fullmatch(r'META-INF/[^/]+\.(RSA|DSA|EC|SF)', name, re.IGNORECASE)
               for name in archive.namelist()):
            return True
    data = Path(apk).read_bytes()
    end = data.rfind(b'PK\x05\x06', max(0, len(data) - 65557))
    if end < 0 or end + 22 > len(data):
        raise ValueError('APK ZIP footer missing')
    comment_length = struct.unpack_from('<H', data, end + 20)[0]
    if end + 22 + comment_length != len(data):
        raise ValueError('Invalid APK ZIP footer')
    central = struct.unpack_from('<I', data, end + 16)[0]
    if central > end:
        raise ValueError('Invalid APK central directory')
    return central >= 16 and data[central - 16:central] == b'APK Sig Block 42'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apk', type=Path, required=True)
    parser.add_argument('--tools', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--signed', choices=('true', 'false'), required=True)
    parser.add_argument('--expected-cert-sha256', default=os.environ.get('EXPECTED_CERT_SHA256', ''))
    options = parser.parse_args()
    options.out.mkdir(parents=True, exist_ok=True)
    badging = command(options.tools / 'aapt', 'dump', 'badging', options.apk).stdout
    xmltree = command(options.tools / 'aapt', 'dump', 'xmltree', options.apk, 'AndroidManifest.xml').stdout
    flags = verify_manifest(badging, xmltree)
    command(options.tools / 'zipalign', '-c', '-P', '16', '4', options.apk)
    signed = options.signed == 'true'
    if contains_signature(options.apk) != signed:
        raise ValueError('Release signing state differs from expected state')
    verification = command(options.tools / 'apksigner', 'verify', '--verbose', '--print-certs',
                           options.apk, allow_failure=not signed)
    pin = None
    if signed:
        pin = verify_signer(verification.stdout, options.expected_cert_sha256)
        (options.out / 'signer-public.txt').write_text(verification.stdout, encoding='utf-8')
    elif verification.returncode == 0:
        raise ValueError('Unsigned artifact unexpectedly passes signature verification')
    status = 'SIGNED_RELEASE' if signed else 'UNSIGNED_RELEASE_NOT_INSTALLABLE'
    (options.out / 'badging.txt').write_text(badging, encoding='utf-8')
    (options.out / 'manifest.txt').write_text(xmltree, encoding='utf-8')
    (options.out / 'signing-status.txt').write_text(status + '\n', encoding='utf-8')
    metadata = {'package': 'com.nexa.dev', 'variant': 'release', 'signing': status,
                'certificate_sha256': pin, 'application_flags': flags,
                'apk_sha256': hashlib.sha256(options.apk.read_bytes()).hexdigest()}
    (options.out / 'release-verification.json').write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(metadata, indent=2), flush=True)


if __name__ == '__main__':
    main()
