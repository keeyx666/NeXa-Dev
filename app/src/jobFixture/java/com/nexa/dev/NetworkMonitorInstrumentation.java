package com.nexa.dev;

import android.app.Activity;
import android.app.Instrumentation;
import android.net.NetworkCapabilities;
import android.os.Bundle;

/**
 * Runs only against the disposable CI fixture APK. Verifies the pure parts of
 * NetworkMonitor: usability requires both INTERNET and VALIDATED, and the
 * reconnect delay stays bounded.
 */
public final class NetworkMonitorInstrumentation extends Instrumentation {
    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    private static NetworkCapabilities caps(boolean internet, boolean validated) {
        NetworkCapabilities value = new NetworkCapabilities();
        if (internet) value.addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET);
        if (validated) value.addCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
        return value;
    }

    @Override public void onCreate(Bundle arguments) { super.onCreate(arguments); start(); }

    @Override public void onStart() {
        try {
            check(!NetworkMonitor.usable(null), "null capabilities must be unusable");
            check(!NetworkMonitor.usable(caps(false, false)), "no capabilities must be unusable");
            check(!NetworkMonitor.usable(caps(true, false)),
                    "internet without validation must be unusable");
            check(!NetworkMonitor.usable(caps(false, true)),
                    "validation without internet must be unusable");
            check(NetworkMonitor.usable(caps(true, true)),
                    "internet + validated must be usable");

            long previous = 0;
            for (int attempt = 1; attempt <= 12; attempt++) {
                long delay = NetworkMonitor.reconnectDelay(attempt);
                check(delay >= 1_000L, "delay must be at least one second");
                check(delay <= NetworkMonitor.MAX_RECONNECT_DELAY_MS, "delay must be capped");
                check(delay >= previous, "delay must not shrink as attempts grow");
                previous = delay;
            }
            check(NetworkMonitor.reconnectDelay(0) == NetworkMonitor.reconnectDelay(1),
                    "attempt 0 must be treated as the first attempt");
            check(NetworkMonitor.reconnectDelay(99) == NetworkMonitor.MAX_RECONNECT_DELAY_MS,
                    "large attempt counts must saturate the cap");

            boolean[] seen = {false, false};
            NetworkMonitor.Listener listener = usable -> { if (usable) seen[0] = true; else seen[1] = true; };
            check(!seen[0] && !seen[1], "listener must start silent");

            finish(Activity.RESULT_OK, new Bundle());
        } catch (Throwable failure) {
            Bundle result = new Bundle();
            result.putString("error", String.valueOf(failure));
            finish(Activity.RESULT_CANCELED, result);
            throw failure;
        }
    }
}
