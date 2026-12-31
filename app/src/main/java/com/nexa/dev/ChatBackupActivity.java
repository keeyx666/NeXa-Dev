package com.nexa.dev;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import java.io.InputStream;
import java.io.OutputStream;

/** Explicit SAF documents only. Chat and Studio are separate additive backup formats. */
public final class ChatBackupActivity extends Activity {
    private static final int EXPORT = 9101, IMPORT = 9102, STUDIO_EXPORT = 9103, STUDIO_IMPORT = 9104;
    // Process-only coordinator survives screen rotation; never auto-retry after process death.
    private static volatile boolean transferring;
    private static volatile String lastOutcome = "";
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final Runnable monitor = new Runnable() {
        @Override public void run() {
            if (isDestroyed() || isFinishing()) return;
            if (transferring) ui.postDelayed(this, 350);
            else render(lastOutcome);
        }
    };
    private ChatPane pane;
    private boolean picking;

    private static boolean studio(int request) { return request == STUDIO_EXPORT || request == STUDIO_IMPORT; }
    private static boolean exporting(int request) { return request == EXPORT || request == STUDIO_EXPORT; }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        picking = state != null && state.getBoolean("picking", false);
        render(transferring ? "Operasi arsip masih berjalan…" : lastOutcome);
        if (transferring) ui.postDelayed(monitor, 350);
    }

    private void render(String notice) {
        if (isFinishing() || isDestroyed()) return;
        boolean enabled = !transferring && !picking;
        pane = new ChatPane(this);
        pane.title("Arsip NeXa Dev", 24);
        LinearLayout nav = pane.row(pane.root);
        pane.button(nav, "Studio lokal", false, enabled, () -> startActivity(new Intent(this, StudioActivity.class)));
        pane.button(nav, "Kembali ke chat", false, enabled, this::finish);
        pane.feedback(notice);
        ScrollView scroll = new ScrollView(this);
        LinearLayout body = pane.column();
        scroll.addView(body);
        pane.root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        pane.text(body, "Backup privat · dua format terpisah", 18, ChatPane.TEXT);
        pane.text(body, "File berisi teks biasa, bukan backup terenkripsi. Pilih penyimpanan privat. Penyedia file/cloud dapat menyinkronkan isinya. Token gateway dan secret provider tidak disertakan.", 15, ChatPane.WARN);
        pane.text(body, "Riwayat chat dan draf", 18, ChatPane.MINT);
        pane.text(body, "Impor menambah salinan sesi baru, tanpa menghapus riwayat lama atau mengirim ulang pesan.", 15, ChatPane.MUTED);
        pane.button(body, "Ekspor riwayat", true, enabled, () -> confirmExport(false));
        pane.button(body, "Impor salinan riwayat", false, enabled, () -> pick(IMPORT));
        pane.text(body, "Workspace, prompt, memory dan lampiran teks", 18, ChatPane.MINT);
        pane.text(body, "Backup Studio terpisah dari riwayat. Impor menambah salinan workspace dengan ID baru, tidak mengubah chat atau menerapkan konteks ke draf.", 15, ChatPane.MUTED);
        pane.button(body, "Ekspor Studio", true, enabled, () -> confirmExport(true));
        pane.button(body, "Impor salinan Studio", false, enabled, () -> pick(STUDIO_IMPORT));
        pane.install();
    }

    private void confirmExport(boolean studio) {
        new AlertDialog.Builder(this).setTitle(studio ? "Ekspor teks Studio?" : "Ekspor teks chat?")
                .setMessage(studio
                        ? "Semua workspace, prompt, memory manual dan lampiran teks akan ditulis dalam plaintext. Ini file terpisah dari backup chat. Jangan simpan di tempat publik."
                        : "Semua sesi dan draf akan ditulis ke dokumen pilihanmu dalam plaintext. Workspace Studio memakai backup terpisah. Jangan simpan di tempat publik.")
                .setNegativeButton("Batal", null)
                .setPositiveButton("Pilih lokasi privat", (d, n) -> pick(studio ? STUDIO_EXPORT : EXPORT)).show();
    }

    private void pick(int code) {
        if (transferring || picking) return;
        Intent intent = new Intent(exporting(code) ? Intent.ACTION_CREATE_DOCUMENT : Intent.ACTION_OPEN_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType(exporting(code) ? "application/x-ndjson" : "*/*");
        if (exporting(code)) intent.putExtra(Intent.EXTRA_TITLE, studio(code) ? "NeXa-studio-backup.jsonl" : "NeXa-chat-backup.jsonl");
        picking = true;
        render("Pilih dokumen melalui penyedia file Android.");
        try { startActivityForResult(intent, code); }
        catch (android.content.ActivityNotFoundException | SecurityException error) {
            picking = false;
            render("Pemilih dokumen belum tersedia. Tidak ada data yang diubah.");
        }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != EXPORT && request != IMPORT && request != STUDIO_EXPORT && request != STUDIO_IMPORT) return;
        picking = false;
        Uri uri = data == null ? null : data.getData();
        if (result != RESULT_OK || uri == null || !"content".equals(uri.getScheme())) {
            render("Operasi dibatalkan. Data tetap utuh.");
            return;
        }
        if (!exporting(request)) {
            render("");
            new AlertDialog.Builder(this).setTitle(studio(request) ? "Tambah salinan Studio?" : "Tambah salinan riwayat?")
                    .setMessage(studio(request)
                            ? "Hanya gunakan backup Studio tepercaya. Workspace, prompt/memory dan dokumen ditambah sebagai salinan baru. Chat dan draf tidak diubah. Mengimpor dua kali membuat dua salinan. Tidak ada file diunggah atau instruksi dijalankan."
                            : "Gunakan hanya backup chat tepercaya. Sesi ditambahkan dengan ID lokal baru. Impor dua kali membuat dua salinan. Tidak ada pesan dikirim ke server.")
                    .setNegativeButton("Batal", null)
                    .setPositiveButton("Impor salinan", (d, n) -> transfer(uri, request)).show();
        } else transfer(uri, request);
    }

    private void transfer(Uri uri, int request) {
        if (transferring || isFinishing() || isDestroyed()) return;
        transferring = true;
        lastOutcome = "";
        render(exporting(request) ? "Mengekspor salinan…" : "Memeriksa dan mengimpor…");
        ui.postDelayed(monitor, 350);
        // Use application context and operation-local helpers, independent of Activity lifetime.
        android.content.Context context = getApplicationContext();
        ChatActivity.DISK.execute(() -> {
            String notice;
            try {
                long count = 0;
                if (studio(request)) {
                    try (StudioStore store = new StudioStore(context)) {
                        store.initialize();
                        if (exporting(request)) {
                            try (OutputStream output = context.getContentResolver().openOutputStream(uri, "w")) {
                                if (output == null) throw new java.io.IOException("No document stream");
                                StudioBackup.exportArchive(store, output);
                            }
                        } else try (InputStream input = context.getContentResolver().openInputStream(uri)) {
                            if (input == null) throw new java.io.IOException("No document stream");
                            count = StudioBackup.importArchive(store, input);
                        }
                    }
                } else try (ChatArchive archive = new ChatArchive(context)) {
                    archive.initialize(context.getSharedPreferences("nexa_chat", MODE_PRIVATE).getString("snapshot", null));
                    if (exporting(request)) {
                        try (OutputStream output = context.getContentResolver().openOutputStream(uri, "w")) {
                            if (output == null) throw new java.io.IOException("No document stream");
                            ChatBackup.exportArchive(archive, output);
                        }
                    } else try (InputStream input = context.getContentResolver().openInputStream(uri)) {
                        if (input == null) throw new java.io.IOException("No document stream");
                        count = ChatBackup.importArchive(archive, input);
                    }
                }
                notice = exporting(request) ? "Ekspor selesai. Simpan file privat dan verifikasi dengan impor salinan."
                        : "Impor selesai: " + count + (studio(request) ? " salinan workspace ditambahkan. Chat tidak diubah." : " salinan sesi ditambahkan. Pesan tidak dikirim ulang.");
            } catch (Exception error) {
                notice = exporting(request) ? "Ekspor belum selesai. Dokumen mungkin parsial; data lokal tidak dihapus."
                        : "Impor tidak selesai. Data impor invalid dibatalkan; data lama tidak dihapus. Muat ulang untuk memeriksa keadaan.";
            }
            lastOutcome = notice;
            transferring = false;
        });
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        state.putBoolean("picking", picking);
        super.onSaveInstanceState(state);
    }
    @Override protected void onDestroy() {
        ui.removeCallbacksAndMessages(null);
        super.onDestroy();
    }
}
