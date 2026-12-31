package com.nexa.dev;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.ContextWrapper;
import android.database.Cursor;
import net.zetetic.database.sqlcipher.SQLiteDatabase;
import android.os.Bundle;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;

/** Disposable fixture DE storage only; normal UI data and production are untouched. */
public final class StudioBackupInstrumentation extends Instrumentation {
    private interface Checked { void run() throws Exception; }
    private static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }
    private static void reject(Checked action) throws Exception {
        boolean failed = false;
        try { action.run(); } catch (Exception expected) { failed = true; }
        check(failed, "Invalid operation accepted");
    }
    private static byte[] utf8(String value) { return value.getBytes(StandardCharsets.UTF_8); }
    private static long count(SQLiteDatabase db, String table) {
        try (Cursor rows = db.rawQuery("SELECT COUNT(*) FROM " + table, (String[]) null)) {
            check(rows.moveToFirst(), "Missing count"); return rows.getLong(0);
        }
    }
    private static void intact(StudioStore store, long workspaces, long documents, String selected) {
        SQLiteDatabase db = store.getReadableDatabase();
        check(count(db, "workspaces") == workspaces, "Restore changed workspace count unexpectedly");
        check(count(db, "documents") == documents, "Restore changed document count unexpectedly");
        check(store.current().id.equals(selected), "Invalid restore changed selection");
        try (Cursor rows = db.rawQuery("SELECT name FROM sqlite_master WHERE name IN ('studio_import_workspaces','studio_import_documents')", (String[]) null)) {
            check(!rows.moveToFirst(), "Restore left staging schema");
        }
    }
    private static void invalid(StudioStore store, byte[] data, String selected) throws Exception {
        reject(() -> StudioBackup.importArchive(store, new ByteArrayInputStream(data)));
        intact(store, 50, 48, selected);
    }
    @Override public void onCreate(Bundle args) { super.onCreate(args); start(); }

    private void exercise() throws Exception {
        Context storage = getTargetContext().createDeviceProtectedStorageContext();
        Context context = new ContextWrapper(storage) {
            @Override public Context getApplicationContext() { return this; }
        };
        check(context.getPackageName().equals("com.nexa.dev.fixture"), "Fixture package required");
        check(context.getDatabasePath("nexa_studio.db").getPath().startsWith("/data/user_de/"), "Separate fixture storage required");
        context.deleteDatabase("nexa_studio.db");
        context.deleteDatabase("nexa_chat.db");
        String selected;
        byte[] backup;
        try (StudioStore store = new StudioStore(context); ChatArchive chat = new ChatArchive(context)) {
            store.initialize(); chat.initialize(null);
            chat.draft(chat.current().id, "chat draft must remain unchanged");
            String chatId = chat.current().id;
            String first = store.current().id;
            store.save(first, "first prompt", "first memory");
            for (int i = 0; i < 23; i++) store.addDocument(first, "first document " + i,
                    new ByteArrayInputStream(utf8("first reference " + i)));
            for (int i = 0; i < 24; i++) {
                store.create("workspace " + i);
                store.save(store.current().id, "prompt " + i, "memory " + i);
            }
            String oldSelected = store.current().id;
            String reference = "selected reference \ud83d\udd25\nUTF-8";
            store.addDocument(oldSelected, "selected document", new ByteArrayInputStream(utf8(reference)));
            long oldDoc = store.documents(oldSelected, 0).get(0).id;
            ByteArrayOutputStream output = new ByteArrayOutputStream();
            StudioBackup.exportArchive(store, output);
            backup = output.toByteArray();
            intact(store, 25, 24, oldSelected);
            check(StudioBackup.importArchive(store, new ByteArrayInputStream(backup)) == 25, "Wrong imported count");
            selected = store.current().id;
            check(!selected.equals(oldSelected), "Restore reused workspace ID");
            intact(store, 50, 48, selected);
            check(store.current().title.equals("workspace 23") && store.current().prompt.equals("prompt 23")
                    && store.current().memory.equals("memory 23"), "Selected notes not preserved");
            List<StudioStore.Document> docs = store.documents(selected, 0);
            check(docs.size() == 1 && docs.get(0).id > oldDoc, "Document ID not remapped");
            check(store.context(selected, docs.get(0).id).contains(reference), "Document Unicode changed");
            try (Cursor originals = store.getReadableDatabase().rawQuery("SELECT title,prompt,memory FROM workspaces WHERE seq<=25 ORDER BY seq", (String[]) null);
                 Cursor copies = store.getReadableDatabase().rawQuery("SELECT title,prompt,memory FROM workspaces WHERE seq>25 ORDER BY seq", (String[]) null)) {
                for (int i = 0; i < 25; i++) {
                    check(originals.moveToNext() && copies.moveToNext(), "Workspace order lost");
                    for (int col = 0; col < 3; col++) check(originals.getString(col).equals(copies.getString(col)), "Copied workspace mismatch");
                }
            }
            String raw = new String(backup, StandardCharsets.UTF_8);
            invalid(store, Arrays.copyOf(backup, backup.length - 2), selected);
            invalid(store, utf8(raw.replace("\"workspaces\":25", "\"workspaces\":26")), selected);
            invalid(store, utf8(raw.replace("\"documents\":24", "\"documents\":25")), selected);
            invalid(store, utf8(raw + "{}\n"), selected);
            invalid(store, utf8(raw.replace("\"version\":1", "\"version\":\"1\"")), selected);
            invalid(store, utf8(raw.replace("\"version\":1", "\"version\":1.0")), selected);
            invalid(store, utf8(raw.replace("\"version\":1", "\"version\":1,\"version\":1")), selected);
            invalid(store, utf8(raw.replace("\"format\":\"nexa-studio-archive\"", "\"format\":\"nexa-chat-archive\"")), selected);
            invalid(store, utf8(raw.replace("\"selected\":\"" + oldSelected + "\"", "\"selected\":\"missing\"")), selected);
            invalid(store, utf8(raw.replace("\"prompt\":\"prompt 23\"", "\"prompt\":\"\\ud800\"")), selected);
            invalid(store, utf8(raw.replace("\"name\":\"selected document\"", "\"name\":\"bad\\u0000name\"")), selected);
            invalid(store, utf8(raw.replace("\"units\":" + reference.length(), "\"units\":0")), selected);
            char[] oversized = new char[StudioStore.NOTE_LIMIT + 1]; Arrays.fill(oversized, 'x');
            invalid(store, utf8(raw.replace("\"prompt\":\"prompt 23\"", "\"prompt\":\"" + new String(oversized) + "\"")), selected);
            String[] lines = raw.split("\n");
            String documentLine = null;
            for (String line : lines) if (line.contains("\"type\":\"document\"")) { documentLine = line; break; }
            check(documentLine != null, "Document fixture missing");
            invalid(store, utf8(raw.replace(documentLine + "\n", documentLine + "\n" + documentLine + "\n")), selected);
            invalid(store, utf8(raw.replace(lines[1] + "\n", lines[1] + "\n" + lines[1] + "\n")), selected);
            invalid(store, utf8(lines[0] + "\n" + documentLine + "\n"), selected);
            invalid(store, new byte[]{(byte) 0xc3, 0x28, 0x0a}, selected);
            char[] huge = new char[600002]; Arrays.fill(huge, 'x'); huge[huge.length - 1] = '\n';
            invalid(store, utf8(new String(huge)), selected);
            final byte[] input = backup;
            reject(() -> StudioBackup.importArchive(store, new InputStream() {
                int position;
                @Override public int read() throws IOException {
                    if (position >= input.length - 40) throw new IOException("fixture input interrupted");
                    return input[position++] & 255;
                }
            }));
            intact(store, 50, 48, selected);
            reject(() -> StudioBackup.exportArchive(store, new OutputStream() {
                @Override public void write(int value) throws IOException { throw new IOException("fixture output interrupted"); }
            }));
            intact(store, 50, 48, selected);
            ByteArrayOutputStream chatOutput = new ByteArrayOutputStream();
            ChatBackup.exportArchive(chat, chatOutput);
            invalid(store, chatOutput.toByteArray(), selected);
            reject(() -> ChatBackup.importArchive(chat, new ByteArrayInputStream(input)));
            check(chat.current().id.equals(chatId) && chat.current().draft.equals("chat draft must remain unchanged")
                    && count(chat.getReadableDatabase(), "messages") == 0, "Studio restore mutated/submitted chat");
            check(StudioBackup.importArchive(store, new ByteArrayInputStream(backup)) == 25, "Import after rollback failed");
            selected = store.current().id;
            intact(store, 75, 72, selected);
        }
        try (StudioStore store = new StudioStore(context); ChatArchive chat = new ChatArchive(context)) {
            store.initialize(); chat.initialize(null);
            intact(store, 75, 72, selected);
            check(store.current().prompt.equals("prompt 23") && store.documents(selected, 0).size() == 1, "Cold reopen lost Studio");
            check(chat.current().draft.equals("chat draft must remain unchanged"), "Cold reopen changed chat");
        }
    }
    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            exercise();
            result.putString("studio_backup_fixture", "PASS roundtrip rollback isolation utf8 limits interrupted additive cold-reopen");
            finish(Activity.RESULT_OK, result);
        } catch (Throwable error) {
            result.putString("studio_backup_fixture", "FAIL " + error.getClass().getSimpleName() + ": " + error.getMessage());
            finish(Activity.RESULT_CANCELED, result);
        }
    }
}

