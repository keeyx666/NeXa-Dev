package com.nexa.dev;

import java.util.List;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** One bounded viewport, keyed by 64-bit database IDs. */
final class ChatHistoryPage {
    final long first, last;
    final boolean older, newer;
    final JSONArray items = new JSONArray();

    ChatHistoryPage(List<ChatArchive.Message> rows, boolean older, boolean newer) throws JSONException {
        first = rows.isEmpty() ? 0 : rows.get(0).id;
        last = rows.isEmpty() ? 0 : rows.get(rows.size() - 1).id;
        this.older = older;
        this.newer = newer;
        for (ChatArchive.Message row : rows) items.put(new JSONObject().put("localId", row.id)
                .put("role", row.role).put("status", row.status).put("text", row.text));
    }

    int partial(long id, String text) throws JSONException {
        for (int i = 0; i < items.length(); i++) {
            JSONObject row = items.getJSONObject(i);
            if (row.getLong("localId") == id) { row.put("text", text); return i; }
        }
        return -1;
    }
}
