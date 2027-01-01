package com.nexa.dev;

import android.app.Activity;
import android.app.AlertDialog;
import android.text.InputFilter;
import android.text.InputType;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.IOException;
import java.util.HashSet;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import static com.nexa.dev.OwnerPolicyClient.Action;

/** A short-lived owner session; server revisions are never cached on the device. */
final class OwnerPolicyDialog {
    private static final String[] FEATURES = {"chat", "attachments", "workspaces"};
    private final Activity host;
    private final AlertDialog dialog;
    private final EditText token, models, subjects;
    private final TextView notice, auditText;
    private final LinearLayout editor;
    private final Button load, save, audit, older, rollback;
    private final CheckBox[] flags = new CheckBox[FEATURES.length];
    private OwnerPolicyClient inFlight;
    private String bearer = "";
    private long revision = -1, before;

    static AlertDialog open(Activity host) {
        OwnerPolicyDialog screen = new OwnerPolicyDialog(host);
        screen.dialog.show();
        return screen.dialog;
    }

    private OwnerPolicyDialog(Activity host) {
        this.host = host;
        ChatPane pane = new ChatPane(host);
        LinearLayout body = pane.column();
        body.setPadding(pane.dp(20), pane.dp(8), pane.dp(20), pane.dp(12));
        pane.text(body, BuildConfig.JOB_ORIGIN, 13, ChatPane.MINT);
        pane.text(body, "Atur kebijakan Nexa publik. Ini tidak membuka inferensi publik di gateway Dev.", 14, ChatPane.TEXT);
        token = field(body, "Token sesi owner (tidak disimpan)", 4096, true);
        load = button(body, "Muat kebijakan", this::load);
        notice = pane.text(body, "Muat revisi server sebelum mengedit.", 14, ChatPane.TEXT);
        notice.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        editor = pane.column();
        body.addView(editor);
        models = field(editor, "ID model (satu per baris)", 41088, false);
        subjects = field(editor, "ID akun (satu per baris)", 131328, false);
        for (int i = 0; i < flags.length; i++) {
            flags[i] = new CheckBox(host);
            flags[i].setText(FEATURES[i]);
            editor.addView(flags[i]);
        }
        save = button(editor, "Simpan kebijakan", this::confirmSave);
        rollback = button(editor, "Kembalikan revisi", this::chooseRollback);
        audit = button(editor, "Audit server", () -> call(Action.AUDIT, null, 0));
        older = button(editor, "Audit lebih lama", () -> call(Action.AUDIT, null, before));
        auditText = pane.text(editor, "", 14, ChatPane.TEXT);
        ScrollView scroll = new ScrollView(host);
        scroll.addView(body);
        dialog = new AlertDialog.Builder(host).setTitle("Kebijakan Nexa publik").setView(scroll)
                .setNegativeButton("Tutup", null).create();
        dialog.setOnDismissListener(ignored -> {
            bearer = "";
            token.setText("");
            if (inFlight != null) { inFlight.close(); inFlight = null; }
        });
        controls();
    }

