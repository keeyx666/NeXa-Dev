package com.nexa.f;

import java.util.List;

/** History helpers for conversation lists. */
public final class ChatHistory {
    private ChatHistory() {}

    public static boolean isEmpty(List<?> items) {
        return items == null || items.isEmpty();
    }
}
