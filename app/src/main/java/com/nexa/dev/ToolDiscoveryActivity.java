package com.nexa.dev;

import android.text.InputFilter;
import android.view.View;
import android.text.InputType;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Owner session only: lists configured tool metadata. Never executes tools. */
public final class ToolDiscoveryActivity extends OwnerAccess {
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private OwnerControlClient client;
    private TextView result;

    @Override protected void attachBaseContext(android.content.Context base) {
        android.content.res.Configuration config = AppLocale.resolveConfiguration(
                base, base.getResources().getConfiguration());
        super.attachBaseContext(base.createConfigurationContext(config));
    }

    @Override protected void onOwnerVerified() {
        final OwnerControlClient current = new OwnerControlClient();
        client = current;
        ScrollView scroll = new ScrollView(this);
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        int padding = Math.round(20 * getResources().getDisplayMetrics().density);
        scroll.setOnApplyWindowInsetsListener((v, insets) -> {
            v.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                    insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            return insets;
        });
        body.setPadding(padding, padding, padding, padding);
        scroll.addView(body);
        TextView title = new TextView(this);
        title.setText(R.string.tools_title);
        title.setTextSize(22);
        body.addView(title);
        TextView note = new TextView(this);
        note.setText(R.string.tools_note);
        body.addView(note);
        EditText session = new EditText(this);
        session.setHint(R.string.tools_session_hint);
        session.setSingleLine(true);
        session.setSaveEnabled(false);
        session.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        session.setFilters(new InputFilter[]{new InputFilter.LengthFilter(4096)});
        session.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        body.addView(session);
        Button load = new Button(this);
        load.setAllCaps(false);
        load.setText(R.string.tools_load);
        body.addView(load);
        result = new TextView(this);
        result.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        result.setText(R.string.tools_idle);
        body.addView(result);
        load.setOnClickListener(v -> {
            final String bearer = session.getText().toString().trim();
            session.setText("");
            if (!GatewayJobClient.validToken(bearer)) {
                result.setText(R.string.tools_session_hint);
                return;
            }
            load.setEnabled(false);
            result.setText(R.string.tools_loading);
            io.execute(() -> {
                String message;
                try {
                    JSONObject response = current.get("/tools", bearer);
                    JSONArray tools = response.getJSONArray("tools");
                    String mode = response.getJSONObject("stats").getString("execution");
                    boolean enabled = "scoped_read_only".equals(mode) || "scoped".equals(mode);
                    if (tools.length() > 128 || (!enabled && !"disabled".equals(mode))) {
                        throw new IllegalStateException("invalid catalog");
                    }
                    StringBuilder list = new StringBuilder(getString(R.string.tools_count, tools.length()));
                    for (int i = 0; i < tools.length(); i++) {
                        JSONObject tool = tools.getJSONObject(i);
                        boolean active = tool.getBoolean("executable");
                        if (active && !enabled) throw new IllegalStateException("inconsistent catalog");
                        String name = tool.getString("name");
                        if (!name.matches("[a-z][a-z0-9_.-]{0,63}")) throw new IllegalStateException("invalid tool id");
                        list.append("\n• ").append(name).append(" · ")
                                .append(getString(active ? R.string.tools_active : R.string.tools_inactive));
                    }
                    message = list.toString();
                } catch (OwnerControlClient.HttpFailure failure) {
                    message = getString(failure.status == 401 || failure.status == 403
                            ? R.string.tools_denied : R.string.tools_unavailable);
                } catch (Exception failure) {
                    // Never expose server responses, tokens, or exception messages in UI/logs.
                    message = getString(R.string.tools_unavailable);
                }
                final String text = message;
                runOnUiThread(() -> {
                    if (client != current || !ownerVisible() || isFinishing() || isDestroyed()) return;
                    load.setEnabled(true);
                    result.setText(text);
                });
            });
        });
        setContentView(scroll);
    }

    @Override protected void onOwnerLocked() {
        if (client != null) client.close();
        client = null;
        result = null;
    }

    @Override protected void onDestroy() {
        if (client != null) client.close();
        io.shutdownNow();
        super.onDestroy();
    }
}
