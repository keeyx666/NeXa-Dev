package com.nexa.f;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONException;
import java.util.ArrayList;
import java.util.List;

/** Prompt cepat: template pertanyaan sekali klik. */
public final class QuickPromptsActivity extends Activity {

    private static final int C_BG = 0xFF0B0E14, C_PANEL = 0xFF141926, C_PANEL_2 = 0xFF1B2233;
    private static final int C_TEXT = 0xFFF2F4F8, C_MUTED = 0xFF8E99AE, C_ACCENT = 0xFFF5B85C;

    private SharedPreferences prefs;
    private LinearLayout list;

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
        back.setText(getString(R.string.nav_back));
        back.setTextSize(15);
        back.setTextColor(C_ACCENT);
        back.setPadding(0, 0, 0, dp(12));
        back.setOnClickListener(v -> finish());
        root.addView(back);
        text(root, getString(R.string.quick_prompts_title), 24, C_TEXT, true);
        text(root, getString(R.string.quick_prompts_subtitle), 14, C_MUTED, false);

        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout body = col();
        body.setPadding(0, dp(14), 0, 0);
        scroll.addView(body);

        list = col();
        body.addView(list, new LinearLayout.LayoutParams(-1, -2));
        renderList();

        EditText input = new EditText(this);
        input.setHint(getString(R.string.quick_prompts_new_hint));
        input.setTextColor(C_TEXT);
        input.setHintTextColor(C_MUTED);
        paint(input, C_PANEL, 14);
        input.setPadding(dp(14), dp(10), dp(14), dp(10));
        LinearLayout.LayoutParams inputLp = new LinearLayout.LayoutParams(-1, -2);
        inputLp.setMargins(0, dp(14), 0, dp(6));
        body.addView(input, inputLp);

        android.widget.Button add = new android.widget.Button(this);
        add.setAllCaps(false);
        add.setText(getString(R.string.quick_prompts_add));
        add.setTextColor(C_BG);
        paint(add, C_ACCENT, 14);
        add.setMinHeight(dp(48));
        add.setOnClickListener(v -> {
            String p = input.getText().toString().trim();
            if (p.isEmpty()) return;
            addPrompt(p);
            input.setText("");
            renderList();
        });
        body.addView(add, new LinearLayout.LayoutParams(-1, -2));
    }

    private void renderList() {
        list.removeAllViews();
        List<String> prompts = all();
        if (prompts.isEmpty()) {
            text(list, getString(R.string.quick_prompts_empty), 15, C_MUTED, false);
            return;
        }
        for (String p : prompts) {
            LinearLayout card = col();
            paint(card, C_PANEL, 16);
            card.setPadding(dp(16), dp(12), dp(16), dp(12));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
            lp.setMargins(0, dp(5), 0, dp(5));
            card.setOnClickListener(v -> {
                Intent intent = new Intent(this, NeXaApp.class);
                intent.putExtra("quick_prompt", p);
                startActivity(intent);
                finish();
            });
            list.addView(card, lp);
            text(card, p, 15, C_TEXT, false);
        }
    }

    private List<String> all() {
        List<String> out = new ArrayList<>();
        try {
            JSONArray arr = new JSONArray(prefs.getString("quick_prompts", "[]"));
            for (int i = 0; i < arr.length(); i++) out.add(arr.optString(i, ""));
        } catch (JSONException ignored) {}
        return out;
    }

    private void addPrompt(String p) {
        List<String> all = all();
        all.add(p);
        try {
            prefs.edit().putString("quick_prompts", new JSONArray(all).toString()).apply();
        } catch (JSONException ignored) {}
    }
}
