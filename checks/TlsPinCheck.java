package com.nexa.dev;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Host-side checks for the pure SPKI pin matcher. No Android dependency. */
public final class TlsPinCheck {
    private static int checks = 0;

    private static void check(boolean condition, String message) {
        checks++;
        if (!condition) throw new AssertionError(message);
    }

    public static void main(String[] args) {
        // parse: blanks, duplicates and surrounding whitespace are ignored.
        check(TlsPin.parse(null).isEmpty(), "null parses to an empty list");
        check(TlsPin.parse("").isEmpty(), "empty string parses to an empty list");
        check(TlsPin.parse("  ,  ").isEmpty(), "blank entries are dropped");
        check(TlsPin.parse("a,b,a").equals(Arrays.asList("a", "b")), "duplicates are dropped");
        check(TlsPin.parse(" a , b ").equals(Arrays.asList("a", "b")), "whitespace is trimmed");

        // spkiPin: SHA-256 of the DER bytes, Base64 encoded.
        check(TlsPin.spkiPin(new byte[0]).isEmpty(), "empty DER has no pin");
        check(TlsPin.spkiPin(null).isEmpty(), "null DER has no pin");
        String pin = TlsPin.spkiPin(new byte[]{1, 2, 3});
        check(pin.length() == 44 && pin.endsWith("="), "SHA-256 Base64 is 44 chars with padding");
        check(pin.equals(TlsPin.spkiPin(new byte[]{1, 2, 3})), "pin is deterministic");
        check(!pin.equals(TlsPin.spkiPin(new byte[]{1, 2, 4})), "different DER gives a different pin");

        // matches: an empty pin list always passes (platform validation only).
        check(TlsPin.matches(new ArrayList<>(), new ArrayList<>()), "no pins accepts any chain");
        check(TlsPin.matches(null, null), "null pins accept any chain");

        // matches: a configured pin list is fail-closed.
        List<byte[]> chain = new ArrayList<>();
        chain.add(new byte[]{9, 9, 9});
        String leaf = TlsPin.spkiPin(new byte[]{9, 9, 9});
        check(TlsPin.matches(Arrays.asList(leaf), chain), "matching leaf pin passes");
        check(!TlsPin.matches(Arrays.asList("not-the-pin"), chain), "unknown pin rejects the chain");
        check(!TlsPin.matches(Arrays.asList(leaf), new ArrayList<>()), "empty chain rejects a pinned build");
        check(!TlsPin.matches(Arrays.asList(leaf), null), "null chain rejects a pinned build");

        // matches: any certificate in the chain may satisfy the pin (intermediate pinning).
        List<byte[]> two = new ArrayList<>();
        two.add(new byte[]{1, 1, 1});
        two.add(new byte[]{2, 2, 2});
        check(TlsPin.matches(Arrays.asList(TlsPin.spkiPin(new byte[]{2, 2, 2})), two),
                "an intermediate pin satisfies the chain");
        check(!TlsPin.matches(Arrays.asList(TlsPin.spkiPin(new byte[]{3, 3, 3})), two),
                "a pin absent from the chain rejects it");

        System.out.println("TlsPinCheck: " + checks + " checks passed");
    }
}
