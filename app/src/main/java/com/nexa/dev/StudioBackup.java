package com.nexa.dev;

import android.database.Cursor;
import net.zetetic.database.sqlcipher.SQLiteDatabase;
import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import org.json.JSONException;
import org.json.JSONObject;

/** Studio-only snapshots. No chat mutations, network, credentials or automatic draft application. */
final class StudioBackup {
    private static final String FORMAT = "nexa-studio-archive";
    private StudioBackup() { }

    static void exportArchive(StudioStore store, OutputStream output) throws IOException, JSONException {
        SQLiteDatabase db = store.getWritableDatabase();
        BufferedWriter writer = new BufferedWriter(new OutputStreamWriter(output, StandardCharsets.UTF_8));
        db.beginTransactionNonExclusive();
        try {
            BackupRecords.write(writer, new JSONObject().put("type", "header").put("format", FORMAT)
                    .put("version", 1).put("selected", store.current().id));
            long workspaceCount = 0, documentCount = 0;
            try (Cursor workspaces = db.rawQuery("SELECT id,title,prompt,memory FROM workspaces ORDER BY seq", (String[]) null)) {
                while (workspaces.moveToNext()) {
                    String id = workspaces.getString(0);
                    BackupRecords.write(writer, new JSONObject().put("type", "workspace").put("id", id)
                            .put("title", workspaces.getString(1)).put("prompt", workspaces.getString(2))
                            .put("memory", workspaces.getString(3)));
                    workspaceCount++;
                    try (Cursor rows = db.rawQuery("SELECT id,name,text,units FROM documents WHERE wid=? ORDER BY id", new String[]{id})) {
                        while (rows.moveToNext()) {
                            BackupRecords.write(writer, new JSONObject().put("type", "document").put("id", rows.getLong(0))
                                    .put("name", rows.getString(1)).put("text", rows.getString(2)).put("units", rows.getLong(3)));
                            documentCount++;
                        }
                    }
                }
            }
            BackupRecords.write(writer, new JSONObject().put("type", "end").put("workspaces", workspaceCount)
                    .put("documents", documentCount));
            writer.flush();
            db.setTransactionSuccessful();
        } finally { db.endTransaction(); }
    }

    static long importArchive(StudioStore store, InputStream input) throws IOException, JSONException {
        BufferedReader reader = BackupRecords.reader(input);
        JSONObject header = BackupRecords.read(reader);
        BackupRecords.keys(header, "type", "format", "version", "selected");
        if (!"header".equals(BackupRecords.text(header, "type", 20))
                || !FORMAT.equals(BackupRecords.text(header, "format", 40))
                || BackupRecords.number(header, "version") != 1) throw new JSONException("Unsupported Studio backup");
        String selected = BackupRecords.text(header, "selected", 256);
        if (selected.isEmpty()) throw new JSONException("Selected workspace missing");
        SQLiteDatabase db = store.getWritableDatabase();
        db.beginTransaction();
        long workspaces = 0, documents = 0;
        String active = null, selectedNew = null;
        try {
            // Disk-backed identity tracking; schema creation/drop and every inserted row roll back together.
            db.execSQL("CREATE TABLE studio_import_workspaces(old_id TEXT PRIMARY KEY)");
            db.execSQL("CREATE TABLE studio_import_documents(old_id INTEGER PRIMARY KEY)");
            while (true) {
                JSONObject row = BackupRecords.read(reader);
                String type = BackupRecords.text(row, "type", 20);
                if (type.equals("end")) {
                    BackupRecords.keys(row, "type", "workspaces", "documents");
                    if (workspaces == 0 || BackupRecords.number(row, "workspaces") != workspaces
                            || BackupRecords.number(row, "documents") != documents || selectedNew == null
                            || BackupRecords.line(reader) != null) throw new JSONException("Studio footer mismatch");
                    db.execSQL("UPDATE studio_selection SET wid=? WHERE slot=1", new Object[]{selectedNew});
                    db.execSQL("DROP TABLE studio_import_documents");
                    db.execSQL("DROP TABLE studio_import_workspaces");
                    db.setTransactionSuccessful();
                    return workspaces;
                }
                if (type.equals("workspace")) {
                    BackupRecords.keys(row, "type", "id", "title", "prompt", "memory");
                    String old = BackupRecords.text(row, "id", 256);
                    String title = BackupRecords.text(row, "title", 80);
                    if (old.isEmpty() || title.trim().isEmpty()) throw new JSONException("Workspace identity/title missing");
                    String prompt = BackupRecords.text(row, "prompt", StudioStore.NOTE_LIMIT);
                    String memory = BackupRecords.text(row, "memory", StudioStore.NOTE_LIMIT);
                    db.execSQL("INSERT INTO studio_import_workspaces(old_id) VALUES(?)", new Object[]{old});
                    active = UUID.randomUUID().toString();
                    db.execSQL("INSERT INTO workspaces(id,title,prompt,memory) VALUES(?,?,?,?)", new Object[]{active, title, prompt, memory});
                    if (old.equals(selected)) selectedNew = active;
                    workspaces++;
                } else if (type.equals("document")) {
                    BackupRecords.keys(row, "type", "id", "name", "text", "units");
                    if (active == null) throw new JSONException("Document without workspace");
                    long old = BackupRecords.number(row, "id");
                    String name = BackupRecords.text(row, "name", 120);
                    String text = BackupRecords.text(row, "text", StudioStore.DOCUMENT_LIMIT);
                    long units = BackupRecords.number(row, "units");
                    if (old == 0 || name.trim().isEmpty() || units != text.length()
                            || text.getBytes(StandardCharsets.UTF_8).length > StudioStore.BYTE_LIMIT) {
                        throw new JSONException("Invalid document metadata");
                    }
                    db.execSQL("INSERT INTO studio_import_documents(old_id) VALUES(?)", new Object[]{old});
                    db.execSQL("INSERT INTO documents(wid,name,text,units) VALUES(?,?,?,?)", new Object[]{active, name, text, units});
                    documents++;
                } else throw new JSONException("Unknown Studio record");
            }
        } finally { db.endTransaction(); }
    }
}

