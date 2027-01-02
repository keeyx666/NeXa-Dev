package com.nexa.dev;

import android.app.AlertDialog;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.text.InputType;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.LinearLayout;
import java.io.File;
import java.io.IOException;
import java.util.List;
import java.util.concurrent.CancellationException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONArray;
import org.json.JSONException;

/** Shared, device-gated offline chat. No provider selector, network or silent fallback. */
public class AstraActivity extends OwnerAccess {
    static final ExecutorService WORK = Executors.newSingleThreadExecutor(r -> new Thread(r, "astra-offline"));
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final AstraEngine engine = new AstraEngine();
    private final Runnable draftSave = this::saveDraft;
    private final Runnable refresh = this::refreshRate;
    private ChatArchive db;
    private ChatHistory.View page;
    private ChatPane pane;
    private AlertDialog chooser;
    private volatile long epoch;
    private Turn active;
    private boolean busy;

    private static final class Turn {
        final AtomicBoolean stop = new AtomicBoolean();
        final ReplyStream reply = new ReplyStream(SystemClock.elapsedRealtime());
        long id;
        long nextWrite;
        final TextRate rate = new TextRate();
    }

    String chatTitle() { return "Astra"; }

    final boolean canNavigate() {
        return ownerVisible() && !busy && page != null && active == null && chooser == null;
    }

    void navigation(ChatPane panel, LinearLayout row, boolean enabled) {
        panel.button(row, "+ Chat baru", false, enabled, () -> {
            if (canNavigate()) { saveDraft(); open(null, true); }
        });
        panel.button(row, "Riwayat", false, enabled, () -> { if (canNavigate()) sessions(0); });
    }

    @Override protected void onOwnerVerified() {
        if (db == null) db = new ChatArchive(this);
        open(null, false);
    }

    private void post(long expected, Runnable task) {
        ui.post(() -> {
            if (epoch == expected && ownerVisible() && !isFinishing() && !isDestroyed()) task.run();
        });
    }

    private void open(String session, boolean change) {
        long current = ++epoch;
        busy = true;
        ChatPane loading = new ChatPane(this);
        loading.title(chatTitle(), 28);
        loading.text(loading.root, "Qwen3 · Hanya di perangkat", 15, ChatPane.MINT);
        loading.feedback("Membuka ruang privat…");
        loading.install();
        pane = loading;
        WORK.execute(() -> {
            try {
                boolean interrupted = db.initialize(null);
                if (change) db.selectOrCreate(session);
                ChatHistory.View next = new ChatHistory.View(db, 0, false);
                if (!engine.ready()) {
                    File dir = getNoBackupFilesDir();
                    File installed = new File(dir, AstraModelFile.NAME);
                    if (!installed.exists() && new android.os.StatFs(dir.getPath()).getAvailableBytes()
                            < AstraModelFile.SIZE + 32L * 1024 * 1024) throw new IOException("Insufficient storage");
                    File weights = AstraModelFile.prepare(getNoBackupFilesDir(),
                            () -> getAssets().open(AstraModelFile.NAME), percent -> {
                                if (current != epoch) throw new CancellationException();
                                if (percent % 5 == 0) post(current, () -> loading.feedback("Memeriksa model · " + percent + "%"));
                            });
                    if (current != epoch) return;
                    post(current, () -> loading.feedback("Memuat Qwen3 ke memori…"));
                    engine.load(weights);
                }
                post(current, () -> show(next, interrupted ? "Balasan sebelumnya terputus." : ""));
            } catch (CancellationException ignored) {
                // Owner locked the activity. A fresh session will be opened after verification.
            } catch (IOException e) {
                fail(current, "Bobot model belum lolos pemeriksaan. Pastikan ruang kosong minimal 700 MB.");
            } catch (Exception | LinkageError | OutOfMemoryError e) {
                fail(current, "Model atau arsip lokal belum bisa dibuka. Tidak ada pengiriman ke luar perangkat.");
            }
        });
    }

    private void fail(long current, String message) {
        post(current, () -> {
            active = null;
            ui.removeCallbacks(refresh);
            busy = false;
            pane = new ChatPane(this);
            pane.title(chatTitle() + " · Offline", 24);
            pane.feedback(message);
            pane.button(pane.row(pane.root), "Coba lagi", true, true, () -> open(null, false));
            pane.install();
        });
    }

