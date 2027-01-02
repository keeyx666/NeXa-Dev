package com.nexa.dev;

import java.util.Locale;

/** Samples Qwen's re-tokenization of the visible output. No inferred chunk-to-token ratio. */
final class TextRate {
    private long previous = -1;
    private int lastCount;
    private double value;

    synchronized boolean due(long now) { return previous < 0 || now - previous >= 500; }
    synchronized void sample(long now, int count) {
        if (!due(now) || count < 0) return;
        if (previous >= 0) value = 1000.0 * Math.max(0, count - lastCount) / (now - previous);
        previous = now;
        lastCount = count;
    }
    synchronized String display(long now) {
        if (previous < 0) return null;
        return String.format(Locale.ROOT, "%d token · %.1f token/dtk", lastCount, now - previous >= 1500 ? 0.0 : value);
    }
}
