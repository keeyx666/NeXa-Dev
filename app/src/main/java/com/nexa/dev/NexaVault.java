package com.nexa.dev;

import android.content.Context;
import net.zetetic.database.sqlcipher.SQLiteDatabase;

/**
 * Vault NeXa: basis data SQLite terenkripsi (SQLCipher + Android Keystore).
 *
 * Skema v1:
 * - providers: katalog provider AI (nama, endpoint, kunci terenkripsi, model).
 * - conversations: percakapan dengan pesan sebagai JSON.
 *
 * Kunci tidak pernah tertanam di APK; passphrase dibungkus dengan kunci AES-GCM
 * dari AndroidKeyStore. Tidak ada handler perusakan destruktif: bila vault
 * tidak dapat dibuka, aplikasi gagal secara aman tanpa menghapus data.
 */
final class NexaVault extends VaultDatabase {

    NexaVault(Context context) {
        super(context, "nexa.db", "providers", "conversations");
    }

    @Override void onConfigure(SQLiteDatabase db) {}

    @Override void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE providers ("
                + "id TEXT PRIMARY KEY, "
                + "name TEXT NOT NULL, "
                + "base_url TEXT NOT NULL DEFAULT '', "
                + "api_key TEXT NOT NULL DEFAULT '', "
                + "model TEXT NOT NULL DEFAULT '', "
                + "models_json TEXT NOT NULL DEFAULT '[]')");
        db.execSQL("CREATE TABLE conversations ("
                + "id TEXT PRIMARY KEY, "
                + "title TEXT NOT NULL DEFAULT 'Percakapan baru', "
                + "preview TEXT NOT NULL DEFAULT '', "
                + "updated INTEGER NOT NULL DEFAULT 0, "
                + "messages_json TEXT NOT NULL DEFAULT '[]')");
    }

    @Override void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        // Belum ada migrasi; skema v1 adalah baseline.
    }
}
