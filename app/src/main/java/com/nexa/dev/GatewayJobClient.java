package com.nexa.dev;

import org.json.JSONArray;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import javax.net.ssl.HttpsURLConnection;

/** Authenticated, no-store transport for durable chat jobs. */
final class GatewayJobClient {
    private static final String BASE = "https://api.hainexa.com/v1/chat/jobs";
    private static final int MAX_RESPONSE = 160_000;
    private volatile HttpsURLConnection active;
    private volatile boolean cancelled;

    JSONObject submit(String token, String id, String model, JSONArray messages) throws Exception {
        JSONObject body = new JSONObject().put("id", id).put("model", model).put("messages", messages);
        return request(token, "POST", "", body);
    }

    JSONObject get(String token, String id) throws Exception {
        return request(token, "GET", "/" + id, null);
    }

    JSONObject cancel(String token, String id) throws Exception {
        return request(token, "POST", "/" + id + "/cancel", new JSONObject());
    }

    void close() {
        cancelled = true;
        HttpsURLConnection connection = active;
        if (connection != null) connection.disconnect();
    }

    private JSONObject request(String token, String method, String suffix, JSONObject body) throws Exception {
        if (token == null || token.isEmpty()) throw new IOException("Token sesi diperlukan.");
        HttpsURLConnection connection = (HttpsURLConnection) new URL(BASE + suffix).openConnection();
        active = connection;
        try {
            if (cancelled) throw new IOException("Permintaan dihentikan.");
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(15000);
            connection.setReadTimeout(20000);
            connection.setRequestMethod(method);
            connection.setRequestProperty("Authorization", "Bearer " + token);
            connection.setRequestProperty("Accept", "application/json");
            connection.setRequestProperty("Cache-Control", "no-store");
            if (body != null) {
                byte[] bytes = body.toString().getBytes(StandardCharsets.UTF_8);
                if (bytes.length > 256 * 1024) throw new IOException("Konteks chat melewati batas gateway.");
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                connection.setFixedLengthStreamingMode(bytes.length);
                try (OutputStream output = connection.getOutputStream()) { output.write(bytes); }
            }
            int code = connection.getResponseCode();
            InputStream input = code >= 200 && code < 300 ? connection.getInputStream() : connection.getErrorStream();
            String text = input == null ? "{}" : readLimited(input);
            if (code < 200 || code >= 300) throw new JobHttpException(code, "Gateway job gagal (HTTP " + code + ").");
            return new JSONObject(text);
        } finally {
            active = null;
            connection.disconnect();
        }
    }

    private static String readLimited(InputStream input) throws IOException {
        try (InputStream source = input; ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[4096];
            int total = 0;
            int count;
            while ((count = source.read(buffer)) != -1) {
                total += count;
                if (total > MAX_RESPONSE) throw new IOException("Respons job melewati batas ukuran.");
                output.write(buffer, 0, count);
            }
            return output.toString(StandardCharsets.UTF_8.name());
        }
    }

    static final class JobHttpException extends IOException {
        final int status;
        JobHttpException(int status, String message) { super(message); this.status = status; }
    }
}
