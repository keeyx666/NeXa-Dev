package com.nexa.f;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageButton;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.appcompat.app.AlertDialog;
import androidx.appcompat.app.AppCompatActivity;
import androidx.core.widget.NestedScrollView;
import androidx.recyclerview.widget.LinearLayoutManager;
import androidx.recyclerview.widget.RecyclerView;

import com.google.android.material.floatingactionbutton.FloatingActionButton;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/**
 * Main chat activity for NeXa Dev.
 *
 * <p>The activity owns a single {@link ChatState} that persists every message to a local
 * SQLite database so the conversation survives process death. Network work happens on a
 * bounded executor; the UI thread only renders transcript pages and never touches the
 * gateway directly.
 */
public final class NeXaApp extends AppCompatActivity {

    private static final String STATE_KEY_DRAFT = "nexa.draft";
    private static final String STATE_KEY_MODEL = "nexa.model";
    private static final String STATE_KEY_PENDING = "nexa.pending";
    private static final int MAX_RENDERED_PAGES = 40;

    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    private ChatState state;
    private ChatGateway gateway;
    private ChatTranscript transcript;
    private ChatPane pane;
    private ChatJobFlow jobFlow;
    private TextView statusView;
    private TextView conversationTitle;
    private EditText composer;
    private Button sendButton;
    private ImageButton modelButton;
    private FloatingActionButton newChatButton;
    private ImageButton personaButton;
    private ImageButton searchButton;
    private ImageButton exportButton;
    private ImageButton quickPromptsButton;
    private NestedScrollView scroll;
    private AlertDialog pendingDialog;

    private boolean loading;
    private boolean sending;
    private String pendingJobId;
    private int renderedPages;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        transcript = findViewById(R.id.transcript);
        conversationTitle = findViewById(R.id.conversationTitle);
        statusView = findViewById(R.id.status);
        composer = findViewById(R.id.composer);
        sendButton = findViewById(R.id.sendButton);
        modelButton = findViewById(R.id.modelButton);
        newChatButton = findViewById(R.id.newChatButton);
        personaButton = findViewById(R.id.personaButton);
        searchButton = findViewById(R.id.searchButton);
        exportButton = findViewById(R.id.exportButton);
        quickPromptsButton = findViewById(R.id.quickPromptsButton);
        scroll = findViewById(R.id.scroll);

        state = new ChatState(this);
        gateway = new ChatGateway(this);
        pane = new ChatPane(state);
        jobFlow = new ChatJobFlow(this, state, gateway, executor);
        jobFlow.attach(this);

        transcript.setLayoutManager(new LinearLayoutManager(this));
        transcript.setAdapter(pane.adapter());
        transcript.addOnScrollListener(new RecyclerView.OnScrollListener() {
            @Override
            public void onScrolled(@NonNull RecyclerView view, int dx, int dy) {
                if (dy < 0) {
                    pane.setFollowing(false);
                }
            }
        });

