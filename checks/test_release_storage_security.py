from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
ANDROID = "{http://schemas.android.com/apk/res/android}"


class StorageSecurityContractTests(unittest.TestCase):
    def test_manifest_disables_backup_and_cleartext_and_limits_exported_components(self):
        application = ET.parse(APP / "src/main/AndroidManifest.xml").getroot().find("application")
        self.assertEqual("false", application.attrib[ANDROID + "allowBackup"])
        self.assertEqual("false", application.attrib[ANDROID + "usesCleartextTraffic"])
        self.assertEqual("false", application.attrib[ANDROID + "directBootAware"])
        self.assertEqual("@xml/backup_rules", application.attrib[ANDROID + "fullBackupContent"])
        self.assertEqual("@xml/data_extraction_rules", application.attrib[ANDROID + "dataExtractionRules"])
        exported = [child for child in application if child.attrib.get(ANDROID + "exported") == "true"]
        self.assertEqual([".ChatActivity"], [child.attrib[ANDROID + "name"] for child in exported])
        actions = {e.attrib[ANDROID + "name"] for e in exported[0].findall("intent-filter/action")}
        categories = {e.attrib[ANDROID + "name"] for e in exported[0].findall("intent-filter/category")}
        self.assertIn("android.intent.action.MAIN", actions)
        self.assertIn("android.intent.category.LAUNCHER", categories)

    def test_backup_exclusions_cover_cloud_transfer_and_old_android(self):
        rules = APP / "src/main/res/xml"
        domains = {"root", "file", "database", "sharedpref", "external", "device_root",
                   "device_file", "device_database", "device_sharedpref"}
        extract = ET.parse(rules / "data_extraction_rules.xml").getroot()
        legacy = ET.parse(rules / "backup_rules.xml").getroot()
        for node in (extract.find("cloud-backup"), extract.find("device-transfer"), legacy):
            self.assertEqual(domains, {e.attrib["domain"] for e in node.findall("exclude") if e.attrib["path"] == "."})

    def test_owner_console_is_gated_by_device_verification(self):
        """Owner controls must never render without platform device verification."""
        java = APP / "src/main/java/com/nexa/dev"
        access = (java / "OwnerAccess.java").read_text()
        # The gate uses the platform prompt; the app never handles a credential.
        self.assertIn("BiometricPrompt", access)
        # Device credential fallback is the API-28-compatible path (minSdk 26).
        self.assertIn("setDeviceCredentialAllowed(true)", access)
        self.assertIn("isDeviceSecure()", access)
        # Older platforms are rejected instead of silently skipping the prompt.
        self.assertIn("Build.VERSION.SDK_INT < Build.VERSION_CODES.R", access)
        # No credential capture: no EditText input and no password storage.
        self.assertNotIn("EditText", access)
        self.assertNotIn("InputType", access)
        # Cancelled prompt and auth error both re-lock; unlock sets true only after success.
        self.assertEqual(2, access.count('putBoolean("unlocked", false)'))
        self.assertEqual(1, access.count('putBoolean("unlocked", true)'))
        owner = (java / "OwnerActivity.java").read_text()
        self.assertIn("guardOrRender", owner)
        self.assertIn("access.unlocked()", owner)
        self.assertIn("lockOnBackground", owner)

    def test_vault_wiring(self):
        java = APP / "src/main/java/com/nexa/dev"
        for name in ("ChatArchive.java", "StudioStore.java"):
            self.assertIn("extends VaultDatabase", (java / name).read_text())
        vault = (java / "VaultDatabase.java").read_text()
        self.assertIn('KeyStore.getInstance("AndroidKeyStore")', vault)
        self.assertIn('AES/GCM/NoPadding', vault)
        self.assertIn('verifyCopy(old, encrypted)', vault)
        self.assertIn('&& !forceEncrypted', vault)
        self.assertIn('BuildConfig.APPLICATION_ID.endsWith(".fixture")', vault)
        self.assertIn("net.zetetic:sqlcipher-android:4.22.0@aar", (APP / "build.gradle").read_text())
        fixture = APP / "src/jobFixture/java/com/nexa/dev"
        self.assertIn("VaultInstrumentationCheck.run(getTargetContext())", (fixture / "BackupInstrumentation.java").read_text())
