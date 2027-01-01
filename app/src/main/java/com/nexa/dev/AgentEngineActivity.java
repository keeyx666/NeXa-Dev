package com.nexa.dev;

import android.app.Activity;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.File;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import engine.AgentEngine;
import engine.CheckpointStore;
import engine.EngineConfig;
import engine.RunResult;
import engine.RunSnapshot;
import engine.TaskDef;
import engine.TaskStatus;

/**
 * Agent Engine: menjalankan DAG tugas dengan retry, timeout, checkpoint, dan recovery.
 * Memakai engine Kotlin/JVM (engine.*) yang diintegrasikan ke aplikasi.
 */
public final class AgentEngineActivity extends Activity {

    private static final int C_BG = 0xFF0B0E14, C_PANEL = 0xFF141926, C_PANEL_2 = 0xFF1B2233;
    private static final int C_TEXT = 0xFFF2F4F8, C_MUTED = 0xFF8E99AE, C_ACCENT = 0xFFF5B85C;
    private static final int C_OK = 0xFF79E5C2, C_ERR = 0xFFFF8A80;

    private LinearLayout list;
    private TextView status;
    private EditText input;
    private AgentEngine engine;
    private CheckpointStore store;
    private volatile boolean running;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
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

        text(root, getString(R.string.agent_title), 24, C_TEXT, true);
        text(root, getString(R.string.agent_subtitle), 14, C_MUTED, false);

        status = text(root, getString(R.string.agent_idle), 14, C_MUTED, false);
        status.setPadding(0, dp(10), 0, dp(6));

        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout body = col();
        body.setPadding(0, dp(6), 0, 0);
        scroll.addView(body);

        list = col();
        body.addView(list, new LinearLayout.LayoutParams(-1, -2));

        input = new EditText(this);
        input.setHint(getString(R.string.agent_input_hint));
        input.setTextColor(C_TEXT);
        input.setHintTextColor(C_MUTED);
        paint(input, C_PANEL, 14);
        input.setPadding(dp(14), dp(10), dp(14), dp(10));
        LinearLayout.LayoutParams inputLp = new LinearLayout.LayoutParams(-1, -2);
        inputLp.setMargins(0, dp(14), 0, dp(6));
        body.addView(input, inputLp);

        Button run = new Button(this);
        run.setAllCaps(false);
        run.setText(getString(R.string.agent_run));
        run.setTextColor(C_BG);
        paint(run, C_ACCENT, 14);
        run.setMinHeight(dp(48));
        run.setOnClickListener(v -> startRun());
        body.addView(run, new LinearLayout.LayoutParams(-1, -2));

        Button cancel = new Button(this);
        cancel.setAllCaps(false);
        cancel.setText(getString(R.string.agent_cancel));
        cancel.setTextColor(C_TEXT);
        paint(cancel, C_PANEL_2, 14);
        cancel.setMinHeight(dp(48));
        cancel.setOnClickListener(v -> {
            if (engine != null) engine.cancelAll();
        });
        body.addView(cancel, new LinearLayout.LayoutParams(-1, -2));

        Button reset = new Button(this);
        reset.setAllCaps(false);
        reset.setText(getString(R.string.agent_reset));
        reset.setTextColor(C_TEXT);
        paint(reset, C_PANEL_2, 14);
        reset.setMinHeight(dp(48));
        reset.setOnClickListener(v -> {
            if (store != null) store.deleteAll();
            renderList();
            status.setText(getString(R.string.agent_idle));
        });
        body.addView(reset, new LinearLayout.LayoutParams(-1, -2));

        renderList();
    }

    private void renderList() {
        list.removeAllViews();
        if (store == null) {
            File dir = new File(getFilesDir(), "agent-engine");
            store = new CheckpointStore(dir.toPath(), 5);
        }
        RunSnapshot snap = store.loadLatest();
        if (snap == null) {
            text(list, getString(R.string.agent_empty), 15, C_MUTED, false);
            return;
        }
        for (engine.TaskRecord r : snap.getTasks()) {
            LinearLayout card = col();
            paint(card, C_PANEL, 16);
            card.setPadding(dp(16), dp(12), dp(16), dp(12));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
            lp.setMargins(0, dp(5), 0, dp(5));
            list.addView(card, lp);
            text(card, r.getId(), 15, C_TEXT, true);
            text(card, r.getStatus().name() + "  ·  attempt " + r.getAttempts(), 13, C_MUTED, false);
        }
    }

    private void startRun() {
        if (running) return;
        String raw = input.getText().toString().trim();
        if (raw.isEmpty()) return;
        List<TaskDef> defs = new ArrayList<>();
        for (String line : raw.split("\\n")) {
            String s = line.trim();
            if (s.isEmpty()) continue;
            String[] parts = s.split("->");
            String id = parts[0].trim();
            if (id.isEmpty()) continue;
            java.util.Set<String> deps = new java.util.LinkedHashSet<>();
            if (parts.length > 1) {
                for (String d : parts[1].split(",")) {
                    String t = d.trim();
                    if (!t.isEmpty()) deps.add(t);
                }
            }
            defs.add(new TaskDef(id, deps, 3, 30_000L));
        }
        if (defs.isEmpty()) return;

        File dir = new File(getFilesDir(), "agent-engine");
        store = new CheckpointStore(dir.toPath(), 5);
        engine = new AgentEngine(new EngineConfig(4, 50L, 5_000L, 2.0, 0.2, 30_000L), store, new engine.TaskEvents());
        try {
            engine.prepare(defs);
        } catch (Exception e) {
            status.setText(getString(R.string.agent_error, e.getMessage() == null ? e.toString() : e.getMessage()));
            status.setTextColor(C_ERR);
            return;
        }
        RunSnapshot snap = store.loadLatest();
        if (snap != null) {
            try { engine.restoreFrom(snap); } catch (Exception ignored) {}
        }
        running = true;
        status.setText(getString(R.string.agent_running));
        status.setTextColor(C_ACCENT);
        renderList();

        new Thread(() -> {
            RunResult result = null;
            try {
                result = engine.start((taskId, key) -> {
                    try { Thread.sleep(120); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
                    return "ok:" + taskId;
                });
            } catch (Throwable t) {
                final String msg = t.getMessage() == null ? t.toString() : t.getMessage();
                runOnUiThread(() -> {
                    running = false;
                    status.setText(getString(R.string.agent_error, msg));
                    status.setTextColor(C_ERR);
                });
                return;
            }
            final RunResult r = result;
            runOnUiThread(() -> {
                running = false;
                status.setText(getString(R.string.agent_done, r.getStatus().name(), r.getDurationMs()));
                status.setTextColor(C_OK);
                renderList();
            });
        }, "agent-run").start();
    }
}
