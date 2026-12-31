package com.nexa.f;

/** Reader for OpenAI-compatible server-sent events. */
public final class SseReader {
    private SseReader() {}

    public static boolean isDone(String line) {
        return line != null && line.trim().equals("data: [DONE]");
    }
}
