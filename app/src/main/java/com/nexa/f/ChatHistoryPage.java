package com.nexa.f;

final class ChatHistoryPage {
    final int offset;
    final int limit;
    final boolean hasMore;

    ChatHistoryPage(int offset, int limit, boolean hasMore) {
        this.offset = offset;
        this.limit = limit;
        this.hasMore = hasMore;
    }

    boolean isLastPage() {
        return !hasMore;
    }

    int nextOffset() {
        return hasMore ? offset + limit : offset;
    }
}
