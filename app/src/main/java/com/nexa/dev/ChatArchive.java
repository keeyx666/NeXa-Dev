package com.nexa.dev;

import android.content.ContentValues;
import android.content.Context;
import android.content.SharedPreferences;
import android.database.Cursor;
import net.zetetic.database.sqlcipher.SQLiteDatabase;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.UUID;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Disk-only repository. Call from a serial I/O executor, never the UI thread. */
final class ChatArchive extends VaultDatabase {
    static final int MAX_TEXT = 64_000, PAGE = 40, SESSION_PAGE = 30;
    private static final String MESSAGE_COLUMNS = "id,role,text,status,COALESCE(job_id,'')";

    static final class Session {
        final long order;
        final String id, title, draft;
        Session(Cursor row) {
            order = row.getLong(0); id = row.getString(1); title = row.getString(2); draft = row.getString(3);
        }
    }

    static final class Message {
        final long id;
        final String role, text, status, jobId;
        Message(Cursor row) {
            id = row.getLong(0); role = row.getString(1); text = row.getString(2);
            status = row.getString(3); jobId = row.getString(4);
        }
    }

    ChatArchive(Context context) {
        // Do not use the default corruption handler, which may delete the only archive.
        super(context, BuildConfig.ASTRA_EMBEDDED ? "astra_chat.db" : "nexa_chat.db", "sessions", "messages", "selection");
    }

    @Override public void onConfigure(SQLiteDatabase db) { db.setForeignKeyConstraintsEnabled(true); }

