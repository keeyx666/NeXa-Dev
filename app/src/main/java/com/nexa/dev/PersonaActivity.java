package com.nexa.dev;

import android.app.Activity;
import android.app.AlertDialog;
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
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/** Karakter & Prompt Sistem: pilih kepribadian AI per percakapan. */
public final class PersonaActivity extends Activity {

    private static final int C_BG = 0xFF0B0E14, C_PANEL = 0xFF141926, C_PANEL_2 = 0xFF1B2233;
    private static final int C_TEXT = 0xFFF2F4F8, C_MUTED = 0xFF8E99AE, C_ACCENT = 0xFFF5B85C;

    private SharedPreferences prefs;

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

    private void button(LinearLayout parent, String label, boolean primary, Runnable action) {
        android.widget.Button b = new android.widget.Button(this);
        b.setAllCaps(false);
        b.setText(label);
        b.setTextSize(15);
        b.setTextColor(primary ? C_BG : C_TEXT);
        paint(b, primary ? C_ACCENT : C_PANEL_2, 14);
        b.setMinHeight(dp(48));
        b.setMinWidth(0);
        b.setMinimumWidth(0);
        b.setPadding(dp(8), dp(8), dp(8), dp(8));
        b.setOnClickListener(v -> action.run());
        parent.addView(b, new LinearLayout.LayoutParams(-1, -2));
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
        text(root, getString(R.string.personas_title), 24, C_TEXT, true);
        text(root, getString(R.string.personas_subtitle), 14, C_MUTED, false);

        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout body = col();
        body.setPadding(0, dp(14), 0, 0);
        scroll.addView(body);

        String activeId = prefs.getString("active_persona", "");
        List<JSONObject> personas = all();
        for (JSONObject p : personas) {
            JSONObject cp = p;
            boolean active = cp.optString("id").equals(activeId);
            LinearLayout card = col();
            paint(card, active ? C_PANEL_2 : C_PANEL, 16);
            card.setPadding(dp(16), dp(12), dp(16), dp(12));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
            lp.setMargins(0, dp(5), 0, dp(5));
            body.addView(card, lp);
            text(card, cp.optString("name", "?") + (active ? "  \u00b7  " + getString(R.string.status_active) : ""), 17, active ? C_ACCENT : C_TEXT, true);
            String prompt = cp.optString("prompt", "");
            text(card, prompt.length() > 80 ? prompt.substring(0, 80) + "..." : prompt, 13, C_MUTED, false);
            LinearLayout row = col();
            row.setOrientation(LinearLayout.HORIZONTAL);
            card.addView(row);
            if (!active) {
                android.widget.Button use = new android.widget.Button(this);
                use.setAllCaps(false);
                use.setText(getString(R.string.action_use));
                use.setTextColor(C_TEXT);
                paint(use, C_PANEL_2, 12);
                use.setMinWidth(0);
                use.setOnClickListener(v -> {
                    prefs.edit().putString("active_persona", cp.optString("id")).apply();
                    render();
                });
                LinearLayout.LayoutParams up = new LinearLayout.LayoutParams(0, -2, 1f);
                up.setMargins(dp(4), dp(6), dp(4), dp(6));
                row.addView(use, up);
            }
            android.widget.Button del = new android.widget.Button(this);
            del.setAllCaps(false);
            del.setText(getString(R.string.action_delete));
            del.setTextColor(C_TEXT);
            paint(del, C_PANEL_2, 12);
            del.setMinWidth(0);
            del.setOnClickListener(v -> {
                remove(cp.optString("id"));
                if (cp.optString("id").equals(prefs.getString("active_persona", ""))) {
                    prefs.edit().putString("active_persona", "").apply();
                }
                render();
            });
            LinearLayout.LayoutParams dp2 = new LinearLayout.LayoutParams(0, -2, 1f);
            dp2.setMargins(dp(4), dp(6), dp(4), dp(6));
            row.addView(del, dp2);
        }
        if (personas.isEmpty()) {
            text(body, getString(R.string.personas_empty), 15, C_MUTED, false);
        }

        button(body, getString(R.string.personas_add), true, this::openEditor);
    }

    private void openEditor() {
        LinearLayout form = col();
        form.setPadding(dp(16), dp(16), dp(16), dp(8));
        text(form, getString(R.string.personas_name_hint), 14, C_MUTED, true);
        EditText name = new EditText(this);
        name.setHint(getString(R.string.personas_name_example));
        paint(name, C_PANEL_2, 12);
        name.setTextColor(C_TEXT);
        form.addView(name, new LinearLayout.LayoutParams(-1, -2));
        text(form, getString(R.string.personas_system_prompt_hint), 14, C_MUTED, true);
        EditText prompt = new EditText(this);
        prompt.setHint(getString(R.string.personas_system_prompt_example));
        prompt.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        prompt.setMinLines(4);
        prompt.setTextColor(C_TEXT);
        paint(prompt, C_PANEL_2, 12);
        form.addView(prompt, new LinearLayout.LayoutParams(-1, -2));

        new AlertDialog.Builder(this)
                .setTitle(getString(R.string.personas_new_name))
                .setView(form)
                .setNegativeButton(getString(R.string.action_cancel), null)
                .setPositiveButton(getString(R.string.action_save), (d, w) -> {
                    String n = name.getText().toString().trim();
                    String p = prompt.getText().toString().trim();
                    if (n.isEmpty() || p.isEmpty()) return;
                    save(n, p);
                    render();
                })
                .show();
    }

    private List<JSONObject> all() {
        List<JSONObject> out = new ArrayList<>();
        try {
            JSONArray arr = new JSONArray(prefs.getString("personas", "[]"));
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o != null) out.add(o);
            }
        } catch (JSONException ignored) {}
        return out;
    }

    private void save(String name, String prompt) {
        List<JSONObject> all = all();
        JSONObject p = new JSONObject();
        try {
            p.put("id", UUID.randomUUID().toString());
            p.put("name", name);
            p.put("prompt", prompt);
        } catch (JSONException ignored) { return; }
        all.add(p);
        JSONArray arr = new JSONArray(all);
        prefs.edit().putString("personas", arr.toString()).apply();
    }

    private void remove(String id) {
        List<JSONObject> all = all();
        for (int i = 0; i < all.size(); i++) {
            if (all.get(i).optString("id").equals(id)) { all.remove(i); break; }
        }
        JSONArray arr = new JSONArray(all);
        prefs.edit().putString("personas", arr.toString()).apply();
    }

    static String activeSystemPrompt(SharedPreferences prefs) {
        String activeId = prefs.getString("active_persona", "");
        if (activeId.isEmpty()) return "";
        try {
            JSONArray arr = new JSONArray(prefs.getString("personas", "[]"));
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o != null && o.optString("id").equals(activeId)) return o.optString("prompt", "");
            }
        } catch (JSONException ignored) {}
        return "";
    }
}
