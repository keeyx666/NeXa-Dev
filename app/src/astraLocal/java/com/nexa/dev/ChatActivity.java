package com.nexa.dev;

import android.content.Intent;
import android.widget.LinearLayout;
import java.util.concurrent.ExecutorService;

/** Same NeXa Dev launcher, but local inference replaces the network chat path. */
public final class ChatActivity extends AstraActivity {
    // Backup and Studio must serialize database access with the model and draft writes.
    static final ExecutorService DISK = WORK;

    @Override String chatTitle() { return "NeXa Dev · Astra"; }

    @Override void navigation(ChatPane panel, LinearLayout row, boolean enabled) {
        super.navigation(panel, row, enabled);
        panel.button(row, "Studio", false, enabled, () -> openTool(StudioActivity.class));
        panel.button(row, "Arsip", false, enabled, () -> openTool(ChatBackupActivity.class));
        panel.button(row, getString(R.string.action_model_lab), false, enabled, () -> openTool(MainActivity.class));
        panel.button(row, getString(R.string.agent_title), false, enabled, () -> openTool(AgentEngineActivity.class));
        panel.button(row, getString(R.string.action_owner_console), false, enabled, () -> openTool(OwnerActivity.class));
    }

    private void openTool(Class<? extends android.app.Activity> activity) {
        if (canNavigate()) startActivity(new Intent(this, activity));
    }
}
