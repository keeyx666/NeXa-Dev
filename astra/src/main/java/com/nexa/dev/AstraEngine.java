package com.nexa.dev;

import java.io.File;
import java.util.concurrent.CancellationException;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;
import net.ladenthin.llama.LlamaIterable;
import net.ladenthin.llama.LlamaModel;
import net.ladenthin.llama.args.LogFormat;
import net.ladenthin.llama.parameters.InferenceParameters;
import net.ladenthin.llama.parameters.ModelParameters;
import net.ladenthin.llama.value.LlamaOutput;
import net.ladenthin.llama.value.StopReason;
import org.json.JSONArray;
import org.json.JSONException;

/** All calls, including close, belong to the same serial inference executor. */
final class AstraEngine implements AutoCloseable {
    private LlamaModel model;

    void load(File file) {
        if (model != null) return;
        int threads = Math.max(1, Math.min(4, Runtime.getRuntime().availableProcessors() - 1));
        LlamaModel.setLogger(LogFormat.TEXT, (level, message) -> { });
        model = new LlamaModel(new ModelParameters().setOffline(true).setModel(file.getAbsolutePath())
                .setFit(false).setGpuLayers(0).setThreads(threads).setThreadsBatch(threads)
                .setCtxSize(AstraPrompt.CONTEXT).setParallel(1).setBatchSize(256).setUbatchSize(128)
                .disableContextShift().disableEscape().disableLog().skipWarmup());
    }

    int countTextTokens(String text) { return model.encode(text).length; }

    boolean ready() { return model != null; }

    boolean generate(JSONArray history, BooleanSupplier cancelled, Consumer<String> emit) throws JSONException {
        if (model == null) throw new IllegalStateException("No local model");
        String prompt = AstraPrompt.create(history, s -> model.encode(s).length);
        if (cancelled.getAsBoolean()) throw new CancellationException();
        InferenceParameters request = new InferenceParameters(prompt).withNPredict(AstraPrompt.OUTPUT)
                .withTemperature(0.35f).withTopP(0.85f).withTopK(20).withRepeatPenalty(1.08f)
                .withCachePrompt(true).withStopStrings("<|im_end|>", "<|im_start|>", "<|endoftext|>");
        try (LlamaIterable pieces = model.generate(request)) {
            for (LlamaOutput piece : pieces) {
                if (cancelled.getAsBoolean()) throw new CancellationException();
                if (!piece.text.isEmpty()) emit.accept(piece.text);
                if (piece.stop) return piece.stopReason != StopReason.MAX_TOKENS;
            }
        }
        throw new IllegalStateException("Missing end of generation");
    }

    @Override public void close() {
        LlamaModel current = model;
        model = null;
        if (current != null) current.close();
    }
}
