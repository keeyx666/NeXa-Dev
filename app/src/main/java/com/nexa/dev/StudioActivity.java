package com.nexa.dev;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputFilter;
import android.text.InputType;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import java.io.InputStream;
import java.util.List;
import java.util.function.Consumer;

/** Local preparation only. Applying context changes a draft, never submits a request. */
public final class StudioActivity extends Activity {
    private static final int PICK_TEXT = 9301;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private StudioStore.Workspace current;
    private List<StudioStore.Document> documents;
    private ChatPane pane;
    private EditText prompt, memory;
    private String draftPrompt = "", draftMemory = "", restoredId = "", pendingWorkspace = "";
    private long before;
    private boolean busy, picking;
    private interface Task<T> { T run(StudioStore store) throws Exception; }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (state != null) {
            draftPrompt = state.getString("prompt", ""); draftMemory = state.getString("memory", "");
            restoredId = state.getString("workspace", ""); pendingWorkspace = state.getString("picking_workspace", "");
            picking = state.getBoolean("picking", false);
        }
        load(true);
    }
    private void capture() {
        if (prompt != null) draftPrompt = prompt.getText().toString();
        if (memory != null) draftMemory = memory.getText().toString();
    }
    private <T> void work(String message, Task<T> task, Consumer<T> done) {
        capture(); busy = true; render(message);
        ChatActivity.DISK.execute(() -> {
            try (StudioStore store = new StudioStore(getApplicationContext())) {
                store.initialize();
                T result = task.run(store);
                ui.post(() -> {
                    if (isDestroyed() || isFinishing()) return;
                    busy = false; done.accept(result);
                });
            } catch (Exception error) {
                ui.post(() -> {
                    if (isDestroyed() || isFinishing()) return;
                    busy = false;
                    render("Operasi belum selesai. Periksa ukuran/format UTF-8, ruang penyimpanan, dan draf. Tidak ada pesan dikirim.");
                });
            }
        });
    }
    private static final class Loaded {
        final StudioStore.Workspace workspace;
        final List<StudioStore.Document> documents;
        Loaded(StudioStore store, long before) {
            workspace = store.current(); documents = store.documents(workspace.id, before);
        }
    }
    private void load(boolean restoreEditor) {
        work("Membuka Studio lokal…", store -> new Loaded(store, before), loaded -> {
            boolean preserve = restoreEditor && loaded.workspace.id.equals(restoredId);
            current = loaded.workspace; documents = loaded.documents;
            if (!preserve) { draftPrompt = current.prompt; draftMemory = current.memory; }
            prompt = null; memory = null; restoredId = "";
            render("");
        });
    }
    private EditText editor(LinearLayout parent, String hint, String value) {
        EditText field = new EditText(this);
        field.setHint(hint); field.setText(value); field.setTextColor(ChatPane.TEXT);
        field.setHintTextColor(ChatPane.MUTED); field.setMinLines(2); field.setMaxLines(4);
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        field.setFilters(new InputFilter[]{new InputFilter.LengthFilter(StudioStore.NOTE_LIMIT)});
        field.setSaveEnabled(false); field.setEnabled(!busy && !picking);
        parent.addView(field, new LinearLayout.LayoutParams(-1, -2));
        return field;
    }
    private void render(String notice) {
        pane = new ChatPane(this); pane.title("Studio lokal", 24);
        LinearLayout nav = pane.row(pane.root);
        pane.button(nav, "Kembali ke Arsip", false, !busy && !picking, this::finish);
        pane.button(nav, "Pilih workspace", false, !busy && !picking && current != null, () -> choose(0));
        pane.button(nav, "Workspace baru", false, !busy && !picking && current != null, this::create);
        pane.feedback(notice);
        ScrollView scroll = new ScrollView(this); LinearLayout body = pane.column(); scroll.addView(body);
        pane.root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        pane.text(body, "Prompt, memory dan dokumen disimpan privat di perangkat. Tidak ada pengambilan memory otomatis, upload file, atau instruksi sistem yang melewati kebijakan server.", 14, ChatPane.MUTED);
        if (current == null) {
            if (!busy) pane.button(body, "Muat ulang Studio", true, true, () -> load(true));
            pane.install(); return;
        }
        pane.text(body, "Workspace · " + current.title, 20, ChatPane.MINT);
        pane.text(body, "Prompt pilihanmu", 16, ChatPane.TEXT);
        prompt = editor(body, "Instruksi yang bisa ditambahkan ke draf", draftPrompt);
        pane.text(body, "Memory manual", 16, ChatPane.TEXT);
        memory = editor(body, "Catatan pribadi; tidak diekstrak AI secara otomatis", draftMemory);
        pane.button(body, "Simpan prompt dan memory", true, !busy && !picking, this::save);
        pane.button(body, "Tambahkan konteks ke draf", false, !busy && !picking, () -> confirmAppend(0));
        pane.text(body, "Lampiran teks UTF-8", 18, ChatPane.TEXT);
        pane.text(body, "Maks. 96.000 byte / 24.000 karakter UTF-16 per dokumen. PDF, gambar, audio dan file biner belum didukung. File tidak dieksekusi.", 14, ChatPane.MUTED);
        pane.button(body, "Impor lampiran teks", false, !busy && !picking, this::pick);
        int count = documents == null ? 0 : Math.min(StudioStore.PAGE, documents.size());
        for (int i = 0; i < count; i++) {
            StudioStore.Document document = documents.get(i);
            pane.button(body, document.name + " · " + document.units, false, !busy && !picking, () -> confirmAppend(document.id));
        }
        if (documents != null && documents.size() > count) pane.button(body, "Lampiran lebih lama", false, !busy && !picking, () -> {
            capture(); before = documents.get(StudioStore.PAGE - 1).id; restoredId = current.id; load(true);
        });
        if (before != 0) pane.button(body, "Lampiran terbaru", false, !busy && !picking, () -> {
            capture(); before = 0; restoredId = current.id; load(true);
        });
        pane.text(body, "Backup riwayat chat tidak menyertakan database Studio. Konteks yang sudah ditambahkan ke draf ikut backup chat. Jangan simpan secret di prompt, memory atau dokumen.", 14, ChatPane.WARN);
        pane.install();
    }
    private void save() {
        capture(); String id = current.id, p = draftPrompt, m = draftMemory;
        work("Menyimpan konteks lokal…", store -> { store.save(id, p, m); return store.current(); }, workspace -> {
            current = workspace; render("Prompt dan memory tersimpan lokal. Belum dimasukkan ke chat.");
        });
    }
    private void choose(long cursor) {
        work("Membuka workspace…", store -> store.workspaces(cursor), rows -> {
            render("");
            int count = Math.min(StudioStore.PAGE, rows.size());
            String[] titles = new String[count + (rows.size() > count ? 1 : 0) + (cursor != 0 ? 1 : 0)];
            for (int i = 0; i < count; i++) titles[i] = rows.get(i).title;
            if (rows.size() > count) titles[count] = "Workspace lebih lama";
            if (cursor != 0) titles[titles.length - 1] = "Workspace terbaru";
            new AlertDialog.Builder(this).setTitle("Pilih workspace · simpan edit dahulu")
                    .setItems(titles, (dialog, index) -> {
                        if (index < count) work("Mengganti workspace…", store -> { store.select(rows.get(index).id); return true; }, ignored -> {
                            before = 0; prompt = null; memory = null; load(false);
                        });
                        else if (rows.size() > count && index == count) choose(rows.get(count - 1).order);
                        else choose(0);
                    }).setNegativeButton("Batal", null).show();
        });
    }
    private void create() {
        EditText title = new EditText(this); title.setHint("Nama workspace");
        title.setFilters(new InputFilter[]{new InputFilter.LengthFilter(80)});
        new AlertDialog.Builder(this).setTitle("Workspace baru · simpan edit dahulu").setView(title)
                .setNegativeButton("Batal", null).setPositiveButton("Buat", (dialog, which) -> {
                    String name = title.getText().toString();
                    work("Membuat workspace…", store -> { store.create(name); return true; }, ignored -> {
                        before = 0; prompt = null; memory = null; load(false);
                    });
                }).show();
    }
    private void pick() {
        if (busy || picking) return;
        capture(); pendingWorkspace = current.id; picking = true; render("Pilih teks UTF-8. Tidak ada file yang diunggah.");
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("text/*");
        try { startActivityForResult(intent, PICK_TEXT); }
        catch (android.content.ActivityNotFoundException | SecurityException error) {
            picking = false; pendingWorkspace = ""; render("Pemilih dokumen tidak tersedia.");
        }
    }
    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != PICK_TEXT) return;
        picking = false;
        Uri uri = data == null ? null : data.getData();
        if (result != RESULT_OK || uri == null || !"content".equals(uri.getScheme()) || pendingWorkspace.isEmpty()) {
            pendingWorkspace = "";
            render("Impor lampiran dibatalkan."); return;
        }
        String workspace = pendingWorkspace; pendingWorkspace = "";
        // The picker rendered disabled controls. Re-enable them before the consent
        // dialog so cancel/back/outside-tap cannot leave Studio permanently locked.
        render("Lampiran belum disalin. Konfirmasikan impor atau batalkan.");
        new AlertDialog.Builder(this).setTitle("Salin lampiran ke penyimpanan privat?")
                .setMessage("Isi teks akan disimpan lokal di workspace. Tidak diunggah. Format/ukuran tidak valid ditolak tanpa menambah dokumen.")
                .setNegativeButton("Batal", (d, n) -> render("Impor lampiran dibatalkan."))
                .setOnCancelListener(d -> render("Impor lampiran dibatalkan."))
                .setPositiveButton("Impor teks", (d, n) -> work("Membaca lampiran teks…", store -> {
                    try (InputStream input = getContentResolver().openInputStream(uri)) {
                        if (input == null) throw new java.io.IOException("No document");
                        store.addDocument(workspace, "Teks " + System.currentTimeMillis(), input);
                    }
                    return true;
                }, ignored -> { before = 0; restoredId = current == null ? "" : current.id; load(true); })).show();
    }
    private void confirmAppend(long document) {
        capture(); String id = current.id;
        new AlertDialog.Builder(this).setTitle("Tambahkan ke draf chat?")
                .setMessage("Hanya prompt/memory yang SUDAH DISIMPAN" + (document == 0 ? "" : " dan lampiran pilihan") +
                        (BuildConfig.ASTRA_EMBEDDED
                                ? " akan disalin ke draf Astra di perangkat. Tinjau lalu pilih Kirim untuk memprosesnya secara lokal."
                                : " akan disalin ke draf sesi aktif. Tidak dikirim sekarang. Tinjau draf; bila nanti Kirim ke gateway ditekan, teks ini ikut terkirim sebagai pesan pengguna, bukan instruksi sistem."))
                .setNegativeButton("Batal", null).setPositiveButton("Tambahkan ke draf", (d, n) -> work("Menambahkan konteks…", store -> {
                    try (ChatArchive archive = new ChatArchive(getApplicationContext())) {
                        archive.initializeFromPreferences(getSharedPreferences("nexa_chat", MODE_PRIVATE));
                        store.appendToDraft(archive, id, document);
                    }
                    return true;
                }, ignored -> render("Konteks ditambahkan ke draf. Kembali ke chat untuk meninjau; belum ada pesan dikirim."))).show();
    }
    @Override protected void onSaveInstanceState(Bundle state) {
        capture(); state.putString("prompt", draftPrompt); state.putString("memory", draftMemory);
        state.putString("workspace", current == null ? restoredId : current.id);
        state.putString("picking_workspace", pendingWorkspace); state.putBoolean("picking", picking);
        super.onSaveInstanceState(state);
    }
    @Override protected void onDestroy() { ui.removeCallbacksAndMessages(null); super.onDestroy(); }
}

