package com.nexa.dev;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.ContextWrapper;
import android.database.Cursor;
import net.zetetic.database.sqlcipher.SQLiteDatabase;
import android.os.Bundle;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.UUID;

/** Only in isolated fixture APK, not normal debug/release com.nexa.dev. */
public final class BackupInstrumentation extends Instrumentation {
    private static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }

    @Override public void onCreate(Bundle args) { super.onCreate(args); start(); }

    private static long count(SQLiteDatabase db, String table) {
        try (Cursor cursor = db.rawQuery("SELECT COUNT(*) FROM " + table, (String[]) null)) {
            check(cursor.moveToFirst(), "Count unavailable");
            return cursor.getLong(0);
        }
    }

    private static byte[] encode(String text) { return text.getBytes(StandardCharsets.UTF_8); }

    private static void reject(ChatArchive archive, byte[] input, long sessions, long messages, String selected) throws Exception {
        boolean rejected = false;
        try { ChatBackup.importArchive(archive, new ByteArrayInputStream(input)); }
        catch (Exception expected) { rejected = true; }
        check(rejected, "Invalid import accepted");
        SQLiteDatabase db = archive.getReadableDatabase();
        check(count(db, "sessions") == sessions, "Invalid import left sessions");
        check(count(db, "messages") == messages, "Invalid import left messages");
        check(archive.current().id.equals(selected), "Invalid import changed selection");
        try (Cursor rows = db.rawQuery("SELECT name FROM sqlite_master WHERE name='backup_import_seen'", (String[]) null)) {
            check(!rows.moveToFirst(), "Invalid import left staging schema");
        }
    }

    private void exercise() throws Exception {
        Context protectedStorage = getTargetContext().createDeviceProtectedStorageContext();
        Context context = new ContextWrapper(protectedStorage) {
            @Override public Context getApplicationContext() { return this; }
        };
        check(context.getPackageName().equals("com.nexa.dev.fixture"), "Fixture package required");
        check(context.isDeviceProtectedStorage(), "Separate device-protected fixture storage required");
        check(context.getDatabasePath("nexa_chat.db").getPath().startsWith("/data/user_de/"), "Wrong fixture database path");
        context.deleteDatabase("nexa_chat.db");
        ChatArchive archive = new ChatArchive(context);
        try {
            archive.initialize(null);
            SQLiteDatabase db = archive.getWritableDatabase();
            String chosen = archive.current().id;
            String durable = UUID.randomUUID().toString();
            db.beginTransaction();
            try {
                db.execSQL("UPDATE sessions SET title='backup fixture',draft='draft preserved' WHERE id=?", new Object[]{chosen});
                for (int i = 0; i < 210; i++) db.execSQL("INSERT INTO messages(sid,role,text,status) VALUES(?,'user',?,'complete')", new Object[]{chosen, "fixture " + i});
                for (int i = 0; i < 44; i++) {
                    String id = UUID.randomUUID().toString();
                    db.execSQL("INSERT INTO sessions(id,title,draft) VALUES(?,?,?)", new Object[]{id, "session " + i, ""});
                    if (i < 2) db.execSQL("INSERT INTO messages(sid,role,text,status,job_id) VALUES(?,'assistant','partial fixture','pending',?)",
                            new Object[]{id, i == 0 ? null : durable});
                }
                db.setTransactionSuccessful();
            } finally { db.endTransaction(); }
            ByteArrayOutputStream output = new ByteArrayOutputStream();
            ChatBackup.exportArchive(archive, output);
            byte[] data = output.toByteArray();
            check(ChatBackup.importArchive(archive, new ByteArrayInputStream(data)) == 45, "Session count mismatch");
            check(count(db, "sessions") == 90 && count(db, "messages") == 424, "Round trip count mismatch");
            String selected = archive.current().id;
            check(!selected.equals(chosen) && archive.current().draft.equals("draft preserved"), "Selection/draft not restored");
            try (Cursor rows = db.rawQuery("SELECT text FROM messages WHERE sid=? ORDER BY id", new String[]{selected})) {
                for (int i = 0; i < 210; i++) check(rows.moveToNext() && rows.getString(0).equals("fixture " + i), "Message order mismatch");
                check(!rows.moveToNext(), "Unexpected extra messages");
            }
            try (Cursor rows = db.rawQuery("SELECT status,job_id FROM messages WHERE id>212 AND role='assistant' ORDER BY id", (String[]) null)) {
                check(rows.moveToNext() && rows.getString(0).equals("interrupted") && rows.isNull(1), "SSE must not resume");
                check(rows.moveToNext() && rows.getString(0).equals("pending") && rows.getString(1).equals(durable), "Durable UUID lost");
            }
            String raw = new String(data, StandardCharsets.UTF_8);
            reject(archive, Arrays.copyOf(data, data.length - 2), 90, 424, selected);
            reject(archive, encode(raw.replace("\"sessions\":45", "\"sessions\":46")), 90, 424, selected);
            reject(archive, encode(raw + "{}\n"), 90, 424, selected);
            reject(archive, encode(raw.replace("\"status\":\"complete\"", "\"status\":\"invalid\"")), 90, 424, selected);
            reject(archive, encode(raw.replace("\"draft\":\"draft preserved\"", "\"draft\":\"draft preserved\",\"draft\":\"duplicate\"")), 90, 424, selected);
            reject(archive, encode(raw.replace("\"version\":1", "\"version\":1.0")), 90, 424, selected);
            reject(archive, encode(raw.replace("\"version\":1", "\"version\":\"1\"")), 90, 424, selected);
            reject(archive, encode(raw.replace("\"version\":1", "\"version\":-1")), 90, 424, selected);
            reject(archive, encode(raw.replace("\"draft\":\"draft preserved\"", "\"draft\":\"\\ud800\"")), 90, 424, selected);
            reject(archive, encode("{\"nested\":{\"x\":{}}}\n"), 90, 424, selected);
            reject(archive, new byte[]{(byte) 0xc3, 0x28, 0x0a}, 90, 424, selected);
            char[] large = new char[600002];
            Arrays.fill(large, 'x'); large[large.length - 1] = '\n';
            reject(archive, encode(new String(large)), 90, 424, selected);
            check(ChatBackup.importArchive(archive, new ByteArrayInputStream(data)) == 45, "Retry after invalid import failed");
            check(count(db, "sessions") == 135 && count(db, "messages") == 636, "Second additive import failed");
        } finally { archive.close(); }
        archive = new ChatArchive(context);
        try {
            archive.initialize(null);
            check(count(archive.getReadableDatabase(), "sessions") == 135, "Cold reopen lost imported sessions");
            check(archive.current().draft.equals("draft preserved"), "Cold reopen lost selected draft");
        } finally { archive.close(); }
    }

    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            exercise();
            VaultInstrumentationCheck.run(getTargetContext());
            result.putString("backup_fixture", "PASS roundtrip rollback utf8 size pending additive cold-reopen");
            finish(Activity.RESULT_OK, result);
        } catch (Throwable error) {
            result.putString("backup_fixture", "FAIL " + error.getClass().getSimpleName() + ": " + error.getMessage());
            finish(Activity.RESULT_CANCELED, result);
        }
    }
}

