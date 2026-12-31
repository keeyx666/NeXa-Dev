package com.nexa.dev;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.text.DateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.UUID;

/**
 * NeXa Dev — aplikasi chat AI multi-provider.
 *
 * Basis fitur mengadopsi konsep dari RikkaHub (rikkahub/rikkahub): dukungan banyak
 * provider LLM, percakapan, katalog model, dan karakter asisten. Seluruh kode,
 * desain, dan antarmuka di sini ditulis ulang untuk NeXa dengan UI/UX orisinal
 * dan berbahasa Indonesia. Tidak ada kode, aset, atau materi visual RikkaHub yang
 * disalin. Proyek RikkaHub adalah perangkat lunak pihak ketiga (GPL-3.0);
 * repositori ini tidak menyalin sumbernya, hanya mengadopsi konsep umum produk chat AI.
 */
public final class NeXaApp extends Activity {

    // --- Palet orisional NeXa: malam biru-ungu dengan aksen amber ---
    private static final int C_BG      = 0xFF0B0E14;
    private static final int C_PANEL   = 0xFF141926;
    private static final int C_PANEL_2 = 0xFF1B2233;
    private static final int C_LINE    = 0xFF2A3348;
    private static final int C_TEXT    = 0xFFF2F4F8;
    private static final int C_MUTED   = 0xFF8E99AE;
    private static final int C_ACCENT  = 0xFFF5B85C;
    private static final int C_ACCENT_2= 0xFF6FA8FF;
    private static final int C_DANGER  = 0xFFE57373;
    private static final int C_BUBBLE  = 0xFF1A2130;

    private static final String PREFS = "nexa_prefs";
    private static final String KEY_PROVIDERS = "providers";
    private static final String KEY_CONVERSATIONS = "conversations";

    private SharedPreferences prefs;
    private ProviderStore providers;
    private ConversationStore conversations;
    private JSONObject activeProvider; // null = NeXa Demo (offline)
    private JSONObject activeConversation; // null = belum ada
    private int screen = SCREEN_HOME;
    private String providerQuery = "";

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
        render();
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private void paint(View v, int color, int radiusDp) {
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(color);
        bg.setCornerRadius(dp(radiusDp));
        v.setBackground(bg);
    }

