package com.nexa.dev;

import android.content.Context;
import android.graphics.Rect;
import android.graphics.drawable.GradientDrawable;
import android.view.View;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.TextView;
import androidx.recyclerview.widget.LinearLayoutManager;
import androidx.recyclerview.widget.RecyclerView;
import org.json.JSONArray;
import org.json.JSONObject;

/** Recycles message cards. The adapter exposes only the latest page until older rows are requested. */
final class ChatTranscript extends RecyclerView {
    private static final int PAGE = 40;
    private final LinearLayoutManager layout;
    private Messages messages;

    ChatTranscript(Context context) {
        super(context);
        layout = new LinearLayoutManager(context);
        layout.setStackFromEnd(true);
        setLayoutManager(layout);
        setItemAnimator(null);
        setClipToPadding(false);
        setPadding(0, dp(4), 0, dp(12));
    }

    void showSession(JSONArray items) {
        stopScroll();
        messages = new Messages(items);
        setAdapter(messages);
        jumpToLatest();
    }

    boolean hasEarlier() { return messages != null && messages.first > 0; }

    void loadEarlier() {
        if (!hasEarlier()) return;
        stopScroll();
        int position = layout.findFirstVisibleItemPosition();
        View anchor = position == NO_POSITION ? null : layout.findViewByPosition(position);
        Rect bounds = new Rect();
        if (anchor != null) layout.getDecoratedBoundsWithMargins(anchor, bounds);
        int added = Math.min(PAGE, messages.first);
        messages.first -= added;
        messages.notifyItemRangeInserted(0, added);
        if (anchor != null) layout.scrollToPositionWithOffset(position + added, bounds.top - getPaddingTop());
    }

    void appendFrom(int previousLength) {
        int added = messages.items.length() - previousLength;
        if (added > 0) messages.notifyItemRangeInserted(previousLength - messages.first, added);
        jumpToLatest();
    }

    void refreshMessage(int absoluteIndex) {
        int position = absoluteIndex - messages.first;
        if (position < 0 || position >= messages.getItemCount()) return;
        boolean follow = getScrollState() == SCROLL_STATE_IDLE && !canScrollVertically(1);
        messages.notifyItemChanged(position);
        if (follow) jumpToLatest();
    }

    private void jumpToLatest() {
        int size = messages.getItemCount();
        if (size > 0) layout.scrollToPosition(size - 1);
    }

    private int dp(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }

    private final class Messages extends Adapter<Card> {
        final JSONArray items;
        int first;
        Messages(JSONArray items) {
            this.items = items;
            first = Math.max(0, items.length() - PAGE);
            setHasStableIds(true);
        }
        private JSONObject item(int position) { return items.optJSONObject(first + position); }
        @Override public int getItemCount() { return items.length() - first; }
        @Override public long getItemId(int position) { return 1L + first + position; }
        @Override public int getItemViewType(int position) { return "user".equals(item(position).optString("role")) ? 1 : 0; }
        @Override public Card onCreateViewHolder(ViewGroup parent, int type) { return new Card(parent.getContext(), type == 1); }
        @Override public void onBindViewHolder(Card holder, int position) { holder.bind(item(position)); }
    }

    private final class Card extends ViewHolder {
        final TextView speaker, body;
        final boolean user;
        Card(Context context, boolean user) {
            super(new LinearLayout(context));
            this.user = user;
            LinearLayout outer = (LinearLayout) itemView;
            outer.setOrientation(LinearLayout.VERTICAL);
            outer.setLayoutParams(new RecyclerView.LayoutParams(-1, -2));
            LinearLayout bubble = new LinearLayout(context);
            bubble.setOrientation(LinearLayout.VERTICAL);
            bubble.setPadding(dp(14), dp(9), dp(14), dp(9));
            GradientDrawable background = new GradientDrawable();
            background.setColor(user ? 0xff19332e : 0xff191f26);
            background.setCornerRadius(dp(15));
            if (!user) background.setStroke(dp(1), 0xff34424a);
            bubble.setBackground(background);
            LinearLayout.LayoutParams margin = new LinearLayout.LayoutParams(-1, -2);
            margin.setMargins(user ? dp(24) : 0, dp(8), user ? 0 : dp(24), 0);
            outer.addView(bubble, margin);
            speaker = text(bubble, 13);
            body = text(bubble, 16);
            body.setTextColor(0xfff3f6f7);
            body.setTextIsSelectable(true);
        }
        private TextView text(LinearLayout host, int size) {
            TextView text = new TextView(host.getContext());
            text.setTextSize(size);
            text.setPadding(0, dp(3), 0, dp(3));
            text.setLineSpacing(dp(2), 1f);
            host.addView(text, new LinearLayout.LayoutParams(-1, -2));
            return text;
        }
        void bind(JSONObject item) {
            String title = user ? "Anda" : "NeXa";
            String status = item.optString("status");
            String text = item.optString("text");
            String empty = "";
            switch (status) {
                case "pending": title += " · menerima"; empty = "Menunggu balasan…"; break;
                case "interrupted": title += " · terputus"; empty = "Tidak ada balasan yang tersimpan."; break;
                case "error": title += " · gagal"; empty = "Tidak ada balasan dari gateway."; break;
                default: break;
            }
            speaker.setText(title);
            speaker.setTextColor("interrupted".equals(status) || "error".equals(status) ? 0xffffbc93 : 0xff79e5c2);
            String displayed = text.isEmpty() ? empty : text;
            if (!displayed.contentEquals(body.getText())) body.setText(displayed);
        }
    }
}
