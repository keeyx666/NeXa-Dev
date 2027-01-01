package com.nexa.dev;

import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;

/**
 * Pure SPKI pin matching. No Android dependency so it can be unit tested on
 * the host JVM.
 *
 * A pin is the Base64 SHA-256 of the DER-encoded SubjectPublicKeyInfo of a
 * certificate in the chain, exactly as produced by:
 *
 *   openssl s_client -connect host:443 -servername host </dev/null \
 *     | openssl x509 -pubkey -noout \
 *     | openssl pkey -pubin -outform der \
 *     | openssl dgst -sha256 -binary | openssl enc -base64
 *
 * An empty pin list means "no pin configured": the platform default TLS
 * validation still applies. A non-empty list is fail-closed: a chain that
 * matches none of the pins is rejected.
 */
final class TlsPin {
    private TlsPin() { }

    /** Parses a comma-separated pin list, ignoring blanks and duplicates. */
    static List<String> parse(String configured) {
        List<String> pins = new ArrayList<>();
        if (configured == null) return pins;
        for (String raw : configured.split(",")) {
            String pin = raw.trim();
            if (pin.isEmpty() || pins.contains(pin)) continue;
            pins.add(pin);
        }
        return pins;
    }

    /** Base64 SHA-256 of a DER SubjectPublicKeyInfo. */
    static String spkiPin(byte[] spkiDer) {
        if (spkiDer == null || spkiDer.length == 0) return "";
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(spkiDer);
            return Base64.getEncoder().encodeToString(digest);
        } catch (NoSuchAlgorithmException unavailable) {
            // SHA-256 is mandatory on every Android and JVM build.
            throw new IllegalStateException("SHA-256 unavailable", unavailable);
        }
    }

    /**
     * True when the chain satisfies the configured pins. An empty pin list
     * always passes (platform TLS validation is the only check).
     */
    static boolean matches(List<String> pins, List<byte[]> chainSpki) {
        if (pins == null || pins.isEmpty()) return true;
        if (chainSpki == null || chainSpki.isEmpty()) return false;
        for (byte[] spki : chainSpki) {
            String actual = spkiPin(spki);
            if (!actual.isEmpty() && pins.contains(actual)) return true;
        }
        return false;
    }
}
