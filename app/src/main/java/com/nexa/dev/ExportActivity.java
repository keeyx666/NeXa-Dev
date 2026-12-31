package com.nexa.dev;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.text.DateFormat;
import java.util.Date;

/** Ekspor percakapan ke file teks lewat Storage Access Framework. */
public final class ExportActivity extends Activity {

    private static final int C_BG = 0xFF0B0E14, C_PANEL = 0xFF141926;
    private static final int C_TEXT = 0xFFF2F4F8, C_MUTED = 0xFF8E99AE, C_ACCENT = 0xFFF5B85C;
    private static final int REQ_CREATE = 101;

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
        back.setText("\u2190 Kembali");
        back.setTextSize(15);
        back.setTextColor(C_ACCENT);
        back.setPadding(0, 0, 0, dp(12));
        back.setOnClickListener(v -> finish());
        root.addView(back);
        text(root, "Ekspor Percakapan", 24, C_TEXT, true);
        text(root, "Pilih percakapan, lalu simpan sebagai file teks.", 14, C_MUTED, false);

        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        list = col();
        list.setPadding(0, dp(14), 0, 0);
        scroll.addView(list);

        int count = 0;
        try {
            JSONArray arr = new JSONArray(prefs.getString("conversations", "[]"));
            for (int i = arr.length() - 1; i >= 0; i--) {
                JSONObject c = arr.optJSONObject(i);
                if (c == null) continue;
                count++;
                final JSONObject cp = c;
                LinearLayout card = col();
                paint(card, C_PANEL, 16);
                card.setPadding(dp(16), dp(12), dp(16), dp(12));
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
                lp.setMargins(0, dp(5), 0, dp(5));
                card.setOnClickListener(v -> startExport(cp));
                list.addView(card, lp);
                text(card, cp.optString("title", "Percakapan"), 16, C_TEXT, true);
                text(card, DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT)
                        .format(new Date(cp.optLong("updated", 0))), 12, C_MUTED, false);
            }
        } catch (JSONException ignored) {}
        if (count == 0) {
            text(list, "Belum ada percakapan untuk diekspor.", 15, C_MUTED, false);
        }
    }

    private void startExport(JSONObject conv) {
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("text/plain");
        String safe = conv.optString("title", "percakapan").replaceAll("[^A-Za-z0-9 ]", "").trim();
        if (safe.isEmpty()) safe = "percakapan";
        intent.putExtra(Intent.EXTRA_TITLE, "NeXa-" + safe + ".txt");
        startActivityForResult(intent, REQ_CREATE);
        pendingConv = conv;
    }

    private JSONObject pendingConv;

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != REQ_CREATE || resultCode != RESULT_OK || data == null || pendingConv == null) return;
        Uri uri = data.getData();
        if (uri == null) return;
        try (OutputStream os = getContentResolver().openOutputStream(uri)) {
            if (os == null) return;
            StringBuilder sb = new StringBuilder();
            sb.append("NeXa Dev — Ekspor Percakapan\n");
            sb.append("Judul: ").append(pendingConv.optString("title", "")).append('\n');
            sb.append(DateFormat.getDateTimeInstance().format(new Date())).append("\n\n");
            JSONArray msgs = pendingConv.optJSONArray("messages");
            if (msgs != null) {
                for (int i = 0; i < msgs.length(); i++) {
                    JSONObject m = msgs.optJSONObject(i);
                    if (m == null) continue;
                    String sender = "user".equals(m.optString("role")) ? "Kamu" : "NeXa";
                    sb.append(sender).append(": ").append(m.optString("content", "")).append("\n\n");
                }
            }
            os.write(sb.toString().getBytes(StandardCharsets.UTF_8));
        } catch (Exception ignored) {}
    }
}
