package com.nexa.dev;

import android.content.Context;
import android.database.Cursor;
import java.io.File;
import java.io.RandomAccessFile;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.UUID;
import net.zetetic.database.sqlcipher.SQLiteDatabase;

/** Isolated emulator-only probe: actual Android Keystore + SQLCipher, migration, reopening, tamper rejection. */
final class VaultInstrumentationCheck {
    private static final class Probe extends VaultDatabase {
        Probe(Context context, String name) { super(context, name, true, "records"); }
        @Override public void onConfigure(SQLiteDatabase db) { db.setForeignKeyConstraintsEnabled(true); }
        @Override public void onCreate(SQLiteDatabase db) { db.execSQL("CREATE TABLE records(id INTEGER PRIMARY KEY AUTOINCREMENT, value TEXT NOT NULL)"); }
        @Override public void onUpgrade(SQLiteDatabase db, int from, int to) { throw new IllegalStateException("Unexpected upgrade"); }
    }
    private static void check(boolean value, String message) { if (!value) throw new AssertionError(message); }
    static void run(Context sourceContext) throws Exception {
        Context context = sourceContext.getApplicationContext().createCredentialProtectedStorageContext();
        String name = "vault-probe-" + UUID.randomUUID() + ".db";
        String sentinel = "vault-fixture-" + UUID.randomUUID();
        File old = context.getDatabasePath(name);
        File target = context.getDatabasePath(name + ".vault");
        try (android.database.sqlite.SQLiteDatabase db = context.openOrCreateDatabase(name, Context.MODE_PRIVATE, null)) {
            db.execSQL("CREATE TABLE records(id INTEGER PRIMARY KEY AUTOINCREMENT, value TEXT NOT NULL)");
            db.execSQL("INSERT INTO records(value) VALUES(?)", new Object[]{sentinel});
            db.setVersion(1);
        }
        try (Probe probe = new Probe(context, name);
             Cursor row = probe.getWritableDatabase().rawQuery("SELECT value FROM records", (String[]) null)) {
            check(row.moveToFirst() && sentinel.equals(row.getString(0)), "Vault migration changed a record");
        }
        check(!old.exists() && target.isFile(), "Vault migration did not clean plaintext database");
        byte[] raw = Files.readAllBytes(target.toPath());
        check(raw.length > 256, "Ciphertext missing");
        String inspection = new String(raw, StandardCharsets.ISO_8859_1);
        check(!inspection.startsWith("SQLite format 3") && !inspection.contains(sentinel), "Plaintext found in encrypted database");
        try (Probe probe = new Probe(context, name);
             Cursor row = probe.getWritableDatabase().rawQuery("SELECT value FROM records", (String[]) null)) {
            check(row.moveToFirst() && sentinel.equals(row.getString(0)), "Vault cold reopen lost record");
        }
        // A disposable fixture only. Modifying authenticated ciphertext must not create an empty replacement.
        try (RandomAccessFile damaged = new RandomAccessFile(target, "rw")) {
            damaged.seek(200);
            int previous = damaged.read();
            damaged.seek(200);
            damaged.write(previous ^ 0x40);
        }
        boolean denied = false;
        try (Probe probe = new Probe(context, name)) { probe.getWritableDatabase(); }
        catch (SecurityException expected) { denied = true; }
        check(denied && target.isFile(), "Damaged ciphertext was not rejected or was deleted");
    }
    private VaultInstrumentationCheck() { }
}
