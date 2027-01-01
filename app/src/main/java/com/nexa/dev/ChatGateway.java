package com.nexa.dev;

import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.os.Handler;
import android.os.SystemClock;
import android.text.InputFilter;
import android.text.InputType;
import android.view.View;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import java.util.function.Consumer;
import org.json.JSONArray;

/** Per-activity gateway settings. A bearer is never persisted or restored. */
final class ChatGateway {
    private final SharedPreferences prefs;
    String token = "", model;
    boolean durable;

    ChatGateway(SharedPreferences prefs) {
        this.prefs = prefs;
        String savedModel = prefs.getString("model", "local/qwen2.5-coder-14b-instruct");
        model = savedModel == null || savedModel.isEmpty() ? "local/qwen2.5-coder-14b-instruct" : savedModel;
        durable = prefs.getBoolean("durable_jobs", false);
    }

    boolean online() { return !token.isEmpty(); }

    void configure(ChatPane pane, Consumer<String> apply) {
        LinearLayout form = pane.column();
        form.setPadding(pane.dp(20), pane.dp(8), pane.dp(20), pane.dp(8));
        pane.text(form, "api.hainexa.com", 15, ChatPane.MINT);
        pane.text(form, "Pengiriman menyertakan konteks sesi ini, termasuk pesan offline. Gunakan sesi baru bila tidak ingin menyertakannya.", 14, ChatPane.TEXT);
        pane.text(form, "Model lokal llama.cpp berjalan lewat router OpenAI-compatible di gateway. Pilih local/<nama-model> hanya jika router llama.cpp aktif.", 14, ChatPane.TEXT);
        EditText modelInput = new EditText(pane.host);
        modelInput.setSingleLine(true);
        modelInput.setHint("ID model untuk pesan baru");
        modelInput.setFilters(new InputFilter[]{new InputFilter.LengthFilter(160)});
        modelInput.setText(model);
        form.addView(modelInput);
        EditText session = new EditText(pane.host);
        session.setHint("Token sesi owner (tidak disimpan)");
        session.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        session.setSaveEnabled(false);
        session.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        session.setFilters(new InputFilter[]{new InputFilter.LengthFilter(4096)});
        form.addView(session);
        CheckBox mode = new CheckBox(pane.host);
        mode.setText("Simpan job di server agar bisa dilanjutkan");
        mode.setChecked(durable);
        form.addView(mode);
        ScrollView scroll = new ScrollView(pane.host);
        scroll.addView(form);
        AlertDialog dialog = new AlertDialog.Builder(pane.host).setTitle("Gateway NeXa").setView(scroll)
                .setNegativeButton("Batal", null)
                .setNeutralButton("Mode offline", (d, n) -> { token = ""; apply.accept("Mode offline aktif."); })
                .setPositiveButton("Terapkan", null).create();
        dialog.setOnShowListener(d -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String nextModel = modelInput.getText().toString().trim();
            if (nextModel.isEmpty() || nextModel.codePoints().anyMatch(Character::isISOControl)) {
                modelInput.setError("Isi ID model yang valid."); return;
            }
            String bearer = session.getText().toString().trim();
            if (!GatewayJobClient.validToken(bearer)) {
                session.setError("Isi token sesi owner yang valid."); return;
            }
            model = nextModel;
            token = bearer;
            durable = mode.isChecked();
            prefs.edit().putString("model", model).putBoolean("durable_jobs", durable).apply();
            session.setText("");
            dialog.dismiss();
            apply.accept("Sesi gateway diatur. Koneksi belum diperiksa.");
        }));
        dialog.show();
    }

    static final class Operation {
        final GatewayJobClient jobs;
        private final GatewayClient stream;
        private final Handler ui;
        private Thread thread;

        Operation(Handler ui, boolean durable) {
            this.ui = ui;
            jobs = durable ? new GatewayJobClient() : null;
            stream = durable ? null : new GatewayClient();
        }

        void job(String token, String id, byte[] body, boolean cancel, Consumer<String> progress,
                 Consumer<ChatJobFlow.Outcome> done) {
            start(() -> {
                ChatJobFlow.Outcome result = ChatJobFlow.execute(id,
                        body == null ? null : () -> jobs.submit(token, body),
                        () -> jobs.get(token, id), cancel ? () -> jobs.cancel(token, id) : null,
                        notice -> ui.post(() -> progress.accept(notice)));
                ui.post(() -> done.accept(result));
            });
        }

        void stream(String token, String model, JSONArray messages, Consumer<String> partial,
                    Consumer<ChatJobFlow.Outcome> done) {
            stream(token, model, messages, partial, null, done);
        }

        void stream(String token, String model, JSONArray messages, Consumer<String> partial,
                    Consumer<String> tool, Consumer<ChatJobFlow.Outcome> done) {
            start(() -> {
                StringBuilder text = new StringBuilder();
                long[] last = {0};
                ChatJobFlow.Outcome result;
                try {
                    stream.stream(token, model, messages, delta -> {
                        text.append(delta);
                        long now = SystemClock.elapsedRealtime();
                        // Keep streaming perceptibly live while bounding UI redraws.
                        if (last[0] == 0 || now - last[0] >= 80) {
                            last[0] = now;
                            String value = text.toString();
                            ui.post(() -> partial.accept(value));
                        }
                    }, tool == null ? null : (name, status) -> ui.post(() -> tool.accept(name + " " + status)));
                    result = new ChatJobFlow.Outcome("complete", text.toString(), "Balasan tersimpan.", false);
                } catch (Exception failure) {
                    result = new ChatJobFlow.Outcome("error", text.toString(),
                            "Streaming gagal. Periksa jaringan, sesi owner, dan izin model.", false);
                }
                ChatJobFlow.Outcome finished = result;
                ui.post(() -> done.accept(finished));
            });
        }

        private void start(Runnable task) {
            thread = new Thread(task, "nexa-chat-io");
            thread.start();
        }

        void detach() {
            if (thread != null) thread.interrupt();
            new Thread(jobs == null ? stream::cancel : jobs::close, "nexa-chat-detach").start();
        }
    }
}
