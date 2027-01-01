package com.nexa.dev;

import java.io.IOException;
import java.net.HttpURLConnection;
import java.security.cert.Certificate;
import java.security.cert.X509Certificate;
import java.util.ArrayList;
import java.util.List;
import javax.net.ssl.HttpsURLConnection;

/**
 * Applies the build's SPKI pins to an HTTPS connection.
 *
 * The pins come from BuildConfig.TLS_PINS, which is populated at build time
 * from the NEXA_TLS_PINS environment variable. When the list is empty the
 * platform default validation is the only check. When it is non-empty the
 * connection is rejected unless a certificate in the chain matches a pin.
 */
final class TlsPinning {
    private TlsPinning() { }

    static List<String> configured() {
        return TlsPin.parse(BuildConfig.TLS_PINS);
    }

    /**
     * Verifies the live connection against the configured pins. Plain HTTP
     * connections (the CI fixture origin) are left to the platform.
     */
    static void verify(HttpURLConnection connection) throws IOException {
        if (!(connection instanceof HttpsURLConnection)) return;
        List<String> pins = configured();
        if (pins.isEmpty()) return;
        Certificate[] certificates;
        try {
            certificates = ((HttpsURLConnection) connection).getServerCertificates();
        } catch (IOException failure) {
            throw new IOException("Sertifikat gateway tidak dapat dibaca.", failure);
        }
        List<byte[]> chain = new ArrayList<>();
        if (certificates != null) {
            for (Certificate certificate : certificates) {
                if (certificate instanceof X509Certificate) {
                    chain.add(((X509Certificate) certificate).getPublicKey().getEncoded());
                }
            }
        }
        if (!TlsPin.matches(pins, chain)) {
            throw new IOException("Sertifikat gateway tidak cocok dengan pin aplikasi.");
        }
    }
}
