package engine

import java.io.File
import java.nio.file.Path
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicLong

/** Konfigurasi engine. */
data class EngineConfig(
    val parallelism: Int = Runtime.getRuntime().availableProcessors().coerceAtLeast(2),
    val baseBackoffMs: Long = 50L,
    val maxBackoffMs: Long = 5_000L,
    val backoffFactor: Double = 2.0,
    val backoffJitterRatio: Double = 0.2,
    val timeoutMs: Long = 60_000L,
)

/** Hasil akhir satu task setelah seluruh attempt selesai. */
data class TaskOutcome(val taskId: String, val status: TaskStatus, val attempts: Int, val error: String? = null)

/** Hasil satu run engine. */
data class RunResult(
    val status: RunStatus,
    val outcomes: Map<String, TaskOutcome>,
    val durationMs: Long,
    val statsSummary: String,
)

enum class RunStatus { COMPLETED, PARTIALLY_FAILED, CANCELLED, REJECTED_CYCLIC, FAILED_TO_START }

/**
 * Persistent Agent Execution Engine.
 *
 * Arsitektur:
 * - TaskRegistry: state per task, transisi CAS thread-safe (satu monitor per task; tidak ada lock
 *   global di jalur panas, tidak ada lock ordering problem -> tidak bisa deadlock antar-task).
 * - Scheduler: antrean task yang deps-nya sudah SUCCEEDED, di-*claim* worker via CAS.
 * - Worker pool: N thread, satu task per worker pada satu waktu; timeout per task di-enforce
 *   oleh worker yang tidak pernah membatalkan interrupt job-nya sendiri.
 * - Checkpoint: disimpan atomic (temp + rename) setiap [CheckpointPolicy] terpicu, memuat
 *   snapshot seluruh status task. Recovery membaca checkpoint dan me-replay task RUNNING/PENDING.
 * - Shutdown: [shutdown] = stop menerima task baru + batalkan antrian + tunggu worker idle;
 *   [cancelAll] menandai CANCELLED dan menghentikan pekerjaan sesegera mungkin.
 */