    @Override public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE sessions(seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE, title TEXT NOT NULL, draft TEXT NOT NULL)");
        db.execSQL("CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT, sid TEXT NOT NULL REFERENCES sessions(id), role TEXT NOT NULL CHECK(role IN ('user','assistant')), text TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('complete','pending','interrupted','error')), job_id TEXT, CHECK(role='assistant' OR (status='complete' AND job_id IS NULL)))");
        db.execSQL("CREATE INDEX messages_session ON messages(sid,id)");
        db.execSQL("CREATE INDEX messages_context ON messages(sid,id) WHERE status='complete'");
        db.execSQL("CREATE UNIQUE INDEX messages_pending ON messages(sid) WHERE status='pending'");
        db.execSQL("CREATE TABLE selection(slot INTEGER PRIMARY KEY CHECK(slot=1), sid TEXT NOT NULL REFERENCES sessions(id))");
    }

    @Override public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        throw new android.database.sqlite.SQLiteException("Unsupported chat database upgrade");
    }

    boolean initializeFromPreferences(SharedPreferences preferences) throws JSONException {
        // Never import, clear or send the standard app's chat or its pending jobs.
        if (BuildConfig.ASTRA_EMBEDDED) return initialize(null);
        String legacy = preferences.getString("snapshot", null);
        boolean interrupted = initialize(legacy);
        // A committed vault is the authoritative archive. Do not leave a plaintext legacy snapshot.
        if (legacy != null && !BuildConfig.APPLICATION_ID.endsWith(".fixture")
                && !preferences.edit().remove("snapshot").commit()) {
            throw new SecurityException("Legacy snapshot cleanup failed");
        }
        return interrupted;
    }

    boolean initialize(String legacy) throws JSONException {
        SQLiteDatabase db = getWritableDatabase();
        db.beginTransaction();
        try {
            if (!exists(db, "SELECT 1 FROM selection LIMIT 1", null)) {
                if (exists(db, "SELECT 1 FROM sessions LIMIT 1", null)) throw new JSONException("Archive has no selection");
                if (legacy == null) {
                    String id = UUID.randomUUID().toString();
                    insertSession(db, id, "Chat baru", "");
                    select(db, id);
                } else {
                    if (legacy.length() > 1_000_000) throw new JSONException("Invalid legacy snapshot size");
                    ChatState source = new ChatState(legacy);
                    JSONArray sessions = source.sessions();
                    for (int i = 0; i < sessions.length(); i++) {
                        JSONObject row = sessions.getJSONObject(i);
                        String id = row.getString("id");
                        insertSession(db, id, row.getString("title"), row.getString("draft"));
                        JSONArray messages = row.getJSONArray("messages");
                        for (int j = 0; j < messages.length(); j++) {
                            JSONObject message = messages.getJSONObject(j);
                            String job = message.optString("jobId");
                            if (!job.isEmpty() && !ChatJobId.valid(job)) throw new JSONException("Invalid legacy job ID");
                            insertMessage(db, id, message.getString("role"), message.getString("text"), message.getString("status"), job);
                        }
                    }
                    select(db, source.current().getString("id"));
                }
            }
            ContentValues values = new ContentValues();
            values.put("status", "interrupted");
            int interrupted = db.update("messages", values, "status='pending' AND job_id IS NULL", null);
            db.setTransactionSuccessful();
            return interrupted != 0;
        } finally { db.endTransaction(); }
    }

    private static boolean exists(SQLiteDatabase db, String sql, String[] args) {
        try (Cursor rows = db.rawQuery(sql, args)) { return rows.moveToFirst(); }
    }

    private static void insertSession(SQLiteDatabase db, String id, String title, String draft) {
        db.execSQL("INSERT INTO sessions(id,title,draft) VALUES(?,?,?)", new Object[]{id, title, draft});
    }

    private static long insertMessage(SQLiteDatabase db, String id, String role, String text, String status, String job) {
        ContentValues row = new ContentValues();
        row.put("sid", id); row.put("role", role); row.put("text", text); row.put("status", status);
        if (!job.isEmpty()) row.put("job_id", job);
        return db.insertOrThrow("messages", null, row);
    }

    private static void select(SQLiteDatabase db, String id) {
        db.execSQL("INSERT OR REPLACE INTO selection(slot,sid) VALUES(1,?)", new Object[]{id});
    }

    Session current() throws JSONException {
        try (Cursor rows = getReadableDatabase().rawQuery("SELECT s.seq,s.id,s.title,s.draft FROM selection a JOIN sessions s ON a.sid=s.id WHERE a.slot=1", (String[]) null)) {
            if (!rows.moveToFirst()) throw new JSONException("No selected session");
            return new Session(rows);
        }
    }

    List<Session> sessions(long before) {
        List<Session> result = new ArrayList<>();
        // Return headers only and one look-ahead row, never every session or draft.
        try (Cursor rows = getReadableDatabase().rawQuery(
                "SELECT seq,id,title,'' FROM sessions WHERE seq<? ORDER BY seq DESC LIMIT " + (SESSION_PAGE + 1),
                new String[]{Long.toString(before == 0 ? Long.MAX_VALUE : before)})) {
            while (rows.moveToNext()) result.add(new Session(rows));
        }
        return result;
    }

    void selectOrCreate(String id) throws JSONException {
        SQLiteDatabase db = getWritableDatabase();
        db.beginTransaction();
        try {
            if (id == null) {
                id = UUID.randomUUID().toString();
                insertSession(db, id, "Chat baru", "");
            } else if (!exists(db, "SELECT 1 FROM sessions WHERE id=?", new String[]{id})) {
                throw new JSONException("Unknown session");
            }
            select(db, id);
            db.setTransactionSuccessful();
        } finally { db.endTransaction(); }
    }

    void draft(String id, String text) throws JSONException {
        if (text.length() > MAX_TEXT) throw new JSONException("Draft too long");
        ContentValues values = new ContentValues(); values.put("draft", text);
        if (getWritableDatabase().update("sessions", values, "id=?", new String[]{id}) != 1) throw new JSONException("Unknown draft session");
    }

    Message pending(String id) {
        try (Cursor rows = getReadableDatabase().rawQuery("SELECT " + MESSAGE_COLUMNS +
                " FROM messages WHERE sid=? AND status='pending' LIMIT 1", new String[]{id})) {
            return rows.moveToFirst() ? new Message(rows) : null;
        }
    }

    ChatHistoryPage page(String id, long pivot, boolean forward) throws JSONException {
        SQLiteDatabase db = getReadableDatabase();
        boolean ascending = pivot > 0 && forward;
        String range = pivot == 0 ? "" : ascending ? " AND id>?" : " AND id<?";
        String[] args = pivot == 0 ? new String[]{id} : new String[]{id, Long.toString(pivot)};
        List<Message> items = new ArrayList<>();
        try (Cursor rows = db.rawQuery("SELECT " + MESSAGE_COLUMNS + " FROM messages WHERE sid=?" + range +
                (ascending ? " ORDER BY id ASC" : " ORDER BY id DESC") + " LIMIT " + PAGE, args)) {
            while (rows.moveToNext()) items.add(new Message(rows));
        }
        if (!ascending) Collections.reverse(items);
        if (items.isEmpty()) return new ChatHistoryPage(items, false, false);
        boolean older = exists(db, "SELECT 1 FROM messages WHERE sid=? AND id<? LIMIT 1", new String[]{id, Long.toString(items.get(0).id)});
        boolean newer = exists(db, "SELECT 1 FROM messages WHERE sid=? AND id>? LIMIT 1", new String[]{id, Long.toString(items.get(items.size()-1).id)});
        return new ChatHistoryPage(items, older, newer);
    }

    long begin(Session session, String prompt, boolean answer, String job) throws JSONException {
        String trimmed = prompt.trim();
        if (trimmed.isEmpty() || prompt.length() > MAX_TEXT || (!job.isEmpty() && (!answer || !ChatJobId.valid(job)))) {
            throw new JSONException("Invalid submission");
        }
        SQLiteDatabase db = getWritableDatabase();
        db.beginTransaction();
        try {
            if (exists(db, "SELECT 1 FROM messages WHERE sid=? AND status='pending' LIMIT 1", new String[]{session.id})) {
                throw new JSONException("A reply is pending");
            }
            String title = session.title;
            if (!exists(db, "SELECT 1 FROM messages WHERE sid=? LIMIT 1", new String[]{session.id})) {
                int end = Math.min(60, trimmed.length());
                if (Character.isHighSurrogate(trimmed.charAt(end - 1))) end--;
                title = trimmed.substring(0, end);
            }
            insertMessage(db, session.id, "user", prompt, "complete", "");
            long id = answer ? insertMessage(db, session.id, "assistant", "", "pending", job) : 0;
            db.execSQL("UPDATE sessions SET title=?,draft='' WHERE id=?", new Object[]{title, session.id});
            db.setTransactionSuccessful();
            return id;
        } finally { db.endTransaction(); }
    }

    void update(long id, String status, String text) throws JSONException {
        if (text.length() > MAX_TEXT) throw new JSONException("Reply too long");
        ContentValues values = new ContentValues(); values.put("status", status); values.put("text", text);
        if (getWritableDatabase().update("messages", values, "id=? AND role='assistant' AND status='pending'",
                new String[]{Long.toString(id)}) != 1) throw new JSONException("Reply is no longer pending");
    }

    Cursor recentContext(String id) {
        return getReadableDatabase().rawQuery("SELECT role,text FROM messages WHERE sid=? AND status='complete' ORDER BY id DESC LIMIT 199",
                new String[]{id});
    }
}

