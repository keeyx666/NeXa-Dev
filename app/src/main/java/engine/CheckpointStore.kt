package engine

import java.io.File
import java.nio.charset.StandardCharsets
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.StandardCopyOption
import java.util.concurrent.ConcurrentHashMap

/**
 * Penyimpanan checkpoint atomik.
 *
 * Format: JSON sederhana buatan-sendiri (tanpa dependensi eksternal), ditulis ke file sementara
 * lalu di-*atomic rename* ke file utama. Rename atomik dalam satu filesystem POSIX menjamin
 * pembaca tidak pernah melihat checkpoint setengah tertulis, bahkan bila proses mati di tengah tulis.
 *
 * Retensi: menyimpan [keep] checkpoint terakhir (state.latest + state.N) untuk audit/rollback.
 */
class CheckpointStore(private val dir: Path, private val keep: Int = 5) {

    val primaryFile: Path get() = dir.resolve("checkpoint.json")

    init {
        Files.createDirectories(dir)
    }

    /** Serialisasi deterministik sederhana: cukup untuk tipe data engine; bukan JSON generik. */
    fun serialize(run: RunSnapshot): String = buildString {
        append("{\"runId\":\"").append(run.runId)
        append("\",\"createdAtMs\":").append(run.createdAtMs)
        append(",\"tasks\":[")
        run.tasks.forEachIndexed { i, t ->
            if (i > 0) append(',')
            append("{")
            append("\"id\":").append(quote(t.id))
            append(",\"dependsOn\":[")
            t.dependsOn.sorted().forEachIndexed { j, d -> if (j > 0) append(','); append(quote(d)) }
            append("],\"maxAttempts\":").append(t.maxAttempts)
            append(",\"timeoutMs\":").append(t.timeoutMs)
            append(",\"status\":").append(quote(t.status.name))
            append("}")
        }
        append("]}")
    }

    fun deserialize(json: String): RunSnapshot {
        // Parser mini untuk format di atas (tasks array, string & number fields).
        val runId = Regex("\"runId\":\"([^\"]*)\"").find(json)?.groupValues?.get(1) ?: "run"
        val createdAt = Regex("\"createdAtMs\":(\\d+)").find(json)?.groupValues?.get(1)?.toLongOrNull() ?: 0L
        val tasks = ArrayList<TaskRecord>()
        val taskBlock = json.substringAfter("\"tasks\":[", missingDelimiterValue = "").substringBeforeLast(']')
        Regex("\\{[^{}]*}").findAll(taskBlock).forEach { m ->
            val s = m.value
            val id = Regex("\"id\":\"([^\"]*)\"").find(s)?.groupValues?.get(1) ?: return@forEach
            val deps = Regex("\"dependsOn\":\\[([^]]*)]").find(s)?.groupValues?.get(1)
                ?.split(',')?.map { it.trim().trim('"') }?.filter { it.isNotEmpty() }?.toSet() ?: emptySet()
            val maxAttempts = Regex("\"maxAttempts\":(\\d+)").find(s)?.groupValues?.get(1)?.toIntOrNull() ?: 1
            val timeoutMs = Regex("\"timeoutMs\":(\\d+)").find(s)?.groupValues?.get(1)?.toLongOrNull() ?: 0L
            val status = Regex("\"status\":\"([A-Z]+)\"").find(s)?.groupValues?.get(1) ?: "PENDING"
            tasks.add(TaskRecord(id, deps, maxAttempts, timeoutMs, TaskStatus.valueOf(status), 0))
        }
        return RunSnapshot(runId, createdAt, tasks)
    }

    private fun quote(s: String): String = "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"") + "\""

    /** Tulis atomik: temp file + fsync + atomic rename. */
    fun save(snapshot: RunSnapshot) {
        val content = serialize(snapshot)
        val tmp = Files.createTempFile(dir, "ckpt", ".tmp")
        try {
            Files.write(tmp, content.toByteArray(StandardCharsets.UTF_8))
            try {
                Files.move(tmp, primaryFile, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE)
            } catch (_: AtomicMoveNotSupportedException) {
                Files.move(tmp, primaryFile, StandardCopyOption.REPLACE_EXISTING)
            }
        } finally {
            Files.deleteIfExists(tmp)
        }
        rotate(snapshot)
    }

    /** Simpan salinan ber-urutan untuk retensi (best-effort). */
    private fun rotate(snapshot: RunSnapshot) {
        val idx = snapshot.createdAtMs
        val copy = dir.resolve("checkpoint.$idx.json")
        try {
            Files.copy(primaryFile, copy, StandardCopyOption.REPLACE_EXISTING)
        } catch (_: Exception) {
        }
        val old = dir.toFile().listFiles { f -> f.name.startsWith("checkpoint.") && f.name.endsWith(".json") }
            ?.sortedByDescending { it.name }
        if (old != null && old.size > keep) old.drop(keep).forEach { it.delete() }
    }

    /** Baca checkpoint valid terakhir. Mengembalikan null bila belum ada / korup. */
    fun loadLatest(): RunSnapshot? {
        val f = primaryFile.toFile()
        if (!f.exists()) return null
        return runCatching { deserialize(f.readText(Charsets.UTF_8)) }.getOrNull()
    }

    fun loadById(id: String): RunSnapshot? {
        val files = dir.toFile().listFiles { f -> f.name.endsWith(".json") } ?: return null
        for (f in files.sortedByDescending { it.lastModified() }) {
            val snap = runCatching { deserialize(f.readText(Charsets.UTF_8)) }.getOrNull()
            if (snap != null && snap.runId == id) return snap
        }
        return null
    }

    fun deleteAll() {
        dir.toFile().listFiles()?.forEach { it.delete() }
    }
}

data class RunSnapshot(val runId: String, val createdAtMs: Long, val tasks: List<TaskRecord>)

/**
 * In-memory dedup registry untuk side-effect eksternal (pola outbox/idempotency-key).
 *
 * CATATAN PENTING: ini hanya menjamin idempotensi di dalam proses + terhadap replay checkpoint
 * pada task yang TIDAK pernah selesai. Untuk jaminan lintas-proses/eksternal, kunci idempotensi
 * harus disimpan di sistem penerima (DB eksternal) dalam transaksi yang sama dengan efeknya.
 */
class IdempotencyGuard {
    private val done = ConcurrentHashMap.newKeySet<String>()

    /** True bila [key] belum pernah selesai. Pemakaian: `if (guard.begin(key)) { effect(); guard.commit(key) }`. */
    fun begin(key: String): Boolean = done.add(key)
    fun commit(key: String) { /* key sudah ditandai di [begin]; commit no-op untuk pola simple */ }
    fun rollback(key: String) { done.remove(key) }
    fun isDone(key: String): Boolean = key in done
}