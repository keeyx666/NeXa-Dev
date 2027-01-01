package com.nexa.dev;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.text.DateFormat;
import java.util.Date;
import java.util.Random;
import static com.nexa.dev.Lab.*;

/** Offline Model Lab and local access controls. */
public final class MainActivity extends Activity {
    private static final int BG = 0xff101317, SURFACE = 0xff191f26, LINE = 0xff34424a;
    private static final int TEXT = 0xfff3f6f7, MUTED = 0xffb1bcc6, MINT = 0xff79e5c2, WARN = 0xffffbc93;
    private SharedPreferences prefs;
    private Lab lab;
    private int tab;
    private Task task = Task.PERCENT;
    private JSONArray history;
    private boolean damaged;
    private String feedback = "";
    private final Random random = new Random();

    @Override protected void attachBaseContext(android.content.Context base) {
        android.content.res.Configuration config = AppLocale.resolveConfiguration(
                base, base.getResources().getConfiguration());
        super.attachBaseContext(base.createConfigurationContext(config));
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state); prefs = getSharedPreferences("sandbox", MODE_PRIVATE); lab = new Lab(this::allowed);
        try { history = new JSONArray(prefs.getString("history", "[]")); } catch (JSONException ex) { damaged = true; history = new JSONArray(); }
        if (state != null) { tab = Math.max(0, Math.min(2, state.getInt("tab", 0))); try { task = Task.valueOf(state.getString("task", Task.PERCENT.name())); } catch (IllegalArgumentException ignored) { task = Task.PERCENT; } feedback = state.getString("message", ""); }
        render();
    }

    @Override protected void onSaveInstanceState(Bundle state) { state.putInt("tab", tab); state.putString("task", task.name()); state.putString("message", feedback); super.onSaveInstanceState(state); }
    private boolean allowed(Model model) { return prefs.getBoolean(model.name(), true); }
    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
    private LinearLayout layout(boolean row) { LinearLayout v = new LinearLayout(this); v.setOrientation(row ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL); return v; }
    private GradientDrawable shape(int color, int radius, int stroke) { GradientDrawable d = new GradientDrawable(); d.setColor(color); d.setCornerRadius(dp(radius)); if (stroke != 0) d.setStroke(dp(1), stroke); return d; }
    private TextView label(LinearLayout parent, String value, int size, int color) { TextView v = new TextView(this); v.setText(value); v.setTextSize(size); v.setTextColor(color); v.setPadding(0, dp(3), 0, dp(3)); v.setLineSpacing(dp(2), 1f); parent.addView(v, new LinearLayout.LayoutParams(-1, -2)); return v; }
    private TextView heading(LinearLayout parent, String value, int size) { TextView v = label(parent, value, size, TEXT); v.setTypeface(Typeface.DEFAULT, Typeface.BOLD); if (Build.VERSION.SDK_INT >= 28) v.setAccessibilityHeading(true); return v; }
    private Button button(LinearLayout parent, String value, boolean primary, Runnable action) { Button b = new Button(this); b.setAllCaps(false); b.setText(value); b.setTextSize(14); b.setTextColor(primary ? BG : TEXT); b.setMinHeight(dp(48)); b.setMinimumWidth(0); b.setMinWidth(0); b.setPadding(dp(12), dp(8), dp(12), dp(8)); b.setBackground(shape(primary ? MINT : SURFACE, 12, primary ? 0 : LINE)); b.setOnClickListener(v -> action.run()); LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2); lp.setMargins(0, dp(5), 0, dp(5)); parent.addView(b, lp); return b; }

    private void render() {
        LinearLayout root = layout(false); root.setBackgroundColor(BG); root.setOnApplyWindowInsetsListener((v, insets) -> { v.setPadding(insets.getSystemWindowInsetLeft() + dp(18), insets.getSystemWindowInsetTop() + dp(8), insets.getSystemWindowInsetRight() + dp(18), insets.getSystemWindowInsetBottom() + dp(8)); return insets; });
        LinearLayout top = layout(true); top.setGravity(Gravity.CENTER_VERTICAL); root.addView(top, new LinearLayout.LayoutParams(-1, -2));
        TextView title = heading(top, "NeXa Dev   /   SANDBOX", 18); LinearLayout.LayoutParams titleLp = (LinearLayout.LayoutParams) title.getLayoutParams(); titleLp.width = 0; titleLp.weight = 1f; title.setLayoutParams(titleLp);
        Button owner = new Button(this); owner.setAllCaps(false); owner.setText(getString(R.string.action_owner_console)); owner.setTextColor(TEXT); owner.setTextSize(12); owner.setBackground(shape(SURFACE, 12, LINE)); owner.setOnClickListener(v -> startActivity(new Intent(this, OwnerActivity.class))); LinearLayout.LayoutParams ownerLp = new LinearLayout.LayoutParams(-2, -2); ownerLp.gravity = Gravity.CENTER_VERTICAL; top.addView(owner, ownerLp);
        ScrollView scroll = new ScrollView(this); scroll.setClipToPadding(false); root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1)); LinearLayout body = layout(false); body.setPadding(0, dp(10), 0, dp(20)); scroll.addView(body);
        String[] pages = {getString(R.string.lab_title), getString(R.string.tab_history), getString(R.string.tab_controls)}; heading(body, pages[tab], 30); label(body, tab == 0 ? getString(R.string.lab_scenario_percent) : tab == 1 ? getString(R.string.lab_scenario_result) : getString(R.string.lab_scenario_policy), 15, MUTED);
        if (!feedback.isEmpty()) { TextView note = label(body, feedback, 14, WARN); note.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE); }
        if (damaged) label(body, "Riwayat tidak terbaca. Penulisan hasil dihentikan agar data lama tidak tertimpa.", 15, WARN);
        if (tab == 0) renderLab(body); else if (tab == 1) renderHistory(body); else renderControls(body);
        LinearLayout nav = layout(true); root.addView(nav, new LinearLayout.LayoutParams(-1, -2)); for (int i = 0; i < pages.length; i++) { final int target = i; Button item = button(nav, pages[i], tab == i, () -> show(target, "")); item.setTextSize(12); item.setPadding(dp(5), dp(4), dp(5), dp(4)); item.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1)); }
        setContentView(root); root.requestApplyInsets();
    }

    private void show(int page, String message) { tab = page; feedback = message; render(); }
    private void renderLab(LinearLayout body) {
        if (damaged) return; JSONObject last = history.optJSONObject(history.length() - 1);
        if (last != null && !last.has("vote")) { label(body, getString(R.string.lab_pending_vote), 18, TEXT); label(body, last.optString("prompt"), 17, TEXT); for (String key : new String[]{"A", "B"}) { LinearLayout card = layout(false); card.setPadding(dp(14), dp(8), dp(14), dp(10)); card.setBackground(shape(SURFACE, 15, LINE)); body.addView(card, new LinearLayout.LayoutParams(-1, -2)); label(card, "Jawaban " + key, 13, MINT); label(card, last.optString(key), 16, TEXT).setTextIsSelectable(true); } label(body, getString(R.string.lab_vote_hint), 15, MUTED); LinearLayout votes = layout(true); body.addView(votes); for (String key : new String[]{"A", "Seri", "B"}) { Button v = button(votes, key, false, () -> finishRun(key)); v.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1)); } button(body, getString(R.string.lab_skip_vote), false, () -> finishRun(getString(R.string.lab_skipped))); return; }
        label(body, getString(R.string.lab_select_scenario), 18, TEXT); RadioGroup choices = new RadioGroup(this); body.addView(choices); for (Task item : Task.values()) { RadioButton option = new RadioButton(this); option.setId(View.generateViewId()); option.setText(item.prompt); option.setTextColor(TEXT); option.setTextSize(16); option.setMinHeight(dp(54)); option.setPadding(dp(8), dp(10), 0, dp(10)); choices.addView(option); option.setChecked(item == task); option.setOnCheckedChangeListener((v, checked) -> { if (checked) task = item; }); }
        if (!allowed(Model.ATLAS) || !allowed(Model.ORBIT)) { label(body, getString(R.string.lab_needs_two_models), 15, WARN); button(body, getString(R.string.lab_open_controls), true, () -> show(2, "")); } else button(body, getString(R.string.lab_compare_two), true, () -> startRun(task));
    }
    private void startRun(Task selected) { if (damaged) return; try { Comparison result = lab.compare(selected, random.nextBoolean()); JSONObject record = new JSONObject().put("task", selected.name()).put("time", System.currentTimeMillis()).put("prompt", selected.prompt).put("rubric", selected.rubric).put("A", result.a).put("B", result.b).put("modelA", result.first.name()).put("modelB", result.second.name()); history.put(record); if (history.length() > 50) history.remove(0); task = selected; persist(0); } catch (SecurityException denied) { show(2, denied.getMessage()); } catch (JSONException bad) { show(0, "Gagal membuat hasil. Coba lagi."); } }
    private void finishRun(String vote) { try { history.getJSONObject(history.length() - 1).put("vote", vote); persist(1); } catch (JSONException bad) { show(0, "Hasil tidak ditemukan."); } }
    private void persist(int target) { prefs.edit().putString("history", history.toString()).apply(); show(target, ""); }
    private void renderHistory(LinearLayout body) { if (history.length() == 0) { label(body, "Belum ada perbandingan. Jalankan satu skenario di Model Lab.", 16, MUTED); button(body, "Buka Lab", true, () -> show(0, "")); return; } label(body, "Tersimpan di perangkat ini · maksimal 50 hasil terbaru", 14, MUTED); for (int i = history.length() - 1; i >= 0; i--) { JSONObject r = history.optJSONObject(i); if (r == null) continue; label(body, DateFormat.getDateTimeInstance().format(new Date(r.optLong("time"))), 13, MINT); label(body, r.optString("prompt"), 17, TEXT); if (!r.has("vote")) { button(body, "Lanjut menilai", true, () -> show(0, "")); continue; } label(body, "Pilihan: " + r.optString("vote") + " · A: " + r.optString("modelA") + " · B: " + r.optString("modelB"), 15, MUTED); button(body, "Periksa hasil", false, () -> new AlertDialog.Builder(this).setTitle("Detail simulasi").setMessage("A · " + r.optString("modelA") + "\n" + r.optString("A") + "\n\nB · " + r.optString("modelB") + "\n" + r.optString("B") + "\n\nAcuan\n" + r.optString("rubric")).setPositiveButton("Tutup", null).show()); button(body, "Uji ulang", false, () -> { try { startRun(Task.valueOf(r.optString("task"))); } catch (IllegalArgumentException ignored) { show(0, "Skenario lama tidak tersedia."); } }); } }
    private void renderControls(LinearLayout body) { label(body, "Perubahan hanya berlaku untuk simulasi di perangkat ini. Tidak ada koneksi produksi.", 16, MUTED); for (Model model : Model.values()) { boolean on = allowed(model); LinearLayout card = layout(false); card.setPadding(dp(14), dp(8), dp(14), dp(8)); card.setBackground(shape(SURFACE, 15, LINE)); body.addView(card, new LinearLayout.LayoutParams(-1, -2)); label(card, model.name() + "  ·  " + (on ? "Aktif" : "Nonaktif"), 18, TEXT); button(card, (on ? "Nonaktifkan " : "Aktifkan ") + model.name(), false, () -> new AlertDialog.Builder(this).setTitle("Konfirmasi perubahan lokal").setMessage(model.name() + (on ? " tidak bisa digunakan untuk uji baru. Riwayat tetap tersedia." : " bisa digunakan kembali di Lab.")).setNegativeButton("Batal", null).setPositiveButton("Terapkan", (dialog, which) -> { prefs.edit().putBoolean(model.name(), !on).apply(); show(2, "Pengaturan sandbox diperbarui."); }).show()); } }
}
