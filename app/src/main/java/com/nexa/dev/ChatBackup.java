package com.nexa.dev;

import android.content.ContentValues;
import android.database.Cursor;
import net.zetetic.database.sqlcipher.SQLiteDatabase;
import android.util.JsonReader;
import android.util.JsonToken;
import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.io.OutputStreamWriter;
import java.io.StringReader;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.util.HashSet;
import java.util.Iterator;
import java.util.Set;
import java.util.UUID;
import org.json.JSONException;
import org.json.JSONObject;

/** Serial archive executor only. No network, credentials or SQL from a backup file. */
final class ChatBackup {
    private static final String FORMAT = "nexa-chat-archive";
    private static final int LINE_LIMIT = 600_000;

    private static void record(BufferedWriter writer, JSONObject row) throws IOException {
        writer.write(row.toString());
        writer.write('\n');
    }

    static void exportArchive(ChatArchive archive, OutputStream output) throws IOException, JSONException {
        SQLiteDatabase db = archive.getWritableDatabase();
        BufferedWriter writer = new BufferedWriter(new OutputStreamWriter(output, StandardCharsets.UTF_8));
        db.beginTransactionNonExclusive();
        try {
            record(writer, new JSONObject().put("type", "header").put("format", FORMAT)
                    .put("version", 1).put("selected", archive.current().id));
            long sessionCount = 0, messageCount = 0;
            try (Cursor sessions = db.rawQuery("SELECT id,title,draft FROM sessions ORDER BY seq", (String[]) null)) {
                while (sessions.moveToNext()) {
                    String id = sessions.getString(0);
                    record(writer, new JSONObject().put("type", "session").put("id", id)
                            .put("title", sessions.getString(1)).put("draft", sessions.getString(2)));
                    sessionCount++;
                    try (Cursor rows = db.rawQuery("SELECT role,text,status,COALESCE(job_id,'') FROM messages WHERE sid=? ORDER BY id", new String[]{id})) {
                        while (rows.moveToNext()) {
                            record(writer, new JSONObject().put("type", "message").put("role", rows.getString(0))
                                    .put("text", rows.getString(1)).put("status", rows.getString(2)).put("job", rows.getString(3)));
                            messageCount++;
                        }
                    }
                }
            }
            record(writer, new JSONObject().put("type", "end").put("sessions", sessionCount).put("messages", messageCount));
            writer.flush();
            db.setTransactionSuccessful();
        } finally { db.endTransaction(); }
    }

    private static String line(BufferedReader reader) throws IOException, JSONException {
        StringBuilder result = new StringBuilder();
        int value;
        while ((value = reader.read()) != -1) {
            if (value == '\n') return result.toString();
            if (result.length() >= LINE_LIMIT) throw new JSONException("Backup record too large");
            result.append((char) value);
        }
        if (result.length() != 0) throw new JSONException("Truncated backup record");
        return null;
    }

    private static JSONObject read(BufferedReader reader) throws IOException, JSONException {
        String raw = line(reader);
        if (raw == null) throw new JSONException("Incomplete backup");
        // Native strict streaming parser: no recursion, comments, coercion or duplicate names.
        JSONObject row = new JSONObject();
        try (JsonReader json = new JsonReader(new StringReader(raw))) {
            json.setLenient(false);
            json.beginObject();
            while (json.hasNext()) {
                String name = json.nextName();
                if (name.length() > 32 || row.has(name)) throw new JSONException("Invalid record name");
                JsonToken token = json.peek();
                if (token == JsonToken.STRING) row.put(name, json.nextString());
                else if (token == JsonToken.NUMBER) {
                    String number = json.nextString();
                    if (!number.matches("0|[1-9][0-9]{0,18}")) throw new JSONException("Invalid integer");
                    try { row.put(name, Long.parseLong(number)); }
                    catch (NumberFormatException error) { throw new JSONException("Integer out of range"); }
                } else throw new JSONException("Only flat string/integer records are supported");
            }
            json.endObject();
            if (json.peek() != JsonToken.END_DOCUMENT) throw new JSONException("Trailing record data");
        }
        return row;
    }

    private static void keys(JSONObject row, String... expected) throws JSONException {
        Set<String> names = new HashSet<>();
        for (String name : expected) names.add(name);
        if (row.length() != names.size()) throw new JSONException("Invalid record fields");
        Iterator<String> found = row.keys();
        while (found.hasNext()) if (!names.contains(found.next())) throw new JSONException("Unknown field");
    }

