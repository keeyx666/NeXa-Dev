package com.nexa.dev;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** A single caller owns each client instance; close only detaches local I/O. */
final class GatewayJobClient {
    // Only the separately packaged CI fixture has a loopback origin. Normal builds use HTTPS.
    private static final String BASE = BuildConfig.JOB_ORIGIN + "/v1/chat/jobs";
    private static final int MAX_RESPONSE = 400_000; // JSON can use six bytes per UTF-16 unit.
    private static final Pattern TOKEN = Pattern.compile("[A-Za-z0-9._~+/=-]{1,4096}");
    private volatile HttpURLConnection active;
    private volatile boolean closed;

    static boolean validId(String id) {
        if (id == null || id.length() != 36) return false;
        try { return UUID.fromString(id).toString().equals(id); }
        catch (IllegalArgumentException invalid) { return false; }
    }

    static boolean validToken(String token) {
        return token != null && TOKEN.matcher(token).matches();
    }

    static byte[] submission(String id, String model, JSONArray messages) throws JSONException {
        byte[] data = new JSONObject().put("id", id).put("model", model).put("messages", messages)
                .toString().getBytes(StandardCharsets.UTF_8);
        if (data.length > 256 * 1024) throw new JSONException("Konteks chat melewati batas gateway. Gunakan sesi baru.");
        return data;
    }

    JSONObject submit(String token, byte[] body) throws IOException, JSONException {
        return request(token, "POST", "", body, 202);
    }

    JSONObject get(String token, String id) throws IOException, JSONException {
        return request(token, "GET", jobPath(id), null, 200);
    }

    JSONObject cancel(String token, String id) throws IOException, JSONException {
        return request(token, "POST", jobPath(id) + "/cancel", new byte[]{'{', '}'}, 200);
    }

    private static String jobPath(String id) throws IOException {
        if (!validId(id)) throw new IOException("ID job tidak valid.");
        return "/" + id;
    }

    void close() {
        closed = true;
        HttpURLConnection connection = active;
        if (connection != null) connection.disconnect();
    }

    private JSONObject request(String token, String method, String path, byte[] body, int expected)
            throws IOException, JSONException {
        if (!validToken(token) || closed) throw new IOException("Sesi gateway tidak tersedia.");
        HttpURLConnection connection = (HttpURLConnection) new URL(BASE + path).openConnection();
        active = connection;
        try {
            if (closed) throw new IOException("Pengecekan dihentikan.");
            connection.setInstanceFollowRedirects(false);
            connection.setUseCaches(false);
            connection.setConnectTimeout(10000);
            connection.setReadTimeout(15000);
            connection.setRequestMethod(method);
            connection.setRequestProperty("Authorization", "Bearer " + token);
            connection.setRequestProperty("Accept", "application/json");
            connection.setRequestProperty("Cache-Control", "no-store");
            if (body != null) {
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                connection.setFixedLengthStreamingMode(body.length);
                try (OutputStream output = connection.getOutputStream()) { output.write(body); }
            }
            int status = connection.getResponseCode();
            TlsPinning.verify(connection);
            if (status != expected) throw new JobHttpException(status);
            String type = connection.getContentType();
            if (type == null || !"application/json".equalsIgnoreCase(type.split(";", 2)[0].trim())) {
                throw new IOException("Format respons job tidak valid.");
            }
            try (InputStream input = connection.getInputStream()) {
                ByteArrayOutputStream output = new ByteArrayOutputStream();
                byte[] buffer = new byte[4096];
                for (int count; (count = input.read(buffer)) != -1;) {
                    if (output.size() + count > MAX_RESPONSE) throw new IOException("Respons job terlalu besar.");
                    output.write(buffer, 0, count);
                }
                return new JSONObject(new String(output.toByteArray(), StandardCharsets.UTF_8));
            }
        } finally {
            active = null;
            connection.disconnect();
        }
    }

    static final class JobHttpException extends IOException {
        final int status;
        JobHttpException(int status) {
            super("HTTP " + status);
            this.status = status;
        }
    }
}
