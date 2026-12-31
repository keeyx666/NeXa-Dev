package com.nexa.dev;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;
import android.util.Base64;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.KeyStore;
import java.security.SecureRandom;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;
import net.zetetic.database.sqlcipher.SQLiteDatabase;
import net.zetetic.database.sqlcipher.SQLiteOpenHelper;

/** Encrypted app-private SQLite. No key embedded in APK, no destructive corruption handler. */
abstract class VaultDatabase implements AutoCloseable {
    private final Context context;
    private final String legacyName;
    private final String[] tables;
    private final boolean fixture;
    private SQLiteOpenHelper helper;
    private byte[] passphrase;

    VaultDatabase(Context context, String legacyName, String... tables) {
        this(context, legacyName, false, tables);
    }

    // Only invoked by the isolated encryption regression fixture.
    VaultDatabase(Context context, String legacyName, boolean forceEncrypted, String... tables) {
        Context app = context.getApplicationContext();
        // Only the disposable, differently named CI fixture uses plaintext for host snapshot assertions.
        fixture = BuildConfig.APPLICATION_ID.endsWith(".fixture") && !forceEncrypted;
        if (!fixture && app.isDeviceProtectedStorage()) throw new SecurityException("Vault requires credential-protected app storage");
        this.context = app;
        this.legacyName = legacyName;
        this.tables = tables.clone();
    }