    private void show(ChatHistory.View next, String notice) {
        page = next;
        active = null;
        busy = false;
        ui.removeCallbacks(refresh);
        draw(notice);
    }

    private void draw(String notice) {
        ui.removeCallbacks(draftSave);
        pane = new ChatPane(this);
        pane.title(chatTitle(), 24);
        pane.text(pane.root, "Qwen3 · 0,6B · Offline di perangkat", 13, ChatPane.MINT);
        LinearLayout nav = pane.row(pane.root);
        navigation(pane, nav, !busy);
        if (page.page.older) pane.button(nav, "Lebih lama", false, !busy, () -> move(false));
        if (page.page.newer) pane.button(nav, "Lebih baru", false, !busy, () -> move(true));
        pane.feedback(notice);
        if (active != null) pane.speed("Menunggu teks…");
        if (page.page.items.length() == 0) {
            pane.text(pane.root, "Apa yang ingin kamu bahas?", 19, ChatPane.TEXT);
            pane.text(pane.root, "Pesan diproses di sini. Tidak ada akun atau API cloud.", 14, ChatPane.MUTED);
            pane.root.addView(new View(this), new LinearLayout.LayoutParams(-1, 0, 1));
        } else pane.history(page.page.items, false);
        LinearLayout actions = pane.input(page.session.draft, !busy, () -> {
            ui.removeCallbacks(draftSave);
            ui.postDelayed(draftSave, 650);
        });
        pane.composer.setSaveEnabled(false);
        pane.composer.setImeOptions(EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        pane.composer.setRawInputType(pane.composer.getInputType() | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        pane.composer.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        if (active == null) pane.button(actions, "Kirim", true, !busy, this::send);
        else pane.button(actions, "Hentikan", false, true, () -> {
            if (active == null) return;
            active.stop.set(true);
            pane.feedback("Menghentikan jawaban…");
        });
        pane.install();
    }

    private void saveDraft() {
        ui.removeCallbacks(draftSave);
        if (busy || page == null || pane == null || pane.composer == null) return;
        String sid = page.session.id, text = pane.composer.getText().toString();
        long current = epoch;
        WORK.execute(() -> {
            try { db.draft(sid, text); }
            catch (Exception e) { post(current, () -> pane.feedback("Draf belum tersimpan.")); }
        });
    }

    private void move(boolean forward) {
        if (busy) return;
        saveDraft();
        busy = true;
        pane.composer.setEnabled(false);
        long before = forward ? page.page.last : page.page.first, current = epoch;
        WORK.execute(() -> {
            try {
                ChatHistory.View next = new ChatHistory.View(db, before, forward);
                post(current, () -> show(next, ""));
            } catch (Exception e) { fail(current, "Halaman arsip tidak dapat dimuat."); }
        });
    }

    private void sessions(long before) {
        if (busy) return;
        saveDraft();
        long current = epoch;
        WORK.execute(() -> {
            try {
                List<ChatArchive.Session> rows = db.sessions(before);
                post(current, () -> {
                    if (busy || chooser != null) return;
                    int count = Math.min(rows.size(), ChatArchive.SESSION_PAGE);
                    String[] labels = new String[count + (rows.size() > count ? 1 : 0)];
                    for (int i=0; i<count; i++) labels[i] = rows.get(i).title;
                    if (count < labels.length) labels[count] = "Riwayat sebelumnya…";
                    chooser = new AlertDialog.Builder(this).setTitle("Chat tersimpan")
                            .setNegativeButton("Tutup", null).setItems(labels, (d, i) -> {
                                if (i == count) ui.post(() -> { if (ownerVisible()) sessions(rows.get(count - 1).order); });
                                else { saveDraft(); open(rows.get(i).id, true); }
                            }).create();
                    chooser.setOnDismissListener(d -> chooser = null);
                    if (chooser.getWindow() != null) chooser.getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE);
                    chooser.show();
                });
            } catch (Exception e) { fail(current, "Riwayat belum dapat dibaca."); }
        });
    }

    private void send() {
        if (busy || active != null || !ownerVisible()) return;
        String text = pane.composer.getText().toString();
        if (text.trim().isEmpty()) { pane.feedback("Tulis pesan terlebih dahulu."); return; }
        if (text.length() > 24000) { pane.feedback("Pesan terlalu panjang. Bagi menjadi beberapa bagian."); return; }
        ui.removeCallbacks(draftSave);
        busy = true;
        pane.composer.setEnabled(false);
        long current = ++epoch;
        Turn turn = new Turn();
        active = turn;
        ChatArchive.Session session = page.session;
        WORK.execute(() -> generate(current, turn, session, text));
    }

    private void generate(long current, Turn turn, ChatArchive.Session session, String prompt) {
        try {
            db.draft(session.id, prompt);
            if (turn.stop.get()) return;
            JSONArray context = ChatHistory.context(db, session.id, prompt);
            turn.id = db.begin(session, prompt, true, "");
            ChatHistory.View pending = new ChatHistory.View(db, 0, false);
            post(current, () -> {
                page = pending;
                draw("");
                refreshRate();
            });
            String state = "complete";
            String message;
            try {
                boolean complete = engine.generate(context, turn.stop::get, delta -> receive(current, turn, delta));
                if (turn.stop.get()) throw new CancellationException();
                if (turn.reply.text().trim().isEmpty()) throw new IllegalStateException("Empty completion");
                if (!complete) state = "interrupted";
                // Count the visible text with Qwen's own tokenizer, not the number of callbacks.
                turn.reply.usage(engine.countTextTokens(turn.reply.text()));
                message = complete ? turn.reply.summary(SystemClock.elapsedRealtime()) : "Batas 4096 token tercapai.";
            } catch (CancellationException e) {
                state = "interrupted"; message = "Balasan dihentikan.";
            } catch (AstraPrompt.TooLong e) {
                state = "error"; message = "Pesan melebihi konteks lokal. Draf dipertahankan.";
                db.draft(session.id, prompt);
            } catch (Exception | LinkageError | OutOfMemoryError e) {
                state = "error"; message = "Inferensi lokal gagal. Tidak dialihkan ke penyedia lain.";
            }
            db.update(turn.id, state, turn.reply.text());
            ChatHistory.View next = new ChatHistory.View(db, 0, false);
            String result = message;
            post(current, () -> show(next, result));
        } catch (Exception e) { fail(current, "Tidak dapat menyimpan percakapan lokal."); }
    }

    private void receive(long current, Turn turn, String delta) {
        long now = SystemClock.elapsedRealtime();
        long delay = turn.reply.append(delta, now);
        if (delay >= 0) ui.postDelayed(() -> {
            if (epoch != current || active != turn || !ownerVisible()) return;
            try {
                String text = turn.reply.frame(SystemClock.elapsedRealtime());
                int index = page.page.partial(turn.id, text);
                if (index >= 0 && pane.transcript != null) pane.transcript.updateMessage(index, text);
            } catch (JSONException e) { turn.stop.set(true); }
        }, delay);
        if (turn.rate.due(now)) turn.rate.sample(now, engine.countTextTokens(turn.reply.text()));
        if (now >= turn.nextWrite) {
            turn.nextWrite = now + 1000;
            try { db.update(turn.id, "pending", turn.reply.text()); }
            catch (JSONException e) { throw new IllegalStateException(e); }
        }
    }

    private void refreshRate() {
        if (active == null || !ownerVisible()) return;
        long now = SystemClock.elapsedRealtime();
        String rate = active.rate.display(now);
        pane.speed(rate == null ? active.reply.live(now) : rate);
        ui.postDelayed(refresh, 250);
    }

    @Override protected void onOwnerLocked() {
        saveDraft();
        ++epoch;
        if (active != null) active.stop.set(true);
        active = null;
        if (chooser != null) chooser.dismiss();
        ui.removeCallbacksAndMessages(null);
        pane = null;
        page = null;
        WORK.execute(this::releaseLocal);
    }

    private void releaseLocal() {
        try { engine.close(); }
        finally { if (db != null) db.close(); }
    }

    @Override protected void onDestroy() {
        ++epoch;
        if (active != null) active.stop.set(true);
        ui.removeCallbacksAndMessages(null);
        WORK.execute(this::releaseLocal);
        super.onDestroy();
    }
}
