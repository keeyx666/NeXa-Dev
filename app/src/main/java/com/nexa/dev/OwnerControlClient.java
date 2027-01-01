package com.nexa.dev;

import android.os.SystemClock;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;

/**
 * Owner-only client for the control routes added in this batch.
 *
 * Every call is a fixed route on the build's gateway origin. The bearer is
 * supplied per call and never persisted; the response is bounded and parsed
 * strictly. No route here can widen a permission: the server decides.
 */
final class OwnerControlClient {
    private static final String ROOT = BuildConfig.JOB_ORIGIN + "/v1/owner";
    private static final int MAX_RESPONSE = 512 * 1024;
    private static final long DEADLINE_MS = 20_000L;

    private volatile HttpURLConnection active;
    private volatile boolean closed;

    static final class HttpFailure extends IOException {
        final int status;
        HttpFailure(int status) { super("HTTP " + status); this.status = status; }
    }

    JSONObject get(String path, String bearer) throws IOException, JSONException {
        return call("GET", path, bearer, null);
    }

    JSONObject post(String path, String bearer, JSONObject body) throws IOException, JSONException {
        return call("POST", path, bearer, body);
    }

    JSONObject put(String path, String bearer, JSONObject body) throws IOException, JSONException {
        return call("PUT", path, bearer, body);
    }

    JSONObject delete(String path, String bearer, JSONObject body) throws IOException, JSONException {
        return call("DELETE", path, bearer, body);
    }

    private JSONObject call(String method, String path, String bearer, JSONObject body)
            throws IOException, JSONException {
        if (closed || !GatewayJobClient.validToken(bearer)) {
            throw new IOException("Sesi owner tidak tersedia.");
        }
        byte[] encoded = body == null ? null : body.toString().getBytes(StandardCharsets.UTF_8);
        if (encoded != null && encoded.length > 128 * 1024) throw new IOException("Permintaan terlalu besar.");
        HttpURLConnection connection = (HttpURLConnection) new URL(ROOT + path).openConnection();
        active = connection;
        try {
            if (closed) throw new IOException("Permintaan ditutup.");
            connection.setRequestMethod(method);
            connection.setInstanceFollowRedirects(false);
            connection.setUseCaches(false);
            connection.setConnectTimeout(8000);
            connection.setReadTimeout(12000);
            connection.setRequestProperty("Authorization", "Bearer " + bearer);
            connection.setRequestProperty("Accept", "application/json");
            connection.setRequestProperty("Cache-Control", "no-store");
            long deadline = SystemClock.elapsedRealtime() + DEADLINE_MS;
            if (encoded != null) {
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                connection.setFixedLengthStreamingMode(encoded.length);
                try (OutputStream stream = connection.getOutputStream()) { stream.write(encoded); }
            }
            int status = connection.getResponseCode();
            TlsPinning.verify(connection);
            if (status != 200) throw new HttpFailure(status);
            String type = connection.getContentType();
            if (type == null || !"application/json".equalsIgnoreCase(type.split(";", 2)[0].trim())) {
                throw new IOException("Format respons tidak valid.");
            }
            try (InputStream stream = connection.getInputStream()) {
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                byte[] buffer = new byte[4096];
                for (int count; (count = stream.read(buffer)) != -1;) {
                    if (closed || SystemClock.elapsedRealtime() >= deadline
                            || out.size() + count > MAX_RESPONSE) {
                        throw new IOException("Respons melewati batas.");
                    }
                    out.write(buffer, 0, count);
                }
                if (closed || SystemClock.elapsedRealtime() >= deadline) {
                    throw new IOException("Permintaan kedaluwarsa.");
                }
                return new JSONObject(StandardCharsets.UTF_8.newDecoder()
                        .decode(ByteBuffer.wrap(out.toByteArray())).toString());
            }
        } finally {
            active = null;
            connection.disconnect();
        }
    }

    void close() {
        closed = true;
        HttpURLConnection connection = active;
        if (connection != null) new Thread(connection::disconnect, "nexa-control-cancel").start();
    }
}
