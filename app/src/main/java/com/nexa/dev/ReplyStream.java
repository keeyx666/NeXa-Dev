package com.nexa.dev;

import java.util.Arrays;
import java.util.Locale;

/** One reply, monotonic milliseconds. No timer or thread survives the operation. */
final class ReplyStream {
    private static final int BUCKET_MS = 250, WINDOW = 8;
    private final int[] points = new int[WINDOW];
    private final StringBuilder buffer = new StringBuilder();
    private final long start;
    private long first = -1, bucket = -1, lastDraw = -1;
    private int totalPoints, usage = -1, usageAt = -1;
    private boolean posted;

    ReplyStream(long now) { start = now; }

    private void rotate(long now) {
        long current = (now - start) / BUCKET_MS;
        if (current - bucket >= WINDOW) Arrays.fill(points, 0);
        else for (long i = bucket + 1; i <= current; i++) points[(int)(i % WINDOW)] = 0;
        bucket = Math.max(bucket, current);
    }

    /** Negative = there is already a frame waiting. Never drop the trailing delta. */
    synchronized long append(String delta, long now) {
        if (delta.isEmpty()) return -1;
        if (first < 0) first = now;
        rotate(now);
        int n = delta.codePointCount(0, delta.length());
        points[(int)(bucket % WINDOW)] += n;
        totalPoints += n;
        buffer.append(delta);
        if (posted) return -1;
        posted = true;
        return lastDraw < 0 ? 0 : Math.max(0, lastDraw + 48 - now);
    }

    synchronized String frame(long now) {
        posted = false;
        lastDraw = now;
        return buffer.toString();
    }

    synchronized String text() { return buffer.toString(); }

    synchronized void usage(int tokens) {
        if (tokens > 0 && tokens <= 10000000 && tokens >= usage) {
            usage = tokens;
            usageAt = buffer.length();
        }
    }

    private static String seconds(long ms) {
        return String.format(Locale.ROOT, "%.1f dtk", Math.max(0, ms) / 1000.0);
    }

    synchronized String live(long now) {
        if (first < 0) return "Menunggu teks · " + seconds(now - start);
        rotate(now);
        int recent = 0;
        for (int n : points) recent += n;
        // An SSE event is not a token. The provider may report usage only at EOF.
        long window = Math.min(WINDOW * BUCKET_MS, Math.max(500, now - first));
        return String.format(Locale.ROOT, "≈%.1f token/dtk · TTFT %s", recent * 250.0 / window,
                seconds(first - start));
    }

    synchronized String summary(long now) {
        if (first < 0) return "";
        boolean measured = usage > 0 && usageAt == buffer.length();
        int count = measured ? usage : (totalPoints + 3) / 4;
        String mark = measured ? "" : "≈";
        return String.format(Locale.ROOT, "%s%d token · %s%.1f token/dtk rata-rata · TTFT %s",
                mark, count, mark, count * 1000.0 / Math.max(1, now - start), seconds(first - start));
    }
}