    private EditText field(LinearLayout parent, String hint, int size, boolean password) {
        EditText input = new EditText(host);
        input.setHint(hint);
        input.setInputType(InputType.TYPE_CLASS_TEXT | (password ? InputType.TYPE_TEXT_VARIATION_PASSWORD
                : InputType.TYPE_TEXT_FLAG_MULTI_LINE | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS));
        input.setMaxLines(password ? 1 : 4);
        input.setSaveEnabled(false);
        input.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        input.setImeOptions(EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        input.setFilters(new InputFilter[]{new InputFilter.LengthFilter(size)});
        parent.addView(input, new LinearLayout.LayoutParams(-1, -2));
        return input;
    }

    private Button button(LinearLayout parent, String name, Runnable action) {
        Button button = new Button(host);
        button.setAllCaps(false);
        button.setText(name);
        button.setOnClickListener(v -> action.run());
        parent.addView(button, new LinearLayout.LayoutParams(-1, -2));
        return button;
    }

    private void controls() {
        boolean idle = inFlight == null, loaded = revision >= 0;
        editor.setVisibility(loaded ? View.VISIBLE : View.GONE);
        load.setEnabled(idle);
        token.setEnabled(idle);
        models.setEnabled(idle);
        subjects.setEnabled(idle);
        for (CheckBox flag : flags) flag.setEnabled(idle);
        save.setEnabled(idle && loaded);
        rollback.setEnabled(idle && revision > 0);
        audit.setEnabled(idle && loaded);
        older.setEnabled(idle && loaded && before > 0);
        older.setVisibility(before > 0 ? View.VISIBLE : View.GONE);
    }

    private void load() {
        String entered = token.getText().toString().trim();
        String candidate = entered.isEmpty() ? bearer : entered;
        if (!GatewayJobClient.validToken(candidate)) {
            token.setError("Isi token sesi owner yang valid.");
            return;
        }
        token.setText("");
        bearer = candidate;
        invalidate();
        call(Action.READ, null, 0);
    }

    private void invalidate() {
        revision = -1;
        before = 0;
        auditText.setText("");
    }

    private static JSONArray ids(EditText field, int count, int max) throws JSONException {
        JSONArray ids = new JSONArray();
        HashSet<String> seen = new HashSet<>();
        for (String line : field.getText().toString().split("\n")) {
            String id = line.trim();
            if (id.isEmpty()) continue;
            if (ids.length() >= count || id.codePointCount(0, id.length()) > max || !seen.add(id)) {
                throw new JSONException("Invalid identifiers");
            }
            ids.put(id);
        }
        return ids;
    }

    private void confirmSave() {
        if (revision < 0 || inFlight != null) return;
        try {
            JSONObject features = new JSONObject();
            for (int i = 0; i < flags.length; i++) features.put(FEATURES[i], flags[i].isChecked());
            JSONObject policy = new JSONObject().put("features", features)
                    .put("models", ids(models, 128, 160)).put("subjects", ids(subjects, 256, 256));
            JSONObject body = new JSONObject().put("expected_revision", revision).put("policy", policy);
            new AlertDialog.Builder(host).setTitle("Simpan perubahan di server?")
                    .setMessage("Daftar model, akun, dan fitur akan menggantikan kebijakan pada revisi " + revision + ".")
                    .setNegativeButton("Batal", null).setPositiveButton("Terapkan kebijakan", (d, i) -> call(Action.SAVE, body, 0)).show();
        } catch (JSONException invalid) { notice.setText("Periksa jumlah, panjang, dan duplikasi ID."); }
    }

    private void chooseRollback() {
        if (revision <= 0 || inFlight != null) return;
        EditText target = new EditText(host);
        target.setInputType(InputType.TYPE_CLASS_NUMBER);
        target.setHint("Nomor revisi tujuan");
        target.setFilters(new InputFilter[]{new InputFilter.LengthFilter(15)});
        AlertDialog confirm = new AlertDialog.Builder(host).setTitle("Rollback kebijakan?")
                .setMessage("Pilih revisi sebelum " + revision + ". Revisi 0 menonaktifkan seluruh kebijakan publik.")
                .setView(target).setNegativeButton("Batal", null).setPositiveButton("Terapkan rollback", null).create();
        confirm.setOnShowListener(d -> confirm.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            try {
                long number = Long.parseLong(target.getText().toString());
                if (number < 0 || number >= revision) throw new NumberFormatException();
                JSONObject payload = new JSONObject().put("expected_revision", revision).put("target_revision", number);
                confirm.dismiss();
                call(Action.RESTORE, payload, 0);
            } catch (JSONException | NumberFormatException invalid) { target.setError("Pilih revisi yang lebih lama."); }
        }));
        confirm.show();
    }

    private void call(Action action, JSONObject body, long cursor) {
        if (!dialog.isShowing() || inFlight != null || bearer.isEmpty()) return;
        OwnerPolicyClient request = new OwnerPolicyClient();
        inFlight = request;
        String session = bearer;
        controls();
        notice.setText("Menghubungi gateway…");
        new Thread(() -> {
            try {
                JSONObject reply = request.call(action, session, body, cursor);
                host.runOnUiThread(() -> finish(request, action, reply, null));
            } catch (IOException | JSONException error) {
                host.runOnUiThread(() -> finish(request, action, null, error));
            }
        }, "nexa-owner-policy").start();
    }

    private void finish(OwnerPolicyClient request, Action action, JSONObject reply, Exception error) {
        if (request != inFlight || !dialog.isShowing() || host.isFinishing() || host.isDestroyed()) return;
        inFlight = null;
        if (error == null) try {
            if (action == Action.AUDIT) showAudit(reply);
            else showPolicy(reply, action.writes());
        } catch (JSONException invalid) { error = invalid; }
        if (error != null) showError(action, error);
        controls();
    }

    private void showPolicy(JSONObject reply, boolean saved) throws JSONException {
        long next = OwnerPolicyClient.revision(reply, "revision");
        JSONObject policy = reply.getJSONObject("policy");
        JSONObject features = policy.getJSONObject("features");
        String modelIds = lines(policy.getJSONArray("models"), 128, 160);
        String accountIds = lines(policy.getJSONArray("subjects"), 256, 256);
        boolean[] enabled = new boolean[flags.length];
        for (int i = 0; i < enabled.length; i++) {
            Object value = features.get(FEATURES[i]);
            if (!(value instanceof Boolean)) throw new JSONException("Invalid feature value");
            enabled[i] = (boolean) value;
        }
        models.setText(modelIds);
        subjects.setText(accountIds);
        for (int i = 0; i < flags.length; i++) flags[i].setChecked(enabled[i]);
        before = 0;
        auditText.setText("");
        revision = next;
        notice.setText((saved ? "Kebijakan tersimpan. " : "") + "Revisi aktif: " + revision);
    }

    private static String lines(JSONArray entries, int count, int max) throws JSONException {
        if (entries.length() > count) throw new JSONException("Too many identifiers");
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < entries.length(); i++) {
            Object item = entries.get(i);
            if (!(item instanceof String)) throw new JSONException("Invalid identifier");
            String id = (String) item;
            if (id.isEmpty() || id.codePointCount(0, id.length()) > max || id.indexOf('\n') >= 0 || id.indexOf('\r') >= 0) {
                throw new JSONException("Invalid identifier");
            }
            if (i != 0) out.append('\n');
            out.append(id);
        }
        return out.toString();
    }

    private void showAudit(JSONObject result) throws JSONException {
        JSONArray events = result.getJSONArray("events");
        if (events.length() > 50) throw new JSONException("Invalid audit page");
        StringBuilder text = new StringBuilder();
        for (int i = 0; i < events.length(); i++) {
            JSONObject event = events.getJSONObject(i);
            String action = event.getString("action");
            if (!action.equals("update") && !action.equals("rollback")) throw new JSONException("Invalid action");
            if (i != 0) text.append('\n');
            text.append("Revisi ").append(OwnerPolicyClient.revision(event, "revision")).append(" · ").append(action);
            if (action.equals("rollback")) text.append(" ke ").append(OwnerPolicyClient.revision(event, "restored_from"));
        }
        before = result.get("next_before") == JSONObject.NULL ? 0 : OwnerPolicyClient.revision(result, "next_before");
        auditText.setText(text.length() == 0 ? "Belum ada perubahan di server." : text);
        notice.setText("Audit server dimuat.");
    }

    private void showError(Action action, Exception error) {
        int code = error instanceof OwnerPolicyClient.HttpFailure ? ((OwnerPolicyClient.HttpFailure) error).status : 0;
        if (code == 401 || code == 403) {
            bearer = "";
            invalidate();
            models.setText("");
            subjects.setText("");
            notice.setText("Gateway menolak sesi owner. Masukkan sesi aktif.");
        } else if (code == 409) {
            invalidate();
            notice.setText("Revisi berubah. Muat ulang dan tinjau sebelum menyimpan.");
        } else if (code == 404) {
            invalidate();
            notice.setText("API kebijakan belum tersedia di gateway ini.");
        } else if (code == 400 || code == 413 || error instanceof OwnerPolicyClient.TooLarge) {
            notice.setText("Server menolak kebijakan. Periksa ID model, ID akun, ukuran, atau revisi tujuan.");
        } else if (action.writes()) {
            invalidate();
            notice.setText("Perubahan belum terkonfirmasi. Muat ulang dan periksa audit; tidak ada kirim ulang otomatis.");
        } else notice.setText("Data belum bisa dibaca. Periksa koneksi atau coba nanti.");
    }
}
