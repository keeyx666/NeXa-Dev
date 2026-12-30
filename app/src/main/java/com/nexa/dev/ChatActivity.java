package com.nexa.dev;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.LinearLayout;
import java.util.UUID;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

public final class ChatActivity extends Activity {
    private static final String SNAPSHOT = "snapshot";
    private static final int MAX_SNAPSHOT = 1_000_000;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final Runnable checkpoint = this::saveDraft;
    private SharedPreferences prefs;
    private ChatState state;
    private ChatPane pane;
    private ChatGateway gateway;
    private ChatGateway.Operation operation;
    private JSONObject activeReply;
    private boolean redraw;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(false);
        prefs = getSharedPreferences("nexa_chat", MODE_PRIVATE);
        String notice = "";
        try {
            gateway = new ChatGateway(prefs);
            String raw = prefs.getString(SNAPSHOT, null);
            if (raw != null && raw.length() > MAX_SNAPSHOT) throw new JSONException("Snapshot too large");
            state = raw == null ? ChatState.empty() : new ChatState(raw);
            if (state.recover()) {
                notice = "Streaming sebelumnya terputus. Pesan tidak dikirim ulang.";
                try { save(); } catch (JSONException ignored) { notice += " Penanda belum tersimpan."; }
            }
        } catch (JSONException | ClassCastException invalid) {
            state = null;
            notice = "Riwayat tidak bisa dibaca. Data lama tidak ditimpa.";
        }
        render(notice);
    }

    private JSONObject pendingJob() throws JSONException {
        JSONObject item = state.pendingReply();
        return item != null && GatewayJobClient.validId(item.optString("jobId")) ? item : null;
    }

    private void render(String notice) {
        ui.removeCallbacks(checkpoint);
        pane = new ChatPane(this);
        pane.title("NeXa Dev", 24);
        boolean online = gateway != null && gateway.online(), busy = operation != null;
        pane.text(pane.root, !online ? "Offline · Hanya di perangkat"
                : gateway.durable ? "Gateway · Job tersimpan" : "Gateway · Streaming", 13, ChatPane.MINT);
        LinearLayout nav = pane.row(pane.root);
        pane.button(nav, "Sesi chat", false, state != null && !busy, this::chooseSession);
        pane.button(nav, "Gateway", false, state != null && !busy, this::configure);
        pane.button(nav, "Model Lab", false, !busy, () -> startActivity(new Intent(this, MainActivity.class)));
        pane.feedback(notice);
        if (state != null) try {
            JSONObject job = pendingJob();
            pane.title(state.current().getString("title"), 20);
            if (job != null && !online && notice.isEmpty()) {
                pane.feedback("Job tersimpan. Masukkan token akun owner yang sama untuk mengecek hasil.");
            }
            pane.history(state.messages(), online);
            LinearLayout actions = pane.input(state.draft(), !busy && job == null, () -> {
                ui.removeCallbacks(checkpoint);
                ui.postDelayed(checkpoint, 700);
            });
            if (busy) {
                if (operation.jobs != null) pane.button(actions, "Jeda cek", false, true, this::pauseJob);
                else pane.button(actions, "Hentikan", false, true, this::stopStream);
            } else if (job != null) {
                pane.button(actions, "Cek status", true, true, () -> {
                    if (gateway.online()) startJob(job, null, false); else configure();
                });
                pane.button(actions, "Batalkan job", false, online, () -> confirmCancel(job));
                pane.button(actions, "Lepas pelacakan", false, true, () -> abandon(job));
            } else {
                pane.button(actions, online ? "Kirim ke gateway" : "Simpan offline", true, true, this::submit);
            }
        } catch (JSONException invalid) { pane.feedback("Sesi tidak bisa dibaca."); }
        pane.install();
    }

    private void configure() {
        gateway.configure(pane, notice -> {
            String text = writeDraft() ? notice : notice + " Draf belum tersimpan.";
            render(text);
        });
    }

    private void save() throws JSONException {
        String raw = state.encode();
        if (raw.length() > MAX_SNAPSHOT || !prefs.edit().putString(SNAPSHOT, raw).commit()) {
            throw new JSONException("Penyimpanan chat belum berhasil");
        }
    }

    private boolean writeDraft() {
        if (state == null || pane.composer == null || operation != null) return true;
        try {
            String draft = pane.composer.getText().toString();
            if (!draft.equals(state.draft())) { state.draft(draft); save(); }
            return true;
        } catch (JSONException failure) { return false; }
    }

    private void saveDraft() {
        if (!writeDraft()) pane.feedback("Draf belum bisa disimpan.");
    }

    private void restore(String before) {
        if (before != null) try { state = new ChatState(before); }
        catch (JSONException impossible) { state = null; }
    }

    private void chooseSession() {
        JSONArray sessions = state.sessions();
        String[] titles = new String[sessions.length()];
        for (int i = 0; i < titles.length; i++) titles[i] = sessions.optJSONObject(i).optString("title");
        new AlertDialog.Builder(this).setTitle("Sesi chat").setItems(titles, (d, i) -> select(i))
                .setPositiveButton("Chat baru", (d, i) -> select(-1)).setNegativeButton("Tutup", null).show();
    }

    private void select(int index) {
        if (operation != null) return;
        if (!writeDraft()) { pane.feedback("Simpan draf terlebih dahulu."); return; }
        String before = null;
        try {
            before = state.encode();
            if (index == -1) state.create();
            else state.select(state.sessions().getJSONObject(index).getString("id"));
            save();
            render("");
        } catch (JSONException failure) { restore(before); pane.feedback("Sesi tidak bisa dibuka atau disimpan."); }
    }

    private void submit() {
        if (state == null || operation != null || pane.composer == null) return;
        String prompt = pane.composer.getText().toString();
        if (prompt.trim().isEmpty()) { pane.feedback("Tulis pesan terlebih dahulu."); return; }
        if (gateway.online() && gateway.model.isEmpty()) { pane.feedback("Isi ID model di Gateway."); return; }
        String before = null;
        try {
            if (pendingJob() != null) return;
            state.draft(prompt);
            before = state.encode();
            JSONObject reply = state.begin(prompt);
            if (!gateway.online()) {
                JSONArray items = state.messages();
                items.remove(items.length() - 1);
                save();
                render("Pesan disimpan offline. Belum dikirim.");
                return;
            }
            JSONArray messages = state.requestMessages("");
            if (gateway.durable) {
                String id = UUID.randomUUID().toString();
                byte[] body = GatewayJobClient.submission(id, gateway.model, messages);
                reply.put("jobId", id);
                save(); // Never start POST until the UUID has been persisted.
                startJob(reply, body, false);
            } else {
                int index = state.messages().length() - 1;
                save();
                ChatGateway.Operation op = start(reply, false, "Menghubungi gateway NeXa…");
                op.stream(gateway.token, gateway.model, messages, text -> {
                    if (operation == op && updateReply(reply, "pending", text)) pane.transcript.refreshMessage(index);
                }, result -> finish(op, result));
            }
        } catch (JSONException failure) {
            restore(before);
            pane.feedback("Pesan belum dikirim. Periksa batas riwayat dan konteks atau gunakan sesi baru.");
        }
    }

    private ChatGateway.Operation start(JSONObject reply, boolean durable, String notice) {
        ChatGateway.Operation op = new ChatGateway.Operation(ui, durable);
        operation = op;
        activeReply = reply;
        render(notice);
        return op;
    }

    private void startJob(JSONObject reply, byte[] body, boolean cancel) {
        if (operation != null || !gateway.online()) return;
        ChatGateway.Operation op = start(reply, true, cancel ? "Meminta pembatalan job…" : "Menghubungi gateway NeXa…");
        op.job(gateway.token, reply.optString("jobId"), body, cancel, notice -> {
            if (operation == op) pane.feedback(notice);
        }, result -> finish(op, result));
    }

    private boolean updateReply(JSONObject item, String status, String text) {
        if (text.length() > ChatState.MAX_TEXT) return false;
        String previous = item.optString("text"), oldStatus = item.optString("status");
        try {
            item.put("text", text).put("status", status);
            save();
            return true;
        } catch (JSONException failure) {
            try { item.put("text", previous).put("status", oldStatus); }
            catch (JSONException impossible) { /* Keys and values are strings. */ }
            return false;
        }
    }

    private void finish(ChatGateway.Operation op, ChatJobFlow.Outcome result) {
        if (operation != op) return;
        String notice = result.notice;
        if (result.expired) gateway.token = "";
        if (result.status != null && !updateReply(activeReply, result.status, result.text)) {
            notice = "Balasan belum bisa disimpan di perangkat.";
            if (op.jobs != null) notice += " ID job dipertahankan; coba cek lagi setelah ruang cukup.";
            else updateReply(activeReply, "interrupted", activeReply.optString("text"));
        }
        operation = null;
        activeReply = null;
        render(notice);
    }

    private void confirmCancel(JSONObject item) {
        new AlertDialog.Builder(this).setTitle("Batalkan job?")
                .setMessage("Pembatalan di NeXa tidak menjamin pemrosesan di provider ikut berhenti.")
                .setNegativeButton("Kembali", null).setPositiveButton("Batalkan job", (d, n) -> startJob(item, null, true)).show();
    }

    private void abandon(JSONObject item) {
        new AlertDialog.Builder(this).setTitle("Lepas pelacakan?")
                .setMessage("Ini tidak membatalkan job server. Balasan tidak akan diambil lagi dari chat ini.")
                .setNegativeButton("Kembali", null).setPositiveButton("Lepas", (d, n) -> {
                    if (operation != null) return;
                    render(updateReply(item, "interrupted", "Pelacakan dilepas di perangkat.")
                            ? "Job server tidak dibatalkan." : "Perubahan belum tersimpan.");
                }).show();
    }

    private void detach() {
        ChatGateway.Operation op = operation;
        operation = null;
        activeReply = null;
        if (op != null) op.detach();
    }

    private void pauseJob() {
        detach();
        render("Pengecekan dijeda. Job tidak dibatalkan.");
    }

    private void stopStream() {
        ChatGateway.Operation op = operation;
        if (op == null || op.jobs != null) return;
        op.detach();
        finish(op, new ChatJobFlow.Outcome("interrupted", activeReply.optString("text"), "Streaming dihentikan.", false));
    }

    @Override protected void onStart() {
        super.onStart();
        if (redraw) { redraw = false; render("Pengecekan dijeda. Job tidak dibatalkan."); }
    }

    @Override protected void onStop() {
        ui.removeCallbacks(checkpoint);
        if (operation != null && operation.jobs != null) { detach(); redraw = true; }
        else saveDraft();
        super.onStop();
    }

    @Override protected void onDestroy() {
        detach();
        if (gateway != null) gateway.token = "";
        ui.removeCallbacksAndMessages(null);
        super.onDestroy();
    }
}
