package com.nexa.dev;

import org.junit.Test;
import static org.junit.Assert.*;

public final class AstraIntegrationTest {
    @Test public void localVariantReplacesOnlyTheChatEntryPoint() {
        assertEquals("com.nexa.dev", BuildConfig.APPLICATION_ID);
        assertTrue(BuildConfig.ASTRA_EMBEDDED);
        assertFalse(BuildConfig.DEBUG);
        assertSame(AstraActivity.class, ChatActivity.class.getSuperclass());
        assertSame(OwnerAccess.class, AstraActivity.class.getSuperclass());
        assertThrows(ClassNotFoundException.class, () -> Class.forName("com.nexa.dev.ChatGateway"));
    }

    @Test public void studioBackupAndStreamingUseOneSerialQueue() {
        assertSame(AstraActivity.WORK, ChatActivity.DISK);
        assertFalse(ChatActivity.DISK.isShutdown());
    }
}
