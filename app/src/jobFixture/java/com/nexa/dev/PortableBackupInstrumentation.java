package com.nexa.dev;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.ContextWrapper;
import android.os.Bundle;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.UUID;
import org.json.JSONException;

/** Regression for the same encrypted document adapter called by the archive screen. */
public final class PortableBackupInstrumentation extends Instrumentation {
    private static final String DRAFT = "portable backup active draft";
    private interface Import { long read() throws IOException, JSONException; }

    @Override public void onCreate(Bundle arguments) { super.onCreate(arguments); start(); }

    private static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }

    private static void rejects(Import operation) throws Exception {
        try { operation.read(); }
        catch (IOException | JSONException expected) { return; }
        throw new AssertionError("Invalid document accepted");
    }

    private static byte[] encode(char[] password, BackupDocument.Encoder encoder) throws Exception {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        BackupDocument.exportTo(bytes, password, encoder);
        return bytes.toByteArray();
    }

    private static ByteArrayInputStream read(byte[] bytes) { return new ByteArrayInputStream(bytes); }

    private void exercise() throws Exception {
        Context fixture = getTargetContext();
        check("com.nexa.dev.fixture".equals(fixture.getPackageName()), "Fixture only");
        File folder = new File(fixture.getCacheDir(), "portable-" + UUID.randomUUID());
        check(folder.mkdir(), "Fixture directory not created");
        Context context = new ContextWrapper(fixture) {
            @Override public Context getApplicationContext() { return this; }
            @Override public File getDatabasePath(String name) { return new File(folder, name); }
        };
        char[] password = "portable-fixture-only".toCharArray();
        char[] wrong = "incorrect-fixture-only".toCharArray();
        try {
            try (ChatArchive chat = new ChatArchive(context); StudioStore studio = new StudioStore(context)) {
                chat.initialize(null);
                String original = chat.current().id;
                char[] chars = new char[52000];
                Arrays.fill(chars, 'z');
                String message = new String(chars);
                for (int i = 0; i < 3; i++) chat.begin(chat.current(), message, false, "");
                chat.draft(original, DRAFT);
                byte[] archive = encode(password, out -> ChatBackup.exportArchive(chat, out));
                check(archive.length > 2 * 65536, "Expected several encrypted segments");
                check(!new String(archive, StandardCharsets.ISO_8859_1).contains(DRAFT), "Plaintext draft found in output");
                byte[] tampered = archive.clone();
                tampered[tampered.length - 1] ^= 1;
                byte[] truncated = Arrays.copyOf(archive, archive.length - 1);
                byte[] trailing = Arrays.copyOf(archive, archive.length + 1);
                rejects(() -> BackupDocument.restoreChat(chat, read(archive), wrong));
                rejects(() -> BackupDocument.restoreChat(chat, read(tampered), password));
                rejects(() -> BackupDocument.restoreChat(chat, read(truncated), password));
                rejects(() -> BackupDocument.restoreChat(chat, read(trailing), password));
                ByteArrayOutputStream unfinished = new ByteArrayOutputStream();
                try {
                    BackupDocument.exportTo(unfinished, password, out -> {
                        ChatBackup.exportArchive(chat, out);
                        throw new IOException("Fixture export interrupted");
                    });
                    throw new AssertionError("Interrupted export reported success");
                } catch (IOException expected) {
                    rejects(() -> BackupDocument.restoreChat(chat, read(unfinished.toByteArray()), password));
                }
                check(chat.sessions(0).size() == 1 && original.equals(chat.current().id), "Failed restore changed chat selection or count");
                check(DRAFT.equals(chat.current().draft) && chat.page(original, 0, false).items.length() == 3, "Original chat changed");
                rejects(() -> BackupDocument.restoreStudio(studio, read(archive), password));
                check(studio.workspaces(0).isEmpty(), "Rejected Studio restore initialized a workspace");
                check(BackupDocument.restoreChat(chat, read(archive), password) == 1, "Chat roundtrip failed");
                check(chat.sessions(0).size() == 2 && !original.equals(chat.current().id), "Chat restore not additive");
                studio.initialize();
                String workspace = studio.current().id;
                studio.save(workspace, "fixture prompt", "fixture memory");
                studio.addDocument(workspace, "example.txt", read("portable note".getBytes(StandardCharsets.UTF_8)));
                byte[] studioArchive = encode(password, out -> StudioBackup.exportArchive(studio, out));
                byte[] studioTrailing = Arrays.copyOf(studioArchive, studioArchive.length + 1);
                rejects(() -> BackupDocument.restoreStudio(studio, read(studioTrailing), password));
                check(studio.workspaces(0).size() == 1 && workspace.equals(studio.current().id), "Failed restore changed Studio");
                check(BackupDocument.restoreStudio(studio, read(studioArchive), password) == 1, "Studio roundtrip failed");
                check(studio.workspaces(0).size() == 2 && !workspace.equals(studio.current().id), "Studio restore not additive");
            }
            try (ChatArchive chat = new ChatArchive(context); StudioStore studio = new StudioStore(context)) {
                check(chat.sessions(0).size() == 2 && DRAFT.equals(chat.current().draft), "Chat changed after reopen");
                check("fixture memory".equals(studio.current().memory), "Studio memory not restored");
                check(studio.documents(studio.current().id, 0).size() == 1, "Studio document not restored");
            }
        } finally {
            EncryptedArchive.clear(password);
            EncryptedArchive.clear(wrong);
        }
    }

    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            exercise();
            result.putString("portable_backup_fixture", "PASS roundtrip multi-chunk rollback wrong-password truncation cold-reopen");
            finish(Activity.RESULT_OK, result);
        } catch (Throwable failure) {
            result.putString("portable_backup_fixture", "FAIL " + failure.getClass().getSimpleName() + ": " + failure.getMessage());
            finish(Activity.RESULT_CANCELED, result);
        }
    }
}