    abstract void onConfigure(SQLiteDatabase db);
    abstract void onCreate(SQLiteDatabase db);
    abstract void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion);

    synchronized SQLiteDatabase getWritableDatabase() {
        if (helper != null) return helper.getWritableDatabase();
        try {
            System.loadLibrary("sqlcipher");
            String name = fixture ? legacyName : legacyName + ".vault";
            File file = context.getDatabasePath(name);
            if (!fixture) {
                AtomicFile ready = new AtomicFile(new File(context.getNoBackupFilesDir(), name + ".ready"));
                if (ready.getBaseFile().exists() && (!file.isFile() || file.length() < 512)) {
                    throw new SecurityException("Encrypted database missing; recovery required");
                }
                passphrase = loadPassphrase(name, file.isFile());
                migrateIfNeeded(file, ready.getBaseFile().exists());
            } else passphrase = new byte[0];
            helper = new SQLiteOpenHelper(context, name, passphrase, null, 1, 0, (db, error) -> {}, null, true) {
                @Override public void onConfigure(SQLiteDatabase db) { VaultDatabase.this.onConfigure(db); }
                @Override public void onCreate(SQLiteDatabase db) { VaultDatabase.this.onCreate(db); }
                @Override public void onUpgrade(SQLiteDatabase db, int from, int to) { VaultDatabase.this.onUpgrade(db, from, to); }
            };
            SQLiteDatabase db = helper.getWritableDatabase();
            if (!fixture) {
                AtomicFile ready = new AtomicFile(new File(context.getNoBackupFilesDir(), name + ".ready"));
                if (!ready.getBaseFile().exists()) writeAtomic(ready, new byte[]{1});
            }
            return db;
        } catch (Exception failure) {
            close();
            // Don't log credentials, paths or database row content.
            throw new SecurityException("Protected storage unavailable; existing data not reset");
        } catch (LinkageError failure) {
            close();
            throw new SecurityException("Protected storage engine unavailable");
        }
    }

    synchronized SQLiteDatabase getReadableDatabase() { return getWritableDatabase(); }

    @Override public synchronized void close() {
        try { if (helper != null) helper.close(); }
        finally {
            helper = null;
            if (passphrase != null) Arrays.fill(passphrase, (byte) 0);
            passphrase = null;
        }
    }

    private static void writeAtomic(AtomicFile file, byte[] bytes) throws Exception {
        FileOutputStream stream = file.startWrite();
        try {
            stream.write(bytes);
            file.finishWrite(stream);
        } catch (Exception failed) {
            file.failWrite(stream);
            throw failed;
        }
    }

    private byte[] loadPassphrase(String name, boolean databaseExists) throws Exception {
        String alias = "nexa.vault.wrap.v1." + name;
        AtomicFile wrapped = new AtomicFile(new File(context.getNoBackupFilesDir(), name + ".key"));
        KeyStore keys = KeyStore.getInstance("AndroidKeyStore");
        keys.load(null);
        // Do not generate replacement material when an existing vault or wrapper cannot be opened.
        if (wrapped.getBaseFile().exists() || databaseExists) {
            if (!keys.containsAlias(alias) || !wrapped.getBaseFile().isFile()) {
                throw new SecurityException("Existing vault key missing");
            }
            byte[] blob = wrapped.readFully();
            // 12 byte GCM nonce, 16 byte tag, and 44 base64 bytes from 32 random bytes.
            if (blob.length != 72) throw new SecurityException("Key wrapper damaged");
            SecretKey key = (SecretKey) keys.getKey(alias, null);
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(128, blob, 0, 12));
            cipher.updateAAD(alias.getBytes(StandardCharsets.UTF_8));
            byte[] secret = cipher.doFinal(blob, 12, blob.length - 12);
            if (secret.length != 44) throw new SecurityException("Invalid vault key");
            return secret;
        }
        if (!keys.containsAlias(alias)) {
            KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
            generator.init(new KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                    .setKeySize(256).setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setRandomizedEncryptionRequired(true).build());
            generator.generateKey();
        }
        byte[] entropy = new byte[32];
        new SecureRandom().nextBytes(entropy);
        byte[] secret = Base64.encode(entropy, Base64.NO_WRAP);
        Arrays.fill(entropy, (byte) 0);
        try {
            SecretKey key = (SecretKey) keys.getKey(alias, null);
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.ENCRYPT_MODE, key);
            cipher.updateAAD(alias.getBytes(StandardCharsets.UTF_8));
            byte[] nonce = cipher.getIV();
            if (nonce.length != 12) throw new SecurityException("Unexpected GCM nonce");
            byte[] encrypted = cipher.doFinal(secret);
            writeAtomic(wrapped, ByteBuffer.allocate(nonce.length + encrypted.length).put(nonce).put(encrypted).array());
            return secret;
        } catch (Exception failed) {
            Arrays.fill(secret, (byte) 0);
            throw failed;
        }
    }

    private void migrateIfNeeded(File destination, boolean ready) throws Exception {
        File source = context.getDatabasePath(legacyName);
        if (!source.exists()) {
            // A failed cleanup after removing the original main file must not leave a plaintext WAL.
            for (String suffix : new String[]{"-wal", "-shm", "-journal"}) {
                File residual = new File(source.getPath() + suffix);
                if (!residual.exists()) continue;
                if (!destination.isFile()) throw new SecurityException("Legacy sidecar without database");
                try (SQLiteDatabase encrypted = SQLiteDatabase.openDatabase(destination.getPath(), passphrase, null,
                        SQLiteDatabase.OPEN_READONLY, (db, error) -> {}, null)) {
                    if (!encrypted.isDatabaseIntegrityOk()) throw new SecurityException("Vault verification failed");
                }
                if (!residual.delete()) throw new SecurityException("Legacy cleanup incomplete");
            }
            return;
        }
        if (ready) throw new SecurityException("Unexpected unencrypted legacy database");
        File pending = new File(destination.getPath() + ".migrating");
        // Only retry a temporary copy while the original remains present.
        if (!destination.exists()) {
            if (pending.exists()) SQLiteDatabase.deleteDatabase(pending);
            if (pending.exists()) throw new SecurityException("Cannot remove incomplete copy");
            try (android.database.sqlite.SQLiteDatabase old = openLegacy(source);
                 SQLiteDatabase encrypted = SQLiteDatabase.openOrCreateDatabase(pending, passphrase, null, (db, error) -> {})) {
                if (old.getVersion() != 1 || !old.isDatabaseIntegrityOk()) throw new SecurityException("Invalid original database");
                onConfigure(encrypted);
                encrypted.beginTransaction();
                try {
                    onCreate(encrypted);
                    for (String table : tables) copyRows(old, encrypted, table);
                    // Preserve AUTOINCREMENT counters, even above the highest currently existing row.
                    encrypted.execSQL("DELETE FROM sqlite_sequence");
                    copyRows(old, encrypted, "sqlite_sequence");
                    encrypted.setVersion(1);
                    encrypted.setTransactionSuccessful();
                } finally { encrypted.endTransaction(); }
                verifyCopy(old, encrypted);
            }
            // No WAL for the migration database. The independently verified complete copy replaces no existing file.
            if (new File(pending.getPath() + "-wal").exists() || new File(pending.getPath() + "-journal").exists()) {
                throw new SecurityException("Uncheckpointed encrypted copy");
            }
            Files.move(pending.toPath(), destination.toPath(), StandardCopyOption.ATOMIC_MOVE);
        }
        // Covers interruption after atomic rename. Never delete the sole original before this read-back.
        try (android.database.sqlite.SQLiteDatabase old = openLegacy(source);
             SQLiteDatabase encrypted = SQLiteDatabase.openDatabase(destination.getPath(), passphrase, null,
                     SQLiteDatabase.OPEN_READONLY, (db, error) -> {}, null)) {
            verifyCopy(old, encrypted);
        }
        android.database.sqlite.SQLiteDatabase.deleteDatabase(source);
        for (String suffix : new String[]{"", "-wal", "-shm", "-journal"}) {
            if (new File(source.getPath() + suffix).exists()) throw new SecurityException("Legacy cleanup incomplete");
        }
    }

    private static android.database.sqlite.SQLiteDatabase openLegacy(File source) {
        return android.database.sqlite.SQLiteDatabase.openDatabase(source.getPath(), null,
                android.database.sqlite.SQLiteDatabase.OPEN_READONLY, db -> {});
    }

    private static void copyRows(android.database.sqlite.SQLiteDatabase old, SQLiteDatabase encrypted, String table) {
        try (Cursor cursor = old.rawQuery("SELECT * FROM " + table, null)) {
            String[] names = cursor.getColumnNames();
            while (cursor.moveToNext()) {
                ContentValues row = new ContentValues();
                for (int i = 0; i < names.length; i++) {
                    switch (cursor.getType(i)) {
                        case Cursor.FIELD_TYPE_NULL: row.putNull(names[i]); break;
                        case Cursor.FIELD_TYPE_INTEGER: row.put(names[i], cursor.getLong(i)); break;
                        case Cursor.FIELD_TYPE_FLOAT: row.put(names[i], cursor.getDouble(i)); break;
                        case Cursor.FIELD_TYPE_STRING: row.put(names[i], cursor.getString(i)); break;
                        case Cursor.FIELD_TYPE_BLOB: row.put(names[i], cursor.getBlob(i)); break;
                        default: throw new SecurityException("Unsupported column");
                    }
                }
                encrypted.insertOrThrow(table, null, row);
            }
        }
    }

    private void verifyCopy(android.database.sqlite.SQLiteDatabase old, SQLiteDatabase encrypted) {
        if (old.getVersion() != 1 || encrypted.getVersion() != 1 || !encrypted.isDatabaseIntegrityOk()) {
            throw new SecurityException("Encrypted migration integrity check failed");
        }
        for (String table : tables) {
            try (Cursor a = old.rawQuery("SELECT * FROM " + table + " ORDER BY rowid", null);
                 Cursor b = encrypted.rawQuery("SELECT * FROM " + table + " ORDER BY rowid", (String[]) null)) {
                if (!Arrays.equals(a.getColumnNames(), b.getColumnNames())) throw new SecurityException("Migration schema mismatch");
                while (a.moveToNext()) {
                    if (!b.moveToNext()) throw new SecurityException("Encrypted migration count mismatch");
                    for (int i = 0; i < a.getColumnCount(); i++) {
                        if (a.getType(i) != b.getType(i)) throw new SecurityException("Encrypted migration type mismatch");
                        if (a.getType(i) == Cursor.FIELD_TYPE_BLOB) {
                            if (!Arrays.equals(a.getBlob(i), b.getBlob(i))) throw new SecurityException("Encrypted migration value mismatch");
                        } else if (!java.util.Objects.equals(a.getString(i), b.getString(i))) {
                            throw new SecurityException("Encrypted migration value mismatch");
                        }
                    }
                }
                if (b.moveToNext()) throw new SecurityException("Encrypted migration count mismatch");
            }
        }
        try (Cursor violations = encrypted.rawQuery("PRAGMA foreign_key_check", (String[]) null)) {
            if (violations.moveToFirst()) throw new SecurityException("Encrypted migration relation mismatch");
        }
    }
}
