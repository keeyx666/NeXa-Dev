package com.nexa.dev;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.StringReader;
import java.util.ArrayList;
import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

public class ReplyStreamTest {
    @Test public void waitingStallAndRecoveryUseElapsedTimeNotChunkCount() {
        ReplyStream meter = new ReplyStream(100);
        assertTrue(meter.live(1100).contains("Menunggu teks · 1.0"));
        assertEquals(0, meter.append("abcd", 2100));
        assertEquals(-1, meter.append("efgh", 2200));
        assertEquals("≈2.0 token/dtk · TTFT 2.0 dtk", meter.live(3100));
        assertTrue(meter.live(4200).startsWith("≈0.0"));
        meter.append("1234", 4300);
        assertTrue(meter.live(4300).startsWith("≈0.5"));
        assertEquals("abcdefgh1234", meter.frame(4300));
        assertTrue(meter.summary(4400).startsWith("≈3 token"));
    }

    @Test public void burstSchedulesOneFrameAndDoesNotLoseTail() {
        ReplyStream meter = new ReplyStream(0);
        assertEquals(0, meter.append("abc", 1));
        assertEquals("abc", meter.frame(1));
        assertEquals(47, meter.append("d", 2));
        for (int i=0; i<10000; i++) assertEquals(-1, meter.append("🌏", 3));
        assertEquals(20004, meter.text().length());
        assertEquals(meter.text(), meter.frame(50));
        assertTrue(meter.summary(1000).startsWith("≈2501 token"));
    }

    @Test public void accurateProviderTotalOnlyIfItCoversFinalText() {
        ReplyStream meter = new ReplyStream(0);
        meter.append("halo", 150);
        meter.usage(7);
        meter.append("!", 550);
        assertTrue(meter.summary(600).contains("≈"));
        meter.usage(10); meter.usage(2);
        assertEquals("10 token · 5.0 token/dtk rata-rata · TTFT 0.2 dtk", meter.summary(2000));
    }

    @Test public void realReaderSeparatesUsageAndToolsFromText() throws Exception {
        ReplyStream meter = new ReplyStream(0);
        List<String> tools = new ArrayList<>();
        String body = "data: {\"nexa_tool\":{\"name\":\"skill_list\",\"status\":\"done\"}}\n\n"
                + "data: {\"choices\":[{\"delta\":{\"content\":\"Halo!\"}}]}\n\n"
                + "data: {\"usage\":{\"completion_tokens\":3},\"choices\":[]}\n\n"
                + "data: [DONE]\n\n";
        int[] cursor = {0};
        SseReader.read(reader(body), new GatewayClient.Listener() {
            public void delta(String value) { meter.append(value, 100); }
            public void usage(int tokens) { meter.usage(tokens); }
        }, () -> false, 0, cursor, (name, status) -> tools.add(name+":"+status));
        assertEquals("Halo!", meter.text());
        assertEquals(5, cursor[0]);
        assertEquals("[skill_list:done]", tools.toString());
        assertTrue(meter.summary(1500).startsWith("3 token · 2.0 token/dtk"));
    }

    @Test public void interruptionEmptyStreamAndCancelCannotComplete() {
        String frame = "data: {\"choices\":[{\"delta\":{\"content\":\"first\"}}]}\n\n";
        String done = "data: [DONE]\n\n";
        assertThrows(IOException.class, () -> SseReader.read(reader(frame), s -> {}, () -> false));
        assertThrows(IOException.class, () -> SseReader.read(reader(done), s -> {}, () -> false));
        assertThrows(IOException.class, () -> SseReader.read(reader(frame+done), s -> fail(), () -> true));
        assertThrows(IOException.class, () -> SseReader.read(reader(frame+done), s -> fail(), () -> false, 63999, new int[1]));
    }

    private static BufferedReader reader(String body) { return new BufferedReader(new StringReader(body)); }
}
