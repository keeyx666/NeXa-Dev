package com.nexa.dev;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.widget.*;
import org.json.*;
import java.text.DateFormat;
import java.util.*;
import static com.nexa.dev.Lab.*;

public final class MainActivity extends Activity {
    private static final int BG = 0xff101317, PANEL = 0xff1c2229, TEXT = 0xfff3f6f7,
            MUTED = 0xffb1bcc6, MINT = 0xff79e5c2, WARN = 0xffffbc93;
    private SharedPreferences prefs;
    private Lab lab;
    private int tab;
    private Task task = Task.PERCENT;
    private JSONArray history;
    private boolean damaged;
    private String feedback = "";
    private final Random random = new Random();

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences("sandbox", MODE_PRIVATE);
        lab = new Lab(this::allowed);
        try { history = new JSONArray(prefs.getString("history", "[]")); }
        catch (JSONException ex) { damaged = true; history = new JSONArray(); }
        if (state != null) {
            tab = state.getInt("tab");
            task = Task.valueOf(state.getString("task", Task.PERCENT.name()));
            feedback = state.getString("message", "");
        }
        render();
    }
    @Override protected void onSaveInstanceState(Bundle state) {
        state.putInt("tab", tab);
        state.putString("task", task.name());
        state.putString("message", feedback);
        super.onSaveInstanceState(state);
    }
    private boolean allowed(Model m) { return prefs.getBoolean(m.name(), true); }
    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
    private LinearLayout box(boolean row) {
        LinearLayout v = new LinearLayout(this);
        v.setOrientation(row ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        return v;
    }
    private void panel(View view, int color) {
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(color);
        bg.setCornerRadius(dp(16));
        view.setBackground(bg);
    }
    private TextView text(LinearLayout parent, String label, int size, int color) {
        TextView v = new TextView(this);
        v.setText(label);
        v.setTextColor(color);
        v.setTextSize(size);
        if (size >= 22) v.setTypeface(Typeface.DEFAULT_BOLD);
        v.setPadding(0, dp(8), 0, dp(8));
        v.setLineSpacing(dp(2), 1f);
        parent.addView(v, new LinearLayout.LayoutParams(-1, -2));
        return v;
    }
    private void button(LinearLayout p, String label, boolean primary, Runnable action) {
        Button b = new Button(this);
        b.setAllCaps(false);
        b.setText(label);
        b.setTextSize(16);
        b.setTextColor(primary ? BG : TEXT);
        panel(b, primary ? MINT : PANEL);
        b.setMinHeight(dp(50));
        b.setMinimumWidth(0);
        b.setMinWidth(0);
        b.setPadding(dp(6), dp(10), dp(6), dp(10));
        b.setOnClickListener(v -> action.run());
        boolean row = p.getOrientation() == LinearLayout.HORIZONTAL;
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(row ? 0 : -1, -2, row ? 1f : 0f);
        lp.setMargins(dp(3), dp(6), dp(3), dp(6));
        p.addView(b, lp);
    }
    private void show(int page, String message) {
        tab = page;
        feedback = message;
        render();
    }
    private void render() {
        LinearLayout root = box(false);
        root.setBackgroundColor(BG);
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            v.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                    insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            return insets;
        });
        TextView title = text(root, "NeXa Dev   /   SANDBOX", 14, MINT);
        title.setPadding(dp(20), dp(16), dp(20), dp(8));
        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout body = box(false);
        body.setPadding(dp(20), dp(8), dp(20), dp(24));
        scroll.addView(body);
        String[] pages = {"Model Lab", "Riwayat", "Kontrol"};
        TextView heading = text(body, pages[tab], 30, TEXT);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            heading.setAccessibilityHeading(true);
        }
        if (!feedback.isEmpty()) text(body, feedback, 15, WARN).setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        if (damaged) text(body, "Riwayat tidak terbaca. Penulisan hasil dihentikan agar data lama tidak tertimpa.", 16, WARN);
        if (tab == 0) renderLab(body);
        else if (tab == 1) renderHistory(body);
        else renderControls(body);
        LinearLayout nav = box(true);
        nav.setPadding(dp(8), dp(4), dp(8), dp(8));
        for (int i = 0; i < pages.length; i++) {
            final int page = i;
            button(nav, pages[i], tab == i, () -> show(page, ""));
        }
        root.addView(nav);
        setContentView(root);
    }
    private void renderLab(LinearLayout body) {
        text(body, "Simulasi offline. Jawaban contoh sudah disiapkan, bukan keluaran AI langsung.", 15, MUTED);
        if (damaged) return;
        JSONObject last = history.optJSONObject(history.length() - 1);
        if (last != null && !last.has("vote")) {
            text(body, last.optString("prompt"), 19, TEXT);
            boolean wide = getResources().getConfiguration().screenWidthDp >= 640 && getResources().getConfiguration().fontScale <= 1.3f;
            LinearLayout answers = box(wide);
            body.addView(answers, new LinearLayout.LayoutParams(-1, -2));
            for (String key : new String[]{"A", "B"}) {
                LinearLayout column = box(false);
                panel(column, PANEL);
                column.setPadding(dp(16), dp(8), dp(16), dp(12));
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(wide ? 0 : -1, -2, wide ? 1f : 0f);
                lp.setMargins(dp(3), dp(6), dp(3), dp(6));
                answers.addView(column, lp);
                text(column, "Jawaban " + key, 15, MINT);
                text(column, last.optString(key), 17, TEXT).setTextIsSelectable(true);
            }
            text(body, "Pilih jawaban terbaik untuk membuka identitas model dan acuan penilaian.", 15, MUTED);
            LinearLayout vote = box(true);
            body.addView(vote);
            for (String key : new String[]{"A", "Seri", "B"}) button(vote, key, false, () -> finishRun(key));
            button(body, "Lewati penilaian", false, () -> finishRun("Dilewati"));
            return;
        }
        text(body, "Pilih skenario uji", 18, TEXT);
        RadioGroup choices = new RadioGroup(this);
        body.addView(choices);
        for (Task item : Task.values()) {
            RadioButton option = new RadioButton(this);
            option.setId(View.generateViewId());
            option.setText(item.prompt);
            option.setTextColor(TEXT);
            option.setTextSize(16);
            option.setMinHeight(dp(52));
            option.setPadding(dp(8), dp(10), 0, dp(10));
            choices.addView(option);
            option.setChecked(item == task);
            option.setOnCheckedChangeListener((v, checked) -> { if (checked) task = item; });
        }
        if (!allowed(Model.ATLAS) || !allowed(Model.ORBIT)) {
            text(body, "Perbandingan membutuhkan dua model aktif.", 16, WARN);
            button(body, "Buka Kontrol", true, () -> show(2, ""));
        } else button(body, "Bandingkan dua jawaban", true, () -> startRun(task));
    }
    private void startRun(Task selected) {
        if (damaged) return;
        try {
            Comparison result = lab.compare(selected, random.nextBoolean());
            JSONObject record = new JSONObject().put("task", selected.name()).put("time", System.currentTimeMillis())
                    .put("prompt", selected.prompt).put("rubric", selected.rubric)
                    .put("A", result.a).put("B", result.b).put("modelA", result.first.name()).put("modelB", result.second.name());
            history.put(record);
            if (history.length() > 50) history.remove(0);
            task = selected;
            persist(0);
        } catch (SecurityException denied) { show(2, denied.getMessage()); }
        catch (JSONException bad) { show(0, "Gagal membuat hasil. Coba lagi."); }
    }
    private void finishRun(String vote) {
        try {
            history.getJSONObject(history.length() - 1).put("vote", vote);
            persist(1);
        } catch (JSONException bad) { show(0, "Hasil tidak ditemukan."); }
    }
    private void persist(int page) {
        prefs.edit().putString("history", history.toString()).apply();
        show(page, "");
    }
    private void renderHistory(LinearLayout body) {
        if (history.length() == 0) {
            text(body, "Belum ada perbandingan. Jalankan satu skenario di Model Lab.", 16, MUTED);
            button(body, "Buka Lab", true, () -> show(0, ""));
            return;
        }
        text(body, "Tersimpan di perangkat ini • maksimal 50 hasil terbaru", 14, MUTED);
        for (int i = history.length() - 1; i >= 0; i--) {
            JSONObject r = history.optJSONObject(i);
            if (r == null) continue;
            text(body, DateFormat.getDateTimeInstance().format(new Date(r.optLong("time"))), 14, MINT);
            text(body, r.optString("prompt"), 17, TEXT);
            if (!r.has("vote")) {
                button(body, "Lanjut menilai", true, () -> show(0, ""));
                continue;
            }
            text(body, "Pilihan: " + r.optString("vote") + "   ·   A: " + r.optString("modelA") + "   B: " + r.optString("modelB"), 15, MUTED);
            button(body, "Periksa hasil", false, () -> new AlertDialog.Builder(this).setTitle("Detail simulasi")
                .setMessage("A · " + r.optString("modelA") + "\n" + r.optString("A") + "\n\nB · " + r.optString("modelB") + "\n" + r.optString("B") + "\n\nAcuan\n" + r.optString("rubric"))
                .setPositiveButton("Tutup", null).show());
            boolean pending = !history.optJSONObject(history.length() - 1).has("vote");
            if (!pending) button(body, "Uji ulang", false, () -> startRun(Task.valueOf(r.optString("task"))));
        }
    }
    private void renderControls(LinearLayout body) {
        text(body, "Perubahan hanya berlaku untuk simulasi di perangkat ini. Tidak ada koneksi produksi.", 16, MUTED);
        for (Model model : Model.values()) {
            boolean on = allowed(model);
            text(body, model.name() + "  ·  " + (on ? "Aktif" : "Nonaktif"), 18, TEXT);
            button(body, (on ? "Nonaktifkan " : "Aktifkan ") + model.name(), false, () ->
                new AlertDialog.Builder(this).setTitle("Konfirmasi perubahan lokal")
                .setMessage(model.name() + (on ? " tidak bisa digunakan untuk uji baru. Riwayat tetap tersedia." : " bisa digunakan kembali di Lab."))
                .setNegativeButton("Batal", null).setPositiveButton("Terapkan", (dialog, which) -> {
                    prefs.edit().putBoolean(model.name(), !on).apply();
                    show(2, "Pengaturan sandbox diperbarui.");
                }).show());
        }
    }
}