    private LinearLayout col(Context ctx) {
        LinearLayout l = new LinearLayout(ctx);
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

    private TextView text(ScrollView parent, String label, float size, int color, boolean bold) {
        TextView t = text(new LinearLayout(this), label, size, color, bold);
        parent.addView(t);
        return t;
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
        LinearLayout root = col(this);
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

    private void goto(int screen) {
        this.screen = screen;
        render();
    }

    private void header(LinearLayout root, String title, String subtitle, Runnable back) {
        LinearLayout bar = col(this);
        bar.setPadding(dp(20), dp(18), dp(20), dp(10));
        TextView back = new TextView(this);
        back.setText("\u2190");
        back.setTextSize(22);
        back.setTextColor(C_ACCENT);
        back.setPadding(0, 0, 0, dp(10));
        back.setOnClickListener(v -> back.run());
        bar.addView(back);
        text(bar, title, 24, C_TEXT, true);
        text(bar, subtitle, 14, C_MUTED, false);
        root.addView(bar);
    }

    // ============================ BERANDA ============================

    private void renderHome(LinearLayout root) {
        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout body = col(this);
        body.setPadding(dp(22), dp(26), dp(22), dp(20));
        scroll.addView(body);

        text(body, "NeXa", 34, C_ACCENT, true);
        text(body, "Ruang kerja AI kamu, dengan arah yang jelas.", 15, C_MUTED, false);

        text(body, "", 10, C_MUTED, false);
        String modelNote = activeProvider == null
                ? "Mode Demo aktif: jawaban contoh offline. Tambahkan provider untuk obrolan sungguhan."
                : "Provider aktif: " + activeProvider.optString("name", "?");
        text(body, modelNote, 14, activeProvider == null ? C_MUTED : C_ACCENT_2, false);

        text(body, "", 12, C_MUTED, false);
        LinearLayout actions = col(this);
        body.addView(actions);
        button(actions, "Mulai obrolan baru", true, () -> {
            activeConversation = conversations.startNew();
            goto(SCREEN_CHAT);
        });
        button(actions, "Kelola Provider AI", false, () -> goto(SCREEN_PROVIDERS));
        button(actions, "Pilih Mode & Model", false, () -> goto(SCREEN_MODELS));

        text(body, "", 14, C_MUTED, false);
        text(body, "Percakapan terakhir", 18, C_TEXT, true);
        if (conversations.count() == 0) {
            text(body, "Belum ada percakapan. Mulai obrolan baru untuk mengisinya.", 15, C_MUTED, false);
        } else {
            for (JSONObject conv : conversations.recent(20)) {
                JSONObject c = conv;
                LinearLayout card = col(this);
                paint(card, C_PANEL, 16);
                card.setPadding(dp(16), dp(12), dp(16), dp(12));
                LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-1, -2);
                clp.setMargins(0, dp(5), 0, dp(5));
                card.setOnClickListener(v -> { activeConversation = c; goto(SCREEN_CHAT); });
                body.addView(card, clp);
                text(card, c.optString("title", "Percakapan"), 16, C_TEXT, true);
                text(card, c.optString("preview", ""), 13, C_MUTED, false);
                text(card, DateFormat.getDateTimeInstance().format(new Date(c.optLong("updated", System.currentTimeMillis()))), 12, C_MUTED, false);
            }
        }
    }

    // ============================ OBROLAN ============================

    private void renderChat(LinearLayout root) {
        LinearLayout head = col(this);
        head.setPadding(dp(20), dp(16), dp(20), dp(8));
        TextView back = new TextView(this);
        back.setText("\u2190 Beranda");
        back.setTextSize(15);
        back.setTextColor(C_ACCENT);
        back.setPadding(0, 0, 0, dp(10));
        back.setOnClickListener(v -> goto(SCREEN_HOME));
        head.addView(back);
        String title = activeConversation != null ? activeConversation.optString("title", "Percakapan") : "Percakapan baru";
        text(head, title, 22, C_TEXT, true);
        String who = activeProvider == null ? "Mode Demo (offline)" : activeProvider.optString("name", "?") + " \u00b7 " + activeProvider.optString("model", "?");
        text(head, who, 13, C_MUTED, false);
        root.addView(head);

        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout body = col(this);
        body.setPadding(dp(20), dp(8), dp(20), dp(8));
        scroll.addView(body);

        List<JSONObject> msgs = activeConversation == null ? new ArrayList<>() : activeConversation.optJSONArray("messages") == null
                ? new ArrayList<>() : jsonToList(activeConversation.optJSONArray("messages"));
        if (msgs.isEmpty()) {
            text(body, "Belum ada pesan. Tulis sesuatu di bawah untuk memulai.", 15, C_MUTED, false);
        } else {
            for (JSONObject m : msgs) {
                boolean user = "user".equals(m.optString("role"));
                LinearLayout bubble = col(this);
                paint(bubble, user ? C_PANEL_2 : C_BUBBLE, 16);
                bubble.setPadding(dp(14), dp(10), dp(14), dp(10));
                LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-1, -2);
                blp.setMargins(0, dp(5), 0, dp(5));
                body.addView(bubble, blp);
                text(bubble, user ? "Kamu" : (activeProvider == null ? "NeXa" : activeProvider.optString("name", "NeXa")), 12, user ? C_ACCENT_2 : C_ACCENT, true);
                TextView content = text(bubble, m.optString("content", ""), 16, C_TEXT, false);
                content.setTextIsSelectable(true);
            }
        }

        LinearLayout composer = col(this);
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

        LinearLayout row = col(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        composer.addView(row);
        button(row, "Kirim", true, () -> {
            String content = input.getText().toString().trim();
            if (content.isEmpty()) return;
            if (activeConversation == null) activeConversation = conversations.startNew();
            conversations.append(activeConversation, "user", content);
            conversations.append(activeConversation, "assistant", demoReply(content, activeProvider));
            input.setText("");
            render();
        });
        input.setOnEditorActionListener((v, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_SEND) {
                String content = input.getText().toString().trim();
                if (!content.isEmpty()) {
                    if (activeConversation == null) activeConversation = conversations.startNew();
                    conversations.append(activeConversation, "user", content);
                    conversations.append(activeConversation, "assistant", demoReply(content, activeProvider));
                    input.setText("");
                    render();
                }
                return true;
            }
            return false;
        });
    }

    private List<JSONObject> jsonToList(JSONArray arr) {
        List<JSONObject> out = new ArrayList<>();
        for (int i = 0; i < arr.length(); i++) {
            JSONObject o = arr.optJSONObject(i);
            if (o != null) out.add(o);
        }
        return out;
    }

    private String demoReply(String question, JSONObject provider) {
        String name = provider == null ? "Mode Demo" : provider.optString("name", "Provider");
        return "(" + name + ") Ini jawaban contoh dari NeXa untuk: \"" + question + "\". "
                + "Tambahkan provider AI sungguhan lewat halaman Kelola Provider untukObrolan nyata.";
    }

    // ============================ PROVIDER ============================

