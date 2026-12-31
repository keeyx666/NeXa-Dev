package com.nexa.dev;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.text.DateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * NeXa Dev — aplikasi chat AI multi-provider.
 *
 * Fitur inti mengadopsi konsep dari RikkaHub (rikkahub/rikkahub): dukungan banyak
 * provider LLM, percakapan, katalog model, dan pemilihan model. Seluruh kode,
 * desain, dan antarmuka ditulis ulang untuk NeXa dengan UI/UX orisinal
 * dan berbahasa Indonesia. Tidak ada kode, aset, atau materi visual RikkaHub
 * yang disalin. RikkaHub adalah proyek pihak ketiga berlisensi GPL-3.0;
 * proyek ini hanya mengambil konsep umum produk chat AI, bukan source code-nya.
 */
public final class NeXaApp extends Activity {

    // --- Palet orisional NeXa: malam biru-ungu dengan aksen amber ---
    private static final int C_BG       = 0xFF0B0E14;
    private static final int C_PANEL    = 0xFF141926;
    private static final int C_PANEL_2  = 0xFF1B2233;
    private static final int C_LINE     = 0xFF2A3348;
    private static final int C_TEXT     = 0xFFF2F4F8;
    private static final int C_MUTED    = 0xFF8E99AE;
    private static final int C_ACCENT   = 0xFFF5B85C;
    private static final int C_ACCENT_2 = 0xFF6FA8FF;
    private static final int C_DANGER   = 0xFFE57373;
    private static final int C_BUBBLE   = 0xFF1A2130;

    private static final String PREFS = "nexa_prefs";
    private static final String KEY_PROVIDERS = "providers";
    private static final String KEY_CONVERSATIONS = "conversations";
    private static final String KEY_ACTIVE_PROVIDER = "active_provider";

    private SharedPreferences prefs;
    private ProviderStore providers;
    private ConversationStore conversations;
    private JSONObject activeProvider;   // null = Mode Demo (offline)
    private JSONObject activeConversation;
    private int screen = SCREEN_HOME;
    private String providerQuery = "";
    private JSONObject editingProvider;
    private final ExecutorService io = Executors.newSingleThreadExecutor();

