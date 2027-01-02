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
        String savedModel = prefs.getString("model", "");
        model = savedModel == null || savedModel.isEmpty() ? "local/qwen2.5-coder-14b-instruct" : savedModel;
        // Old Astra IDs must not become network requests, including restored preferences.
        if (model.equalsIgnoreCase("astra") || model.regionMatches(true, 0, "astra/", 0, 6)) model = "";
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
        CheckBox mode = new CheckBox(pane.host);
        form.addView(modelInput);
        // Satu baris gulir agar dialog tetap ringkas: field sesi tidak terdorong keluar layar.
        LinearLayout providers = pane.row(form);
        pane.button(providers, "Claude", false, true, () -> { modelInput.setText("claude/claude-sonnet-4-5"); mode.setChecked(false); });
        pane.button(providers, "Gemini", false, true, () -> { modelInput.setText("gemini/gemini-2.5-flash"); mode.setChecked(false); });
        pane.button(providers, "DeepSeek", false, true, () -> { modelInput.setText("deepseek/deepseek-chat"); mode.setChecked(false); });
        pane.button(providers, "Grok", false, true, () -> { modelInput.setText("grok/grok-4.3"); mode.setChecked(false); });
        pane.button(providers, "Qwen lokal", false, true, () -> { modelInput.setText("local/qwen2.5-coder-14b-instruct"); mode.setChecked(false); });
        pane.button(providers, "Flagship", false, true, () -> { modelInput.setText("flagship/flagship"); mode.setChecked(false); });
        EditText session = new EditText(pane.host);
        session.setHint("Token sesi owner (tidak disimpan)");
        session.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        session.setSaveEnabled(false);
        session.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        session.setFilters(new InputFilter[]{new InputFilter.LengthFilter(4096)});
        form.addView(session);
        mode.setText("Simpan job di server (tanpa streaming langsung)");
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
            if (nextModel.equalsIgnoreCase("astra") || nextModel.regionMatches(true, 0, "astra/", 0, 6)) {
                modelInput.setError("Astra hanya tersedia di APK Astra Offline, bukan lewat gateway."); return;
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
        private ReplyStream reply;
        private Runnable draw, tick;
        private volatile boolean detached;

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
                    Consumer<String> speed, Consumer<String> tool, Consumer<ChatJobFlow.Outcome> done) {
            reply = new ReplyStream(SystemClock.elapsedRealtime());
            draw = () -> {
                if (!detached) partial.accept(reply.frame(SystemClock.elapsedRealtime()));
            };
            tick = new Runnable() {
                @Override public void run() {
                    if (detached) return;
                    speed.accept(reply.live(SystemClock.elapsedRealtime()));
                    ui.postDelayed(this, 250);
                }
            };
            tick.run();
            start(() -> {
                ChatJobFlow.Outcome result;
                try {
                    stream.stream(token, model, messages, new GatewayClient.Listener() {
                        @Override public void delta(String delta) {
                            long delay = reply.append(delta, SystemClock.elapsedRealtime());
                            if (delay >= 0 && !detached) ui.postDelayed(draw, delay);
                        }
                        @Override public void usage(int tokens) { reply.usage(tokens); }
                    }, (name, status) -> {
                        String action = "done".equals(status) ? "Selesai" : "denied".equals(status)
                                ? "Ditolak" : "Menjalankan";
                        ui.post(() -> { if (!detached) tool.accept(action + " · " + name); });
                    });
                    result = new ChatJobFlow.Outcome("complete", reply.text(),
                            reply.summary(SystemClock.elapsedRealtime()), false);
                } catch (Exception failure) {
                    String message = failure instanceof GatewayClient.RequestException ? failure.getMessage()
                            : "Streaming gagal. Periksa jaringan, sesi owner, dan izin model.";
                    result = new ChatJobFlow.Outcome("error", reply.text(), message, false);
                }
                ChatJobFlow.Outcome finished = result;
                ui.post(() -> {
                    if (detached) return;
                    stopFrames();
                    done.accept(finished);
                });
            });
        }

        String received() { return reply == null ? "" : reply.text(); }

        private void stopFrames() {
            if (tick != null) ui.removeCallbacks(tick);
            if (draw != null) ui.removeCallbacks(draw);
        }

        private void start(Runnable task) {
            thread = new Thread(task, "nexa-chat-io");
            thread.start();
        }

        void detach() {
            detached = true;
            stopFrames();
            if (thread != null) thread.interrupt();
            new Thread(jobs == null ? stream::cancel : jobs::close, "nexa-chat-detach").start();
        }
    }
}
