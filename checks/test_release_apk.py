import struct
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile

from release_apk import application_flags, contains_signature, verify_manifest

BADGING = """package: name='com.nexa.dev' versionCode='1'
sdkVersion:'26'
targetSdkVersion:'35'
application-label:'NeXa Dev'
launchable-activity: name='com.nexa.dev.ChatActivity'
"""
MANIFEST = """E: manifest (line=1)
  E: application (line=3)
    A: android:allowBackup(0x01010280)=(type 0x12)0x0
    A: android:usesCleartextTraffic(0x010104ec)=(type 0x12)0x0
    E: activity (line=4)
      A: android:exported(0x01010010)=(type 0x12)0xffffffff
"""


class ReleaseApkTests(unittest.TestCase):
    def test_safe_manifest(self):
        flags = verify_manifest(BADGING, MANIFEST)
        self.assertFalse(flags['allowBackup'])
        self.assertNotIn('exported', flags)

    def test_debuggable_rejected(self):
        unsafe = MANIFEST.replace('    E: activity',
            '    A: android:debuggable(0x0101000f)=(type 0x12)0xffffffff\n    E: activity')
        with self.assertRaises(ValueError):
            verify_manifest(BADGING, unsafe)
        with self.assertRaises(ValueError):
            verify_manifest(BADGING + 'application-debuggable\n', MANIFEST)

    def test_test_only_rejected(self):
        unsafe = MANIFEST.replace('    E: activity',
            '    A: android:testOnly(0x01010272)=(type 0x12)0xffffffff\n    E: activity')
        with self.assertRaises(ValueError):
            verify_manifest(BADGING, unsafe)

    def test_cleartext_or_backup_rejected(self):
        for flag in ('usesCleartextTraffic', 'allowBackup'):
            line = next(line for line in MANIFEST.splitlines() if 'android:' + flag in line)
            changed = line.replace('(type 0x12)0x0', '(type 0x12)0xffffffff')
            with self.subTest(flag=flag), self.assertRaises(ValueError):
                verify_manifest(BADGING, MANIFEST.replace(line, changed))

    def test_wrong_package_rejected(self):
        with self.assertRaises(ValueError):
            verify_manifest(BADGING.replace('com.nexa.dev', 'com.nexa.dev.fixture'), MANIFEST)

    def test_missing_manifest_rejected(self):
        with self.assertRaises(ValueError):
            application_flags('E: manifest')
        with self.assertRaises(ValueError):
            verify_manifest(BADGING, 'E: application\n')

    def test_unsigned_and_v1_signed_zip(self):
        with TemporaryDirectory() as folder:
            apk = Path(folder) / 'fixture.apk'
            with zipfile.ZipFile(apk, 'w') as archive:
                archive.writestr('AndroidManifest.xml', b'fixture')
            self.assertFalse(contains_signature(apk))
            with zipfile.ZipFile(apk, 'a') as archive:
                archive.writestr('META-INF/CERT.RSA', b'fixture signature')
            self.assertTrue(contains_signature(apk))

    def test_apk_signing_block_detected(self):
        with TemporaryDirectory() as folder:
            apk = Path(folder) / 'fixture.apk'
            with zipfile.ZipFile(apk, 'w') as archive:
                archive.writestr('AndroidManifest.xml', b'fixture')
            data = apk.read_bytes()
            end = data.rfind(b'PK\x05\x06')
            central = struct.unpack_from('<I', data, end + 16)[0]
            block = struct.pack('<Q', 24) + struct.pack('<Q', 24) + b'APK Sig Block 42'
            changed = bytearray(data[:central] + block + data[central:])
            struct.pack_into('<I', changed, end + len(block) + 16, central + len(block))
            apk.write_bytes(changed)
            self.assertTrue(contains_signature(apk))


if __name__ == '__main__':
    unittest.main()
