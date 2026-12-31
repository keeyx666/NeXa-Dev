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

/** User-selected documents only. No broad storage permission or external intents. */
public final class ChatBackupActivity extends Activity {
    private static final int EXPORT = 9101, IMPORT = 9102;
    // Process-only coordinator: rotation cannot schedule a second import or lose its result.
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
    private ChatArchive archive;
    private ChatPane pane;
    private boolean picking;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        picking = state != null && state.getBoolean("picking", false);
        archive = new ChatArchive(this);
        render(transferring ? "Operasi arsip masih berjalan…" : lastOutcome);
        if (transferring) ui.postDelayed(monitor, 350);
    }

    private void render(String notice) {
        if (isFinishing() || isDestroyed()) return;
        pane = new ChatPane(this);
        pane.title("Arsip NeXa Dev", 24);
        ScrollView scroll = new ScrollView(this);
        LinearLayout body = pane.column();
        scroll.addView(body);
        pane.root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        pane.text(body, "Ekspor dan pulihkan riwayat lokal", 18, ChatPane.TEXT);
        pane.text(body, "File berisi chat dan draf dalam teks biasa, bukan backup terenkripsi. Pilih penyimpanan privat. Penyedia file/cloud dapat menyinkronkan isinya.", 15, ChatPane.WARN);
        pane.text(body, "Token gateway dan secret provider tidak disertakan. Impor menambah salinan sesi baru, tanpa menghapus riwayat lama atau mengirim ulang pesan.", 15, ChatPane.MUTED);
        pane.button(body, "Ekspor riwayat", true, !transferring && !picking, this::confirmExport);
        pane.button(body, "Impor salinan riwayat", false, !transferring && !picking, () -> pick(IMPORT));
        pane.button(body, "Studio lokal", false, !transferring && !picking,
                () -> startActivity(new Intent(this, StudioActivity.class)));
        pane.button(body, "Kembali ke chat", false, !transferring && !picking, this::finish);
        pane.feedback(notice);
        pane.install();
    }

    private void confirmExport() {
        new AlertDialog.Builder(this).setTitle("Ekspor teks chat?")
                .setMessage("Semua sesi dan draf akan ditulis ke dokumen pilihanmu dalam plaintext. Jangan simpan di tempat publik.")
                .setNegativeButton("Batal", null).setPositiveButton("Pilih lokasi privat", (d, n) -> pick(EXPORT)).show();
    }

    private void pick(int code) {
        if (transferring || picking) return;
        Intent intent = new Intent(code == EXPORT ? Intent.ACTION_CREATE_DOCUMENT : Intent.ACTION_OPEN_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType(code == EXPORT ? "application/x-ndjson" : "*/*");
        if (code == EXPORT) intent.putExtra(Intent.EXTRA_TITLE, "NeXa-chat-backup.jsonl");
        picking = true;
        render("Pilih dokumen melalui penyedia file Android.");
        try { startActivityForResult(intent, code); }
        catch (android.content.ActivityNotFoundException | SecurityException error) {
            picking = false;
            render("Pemilih dokumen belum tersedia. Tidak ada riwayat yang diubah.");
        }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != EXPORT && request != IMPORT) return;
        picking = false;
        Uri uri = data == null ? null : data.getData();
        if (result != RESULT_OK || uri == null || !"content".equals(uri.getScheme())) {
            render("Operasi dibatalkan. Riwayat tetap utuh.");
            return;
        }
        if (request == IMPORT) {
            render("");
            new AlertDialog.Builder(this).setTitle("Tambah salinan riwayat?")
                    .setMessage("Gunakan hanya backup tepercaya. Sesi di file ditambahkan dengan ID lokal baru. Impor file yang sama dua kali membuat dua salinan. Tidak ada pesan yang dikirim ke server.")
                    .setNegativeButton("Batal", null)
                    .setPositiveButton("Impor salinan", (d, n) -> transfer(uri, false)).show();
        } else transfer(uri, true);
    }

    private void transfer(Uri uri, boolean exporting) {
        if (transferring || isFinishing() || isDestroyed()) return;
        transferring = true;
        lastOutcome = "";
        render(exporting ? "Mengekspor riwayat…" : "Memeriksa dan mengimpor…");
        ui.postDelayed(monitor, 350);
        ChatActivity.DISK.execute(() -> {
            String notice;
            try {
                archive.initialize(getSharedPreferences("nexa_chat", MODE_PRIVATE).getString("snapshot", null));
                if (exporting) {
                    try (OutputStream output = getContentResolver().openOutputStream(uri, "w")) {
                        if (output == null) throw new java.io.IOException("No document stream");
                        ChatBackup.exportArchive(archive, output);
                    }
                    notice = "Ekspor selesai. Simpan file secara privat dan verifikasi dengan impor salinan.";
                } else {
                    long count;
                    try (InputStream input = getContentResolver().openInputStream(uri)) {
                        if (input == null) throw new java.io.IOException("No document stream");
                        count = ChatBackup.importArchive(archive, input);
                    }
                    notice = "Impor selesai: " + count + " salinan sesi ditambahkan. Pesan tidak dikirim ulang.";
                }
            } catch (Exception error) {
                notice = exporting ? "Ekspor belum selesai. Dokumen mungkin parsial; riwayat lokal tidak dihapus."
                        : "Impor tidak selesai. Data impor invalid dibatalkan; riwayat lama tidak dihapus. Muat ulang untuk memeriksa keadaan.";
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
        ChatActivity.DISK.execute(archive::close);
        super.onDestroy();
    }
}
