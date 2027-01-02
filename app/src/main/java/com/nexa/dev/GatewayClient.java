package com.nexa.dev;

import org.json.JSONArray;
import org.json.JSONObject;
import java.io.*;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import javax.net.ssl.HttpsURLConnection;

/** Talks only to the NeXa gateway, not directly to a provider. */
final class GatewayClient {
    private static final String BASE="https://api.hainexa.com/v1";
    interface Listener {
        void delta(String text) throws Exception;
        default void usage(int completionTokens) { }
    }
    /** Optional: a tool the gateway is running for this reply. */
    interface ToolListener { void tool(String name, String status); }

    /** Only deliberate, credential-free HTTP notices are safe to display to the owner. */
    static final class RequestException extends IOException {
        RequestException(String notice) { super(notice); }
    }

    static String httpNotice(int code, String retryAfter) {
        if (code == 401 || code == 403) return "Akses gateway ditolak (HTTP " + code + ").";
        if (code != 429) return "Gateway gagal (HTTP " + code + ").";
        String wait = " Coba lagi nanti.";
        if (retryAfter != null && retryAfter.matches("[1-9][0-9]{0,3}")) {
            int seconds = Integer.parseInt(retryAfter);
            if (seconds <= 3600) wait = " Coba lagi dalam " + seconds + " detik.";
        }
        return "Kuota atau batas permintaan provider tercapai." + wait
                + " Tidak ada pengiriman ulang otomatis. Bila router llama.cpp lokal tersedia, pilih model local/... di Gateway.";
    }

    private volatile HttpsURLConnection active;
    private volatile boolean cancelled;
    void cancel(){cancelled=true; HttpsURLConnection c=active; if(c!=null)c.disconnect();}
    void stream(String token,String model,JSONArray messages,Listener listener) throws Exception {
        stream(token, model, messages, listener, null);
    }

    void stream(String token,String model,JSONArray messages,Listener listener,ToolListener tools) throws Exception {
        if(token.isEmpty() || model.trim().isEmpty()) throw new IOException("Sesi gateway dan ID model diperlukan.");
        HttpsURLConnection c=(HttpsURLConnection)new URL(BASE+"/chat/completions").openConnection();
        active=c;
        try {
            if(cancelled) throw new IOException("Dibatalkan");
            // Read timeout bounds an idle interval, not the duration of an active stream.
            c.setInstanceFollowRedirects(false); c.setConnectTimeout(15000); c.setReadTimeout(120000);
            c.setRequestMethod("POST"); c.setDoOutput(true);
            c.setRequestProperty("Authorization","Bearer "+token);
            c.setRequestProperty("Content-Type","application/json; charset=utf-8");
            c.setRequestProperty("Accept","text/event-stream");
            c.setRequestProperty("Accept-Encoding", "identity");
            byte[] bytes=new JSONObject().put("model",model).put("messages",messages).put("stream",true).toString().getBytes(StandardCharsets.UTF_8);
            c.setFixedLengthStreamingMode(bytes.length);
            try(OutputStream out=c.getOutputStream()){out.write(bytes);}
            int code=c.getResponseCode();
            TlsPinning.verify(c);
            if (code != 200) throw new RequestException(httpNotice(code, c.getHeaderField("Retry-After")));
            String contentType=c.getContentType();
            if(contentType==null || !contentType.toLowerCase(java.util.Locale.ROOT).startsWith("text/event-stream")) throw new IOException("Gateway tidak mengirim stream SSE.");
            try(BufferedReader reader=new BufferedReader(new InputStreamReader(c.getInputStream(),StandardCharsets.UTF_8))){
                SseReader.read(reader,listener,()->cancelled,0,new int[]{0},tools);
            }
        } finally {active=null;c.disconnect();}
    }
}
