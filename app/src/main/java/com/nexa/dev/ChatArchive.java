package com.nexa.dev;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;
import android.database.sqlite.SQLiteStatement;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Transactional local archive. It replaces the JSON snapshot as the source of chat history. */
final class ChatArchive extends SQLiteOpenHelper {
    private static final String NAME = "nexa_chat.db";
    private static final int VERSION = 1;
    static final int PAGE = 40, MAX_TEXT = 64000, MAX_TITLE = 120;
    private static final String META_SELECTED = "selected_session";

    static final class Session {
        final String id, title, draft;
        Session(String id, String title, String draft) { this.id = id; this.title = title; this.draft = draft; }
    }
    static final class Message {
        final long id;
        final String role, text, status, jobId;
        Message(long id, String role, String text, String status, String jobId) {
            this.id = id; this.role = role; this.text = text; this.status = status; this.jobId = jobId;
        }
        JSONObject json() throws JSONException {
            JSONObject out = new JSONObject().put("role", role).put("text", text).put("status", status);
            if (!jobId.isEmpty()) out.put("jobId", jobId);
            return out;
        }
    }

    ChatArchive(Context context) { super(context, NAME, null, VERSION); }

    @Override public void onConfigure(SQLiteDatabase db) {
        db.setForeignKeyConstraintsEnabled(true);
        db.enableWriteAheadLogging();
    }

