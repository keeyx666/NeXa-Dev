package com.nexa.dev;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.util.UUID;

/** Versioned local chat state. Pending requests are never replayed on recovery. */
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
            JSONObject s = sessions.getJSONObject(i);
            String id = s.getString("id");
            if (id.isEmpty() || !ids.add(id)) throw new JSONException("Invalid session id");
            if (s.getString("title").length() > 120 || s.getString("draft").length() > MAX_TEXT) throw new JSONException("Invalid session text");
            JSONArray messages = s.getJSONArray("messages");
            if (messages.length() > MAX_MESSAGES) throw new JSONException("Too many messages");
            for (int j = 0; j < messages.length(); j++) {
                JSONObject m = messages.getJSONObject(j);
                String role = m.getString("role"), status = m.getString("status");
                if (!(role.equals("user") || role.equals("assistant")) || !(status.equals("complete") || status.equals("pending") || status.equals("interrupted") || status.equals("error")) || m.getString("text").length() > MAX_TEXT) throw new JSONException("Invalid message");
                if (role.equals("user") && !status.equals("complete")) throw new JSONException("Invalid user status");
            }
        }
        if (sessions.length() == 0) create();
        else if (!ids.contains(selected)) throw new JSONException("Unknown selected session");
    }
    static ChatState empty() throws JSONException { return new ChatState("{\"version\":1,\"selected\":\"\",\"sessions\":[]}"); }
    String encode() throws JSONException { return new JSONObject().put("version",1).put("selected",selected).put("sessions",sessions).toString(); }
    JSONArray sessions() { return sessions; }
    JSONObject current() throws JSONException {
        for (int i=0;i<sessions.length();i++) { JSONObject s=sessions.getJSONObject(i); if(s.getString("id").equals(selected)) return s; }
        throw new JSONException("No selected session");
    }
    void select(String id) throws JSONException {
        for (int i=0;i<sessions.length();i++) if(sessions.getJSONObject(i).getString("id").equals(id)) {selected=id; return;}
        throw new JSONException("Unknown session");
    }
    void create() throws JSONException {
        if(sessions.length() >= MAX_SESSIONS) throw new JSONException("Batas 40 sesi tercapai. Ekspor untuk menyimpan arsip.");
        selected=UUID.randomUUID().toString();
        sessions.put(new JSONObject().put("id",selected).put("title","Chat baru").put("draft","").put("messages",new JSONArray()));
    }
    JSONArray messages() throws JSONException {return current().getJSONArray("messages");}
    String draft() throws JSONException {return current().getString("draft");}
    void draft(String value) throws JSONException {if(value.length()>MAX_TEXT) throw new JSONException("Draft terlalu panjang"); current().put("draft",value);}
    JSONObject begin(String prompt) throws JSONException {
        if(prompt.trim().isEmpty() || prompt.length()>MAX_TEXT) throw new JSONException("Pesan kosong atau terlalu panjang");
        JSONArray ms=messages();
        if(ms.length()+2>MAX_MESSAGES) throw new JSONException("Batas pesan sesi tercapai");
        if(ms.length()==0) current().put("title",prompt.replaceAll("\\s+"," ").substring(0,Math.min(60,prompt.replaceAll("\\s+"," ").length())));
        ms.put(new JSONObject().put("role","user").put("text",prompt).put("status","complete"));
        JSONObject reply=new JSONObject().put("role","assistant").put("text","").put("status","pending");
        ms.put(reply); draft(""); return reply;
    }
    boolean recover() throws JSONException {
        boolean changed=false;
        for(int i=0;i<sessions.length();i++) {
            JSONArray ms=sessions.getJSONObject(i).getJSONArray("messages");
            for(int j=0;j<ms.length();j++) {JSONObject m=ms.getJSONObject(j); if(m.getString("status").equals("pending")) {m.put("status","interrupted"); changed=true;}}
        }
        return changed;
    }
    JSONArray requestMessages(String systemPrompt) throws JSONException {
        JSONArray out=new JSONArray();
        if(!systemPrompt.trim().isEmpty()) out.put(new JSONObject().put("role","system").put("content",systemPrompt));
        JSONArray ms=messages();
        for(int i=0;i<ms.length();i++) {JSONObject m=ms.getJSONObject(i); if(m.getString("status").equals("complete")) out.put(new JSONObject().put("role",m.getString("role")).put("content",m.getString("text")));}
        return out;
    }
}