        wireNavigation();
        restoreTransientState(savedInstanceState);
        composer.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) { }
            @Override public void onTextChanged(CharSequence s, int a, int b, int c) { }
            @Override public void afterTextChanged(Editable s) { updateSendEnabled(); }
        });
        composer.setOnEditorActionListener((v, actionId, event) -> { attemptSend(); return true; });
        modelButton.setOnClickListener(v -> chooseModel());
        sendButton.setOnClickListener(v -> attemptSend());
        newChatButton.setOnClickListener(v -> confirmNewChat());
        updateSendEnabled();

        pane.observe(new ChatPane.Listener() {
            @Override public void onConversationLoaded(List<ChatHistory.Message> messages) {
                renderedPages = messages.isEmpty() ? 0 : 1;
                pane.replace(messages);
                scrollToBottom(true);
            }

            @Override public void onPageLoaded(List<ChatHistory.Message> messages) {
                renderedPages++;
                pane.prepend(messages);
                if (renderedPages > MAX_RENDERED_PAGES) {
                    pane.trim(MAX_RENDERED_PAGES);
                }
            }

            @Override public void onMessageAppended(ChatHistory.Message message) {
                pane.append(message);
                scrollToBottom(false);
            }

            @Override public void onMessageReplaced(int index, ChatHistory.Message message) {
                pane.update(index, message);
            }

            @Override public void onError(String message) {
                showError(message);
            }
        });

        pane.reload();
        refreshStatus();
    }

    private void wireNavigation() {
        personaButton.setOnClickListener(v -> startActivity(new Intent(this, PersonaActivity.class)));
        searchButton.setOnClickListener(v -> startActivity(new Intent(this, SearchActivity.class)));
        exportButton.setOnClickListener(v -> startActivity(new Intent(this, ExportActivity.class)));
        quickPromptsButton.setOnClickListener(v -> startActivity(new Intent(this, QuickPromptsActivity.class)));
    }

    private void restoreTransientState(Bundle savedInstanceState) {
        SharedPreferences prefs = getSharedPreferences("nexa", MODE_PRIVATE);
        if (savedInstanceState != null) {
            String draft = savedInstanceState.getString(STATE_KEY_DRAFT);
            if (draft != null) {
                composer.setText(draft);
                composer.setSelection(composer.getText().length());
                return;
            }
        }
        String model = prefs.getString("model", null);
        if (model != null) {
            pane.setModel(model);
        }
        pendingJobId = prefs.getString("pendingJobId", null);
        if (pendingJobId != null && !pendingJobId.isEmpty()) {
            jobFlow.resume(pendingJobId);
        }
    }

    @Override
    protected void onSaveInstanceState(@NonNull Bundle outState) {
        super.onSaveInstanceState(outState);
        outState.putString(STATE_KEY_DRAFT, composer.getText().toString());
        outState.putString(STATE_KEY_MODEL, pane.model());
        if (pendingJobId != null) {
            outState.putString(STATE_KEY_PENDING, pendingJobId);
        }
    }

    @Override
    protected void onDestroy() {
        if (pendingDialog != null && pendingDialog.isShowing()) {
            pendingDialog.dismiss();
        }
        executor.shutdownNow();
        pane.detach();
        state.close();
        super.onDestroy();
    }

    @Override
    protected void onResume() {
        super.onResume();
        jobFlow.refresh();
    }

    private void updateSendEnabled() {
        sendButton.setEnabled(!sending && composer.getText().toString().trim().length() > 0);
    }

    private void attemptSend() {
        if (sending) {
            return;
        }
        String text = composer.getText().toString().trim();
        if (text.isEmpty()) {
            return;
        }
        sending = true;
        updateSendEnabled();
        composer.setText("");
        pane.setModel(pane.model());
        statusView.setText(R.string.sending);

        ChatHistory.Message user = new ChatHistory.Message(
                ChatHistory.Role.USER, text, System.currentTimeMillis(), null);
        ChatHistory.Message pending = new ChatHistory.Message(
                ChatHistory.Role.ASSISTANT, "", System.currentTimeMillis(), ChatHistory.Status.PENDING);

        executor.execute(() -> {
            try {
                long userRow = state.append(user);
                long pendingRow = state.append(pending);
                runOnUiThread(() -> {
                    pane.append(new ChatHistory.Message(userRow, user.role(), user.text(),
                            user.timestamp(), ChatHistory.Status.DELIVERED));
                    pane.append(new ChatHistory.Message(pendingRow, pending.role(), pending.text(),
                            pending.timestamp(), ChatHistory.Status.PENDING));
                    scrollToBottom(true);
                });

                ChatGateway.Result result = gateway.send(text, pane.model(), pane.personaId());
                if (result.jobId() != null) {
                    runOnUiThread(() -> jobFlow.track(result.jobId(), pendingRow, userRow));
                    return;
                }
                finishInline(result, pendingRow, userRow);
            } catch (IOException e) {
                failSend("network", e.getMessage());
            } catch (JSONException e) {
                failSend("protocol", e.getMessage());
            } catch (RuntimeException e) {
                failSend("runtime", e.getMessage());
            }
        });
    }

    private void finishInline(ChatGateway.Result result, long pendingRow, long userRow) throws JSONException {
        ChatHistory.Status status = result.ok() ? ChatHistory.Status.DELIVERED : ChatHistory.Status.FAILED;
        String error = result.ok() ? null : result.error();
        state.replace(pendingRow, new ChatHistory.Message(ChatHistory.Role.ASSISTANT,
                result.text(), System.currentTimeMillis(), status));
        if (!result.ok()) {
            state.markFailed(userRow, error);
        }
        runOnUiThread(() -> {
            pane.refreshLast(result.text(), status);
            sending = false;
            updateSendEnabled();
            refreshStatus();
            if (!result.ok()) {
                showError(result.error());
            }
        });
    }

    private void failSend(String kind, String detail) {
        runOnUiThread(() -> {
            sending = false;
            updateSendEnabled();
            showError(getString(R.string.error_prefix, kind, detail == null ? "unknown" : detail));
            refreshStatus();
        });
    }

    private void chooseModel() {
        executor.execute(() -> {
            List<String> models;
            try {
                models = gateway.models();
            } catch (IOException | JSONException | RuntimeException e) {
                runOnUiThread(() -> showError(getString(R.string.error_prefix, "catalog", e.getMessage())));
                return;
            }
            runOnUiThread(() -> {
                if (models.isEmpty()) {
                    showError(getString(R.string.no_models));
                    return;
                }
                String current = pane.model();
                String[] labels = models.toArray(new String[0]);
                int selected = Math.max(0, indexOf(labels, current));
                pendingDialog = new AlertDialog.Builder(this)
                        .setTitle(R.string.choose_model)
                        .setSingleChoiceItems(labels, selected, null)
                        .setPositiveButton(android.R.string.ok, (d, w) -> {
                            int checked = ((AlertDialog) d).getListView().getCheckedItemPosition();
                            if (checked >= 0 && checked < labels.length) {
                                pane.setModel(labels[checked]);
                                getSharedPreferences("nexa", MODE_PRIVATE).edit()
                                        .putString("model", labels[checked]).apply();
                            }
                        })
                        .setNegativeButton(android.R.string.cancel, null)
                        .show();
            });
        });
    }

    private static int indexOf(String[] values, String value) {
        for (int i = 0; i < values.length; i++) {
            if (values[i].equals(value)) {
                return i;
            }
        }
        return -1;
    }

    private void confirmNewChat() {
        new AlertDialog.Builder(this)
                .setTitle(R.string.new_chat_title)
                .setMessage(R.string.new_chat_message)
                .setPositiveButton(R.string.new_chat_confirm, (d, w) -> executor.execute(() -> {
                    state.archiveAll();
                    runOnUiThread(() -> {
                        pane.replace(new ArrayList<>());
                        composer.setText("");
                        refreshStatus();
                    });
                }))
                .setNegativeButton(android.R.string.cancel, null)
                .show();
    }

    private void refreshStatus() {
        runOnUiThread(() -> {
            if (pane.isEmpty()) {
                conversationTitle.setText(R.string.chat_empty_title);
            } else {
                conversationTitle.setText(pane.conversationTitle());
            }
            statusView.setText(R.string.ready);
        });
    }

    private void showError(String message) {
        statusView.setText(message);
    }

    private void scrollToBottom(boolean force) {
        if (!pane.isFollowing() && !force) {
            return;
        }
        scroll.post(() -> scroll.fullScroll(View.FOCUS_DOWN));
    }

    public void retry(@NonNull ChatHistory.Message message) {
        if (sending) {
            return;
        }
        composer.setText(message.text());
        attemptSend();
    }
}
