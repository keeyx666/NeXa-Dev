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
        gate = (java / "OwnerGate.java").read_text()
        # New owner gate is per-activity, never persisted between launches.
        self.assertIn("private final OwnerGate gate = new OwnerGate()", access)
        self.assertIn("state = verified ? State.VERIFIED : State.DENIED", gate)
        self.assertIn("attempt != generation", gate)
        self.assertIn("BiometricPrompt", access)
        self.assertIn("setAllowedAuthenticators", access)
        self.assertIn("BiometricManager.Authenticators.DEVICE_CREDENTIAL", access)
        self.assertIn("isDeviceSecure()", access)
        # API 26-29 still require the operating system's device credential UI.
        self.assertIn("createConfirmDeviceCredentialIntent", access)
        self.assertIn("startActivityForResult(confirm, CONFIRM_CREDENTIAL)", access)
        self.assertIn("result == RESULT_OK", access)
        self.assertNotIn("EditText", access)
        self.assertNotIn("InputType", access)
        self.assertNotIn("SharedPreferences", access)
        # Backgrounding must revoke verified access and cancel in-app prompts.
        # Only the pending result from the separate system PIN activity survives.
        pause = access.split("void onPause()", 1)[1].split("super.onPause();", 1)[0]
        self.assertIn("gate.background()", pause)
        self.assertIn("verification.cancel()", pause)
        self.assertIn("gate.awaitCredentialResult(attempt)", access)
        self.assertIn("request == CONFIRM_CREDENTIAL", access)
        self.assertIn("gate.pendingCredentialAttempt()", access)
        self.assertIn("!foreground || showingOwner || !gate.verified()", access)
        self.assertIn("gate.lock()", access.split("void onDestroy()", 1)[1].split("super.onDestroy();", 1)[0])
        owner = (java / "OwnerActivity.java").read_text()
        self.assertIn("extends OwnerAccess", owner)
        self.assertIn("if (!ownerVisible()) return;", owner)
        self.assertIn("onOwnerVerified() { render(); }", owner)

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
