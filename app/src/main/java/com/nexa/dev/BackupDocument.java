package com.nexa.dev;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import net.zetetic.database.sqlcipher.SQLiteDatabase;
import org.json.JSONException;

/** Adapt existing archive codecs to explicit plaintext or authenticated document streams. */
final class BackupDocument {
    private BackupDocument() { }

    interface Encoder { void write(OutputStream output) throws IOException, JSONException; }
    private interface Decoder { long read(InputStream input) throws IOException, JSONException; }

    static void exportTo(OutputStream raw, char[] password, Encoder encoder) throws IOException, JSONException {
        if (raw == null) throw new IOException("No document stream");
        if (password == null) {
            encoder.write(raw);
            return;
        }
        try (EncryptedArchive.Writer output = EncryptedArchive.encrypt(raw, password)) {
            encoder.write(output);
            output.finish();
        }
    }

    private static long restore(InputStream raw, char[] password, Decoder decoder) throws IOException, JSONException {
        if (raw == null) throw new IOException("No document stream");
        if (password == null) return decoder.read(raw);
        try (InputStream input = EncryptedArchive.decrypt(raw, password)) {
            // Both parsers read through EOF before committing. A valid JSONL footer alone is not enough.
            return decoder.read(input);
        }
    }

    static long restoreChat(ChatArchive archive, InputStream raw, char[] password) throws IOException, JSONException {
        return restore(raw, password, input -> {
            // Never replace selection before the existing chat (including legacy preferences) is loaded.
            archive.current();
            return ChatBackup.importArchive(archive, input);
        });
    }

    static long restoreStudio(StudioStore store, InputStream raw, char[] password) throws IOException, JSONException {
        return restore(raw, password, input -> {
            SQLiteDatabase db = store.getWritableDatabase();
            db.beginTransaction();
            try {
                // If this is the first Studio operation, roll back its initialization too on rejection.
                store.initialize();
                long count = StudioBackup.importArchive(store, input);
                db.setTransactionSuccessful();
                return count;
            } finally { db.endTransaction(); }
        });
    }
}
