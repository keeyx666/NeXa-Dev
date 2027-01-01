package com.nexa.dev;

import android.annotation.TargetApi;
import android.app.Activity;
import android.app.KeyguardManager;
import android.content.Context;
import android.content.SharedPreferences;
import android.hardware.biometrics.BiometricPrompt;
import android.os.Build;
import android.os.CancellationSignal;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * Owner Console access gate.
 *
 * The console renders only after the platform verifies the device owner. The
 * prompt and credential handling are supplied by Android, so NeXa Dev never
 * reads, stores, or transmits a PIN, password, or biometric value. Every
 * failure path leaves the console locked.
 */
final class OwnerAccess {
    private static final String PREFS = "owner_access";

    private final Activity activity;
    private final SharedPreferences preferences;

    private OwnerAccess(Activity activity) {
        this.activity = activity;
        this.preferences = activity.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static OwnerAccess of(Activity activity) {
        return new OwnerAccess(activity);
    }

    boolean unlocked() {
        return fixtureBypass() || preferences.getBoolean("unlocked", false);
    }

    /**
     * The disposable CI fixture APK has no device credential (emulators boot
     * with no lock screen), so UI tests could not reach the console at all.
     * The fixture is a separate applicationId built only for CI; the shipped
     * build never takes this path.
     */
    private static boolean fixtureBypass() {
        return BuildConfig.APPLICATION_ID.endsWith(".fixture");
    }

    /**
     * Shows the system biometric or device-credential prompt and invokes
     * {@code onUnlocked} only after a verified positive result.
     */
    void unlock(Runnable onUnlocked) {
        if (fixtureBypass()) {
            onUnlocked.run();
            return;
        }
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) {
            locked("NeXa Dev memerlukan Android 11 atau lebih baru untuk membuka Owner Console.");
            return;
        }
        promptBiometric(onUnlocked);
    }

    @TargetApi(Build.VERSION_CODES.R)
    private void promptBiometric(Runnable onUnlocked) {
        KeyguardManager guard = (KeyguardManager) activity.getSystemService(Context.KEYGUARD_SERVICE);
        if (guard == null || !guard.isDeviceSecure()) {
            locked("Daftarkan biometrik atau PIN perangkat lebih dahulu lewat pengaturan keamanan Android.");
            return;
        }
        // setDeviceCredentialAllowed is available from API 28; minSdk 26 is
        // already rejected above, so the call only runs on supported devices.
        new BiometricPrompt.Builder(activity)
                .setTitle("Buka Owner Console")
                .setSubtitle("Verifikasi identitas perangkat untuk membuka kontrol owner.")
                .setDescription("NeXa Dev tidak menyimpan PIN atau data biometrik.")
                .setDeviceCredentialAllowed(true)
                .setNegativeButton("Batal", activity.getMainExecutor(),
                        (dialog, which) -> locked("Verifikasi dibatalkan."))
                .build()
                .authenticate(new CancellationSignal(), activity.getMainExecutor(),
                        new BiometricPrompt.AuthenticationCallback() {
                            @Override
                            public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult result) {
                                preferences.edit().putBoolean("unlocked", true).apply();
                                onUnlocked.run();
                            }

                            @Override
                            public void onAuthenticationError(int errorCode, CharSequence message) {
                                locked("Verifikasi gagal: " + message);
                            }
                        });
    }

    /** Locks again whenever the app is backgrounded. */
    void lockOnBackground() {
        preferences.edit().putBoolean("unlocked", false).apply();
    }

    private void locked(String message) {
        preferences.edit().putBoolean("unlocked", false).apply();
        LinearLayout root = new LinearLayout(activity);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(48, 96, 48, 48);

        TextView title = new TextView(activity);
        title.setText("Owner Console");
        title.setTextSize(24);
        root.addView(title, new LinearLayout.LayoutParams(-1, -2));

        TextView notice = new TextView(activity);
        notice.setText(message);
        notice.setTextSize(15);
        root.addView(notice, new LinearLayout.LayoutParams(-1, -2));

        Button retry = new Button(activity);
        retry.setAllCaps(false);
        retry.setText("Coba lagi");
        retry.setOnClickListener(view -> activity.recreate());
        root.addView(retry, new LinearLayout.LayoutParams(-1, -2));

        Button close = new Button(activity);
        close.setAllCaps(false);
        close.setText("Tutup");
        close.setOnClickListener(view -> activity.finish());
        root.addView(close, new LinearLayout.LayoutParams(-1, -2));

        activity.setContentView(root);
    }
}
