package com.nexa.dev;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.InputFilter;
import android.text.InputType;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Owner Control Center: permissions, knowledge, automation, cost and flags.
 *
 * The screen is a control surface, not a chat. Every action is an explicit
 * owner operation against a fixed gateway route; the bearer is entered per
 * session and never stored. Nothing here grants itself access: the server
 * decides, and a denied request leaves the local state unchanged.
 */
public final class OwnerControlActivity extends Activity {

    private static final int BG = 0xff101317, SURFACE = 0xff191f26, LINE = 0xff34424a;
    private static final int TEXT = 0xfff3f6f7, MUTED = 0xffb1bcc6, MINT = 0xff79e5c2, WARN = 0xffffbc93;

    private static final String[] PAGES = {
            "Izin", "Scope", "Pengetahuan", "Otomasi", "Biaya", "Flag", "Tugas"};

    private final ExecutorService io = Executors.newSingleThreadExecutor(r -> new Thread(r, "nexa-owner-control"));
    private OwnerControlClient client;
    private String bearer = "";
    private int page;
    private String notice = "";
    private LinearLayout body;

    @Override protected void attachBaseContext(android.content.Context base) {
        android.content.res.Configuration config = AppLocale.resolveConfiguration(
                base, base.getResources().getConfiguration());
        super.attachBaseContext(base.createConfigurationContext(config));
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (state != null) {
            page = Math.max(0, Math.min(PAGES.length - 1, state.getInt("page", 0)));
            notice = state.getString("notice", "");
        }
        client = new OwnerControlClient();
        render();
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        state.putInt("page", page);
        state.putString("notice", notice);
        super.onSaveInstanceState(state);
    }