class AgentEngine(
    private val config: EngineConfig = EngineConfig(),
    private val checkpoint: CheckpointStore? = null,
    private val events: TaskEvents = TaskEvents(),
) {
    private val stats = EngineStats()
    private val outcomes = ConcurrentHashMap<String, TaskOutcome>()
    private val idempotency = IdempotencyGuard()

    private val started = AtomicBoolean(false)
    private val shutdownRequested = AtomicBoolean(false)
    private val globalCancel = AtomicBoolean(false)
    private val generation = AtomicInteger(0)

    private lateinit var graph: TaskGraph
    private lateinit var registry: TaskRegistry
    private val readyQueue = ConcurrentLinkedQueue<String>()
    private val inflight = ConcurrentHashMap<String, WorkerHandle>()
    private val activeWorkers = AtomicInteger(0)
    private val runLatch = CountDownLatch(1)
    private val runStartMs = AtomicLong(0)

    // --- worker thread & job ---
    private class WorkerHandle(
        val taskId: String,
        val thread: Thread,
        val cancelFlag: AtomicBoolean = AtomicBoolean(false),
        val finished: CountDownLatch = CountDownLatch(1),
    )

    private val workers = java.util.concurrent.CopyOnWriteArrayList<WorkerHandle>()

    /** Siapkan graph & registry dari definisi task. Gagal cepat bila ada siklus/dependensi invalid. */
    fun prepare(defs: Collection<TaskDef>) {
        check(!started.get()) { "Engine sudah pernah start" }
        val g = TaskGraph(defs)
        try {
            g.assertAcyclic()
        } catch (e: CyclicDependencyException) {
            throw e
        }
        graph = g
        registry = TaskRegistry(g)
    }

    /** Muat state dari checkpoint (harus dipanggil sebelum [start], setelah [prepare]). */
    fun restoreFrom(snapshot: RunSnapshot) {
        check(!started.get()) { "Tidak bisa restore setelah start" }
        check(snapshot.tasks.map { it.id }.toSet() == graph.taskIds()) {
            "Checkpoint tidak cocok dengan graph saat ini"
        }
        for (t in snapshot.tasks) {
            // Task yang sedang RUNNING saat crash: treat sebagai PENDING agar di-replay (at-least-once).
            val st = when (t.status) {
                TaskStatus.RUNNING -> TaskStatus.PENDING
                else -> t.status
            }
            registry.overwrite(t.id, t.copy(status = st))
        }
        // Task yang gagal permanen tidak diulang.
    }

    private fun seedReady() {
        registry.all().forEach { s ->
            if (s.status == TaskStatus.PENDING && graph.parents(s.record.id).all { p ->
                    registry.get(p)!!.status == TaskStatus.SUCCEEDED
                }
            ) {
                readyQueue.add(s.record.id)
            }
        }
    }

    /** Jalankan seluruh graph secara-blocking sampai selesai/batal/gagal. */
    fun start(action: TaskAction): RunResult {
        check(::graph.isInitialized) { "Panggil prepare() dulu" }
        check(started.compareAndSet(false, true)) { "Engine hanya bisa start sekali" }
        check(registry.all().any { it.status == TaskStatus.PENDING }) { "Tidak ada task PENDING" }

        val nWorkers = config.parallelism.coerceAtMost(graph.size.coerceAtLeast(1))
        runStartMs.set(System.currentTimeMillis())
        seedReady()

        repeat(nWorkers) { i ->
            val t = Thread({ workerLoop(action) }, "agent-worker-$i")
            t.isDaemon = true
            t.start()
        }
        runLatch.await()
        return buildResult()
    }

    /** Jalankan async; kembalikan handle yang bisa di-[await]/[cancel]. */
    fun startAsync(action: TaskAction): RunHandle {
        val result = java.util.concurrent.CompletableFuture<RunResult>()
        val th = Thread({
            try {
                result.complete(start(action))
            } catch (t: Throwable) {
                result.completeExceptionally(t)
            }
        }, "agent-run")
        th.isDaemon = true
        th.start()
        return RunHandle(th, result)
    }

    class RunHandle internal constructor(
        private val thread: Thread,
        private val future: java.util.concurrent.CompletableFuture<RunResult>,
    ) {
        fun await(timeoutMs: Long = Long.MAX_VALUE): RunResult =
            future.get(timeoutMs, TimeUnit.MILLISECONDS)
        fun cancel() { /* handled by engine.cancelAll */ }
    }

    /**
     * Loop worker: ambil task dari readyQueue, claim via CAS, eksekusi dengan timeout,
     * propagate ke anak-anak, lalu pancing checkpoint.
     */
    private fun workerLoop(action: TaskAction) {
        while (true) {
            if (globalCancel.get() || shutdownRequested.get()) break
            val polled = readyQueue.poll()
            if (polled == null) {
                if (activeWorkers.get() == 0 && readyQueue.isEmpty() && allSettled()) break
                sleepQuiet(2)
                continue
            }
            val taskId = polled
            val state = registry.get(taskId) ?: continue
            if (!state.markRunning()) continue // sudah diambil thread lain / sudah final
            val handle = WorkerHandle(taskId, Thread.currentThread())
            workers.add(handle)
            inflight.put(taskId, handle)
            activeWorkers.incrementAndGet()
            stats.tasksStarted.incrementAndGet()
            try {
                val outcome = executeWithRetry(taskId, state, action, handle)
                outcomes[taskId] = outcome
                when (outcome.status) {
                    TaskStatus.SUCCEEDED -> {
                        stats.tasksSucceeded.incrementAndGet()
                        events.emit(taskId, TaskStatus.SUCCEEDED)
                        propagateChildren(taskId)
                        maybeCheckpoint()
                    }
                    TaskStatus.CANCELLED -> {
                        stats.tasksCancelled.incrementAndGet()
                        events.emit(taskId, TaskStatus.CANCELLED)
                        maybeCheckpoint()
                    }
                    else -> {
                        stats.tasksFailed.incrementAndGet()
                        events.emit(taskId, TaskStatus.FAILED)
                        // dependensinya gagal -> tandai anak sebagai SKIPPED agar run bisa selesai
                        skipDescendants(taskId)
                        maybeCheckpoint()
                    }
                }
            } finally {
                workers.remove(handle)
                inflight.remove(taskId)
                handle.finished.countDown()
                activeWorkers.decrementAndGet()
            }
        }
        if (activeWorkers.get() == 0 && allSettled()) runLatch.countDown()
    }

    private fun executeWithRetry(taskId: String, state: AtomicTaskState, action: TaskAction, handle: WorkerHandle): TaskOutcome {
        val def = graph.def(taskId)
        val maxAttempts = def.maxAttempts.coerceAtLeast(1)
        var lastError: String? = null
        while (state.attempts < maxAttempts) {
            if (globalCancel.get() || handle.cancelFlag.get()) {
                state.markCancelled()
                return TaskOutcome(taskId, TaskStatus.CANCELLED, state.attempts, "cancelled")
            }
            val attemptNo = state.incrementAttempts()
            val key = idempotencyKey(taskId)
            val result = try {
                invokeWithTimeout(action, taskId, key, def.timeoutMs, handle)
            } catch (e: TimeoutException) {
                AttemptResult.TransientFailure("timeout after ${def.timeoutMs}ms")
            } catch (e: PermanentTaskException) {
                AttemptResult.PermanentFailure(e.message ?: "permanent")
            } catch (e: TransientTaskException) {
                AttemptResult.TransientFailure(e.message ?: "transient")
            } catch (e: Throwable) {
                AttemptResult.PermanentFailure("${e::class.simpleName}: ${e.message}")
            }

            when (result) {
                is AttemptResult.Success -> {
                    if (state.markSucceeded()) {
                        return TaskOutcome(taskId, TaskStatus.SUCCEEDED, attemptNo)
                    }
                    // status sudah berubah (mis. cancel) -> jangan timpa
                    return TaskOutcome(taskId, state.status, attemptNo)
                }
                is AttemptResult.TransientFailure -> {
                    lastError = result.reason
                    stats.retries.incrementAndGet()
                    val backoff = backoffDelay(attemptNo)
                    if (!sleepWithCancel(backoff, handle)) {
                        state.markCancelled()
                        return TaskOutcome(taskId, TaskStatus.CANCELLED, attemptNo, "cancelled during backoff")
                    }
                }
                is AttemptResult.PermanentFailure -> {
                    lastError = result.reason
                    if (state.markFailed()) {
                        return TaskOutcome(taskId, TaskStatus.FAILED, attemptNo, lastError)
                    }
                    return TaskOutcome(taskId, state.status, attemptNo, lastError)
                }
            }
        }
        // attempts habis
        if (state.markFailed()) return TaskOutcome(taskId, TaskStatus.FAILED, state.attempts, lastError ?: "exhausted")
        return TaskOutcome(taskId, state.status, state.attempts, lastError)
    }

    private class TimeoutException(msg: String) : Exception(msg)

    private fun invokeWithTimeout(
        action: TaskAction, taskId: String, key: String, timeoutMs: Long, handle: WorkerHandle,
    ): AttemptResult {
        if (timeoutMs <= 0) return runAction(action, taskId, key)
        // Worker thread sendiri yang menjalankan job; timeout di-enforce dengan interrupt job thread
        // melalui flag kooperatif + batas waktu polling. Job user dipanggil langsung (tanpa thread
        // tambahan) agar tidak ada thread yang bocor; bila job responsif-interupt, interrupt dipakai.
        val deadline = System.currentTimeMillis() + timeoutMs
        val resultBox = arrayOfNulls<Any>(1)
        val done = CountDownLatch(1)
        val jobThread = Thread.currentThread()
        val timedOut = AtomicBoolean(false)
        val watcher = Thread({
            val remain = deadline - System.currentTimeMillis()
            if (remain > 0) {
                try {
                    if (!done.await(remain, TimeUnit.MILLISECONDS)) {
                        timedOut.set(true)
                        handle.cancelFlag.set(true)
                        runCatching { jobThread.interrupt() }
                    }
                } catch (_: InterruptedException) {
                }
            }
        }, "timeout-watch-$taskId")
        watcher.isDaemon = true
        watcher.start()
        try {
            val out = try {
                action.execute(taskId, key)
            } catch (e: Throwable) {
                Thread.interrupted() // bersihkan interrupt dari watcher
                throw e
            }
            resultBox[0] = out
            return AttemptResult.Success(out)
        } catch (e: PermanentTaskException) {
            throw e
        } catch (e: TransientTaskException) {
            throw e
        } catch (e: Throwable) {
            if (timedOut.get() || handle.cancelFlag.get()) throw TimeoutException("task timeout")
            if (e is InterruptedException) throw TimeoutException("task timeout")
            throw e
        } finally {
            done.countDown()
            Thread.interrupted()
            watcher.join(50)
        }
    }

    private fun runAction(action: TaskAction, taskId: String, key: String): AttemptResult {
        val out = action.execute(taskId, key)
        return AttemptResult.Success(out)
    }

    private fun idempotencyKey(taskId: String): String {
        // Stabil per task: replay setelah crash menghasilkan kunci sama -> deduplikasi eksternal.
        return "task:$taskId"
    }

    private fun backoffDelay(attemptNo: Int): Long {
        val exp = config.baseBackoffMs * Math.pow(config.backoffFactor, (attemptNo - 1).toDouble())
        val capped = exp.coerceAtMost(config.maxBackoffMs.toDouble()).toLong()
        val jitter = (capped * config.backoffJitterRatio).toLong()
        return capped + if (jitter > 0) Random.nextLong(jitter + 1) else 0L
    }

    private fun sleepWithCancel(ms: Long, handle: WorkerHandle): Boolean {
        val deadline = System.currentTimeMillis() + ms
        while (System.currentTimeMillis() < deadline) {
            if (globalCancel.get() || handle.cancelFlag.get()) return false
            sleepQuiet(5)
        }
        return !(globalCancel.get() || handle.cancelFlag.get())
    }

    private fun propagateChildren(parentId: String) {
        for (childId in graph.children(parentId)) {
            val cs = registry.get(childId) ?: continue
            val ready = graph.parents(childId).all { p -> registry.get(p)!!.status == TaskStatus.SUCCEEDED }
            if (ready && cs.status == TaskStatus.PENDING) {
                if (readyQueue.offer(childId)) { /* enqueue once */ }
            }
        }
    }

    private fun skipDescendants(failedId: String) {
        val stack = ArrayDeque(graph.children(failedId))
        while (stack.isNotEmpty()) {
            val id = stack.removeLast()
            val s = registry.get(id) ?: continue
            if (s.transition(setOf(TaskStatus.PENDING), TaskStatus.SKIPPED)) {
                stats.tasksCancelled.incrementAndGet()
                stack.addAll(graph.children(id))
            }
        }
    }

    /** Cek semua task sudah final (tidak ada PENDING/RUNNING yang mungkin muncul lagi). */
    private fun allSettled(): Boolean =
        registry.all().all { it.status != TaskStatus.PENDING && it.status != TaskStatus.RUNNING } &&
            inflight.isEmpty() && readyQueue.isEmpty()

    private fun buildResult(): RunResult {
        val outs = outcomes.toMap()
        val statuses = registry.statuses()
        val full = statuses.map { (k, v) ->
            k to (outs[k] ?: TaskOutcome(k, v, registry.get(k)?.attempts ?: 0))
        }.toMap()
        val status = when {
            globalCancel.get() && full.values.any { it.status == TaskStatus.CANCELLED } -> RunStatus.CANCELLED
            full.values.all { it.status == TaskStatus.SUCCEEDED } -> RunStatus.COMPLETED
            full.values.any { it.status == TaskStatus.FAILED } -> RunStatus.PARTIALLY_FAILED
            full.values.all { it.status == TaskStatus.CANCELLED || it.status == TaskStatus.SKIPPED } -> RunStatus.CANCELLED
            else -> RunStatus.PARTIALLY_FAILED
        }
        return RunResult(status, full, System.currentTimeMillis() - runStartMs.get(), stats.summary())
    }

    // ------------------- Checkpoint -------------------

    private val lastCheckpointMs = AtomicLong(0)
    private val checkpointLock = Any()

    private fun maybeCheckpoint(force: Boolean = false) {
        val ck = checkpoint ?: return
        if (!force && System.currentTimeMillis() - lastCheckpointMs.get() < 20) return
        synchronized(checkpointLock) {
            if (!force && System.currentTimeMillis() - lastCheckpointMs.get() < 20) return
            val snap = RunSnapshot(
                runId = "run",
                createdAtMs = System.currentTimeMillis(),
                tasks = registry.snapshotRecords(),
            )
            ck.save(snap)
            lastCheckpointMs.set(System.currentTimeMillis())
            stats.checkpointSaves.incrementAndGet()
        }
    }

    /** Paksa checkpoint sekarang (dipanggil juga saat shutdown). */
    fun checkpointNow() = maybeCheckpoint(force = true)

    // ------------------- Cancellation & Shutdown -------------------

    /** Batalkan seluruh run: task PENDING/RUNNING -> CANCELLED, worker berhenti, latch dilepas. */
    fun cancelAll() {
        globalCancel.set(true)
        registry.all().forEach { it.markCancelled() }
        readyQueue.clear()
        workers.forEach { it.cancelFlag.set(true) }
        // tunggu worker selesai (bounded)
        val deadline = System.currentTimeMillis() + 10_000
        while (activeWorkers.get() > 0 && System.currentTimeMillis() < deadline) sleepQuiet(5)
        runLatch.countDown()
    }

    /**
     * Graceful shutdown: berhenti menerima pekerjaan baru, biarkan task RUNNING selesai,
     * checkpoint, lalu lepas latch. Beda dengan [cancelAll]: tidak membatalkan yang berjalan.
     */
    fun shutdown() {
        shutdownRequested.set(true)
        // tunggu antrian kosong & worker idle (bounded 10s)
        val deadline = System.currentTimeMillis() + 10_000
        while ((activeWorkers.get() > 0 || readyQueue.isNotEmpty()) && System.currentTimeMillis() < deadline) {
            sleepQuiet(10)
        }
        maybeCheckpoint(force = true)
        runLatch.countDown()
    }

    fun isShutdown(): Boolean = shutdownRequested.get() || globalCancel.get()

    fun statsSummary(): String = stats.summary()
    fun statuses(): Map<String, TaskStatus> = if (::registry.isInitialized) registry.statuses() else emptyMap()
    fun outcomes(): Map<String, TaskOutcome> = outcomes.toMap()
}

private object Random {
    private val r = java.util.concurrent.ThreadLocalRandom.current()
    fun nextLong(bound: Long): Long = r.nextLong(bound)
}

private fun sleepQuiet(ms: Long) {
    try { Thread.sleep(ms) } catch (_: InterruptedException) { Thread.currentThread().interrupt() }
}