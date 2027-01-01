package com.nexa.dev;

import android.util.JsonReader;
import android.util.JsonToken;
import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.StringReader;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.util.HashSet;
import java.util.Iterator;
import java.util.Set;
import org.json.JSONException;
import org.json.JSONObject;

/** Bounded flat JSONL records: strict UTF-8, duplicate rejection and exact field types. */
final class BackupRecords {
    private static final int LINE_LIMIT = 600_000;
    private BackupRecords() { }

    static BufferedReader reader(InputStream input) {
        return new BufferedReader(new InputStreamReader(input, StandardCharsets.UTF_8.newDecoder()
                .onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT)));
    }
    static void write(BufferedWriter writer, JSONObject row) throws IOException {
        String encoded = row.toString();
        if (encoded == null || encoded.length() > LINE_LIMIT) throw new IOException("Invalid backup record");
        writer.write(encoded); writer.write('\n');
    }
    static String line(BufferedReader reader) throws IOException, JSONException {
        StringBuilder value = new StringBuilder();
        for (int next; (next = reader.read()) != -1;) {
            if (next == '\n') return value.toString();
            if (value.length() >= LINE_LIMIT) throw new JSONException("Backup record too large");
            value.append((char) next);
        }
        if (value.length() != 0) throw new JSONException("Truncated backup record");
        return null;
    }
    static JSONObject read(BufferedReader reader) throws IOException, JSONException {
        String raw = line(reader);
        if (raw == null) throw new JSONException("Incomplete backup");
        JSONObject row = new JSONObject();
        try (JsonReader json = new JsonReader(new StringReader(raw))) {
            json.setLenient(false); json.beginObject();
            while (json.hasNext()) {
                String key = json.nextName();
                if (key.length() > 32 || row.has(key)) throw new JSONException("Invalid record name");
                if (json.peek() == JsonToken.STRING) row.put(key, json.nextString());
                else if (json.peek() == JsonToken.NUMBER) {
                    String number = json.nextString();
                    if (!number.matches("0|[1-9][0-9]{0,18}")) throw new JSONException("Invalid integer");
                    try { row.put(key, Long.parseLong(number)); }
                    catch (NumberFormatException invalid) { throw new JSONException("Integer out of range"); }
                } else throw new JSONException("Flat string/integer record required");
            }
            json.endObject();
            if (json.peek() != JsonToken.END_DOCUMENT) throw new JSONException("Trailing data");
        }
        return row;
    }
    static void keys(JSONObject row, String... expected) throws JSONException {
        Set<String> names = new HashSet<>();
        for (String key : expected) names.add(key);
        if (row.length() != names.size()) throw new JSONException("Invalid record fields");
        Iterator<String> found = row.keys();
        while (found.hasNext()) if (!names.contains(found.next())) throw new JSONException("Unknown field");
    }
    static String text(JSONObject row, String key, int limit) throws JSONException {
        Object value = row.get(key);
        if (!(value instanceof String)) throw new JSONException("String required");
        try { StudioStore.validate((String) value, limit); }
        catch (IllegalArgumentException invalid) { throw new JSONException("Invalid text"); }
        return (String) value;
    }
    static long number(JSONObject row, String key) throws JSONException {
        Object value = row.get(key);
        if (!(value instanceof Integer || value instanceof Long) || ((Number) value).longValue() < 0) {
            throw new JSONException("Nonnegative integer required");
        }
        return ((Number) value).longValue();
    }
}
