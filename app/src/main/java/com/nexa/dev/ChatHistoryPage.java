import android.content.Context;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** RecyclerView source backed by a bounded viewport, not a bounded archive. */
final class ChatHistoryPage {
    private final ChatHistory history;
    private final String sessionId;
    private final List<ChatArchive.Message> rows = new ArrayList<>();
    private int before;
    private boolean more = true;

    ChatHistoryPage(Context context, String sessionId) throws JSONException {
        history = new ChatHistory(context);
        this.sessionId = sessionId;
        load();
    }
    private void load() throws JSONException {
        List<ChatArchive.Message> page = history.page(sessionId, before, ChatArchive.PAGE);
        if (page.isEmpty()) { more = false; return; }
        rows.addAll(0, page);
        before = (int) page.get(0).id;
        more = page.size() == ChatArchive.PAGE;
    }
    boolean hasEarlier() { return more; }
    void loadEarlier() throws JSONException { if (more) load(); }
    List<ChatArchive.Message> rows() { return rows; }
    JSONArray context() throws JSONException { return history.context(sessionId, ""); }
}
