package com.nexa.dev;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.widget.EditText;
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

/** Cari percakapan lama berdasarkan isi pesan atau judul. */
public final class SearchActivity extends Activity {

    private static final int C_BG = 0xFF0B0E14, C_PANEL = 0xFF141926;
    private static final int C_TEXT = 0xFFF2F4F8, C_MUTED = 0xFF8E99AE, C_ACCENT = 0xFFF5B85C;

    private SharedPreferences prefs;
    private LinearLayout results;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences("nexa_prefs", MODE_PRIVATE);
        render();
    }

    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    private void paint(View v, int color, int radius) {
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(color);
        bg.setCornerRadius(dp(radius));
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

    private void render() {
        LinearLayout root = col();
        root.setBackgroundColor(C_BG);
        root.setPadding(dp(20), dp(24), dp(20), dp(20));
        setContentView(root);

        TextView back = new TextView(this);
        back.setText("\u2190 Kembali");
        back.setTextSize(15);
        back.setTextColor(C_ACCENT);
        back.setPadding(0, 0, 0, dp(12));
        back.setOnClickListener(v -> finish());
        root.addView(back);
        text(root, "Cari Percakapan", 24, C_TEXT, true);

        EditText input = new EditText(this);
        input.setHint("Kata kunci...");
        input.setInputType(InputType.TYPE_CLASS_TEXT);
        input.setTextColor(C_TEXT);
        input.setHintTextColor(C_MUTED);
        paint(input, C_PANEL, 14);
        input.setPadding(dp(14), dp(10), dp(14), dp(10));
        LinearLayout.LayoutParams inputLp = new LinearLayout.LayoutParams(-1, -2);
        inputLp.setMargins(0, dp(14), 0, dp(10));
        root.addView(input, inputLp);

        android.widget.Button search = new android.widget.Button(this);
        search.setAllCaps(false);
        search.setText("Cari");
        search.setTextColor(C_BG);
        paint(search, C_ACCENT, 14);
        search.setMinHeight(dp(48));
        search.setOnClickListener(v -> runSearch(input.getText().toString().trim().toLowerCase(Locale.ROOT)));
        root.addView(search, new LinearLayout.LayoutParams(-1, -2));

        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        results = col();
        results.setPadding(0, dp(12), 0, 0);
        scroll.addView(results);
        text(results, "Ketik kata kunci lalu tekan Cari.", 15, C_MUTED, false);
    }

    private void runSearch(String query) {
        results.removeAllViews();
        if (query.isEmpty()) {
            text(results, "Ketik kata kunci dulu.", 15, C_MUTED, false);
            return;
        }
        int shown = 0;
        try {
            JSONArray arr = new JSONArray(prefs.getString("conversations", "[]"));
            for (int i = arr.length() - 1; i >= 0; i--) {
                JSONObject c = arr.optJSONObject(i);
                if (c == null) continue;
                boolean match = c.optString("title", "").toLowerCase(Locale.ROOT).contains(query)
                        || c.optString("preview", "").toLowerCase(Locale.ROOT).contains(query)
                        || containsMessage(c, query);
                if (!match) continue;
                shown++;
                final JSONObject cp = c;
                LinearLayout card = col();
                paint(card, C_PANEL, 16);
                card.setPadding(dp(16), dp(12), dp(16), dp(12));
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
                lp.setMargins(0, dp(5), 0, dp(5));
                card.setOnClickListener(v -> {
                    Intent intent = new Intent(this, NeXaApp.class);
                    intent.putExtra("open_conversation_id", cp.optString("id"));
                    startActivity(intent);
                    finish();
                });
                results.addView(card, lp);
                text(card, cp.optString("title", "Percakapan"), 16, C_TEXT, true);
                text(card, cp.optString("preview", ""), 13, C_MUTED, false);
                text(card, DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT)
                        .format(new Date(cp.optLong("updated", 0))), 12, C_MUTED, false);
            }
        } catch (JSONException ignored) {}
        if (shown == 0) {
            text(results, "Tidak ada percakapan yang cocok.", 15, C_MUTED, false);
        }
    }

    private boolean containsMessage(JSONObject c, String query) {
        JSONArray msgs = c.optJSONArray("messages");
        if (msgs == null) return false;
        for (int i = 0; i < msgs.length(); i++) {
            JSONObject m = msgs.optJSONObject(i);
            if (m != null && m.optString("content", "").toLowerCase(Locale.ROOT).contains(query)) return true;
        }
        return false;
    }
}
