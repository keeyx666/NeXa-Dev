import android.content.Context;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Adapter retaining ChatState's request-facing shape while the archive owns persistence. */
final class ChatHistory {
    private final ChatArchive archive;
    ChatHistory(Context context) { archive = new ChatArchive(context.getApplicationContext()); }
    ChatArchive archive() { return archive; }
    void close() { archive.close(); }
    ChatArchive.Session current() throws JSONException { return archive.current(); }
    List<ChatArchive.Session> sessions() { return archive.sessions(); }
    void select(String id) throws JSONException { archive.select(id); }
    void create() { archive.create(); }
    void draft(String value) throws JSONException { archive.draft(value); }
    ChatArchive.Message begin(String prompt) throws JSONException { return archive.begin(prompt); }
    void setJob(ChatArchive.Message message, String jobId) throws JSONException { archive.setJob(message, jobId); }
    ChatArchive.Message pending() throws JSONException { return archive.pending(); }
    void update(long id, String status, String text) throws JSONException { archive.update(id, status, text); }
    JSONArray context(String sessionId, String system) throws JSONException { return archive.context(sessionId, system); }
    List<ChatArchive.Message> page(String sessionId, int before, int limit) throws JSONException { return archive.messages(sessionId, before, limit); }
    void importLegacy(JSONObject root) throws JSONException { archive.recoverLegacy(root); }
}
