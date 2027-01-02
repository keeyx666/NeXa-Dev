package com.nexa.dev;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.text.InputFilter;
import android.text.InputType;
import android.view.View;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Arrays;

/** Explicit SAF documents only. Chat and Studio are separate additive backup formats. */
public final class ChatBackupActivity extends Activity {
    private static final int EXPORT = 9101, IMPORT = 9102, STUDIO_EXPORT = 9103, STUDIO_IMPORT = 9104;
    private static final int ENCRYPTED = 4;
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
    private AlertDialog passwordDialog;

    private static boolean encrypted(int request) { return request > STUDIO_IMPORT; }
    private static boolean exporting(int request) { return ((request - EXPORT) & 1) == 0; }
    private static boolean studio(int request) { return ((request - EXPORT) & 2) != 0; }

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
        pane.title(BuildConfig.ASTRA_EMBEDDED ? "Arsip Astra · NeXa Dev" : "Arsip NeXa Dev", 24);
        LinearLayout nav = pane.row(pane.root);
        pane.button(nav, "Studio lokal", false, enabled, () -> startActivity(new Intent(this, StudioActivity.class)));
        pane.button(nav, "Kembali ke chat", false, enabled, this::finish);
        pane.feedback(notice);
        ScrollView scroll = new ScrollView(this);
        LinearLayout body = pane.column();
        scroll.addView(body);
        pane.root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        pane.text(body, "Backup privat · Chat dan Studio terpisah", 18, ChatPane.TEXT);
        pane.text(body, BuildConfig.ASTRA_EMBEDDED
                ? "Riwayat Astra terpisah dari gateway. Gunakan format terenkripsi. File ekspor di luar aplikasi tidak dilindungi kunci layar Astra."
                : "Gunakan format terenkripsi. Format lama berisi teks biasa. Kedua format tidak menyertakan token gateway atau secret provider yang disimpan aplikasi.", 15, ChatPane.WARN);
        section(body, false, enabled);
        section(body, true, enabled);
        pane.install();
    }

    private void section(LinearLayout body, boolean isStudio, boolean enabled) {
        String label = isStudio ? "Studio" : "riwayat";
        int export = isStudio ? STUDIO_EXPORT : EXPORT;
        int restore = isStudio ? STUDIO_IMPORT : IMPORT;
        pane.text(body, isStudio ? "Workspace, prompt, memori dan lampiran teks" : "Riwayat chat dan draf", 18, ChatPane.MINT);
        pane.button(body, "Ekspor " + label + " terenkripsi", true, enabled, () -> pick(export + ENCRYPTED));
        pane.button(body, "Impor " + label + " terenkripsi", false, enabled, () -> pick(restore + ENCRYPTED));
        pane.text(body, "Format lama · JSONL tanpa enkripsi", 14, ChatPane.WARN);
        pane.button(body, "Ekspor " + label, false, enabled, () -> confirmLegacyExport(export));
        pane.button(body, "Impor salinan " + label, false, enabled, () -> pick(restore));
    }

    private void confirmLegacyExport(int request) {
        new AlertDialog.Builder(this).setTitle(studio(request) ? "Ekspor teks Studio?" : "Ekspor teks chat?")
                .setMessage("Dokumen ini dapat dibaca tanpa kata sandi. Penyedia file bisa menyinkronkan isinya. Pilih lokasi privat atau batalkan dan gunakan ekspor terenkripsi.")
                .setNegativeButton("Batal", null)
                .setPositiveButton("Pilih lokasi privat", (d, n) -> pick(request)).show();
    }

    private void pick(int code) {
        if (transferring || picking) return;
        Intent intent = new Intent(exporting(code) ? Intent.ACTION_CREATE_DOCUMENT : Intent.ACTION_OPEN_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE)
                .setType(!exporting(code) ? "*/*" : encrypted(code) ? "application/octet-stream" : "application/x-ndjson");
        if (exporting(code)) {
            String name = studio(code) ? "NeXa-studio-backup" : "NeXa-chat-backup";
            intent.putExtra(Intent.EXTRA_TITLE, name + (encrypted(code) ? ".nexabackup" : ".jsonl"));
        }
        picking = true;
        render("Pilih dokumen lewat pemilih file Android.");
        try { startActivityForResult(intent, code); }
        catch (android.content.ActivityNotFoundException | SecurityException error) {
            picking = false;
            render("Pemilih dokumen belum tersedia.");
        }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request < EXPORT || request > STUDIO_IMPORT + ENCRYPTED) return;
        picking = false;
        Uri uri = data == null ? null : data.getData();
        if (result != RESULT_OK || uri == null || !"content".equals(uri.getScheme())) {
            render("Operasi dibatalkan.");
            return;
        }
        render("");
        if (encrypted(request)) promptPassword(uri, request);
        else if (exporting(request)) transfer(uri, request, null);
        else new AlertDialog.Builder(this).setTitle(studio(request) ? "Tambah salinan Studio?" : "Tambah salinan riwayat?")
                .setMessage("Impor file JSONL lama hanya dari sumber tepercaya. Data masuk sebagai salinan baru; tidak ada isinya yang dikirim atau dijalankan.")
                .setNegativeButton("Batal", null)
                .setPositiveButton("Impor salinan", (d, n) -> transfer(uri, request, null)).show();
    }

    private EditText passwordField(LinearLayout form, String hint) {
        EditText field = new EditText(this);
        field.setSingleLine(true);
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        field.setImeOptions(EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING | EditorInfo.IME_FLAG_NO_EXTRACT_UI);
        field.setSaveEnabled(false);
        field.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        field.setFilters(new InputFilter[]{new InputFilter.LengthFilter(257)});
        field.setHint(hint);
        form.addView(field);
        return field;
    }

    private static char[] copyPassword(EditText field) {
        Editable text = field.getText();
        char[] copy = new char[text.length()];
        text.getChars(0, text.length(), copy, 0);
        return copy;
    }

    private void promptPassword(Uri uri, int request) {
        boolean export = exporting(request);
        LinearLayout form = pane.column();
        form.setPadding(pane.dp(20), pane.dp(6), pane.dp(20), pane.dp(6));
        EditText first = passwordField(form, "Kata sandi backup");
        EditText repeat = export ? passwordField(form, "Ulangi kata sandi") : null;
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle(export ? "Lindungi backup" : "Impor backup terenkripsi")
                .setMessage(export ? "Gunakan kata sandi unik 12–256 karakter dan simpan terpisah. Pembatalan bisa menyisakan file kosong."
                        : "Masukkan kata sandi file. Impor hanya menambah salinan; tidak mengirim pesan atau menjalankan isi file.")
                .setView(form).setNegativeButton("Batal", null)
                .setPositiveButton(export ? "Enkripsi dan ekspor" : "Verifikasi dan impor", null).create();
        passwordDialog = dialog;
        if (dialog.getWindow() != null) dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        dialog.setOnDismissListener(d -> {
            first.getText().clear();
            if (repeat != null) repeat.getText().clear();
            passwordDialog = null;
        });
        dialog.setOnShowListener(d -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            char[] secret = copyPassword(first);
            char[] check = repeat == null ? null : copyPassword(repeat);
            boolean nonblank = false;
            for (char c : secret) nonblank |= !Character.isWhitespace(c) && !Character.isSpaceChar(c);
            boolean valid = nonblank && EncryptedArchive.validPassword(secret);
            boolean matches = check == null || Arrays.equals(secret, check);
            EncryptedArchive.clear(check);
            if (!valid || !matches) {
                EncryptedArchive.clear(secret);
                if (!valid) first.setError("Masukkan 12–256 karakter, bukan hanya spasi.");
                else if (repeat != null) repeat.setError("Kata sandi tidak sama.");
                return;
            }
            dialog.dismiss();
            transfer(uri, request, secret);
        }));
        dialog.show();
    }

    private void transfer(Uri uri, int request, char[] password) {
        if (transferring || isFinishing() || isDestroyed()) {
            EncryptedArchive.clear(password);
            return;
        }
        transferring = true;
        lastOutcome = "";
        render(exporting(request) ? "Mengekspor salinan…" : "Memeriksa dan mengimpor…");
        ui.postDelayed(monitor, 350);
        Context context = getApplicationContext();
        ChatActivity.DISK.execute(() -> {
            try {
                long count = runTransfer(context, uri, request, password);
                lastOutcome = exporting(request) ? "Ekspor selesai. Simpan file secara privat."
                        : "Impor selesai: " + count + (studio(request) ? " salinan workspace ditambahkan." : " salinan sesi ditambahkan.");
            } catch (Exception error) {
                lastOutcome = exporting(request) ? "Ekspor tidak selesai. Dokumen mungkin kosong atau parsial."
                        : "Impor tidak dapat dikonfirmasi. Periksa format, kata sandi, dan daftar salinan sebelum mencoba lagi.";
            } finally {
                EncryptedArchive.clear(password);
                transferring = false;
            }
        });
    }

    private static long runTransfer(Context context, Uri uri, int request, char[] password) throws Exception {
        if (encrypted(request) != (password != null)) throw new IllegalArgumentException("Archive mode mismatch");
        if (studio(request)) {
            try (StudioStore store = new StudioStore(context)) {
                if (!exporting(request)) {
                    try (InputStream input = context.getContentResolver().openInputStream(uri)) {
                        return BackupDocument.restoreStudio(store, input, password);
                    }
                }
                store.initialize();
                try (OutputStream output = context.getContentResolver().openOutputStream(uri, "wt")) {
                    BackupDocument.exportTo(output, password, stream -> StudioBackup.exportArchive(store, stream));
                }
            }
        } else try (ChatArchive archive = new ChatArchive(context)) {
            if (!exporting(request)) {
                try (InputStream input = context.getContentResolver().openInputStream(uri)) {
                    return BackupDocument.restoreChat(archive, input, password);
                }
            }
            archive.initializeFromPreferences(context.getSharedPreferences("nexa_chat", MODE_PRIVATE));
            try (OutputStream output = context.getContentResolver().openOutputStream(uri, "wt")) {
                BackupDocument.exportTo(output, password, stream -> ChatBackup.exportArchive(archive, stream));
            }
        }
        return 0;
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        state.putBoolean("picking", picking);
        super.onSaveInstanceState(state);
    }
    @Override protected void onStop() {
        if (passwordDialog != null) passwordDialog.dismiss();
        super.onStop();
    }
    @Override protected void onDestroy() {
        ui.removeCallbacksAndMessages(null);
        super.onDestroy();
    }
}