    private static final int SCREEN_HOME = 0;
    private static final int SCREEN_CHAT = 1;
    private static final int SCREEN_PROVIDERS = 2;
    private static final int SCREEN_EDITOR = 3;
    private static final int SCREEN_MODELS = 4;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        providers = new ProviderStore(prefs);
        conversations = new ConversationStore(prefs);
        activeProvider = providers.find(prefs.getString(KEY_ACTIVE_PROVIDER, null));
        render();
    }

    @Override
    protected void onDestroy() {
        io.shutdownNow();
        super.onDestroy();
    }

    // ============================ UTILITAS TAMPILAN ============================

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private void paint(View v, int color, int radiusDp) {
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(color);
        bg.setCornerRadius(dp(radiusDp));
        v.setBackground(bg);
    }

    private LinearLayout col() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        return l;
    }

    private TextView text(LinearLayout parent, String label, float size, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(label);
        t.setTextColor(color);
        t.setTextSize(size);
        t.setLineSpacing(dp(2), 1f);
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        parent.addView(t, new LinearLayout.LayoutParams(-1, -2));
        return t;
    }

    private void spacer(LinearLayout parent, int height) {
        parent.addView(new View(this), new LinearLayout.LayoutParams(-1, dp(height)));
    }

    private void button(LinearLayout parent, String label, boolean primary, Runnable action) {
        android.widget.Button b = new android.widget.Button(this);
        b.setAllCaps(false);
        b.setText(label);
        b.setTextSize(15);
        b.setTextColor(primary ? C_BG : C_TEXT);
        paint(b, primary ? C_ACCENT : C_PANEL_2, 14);
        b.setMinHeight(dp(48));
        b.setMinimumWidth(0);
        b.setMinWidth(0);
        b.setPadding(dp(8), dp(8), dp(8), dp(8));
        b.setOnClickListener(v -> action.run());
        boolean row = parent.getOrientation() == LinearLayout.HORIZONTAL;
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(row ? 0 : -1, -2, row ? 1f : 0f);
        lp.setMargins(dp(4), dp(6), dp(4), dp(6));
        parent.addView(b, lp);
    }

    // ============================ RENDER ============================

    private void render() {
        LinearLayout root = col();
        root.setBackgroundColor(C_BG);
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            v.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                    insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            return insets;
        });
        switch (screen) {
            case SCREEN_CHAT: renderChat(root); break;
            case SCREEN_PROVIDERS: renderProviders(root); break;
            case SCREEN_EDITOR: renderEditor(root); break;
            case SCREEN_MODELS: renderModels(root); break;
            default: renderHome(root);
        }
        setContentView(root);
    }

    private void navigate(int target) {
        screen = target;
        render();
    }

    private void header(LinearLayout root, String title, String subtitle, Runnable back) {
        LinearLayout bar = col();
        bar.setPadding(dp(20), dp(18), dp(20), dp(10));
        TextView backView = new TextView(this);
        backView.setText("\u2190 Kembali");
        backView.setTextSize(15);
        backView.setTextColor(C_ACCENT);
        backView.setPadding(0, 0, 0, dp(10));
        backView.setOnClickListener(v -> back.run());
        bar.addView(backView);
        text(bar, title, 24, C_TEXT, true);
        text(bar, subtitle, 14, C_MUTED, false);
        root.addView(bar);
    }

    // ============================ BERANDA ============================

    private void renderHome(LinearLayout root) {
        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout body = col();
        body.setPadding(dp(22), dp(26), dp(22), dp(20));
        scroll.addView(body);

        text(body, "NeXa", 34, C_ACCENT, true);
        text(body, "Ruang kerja AI kamu, dengan arah yang jelas.", 15, C_MUTED, false);
        spacer(body, 10);

        String note = activeProvider == null
                ? "Mode Demo aktif: jawaban contoh offline. Tambahkan provider untuk obrolan sungguhan."
                : "Provider aktif: " + activeProvider.optString("name", "?")
                        + (activeProvider.optString("model", "").isEmpty() ? "" : " \u00b7 " + activeProvider.optString("model", ""));
        text(body, note, 14, activeProvider == null ? C_MUTED : C_ACCENT_2, false);

        spacer(body, 12);
        LinearLayout actions = col();
        body.addView(actions);
        button(actions, "Mulai obrolan baru", true, () -> {
            activeConversation = conversations.startNew();
            navigate(SCREEN_CHAT);
        });
        button(actions, "Kelola Provider AI", false, () -> navigate(SCREEN_PROVIDERS));
        button(actions, "Pilih Mode & Model", false, () -> navigate(SCREEN_MODELS));

        spacer(body, 14);
        text(body, "Percakapan terakhir", 18, C_TEXT, true);
        if (conversations.count() == 0) {
            text(body, "Belum ada percakapan. Mulai obrolan baru untuk mengisinya.", 15, C_MUTED, false);
        } else {
            for (JSONObject c : conversations.recent(20)) {
                LinearLayout card = col();
                paint(card, C_PANEL, 16);
                card.setPadding(dp(16), dp(12), dp(16), dp(12));
                LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-1, -2);
                clp.setMargins(0, dp(5), 0, dp(5));
                card.setOnClickListener(v -> { activeConversation = c; navigate(SCREEN_CHAT); });
                body.addView(card, clp);
                text(card, c.optString("title", "Percakapan"), 16, C_TEXT, true);
                text(card, c.optString("preview", ""), 13, C_MUTED, false);
                text(card, DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT)
                        .format(new Date(c.optLong("updated", System.currentTimeMillis()))), 12, C_MUTED, false);
            }
        }
    }

    // ============================ OBROLAN ============================

    private void renderChat(LinearLayout root) {
        LinearLayout head = col();
        head.setPadding(dp(20), dp(16), dp(20), dp(8));
        TextView back = new TextView(this);
        back.setText("\u2190 Beranda");
        back.setTextSize(15);
        back.setTextColor(C_ACCENT);
        back.setPadding(0, 0, 0, dp(10));
        back.setOnClickListener(v -> navigate(SCREEN_HOME));
        head.addView(back);
        String title = activeConversation != null ? activeConversation.optString("title", "Percakapan") : "Percakapan baru";
        text(head, title, 22, C_TEXT, true);
        String who = activeProvider == null ? "Mode Demo (offline)"
                : activeProvider.optString("name", "?") + " \u00b7 " + activeProvider.optString("model", "model belum dipilih"));
        text(head, who, 13, C_MUTED, false);
        root.addView(head);

        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout body = col();
        body.setPadding(dp(20), dp(8), dp(20), dp(8));
        scroll.addView(body);

        JSONArray msgs = activeConversation == null ? null : activeConversation.optJSONArray("messages");
        if (msgs == null || msgs.length() == 0) {
            text(body, "Belum ada pesan. Tulis sesuatu di bawah untuk memulai.", 15, C_MUTED, false);
        } else {
            for (int i = 0; i < msgs.length(); i++) {
                JSONObject m = msgs.optJSONObject(i);
                if (m == null) continue;
                boolean user = "user".equals(m.optString("role"));
                LinearLayout bubble = col();
                paint(bubble, user ? C_PANEL_2 : C_BUBBLE, 16);
                bubble.setPadding(dp(14), dp(10), dp(14), dp(10));
                LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-1, -2);
                blp.setMargins(0, dp(5), 0, dp(5));
                body.addView(bubble, blp);
                text(bubble, user ? "Kamu" : (activeProvider == null ? "NeXa" : activeProvider.optString("name", "NeXa")),
                        12, user ? C_ACCENT_2 : C_ACCENT, true);
                TextView content = text(bubble, m.optString("content", ""), 16, C_TEXT, false);
                content.setTextIsSelectable(true);
            }
        }

        LinearLayout composer = col();
        composer.setPadding(dp(14), dp(8), dp(14), dp(14));
        root.addView(composer);
        EditText input = new EditText(this);
        input.setHint("Tulis pesan...");
        input.setHintTextColor(C_MUTED);
        input.setTextColor(C_TEXT);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        input.setMaxLines(4);
        paint(input, C_PANEL, 16);
        input.setPadding(dp(14), dp(10), dp(14), dp(10));
        composer.addView(input, new LinearLayout.LayoutParams(-1, -2));

        LinearLayout row = col();
        row.setOrientation(LinearLayout.HORIZONTAL);
        composer.addView(row);
        button(row, "Kirim", true, () -> send(input));
        input.setOnEditorActionListener((v, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_SEND) { send(input); return true; }
            return false;
        });
    }

    private void send(EditText input) {
        String content = input.getText().toString().trim();
        if (content.isEmpty()) return;
        if (activeConversation == null) activeConversation = conversations.startNew();
        final JSONObject conv = activeConversation;
        conversations.append(conv, "user", content);
        input.setText("");
        render();

        io.execute(() -> {
            String reply;
            if (activeProvider == null || activeProvider.optString("baseUrl", "").isEmpty()) {
                reply = demoReply(content, activeProvider);
            } else {
                reply = askRemote(conv, content);
            }
            final String finalReply = reply;
            runOnUiThread(() -> { conversations.append(conv, "assistant", finalReply); if (screen == SCREEN_CHAT) render(); });
        });
    }

    private String demoReply(String question, JSONObject provider) {
        String name = provider == null ? "Mode Demo" : provider.optString("name", "Provider");
        return "(" + name + ") Ini jawaban contoh dari NeXa untuk: \"" + question + "\". "
                + "Tambahkan provider AI sungguhan lewat halaman Kelola Provider untuk obrolan nyata.";
    }

    /** Panggilan nyata ke provider OpenAI-compatible. Berjalan di background thread. */
    private String askRemote(JSONObject conv, String question) {
        try {
            JSONArray history = new JSONArray();
            JSONArray msgs = conv.optJSONArray("messages");
            int start = Math.max(0, (msgs == null ? 0 : msgs.length()) - 21);
            if (msgs != null) {
                for (int i = start; i < msgs.length() - 1; i++) {
                    JSONObject m = msgs.optJSONObject(i);
                    if (m == null) continue;
                    String role = m.optString("role");
                    if ("user".equals(role) || "assistant".equals(role)) {
                        history.put(new JSONObject().put("role", role).put("content", m.optString("content", "")));
                    }
                }
            }
            JSONObject body = new JSONObject()
                    .put("model", activeProvider.optString("model", "default"))
                    .put("messages", history)
                    .put("stream", false);
            URL url = new URL(trimSlash(activeProvider.optString("baseUrl", "")) + "/chat/completions");
            HttpURLConnection conn = (HttpURLConnection) url.openConnection();
            conn.setRequestMethod("POST");
            conn.setConnectTimeout(20000);
            conn.setReadTimeout(90000);
            conn.setDoOutput(true);
            conn.setRequestProperty("Content-Type", "application/json");
            String apiKey = activeProvider.optString("apiKey", "");
            if (!apiKey.isEmpty()) conn.setRequestProperty("Authorization", "Bearer " + apiKey);
            try (OutputStream os = conn.getOutputStream()) {
                os.write(body.toString().getBytes(StandardCharsets.UTF_8));
            }
            int code = conn.getResponseCode();
            StringBuilder sb = new StringBuilder();
            try (BufferedReader r = new BufferedReader(new InputStreamReader(
                    code >= 200 && code < 300 ? conn.getInputStream() : conn.getErrorStream(), StandardCharsets.UTF_8))) {
                String line;
                while ((line = r.readLine()) != null) sb.append(line);
            }
            if (code < 200 || code >= 300) {
                return "Provider menolak permintaan (HTTP " + code + "). Periksa endpoint dan kunci API di halaman Provider.";
            }
            JSONObject json = new JSONObject(sb.toString());
            JSONArray choices = json.optJSONArray("choices");
            if (choices != null && choices.length() > 0) {
                JSONObject msg = choices.getJSONObject(0).optJSONObject("message");
                if (msg != null) return msg.optString("content", "(kosong)");
            }
            return "(respons tidak terbaca)";
        } catch (Exception e) {
            return "Gagal terhubung ke provider: " + e.getMessage();
        }
    }

    private String trimSlash(String s) {
        return s.endsWith("/") ? s.substring(0, s.length() - 1) : s;
    }

    // ============================ PROVIDER ============================

    private void renderProviders(LinearLayout root) {
        header(root, "Provider AI", "Tambah dan kelola sumber kecerdasan NeXa.", () -> navigate(SCREEN_HOME));
        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout body = col();
        body.setPadding(dp(20), dp(8), dp(20), dp(20));
        scroll.addView(body);

        EditText search = new EditText(this);
        search.setHint("Cari provider...");
        search.setHintTextColor(C_MUTED);
        search.setTextColor(C_TEXT);
        paint(search, C_PANEL, 14);
        search.setPadding(dp(14), dp(8), dp(14), dp(8));
        body.addView(search, new LinearLayout.LayoutParams(-1, -2));
        LinearLayout list = col();
        body.addView(list, new LinearLayout.LayoutParams(-1, -2));
        renderProviderList(list);
        search.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int st, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int st, int before, int count) {}
            @Override public void afterTextChanged(Editable s) {
                providerQuery = s.toString().trim().toLowerCase(Locale.ROOT);
                renderProviderList(list);
            }
        });

        spacer(body, 10);
        LinearLayout actions = col();
        body.addView(actions);
        button(actions, "Tambah Provider", true, () -> { editingProvider = null; navigate(SCREEN_EDITOR); });
    }

    private void renderProviderList(LinearLayout list) {
        list.removeAllViews();
        int shown = 0;
        for (JSONObject p : providers.all()) {
            String name = p.optString("name", "");
            if (!providerQuery.isEmpty() && !name.toLowerCase(Locale.ROOT).contains(providerQuery)) continue;
            final JSONObject cp = p;
            shown++;
            LinearLayout card = col();
            paint(card, C_PANEL, 16);
            card.setPadding(dp(16), dp(12), dp(16), dp(12));
            LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-1, -2);
            clp.setMargins(0, dp(5), 0, dp(5));
            list.addView(card, clp);
            boolean isActive = activeProvider != null && activeProvider.optString("id").equals(cp.optString("id"));
            text(card, name + (isActive ? "  \u00b7  aktif" : ""), 17, isActive ? C_ACCENT : C_TEXT, true);
            text(card, cp.optString("baseUrl", "") + "  \u00b7  " + (cp.optJSONArray("models") == null ? 0 : cp.optJSONArray("models").length()) + " model", 13, C_MUTED, false);
            LinearLayout row = col();
            row.setOrientation(LinearLayout.HORIZONTAL);
            card.addView(row);
            button(row, "Pakai", false, () -> {
                activeProvider = providers.find(cp.optString("id"));
                if (activeProvider != null) providers.persistActive(activeProvider.optString("id"));
                navigate(SCREEN_HOME);
            });
            button(row, "Ubah", false, () -> { editingProvider = cp; navigate(SCREEN_EDITOR); });
            button(row, "Hapus", false, () -> new AlertDialog.Builder(this)
                    .setTitle("Hapus provider")
                    .setMessage("Hapus provider '" + name + "'? Percakapan yang ada tetap tersimpan.")
                    .setNegativeButton("Batal", null)
                    .setPositiveButton("Hapus", (d, w) -> {
                        providers.remove(cp);
                        if (activeProvider != null && activeProvider.optString("id").equals(cp.optString("id"))) {
                            activeProvider = null;
                            providers.persistActive(null);
                        }
                        render();
                    })
                    .show());
        }
        if (shown == 0) {
            text(list, providerQuery.isEmpty() ? "Belum ada provider. Tambahkan provider AI pertamamu." : "Tidak ada provider yang cocok.", 15, C_MUTED, false);
        }
    }

    private void renderEditor(LinearLayout root) {
        boolean isEdit = editingProvider != null;
        header(root, isEdit ? "Ubah Provider" : "Tambah Provider", "Konfigurasi endpoint dan kunci akses.", () -> navigate(SCREEN_PROVIDERS));
        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout body = col();
        body.setPadding(dp(20), dp(8), dp(20), dp(24));
        scroll.addView(body);

        text(body, "Nama provider", 14, C_MUTED, true);
        EditText name = field(body, isEdit ? editingProvider.optString("name", "") : "", "mis. xemarux");
        spacer(body, 8);
        text(body, "Endpoint (URL dasar)", 14, C_MUTED, true);
        EditText url = field(body, isEdit ? editingProvider.optString("baseUrl", "") : "", "https://contoh.com/v1");
        spacer(body, 8);
        text(body, "Kunci API", 14, C_MUTED, true);
        EditText key = field(body, isEdit ? editingProvider.optString("apiKey", "") : "", "sk-...");
        key.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        spacer(body, 8);
        text(body, "Kunci API disimpan hanya di perangkat ini dan dikirim hanya ke endpoint yang kamu atur.", 13, C_MUTED, false);
        spacer(body, 12);

        LinearLayout actions = col();
        body.addView(actions);
        button(actions, "Simpan", true, () -> {
            String n = name.getText().toString().trim();
            String u = url.getText().toString().trim();
            if (n.isEmpty() || u.isEmpty()) return;
            JSONObject saved = providers.save(n, u, key.getText().toString().trim(),
                    isEdit ? editingProvider.optJSONArray("models") : null);
            if (saved != null) {
                activeProvider = saved;
                providers.persistActive(saved.optString("id"));
            }
            navigate(SCREEN_PROVIDERS);
        });
        button(actions, "Batal", false, () -> navigate(SCREEN_PROVIDERS));
    }

    private EditText field(LinearLayout parent, String value, String hint) {
        EditText e = new EditText(this);
        e.setText(value);
        e.setHint(hint);
        e.setHintTextColor(C_MUTED);
        e.setTextColor(C_TEXT);
        paint(e, C_PANEL, 14);
        e.setPadding(dp(14), dp(10), dp(14), dp(10));
        parent.addView(e, new LinearLayout.LayoutParams(-1, -2));
        return e;
    }

    // ============================ MODE & MODEL ============================

    private void renderModels(LinearLayout root) {
        header(root, "Mode & Model", "Atur model aktif NeXa.", () -> navigate(SCREEN_HOME));
        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout body = col();
        body.setPadding(dp(20), dp(8), dp(20), dp(24));
        scroll.addView(body);

        text(body, "Provider aktif", 18, C_TEXT, true);
        if (activeProvider == null) {
            text(body, "Mode Demo (offline). Tambahkan provider untuk memakai model sungguhan.", 14, C_MUTED, false);
            spacer(body, 6);
            button(body, "Kelola Provider", true, () -> navigate(SCREEN_PROVIDERS));
        } else {
            text(body, activeProvider.optString("name", "?"), 16, C_ACCENT_2, true);
            text(body, activeProvider.optString("baseUrl", ""), 13, C_MUTED, false);
            spacer(body, 6);
            text(body, "Muat daftar model", 16, C_TEXT, true);
            text(body, "Tarik daftar model dari endpoint provider (OpenAI-compatible).", 13, C_MUTED, false);
            spacer(body, 6);
            LinearLayout row = col();
            row.setOrientation(LinearLayout.HORIZONTAL);
            body.addView(row);
            button(row, "Muat Model", true, () -> fetchModels());
            JSONArray models = activeProvider.optJSONArray("models");
            if (models != null) {
                for (int i = 0; i < models.length(); i++) {
                    final String m = models.optString(i);
                    boolean selected = m.equals(activeProvider.optString("model", ""));
                    LinearLayout card = col();
                    paint(card, selected ? C_PANEL_2 : C_PANEL, 14);
                    card.setPadding(dp(14), dp(10), dp(14), dp(10));
                    LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-1, -2);
                    clp.setMargins(0, dp(4), 0, dp(4));
                    card.setOnClickListener(v -> {
                        try {
                            activeProvider.put("model", m);
                            providers.save(activeProvider.optString("name", ""), activeProvider.optString("baseUrl", ""),
                                    activeProvider.optString("apiKey", ""), activeProvider.optJSONArray("models"));
                            activeProvider = providers.find(activeProvider.optString("id"));
                        } catch (JSONException ignored) {}
                        navigate(SCREEN_MODELS);
                    });
                    body.addView(card, clp);
                    text(card, (selected ? "\u2713 " : "") + m, 15, selected ? C_ACCENT : C_TEXT, selected);
                }
            } else {
                text(body, "Belum ada model. Muat daftar model dari provider.", 14, C_MUTED, false);
            }
        }
    }

    private void fetchModels() {
        final JSONObject p = activeProvider;
        io.execute(() -> {
            try {
                URL url = new URL(trimSlash(p.optString("baseUrl", "")) + "/models");
                HttpURLConnection conn = (HttpURLConnection) url.openConnection();
                conn.setRequestMethod("GET");
                conn.setConnectTimeout(20000);
                conn.setReadTimeout(40000);
                String apiKey = p.optString("apiKey", "");
                if (!apiKey.isEmpty()) conn.setRequestProperty("Authorization", "Bearer " + apiKey);
                StringBuilder sb = new StringBuilder();
                try (BufferedReader r = new BufferedReader(new InputStreamReader(conn.getInputStream(), StandardCharsets.UTF_8))) {
                    String line;
                    while ((line = r.readLine()) != null) sb.append(line);
                }
                JSONObject json = new JSONObject(sb.toString());
                JSONArray data = json.optJSONArray("data");
                JSONArray models = new JSONArray();
                if (data != null) {
                    for (int i = 0; i < data.length(); i++) {
                        JSONObject item = data.optJSONObject(i);
                        if (item != null) models.put(item.optString("id", ""));
                    }
                }
                runOnUiThread(() -> {
                    JSONObject fresh = providers.find(p.optString("id"));
                    if (fresh != null) {
                        try {
                            fresh.put("models", models);
                        } catch (JSONException ignored) {}
                        providers.save(fresh.optString("name", ""), fresh.optString("baseUrl", ""), fresh.optString("apiKey", ""), models);
                        activeProvider = providers.find(p.optString("id"));
                    }
                    navigate(SCREEN_MODELS);
                });
            } catch (Exception e) {
                runOnUiThread(() -> toast("Gagal memuat model: " + e.getMessage()));
            }
        });
    }

    private void toast(String msg) {
        android.widget.Toast.makeText(this, msg, android.widget.Toast.LENGTH_LONG).show();
    }

    // ============================ PENYIMPANAN ============================

    private final class ProviderStore {
        private final SharedPreferences prefs;
        ProviderStore(SharedPreferences prefs) { this.prefs = prefs; }

        List<JSONObject> all() {
            List<JSONObject> out = new ArrayList<>();
            try {
                JSONArray arr = new JSONArray(prefs.getString(KEY_PROVIDERS, "[]"));
                for (int i = 0; i < arr.length(); i++) {
                    JSONObject o = arr.optJSONObject(i);
                    if (o != null) out.add(o);
                }
            } catch (JSONException ignored) {}
            return out;
        }

        JSONObject find(String id) {
            if (id == null || id.isEmpty()) return null;
            for (JSONObject p : all()) {
                if (p.optString("id").equals(id)) return p;
            }
            return null;
        }

        void persistActive(String id) {
            prefs.edit().putString(KEY_ACTIVE_PROVIDER, id == null ? "" : id).apply();
        }

        JSONObject save(String name, String baseUrl, String apiKey, JSONArray models) {
            List<JSONObject> all = all();
            JSONObject p;
            try {
                p = new JSONObject()
                        .put("id", UUID.randomUUID().toString())
                        .put("name", name)
                        .put("baseUrl", baseUrl)
                        .put("apiKey", apiKey)
                        .put("models", models == null ? new JSONArray() : models);
                all = replaceByName(all, name, p);
                writeAll(all);
            } catch (JSONException e) { return null; }
            return p;
        }

        private List<JSONObject> replaceByName(List<JSONObject> all, String name, JSONObject p) {
            boolean replaced = false;
            for (int i = 0; i < all.size(); i++) {
                if (all.get(i).optString("name").equalsIgnoreCase(name)) { all.set(i, p); replaced = true; break; }
            }
            if (!replaced) all.add(p);
            return all;
        }

        private void writeAll(List<JSONObject> all) {
            JSONArray arr = new JSONArray(all);
            prefs.edit().putString(KEY_PROVIDERS, arr.toString()).apply();
        }

        void remove(JSONObject p) {
            List<JSONObject> all = all();
            for (int i = 0; i < all.size(); i++) {
                if (all.get(i).optString("id").equals(p.optString("id"))) { all.remove(i); break; }
            }
            writeAll(all);
        }
    }

    private static final class ConversationStore {
        private final SharedPreferences prefs;
        ConversationStore(SharedPreferences prefs) { this.prefs = prefs; }

        int count() {
            try { return new JSONArray(prefs.getString(KEY_CONVERSATIONS, "[]")).length(); } catch (JSONException e) { return 0; }
        }

        JSONObject startNew() {
            JSONObject c = new JSONObject();
            try {
                c.put("id", UUID.randomUUID().toString());
                c.put("title", "Percakapan baru");
                c.put("preview", "");
                c.put("updated", System.currentTimeMillis());
                c.put("messages", new JSONArray());
            } catch (JSONException ignored) {}
            return c;
        }

        List<JSONObject> recent(int limit) {
            List<JSONObject> out = new ArrayList<>();
            try {
                JSONArray arr = new JSONArray(prefs.getString(KEY_CONVERSATIONS, "[]"));
                for (int i = arr.length() - 1; i >= 0 && out.size() < limit; i--) {
                    JSONObject o = arr.optJSONObject(i);
                    if (o != null) out.add(o);
                }
            } catch (JSONException ignored) {}
            return out;
        }

        synchronized void append(JSONObject conv, String role, String content) {
            try {
                JSONArray arr = new JSONArray(prefs.getString(KEY_CONVERSATIONS, "[]"));
                JSONObject stored = null;
                int index = -1;
                for (int i = 0; i < arr.length(); i++) {
                    JSONObject o = arr.optJSONObject(i);
                    if (o != null && o.optString("id").equals(conv.optString("id"))) { stored = o; index = i; break; }
                }
                if (stored == null) { stored = new JSONObject(conv.toString()); index = arr.length(); arr.put(stored); }
                JSONArray msgs = stored.optJSONArray("messages");
                if (msgs == null) { msgs = new JSONArray(); stored.put("messages", msgs); }
                JSONObject m = new JSONObject()
                        .put("role", role)
                        .put("content", content)
                        .put("time", System.currentTimeMillis());
                msgs.put(m);
                stored.put("updated", System.currentTimeMillis());
                if ("user".equals(role)) {
                    stored.put("preview", content.length() > 60 ? content.substring(0, 60) + "..." : content);
                    if ("Percakapan baru".equals(stored.optString("title"))) {
                        stored.put("title", content.length() > 30 ? content.substring(0, 30) + "..." : content);
                    }
                }
                arr.put(index, stored);
                conv.put("messages", msgs);
                conv.put("title", stored.optString("title"));
                conv.put("preview", stored.optString("preview"));
                conv.put("updated", stored.optLong("updated"));
                prefs.edit().putString(KEY_CONVERSATIONS, arr.toString()).apply();
            } catch (JSONException ignored) {}
        }
    }
}
