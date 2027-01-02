package com.nexa.dev;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ListView;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.Consumer;
import org.json.JSONArray;
import org.json.JSONException;

public final class ChatActivity extends Activity {
    // Shared with backup activity: serialize all archive work across screen recreation.
    static final ExecutorService DISK = Executors.newSingleThreadExecutor(r -> new Thread(r, "nexa-chat-disk"));
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final Runnable checkpoint = this::saveDraft;
    private SharedPreferences prefs;
    private ChatArchive archive;
    private ChatHistory.View view;
    private ChatPane pane;
    private ChatGateway gateway;
    private ChatGateway.Operation operation;
    private long activeReply;
    private String draft = "";
    private long nextCheckpoint;
    private boolean diskBusy, visible, redraw;
    // Coalesced partial writes: one pending write, always the newest text.
    private final Object partialLock = new Object();
    private String pendingPartial;
    private long pendingPartialId;
    private boolean partialScheduled;
    private NetworkMonitor network;
    private boolean networkReady;

    private interface DiskWork<T> { T run() throws JSONException; }

    @Override protected void attachBaseContext(android.content.Context base) {
        android.content.res.Configuration config = AppLocale.resolveConfiguration(
                base, base.getResources().getConfiguration());
        super.attachBaseContext(base.createConfigurationContext(config));
    }

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(false);
        prefs = getSharedPreferences("nexa_chat", MODE_PRIVATE);
        archive = new ChatArchive(this);
        network = new NetworkMonitor(this, this::onConnectivity);
        reload();
    }

    private void reload() {
        // A malformed gateway preference must not prevent offline history from opening.
        if (gateway == null) try { gateway = new ChatGateway(prefs); }
        catch (ClassCastException badSettings) { /* Offline mode remains usable. */ }
        access("Membuka riwayat…", () -> {
            boolean interrupted = archive.initializeFromPreferences(prefs);
            return new Loaded(new ChatHistory.View(archive, 0, false), interrupted);
        }, loaded -> show(loaded.view, loaded.interrupted ? "Streaming sebelumnya terputus. Pesan tidak dikirim ulang." : ""));
    }

    private static final class Loaded {
        final ChatHistory.View view;
        final boolean interrupted;
        Loaded(ChatHistory.View view, boolean interrupted) { this.view = view; this.interrupted = interrupted; }
    }

    private <T> void access(String notice, DiskWork<T> task, Consumer<T> complete) {
        access(notice, task, complete, true);
    }

    private <T> void access(String notice, DiskWork<T> task, Consumer<T> complete, boolean rebuild) {
        diskBusy = true;
        if (rebuild) render(notice);
        else pane.feedback(notice);
        DISK.execute(() -> {
            try {
                T result = task.run();
                ui.post(() -> {
                    if (isFinishing() || isDestroyed()) return;
                    diskBusy = false;
                    complete.accept(result);
                });
            } catch (Exception failure) {
                ui.post(() -> {
                    if (isFinishing() || isDestroyed()) return;
                    diskBusy = false;
                    view = null;
                    render("Riwayat belum bisa dibuka atau disimpan. Data lama tidak ditimpa.");
                });
            }
        });
    }

    private void show(ChatHistory.View next, String notice) {
        view = next;
        draft = next.session.draft;
        render(notice);
    }

    private boolean online() { return gateway != null && gateway.online(); }

    private void render(String notice) {
        ui.removeCallbacks(checkpoint);
        pane = new ChatPane(this);
        pane.title("NeXa Dev", 24);
        boolean online = online(), busy = diskBusy || operation != null;
        String mode = !online ? "Offline · Hanya di perangkat"
                : gateway.durable ? "Gateway · Job tersimpan" : "Gateway · Streaming";
        if (online && network != null && !network.currentUsable()) {
            mode += " · Jaringan belum tervalidasi";
        }
        pane.text(pane.root, mode, 13, ChatPane.MINT);
        LinearLayout nav = pane.row(pane.root);
        pane.button(nav, "Sesi chat", false, view != null && !busy, () -> chooseSession(0));
        pane.button(nav, "Gateway", false, view != null && gateway != null && !busy, this::configure);
        pane.button(nav, getString(R.string.action_model_lab), false, !busy, () -> startActivity(new Intent(this, MainActivity.class)));
        pane.button(nav, getString(R.string.action_owner_control), false, !busy,
                () -> startActivity(new Intent(this, OwnerControlActivity.class)));
        pane.feedback(notice);
        if (operation != null && operation.jobs == null) pane.speed("Menunggu teks…");
        if (view == null) {
            if (!busy) pane.button(pane.row(pane.root), "Muat ulang riwayat", true, true, this::reload);
            pane.install();
            return;
        }
        ChatArchive.Message pending = view.pending;
        boolean job = pending != null && GatewayJobClient.validId(pending.jobId);
        pane.title(view.session.title, 20);
        if (job && !online && notice.isEmpty()) {
            pane.feedback("Job tersimpan. Masukkan token akun owner yang sama untuk mengecek hasil.");
        }
        if (view.page.older || view.page.newer) {
            LinearLayout pages = pane.row(pane.root);
            if (view.page.older) pane.button(pages, "Pesan lebih lama", false, !busy, () -> page(false));
            if (view.page.newer) pane.button(pages, "Pesan lebih baru", false, !busy, () -> page(true));
        }
        pane.history(view.page.items, online);
        LinearLayout actions = pane.input(draft, !busy && pending == null, () -> {
            draft = pane.composer.getText().toString();
            ui.removeCallbacks(checkpoint);
            ui.postDelayed(checkpoint, 700);
        });
        if (operation != null) {
            if (operation.jobs != null) pane.button(actions, "Jeda cek", false, true, this::pauseJob);
            else pane.button(actions, "Hentikan", false, true, this::stopStream);
        } else if (!diskBusy && job) {
            pane.button(actions, "Cek status", true, true, () -> {
                if (online()) startJob(pending, null, false); else if (gateway != null) configure();
            });
            pane.button(actions, "Batalkan job", false, online, () -> confirmCancel(pending));
            pane.button(actions, "Lepas pelacakan", false, true, () -> abandon(pending));
        } else if (!diskBusy && pending == null) {
            pane.button(actions, online ? "Kirim ke gateway" : "Simpan offline", true, true, this::submit);
        }
        pane.button(actions, "Arsip", false, !busy, this::openBackup);
        pane.install();
    }

    private void openBackup() {
        if (view == null || diskBusy || operation != null) return;
        saveDraft();
        startActivityForResult(new Intent(this, ChatBackupActivity.class), 9191);
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        // Always re-read selection and imported sessions, even when the backup screen returns canceled.
        if (request == 9191 && operation == null && !diskBusy) reload();
    }

    private void configure() {
        saveDraft();
        gateway.configure(pane, notice -> { saveDraft(); render(notice); });
    }

    private void saveDraft() {
        ui.removeCallbacks(checkpoint);
        if (view == null || view.pending != null || operation != null || diskBusy) return;
        String session = view.session.id, text = draft;
        DISK.execute(() -> {
            try { archive.draft(session, text); }
            catch (Exception error) {
                ui.post(() -> {
                    if (!isDestroyed() && !isFinishing() && view != null && !diskBusy && operation == null
                            && session.equals(view.session.id) && draft.equals(text)) pane.feedback("Draf belum bisa disimpan.");
                });
            }
        });
    }

    private void page(boolean forward) {
        long pivot = forward ? view.page.last : view.page.first;
        saveDraft();
        access("Membuka halaman…", () -> new ChatHistory.View(archive, pivot, forward),
                next -> { view = next; render(""); });
    }

    private void chooseSession(long before) {
        saveDraft();
        access("Membuka sesi…", () -> archive.sessions(before), rows -> showSessions(before, rows));
    }

    private void showSessions(long before, List<ChatArchive.Session> rows) {
        render("");
        if (!visible || isFinishing() || isDestroyed()) return;
        int count = Math.min(ChatArchive.SESSION_PAGE, rows.size()), offset = before == 0 ? 0 : 1;
        String[] titles = new String[count + offset];
        if (offset != 0) titles[0] = "Sesi terbaru";
        for (int i = 0; i < count; i++) titles[i + offset] = rows.get(i).title;
        LinearLayout content = pane.column();
        int inset = pane.dp(12);
        content.setPadding(inset, 0, inset, 0);
        ListView list = new ListView(this);
        list.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_list_item_1, titles));
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("Sesi chat")
                .setView(content)
                .setPositiveButton("Chat baru", (d, i) -> select(null))
                .setNegativeButton("Tutup", null).create();
        if (rows.size() > count) {
            Button older = new Button(this);
            older.setText("Sesi lebih lama");
            older.setAllCaps(false);
            older.setMinHeight(pane.dp(48));
            older.setOnClickListener(v -> {
                dialog.dismiss();
                chooseSession(rows.get(count - 1).order);
            });
            content.addView(older, new LinearLayout.LayoutParams(-1, -2));
        }
        int height = Math.min(280, Math.max(80, getResources().getConfiguration().screenHeightDp / 3));
        content.addView(list, new LinearLayout.LayoutParams(-1, pane.dp(height)));
        list.setOnItemClickListener((parent, item, position, id) -> {
            dialog.dismiss();
            if (position < offset) chooseSession(0); else select(rows.get(position - offset).id);
        });
        dialog.show();
    }

    private void select(String id) {
        ChatHistory.View previous = view;
        String text = draft;
        access("Membuka sesi…", () -> {
            if (previous.pending == null) archive.draft(previous.session.id, text);
            archive.selectOrCreate(id);
            return new ChatHistory.View(archive, 0, false);
        }, next -> show(next, ""));
    }

    private static final class Submission {
        final ChatHistory.View next;
        final JSONArray messages;
        final byte[] body;
        Submission(ChatHistory.View next, JSONArray messages, byte[] body) {
            this.next = next; this.messages = messages; this.body = body;
        }
    }

    private void submit() {
        if (view == null || diskBusy || operation != null || view.pending != null) return;
        String text = draft;
        if (text.trim().isEmpty()) { pane.feedback("Tulis pesan terlebih dahulu."); return; }
        ChatArchive.Session session = view.session;
        boolean online = online(), durable = online && gateway.durable;
        String model = online ? gateway.model : "";
        if (online && model.isEmpty()) { pane.feedback("Isi ID model di Gateway."); return; }
        access("Menyimpan pesan…", () -> {
            archive.draft(session.id, text);
            String job = durable ? UUID.randomUUID().toString() : "";
            JSONArray messages = null;
            byte[] body = null;
            if (online) try {
                messages = ChatHistory.context(archive, session.id, text);
                if (durable) body = GatewayJobClient.submission(job, model, messages);
            } catch (JSONException oversized) { return new Submission(null, null, null); }
            long rowId = archive.begin(session, text, online, job);
            ChatHistory.View next = new ChatHistory.View(archive, 0, false);
            if (online && (next.pending == null || next.pending.id != rowId || !job.equals(next.pending.jobId))) {
                throw new JSONException("Pending reply not found after commit");
            }
            return new Submission(next, messages, body);
        }, submission -> {
            if (submission.next == null) { render("Pesan belum dikirim: prompt terlalu besar untuk gateway. Draf tetap disimpan."); return; }
            view = submission.next;
            draft = view.session.draft;
            if (!online) { render("Pesan disimpan offline. Belum dikirim."); return; }
            ChatArchive.Message reply = view.pending;
            if (!visible) {
                if (durable) render("Pelacakan disimpan. Cek status; tidak ada pengiriman otomatis.");
                else persistReply(reply.id, "interrupted", "", "Streaming belum dimulai. Pesan tidak dikirim ulang.");
            } else if (durable) startJob(reply, submission.body, false);
            else {
                ChatGateway.Operation op = start(reply, false, "Menghubungi gateway NeXa…");
                op.stream(gateway.token, model, submission.messages, value -> partial(op, reply.id, value),
                        speed -> { if (operation == op && visible) pane.speed(speed); },
                        tool -> { if (operation == op) pane.feedback(tool); },
                        result -> finish(op, result));
            }
        });
    }

    private ChatGateway.Operation start(ChatArchive.Message reply, boolean durable, String notice) {
        ChatGateway.Operation op = new ChatGateway.Operation(ui, durable);
        operation = op;
        activeReply = reply.id;
        nextCheckpoint = 0;
        render(notice);
        return op;
    }

    private void startJob(ChatArchive.Message reply, byte[] body, boolean cancel) {
        if (operation != null || diskBusy || !visible || !online()) return;
        ChatGateway.Operation op = start(reply, true, cancel ? "Meminta pembatalan job…" : "Menghubungi gateway NeXa…");
        op.job(gateway.token, reply.jobId, body, cancel, notice -> {
            if (operation == op) pane.feedback(notice);
        }, result -> finish(op, result));
    }

    private void partial(ChatGateway.Operation op, long id, String text) {
        if (operation != op || text.length() > ChatArchive.MAX_TEXT) return;
        if (nextCheckpoint == 0) pane.feedback("Menerima balasan…");
        try {
            int index = view.page.partial(id, text);
            if (index >= 0) pane.transcript.updateMessage(index, text);
        } catch (JSONException invalid) { pane.feedback("Tampilan balasan sementara belum bisa diperbarui."); }
        long now = SystemClock.elapsedRealtime();
        if (now >= nextCheckpoint) {
            nextCheckpoint = now + 1000;
            queuePartial(id, text);
        }
    }

    /**
     * Persist the newest partial text without queueing one full-text write per
     * delta. A long answer used to enqueue hundreds of rewrites on the single
     * disk thread, so the UI fell behind the stream.
     */
    private void queuePartial(long id, String text) {
        synchronized (partialLock) {
            pendingPartialId = id;
            pendingPartial = text;
            if (partialScheduled) return;
            partialScheduled = true;
        }
        DISK.execute(() -> {
            long writeId;
            String writeText;
            synchronized (partialLock) {
                writeId = pendingPartialId;
                writeText = pendingPartial;
                pendingPartial = null;
                partialScheduled = false;
            }
            if (writeText == null) return;
            try { archive.update(writeId, "pending", writeText); }
            catch (Exception ignored) { }
        });
    }

    private void finish(ChatGateway.Operation op, ChatJobFlow.Outcome result) {
        if (operation != op) return;
        long id = activeReply;
        operation = null;
        activeReply = 0;
        if (op.jobs == null && !result.text.isEmpty()) {
            try {
                int index = view.page.partial(id, result.text);
                if (index >= 0) pane.transcript.updateMessage(index, result.text);
            } catch (JSONException ignored) { /* Final update still goes to the archive. */ }
        }
        if (result.expired) gateway.token = "";
        if (result.status == null) render(result.notice);
        else persistReply(id, result.status, result.text, result.notice);
    }

    private void persistReply(long id, String status, String text, String notice) {
        access("Menyimpan status…", () -> {
            archive.update(id, status, text);
            return new ChatHistory.View(archive, 0, false);
        }, next -> show(next, notice), pane == null || pane.speed == null);
    }

    private void confirmCancel(ChatArchive.Message reply) {
        new AlertDialog.Builder(this).setTitle("Batalkan job?")
                .setMessage("Pembatalan di NeXa tidak menjamin pemrosesan di provider ikut berhenti.")
                .setNegativeButton("Kembali", null).setPositiveButton("Batalkan job", (d, n) -> startJob(reply, null, true)).show();
    }

    private void abandon(ChatArchive.Message reply) {
        new AlertDialog.Builder(this).setTitle("Lepas pelacakan?")
                .setMessage("Ini tidak membatalkan job server. Balasan tidak akan diambil lagi dari chat ini.")
                .setNegativeButton("Kembali", null).setPositiveButton("Lepas", (d, n) -> {
                    if (!visible || operation != null || diskBusy) return;
                    persistReply(reply.id, "interrupted", "Pelacakan dilepas di perangkat.", "Job server tidak dibatalkan.");
                }).show();
    }

    private void detach() {
        ChatGateway.Operation op = operation;
        operation = null;
        activeReply = 0;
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
        finish(op, new ChatJobFlow.Outcome("interrupted", op.received(), "Streaming dihentikan.", false));
    }

    @Override protected void onStart() {
        super.onStart();
        visible = true;
        if (network != null) network.start();
        if (redraw) { redraw = false; render("Pengecekan dijeda. Job tidak dibatalkan."); }
        resumePending();
    }

    /**
     * Reconnect after a real usability change, debounced so a flapping link
     * cannot restart the same request repeatedly. Nothing is resubmitted: a
     * durable job is only polled again, and a streaming reply is left
     * interrupted until the user asks for a new message.
     */
    private void onConnectivity(boolean usable) {
        networkReady = usable;
        if (!usable) {
            if (operation == null && view != null && view.pending != null) {
                render("Jaringan tidak dapat digunakan. Job tetap tersimpan di server.");
            }
            return;
        }
        if (network == null || !network.canReconnectNow()) return;
        network.noteReconnect();
        if (operation == null) resumePending();
    }

    /** After a cold start or a network recovery, resume tracking an existing job. */
    private void resumePending() {
        if (!visible || operation != null || diskBusy || view == null || view.pending == null) return;
        if (!online()) return;
        ChatArchive.Message pending = view.pending;
        if (!GatewayJobClient.validId(pending.jobId)) return;
        startJob(pending, null, false);
    }

    @Override protected void onStop() {
        visible = false;
        if (network != null) network.stop();
        if (operation != null && operation.jobs != null) { detach(); redraw = true; }
        else if (operation != null) {
            String latest = operation.received();
            if (!latest.isEmpty()) queuePartial(activeReply, latest);
        } else saveDraft();
        super.onStop();
    }

    @Override protected void onDestroy() {
        detach();
        if (gateway != null) gateway.token = "";
        ui.removeCallbacksAndMessages(null);
        DISK.execute(archive::close);
        super.onDestroy();
    }
}
