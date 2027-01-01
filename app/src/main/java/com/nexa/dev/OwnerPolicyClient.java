package com.nexa.dev;

import android.os.SystemClock;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import org.json.JSONException;
import org.json.JSONObject;

/** Resolves only fixed owner-policy routes on the build's gateway origin. */
final class OwnerPolicyClient {
    private static final String ROOT = BuildConfig.JOB_ORIGIN + "/v1/owner/public-policy";
    private static final long MAX_REVISION = 999_999_999_999_999L;
    private volatile boolean closed;
    private volatile HttpURLConnection connection;

    enum Action {
        READ("GET", ""), SAVE("PUT", ""), AUDIT("GET", "/audit"), RESTORE("POST", "/rollback");
        final String method, path;
        Action(String method, String path) { this.method = method; this.path = path; }
        boolean writes() { return this == SAVE || this == RESTORE; }
    }

    static long revision(JSONObject object, String key) throws JSONException {
        Object value = object.get(key);
        if (value instanceof Integer || value instanceof Long) {
            long number = ((Number) value).longValue();
            if (number >= 0 && number <= MAX_REVISION) return number;
        }
        throw new JSONException("Invalid revision");
    }

    JSONObject call(Action action, String bearer, JSONObject body, long before) throws IOException, JSONException {
        if (closed || !GatewayJobClient.validToken(bearer) || action.writes() != (body != null)
                || before < 0 || before > MAX_REVISION || (before != 0 && action != Action.AUDIT)) {
            throw new IOException("Invalid policy request");
        }
        byte[] encoded = body == null ? null : body.toString().getBytes(StandardCharsets.UTF_8);
        if (encoded != null && encoded.length > 128 * 1024) throw new TooLarge();
        String query = before == 0 ? "" : "?before=" + before;
        HttpURLConnection request = (HttpURLConnection) new URL(ROOT + action.path + query).openConnection();
        connection = request;
        try {
            if (closed) throw new IOException("Request closed");
            request.setRequestMethod(action.method);
            request.setInstanceFollowRedirects(false);
            request.setUseCaches(false);
            request.setConnectTimeout(8000);
            request.setReadTimeout(12000);
            request.setRequestProperty("Authorization", "Bearer " + bearer);
            request.setRequestProperty("Accept", "application/json");
            request.setRequestProperty("Cache-Control", "no-store");
            long deadline = SystemClock.elapsedRealtime() + 22000;
            if (encoded != null) {
                request.setDoOutput(true);
                request.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                request.setFixedLengthStreamingMode(encoded.length);
                try (OutputStream stream = request.getOutputStream()) { stream.write(encoded); }
            }
            int status = request.getResponseCode();
            TlsPinning.verify(request);
            if (status != 200) throw new HttpFailure(status);
            String type = request.getContentType();
            if (type == null || !"application/json".equalsIgnoreCase(type.split(";", 2)[0].trim())) {
                throw new IOException("Unexpected policy response");
            }
            try (InputStream stream = request.getInputStream()) {
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                byte[] buffer = new byte[4096];
                for (int n; (n = stream.read(buffer)) != -1;) {
                    if (closed || SystemClock.elapsedRealtime() >= deadline || out.size() + n > 512 * 1024) {
                        throw new IOException("Policy response limit");
                    }
                    out.write(buffer, 0, n);
                }
                if (closed || SystemClock.elapsedRealtime() >= deadline) throw new IOException("Request expired");
                return new JSONObject(StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(out.toByteArray())).toString());
            }
        } finally {
            connection = null;
            request.disconnect();
        }
    }

    void close() {
        closed = true;
        HttpURLConnection request = connection;
        if (request != null) new Thread(request::disconnect, "nexa-policy-cancel").start();
    }

    static final class HttpFailure extends IOException {
        final int status;
        HttpFailure(int status) { this.status = status; }
    }
    static final class TooLarge extends IOException { }
}