    private void renderProviders(LinearLayout root) {
        header(root, "Provider AI", "Tambah dan kelola sumber kecerdasan NeXa.", () -> goto(SCREEN_HOME));
        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout body = col(this);
        body.setPadding(dp(20), dp(8), dp(20), dp(20));
        scroll.addView(body);

        EditText search = new EditText(this);
        search.setHint("Cari provider...");
        search.setHintTextColor(C_MUTED);
        search.setTextColor(C_TEXT);
        paint(search, C_PANEL, 14);
        search.setPadding(dp(14), dp(8), dp(14), dp(8));
        body.addView(search, new LinearLayout.LayoutParams(-1, -2));
        search.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int st, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int st, int before, int count) {}
            @Override public void afterTextChanged(Editable s) {
                providerQuery = s.toString().trim().toLowerCase(Locale.ROOT);
                renderProviderList(body);
            }
        });

        LinearLayout list = col(this);
        body.addView(list, new LinearLayout.LayoutParams(-1, -2));
        renderProviderList(list);

        LinearLayout actions = col(this);
        body.addView(actions);
        button(actions, "Tambah Provider", true, () -> openProviderEditor(null));
    }

    private void renderProviderList(LinearLayout list) {
        list.removeAllViews();
        List<JSONObject> all = providers.all();
        for (JSONObject p : all) {
            String name = p.optString("name", "");
            if (!providerQuery.isEmpty() && !name.toLowerCase(Locale.ROOT).contains(providerQuery)) continue;
            JSONObject cp = p;
            LinearLayout card = col(this);
            paint(card, C_PANEL, 16);
            card.setPadding(dp(16), dp(12), dp(16), dp(12));
            LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-1, -2);
            clp.setMargins(0, dp(5), 0, dp(5));
            list.addView(card, clp);
            text(card, name, 17, C_TEXT, true);
            text(card, p.optString("baseUrl", "") + "  \u00b7  " + p.optString("modelCount", 0) + " model", 13, C_MUTED, false);
            LinearLayout row = col(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            card.addView(row);
            button(row, "Pakai", activeProvider != null && activeProvider.optLong("id") == cp.optLong("id"), () -> {
                activeProvider = cp;
                goto(SCREEN_HOME);
            });
            button(row, "Edit", false, () -> openProviderEditor(cp));
            button(row, "Hapus", false, () -> new AlertDialog.Builder(this)
                    .setTitle("Hapus provider")
                    .setMessage("Hapus provider '" + name + "'? Percakapan yang ada tetap tersimpan.")
                    .setNegativeButton("Batal", null)
                    .setPositiveButton("Hapus", (d, w) -> { providers.remove(cp); if (activeProvider != null && activeProvider.optLong("id") == cp.optLong("id")) activeProvider = null; render(); })
                    .show());
        }
        if (list.getChildCount() == 0) {
            text(list, providerQuery.isEmpty() ? "Belum ada provider. Tambahkan provider AI pertamamu." : "Tidak ada provider yang cocok.", 15, C_MUTED, false);
        }
    }

    private void openProviderEditor(JSONObject existing) {
        editingProvider = existing;
        goto(SCREEN_EDITOR);
    }

    private JSONObject editingProvider;

    private void renderEditor(LinearLayout root) {
        header(root, editingProvider == null ? "Tambah Provider" : "Ubah Provider", "Konfigurasi endpoint dan kunci akses.", () -> goto(SCREEN_PROVIDERS));
        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout body = col(this);
        body.setPadding(dp(20), dp(8), dp(20), dp(24));
        scroll.addView(body);

        text(body, "Nama provider", 14, C_MUTED, true);
        EditText name = field(body, existing(editingProvider, "name"), "mis. xemarux");
        text(body, "Endpoint (URL dasar)", 14, C_MUTED, true);
        EditText url = field(body, existing(editingProvider, "baseUrl"), "https://contoh.com/v1");
        text(body, "Kunci API", 14, C_MUTED, true);
        EditText key = field(body, existing(editingProvider, "apiKey"), "sk-...");
        key.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        text(body, "", 8, C_MUTED, false);
        text(body, "Kunci API disimpan hanya di perangkat ini dan tidak dikirim ke mana pun selain endpoint yang kamu atur.", 13, C_MUTED, false);
        text(body, "", 12, C_MUTED, false);

        LinearLayout actions = col(this);
        body.addView(actions);
        button(actions, "Simpan", true, () -> {
            String n = name.getText().toString().trim();
            String u = url.getText().toString().trim();
            if (n.isEmpty() || u.isEmpty()) return;
            JSONObject saved = providers.save(n, u, key.getText().toString().trim());
            activeProvider = saved;
            goto(SCREEN_PROVIDERS);
        });
        button(actions, "Batal", false, () -> goto(SCREEN_PROVIDERS));
    }

    private String existing(JSONObject o, String k) {
        return o == null ? "" : o.optString(k, "");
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
        header(root, "Mode & Model", "Atur perilaku dan model aktif NeXa.", () -> goto(SCREEN_HOME));
        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout body = col(this);
        body.setPadding(dp(20), dp(8), dp(20), dp(24));
        scroll.addView(body);

        text(body, "Provider aktif", 18, C_TEXT, true);
        if (activeProvider == null) {
            text(body, "Mode Demo (offline). Tambahkan provider untuk memakai model sungguhan.", 14, C_MUTED, false);
            button(body, "Kelola Provider", true, () -> goto(SCREEN_PROVIDERS));
        } else {
            text(body, activeProvider.optString("name", "?"), 16, C_ACCENT_2, true);
            text(body, activeProvider.optString("baseUrl", ""), 13, C_MUTED, false);
            JSONArray models = activeProvider.optJSONArray("models");
            if (models == null || models.length() == 0) {
                text(body, "Provider ini belum punya model terdaftar.", 14, C_MUTED, false);
            } else {
                for (int i = 0; i < models.length(); i++) {
                    String m = models.optString(i);
                    LinearLayout card = col(this);
                    paint(card, C_PANEL, 14);
                    card.setPadding(dp(14), dp(10), dp(14), dp(10));
                    LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-1, -2);
                    clp.setMargins(0, dp(4), 0, dp(4));
                    card.setOnClickListener(v -> { activeProvider.put("model", m); goto(SCREEN_HOME); });
                    body.addView(card, clp);
                    text(card, m, 15, C_TEXT, true);
                }
            }
        }

        text(body, "", 16, C_MUTED, false);
        text(body, "Gaya jawaban", 18, C_TEXT, true);
        text(body, "Mode jawaban saat ini: Seimbang. (Pengaturan lengkap soon.)", 14, C_MUTED, false);
    }

    // ============================ PENYIMPANAN ============================

    private static final class ProviderStore {
        private final SharedPreferences prefs;
        ProviderStore(SharedPreferences prefs) { this.prefs = prefs; }

        List<JSONObject> all() {
            List<JSONObject> out = new ArrayList<>();
            try {
                JSONArray arr = new JSONArray(prefs.getString(KEY_PROVIDERS, "[]"));
                for (int i = 0; i < arr.length(); i++) out.add(arr.getJSONObject(i));
            } catch (JSONException ignored) {}
            return out;
        }

        JSONObject save(String name, String baseUrl, String apiKey) {
            List<JSONObject> all = all();
            JSONObject p = new JSONObject();
            try {
                p.put("id", UUID.randomUUID().toString());
                p.put("name", name);
                p.put("baseUrl", baseUrl);
                p.put("apiKey", apiKey);
                p.put("models", new JSONArray());
                p.put("modelCount", 0);
                boolean replaced = false;
                for (int i = 0; i < all.size(); i++) {
                    if (all.get(i).optString("name").equalsIgnoreCase(name)) { all.set(i, p); replaced = true; break; }
                }
                if (!replaced) all.add(p);
                prefs.edit().putString(KEY_PROVIDERS, new JSONArray(all).toString()).apply();
            } catch (JSONException ignored) {}
            return p;
        }

        void remove(JSONObject p) {
            List<JSONObject> all = all();
            for (int i = 0; i < all.size(); i++) {
                if (all.get(i).optString("id").equals(p.optString("id"))) { all.remove(i); break; }
            }
            try { prefs.edit().putString(KEY_PROVIDERS, new JSONArray(all).toString()).apply(); } catch (JSONException ignored) {}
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
                for (int i = arr.length() - 1; i >= 0 && out.size() < limit; i--) out.add(arr.getJSONObject(i));
            } catch (JSONException ignored) {}
            return out;
        }

        void append(JSONObject conv, String role, String content) {
            List<JSONObject> all = recent(1000);
            for (int i = 0; i < all.size(); i++) {
                if (all.get(i).optString("id").equals(conv.optString("id"))) {
                    try {
                        JSONArray msgs = conv.optJSONArray("messages");
                        if (msgs == null) { msgs = new JSONArray(); conv.put("messages", msgs); }
                        JSONObject m = new JSONObject();
                        m.put("role", role);
                        m.put("content", content);
                        m.put("time", System.currentTimeMillis());
                        msgs.put(m);
                        conv.put("updated", System.currentTimeMillis());
                        if ("user".equals(role)) {
                            conv.put("preview", content.length() > 60 ? content.substring(0, 60) + "..." : content);
                            if ("Percakapan baru".equals(conv.optString("title"))) conv.put("title", content.length() > 30 ? content.substring(0, 30) + "..." : content);
                        }
                        all.set(i, conv);
                        prefs.edit().putString(KEY_CONVERSATIONS, new JSONArray(all).toString()).apply();
                    } catch (JSONException ignored) {}
                    return;
                }
            }
            try {
                List<JSONObject> fresh = recent(1000);
                fresh.add(0, conv);
                prefs.edit().putString(KEY_CONVERSATIONS, new JSONArray(fresh).toString()).apply();
            } catch (JSONException ignored) {}
        }
    }
}
