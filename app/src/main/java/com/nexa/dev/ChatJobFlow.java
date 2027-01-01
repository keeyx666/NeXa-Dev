package com.nexa.dev;

import java.io.IOException;
import java.util.function.Consumer;
import org.json.JSONException;
import org.json.JSONObject;

/** Foreground job handling: one explicit mutation at most, then read-only polling. */
final class ChatJobFlow {
    interface Request { JSONObject send() throws IOException, JSONException; }

    static final class Outcome {
        final String status, text, notice;
        final boolean expired;
        Outcome(String status, String text, String notice, boolean expired) {
            this.status = status;
            this.text = text;
            this.notice = notice;
            this.expired = expired;
        }
    }

    private static Outcome pending(String notice) { return new Outcome(null, "", notice, false); }
    private static Outcome error(String notice) { return new Outcome("error", "", notice, false); }

    static Outcome execute(String id, Request submit, Request fetch, Request cancel, Consumer<String> progress) {
        boolean submitting = submit != null;
        long started = System.nanoTime();
        try {
            JSONObject row = (submitting ? submit : cancel != null ? cancel : fetch).send();
            submitting = false;
            String previous = "";
            while (true) {
                if (!id.equals(row.opt("id"))) throw new JSONException("Unexpected job id");
                String status = row.optString("status");
                switch (status) {
                    case "succeeded":
                        Object value = row.opt("result");
                        if (!(value instanceof String) || ((String) value).trim().isEmpty()
                                || ((String) value).length() > ChatState.MAX_TEXT) {
                            throw new JSONException("Invalid job result");
                        }
                        return new Outcome("complete", (String) value, "Balasan tersimpan.", false);
                    case "failed":
                        return error(failureText(row.optString("error")));
                    case "cancelled":
                        return new Outcome("interrupted", "", "Job dibatalkan di NeXa. Pemrosesan di provider belum tentu berhenti.", false);
                    case "queued":
                    case "running":
                        if (cancel != null) return pending("Pembatalan belum terkonfirmasi. Cek status job.");
                        if (!status.equals(previous)) {
                            progress.accept("queued".equals(status) ? "Job masuk antrean." : "Server sedang menyiapkan balasan.");
                            previous = status;
                        }
                        if (System.nanoTime() - started >= 45_000_000_000L) {
                            return pending("Job masih berjalan. Gunakan Cek status untuk mengambil hasilnya.");
                        }
                        Thread.sleep(2200);
                        row = pollWithRetry(fetch, 3);
                        break;
                    default: throw new JSONException("Unknown job status");
                }
            }
        } catch (GatewayJobClient.JobHttpException failure) {
            int code = failure.status;
            if (code == 401) return new Outcome(submitting ? "error" : null, "", "Sesi gateway ditolak. Masukkan sesi owner yang aktif di Gateway.", true);
            if (submitting && (code == 400 || code == 403 || code == 409 || code == 413 || code == 415)) {
                if (code == 403) return error("Gateway menolak akses ke model atau akun ini.");
                if (code == 409) return error("Gateway menolak ID job yang bentrok. Tidak ada pengiriman ulang.");
                return error("Gateway menolak pesan atau konteks (HTTP " + code + ").");
            }
            if (code == 404) return pending("Job belum ditemukan untuk sesi owner ini. ID tetap disimpan; tidak ada pengiriman ulang.");
            if (code == 429) return pending("Gateway sedang membatasi permintaan. Cek status lagi nanti.");
            return pending("Status job belum terkonfirmasi (HTTP " + code + "). Tidak ada pengiriman ulang.");
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            return pending("Pengecekan dijeda. Job tidak dibatalkan.");
        } catch (IOException | JSONException failure) {
            return pending(submitting ? "Konfirmasi kirim belum diterima. Gunakan Cek status, bukan kirim ulang."
                    : "Status belum bisa diambil. ID job tetap tersimpan.");
        }
    }

    /**
     * Bounded retry for a read-only poll. A submit is never retried: only a
     * confirmed GET can be repeated, and even then with a bounded attempt count
     * and capped backoff so a flapping network cannot spin the battery.
     */
    static JSONObject pollWithRetry(Request fetch, int maxAttempts) throws IOException, JSONException {
        int attempts = Math.max(1, Math.min(maxAttempts, 5));
        IOException last = null;
        for (int attempt = 1; attempt <= attempts; attempt++) {
            try {
                return fetch.send();
            } catch (GatewayJobClient.JobHttpException failure) {
                throw failure;
            } catch (IOException failure) {
                last = failure;
                if (attempt == attempts) break;
                try {
                    Thread.sleep(NetworkMonitor.reconnectDelay(attempt));
                } catch (InterruptedException interrupted) {
                    Thread.currentThread().interrupt();
                    throw failure;
                }
            }
        }
        throw last;
    }

    private static String failureText(String error) {
        switch (error) {
            case "model_not_allowed": return "Model tidak lagi diizinkan oleh gateway.";
            case "provider_unavailable": return "Provider belum tersedia. Tidak ada pengiriman ulang otomatis.";
            case "worker_interrupted": return "Worker terhenti sebelum job selesai.";
            default: return "Job gagal di gateway.";
        }
    }
}
