package engine

import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.atomic.AtomicInteger

/** Status task. Semua transisi melewati [AtomicTaskState] (validasi + monitor per task). */
enum class TaskStatus { PENDING, RUNNING, SUCCEEDED, FAILED, SKIPPED, CANCELLED }

/** Definisi task dari user. */
data class TaskDef(
    val id: String,
    val dependsOn: Set<String> = emptySet(),
    val maxAttempts: Int = 3,
    val timeoutMs: Long = 60_000L,
)

/** State satu task; bagian dari checkpoint. */
data class TaskRecord(
    val id: String,
    val dependsOn: Set<String>,
    val maxAttempts: Int,
    val timeoutMs: Long,
    val status: TaskStatus,
    val attempts: Int,
)

/** Hasil satu attempt. */
sealed class AttemptResult {
    data class Success(val output: String? = null) : AttemptResult()
    data class TransientFailure(val reason: String) : AttemptResult()
    data class PermanentFailure(val reason: String) : AttemptResult()
}

/**
 * Unit kerja user. Engine menjamin *at-least-once* execution: task RUNNING saat crash
 * di-replay. Implementasi wajib memakai [idempotencyKey] (stabil per task) agar efek
 * eksternal tidak duplikat; lihat [IdempotencyGuard] untuk pola & batas jaminannya.
 */
fun interface TaskAction {
    fun execute(taskId: String, idempotencyKey: String): String?
}

/** Error permanen: tidak di-retry. */
class PermanentTaskException(message: String, cause: Throwable? = null) : Exception(message, cause)

/** Error sementara: di-retry dengan exponential backoff + jitter. */
class TransientTaskException(message: String, cause: Throwable? = null) : Exception(message, cause)

/**
 * State mutable satu task. Thread-safe:
 * - monitor lock per-instance protecting status/attempts (TANPA lock global, TANPA lock
 *   ordering antar task -> secara struktural tidak ada deadlock antar-task);
 * - [transition] hanya berhasil dari status yang diizinkan, sehingga claim RUNNING bersifat
 *   first-writer-wins: dua worker tidak mungkin mengeksekusi task yang sama.
 */
class AtomicTaskState internal constructor(val record: TaskRecord) {
    private val lock = Any()
    private var _status: TaskStatus = record.status
    private var _attempts: Int = record.attempts
    private val versionRef = AtomicInteger(0)

    val status: TaskStatus get() = synchronized(lock) { _status }
    val attempts: Int get() = synchronized(lock) { _attempts }
    val version: Int get() = versionRef.get()

    /** CAS transisi status: false bila status saat ini tidak ada di [from] (duplikasi dicegah di sini). */
    fun transition(from: Set<TaskStatus>, to: TaskStatus): Boolean = synchronized(lock) {
        if (_status !in from) return false
        _status = to
        versionRef.incrementAndGet()
        true
    }

    fun markRunning(): Boolean = transition(setOf(TaskStatus.PENDING), TaskStatus.RUNNING)
    fun markSucceeded(): Boolean = transition(setOf(TaskStatus.RUNNING), TaskStatus.SUCCEEDED)
    fun markFailed(): Boolean = transition(setOf(TaskStatus.RUNNING), TaskStatus.FAILED)
    fun markCancelled(): Boolean = transition(setOf(TaskStatus.PENDING, TaskStatus.RUNNING), TaskStatus.CANCELLED)

    /** Increment attempts atomik; return nilai baru. */
    fun incrementAttempts(): Int = synchronized(lock) { _attempts++; versionRef.incrementAndGet(); _attempts }

    fun toRecord(): TaskRecord = synchronized(lock) { record.copy(status = _status, attempts = _attempts) }
}

/** Grafo dependensi tervalidasi + utilitas. */
class TaskGraph(defs: Collection<TaskDef>) {
    private val byId: Map<String, TaskDef>
    private val parentsOf: Map<String, Set<String>>
    private val childrenOf: Map<String, Set<String>>

    init {
        val dupes = defs.groupBy { it.id }.filterValues { it.size > 1 }.keys
        require(dupes.isEmpty()) { "Duplicate task id: $dupes" }
        byId = defs.associateBy { it.id }
        defs.forEach { d ->
            val missing = d.dependsOn - byId.keys
            require(missing.isEmpty()) { "Task '${d.id}' depends on unknown task(s): $missing" }
            require(d.id !in d.dependsOn) { "Task '${d.id}' depends on itself" }
        }
        parentsOf = byId.mapValues { it.value.dependsOn }
        val children = LinkedHashMap<String, MutableSet<String>>()
        byId.keys.forEach { children[it] = LinkedHashSet() }
        defs.forEach { d -> for (p in d.dependsOn) children.getValue(p).add(d.id) }
        childrenOf = children.mapValues { it.value.toSet() }
    }

