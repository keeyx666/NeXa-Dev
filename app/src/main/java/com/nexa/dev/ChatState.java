package com.nexa.dev;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.util.UUID;

/** Versioned local chat state. Pending gateway jobs are never submitted twice. */
final class ChatState {
    static final int MAX_SESSIONS = 40, MAX_MESSAGES = 200, MAX_TEXT = 64000;
    private final JSONArray sessions;
    private String selected;

    ChatState(String raw) throws JSONException {
        JSONObject root = new JSONObject(raw);
        if (root.getInt("version") != 1) throw new JSONException("Unsupported chat version");
        sessions = root.getJSONArray("sessions");
        selected = root.getString("selected");
        if (sessions.length() > MAX_SESSIONS) throw new JSONException("Too many sessions");
        java.util.HashSet<String> ids = new java.util.HashSet<>();
        for (int i = 0; i < sessions.length(); i++) {
            JSONObject session = sessions.getJSONObject(i);
            String id = session.getString("id");
            if (id.isEmpty() || !ids.add(id)) throw new JSONException("Invalid session id");
            if (session.getString("title").length() > 120 || session.getString("draft").length() > MAX_TEXT) throw new JSONException("Invalid session text");
            JSONArray messages = session.getJSONArray("messages");
            if (messages.length() > MAX_MESSAGES) throw new JSONException("Too many messages");
            for (int j = 0; j < messages.length(); j++) {
                JSONObject message = messages.getJSONObject(j);
                String role = message.getString("role"), status = message.getString("status");
                if (!(role.equals("user") || role.equals("assistant"))) throw new JSONException("Invalid message role");
                if (!(status.equals("complete") || status.equals("pending") || status.equals("interrupted") || status.equals("error"))) throw new JSONException("Invalid message status");
                if (message.getString("text").length() > MAX_TEXT) throw new JSONException("Message too long");
                if (role.equals("user") && !status.equals("complete")) throw new JSONException("Invalid user status");
                if (!message.optString("jobId").isEmpty()) {
                    try { UUID.fromString(message.getString("jobId")); }
                    catch (IllegalArgumentException invalid) { throw new JSONException("Invalid job id"); }
                }
            }
        }
        if (sessions.length() == 0) create();
        else if (!ids.contains(selected)) throw new JSONException("Unknown selected session");
    }

    static ChatState empty() throws JSONException {
        JSONObject root = new JSONObject().put("version", 1).put("selected", "").put("sessions", new JSONArray());
        return new ChatState(root.toString());
    }

    String encode() throws JSONException {
        return new JSONObject().put("version", 1).put("selected", selected).put("sessions", sessions).toString();
    }

    JSONArray sessions() { return sessions; }

    JSONObject current() throws JSONException {
        for (int i = 0; i < sessions.length(); i++) {
            JSONObject session = sessions.getJSONObject(i);
            if (session.getString("id").equals(selected)) return session;
        }
        throw new JSONException("No selected session");
    }

    void select(String id) throws JSONException {
        for (int i = 0; i < sessions.length(); i++) {
            if (sessions.getJSONObject(i).getString("id").equals(id)) { selected = id; return; }
        }
        throw new JSONException("Unknown session");
    }

    void create() throws JSONException {
        if (sessions.length() >= MAX_SESSIONS) throw new JSONException("Batas 40 sesi tercapai. Ekspor untuk menyimpan arsip.");
        selected = UUID.randomUUID().toString();
        sessions.put(new JSONObject().put("id", selected).put("title", "Chat baru").put("draft", "").put("messages", new JSONArray()));
    }

    JSONArray messages() throws JSONException { return current().getJSONArray("messages"); }
    String draft() throws JSONException { return current().getString("draft"); }
    void draft(String value) throws JSONException {
        if (value.length() > MAX_TEXT) throw new JSONException("Draft terlalu panjang");
        current().put("draft", value);
    }

    JSONObject begin(String prompt) throws JSONException {
        if (prompt.trim().isEmpty() || prompt.length() > MAX_TEXT) throw new JSONException("Pesan kosong atau terlalu panjang");
        JSONArray items = messages();
        if (items.length() + 2 > MAX_MESSAGES) throw new JSONException("Batas pesan sesi tercapai");
        if (items.length() == 0) current().put("title", prompt.trim().substring(0, Math.min(60, prompt.trim().length())));
        items.put(new JSONObject().put("role", "user").put("text", prompt).put("status", "complete"));
        JSONObject reply = new JSONObject().put("role", "assistant").put("text", "").put("status", "pending");
        items.put(reply);
        draft("");
        return reply;
    }

    JSONObject pendingReply() throws JSONException {
        JSONArray items = messages();
        for (int i = items.length() - 1; i >= 0; i--) {
            JSONObject item = items.getJSONObject(i);
            if (item.getString("role").equals("assistant") && item.getString("status").equals("pending")) return item;
        }
        return null;
    }

    boolean recover() throws JSONException {
        boolean changed = false;
        for (int i = 0; i < sessions.length(); i++) {
            JSONArray items = sessions.getJSONObject(i).getJSONArray("messages");
            for (int j = 0; j < items.length(); j++) {
                JSONObject item = items.getJSONObject(j);
                if (item.getString("status").equals("pending") && item.optString("jobId").isEmpty()) {
                    item.put("status", "interrupted");
                    changed = true;
                }
            }
        }
        return changed;
    }

    JSONArray requestMessages(String systemPrompt) throws JSONException {
        JSONArray out = new JSONArray();
        if (!systemPrompt.trim().isEmpty()) out.put(new JSONObject().put("role", "system").put("content", systemPrompt));
        JSONArray items = messages();
        for (int i = 0; i < items.length(); i++) {
            JSONObject item = items.getJSONObject(i);
            if (item.getString("status").equals("complete")) out.put(new JSONObject().put("role", item.getString("role")).put("content", item.getString("text")));
        }
        return out;
    }
}
