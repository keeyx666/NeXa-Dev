# NeXa Dev — Android data protection

NeXa Dev (`com.nexa.dev`) is the owner client. The future public NeXa APK must have its own application ID, signing identity and public-only authorization. The Android client is never a source of server authorization.

## Private data vault

- Chat and Studio use SQLCipher (pinned 4.22.0) databases in app-private credential-protected storage. Database passphrases are independent 256-bit random values, wrapped with a non-exportable Android Keystore AES-GCM key per database. No password or provider key is compiled into the APK. The plaintext passphrase is present in process memory only while the database is open.
- SQLCipher authenticates encrypted pages. Missing/damaged key, database, and failed migration are errors; no automatic empty/reset database, no plaintext fallback in normal debug or release, no default corruption deletion handler.
- Android automatic backup is OFF; explicit exclusion rules cover cloud and device transfer (including device-protected storage domains). Only the disposable `com.nexa.dev.fixture` instrumentation application uses plaintext for existing host snapshot assertions. The fixture also exercises a real encrypted vault.
- Migration copies the old database in a transaction into a temporary encrypted database; preserves row IDs, values, schema version and autoincrement counters, verifies all rows, relations and database integrity, closes and atomically moves the encrypted copy, reopens and verifies again before logically deleting the old plaintext database. Failed copy leaves the old file intact. Legacy chat JSON snapshot is removed after successful import/commit.
- App update must retain the same release signing identity. Removing the app, wiping app data or losing the Android Keystore key makes its vault unrecoverable without an independent, user-controlled backup.

## Verification and limitations

The CI fixture creates a disposable legacy test database, migrates it, checks that the file does not contain SQLite's plaintext header or the sensitive sentinel, verifies cold reopening, then alters ciphertext in that disposable fixture and requires rejection without deleting the file. Release build/runtime and fixture checks must pass on API 26/35 before distribution.

Existing manual Chat/Studio export is still explicit JSONL plaintext via Android SAF; it is not protected by the on-device vault after export. Use trusted encrypted storage for it; encrypted portable backup is follow-up work. Provider tokens remain session-only (not persisted). Synthetic Lab controls and local event audit preferences are not authoritative server policy.

No local encryption guarantees security on a rooted, compromised or running-instrumented device, and logical deletion cannot guarantee erasure of historical flash blocks. SQLCipher page authentication does not itself prevent rollback to a previously valid database snapshot. All account permissions, quotas, payments, model policy and owner operations must remain enforced by the backend independently of APK contents.