    val size: Int get() = byId.size
    fun taskIds(): Set<String> = byId.keys
    fun def(id: String): TaskDef = byId.getValue(id)
    fun parents(id: String): Set<String> = parentsOf.getValue(id)
    fun children(id: String): Set<String> = childrenOf.getValue(id)

    /** Kahn topological sort, O(V+E). Lempar [CyclicDependencyException] bila ada siklus. */
    fun topoOrder(): List<String> {
        val indegree = LinkedHashMap<String, Int>()
        byId.keys.forEach { indegree[it] = parentsOf.getValue(it).size }
        val queue = ArrayDeque(indegree.filterValues { it == 0 }.keys.sorted())
        val order = ArrayList<String>(byId.size)
        while (queue.isNotEmpty()) {
            val n = queue.removeFirst()
            order.add(n)
            for (c in childrenOf.getValue(n).sorted()) {
                val left = indegree.getValue(c) - 1
                indegree[c] = left
                if (left == 0) queue.addLast(c)
            }
        }
        if (order.size != byId.size) {
            val stuck = indegree.filterValues { it > 0 }.keys.sorted()
            throw CyclicDependencyException("Circular dependency among: $stuck")
        }
        return order
    }

    fun assertAcyclic() { topoOrder() }
}

class CyclicDependencyException(message: String) : IllegalStateException(message)

/**
 * Registry task hidup: satu sumber kebenaran status runtime.
 * Mutasi status per-task lewat [AtomicTaskState]; struktur map-nya immutable setelah init
 * (recovery memakai replace-at-once sebelum start, bukan saat berjalan).
 */
class TaskRegistry(private val graph: TaskGraph) {
    private val states: ConcurrentHashMapView = ConcurrentHashMapView()

    init {
        graph.taskIds().forEach { id ->
            val d = graph.def(id)
            states.put(id, AtomicTaskState(TaskRecord(id, d.dependsOn, d.maxAttempts, d.timeoutMs, TaskStatus.PENDING, 0)))
        }
    }

    val size: Int get() = states.size
    fun all(): Collection<AtomicTaskState> = states.values()
    fun get(id: String): AtomicTaskState? = states[id]

    /** Replace-at-once untuk recovery (dipanggil sebelum engine start, single-threaded). */
    fun replaceAll(records: List<TaskRecord>) {
        require(records.map { it.id }.toSet() == graph.taskIds()) { "Checkpoint tidak cocok dengan graph" }
        states.clear()
        for (r in records) {
            require(graph.def(r.id).dependsOn == r.dependsOn) { "Definisi task '${r.id}' berubah sejak checkpoint" }
            states[r.id] = AtomicTaskState(r)
        }
    }

    /** Timpa satu record (dipakai recovery sebelum engine start). */
    fun overwrite(id: String, record: TaskRecord) {
        require(id in graph.taskIds()) { "Task tidak dikenal: $id" }
        states[id] = AtomicTaskState(record)
    }

    fun snapshotRecords(): List<TaskRecord> = states.values().map { it.toRecord() }
    fun statuses(): Map<String, TaskStatus> = states.entries().associate { (k, v) -> k to v.status }
}

/** Wrapper map kecil agar Model.kt tidak bergantung pada import ConcurrentHashMap di banyak tempat. */
internal class ConcurrentHashMapView {
    private val m = java.util.concurrent.ConcurrentHashMap<String, AtomicTaskState>()
    val size: Int get() = m.size
    operator fun get(k: String): AtomicTaskState? = m[k]
    operator fun set(k: String, v: AtomicTaskState) { m[k] = v }
    fun put(k: String, v: AtomicTaskState): AtomicTaskState? = m.put(k, v)
    fun values(): Collection<AtomicTaskState> = m.values
    fun entries(): Set<Map.Entry<String, AtomicTaskState>> = m.entries
    fun clear() = m.clear()
}

/** Statistik engine (thread-safe). */
class EngineStats {
    val tasksStarted = AtomicInteger(0)
    val tasksSucceeded = AtomicInteger(0)
    val tasksFailed = AtomicInteger(0)
    val tasksSkipped = AtomicInteger(0)
    val tasksCancelled = AtomicInteger(0)
    val retries = AtomicInteger(0)
    val checkpointSaves = AtomicInteger(0)

    fun summary(): String =
        "started=${tasksStarted.get()} success=${tasksSucceeded.get()} failed=${tasksFailed.get()} " +
            "skipped=${tasksSkipped.get()} cancelled=${tasksCancelled.get()} " +
            "retries=${retries.get()} checkpoints=${checkpointSaves.get()}"
}

/** Observer event sederhana. */
class TaskEvents {
    private val listeners = CopyOnWriteArrayList<(String, TaskStatus) -> Unit>()
    fun subscribe(l: (String, TaskStatus) -> Unit) { listeners.add(l) }
    fun emit(taskId: String, status: TaskStatus) { for (l in listeners) l(taskId, status) }
}