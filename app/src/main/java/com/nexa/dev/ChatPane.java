package com.nexa.dev;

import android.app.Activity;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.text.Editable;
import android.text.InputFilter;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.EditText;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONArray;

/** Native chat layout; all network and persistence decisions stay in the activity. */
final class ChatPane {
    static final int TEXT = 0xfff3f6f7, MUTED = 0xffb1bcc6, MINT = 0xff79e5c2, WARN = 0xffffbc93;
    private static final int BG = 0xff101317, SURFACE = 0xff191f26;
    final Activity host;
    final LinearLayout root;
    TextView notice;
    TextView speed;
    EditText composer;
    ChatTranscript transcript;

    ChatPane(Activity host) {
        this.host = host;
        root = column();
        root.setBackgroundColor(BG);
        root.setFocusableInTouchMode(true);
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            int left, right, top, bottom;
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets safe = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                left = safe.left; right = safe.right; top = safe.top; bottom = safe.bottom;
            } else {
                left = insets.getSystemWindowInsetLeft(); right = insets.getSystemWindowInsetRight();
                top = insets.getSystemWindowInsetTop(); bottom = insets.getSystemWindowInsetBottom();
            }
            int gutter = Math.max(dp(16), (host.getResources().getDisplayMetrics().widthPixels - left - right - dp(720)) / 2);
            view.setPadding(left + gutter, top + dp(8), right + gutter, bottom + dp(8));
            return insets;
        });
    }

    int dp(int n) { return Math.round(n * host.getResources().getDisplayMetrics().density); }

    LinearLayout column() {
        LinearLayout column = new LinearLayout(host);
        column.setOrientation(LinearLayout.VERTICAL);
        return column;
    }

    LinearLayout row(LinearLayout parent) {
        HorizontalScrollView scroll = new HorizontalScrollView(host);
        scroll.setHorizontalScrollBarEnabled(false);
        LinearLayout row = new LinearLayout(host);
        scroll.addView(row);
        parent.addView(scroll, new LinearLayout.LayoutParams(-1, -2));
        return row;
    }

    TextView text(LinearLayout parent, String value, int size, int color) {
        TextView label = new TextView(host);
        label.setText(value);
        label.setTextSize(size);
        label.setTextColor(color);
        label.setPadding(0, dp(3), 0, dp(3));
        parent.addView(label, new LinearLayout.LayoutParams(-1, -2));
        return label;
    }

    void title(String value, int size) {
        TextView label = text(root, value, size, TEXT);
        label.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        if (Build.VERSION.SDK_INT >= 28) label.setAccessibilityHeading(true);
    }

    void button(LinearLayout row, String title, boolean primary, boolean enabled, Runnable action) {
        Button button = new Button(host);
        button.setAllCaps(false);
        button.setText(title);
        button.setTextColor(primary && enabled ? BG : enabled ? TEXT : MUTED);
        button.setMinHeight(dp(48));
        button.setBackgroundTintList(android.content.res.ColorStateList.valueOf(primary && enabled ? MINT : SURFACE));
        button.setEnabled(enabled);
        button.setOnClickListener(view -> action.run());
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
        lp.setMarginEnd(dp(8));
        row.addView(button, lp);
    }

    void feedback(String message) {
        if (notice == null) {
            notice = text(root, "", 14, WARN);
            notice.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        }
        notice.setText(message);
        notice.setVisibility(message.isEmpty() ? View.GONE : View.VISIBLE);
    }

    /** Live token-rate line shown while a reply streams. */
    void speed(String message) {
        if (speed == null) {
            speed = text(root, "", 12, MUTED);
            speed.setSingleLine(true);
            speed.setEllipsize(android.text.TextUtils.TruncateAt.END);
            speed.setTypeface(Typeface.MONOSPACE);
        }
        if (!message.contentEquals(speed.getText())) speed.setText(message);
        speed.setVisibility(message.isEmpty() ? View.GONE : View.VISIBLE);
    }

    void history(JSONArray items, boolean online) {
        if (items.length() == 0) {
            text(root, online ? "Mulai percakapan" : "Mulai dari draf lokal", 18, TEXT);
            text(root, online ? "Pesan dan konteks sesi akan dikirim ke gateway NeXa."
                    : "Catatan offline hanya disimpan di perangkat.", 14, MUTED);
        }
        transcript = new ChatTranscript(host);
        transcript.showSession(items);
        if (transcript.hasEarlier()) button(row(root), "Pesan lebih lama", false, true, transcript::loadEarlier);
        root.addView(transcript, new LinearLayout.LayoutParams(-1, 0, 1));
    }

    LinearLayout input(String draft, boolean enabled, Runnable changed) {
        LinearLayout box = column();
        box.setPadding(dp(10), dp(4), dp(10), dp(6));
        GradientDrawable background = new GradientDrawable();
        background.setColor(SURFACE);
        background.setCornerRadius(dp(16));
        box.setBackground(background);
        root.addView(box, new LinearLayout.LayoutParams(-1, -2));
        composer = new EditText(host);
        composer.setHint("Tulis pesan");
        composer.setTextColor(TEXT);
        composer.setHintTextColor(MUTED);
        composer.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        composer.setMinHeight(dp(48));
        composer.setMaxLines(host.getResources().getConfiguration().screenHeightDp < 480 ? 2 : 4);
        composer.setFilters(new InputFilter[]{new InputFilter.LengthFilter(ChatState.MAX_TEXT)});
        composer.setText(draft);
        composer.setEnabled(enabled);
        composer.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) { changed.run(); }
            @Override public void afterTextChanged(Editable text) {}
        });
        box.addView(composer, new LinearLayout.LayoutParams(-1, -2));
        return row(box);
    }

    void install() {
        host.setContentView(root);
        root.requestApplyInsets();
        root.requestFocus();
    }
}
