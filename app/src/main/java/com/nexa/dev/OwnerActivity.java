package com.nexa.dev;

import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.text.DateFormat;
import java.util.Date;

/** Local drafts and explicitly selected controls for the owner gateway. */
public final class OwnerActivity extends OwnerAccess {
    private static final int BG = 0xff101317, SURFACE = 0xff191f26, LINE = 0xff34424a;
    private static final int TEXT = 0xfff3f6f7, MUTED = 0xffb1bcc6, MINT = 0xff79e5c2, WARN = 0xffffbc93;
    private SharedPreferences preferences;
    private AlertDialog gatewayDialog;
    private int page;
    private String notice = "";

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        preferences = getSharedPreferences("owner_console", MODE_PRIVATE);
        if (state != null) page = Math.max(0, Math.min(3, state.getInt("page", 0)));
    }

    @Override protected void onOwnerVerified() { render(); }

    @Override protected void onOwnerLocked() {
        notice = "";
        if (gatewayDialog != null) {
            gatewayDialog.dismiss();
            gatewayDialog = null;
        }
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        state.putInt("page", page);
        super.onSaveInstanceState(state);
    }

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
    private LinearLayout layout(boolean row) { LinearLayout v = new LinearLayout(this); v.setOrientation(row ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL); return v; }
    private GradientDrawable shape(int color, int radius, int stroke) { GradientDrawable d = new GradientDrawable(); d.setColor(color); d.setCornerRadius(dp(radius)); if (stroke > 0) d.setStroke(dp(stroke), LINE); return d; }

    private TextView text(LinearLayout parent, String value, int size, int color) {
        TextView v = new TextView(this); v.setText(value); v.setTextSize(size); v.setTextColor(color); v.setLineSpacing(dp(2), 1f); v.setPadding(0, dp(4), 0, dp(4)); parent.addView(v, new LinearLayout.LayoutParams(-1, -2)); return v;
    }

    private TextView heading(LinearLayout parent, String value, int size) {
        TextView v = text(parent, value, size, TEXT); v.setTypeface(Typeface.DEFAULT, Typeface.BOLD); if (Build.VERSION.SDK_INT >= 28) v.setAccessibilityHeading(true); return v;
    }

    private Button button(LinearLayout parent, String value, boolean primary, Runnable action) {
        Button b = new Button(this); b.setAllCaps(false); b.setText(value); b.setTextSize(14); b.setTextColor(primary ? BG : TEXT); b.setMinHeight(dp(48)); b.setMinimumWidth(0); b.setMinWidth(0); b.setPadding(dp(14), dp(8), dp(14), dp(8)); b.setBackground(shape(primary ? MINT : SURFACE, 12, primary ? 0 : LINE)); b.setOnClickListener(v -> action.run());
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2); lp.setMargins(0, dp(5), 0, dp(5)); parent.addView(b, lp); return b;
    }

    private void render() {
        if (!ownerVisible()) return;
        LinearLayout root = layout(false); root.setBackgroundColor(BG);
        root.setOnApplyWindowInsetsListener((v, insets) -> { v.setPadding(insets.getSystemWindowInsetLeft() + dp(18), insets.getSystemWindowInsetTop() + dp(8), insets.getSystemWindowInsetRight() + dp(18), insets.getSystemWindowInsetBottom() + dp(8)); return insets; });
        heading(root, "NeXa Dev", 24);
        text(root, "OWNER CONSOLE", 13, MINT);
        if (!notice.isEmpty()) { TextView n = text(root, notice, 14, WARN); n.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE); }
        LinearLayout actions = layout(true); root.addView(actions, new LinearLayout.LayoutParams(-1, -2));
        Button chat = new Button(this); chat.setAllCaps(false); chat.setText(R.string.nav_back); chat.setTextColor(TEXT); chat.setBackground(shape(SURFACE, 12, LINE)); chat.setOnClickListener(v -> finish()); actions.addView(chat, new LinearLayout.LayoutParams(0, -2, 1));
        Button lab = new Button(this); lab.setAllCaps(false); lab.setText(R.string.action_model_lab); lab.setTextColor(TEXT); lab.setBackground(shape(SURFACE, 12, LINE)); lab.setOnClickListener(v -> startActivity(new Intent(this, MainActivity.class))); LinearLayout.LayoutParams labLp = new LinearLayout.LayoutParams(0, -2, 1); labLp.setMargins(dp(8), 0, 0, 0); actions.addView(lab, labLp);
        Button control = new Button(this); control.setAllCaps(false); control.setText(getString(R.string.action_owner_control)); control.setTextColor(TEXT); control.setBackground(shape(SURFACE, 12, LINE)); control.setOnClickListener(v -> startActivity(new Intent(this, OwnerControlActivity.class))); LinearLayout.LayoutParams controlLp = new LinearLayout.LayoutParams(0, -2, 1); controlLp.setMargins(dp(8), 0, 0, 0); actions.addView(control, controlLp);
        if (BuildConfig.ASTRA_EMBEDDED) {
            control.setEnabled(false);
            text(root, "Astra offline · Kontrol server tidak tersedia di APK ini.", 13, MUTED);
        }
        ScrollView scroll = new ScrollView(this); root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1)); LinearLayout body = layout(false); body.setPadding(0, dp(12), 0, dp(20)); scroll.addView(body);
        String[] pages = {"Overview", "Catalog", "Feature flags", "Audit trail"};
        heading(body, pages[page], 30);
        text(body, page == 0 ? "Ruang kerja pemilik untuk melihat batas kontrol NeXa." : page == 1 ? "Katalog model yang dikelola server." : page == 2 ? "Draft lokal untuk menyiapkan rollout." : "Jejak tindakan lokal pada perangkat ini.", 15, MUTED);
        if (page == 0) overview(body); else if (page == 1) catalog(body); else if (page == 2) flags(body); else audit(body);
        LinearLayout nav = layout(true); root.addView(nav, new LinearLayout.LayoutParams(-1, -2));
        for (int i = 0; i < pages.length; i++) { final int target = i; Button b = button(nav, pages[i], target == page, () -> { page = target; notice = ""; render(); }); b.setTextSize(11); b.setPadding(dp(3), dp(4), dp(3), dp(4)); b.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1)); }
        setContentView(root); root.requestApplyInsets();
    }

    private void card(LinearLayout parent, String title, String body, int accent) {
        LinearLayout item = layout(false); item.setPadding(dp(14), dp(9), dp(14), dp(9)); item.setBackground(shape(SURFACE, 15, LINE)); parent.addView(item, new LinearLayout.LayoutParams(-1, -2)); text(item, title, 17, accent); text(item, body, 15, TEXT);
    }

    private void overview(LinearLayout body) {
        card(body, "Batas kontrol", "Kebijakan server dikelola terpisah dari draft lokal dan tidak mengaktifkan inferensi publik.", WARN);
        if (!BuildConfig.ASTRA_EMBEDDED) button(body, "Kelola kebijakan server", true, () -> gatewayDialog = OwnerPolicyDialog.open(this));
        if (!BuildConfig.ASTRA_EMBEDDED) button(body, getString(R.string.tools_title), false, () -> startActivity(new Intent(this, ToolDiscoveryActivity.class)));
        if (BuildConfig.ASTRA_EMBEDDED) card(body, "Astra", "Qwen3 0,6B · Inferensi lokal, tanpa biaya API.", MINT);
        else card(body, "Gateway", "Katalog dapat dibaca dengan sesi owner. Kredensial provider tidak dimasukkan ke APK.", MINT);
        card(body, "Model Lab", "Perbandingan fixture offline dapat diulang. Hasil sintetis bukan penilaian model produksi.", MINT);
        card(body, "State lokal", "Draft fitur dan audit tersimpan di perangkat. Menghapus data aplikasi menghapus keduanya.", MUTED);
        button(body, "Buka katalog model", false, () -> { page = 1; notice = ""; record("open_catalog"); render(); });
        button(body, "Lihat audit trail", false, () -> { page = 3; notice = "Audit lokal dibuka."; render(); });
    }

    private void catalog(LinearLayout body) {
        if (BuildConfig.ASTRA_EMBEDDED) {
            card(body, "Astra · Qwen3 0,6B Q8_0", "Model dalam APK. Tidak memakai katalog server.", MINT);
            return;
        }
        card(body, "Katalog server", "Lihat ID model aktif yang diizinkan gateway. Tindakan ini tidak mengubah konfigurasi.", MINT);
        card(body, "Sumber gateway", BuildConfig.JOB_ORIGIN + "/v1/models", MUTED);
        button(body, "Ambil katalog gateway", true, () -> gatewayDialog = OwnerCatalog.open(this));
        button(body, "Hapus draft katalog", false, () -> new AlertDialog.Builder(this).setTitle("Hapus draft lokal?").setMessage("Ini hanya menghapus metadata katalog lokal. Tidak mengubah produksi.").setNegativeButton("Batal", null).setPositiveButton("Hapus", (d, w) -> { preferences.edit().remove("catalog").apply(); record("catalog_draft_cleared"); notice = "Draft katalog lokal dihapus."; render(); }).show());
    }

    private void flags(LinearLayout body) {
        card(body, "Mode aman", "Toggle di bawah hanya draft lokal. Ia tidak memberi akses, tidak mengubah pengguna publik, dan tidak melewati otorisasi server.", WARN);
        flag(body, "chat_gateway", "Izinkan UI menyiapkan sesi gateway", false);
        flag(body, "model_lab", "Tampilkan evaluasi fixture offline", true);
        flag(body, "public_rollout", "Rollout publik NeXa", false);
    }

    private void flag(LinearLayout body, String key, String description, boolean defaultValue) {
        boolean enabled = preferences.getBoolean("flag_" + key, defaultValue);
        LinearLayout item = layout(false); item.setPadding(dp(14), dp(9), dp(14), dp(9)); item.setBackground(shape(SURFACE, 15, LINE)); body.addView(item, new LinearLayout.LayoutParams(-1, -2)); text(item, key + "  ·  " + (enabled ? "ON" : "OFF"), 17, enabled ? MINT : MUTED); text(item, description + "\nLocal draft only.", 14, TEXT);
        button(item, enabled ? "Matikan draft" : "Nyalakan draft", false, () -> { preferences.edit().putBoolean("flag_" + key, !enabled).apply(); record("flag_" + key + "_" + (!enabled ? "enabled" : "disabled")); notice = "Draft lokal diperbarui; production tidak berubah."; render(); });
    }

    private void audit(LinearLayout body) {
        JSONArray records = readAudit();
        if (records.length() == 0) { text(body, "Belum ada tindakan lokal yang tercatat.", 16, MUTED); return; }
        text(body, "Maksimal 100 event terbaru · hanya tersimpan di perangkat", 14, MUTED);
        for (int i = records.length() - 1; i >= 0; i--) { JSONObject item = records.optJSONObject(i); if (item == null) continue; card(body, DateFormat.getDateTimeInstance().format(new Date(item.optLong("time"))), item.optString("event"), MINT); }
        button(body, "Hapus audit lokal", false, () -> new AlertDialog.Builder(this).setTitle("Hapus audit lokal?").setMessage("Tidak dapat dibatalkan di perangkat ini.").setNegativeButton("Batal", null).setPositiveButton("Hapus", (d, w) -> { preferences.edit().remove("audit").apply(); notice = "Audit lokal dihapus."; render(); }).show());
    }

    private JSONArray readAudit() { try { return new JSONArray(preferences.getString("audit", "[]")); } catch (JSONException invalid) { return new JSONArray(); } }
    private void record(String event) { JSONArray records = readAudit(); try { records.put(new JSONObject().put("event", event).put("time", System.currentTimeMillis())); while (records.length() > 100) records.remove(0); preferences.edit().putString("audit", records.toString()).apply(); } catch (JSONException ignored) { } }
}