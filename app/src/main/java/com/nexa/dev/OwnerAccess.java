package com.nexa.dev;

import android.annotation.TargetApi;
import android.app.Activity;
import android.app.KeyguardManager;
import android.content.Intent;
import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.BiometricPrompt;
import android.os.Build;
import android.os.Bundle;
import android.os.CancellationSignal;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Device verification is separate from, and never replaces, server-side owner verification. */
abstract class OwnerAccess extends Activity {
    private static final int CONFIRM_CREDENTIAL = 7091;
    private final OwnerGate gate = new OwnerGate();
    private CancellationSignal verification;
    private long legacyAttempt;
    private boolean foreground, showingOwner;

    protected abstract void onOwnerVerified();
    protected void onOwnerLocked() { }
    final boolean ownerVisible() { return foreground && showingOwner && gate.verified(); }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
    }

    @Override protected final void onResume() {
        super.onResume();
        foreground = true;
        if (gate.verified()) showOwner();
        else requestVerification();
    }

    private void requestVerification() {
        long attempt = gate.begin();
        if (attempt == 0) return; // Do not prompt twice after a lifecycle change or a denial.
        if (BuildConfig.DEBUG && "com.nexa.dev.fixture".equals(BuildConfig.APPLICATION_ID)) {
            resolve(attempt, true, 0); // Disposable, loopback-only emulator package.
            return;
        }
        try {
            KeyguardManager guard = getSystemService(KeyguardManager.class);
            if (guard == null || !guard.isDeviceSecure()) {
                resolve(attempt, false, R.string.owner_needs_lock);
            } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                promptBiometric(attempt);
            } else {
                // API 26–29: only the OS handles the device PIN, pattern or password.
                Intent confirm = guard.createConfirmDeviceCredentialIntent(
                        getString(R.string.owner_unlock), getString(R.string.owner_verify));
                if (confirm == null) {
                    resolve(attempt, false, R.string.owner_denied);
                    return;
                }
                legacyAttempt = attempt;
                startActivityForResult(confirm, CONFIRM_CREDENTIAL);
            }
        } catch (RuntimeException unavailable) {
            resolve(attempt, false, R.string.owner_denied);
        }
    }

    @TargetApi(Build.VERSION_CODES.R)
    private void promptBiometric(long attempt) {
        // Android rejects negative buttons when device credential fallback is enabled.
        verification = new CancellationSignal();
        new BiometricPrompt.Builder(this)
                .setTitle(getString(R.string.owner_unlock))
                .setSubtitle(getString(R.string.owner_verify))
                .setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG
                        | BiometricManager.Authenticators.DEVICE_CREDENTIAL)
                .build().authenticate(verification, getMainExecutor(),
                        new BiometricPrompt.AuthenticationCallback() {
                            @Override public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult result) {
                                resolve(attempt, true, 0);
                            }
                            @Override public void onAuthenticationError(int errorCode, CharSequence message) {
                                resolve(attempt, false, R.string.owner_denied);
                            }
                        });
    }

    @Override protected final void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == CONFIRM_CREDENTIAL && legacyAttempt != 0) {
            resolve(legacyAttempt, result == RESULT_OK, R.string.owner_denied);
        }
    }

    private void resolve(long attempt, boolean verified, int error) {
        if (isFinishing() || isDestroyed() || !gate.resolve(attempt, verified)) return;
        verification = null;
        legacyAttempt = 0;
        if (verified) showOwner();
        else locked(error);
    }

    private void showOwner() {
        if (!foreground || showingOwner || !gate.verified()) return;
        showingOwner = true;
        onOwnerVerified();
    }

    @Override protected final void onPause() {
        foreground = false;
        // Also invalidate an in-flight prompt: a callback after backgrounding
        // must never become a verified owner session on the next resume.
        gate.lock();
        if (verification != null) {
            verification.cancel();
            verification = null;
        }
        legacyAttempt = 0;
        if (showingOwner) {
            showingOwner = false;
            onOwnerLocked();
            setContentView(new FrameLayout(this));
        }
        super.onPause();
    }

    @Override protected void onDestroy() {
        gate.lock();
        if (verification != null) verification.cancel();
        super.onDestroy();
    }

    private void locked(int reason) {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = Math.round(getResources().getDisplayMetrics().density * 20);
        root.setPadding(pad, pad * 4, pad, pad);
        TextView title = new TextView(this);
        title.setText(R.string.action_owner_console);
        title.setTextSize(24);
        root.addView(title);
        TextView notice = new TextView(this);
        notice.setText(reason);
        root.addView(notice);
        Button retry = new Button(this);
        retry.setText(R.string.owner_retry);
        retry.setOnClickListener(v -> { gate.lock(); requestVerification(); });
        root.addView(retry);
        Button close = new Button(this);
        close.setText(R.string.nav_back);
        close.setOnClickListener(v -> finish());
        root.addView(close);
        setContentView(root);
    }
}
