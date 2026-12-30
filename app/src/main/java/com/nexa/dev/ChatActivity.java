package com.nexa.dev;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.text.InputFilter;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.EditText;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Native chat and session workspace. Local mode never executes a network request. */
public final class ChatActivity extends Activity {
    private static final String RECORD = "snapshot";
    private static final int STORAGE_LIMIT = 1_000_000;
    private static final int BG = 0xff101317, SURFACE = 0xff191f26, LINE = 0xff34424a;
    private static final int TEXT = 0xfff3f6f7, MUTED = 0xffb1bcc6, MINT = 0xff79e5c2, WARN = 0xffffbc93;
    private SharedPreferences preferences;
    private ChatState state;
    private EditText composer;
    private TextView notice, liveReply;
    private ProgressBar progress;
    private ScrollView transcript;
    private GatewayClient call;
    private JSONObject reply;
    private String token = "", model = "", persistedReply = "";
    private boolean closed;
    private final android.os.Handler handler = new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable checkpoint = this::saveDraftQuietly;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(false);
        preferences = getSharedPreferences("nexa_chat", MODE_PRIVATE);
        try {
            model = preferences.getString("model", "");
            String raw = preferences.getString(RECORD, null);
            if (raw != null && raw.length() > STORAGE_LIMIT) throw new JSONException("Snapshot too large");
            state = raw == null ? ChatState.empty() : new ChatState(raw);
            if (state.recover()) {
                try { save(); render("Balasan sebelumnya terputus. Tidak ada pengiriman ulang."); }
                catch (JSONException failure) { render("Balasan sebelumnya terputus. Penanda belum bisa disimpan."); }
            } else render("");
        } catch (JSONException | ClassCastException invalid) {
            state = null;
            render("Riwayat tidak bisa dibaca. Data tersimpan tidak dihapus atau ditimpa.");
        }
    }

    private int dp(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }

    private LinearLayout layout(boolean row) {
        LinearLayout view = new LinearLayout(this);
        view.setOrientation(row ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        return view;
    }

    private GradientDrawable shape(int color, int radius, int stroke) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(color);
        drawable.setCornerRadius(dp(radius));
        if (stroke != 0) drawable.setStroke(dp(1), stroke);
        return drawable;
    }

    private TextView label(LinearLayout parent, String value, int size, int color) {
        TextView text = new TextView(this);
        text.setText(value);
        text.setTextSize(size);
        text.setTextColor(color);
        text.setPadding(0, dp(3), 0, dp(3));
        text.setLineSpacing(dp(2), 1f);
        parent.addView(text, new LinearLayout.LayoutParams(-1, -2));
        return text;
    }

    private TextView heading(LinearLayout parent, String value, int size) {
        TextView view = label(parent, value, size, TEXT);
        view.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        if (Build.VERSION.SDK_INT >= 28) view.setAccessibilityHeading(true);
        return view;
    }

    private Button button(LinearLayout row, String title, boolean primary, boolean enabled, Runnable action) {
        Button view = new Button(this);
        view.setAllCaps(false);
        view.setText(title);
        view.setTextSize(14);
        view.setTextColor(enabled && primary ? BG : enabled ? TEXT : MUTED);
        view.setBackgroundTintList(null);
        view.setBackground(new RippleDrawable(ColorStateList.valueOf(0x2749ae91),
                shape(enabled && primary ? MINT : SURFACE, 12, enabled && primary ? 0 : LINE), null));
        view.setMinHeight(dp(48));
        view.setMinimumWidth(0);
        view.setMinWidth(0);
        view.setPadding(dp(14), dp(8), dp(14), dp(8));
        view.setEnabled(enabled);
        view.setOnClickListener(v -> action.run());
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
        lp.setMarginEnd(dp(8));
        row.addView(view, lp);
        return view;
    }

    private void inset(LinearLayout root) {
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            int left, top, right, bottom;
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets safe = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                left = safe.left; top = safe.top; right = safe.right; bottom = safe.bottom;
            } else {
                left = insets.getSystemWindowInsetLeft(); top = insets.getSystemWindowInsetTop();
                right = insets.getSystemWindowInsetRight(); bottom = insets.getSystemWindowInsetBottom();
            }
            int width = getResources().getDisplayMetrics().widthPixels;
            int gutter = Math.max(dp(16), (width - left - right - dp(720)) / 2);
            view.setPadding(left + gutter, top + dp(8), right + gutter, bottom + dp(8));
            return insets;
        });
    }

    private LinearLayout scrollRow(LinearLayout parent) {
        HorizontalScrollView scroller = new HorizontalScrollView(this);
        scroller.setHorizontalScrollBarEnabled(false);
        scroller.setFillViewport(true);
        LinearLayout row = layout(true);
        row.setGravity(Gravity.CENTER_VERTICAL);
        scroller.addView(row);
        parent.addView(scroller, new LinearLayout.LayoutParams(-1, -2));
        return row;
    }

    private void render(String message) {
        handler.removeCallbacks(checkpoint);
        composer = null; liveReply = null; transcript = null;
        LinearLayout root = layout(false);
        root.setBackgroundColor(BG);
        inset(root);
        heading(root, "NeXa Dev", 24);
        boolean online = !token.isEmpty();
        boolean busy = call != null;
        label(root, busy ? "Sedang menerima · Gateway" : online ? "Gateway · Mode sesi" : "Offline · Hanya di perangkat", 13, MINT);
        LinearLayout navigation = scrollRow(root);
        button(navigation, "Sesi chat", false, state != null && !busy, this::chooseSession);
        button(navigation, "Gateway", false, state != null && !busy, this::configure);
        button(navigation, "Model Lab", false, !busy, () -> startActivity(new Intent(this, MainActivity.class)));
        notice = label(root, "", 14, WARN);
        notice.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        showNotice(message);
        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setIndeterminate(true);
        progress.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        progress.setVisibility(busy ? View.VISIBLE : View.GONE);
        root.addView(progress, new LinearLayout.LayoutParams(-1, dp(4)));
        if (state != null) renderTranscriptAndComposer(root, online, busy);
        root.setFocusableInTouchMode(true);
        setContentView(root);
        root.requestApplyInsets();
        root.requestFocus();
        scrollToLatest();
    }

    private void renderTranscriptAndComposer(LinearLayout root, boolean online, boolean busy) {
        transcript = new ScrollView(this);
        transcript.setClipToPadding(false);
        root.addView(transcript, new LinearLayout.LayoutParams(-1, 0, 1));
        LinearLayout messages = layout(false);
        messages.setPadding(0, dp(12), 0, dp(12));
        transcript.addView(messages);
        try {
            heading(messages, state.current().getString("title"), 22);
            JSONArray items = state.messages();
            if (items.length() == 0) {
                label(messages, online ? "Mulai percakapan" : "Mulai dari draf lokal", 18, TEXT);
                label(messages, online ? "Saat dikirim, pesan dan konteks sesi ini diteruskan ke gateway NeXa."
                        : "Simpan catatan tanpa mengirim apa pun. Untuk menguji balasan, siapkan sesi di Gateway.", 16, MUTED);
            }
            for (int i = 0; i < items.length(); i++) messageCard(messages, items.getJSONObject(i));
            LinearLayout input = layout(false);
            input.setPadding(dp(10), dp(4), dp(10), dp(6));
            input.setBackground(shape(SURFACE, 16, LINE));
            root.addView(input, new LinearLayout.LayoutParams(-1, -2));
            composer = new EditText(this);
            composer.setHint("Tulis pesan");
            composer.setTextColor(TEXT);
            composer.setHintTextColor(MUTED);
            composer.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
            composer.setMinHeight(dp(48));
            composer.setMaxLines(getResources().getConfiguration().screenHeightDp < 480 ? 2 : 4);
            composer.setFilters(new InputFilter[]{new InputFilter.LengthFilter(ChatState.MAX_TEXT)});
            composer.setText(state.draft());
            composer.setEnabled(!busy);
            composer.addTextChangedListener(new android.text.TextWatcher() {
                @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
                @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                    handler.removeCallbacks(checkpoint);
                    handler.postDelayed(checkpoint, 700);
                }
                @Override public void afterTextChanged(android.text.Editable text) {}
            });
            input.addView(composer, new LinearLayout.LayoutParams(-1, -2));
            LinearLayout actions = scrollRow(input);
            if (busy) button(actions, "Hentikan", false, true, this::cancel);
            else button(actions, online ? "Kirim ke gateway" : "Simpan offline", true, true, this::submit);
        } catch (JSONException invalid) { showNotice("Sesi tidak bisa dibaca."); }
    }

    private void messageCard(LinearLayout messages, JSONObject item) throws JSONException {
        boolean user = item.getString("role").equals("user");
        String status = item.getString("status");
        LinearLayout card = layout(false);
        card.setPadding(dp(14), dp(9), dp(14), dp(9));
        card.setBackground(shape(user ? 0xff19332e : SURFACE, 15, user ? 0 : LINE));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.setMargins(user ? dp(24) : 0, dp(8), user ? 0 : dp(24), 0);
        messages.addView(card, lp);
        String speaker = user ? "Anda" : "NeXa";
        if (status.equals("interrupted")) speaker += " · terputus";
        if (status.equals("error")) speaker += " · gagal";
        if (status.equals("pending")) speaker += " · menerima";
        label(card, speaker, 13, status.equals("error") || status.equals("interrupted") ? WARN : MINT);
        String text = item.getString("text");
        if (text.isEmpty() && status.equals("pending")) text = "Menunggu balasan…";
        if (text.isEmpty() && status.equals("interrupted")) text = "Tidak ada balasan yang tersimpan.";
        if (text.isEmpty() && status.equals("error")) text = "Tidak ada balasan dari gateway.";
        TextView body = label(card, text, 16, TEXT);
        body.setTextIsSelectable(true);
        if (item == reply) liveReply = body;
    }

    private void scrollToLatest() {
        if (transcript == null) return;
        ScrollView view = transcript;
        view.post(() -> view.scrollTo(0, view.getChildAt(0).getBottom()));
    }

    private void showNotice(String value) {
        String text = value == null || value.isEmpty() ? "" : value;
        notice.setText(text);
        notice.setVisibility(text.isEmpty() ? View.GONE : View.VISIBLE);
    }

    private void save() throws JSONException {
        String raw = state.encode();
        if (raw.length() > STORAGE_LIMIT) throw new JSONException("Penyimpanan chat mencapai batas.");
        if (!preferences.edit().putString(RECORD, raw).commit()) throw new JSONException("Tidak bisa menyimpan chat ke perangkat.");
    }

    private void rememberDraft() throws JSONException {
        if (composer != null && call == null) state.draft(composer.getText().toString());
    }

    private void saveDraftQuietly() {
        if (state == null || composer == null || call != null) return;
        try { rememberDraft(); save(); }
        catch (JSONException failure) { showNotice("Draf belum bisa disimpan di perangkat."); }
    }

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
        } catch (JSONException invalid) {
            rollback(before);
            showNotice(index < 0 && state.sessions().length() >= ChatState.MAX_SESSIONS
                    ? "Batas sesi tercapai. Pilih sesi yang sudah ada." : "Sesi tidak bisa dibuka atau disimpan.");
        }
    }

    private void rollback(String raw) {
        if (raw != null) try { state = new ChatState(raw); } catch (JSONException ignored) { /* generated locally */ }
    }

    private void configure() {
        LinearLayout fields = layout(false);
        fields.setPadding(dp(20), dp(6), dp(20), dp(6));
        label(fields, "api.hainexa.com", 15, MINT);
        label(fields, "Saat mengirim, pesan dan riwayat selesai dari sesi ini dikirim sebagai konteks, termasuk pesan lokal sebelumnya. Gunakan sesi baru jika tidak ingin membagikannya.", 14, MUTED);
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
        if (Build.VERSION.SDK_INT >= 26) tokenField.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        tokenField.setFilters(new InputFilter[]{new InputFilter.LengthFilter(4096)});
        fields.addView(tokenField);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(fields);
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("Gateway NeXa").setView(scroll)
                .setNegativeButton("Batal", null)
                .setNeutralButton("Mode offline", (d, n) -> { token = ""; refreshSettings("Mode offline aktif."); })
                .setPositiveButton("Terapkan", null).create();
        dialog.setOnShowListener(d -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String id = modelField.getText().toString().trim();
            String access = tokenField.getText().toString().trim();
            if (id.isEmpty() || id.codePoints().anyMatch(Character::isISOControl)) {
                modelField.setError("Isi ID model yang valid."); modelField.requestFocus(); return;
            }
            if (!access.matches("[A-Za-z0-9._~+/=-]+")) {
                tokenField.setError("Isi token sesi gateway yang valid."); tokenField.requestFocus(); return;
            }
            model = id; token = access;
            preferences.edit().putString("model", model).apply();
            tokenField.setText("");
            dialog.dismiss();
            refreshSettings("Mode gateway aktif. Koneksi baru diuji saat pesan dikirim.");
        }));
        dialog.show();
    }

    private void refreshSettings(String message) {
        try { rememberDraft(); save(); render(message); }
        catch (JSONException invalid) { render(message + " Draf belum bisa disimpan di perangkat."); }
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
                render("Pesan disimpan offline. Belum dikirim.");
                return;
            }
            JSONArray request = state.requestMessages("");
            save();
            GatewayClient client = new GatewayClient();
            call = client; reply = pending; persistedReply = "";
            String access = token, id = model;
            render("Menghubungi gateway NeXa…");
            new Thread(() -> receive(client, access, id, request), "nexa-chat").start();
        } catch (JSONException invalid) {
            rollback(before);
            showNotice("Pesan belum disimpan atau dikirim. Periksa batas penyimpanan dan sesi.");
        }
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
            String message = failure instanceof java.net.SocketTimeoutException ? "Gateway tidak merespons tepat waktu."
                    : failure instanceof java.net.UnknownHostException ? "Alamat gateway tidak dapat dijangkau. Periksa internet."
                    : "Balasan gagal. Periksa jaringan, izin model, kuota, atau token sesi gateway.";
            runOnUiThread(() -> applyReply(client, partial, "error", message));
        }
    }

    private void applyReply(GatewayClient client, String text, String status, String feedback) {
        if (closed || call != client || reply == null) return;
        String message = feedback;
        boolean pending = status.equals("pending");
        try {
            reply.put("text", text).put("status", status);
            save();
            persistedReply = text;
        } catch (JSONException failure) {
            message = "Balasan terbaru tidak bisa disimpan. Hanya potongan terakhir yang berhasil disimpan dipertahankan.";
            try {
                reply.put("text", persistedReply).put("status", pending ? "pending" : "interrupted");
                if (!pending) save();
            } catch (JSONException ignored) { /* pending snapshot can still be recovered next launch */ }
        }
        if (pending) {
            boolean follow = transcript != null && !transcript.canScrollVertically(1);
            if (liveReply != null) liveReply.setText(text);
            if (follow) scrollToLatest();
            if (progress != null) progress.setVisibility(View.GONE);
            showNotice(message);
        } else {
            call = null; reply = null;
            render(message);
        }
    }

    private void cancel() {
        GatewayClient client = call;
        if (client == null || reply == null) return;
        applyReply(client, persistedReply, "interrupted", "Balasan dihentikan. Potongan yang tersimpan dipertahankan.");
        new Thread(client::cancel, "nexa-chat-cancel").start();
    }

    @Override protected void onStop() {
        handler.removeCallbacks(checkpoint);
        saveDraftQuietly();
        super.onStop();
    }

    @Override protected void onDestroy() {
        closed = true; token = "";
        handler.removeCallbacks(checkpoint);
        GatewayClient client = call;
        if (client != null) new Thread(client::cancel, "nexa-chat-close").start();
        super.onDestroy();
    }
}
