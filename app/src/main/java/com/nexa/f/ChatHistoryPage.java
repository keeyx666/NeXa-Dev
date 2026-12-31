package com.nexa.f;

import java.util.ArrayList;
import java.util.List;

/** Pagination helper for conversation history. */
public final class ChatHistoryPage {
    private ChatHistoryPage() {}

    public static List<String> slice(List<String> ids, int offset, int limit) {
        if (ids == null || ids.isEmpty() || offset < 0 || limit <= 0) return new ArrayList<>();
        int end = Math.min(ids.size(), offset + limit);
        if (offset >= end) return new ArrayList<>();
        return new ArrayList<>(ids.subList(offset, end));
    }
}
