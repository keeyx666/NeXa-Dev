package com.nexa.dev;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.SystemClock;
import android.text.InputFilter;
import android.text.InputType;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashSet;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Explicit, read-only catalog lookup. The bearer never leaves the dialog/request lifecycle. */
final class OwnerCatalog {
    private static final int MAX_BYTES = 256 * 1024;
    private static final String ENDPOINT = BuildConfig.JOB_ORIGIN + "/v1/models";

    static AlertDialog open(Activity host) {
        ChatPane pane = new ChatPane(host);
        LinearLayout form = pane.column();
        form.setPadding(pane.dp(20), pane.dp(8), pane.dp(20), pane.dp(8));
        pane.text(form, "Baca saja · Tidak mengubah model atau akses pengguna.", 14, ChatPane.TEXT);
        EditText session = new EditText(host);
        session.setSingleLine(true);
        session.setHint("Token sesi owner (tidak disimpan)");
        session.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        session.setImeOptions(EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        session.setSaveEnabled(false);
        session.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        session.setFilters(new InputFilter[]{new InputFilter.LengthFilter(4096)});
        form.addView(session);
        TextView status = pane.text(form, "Masukkan sesi owner aktif untuk memeriksa katalog.", 14, ChatPane.TEXT);
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        TextView models = pane.text(form, "", 16, ChatPane.TEXT);
        models.setTextIsSelectable(true);
        models.setVisibility(View.GONE);
        ScrollView scroll = new ScrollView(host);
        scroll.addView(form);
        AlertDialog dialog = new AlertDialog.Builder(host).setTitle("Katalog gateway NeXa").setView(scroll)
                .setNegativeButton("Tutup", null).setPositiveButton("Ambil katalog", null).create();
        Request[] active = {null};
        dialog.setOnDismissListener(d -> {
            session.setText("");
            if (active[0] != null) active[0].cancel();
        });
        dialog.setOnShowListener(d -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String bearer = session.getText().toString().trim();
            if (!GatewayJobClient.validToken(bearer)) {
                session.setError("Isi token sesi owner yang valid.");
                return;
            }
            session.setText("");
            session.setEnabled(false);
            v.setEnabled(false);
            models.setVisibility(View.GONE);
            models.setText("");
            status.setText("Mengambil katalog…");
            Request request = new Request();
            active[0] = request;
            new Thread(() -> {
                String label;
                String entries = "";
                try {
                    Set<String> ids = request.fetch(bearer);
                    label = ids.isEmpty() ? "Tidak ada model aktif yang diizinkan." : "Model aktif: " + ids.size();
                    entries = String.join("\n", ids);
                } catch (HttpFailure failure) {
                    label = failure.code == 401 || failure.code == 403 ? "Gateway menolak sesi owner."
                            : failure.code == 429 ? "Gateway sedang membatasi permintaan. Coba lagi nanti."
                            : "Katalog belum tersedia (HTTP " + failure.code + ").";
                } catch (IOException | JSONException failure) {
                    label = "Katalog belum bisa dibaca. Periksa koneksi ke gateway.";
                }
                String finalLabel = label, finalEntries = entries;
                host.runOnUiThread(() -> {
                    if (!dialog.isShowing() || host.isFinishing() || host.isDestroyed() || active[0] != request) return;
                    active[0] = null;
                    status.setText(finalLabel);
                    models.setText(finalEntries);
                    models.setVisibility(finalEntries.isEmpty() ? View.GONE : View.VISIBLE);
                    session.setEnabled(true);
                    v.setEnabled(true);
                });
            }, "nexa-owner-catalog").start();
        }));
        dialog.show();
        return dialog;
    }

    private static final class Request {
        private volatile HttpURLConnection active;
        private volatile boolean cancelled;

        void cancel() {
            cancelled = true;
            HttpURLConnection connection = active;
            if (connection != null) new Thread(connection::disconnect, "nexa-catalog-cancel").start();
        }

        Set<String> fetch(String bearer) throws IOException, JSONException {
            HttpURLConnection connection = (HttpURLConnection) new URL(ENDPOINT).openConnection();
            active = connection;
            try {
                if (cancelled) throw new IOException("Cancelled");
                connection.setRequestMethod("GET");
                connection.setInstanceFollowRedirects(false);
                connection.setUseCaches(false);
                connection.setConnectTimeout(8000);
                connection.setReadTimeout(12000);
                connection.setRequestProperty("Accept", "application/json");
                connection.setRequestProperty("Cache-Control", "no-store");
                connection.setRequestProperty("Authorization", "Bearer " + bearer);
                long deadline = SystemClock.elapsedRealtime() + 20000;
                int code = connection.getResponseCode();
                TlsPinning.verify(connection);
                if (code != 200) throw new HttpFailure(code);
                String type = connection.getContentType();
                if (type == null || !"application/json".equalsIgnoreCase(type.split(";", 2)[0].trim())) {
                    throw new IOException("Invalid media type");
                }
                try (InputStream in = connection.getInputStream()) {
                    ByteArrayOutputStream out = new ByteArrayOutputStream();
                    byte[] buffer = new byte[4096];
                    for (int n; (n = in.read(buffer)) != -1;) {
                        if (cancelled || SystemClock.elapsedRealtime() >= deadline || out.size() + n > MAX_BYTES) {
                            throw new IOException("Catalog read limit");
                        }
                        out.write(buffer, 0, n);
                    }
                    return parse(StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(out.toByteArray())).toString());
                }
            } finally {
                active = null;
                connection.disconnect();
            }
        }
    }

    private static Set<String> parse(String text) throws JSONException {
        JSONArray data = new JSONObject(text).getJSONArray("data");
        Set<String> ids = new LinkedHashSet<>();
        for (int i = 0; i < data.length(); i++) {
            Object value = data.getJSONObject(i).get("id");
            if (!(value instanceof String)) throw new JSONException("Invalid model ID");
            String id = (String) value;
            if (id.isEmpty() || id.length() > 160 || !id.equals(id.trim()) || id.codePoints().anyMatch(
                    c -> Character.isISOControl(c) || Character.getType(c) == Character.FORMAT
                            || Character.getType(c) == Character.LINE_SEPARATOR
                            || Character.getType(c) == Character.PARAGRAPH_SEPARATOR)) {
                throw new JSONException("Invalid model ID");
            }
            ids.add(id);
        }
        return ids;
    }

    private static final class HttpFailure extends IOException {
        final int code;
        HttpFailure(int code) { this.code = code; }
    }
}
