package com.nexa.f;

import android.content.ContentValues;
import android.content.Context;
import android.content.SharedPreferences;
import android.database.Cursor;
import net.zetetic.database.sqlcipher.SQLiteDatabase;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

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
 *
 * Setelah vault terbuka, data plaintext lama dari SharedPreferences
 * (key "providers"/"conversations"/"active_provider") dimigrasikan satu kali
 * secara transaksional, diverifikasi, lalu prefs dibersihkan.
 */
final class NexaVault extends VaultDatabase {

    /** Nama SharedPreferences lama yang masih berisi data plaintext. */
    private static final String LEGACY_PREFS = "nexa_prefs";
    private static final String KEY_PROVIDERS = "providers";
    private static final String KEY_CONVERSATIONS = "conversations";
    private static final String KEY_ACTIVE_PROVIDER = "active_provider";
    private static final String MIGRATED_FLAG = "vault_migrated_v1";

    private final Context appContext;

    NexaVault(Context context) {
        super(context, "nexa.db", "providers", "conversations");
        this.appContext = context.getApplicationContext();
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

    // ------------------------------------------------------------------
    // Provider store (tabel providers)
    // ------------------------------------------------------------------

    List<JSONObject> loadProviders() {
        List<JSONObject> out = new ArrayList<>();
        try (Cursor c = getWritableDatabase().rawQuery(
                "SELECT id, name, base_url, api_key, model, models_json FROM providers ORDER BY rowid", null)) {
            while (c.moveToNext()) {
                JSONObject p = new JSONObject();
                try {
                    p.put("id", c.getString(0));
                    p.put("name", c.getString(1));
                    p.put("baseUrl", c.getString(2));
                    p.put("apiKey", c.getString(3));
                    p.put("model", c.getString(4));
                    p.put("models", new JSONArray(c.getString(5)));
                } catch (JSONException ignored) {}
                out.add(p);
            }
        }
        return out;
    }

    void saveProvider(JSONObject p) {
        try {
            ContentValues v = new ContentValues();
            v.put("id", p.getString("id"));
            v.put("name", p.optString("name", ""));
            v.put("base_url", p.optString("baseUrl", ""));
            v.put("api_key", p.optString("apiKey", ""));
            v.put("model", p.optString("model", ""));
            JSONArray models = p.optJSONArray("models");
            v.put("models_json", (models == null ? new JSONArray() : models).toString());
            getWritableDatabase().insertWithOnConflict("providers", null, v,
                    SQLiteDatabase.CONFLICT_REPLACE);
        } catch (JSONException e) {
            throw new SecurityException("Data provider tidak valid");
        }
    }

    void deleteProvider(String id) {
        getWritableDatabase().delete("providers", "id = ?", new String[]{id});
    }

    // ------------------------------------------------------------------
    // Conversation store (tabel conversations)
    // ------------------------------------------------------------------

    int conversationCount() {
        try (Cursor c = getWritableDatabase().rawQuery("SELECT COUNT(*) FROM conversations", null)) {
            return c.moveToFirst() ? c.getInt(0) : 0;
        }
    }

    List<JSONObject> loadConversations(int limit) {
        List<JSONObject> out = new ArrayList<>();
        try (Cursor c = getWritableDatabase().rawQuery(
                "SELECT id, title, preview, updated, messages_json FROM conversations ORDER BY updated DESC LIMIT ?",
                new String[]{String.valueOf(Math.max(1, limit))})) {
            while (c.moveToNext()) {
                JSONObject conv = new JSONObject();
                try {
                    conv.put("id", c.getString(0));
                    conv.put("title", c.getString(1));
                    conv.put("preview", c.getString(2));
                    conv.put("updated", c.getLong(3));
                    conv.put("messages", new JSONArray(c.getString(4)));
                } catch (JSONException ignored) {}
                out.add(conv);
            }
        }
        return out;
    }

    void insertConversation(JSONObject conv) {
        try {
            JSONArray msgs = conv.optJSONArray("messages");
            ContentValues v = new ContentValues();
            v.put("id", conv.getString("id"));
            v.put("title", conv.optString("title", "Percakapan baru"));
            v.put("preview", conv.optString("preview", ""));
            v.put("updated", conv.optLong("updated", System.currentTimeMillis()));
            v.put("messages_json", (msgs == null ? new JSONArray() : msgs).toString());
            getWritableDatabase().insertWithOnConflict("conversations", null, v,
                    SQLiteDatabase.CONFLICT_REPLACE);
        } catch (JSONException e) {
            throw new SecurityException("Data percakapan tidak valid");
        }
    }

    void updateConversation(JSONObject conv) {
        try {
            JSONArray msgs = conv.optJSONArray("messages");
            ContentValues v = new ContentValues();
            v.put("title", conv.optString("title", "Percakapan baru"));
            v.put("preview", conv.optString("preview", ""));
            v.put("updated", conv.optLong("updated", System.currentTimeMillis()));
            v.put("messages_json", (msgs == null ? new JSONArray() : msgs).toString());
            int rows = getWritableDatabase().update("conversations", v, "id = ?",
                    new String[]{conv.optString("id")});
            if (rows == 0) insertConversation(conv);
        } catch (JSONException e) {
            throw new SecurityException("Data percakapan tidak valid");
        }
    }

    // ------------------------------------------------------------------
    // Provider aktif (tetap di SharedPreferences; hanya ID, bukan rahasia)
    // ------------------------------------------------------------------

    String loadActiveProviderId() {
        return appContext.getSharedPreferences(LEGACY_PREFS, Context.MODE_PRIVATE)
                .getString(KEY_ACTIVE_PROVIDER, "");
    }

    void saveActiveProviderId(String id) {
        SharedPreferences.Editor e =
                appContext.getSharedPreferences(LEGACY_PREFS, Context.MODE_PRIVATE).edit();
        e.putString(KEY_ACTIVE_PROVIDER, id == null ? "" : id);
        e.apply();
    }

    // ------------------------------------------------------------------
    // Migrasi satu kali dari SharedPreferences plaintext
    // ------------------------------------------------------------------

    /**
     * Pindahkan providers/conversations lama dari SharedPreferences ke vault,
     * lalu bersihkan prefs. Transaksional + verifikasi read-back; gagal berarti
     * data lama tetap utuh di prefs dan migrasi diulang lagi.
     */
    void migrateFromPreferences() {
        SharedPreferences prefs = appContext.getSharedPreferences(LEGACY_PREFS, Context.MODE_PRIVATE);
        if (prefs.getBoolean(MIGRATED_FLAG, false)) return;
        if (prefs.getString(KEY_PROVIDERS, null) == null
                && prefs.getString(KEY_CONVERSATIONS, null) == null) {
            // Tidak ada data lama; tandai agar tidak dicek lagi.
            prefs.edit().putBoolean(MIGRATED_FLAG, true).apply();
            return;
        }
        try {
            JSONArray legacyProviders = new JSONArray(prefs.getString(KEY_PROVIDERS, "[]"));
            JSONArray legacyConversations = new JSONArray(prefs.getString(KEY_CONVERSATIONS, "[]"));
            SQLiteDatabase db = getWritableDatabase();
            db.beginTransaction();
            try {
                for (int i = 0; i < legacyProviders.length(); i++) {
                    JSONObject o = legacyProviders.optJSONObject(i);
                    if (o == null || o.optString("id", "").isEmpty()) continue;
                    saveProvider(o);
                }
                for (int i = 0; i < legacyConversations.length(); i++) {
                    JSONObject o = legacyConversations.optJSONObject(i);
                    if (o == null || o.optString("id", "").isEmpty()) continue;
                    insertConversation(o);
                }
                db.setTransactionSuccessful();
            } finally {
                db.endTransaction();
            }
            verifyMigration(legacyProviders, legacyConversations);
            prefs.edit()
                    .remove(KEY_PROVIDERS)
                    .remove(KEY_CONVERSATIONS)
                    .putBoolean(MIGRATED_FLAG, true)
                    .apply();
        } catch (JSONException | SecurityException failure) {
            // Gagal migrasi: data lama tetap utuh di SharedPreferences.
        }
    }

    private void verifyMigration(JSONArray legacyProviders, JSONArray legacyConversations) {
        if (loadProviders().size() < legacyProviders.length()
                || conversationCount() < legacyConversations.length()) {
            throw new SecurityException("Migrasi vault tidak lengkap");
        }
    }
}