    @Override public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE sessions(id TEXT PRIMARY KEY NOT NULL, title TEXT NOT NULL, draft TEXT NOT NULL, created INTEGER NOT NULL, updated INTEGER NOT NULL)");
        db.execSQL("CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, role TEXT NOT NULL CHECK(role IN ('user','assistant')), text TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('complete','pending','interrupted','error')), job_id TEXT, created INTEGER NOT NULL)");
        db.execSQL("CREATE UNIQUE INDEX messages_job ON messages(session_id, job_id) WHERE job_id IS NOT NULL");
        db.execSQL("CREATE INDEX messages_session ON messages(session_id, id)");
        db.execSQL("CREATE TABLE meta(key TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL)");
        createSession(db, "Chat baru", "");
    }

    @Override public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        throw new IllegalStateException("Unsupported chat database upgrade");
    }

    static void validateSessionId(String id) throws JSONException {
        if (id == null || id.isEmpty()) throw new JSONException("Invalid session ID");
        try { UUID.fromString(id); } catch (IllegalArgumentException invalid) { throw new JSONException("Invalid session ID"); }
    }
    static void validateJobId(String id) throws JSONException {
        if (id == null || id.isEmpty()) return;
        try { if (!UUID.fromString(id).toString().equals(id)) throw new IllegalArgumentException(); }
        catch (IllegalArgumentException invalid) { throw new JSONException("Invalid job ID"); }
    }
    static void validateText(String text, int limit) throws JSONException {
        if (text == null || text.length() > limit) throw new JSONException("Text exceeds local limit");
    }

    private static long now() { return System.currentTimeMillis(); }
    private static void createSession(SQLiteDatabase db, String title, String draft) {
        String id = UUID.randomUUID().toString();
        db.execSQL("INSERT INTO sessions VALUES(?,?,?,?,?)", new Object[]{id, title, draft, now(), now()});
        db.execSQL("INSERT OR REPLACE INTO meta VALUES(?,?)", new Object[]{META_SELECTED, id});
    }
    private static String selectedId(SQLiteDatabase db) {
        try (Cursor cursor = db.rawQuery("SELECT value FROM meta WHERE key=?", new String[]{META_SELECTED})) {
            return cursor.moveToFirst() ? cursor.getString(0) : null;
        }
    }
    private static Session row(Cursor cursor) { return new Session(cursor.getString(0), cursor.getString(1), cursor.getString(2)); }

    Session current() throws JSONException {
        SQLiteDatabase db = getReadableDatabase();
        String id = selectedId(db);
        if (id == null) throw new JSONException("No selected session");
        try (Cursor cursor = db.rawQuery("SELECT id,title,draft FROM sessions WHERE id=?", new String[]{id})) {
            if (!cursor.moveToFirst()) throw new JSONException("Selected session missing");
            return row(cursor);
        }
    }

    List<Session> sessions() {
        List<Session> out = new ArrayList<>();
        try (Cursor cursor = getReadableDatabase().rawQuery("SELECT id,title,draft FROM sessions ORDER BY updated DESC,id DESC", null)) {
            while (cursor.moveToNext()) out.add(row(cursor));
        }
        return out;
    }

    void select(String id) throws JSONException {
        validateSessionId(id);
        SQLiteDatabase db = getWritableDatabase();
        try (Cursor cursor = db.rawQuery("SELECT 1 FROM sessions WHERE id=?", new String[]{id})) {
            if (!cursor.moveToFirst()) throw new JSONException("Unknown session");
        }
        db.execSQL("INSERT OR REPLACE INTO meta VALUES(?,?)", new Object[]{META_SELECTED, id});
    }

    void create() {
        SQLiteDatabase db = getWritableDatabase();
        db.beginTransaction();
        try { createSession(db, "Chat baru", ""); db.setTransactionSuccessful(); }
        finally { db.endTransaction(); }
    }

    void draft(String value) throws JSONException {
        validateText(value, MAX_TEXT);
        Session session = current();
        getWritableDatabase().execSQL("UPDATE sessions SET draft=?,updated=? WHERE id=?", new Object[]{value, now(), session.id});
    }

    List<Message> messages(String sessionId, int beforeId, int limit) throws JSONException {
        validateSessionId(sessionId);
        if (beforeId < 0 || limit < 1 || limit > 200) throw new JSONException("Invalid page");
        List<Message> out = new ArrayList<>();
        String[] args = beforeId == 0 ? new String[]{sessionId, Integer.toString(limit)}
                : new String[]{sessionId, Integer.toString(beforeId), Integer.toString(limit)};
        String sql = beforeId == 0 ? "SELECT id,role,text,status,COALESCE(job_id,'') FROM messages WHERE session_id=? ORDER BY id DESC LIMIT ?"
                : "SELECT id,role,text,status,COALESCE(job_id,'') FROM messages WHERE session_id=? AND id<? ORDER BY id DESC LIMIT ?";
        try (Cursor cursor = getReadableDatabase().rawQuery(sql, args)) {
            while (cursor.moveToNext()) out.add(new Message(cursor.getLong(0), cursor.getString(1), cursor.getString(2), cursor.getString(3), cursor.getString(4)));
        }
        java.util.Collections.reverse(out);
        return out;
    }

    Message pending() throws JSONException {
        Session session = current();
        try (Cursor cursor = getReadableDatabase().rawQuery("SELECT id,role,text,status,COALESCE(job_id,'') FROM messages WHERE session_id=? AND role='assistant' AND status='pending' ORDER BY id DESC LIMIT 1", new String[]{session.id})) {
            return cursor.moveToFirst() ? new Message(cursor.getLong(0), cursor.getString(1), cursor.getString(2), cursor.getString(3), cursor.getString(4)) : null;
        }
    }

    Message begin(String prompt) throws JSONException {
        validateText(prompt, MAX_TEXT);
        if (prompt.trim().isEmpty()) throw new JSONException("Empty prompt");
        Session session = current();
        SQLiteDatabase db = getWritableDatabase();
        db.beginTransaction();
        try {
            if (db.compileStatement("SELECT COUNT(*) FROM messages WHERE session_id=?").simpleQueryForLong() >= Integer.MAX_VALUE) throw new JSONException("Message limit");
            if (db.compileStatement("SELECT COUNT(*) FROM messages WHERE session_id=?").simpleQueryForLong() < 0) throw new JSONException("Invalid count");
            long time = now();
            db.execSQL("INSERT INTO messages(session_id,role,text,status,created) VALUES(?,?,?,?,?)", new Object[]{session.id, "user", prompt, "complete", time});
            SQLiteStatement statement = db.compileStatement("INSERT INTO messages(session_id,role,text,status,created) VALUES(?,?,?,?,?)");
            statement.bindString(1, session.id); statement.bindString(2, "assistant"); statement.bindString(3, ""); statement.bindString(4, "pending"); statement.bindLong(5, time); long id = statement.executeInsert();
            String title = session.title.equals("Chat baru") ? prompt.trim().substring(0, Math.min(60, prompt.trim().length())) : session.title;
            db.execSQL("UPDATE sessions SET title=?,draft='',updated=? WHERE id=?", new Object[]{title, time, session.id});
            db.setTransactionSuccessful();
            return new Message(id, "assistant", "", "pending", "");
        } finally { db.endTransaction(); }
    }

    void setJob(Message message, String jobId) throws JSONException {
        validateJobId(jobId);
        if (message == null || message.id <= 0 || jobId.isEmpty()) throw new JSONException("Invalid job binding");
        SQLiteDatabase db = getWritableDatabase();
        db.execSQL("UPDATE messages SET job_id=? WHERE id=? AND role='assistant' AND status='pending'", new Object[]{jobId, message.id});
    }

    void update(long messageId, String status, String text) throws JSONException {
        if (!(status.equals("complete") || status.equals("pending") || status.equals("interrupted") || status.equals("error"))) throw new JSONException("Invalid status");
        validateText(text, MAX_TEXT);
        SQLiteDatabase db = getWritableDatabase();
        db.execSQL("UPDATE messages SET status=?,text=? WHERE id=? AND role='assistant'", new Object[]{status, text, messageId});
    }

    JSONArray context(String sessionId, String system) throws JSONException {
        validateSessionId(sessionId);
        JSONArray out = new JSONArray();
        if (!system.trim().isEmpty()) out.put(new JSONObject().put("role", "system").put("content", system));
        try (Cursor cursor = getReadableDatabase().rawQuery("SELECT role,text FROM messages WHERE session_id=? AND status='complete' ORDER BY id", new String[]{sessionId})) {
            while (cursor.moveToNext()) out.put(new JSONObject().put("role", cursor.getString(0)).put("content", cursor.getString(1)));
        }
        return out;
    }

    void recoverLegacy(JSONObject root) throws JSONException {
        if (root.getInt("version") != 1) throw new JSONException("Unsupported snapshot");
        JSONArray input = root.getJSONArray("sessions");
        SQLiteDatabase db = getWritableDatabase();
        db.beginTransaction();
        try {
            db.delete("messages", null, null); db.delete("sessions", null, null); db.delete("meta", null, null);
            for (int i = 0; i < input.length(); i++) {
                JSONObject source = input.getJSONObject(i);
                String sid = source.getString("id");
                validateSessionId(sid);
                String title = source.getString("title"), draft = source.getString("draft");
                validateText(title, MAX_TITLE); validateText(draft, MAX_TEXT);
                db.execSQL("INSERT INTO sessions VALUES(?,?,?,?,?)", new Object[]{sid, title, draft, now(), now()});
                JSONArray rows = source.getJSONArray("messages");
                for (int j = 0; j < rows.length(); j++) {
                    JSONObject item = rows.getJSONObject(j); String role = item.getString("role"), status = item.getString("status");
                    String text = item.getString("text"), job = item.optString("jobId");
                    if (!(role.equals("user") || role.equals("assistant"))) throw new JSONException("Invalid role");
                    if (!status.equals("complete") && !status.equals("pending") && !status.equals("interrupted") && !status.equals("error")) throw new JSONException("Invalid status");
                    if (role.equals("user") && !status.equals("complete")) throw new JSONException("Invalid user status");
                    validateText(text, MAX_TEXT); validateJobId(job);
                    if (status.equals("pending") && job.isEmpty()) status = "interrupted";
                    db.execSQL("INSERT INTO messages(session_id,role,text,status,job_id,created) VALUES(?,?,?,?,?,?)", new Object[]{sid, role, text, status, job.isEmpty() ? null : job, now()});
                }
            }
            String selected = root.getString("selected"); validateSessionId(selected);
            db.execSQL("INSERT INTO meta VALUES(?,?)", new Object[]{META_SELECTED, selected});
            db.setTransactionSuccessful();
        } finally { db.endTransaction(); }
    }
}