    private static String text(JSONObject row, String key, int limit) throws JSONException {
        Object value = row.get(key);
        if (!(value instanceof String) || ((String) value).length() > limit) throw new JSONException("Invalid text");
        String result = (String) value;
        for (int i = 0; i < result.length(); i++) {
            char c = result.charAt(i);
            if (Character.isHighSurrogate(c)) {
                if (++i >= result.length() || !Character.isLowSurrogate(result.charAt(i))) throw new JSONException("Invalid Unicode");
            } else if (Character.isLowSurrogate(c)) throw new JSONException("Invalid Unicode");
        }
        return result;
    }

    private static long number(JSONObject row, String key) throws JSONException {
        Object value = row.get(key);
        if (!(value instanceof Integer || value instanceof Long) || ((Number) value).longValue() < 0) {
            throw new JSONException("Invalid record count");
        }
        return ((Number) value).longValue();
    }

    static long importArchive(ChatArchive archive, InputStream input) throws IOException, JSONException {
        BufferedReader reader = new BufferedReader(new InputStreamReader(input, StandardCharsets.UTF_8.newDecoder()
                .onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT)));
        JSONObject header = read(reader);
        keys(header, "type", "format", "version", "selected");
        if (!"header".equals(text(header, "type", 20)) || !FORMAT.equals(text(header, "format", 40))
                || number(header, "version") != 1) throw new JSONException("Unsupported backup");
        String selected = text(header, "selected", 256);
        if (selected.isEmpty()) throw new JSONException("Missing selected session");
        SQLiteDatabase db = archive.getWritableDatabase();
        db.beginTransaction();
        long sessionCount = 0, messageCount = 0;
        String active = null, selectedNew = null;
        boolean pending = false;
        try {
            // Main-database staging is disk-backed and on this transaction's pinned connection.
            // Both CREATE and DROP roll back with the import; no cleanup after a committed write.
            db.execSQL("CREATE TABLE backup_import_seen(old_id TEXT PRIMARY KEY)");
            while (true) {
                JSONObject row = read(reader);
                String type = text(row, "type", 20);
                if (type.equals("end")) {
                    keys(row, "type", "sessions", "messages");
                    if (sessionCount == 0 || number(row, "sessions") != sessionCount
                            || number(row, "messages") != messageCount || selectedNew == null || line(reader) != null) {
                        throw new JSONException("Backup footer does not match");
                    }
                    db.execSQL("INSERT OR REPLACE INTO selection(slot,sid) VALUES(1,?)", new Object[]{selectedNew});
                    db.execSQL("DROP TABLE backup_import_seen");
                    db.setTransactionSuccessful();
                    return sessionCount;
                }
                if (type.equals("session")) {
                    keys(row, "type", "id", "title", "draft");
                    String old = text(row, "id", 256);
                    if (old.isEmpty()) throw new JSONException("Empty session ID");
                    active = UUID.randomUUID().toString();
                    db.execSQL("INSERT INTO backup_import_seen(old_id) VALUES(?)", new Object[]{old});
                    db.execSQL("INSERT INTO sessions(id,title,draft) VALUES(?,?,?)", new Object[]{active,
                            text(row, "title", 120), text(row, "draft", ChatArchive.MAX_TEXT)});
                    if (old.equals(selected)) selectedNew = active;
                    pending = false;
                    sessionCount++;
                } else if (type.equals("message")) {
                    keys(row, "type", "role", "text", "status", "job");
                    if (active == null) throw new JSONException("Message without session");
                    String role = text(row, "role", 20), status = text(row, "status", 20), job = text(row, "job", 36);
                    if (!(role.equals("user") || role.equals("assistant"))
                            || !(status.equals("complete") || status.equals("pending") || status.equals("interrupted") || status.equals("error"))
                            || (!job.isEmpty() && !GatewayJobClient.validId(job))
                            || (role.equals("user") && (!status.equals("complete") || !job.isEmpty()))) {
                        throw new JSONException("Invalid message state");
                    }
                    if (status.equals("pending")) {
                        if (pending) throw new JSONException("Multiple pending replies");
                        pending = true;
                        if (BuildConfig.ASTRA_EMBEDDED || job.isEmpty()) status = "interrupted";
                    }
                    ContentValues values = new ContentValues();
                    values.put("sid", active); values.put("role", role); values.put("status", status);
                    values.put("text", text(row, "text", ChatArchive.MAX_TEXT));
                    if (!job.isEmpty()) values.put("job_id", job);
                    db.insertOrThrow("messages", null, values);
                    messageCount++;
                } else throw new JSONException("Unknown backup record");
            }
        } finally { db.endTransaction(); }
    }
}

