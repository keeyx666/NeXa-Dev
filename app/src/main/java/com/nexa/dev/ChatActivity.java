package com.nexa.dev;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.os.SystemClock;
import android.text.InputFilter;
import android.text.InputType;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Chat is separate from the existing offline model evaluation surfaces. */
public final class ChatActivity extends Activity {
    private static final String RECORD = "snapshot";
    private static final int STORAGE_LIMIT = 1_000_000;
    private SharedPreferences preferences;
    private ChatState state;
    private EditText composer;
    private TextView notice;
    private TextView liveReply;
    private Button send;
    private Button stop;
    private ScrollView transcript;
    private GatewayClient call;
    private JSONObject reply;
    private String token = "";
    private String model = "";
    private boolean closed;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        preferences = getSharedPreferences("nexa_chat", MODE_PRIVATE);
        model = preferences.getString("model", "");
        try {
            String raw = preferences.getString(RECORD, null);
            if (raw != null && raw.length() > STORAGE_LIMIT) throw new JSONException("Snapshot too large");
            state = raw == null ? ChatState.empty() : new ChatState(raw);
            render(state.recover() ? "Balasan yang belum selesai ditandai terputus. Tidak dikirim ulang." : "");
        } catch (JSONException | ClassCastException invalid) {
            state = null;
            render("Riwayat tidak bisa dibaca. Data tersimpan tidak dihapus atau ditimpa.");
        }
    }

    private int dp(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }

    private LinearLayout column() {
        LinearLayout view = new LinearLayout(this);
        view.setOrientation(LinearLayout.VERTICAL);
        return view;
    }

    private TextView label(LinearLayout parent, String text, int size) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextSize(size);
        view.setPadding(0, dp(5), 0, dp(5));
        parent.addView(view, new LinearLayout.LayoutParams(-1, -2));
        return view;
    }

    private Button button(LinearLayout row, String name, Runnable action) {
        Button view = new Button(this);
        view.setText(name);
        view.setAllCaps(false);
        view.setMinHeight(dp(48));
        view.setMinimumWidth(0);
        view.setMinWidth(0);
        view.setOnClickListener(v -> action.run());
        row.addView(view, new LinearLayout.LayoutParams(0, -2, 1));
        return view;
    }

    private void render(String message) {
        composer = null;
        liveReply = null;
        LinearLayout root = column();
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            v.setPadding(dp(16) + insets.getSystemWindowInsetLeft(), dp(8) + insets.getSystemWindowInsetTop(),
                    dp(16) + insets.getSystemWindowInsetRight(), dp(8) + insets.getSystemWindowInsetBottom());
            return insets;
        });
        label(root, "NeXa Dev", 26);
        LinearLayout navigation = new LinearLayout(this);
        root.addView(navigation);
        button(navigation, "Sesi chat", this::chooseSession).setEnabled(state != null && call == null);
        button(navigation, "Gateway", this::configure).setEnabled(state != null && call == null);
        button(navigation, "Model Lab", () -> startActivity(new Intent(this, MainActivity.class)));
        notice = label(root, message, 14);
        notice.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        notice.setVisibility(message.isEmpty() ? View.GONE : View.VISIBLE);
        if (state == null) { setContentView(root); return; }
        transcript = new ScrollView(this);
        root.addView(transcript, new LinearLayout.LayoutParams(-1, 0, 1));
        LinearLayout messages = column();
        transcript.addView(messages);
        try {
            String title = state.current().getString("title");
            label(messages, title, 21);
            JSONArray items = state.messages();
            if (items.length() == 0) {
                label(messages, token.isEmpty() ? "Mode offline: menyimpan pesan, tanpa jawaban AI. Atur Gateway untuk menguji balasan." : "Tulis pesan untuk menguji gateway NeXa.", 16);
            }
            for (int i = 0; i < items.length(); i++) {
                JSONObject item = items.getJSONObject(i);
                String role = item.getString("role"), status = item.getString("status");
                String speaker = role.equals("user") ? "Anda" : "NeXa";
                if (status.equals("interrupted")) speaker += " · terputus";
                if (status.equals("error")) speaker += " · gagal";
                label(messages, speaker, 14);
                String text = item.getString("text");
                if (text.isEmpty() && status.equals("pending")) text = "Menunggu balasan…";
                if (text.isEmpty() && status.equals("interrupted")) text = "Tidak ada balasan yang tersimpan.";
                if (text.isEmpty() && status.equals("error")) text = "Gateway tidak mengembalikan balasan.";
                TextView body = label(messages, text, 17);
                body.setTextIsSelectable(true);
                if (item == reply) liveReply = body;
            }
            composer = new EditText(this);
            composer.setHint("Tulis pesan");
            composer.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
            composer.setMaxLines(4);
            composer.setFilters(new InputFilter[]{new InputFilter.LengthFilter(ChatState.MAX_TEXT)});
            composer.setText(state.draft());
            composer.setEnabled(call == null);
            root.addView(composer, new LinearLayout.LayoutParams(-1, -2));
            LinearLayout actions = new LinearLayout(this);
            root.addView(actions);
            send = button(actions, token.isEmpty() ? "Simpan offline" : "Kirim", this::submit);
            stop = button(actions, "Hentikan", this::cancel);
            send.setEnabled(call == null);
            stop.setEnabled(call != null);
        } catch (JSONException invalid) { showNotice("Sesi tidak bisa dibaca."); }
        root.setFocusableInTouchMode(true);
        setContentView(root);
        root.requestFocus();
        scrollToLatest();
    }

    private void scrollToLatest() {
        if (transcript != null) {
            ScrollView view = transcript;
            view.post(() -> view.scrollTo(0, view.getChildAt(0).getBottom()));
        }
    }

    private void showNotice(String text) {
        notice.setText(text);
        notice.setVisibility(text.isEmpty() ? View.GONE : View.VISIBLE);
    }

    private void save() throws JSONException {
        String raw = state.encode();
        if (raw.length() > STORAGE_LIMIT) throw new JSONException("Penyimpanan chat mencapai batas.");
        if (!preferences.edit().putString(RECORD, raw).commit()) throw new JSONException("Tidak bisa menyimpan chat ke perangkat.");
    }

    private void rememberDraft() throws JSONException { if (composer != null && call == null) state.draft(composer.getText().toString()); }

    private void chooseSession() {
        if (state == null || call != null) return;
        JSONArray sessions = state.sessions();
        String[] titles = new String[sessions.length()];
        for (int i = 0; i < titles.length; i++) titles[i] = sessions.optJSONObject(i).optString("title");
        new AlertDialog.Builder(this).setTitle("Sesi chat")
                .setItems(titles, (d, index) -> changeSession(index))
                .setPositiveButton("Chat baru", (d, n) -> changeSession(-1))
                .setNegativeButton("Tutup", null).show();
    }

    private void changeSession(int index) {
        String before = null;
        try {
            rememberDraft();
            before = state.encode();
            if (index < 0) state.create();
            else state.select(state.sessions().getJSONObject(index).getString("id"));
            save();
            render("");
        } catch (JSONException invalid) { rollback(before); showNotice(invalid.getMessage()); }
    }

    private void rollback(String raw) {
        if (raw != null) try { state = new ChatState(raw); } catch (JSONException ignored) { /* Original was generated in memory. */ }
    }

    private void configure() {
        LinearLayout fields = column();
        fields.setPadding(dp(20), dp(6), dp(20), dp(6));
        label(fields, "api.hainexa.com · memerlukan gateway yang sudah dikonfigurasi", 14);
        EditText modelField = new EditText(this);
        modelField.setHint("ID model yang diizinkan gateway");
        modelField.setSingleLine();
        modelField.setFilters(new InputFilter[]{new InputFilter.LengthFilter(160)});
        modelField.setText(model);
        fields.addView(modelField);
        EditText tokenField = new EditText(this);
        tokenField.setHint("Token sesi gateway (tidak disimpan)");
        tokenField.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        tokenField.setSaveEnabled(false);
        tokenField.setFilters(new InputFilter[]{new InputFilter.LengthFilter(4096)});
        fields.addView(tokenField);
        new AlertDialog.Builder(this).setTitle("Gateway NeXa").setView(fields)
                .setNegativeButton("Batal", null)
                .setNeutralButton("Mode offline", (d, n) -> { token = ""; refreshSettings("Mode offline aktif."); })
                .setPositiveButton("Terapkan", (d, n) -> {
                    String id = modelField.getText().toString().trim();
                    String access = tokenField.getText().toString().trim();
                    if (id.isEmpty() || access.isEmpty() || !access.matches("[A-Za-z0-9._~+/=-]+")) {
                        showNotice("Isi ID model dan token sesi gateway yang valid."); return;
                    }
                    model = id;
                    token = access;
                    preferences.edit().putString("model", model).apply();
                    refreshSettings("Mode gateway aktif. Koneksi diuji saat pesan dikirim.");
                }).show();
    }

    private void refreshSettings(String message) {
        try { rememberDraft(); render(message); }
        catch (JSONException invalid) { showNotice("Draf tidak bisa dipertahankan."); }
    }

    private void submit() {
        if (state == null || composer == null || call != null) return;
        String prompt = composer.getText().toString();
        if (prompt.trim().isEmpty()) { showNotice("Tulis pesan terlebih dahulu."); return; }
        String before = null;
        try {
            state.draft(prompt);
            before = state.encode();
            JSONObject pending = state.begin(prompt);
            if (token.isEmpty()) {
                JSONArray items = state.messages();
                items.remove(items.length() - 1);
                save();
                render("Pesan disimpan offline dan belum dikirim ke gateway.");
                return;
            }
            JSONArray request = state.requestMessages("");
            save();
            GatewayClient client = new GatewayClient();
            call = client;
            reply = pending;
            String access = token, id = model;
            render("Menghubungi gateway NeXa…");
            new Thread(() -> receive(client, access, id, request), "nexa-chat").start();
        } catch (JSONException invalid) { rollback(before); showNotice(invalid.getMessage()); }
    }

    private void receive(GatewayClient client, String access, String id, JSONArray request) {
        StringBuilder buffer = new StringBuilder();
        long[] last = {0};
        try {
            client.stream(access, id, request, delta -> {
                buffer.append(delta);
                long now = SystemClock.elapsedRealtime();
                if (now - last[0] >= 300) {
                    last[0] = now;
                    String text = buffer.toString();
                    runOnUiThread(() -> applyReply(client, text, "pending", ""));
                }
            });
            String result = buffer.toString();
            runOnUiThread(() -> applyReply(client, result, "complete", "Balasan tersimpan."));
        } catch (Exception failure) {
            String partial = buffer.toString();
            runOnUiThread(() -> applyReply(client, partial, "error", "Balasan gagal. Periksa jaringan, izin model, atau token sesi gateway."));
        }
    }

    private void applyReply(GatewayClient client, String text, String status, String feedback) {
        if (closed || call != client || reply == null) return;
        String message = feedback;
        try {
            reply.put("text", text).put("status", status);
            save();
        } catch (JSONException failure) { message = "Gagal menyimpan balasan ke perangkat."; }
        if (status.equals("pending")) {
            if (liveReply != null) liveReply.setText(text);
            showNotice(message);
        } else {
            call = null;
            reply = null;
            render(message);
        }
    }

    private void cancel() {
        GatewayClient client = call;
        if (client == null || reply == null) return;
        String partial = reply.optString("text");
        applyReply(client, partial, "interrupted", "Balasan dihentikan.");
        new Thread(client::cancel, "nexa-chat-cancel").start();
    }

    @Override protected void onStop() {
        super.onStop();
        if (state != null && call == null) try { rememberDraft(); save(); }
        catch (JSONException failure) { showNotice("Gagal menyimpan sesi atau draf."); }
    }

    @Override protected void onDestroy() {
        closed = true;
        GatewayClient client = call;
        if (client != null) new Thread(client::cancel, "nexa-chat-close").start();
        super.onDestroy();
    }
}
