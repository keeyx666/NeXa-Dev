package com.nexa.dev;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.os.SystemClock;

/**
 * Observes real internet usability, not just "a network is connected".
 *
 * A network counts as usable only when the platform reports both
 * NET_CAPABILITY_INTERNET and NET_CAPABILITY_VALIDATED, so a captive portal,
 * an idle cellular link or a Wi-Fi network without upstream connectivity is
 * treated as offline. Events are debounced so a flapping link cannot cause a
 * reconnect storm, and the monitor is callback-driven: there is no polling
 * loop and therefore no background wakeup cost while the app is idle.
 */
final class NetworkMonitor {
    interface Listener { void onConnectivity(boolean usable); }

    /** Minimum gap between two reconnect attempts triggered by network changes. */
    static final long MIN_RECONNECT_INTERVAL_MS = 3_000L;
    /** Upper bound for exponential reconnect backoff, in milliseconds. */
    static final long MAX_RECONNECT_DELAY_MS = 30_000L;

    private final ConnectivityManager manager;
    private final Listener listener;
    private ConnectivityManager.NetworkCallback callback;
    private boolean registered;
    private boolean lastUsable;
    private boolean hasValue;
    private long lastReconnectAt = Long.MIN_VALUE / 2;
    private int consecutiveFailures;

    NetworkMonitor(Context context, Listener listener) {
        this.manager = (ConnectivityManager) context.getApplicationContext()
                .getSystemService(Context.CONNECTIVITY_SERVICE);
        this.listener = listener;
    }

    static boolean usable(boolean internet, boolean validated) {
        return internet && validated;
    }

    static boolean usable(NetworkCapabilities capabilities) {
        return capabilities != null
                && usable(capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET),
                        capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED));
    }

    boolean currentUsable() {
        if (manager == null) return false;
        try {
            Network network = manager.getActiveNetwork();
            if (network == null) return false;
            return usable(manager.getNetworkCapabilities(network));
        } catch (SecurityException denied) {
            return false;
        }
    }

    void start() {
        if (registered || manager == null) return;
        lastUsable = currentUsable();
        hasValue = true;
        NetworkRequest request = new NetworkRequest.Builder()
                .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                .build();
        callback = new ConnectivityManager.NetworkCallback() {
            @Override public void onAvailable(Network network) { publish(currentUsable()); }
            @Override public void onLost(Network network) { publish(currentUsable()); }
            @Override public void onCapabilitiesChanged(Network network, NetworkCapabilities capabilities) {
                publish(usable(capabilities));
            }
        };
        try {
            manager.registerNetworkCallback(request, callback);
            registered = true;
        } catch (SecurityException denied) {
            callback = null;
        }
    }

    void stop() {
        if (!registered || manager == null || callback == null) return;
        try {
            manager.unregisterNetworkCallback(callback);
        } catch (IllegalArgumentException alreadyGone) {
            // The platform already removed the callback; nothing else to do.
        } finally {
            registered = false;
            callback = null;
        }
    }

    /**
     * Reports only real transitions. A repeated "still usable" callback does not
     * reach the listener, so a chat screen cannot restart its request on every
     * network capability update.
     */
    private void publish(boolean usable) {
        if (hasValue && usable == lastUsable) return;
        hasValue = true;
        lastUsable = usable;
        listener.onConnectivity(usable);
    }

    /** True when a reconnect triggered now is allowed by the debounce window. */
    boolean canReconnectNow() {
        return SystemClock.elapsedRealtime() - lastReconnectAt >= MIN_RECONNECT_INTERVAL_MS;
    }

    void noteReconnect() {
        lastReconnectAt = SystemClock.elapsedRealtime();
    }

    /** Exponential delay for a failed attempt; capped and never negative. */
    static long reconnectDelay(int attempt) {
        if (attempt < 1) attempt = 1;
        long delay = 1_000L;
        for (int i = 1; i < attempt && delay < MAX_RECONNECT_DELAY_MS; i++) delay *= 2;
        return Math.min(delay, MAX_RECONNECT_DELAY_MS);
    }

    void noteSuccess() { consecutiveFailures = 0; }

    void noteFailure() { if (consecutiveFailures < 30) consecutiveFailures++; }

    int consecutiveFailures() { return consecutiveFailures; }
}
