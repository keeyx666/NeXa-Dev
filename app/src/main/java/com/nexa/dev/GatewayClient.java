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
    interface Listener { void delta(String text) throws Exception; }
    private volatile HttpsURLConnection active;
    private volatile boolean cancelled;
    void cancel(){cancelled=true; HttpsURLConnection c=active; if(c!=null)c.disconnect();}
    void stream(String token,String model,JSONArray messages,Listener listener) throws Exception {
        if(token.isEmpty() || model.trim().isEmpty()) throw new IOException("Sesi gateway dan ID model diperlukan.");
        HttpsURLConnection c=(HttpsURLConnection)new URL(BASE+"/chat/completions").openConnection();
        active=c;
        try {
            if(cancelled) throw new IOException("Dibatalkan");
            c.setInstanceFollowRedirects(false); c.setConnectTimeout(15000); c.setReadTimeout(60000);
            c.setRequestMethod("POST"); c.setDoOutput(true);
            c.setRequestProperty("Authorization","Bearer "+token);
            c.setRequestProperty("Content-Type","application/json; charset=utf-8");
            c.setRequestProperty("Accept","text/event-stream");
            byte[] bytes=new JSONObject().put("model",model).put("messages",messages).put("stream",true).toString().getBytes(StandardCharsets.UTF_8);
            c.setFixedLengthStreamingMode(bytes.length);
            try(OutputStream out=c.getOutputStream()){out.write(bytes);}
            int code=c.getResponseCode();
            TlsPinning.verify(c);
            if(code!=200) throw new IOException(code==401 || code==403 ? "Akses gateway ditolak (HTTP "+code+")." : code==429 ? "Kuota atau batas permintaan tercapai." : "Gateway gagal (HTTP "+code+").");
            String contentType=c.getContentType();
            if(contentType==null || !contentType.toLowerCase(java.util.Locale.ROOT).startsWith("text/event-stream")) throw new IOException("Gateway tidak mengirim stream SSE.");
            try(BufferedReader reader=new BufferedReader(new InputStreamReader(c.getInputStream(),StandardCharsets.UTF_8))){
                SseReader.read(reader,listener,()->cancelled);
            }
        } finally {active=null;c.disconnect();}
    }
}
