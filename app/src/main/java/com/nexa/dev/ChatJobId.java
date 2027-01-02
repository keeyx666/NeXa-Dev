package com.nexa.dev;

import java.util.UUID;

final class ChatJobId {
    private ChatJobId() {}
    static boolean valid(String id) {
        if (id == null || id.length() != 36) return false;
        try { return UUID.fromString(id).toString().equals(id); }
        catch (IllegalArgumentException invalid) { return false; }
    }
}
