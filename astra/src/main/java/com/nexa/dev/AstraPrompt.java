package com.nexa.dev;

import java.util.function.ToIntFunction;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Fixed Qwen3 non-thinking template. Only retain previous complete turn pairs that fit. */
final class AstraPrompt {
    static final int CONTEXT = 16384, OUTPUT = 4096, LIMIT = CONTEXT - OUTPUT - 32;
    static final String SYSTEM = "<|im_start|>system\nKamu Astra, asisten lokal NeXa Dev. Jawab singkat dan akurat dalam bahasa pengguna. "
            + "Jangan mengaku telah membuka internet, mengubah berkas, atau menjalankan perintah.<|im_end|>\n";
    static final String ANSWER = "<|im_start|>assistant\n<think>\n\n</think>\n\n";
    static final class TooLong extends IllegalArgumentException {}

    static String create(JSONArray history, ToIntFunction<String> tokens) throws JSONException {
        int last = history.length() - 1;
        if (last < 0) throw new IllegalArgumentException("No prompt");
        String body = turn(history.getJSONObject(last), "user");
        if (!fits(body, tokens)) throw new TooLong();
        for (int i = last - 1; i >= 1 && i >= last - 16; i -= 2) {
            JSONObject question = history.getJSONObject(i - 1), answer = history.getJSONObject(i);
            if (!"assistant".equals(answer.optString("role")) || !"user".equals(question.optString("role"))) break;
            String next = turn(question, "user") + turn(answer, "assistant") + body;
            if (!fits(next, tokens)) break;
            body = next;
        }
        return SYSTEM + body + ANSWER;
    }

    private static boolean fits(String body, ToIntFunction<String> tokens) {
        if (body.length() > 24000) return false;
        int size = tokens.applyAsInt(SYSTEM + body + ANSWER);
        if (size < 1) throw new IllegalStateException("Tokenizer unavailable");
        return size <= LIMIT;
    }

    private static String turn(JSONObject row, String role) throws JSONException {
        String text = row.getString("content");
        if (!role.equals(row.getString("role")) || text.trim().isEmpty()) throw new IllegalArgumentException("Invalid turn");
        return "<|im_start|>" + role + "\n" + text.replace("<|", "＜|").replace("\u0000", "�") + "<|im_end|>\n";
    }
    private AstraPrompt() {}
}
