package com.nexa.dev;

import android.database.Cursor;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Gateway context is independent of how much history is stored locally. */
final class ChatHistory {
    private static final int CONTEXT_BYTES = 245_000;

    static final class View {
        final ChatArchive.Session session;
        final ChatArchive.Message pending;
        final ChatHistoryPage page;
        View(ChatArchive db, long pivot, boolean forward) throws JSONException {
            session = db.current();
            pending = db.pending(session.id);
            page = db.page(session.id, pivot, forward);
        }
    }

    static JSONArray context(ChatArchive db, String sessionId, String prompt) throws JSONException {
        int left = CONTEXT_BYTES - cost(prompt);
        if (left < 0) throw new JSONException("Prompt exceeds gateway context budget");
        List<JSONObject> recent = new ArrayList<>();
        try (Cursor rows = db.recentContext(sessionId)) {
            while (rows.moveToNext()) {
                String text = rows.getString(1);
                left -= cost(text);
                if (left < 0) break;
                recent.add(entry(rows.getString(0), text));
            }
        }
        JSONArray out = new JSONArray();
        for (int i = recent.size() - 1; i >= 0; i--) out.put(recent.get(i));
        return out.put(entry("user", prompt));
    }

    private static JSONObject entry(String role, String text) throws JSONException {
        return new JSONObject().put("role", role).put("content", text);
    }

    private static int cost(String text) {
        // Conservative bound for both the on-wire UTF-8 body and the server's ASCII JSON.
        int size = 64;
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            size += c < 32 || c >= 127 ? 6 : c == '"' || c == '\\' || c == '/' ? 2 : 1;
        }
        return size;
    }

    private ChatHistory() { }
}