    @Override protected void onDestroy() {
        if (client != null) client.close();
        io.shutdownNow();
        super.onDestroy();
    }

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }

    private LinearLayout layout(boolean row) {
        LinearLayout v = new LinearLayout(this);
        v.setOrientation(row ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        return v;
    }

    private GradientDrawable shape(int color, int radius, int stroke) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(dp(radius));
        if (stroke > 0) d.setStroke(dp(stroke), LINE);
        return d;
    }

    private TextView text(LinearLayout parent, String value, int size, int color) {
        TextView v = new TextView(this);
        v.setText(value);
        v.setTextSize(size);
        v.setTextColor(color);
        v.setLineSpacing(dp(2), 1f);
        v.setPadding(0, dp(4), 0, dp(4));
        parent.addView(v, new LinearLayout.LayoutParams(-1, -2));
        return v;
    }

    private TextView heading(LinearLayout parent, String value, int size) {
        TextView v = text(parent, value, size, TEXT);
        v.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        if (android.os.Build.VERSION.SDK_INT >= 28) v.setAccessibilityHeading(true);
        return v;
    }

    private Button button(LinearLayout parent, String value, boolean primary, Runnable action) {
        Button b = new Button(this);
        b.setAllCaps(false);
        b.setText(value);
        b.setTextSize(14);
        b.setTextColor(primary ? BG : TEXT);
        b.setMinHeight(dp(48));
        b.setMinimumWidth(0);
        b.setMinWidth(0);
        b.setPadding(dp(14), dp(8), dp(14), dp(8));
        b.setBackground(shape(primary ? MINT : SURFACE, 12, primary ? 0 : LINE));
        b.setOnClickListener(v -> action.run());
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.setMargins(0, dp(5), 0, dp(5));
        parent.addView(b, lp);
        return b;
    }

    private void render() {
        LinearLayout root = layout(false);
        root.setBackgroundColor(BG);
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            v.setPadding(insets.getSystemWindowInsetLeft() + dp(18), insets.getSystemWindowInsetTop() + dp(8),
                    insets.getSystemWindowInsetRight() + dp(18), insets.getSystemWindowInsetBottom() + dp(8));
            return insets;
        });
        heading(root, "NeXa Dev", 24);
        text(root, "OWNER CONTROL CENTER", 13, MINT);
        if (!notice.isEmpty()) {
            TextView n = text(root, notice, 14, WARN);
            n.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        }
        LinearLayout actions = layout(true);
        root.addView(actions, new LinearLayout.LayoutParams(-1, -2));
        Button session = new Button(this);
        session.setAllCaps(false);
        session.setText(bearer.isEmpty() ? "Masukkan sesi owner" : "Ganti sesi owner");
        session.setTextColor(TEXT);
        session.setBackground(shape(SURFACE, 12, LINE));
        session.setOnClickListener(v -> promptBearer());
        actions.addView(session, new LinearLayout.LayoutParams(0, -2, 1));
        Button back = new Button(this);
        back.setAllCaps(false);
        back.setText("Kembali");
        back.setTextColor(TEXT);
        back.setBackground(shape(SURFACE, 12, LINE));
        back.setOnClickListener(v -> finish());
        LinearLayout.LayoutParams backLp = new LinearLayout.LayoutParams(0, -2, 1);
        backLp.setMargins(dp(8), 0, 0, 0);
        actions.addView(back, backLp);

        ScrollView scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        body = layout(false);
        body.setPadding(0, dp(12), 0, dp(20));
        scroll.addView(body);
        heading(body, PAGES[page], 30);
        text(body, page == 0 ? "Izin agent yang dibatasi scope dan waktu."
                : page == 1 ? "Buat dan cabut izin dengan scope eksplisit."
                : page == 2 ? "Dokumen pengetahuan lokal per workspace."
                : page == 3 ? "Jadwal otomatis dengan slot atomik."
                : page == 4 ? "Anggaran biaya per subject."
                : page == 5 ? "Flag server dengan rollout dan kill switch."
                : "Tugas otonom: rencana, status, approval dan audit.", 15, MUTED);
        if (page == 0) permissions(); else if (page == 1) scope();
        else if (page == 2) knowledge(); else if (page == 3) automation();
        else if (page == 4) cost(); else if (page == 5) flags(); else tasks();

        LinearLayout nav = layout(true);
        root.addView(nav, new LinearLayout.LayoutParams(-1, -2));
        for (int i = 0; i < PAGES.length; i++) {
            final int target = i;
            Button b = button(nav, PAGES[i], target == page, () -> { page = target; notice = ""; render(); });
            b.setTextSize(11);
            b.setPadding(dp(3), dp(4), dp(3), dp(4));
            b.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1));
        }
        setContentView(root);
        root.requestApplyInsets();
    }

    private void promptBearer() {
        EditText field = new EditText(this);
        field.setSingleLine(true);
        field.setHint("Token sesi owner (tidak disimpan)");
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        field.setSaveEnabled(false);
        field.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        field.setFilters(new InputFilter[]{new InputFilter.LengthFilter(4096)});
        new AlertDialog.Builder(this).setTitle("Sesi owner")
                .setMessage("Token hanya dipakai selama layar ini terbuka dan tidak ditulis ke penyimpanan.")
                .setView(field).setNegativeButton("Batal", null)
                .setPositiveButton("Pakai", (d, w) -> {
                    String value = field.getText().toString().trim();
                    if (!GatewayJobClient.validToken(value)) {
                        notice = "Token sesi owner tidak valid.";
                        render();
                        return;
                    }
                    bearer = value;
                    field.setText("");
                    notice = "Sesi owner dipakai untuk layar ini.";
                    render();
                }).show();
    }

    private void call(String label, Runnable work) {
        if (bearer.isEmpty()) {
            notice = "Masukkan sesi owner lebih dahulu.";
            render();
            return;
        }
        notice = label;
        render();
        io.execute(() -> {
            String message;
            try {
                work.run();
                message = label + " selesai.";
            } catch (Exception failure) {
                Throwable cause = failure.getCause() == null ? failure : failure.getCause();
                if (cause instanceof OwnerControlClient.HttpFailure) {
                    int status = ((OwnerControlClient.HttpFailure) cause).status;
                    message = status == 401 || status == 403
                            ? "Gateway menolak sesi owner."
                            : status == 409 ? "Revisi berubah. Muat ulang lalu coba lagi."
                            : "Gateway menolak permintaan (HTTP " + status + ").";
                } else {
                    message = "Permintaan belum selesai. Periksa koneksi dan sesi owner.";
                }
            }
            final String result = message;
            runOnUiThread(() -> {
                if (isDestroyed() || isFinishing()) return;
                notice = result;
                render();
            });
        });
    }

    private void permissions() {
        button(body, "Muat izin", true, () -> call("Memuat izin", () -> {
            try {
                JSONObject result = client.get("/permissions", bearer);
                JSONArray grants = result.optJSONArray("grants");
                final StringBuilder summary = new StringBuilder();
                if (grants != null) {
                    for (int i = 0; i < grants.length(); i++) {
                        JSONObject g = grants.optJSONObject(i);
                        if (g == null) continue;
                        summary.append(g.optString("actor")).append(" · ")
                                .append(g.optString("action")).append(" · ")
                                .append(g.optString("scope"))
                                .append(g.optBoolean("expired") ? " · kedaluwarsa" : "")
                                .append('\n');
                    }
                }
                runOnUiThread(() -> {
                    if (isDestroyed() || isFinishing()) return;
                    notice = summary.length() == 0 ? "Belum ada izin." : summary.toString();
                    render();
                });
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
        button(body, "Beri izin baca", false, () -> call("Memberi izin", () -> {
            try {
                client.post("/permissions", bearer, new JSONObject()
                        .put("actor", "developer").put("action", "read")
                        .put("scope", "repo:nexa-dev").put("ttl_seconds", 600));
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
    }

    private EditText field(LinearLayout parent, String hint, String value, int inputType) {
        EditText e = new EditText(this);
        e.setSingleLine(true);
        e.setHint(hint);
        e.setText(value);
        e.setInputType(inputType);
        e.setTextColor(TEXT);
        e.setHintTextColor(MUTED);
        e.setTextSize(14);
        e.setBackground(shape(SURFACE, 10, LINE));
        e.setPadding(dp(12), dp(10), dp(12), dp(10));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.setMargins(0, dp(4), 0, dp(4));
        parent.addView(e, lp);
        return e;
    }

    private void scope() {
        EditText actor = field(body, "Actor (mis. developer)", "developer", InputType.TYPE_CLASS_TEXT);
        EditText action = field(body, "Action (read, write_file, commit, push, ...)", "read", InputType.TYPE_CLASS_TEXT);
        EditText scope = field(body, "Scope (mis. repo:nexa-dev)", "repo:nexa-dev", InputType.TYPE_CLASS_TEXT);
        EditText ttl = field(body, "TTL detik (60-604800)", "600", InputType.TYPE_CLASS_NUMBER);
        button(body, "Buat izin", true, () -> {
            final String a = actor.getText().toString().trim();
            final String act = action.getText().toString().trim();
            final String sc = scope.getText().toString().trim();
            final String t = ttl.getText().toString().trim();
            if (a.isEmpty() || act.isEmpty() || sc.isEmpty() || t.isEmpty()) {
                notice = "Actor, action, scope dan TTL wajib diisi.";
                render();
                return;
            }
            final int seconds;
            try {
                seconds = Integer.parseInt(t);
            } catch (NumberFormatException failure) {
                notice = "TTL harus angka detik.";
                render();
                return;
            }
            call("Membuat izin", () -> {
                try {
                    client.post("/permissions", bearer, new JSONObject()
                            .put("actor", a).put("action", act)
                            .put("scope", sc).put("ttl_seconds", seconds));
                } catch (Exception failure) {
                    throw new RuntimeException(failure);
                }
            });
        });
        button(body, "Muat izin", false, () -> call("Memuat izin", () -> {
            try {
                JSONObject result = client.get("/permissions", bearer);
                JSONArray grants = result.optJSONArray("grants");
                final StringBuilder summary = new StringBuilder();
                if (grants != null) {
                    for (int i = 0; i < grants.length(); i++) {
                        JSONObject g = grants.optJSONObject(i);
                        if (g == null) continue;
                        summary.append(g.optString("grant_id")).append(" · ")
                                .append(g.optString("actor")).append(" · ")
                                .append(g.optString("action")).append(" · ")
                                .append(g.optString("scope"))
                                .append(g.optBoolean("expired") ? " · kedaluwarsa" : "")
                                .append('\n');
                    }
                }
                runOnUiThread(() -> {
                    if (isDestroyed() || isFinishing()) return;
                    notice = summary.length() == 0 ? "Belum ada izin." : summary.toString();
                    render();
                });
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
        button(body, "Cabut izin", false, () -> {
            EditText id = new EditText(this);
            id.setSingleLine(true);
            id.setHint("grant_id");
            id.setInputType(InputType.TYPE_CLASS_TEXT);
            id.setSaveEnabled(false);
            new AlertDialog.Builder(this).setTitle("Cabut izin")
                    .setMessage("Masukkan grant_id yang akan dicabut.")
                    .setView(id).setNegativeButton("Batal", null)
                    .setPositiveButton("Cabut", (d, w) -> {
                        final String grantId = id.getText().toString().trim();
                        if (grantId.isEmpty()) {
                            notice = "grant_id wajib diisi.";
                            render();
                            return;
                        }
                        call("Mencabut izin", () -> {
                            try {
                                client.delete("/permissions", bearer,
                                        new JSONObject().put("grant_id", grantId));
                            } catch (Exception failure) {
                                throw new RuntimeException(failure);
                            }
                        });
                    }).show();
        });
    }

    private void knowledge() {
        button(body, "Muat dokumen", true, () -> call("Memuat dokumen", () -> {
            try {
                JSONObject result = client.get("/knowledge?workspace=ws-1", bearer);
                JSONArray documents = result.optJSONArray("documents");
                final StringBuilder summary = new StringBuilder();
                if (documents != null) {
                    for (int i = 0; i < documents.length(); i++) {
                        JSONObject d = documents.optJSONObject(i);
                        if (d == null) continue;
                        summary.append(d.optString("title")).append(" · ")
                                .append(d.optInt("units")).append(" unit\n");
                    }
                }
                runOnUiThread(() -> {
                    if (isDestroyed() || isFinishing()) return;
                    notice = summary.length() == 0 ? "Belum ada dokumen." : summary.toString();
                    render();
                });
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
        EditText query = field(body, "Cari kata kunci", "", InputType.TYPE_CLASS_TEXT);
        button(body, "Cari dokumen", false, () -> {
            final String q = query.getText().toString().trim();
            if (q.isEmpty()) {
                notice = "Kata kunci wajib diisi.";
                render();
                return;
            }
            call("Mencari dokumen", () -> {
                try {
                    JSONObject result = client.get("/knowledge/search?workspace=ws-1&q="
                            + java.net.URLEncoder.encode(q, "UTF-8"), bearer);
                    JSONArray hits = result.optJSONArray("hits");
                    final StringBuilder summary = new StringBuilder();
                    if (hits != null) {
                        for (int i = 0; i < hits.length(); i++) {
                            JSONObject h = hits.optJSONObject(i);
                            if (h == null) continue;
                            summary.append(h.optString("citation")).append(" · ")
                                    .append(h.optString("title")).append('\n');
                        }
                    }
                    runOnUiThread(() -> {
                        if (isDestroyed() || isFinishing()) return;
                        notice = summary.length() == 0 ? "Tidak ada hasil." : summary.toString();
                        render();
                    });
                } catch (Exception failure) {
                    throw new RuntimeException(failure);
                }
            });
        });
        button(body, "Reindex dokumen", false, () -> {
            EditText id = new EditText(this);
            id.setSingleLine(true);
            id.setHint("doc_id");
            id.setInputType(InputType.TYPE_CLASS_TEXT);
            id.setSaveEnabled(false);
            new AlertDialog.Builder(this).setTitle("Reindex dokumen")
                    .setMessage("Masukkan doc_id yang akan diindeks ulang.")
                    .setView(id).setNegativeButton("Batal", null)
                    .setPositiveButton("Reindex", (d, w) -> {
                        final String docId = id.getText().toString().trim();
                        if (docId.isEmpty()) {
                            notice = "doc_id wajib diisi.";
                            render();
                            return;
                        }
                        call("Mengindeks ulang", () -> {
                            try {
                                client.post("/knowledge/reindex", bearer,
                                        new JSONObject().put("doc_id", docId));
                            } catch (Exception failure) {
                                throw new RuntimeException(failure);
                            }
                        });
                    }).show();
        });
        button(body, "Hapus dokumen", false, () -> {
            EditText id = new EditText(this);
            id.setSingleLine(true);
            id.setHint("doc_id");
            id.setInputType(InputType.TYPE_CLASS_TEXT);
            id.setSaveEnabled(false);
            new AlertDialog.Builder(this).setTitle("Hapus dokumen")
                    .setMessage("Masukkan doc_id yang akan dihapus.")
                    .setView(id).setNegativeButton("Batal", null)
                    .setPositiveButton("Hapus", (d, w) -> {
                        final String docId = id.getText().toString().trim();
                        if (docId.isEmpty()) {
                            notice = "doc_id wajib diisi.";
                            render();
                            return;
                        }
                        call("Menghapus dokumen", () -> {
                            try {
                                client.delete("/knowledge", bearer,
                                        new JSONObject().put("doc_id", docId)
                                                .put("workspace", "ws-1"));
                            } catch (Exception failure) {
                                throw new RuntimeException(failure);
                            }
                        });
                    }).show();
        });
    }

    private void automation() {
        button(body, "Muat jadwal", true, () -> call("Memuat jadwal", () -> {
            try {
                JSONObject result = client.get("/automation", bearer);
                JSONArray schedules = result.optJSONArray("schedules");
                final StringBuilder summary = new StringBuilder();
                if (schedules != null) {
                    for (int i = 0; i < schedules.length(); i++) {
                        JSONObject s = schedules.optJSONObject(i);
                        if (s == null) continue;
                        summary.append(s.optString("name")).append(" · ")
                                .append(s.optString("action")).append(" · ")
                                .append(s.optString("status")).append('\n');
                    }
                }
                runOnUiThread(() -> {
                    if (isDestroyed() || isFinishing()) return;
                    notice = summary.length() == 0 ? "Belum ada jadwal." : summary.toString();
                    render();
                });
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
        EditText name = field(body, "Nama jadwal (mis. nightly)", "nightly", InputType.TYPE_CLASS_TEXT);
        EditText action = field(body, "Aksi (backup / health)", "backup", InputType.TYPE_CLASS_TEXT);
        EditText interval = field(body, "Interval detik (60-2592000)", "3600", InputType.TYPE_CLASS_NUMBER);
        button(body, "Buat jadwal", false, () -> {
            final String n = name.getText().toString().trim();
            final String a = action.getText().toString().trim();
            final String i = interval.getText().toString().trim();
            if (n.isEmpty() || a.isEmpty() || i.isEmpty()) {
                notice = "Nama, aksi dan interval wajib diisi.";
                render();
                return;
            }
            final int seconds;
            try {
                seconds = Integer.parseInt(i);
            } catch (NumberFormatException failure) {
                notice = "Interval harus angka detik.";
                render();
                return;
            }
            call("Membuat jadwal", () -> {
                try {
                    client.post("/automation", bearer, new JSONObject()
                            .put("name", n).put("action", a).put("interval_seconds", seconds));
                } catch (Exception failure) {
                    throw new RuntimeException(failure);
                }
            });
        });
        button(body, "Jeda jadwal", false, () -> call("Menjeda jadwal", () -> {
            final String n = name.getText().toString().trim();
            if (n.isEmpty()) {
                notice = "Nama jadwal wajib diisi.";
                render();
                return;
            }
            try {
                client.post("/automation/pause", bearer, new JSONObject().put("name", n));
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
        button(body, "Lanjutkan jadwal", false, () -> call("Melanjutkan jadwal", () -> {
            final String n = name.getText().toString().trim();
            if (n.isEmpty()) {
                notice = "Nama jadwal wajib diisi.";
                render();
                return;
            }
            try {
                client.post("/automation/resume", bearer, new JSONObject().put("name", n));
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
        button(body, "Batalkan jadwal", false, () -> call("Membatalkan jadwal", () -> {
            final String n = name.getText().toString().trim();
            if (n.isEmpty()) {
                notice = "Nama jadwal wajib diisi.";
                render();
                return;
            }
            try {
                client.post("/automation/cancel", bearer, new JSONObject().put("name", n));
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
        button(body, "Hapus jadwal", false, () -> call("Menghapus jadwal", () -> {
            final String n = name.getText().toString().trim();
            if (n.isEmpty()) {
                notice = "Nama jadwal wajib diisi.";
                render();
                return;
            }
            try {
                client.delete("/automation", bearer, new JSONObject().put("name", n));
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
        button(body, "Muat riwayat jadwal", false, () -> call("Memuat riwayat", () -> {
            final String n = name.getText().toString().trim();
            try {
                JSONObject result = client.get("/automation/runs"
                        + (n.isEmpty() ? "" : "?name=" + java.net.URLEncoder.encode(n, "UTF-8")),
                        bearer);
                JSONArray runs = result.optJSONArray("runs");
                final StringBuilder summary = new StringBuilder();
                if (runs != null) {
                    for (int i = 0; i < runs.length(); i++) {
                        JSONObject r = runs.optJSONObject(i);
                        if (r == null) continue;
                        summary.append(r.optString("name")).append(" · ")
                                .append(r.optString("status")).append(" · ")
                                .append(r.optInt("attempts")).append(" percobaan\n");
                    }
                }
                runOnUiThread(() -> {
                    if (isDestroyed() || isFinishing()) return;
                    notice = summary.length() == 0 ? "Belum ada riwayat." : summary.toString();
                    render();
                });
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
    }

    private void cost() {
        button(body, "Muat ringkasan biaya", true, () -> call("Memuat biaya", () -> {
            try {
                JSONObject result = client.get("/cost", bearer);
                JSONArray subjects = result.optJSONArray("subjects");
                final StringBuilder summary = new StringBuilder();
                if (subjects != null) {
                    for (int i = 0; i < subjects.length(); i++) {
                        JSONObject s = subjects.optJSONObject(i);
                        if (s == null) continue;
                        summary.append(s.optString("subject")).append(" · ")
                                .append(s.optInt("requests")).append(" permintaan · ")
                                .append(s.optLong("cost_micros")).append(" micro\n");
                    }
                }
                runOnUiThread(() -> {
                    if (isDestroyed() || isFinishing()) return;
                    notice = summary.length() == 0 ? "Belum ada pemakaian." : summary.toString();
                    render();
                });
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
        EditText subject = field(body, "Subject (mis. owner-1)", "owner-1", InputType.TYPE_CLASS_TEXT);
        EditText period = field(body, "Periode (day / month)", "day", InputType.TYPE_CLASS_TEXT);
        EditText limit = field(body, "Batas biaya (micro)", "1000000", InputType.TYPE_CLASS_NUMBER);
        button(body, "Setel anggaran", false, () -> {
            final String s = subject.getText().toString().trim();
            final String p = period.getText().toString().trim();
            final String l = limit.getText().toString().trim();
            if (s.isEmpty() || p.isEmpty() || l.isEmpty()) {
                notice = "Subject, periode dan batas wajib diisi.";
                render();
                return;
            }
            final long micros;
            try {
                micros = Long.parseLong(l);
            } catch (NumberFormatException failure) {
                notice = "Batas biaya harus angka.";
                render();
                return;
            }
            call("Menyetel anggaran", () -> {
                try {
                    client.put("/cost", bearer, new JSONObject()
                            .put("subject", s).put("period", p).put("limit_micros", micros));
                } catch (Exception failure) {
                    throw new RuntimeException(failure);
                }
            });
        });
    }

    private void tasks() {
        button(body, "Muat tugas", true, () -> call("Memuat tugas", () -> {
            try {
                JSONObject result = client.get("/tasks", bearer);
                JSONArray tasks = result.optJSONArray("tasks");
                final StringBuilder summary = new StringBuilder();
                if (tasks != null) {
                    for (int i = 0; i < tasks.length(); i++) {
                        JSONObject t = tasks.optJSONObject(i);
                        if (t == null) continue;
                        summary.append(t.optString("task_id")).append(" · ")
                                .append(t.optString("status")).append(" · ")
                                .append(t.optString("goal")).append('\n');
                    }
                }
                runOnUiThread(() -> {
                    if (isDestroyed() || isFinishing()) return;
                    notice = summary.length() == 0 ? "Belum ada tugas." : summary.toString();
                    render();
                });
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
        EditText taskId = field(body, "task_id (UUID)", "", InputType.TYPE_CLASS_TEXT);
        button(body, "Lihat tugas", false, () -> call("Memuat tugas", () -> {
            final String id = taskId.getText().toString().trim();
            if (id.isEmpty()) {
                notice = "task_id wajib diisi.";
                render();
                return;
            }
            try {
                JSONObject t = client.get("/tasks/" + id, bearer);
                final String summary = t.optString("status") + " · "
                        + t.optInt("steps_used") + " langkah · "
                        + t.optInt("tokens_used") + " unit";
                runOnUiThread(() -> {
                    if (isDestroyed() || isFinishing()) return;
                    notice = summary;
                    render();
                });
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
        button(body, "Setujui aksi sensitif", false, () -> call("Menyetujui tugas", () -> {
            final String id = taskId.getText().toString().trim();
            if (id.isEmpty()) {
                notice = "task_id wajib diisi.";
                render();
                return;
            }
            try {
                JSONObject t = client.get("/tasks/" + id, bearer);
                final String action = t.optString("approval_action");
                if (action.isEmpty()) {
                    notice = "Tugas tidak menunggu approval.";
                    render();
                    return;
                }
                client.post("/tasks/" + id + "/approve", bearer,
                        new JSONObject().put("action", action));
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
        button(body, "Jeda tugas", false, () -> call("Menjeda tugas", () -> {
            final String id = taskId.getText().toString().trim();
            if (id.isEmpty()) {
                notice = "task_id wajib diisi.";
                render();
                return;
            }
            try {
                client.post("/tasks/" + id + "/pause", bearer, new JSONObject());
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
        button(body, "Batalkan tugas", false, () -> call("Membatalkan tugas", () -> {
            final String id = taskId.getText().toString().trim();
            if (id.isEmpty()) {
                notice = "task_id wajib diisi.";
                render();
                return;
            }
            try {
                client.post("/tasks/" + id + "/cancel", bearer, new JSONObject());
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
        button(body, "Audit tugas", false, () -> call("Memuat audit", () -> {
            final String id = taskId.getText().toString().trim();
            if (id.isEmpty()) {
                notice = "task_id wajib diisi.";
                render();
                return;
            }
            try {
                JSONObject result = client.get("/tasks/" + id + "/audit", bearer);
                JSONArray events = result.optJSONArray("events");
                final StringBuilder summary = new StringBuilder();
                if (events != null) {
                    for (int i = 0; i < events.length(); i++) {
                        JSONObject e = events.optJSONObject(i);
                        if (e == null) continue;
                        summary.append(e.optString("phase")).append(" · ")
                                .append(e.optString("action")).append('\n');
                    }
                }
                runOnUiThread(() -> {
                    if (isDestroyed() || isFinishing()) return;
                    notice = summary.length() == 0 ? "Belum ada audit." : summary.toString();
                    render();
                });
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
    }

    private void flags() {
        button(body, "Muat flag", true, () -> call("Memuat flag", () -> {
            try {
                JSONObject result = client.get("/feature-flags", bearer);
                final String summary = "Revisi " + result.optLong("revision")
                        + " · " + result.optJSONObject("flags").length() + " flag";
                runOnUiThread(() -> {
                    if (isDestroyed() || isFinishing()) return;
                    notice = summary;
                    render();
                });
            } catch (Exception failure) {
                throw new RuntimeException(failure);
            }
        }));
        EditText name = field(body, "Nama flag (mis. chat_gateway)", "chat_gateway", InputType.TYPE_CLASS_TEXT);
        EditText rollout = field(body, "Rollout 0-100", "100", InputType.TYPE_CLASS_NUMBER);
        button(body, "Aktifkan flag", false, () -> {
            final String n = name.getText().toString().trim();
            final String r = rollout.getText().toString().trim();
            if (n.isEmpty() || r.isEmpty()) {
                notice = "Nama flag dan rollout wajib diisi.";
                render();
                return;
            }
            final int percent;
            try {
                percent = Integer.parseInt(r);
            } catch (NumberFormatException failure) {
                notice = "Rollout harus angka 0-100.";
                render();
                return;
            }
            call("Mengaktifkan flag", () -> {
                try {
                    JSONObject current = client.get("/feature-flags", bearer);
                    long revision = current.optLong("revision");
                    JSONObject flags = current.optJSONObject("flags");
                    if (flags == null) flags = new JSONObject();
                    flags.put(n, new JSONObject()
                            .put("enabled", true).put("rollout", percent)
                            .put("segments", new JSONArray()));
                    client.put("/feature-flags", bearer, new JSONObject()
                            .put("expected_revision", revision).put("flags", flags));
                } catch (Exception failure) {
                    throw new RuntimeException(failure);
                }
            });
        });
        button(body, "Kill switch", false, () -> {
            final String n = name.getText().toString().trim();
            if (n.isEmpty()) {
                notice = "Nama flag wajib diisi.";
                render();
                return;
            }
            call("Mematikan flag", () -> {
                try {
                    JSONObject current = client.get("/feature-flags", bearer);
                    client.post("/feature-flags/kill", bearer, new JSONObject()
                            .put("expected_revision", current.optLong("revision"))
                            .put("name", n));
                } catch (Exception failure) {
                    throw new RuntimeException(failure);
                }
            });
        });
    }
}
