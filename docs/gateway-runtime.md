# NeXa Dev gateway runtime

`gateway/runtime.py` menyatukan verifikasi sesi owner, katalog model yang diizinkan, adapter Lucif (`gateway/lucif.py`) pada origin tetap `https://lucif.ai`, SSE, dan antrean SQLite. APK tidak menerbitkan sesi sendiri. Katalog, SSE, dan akses job pada runtime ini tetap owner-only.

## Siapkan staging terpisah

- Pasang `NEXA_OWNER_SUBJECT`, `NEXA_SESSION_SECRET` (acak, minimal 32 byte), `LUCIF_API_KEY`, `NEXA_APPROVED_MODELS` (ID dipisah koma), dan `NEXA_JOBS_DB` (path absolut ke volume privat persisten) melalui pengaturan hosting. Provider remote dikunci ke `lucif.ai`: `NEXA_PROVIDER_HOST` selain `lucif.ai` ditolak agar kredensial tidak dikirim ke host lain. Pisahkan kredensial dan database staging dari production. Jangan simpan nilai secret di repo, chat, atau APK.
- Jalankan factory `gateway.runtime:create_application()` di server WSGI terkelola di balik reverse proxy TLS. Jalankan `python -m gateway.worker` sebagai proses non-root terpisah di host dan volume yang sama. Jangan pakai server fixture atau SQLite di volume jaringan untuk production.
- `NEXA_MAX_ACTIVE_JOBS` membatasi jumlah job `queued` + `running` per database, default 64 (rentang 1–10.000). Saat penuh, pembuatan job baru ditolak dengan `429`, `queue_full`, dan `Retry-After: 3`; tidak ada row baru. Replay dari UUID dan payload yang sama tetap mengembalikan row yang sudah ada. Ini bukan kuota penggunaan owner, pembatas SSE, atau jumlah proses worker.
- `/healthz` memeriksa proses HTTP. `/readyz` memeriksa akses baca SQLite (`503` jika gagal), bukan heartbeat worker, koneksi Lucif, atau kemampuan tulis. GET/HEAD tidak menampilkan rahasia atau data job.
- Tambahkan batas request, rate/concurrency dan timeout di proxy. Nonaktifkan buffering SSE dan retry POST otomatis. Jangan log Authorization, prompt, atau hasil. Siapkan alert worker dan retensi hasil yang menjaga idempotensi sebelum membuka akses.
- Setelah DNS dan TLS staging terverifikasi, uji katalog, inferensi sintetis, pemrosesan saat klien terputus, dan penolakan sesi yang tidak sah. Jangan alihkan trafik production berdasarkan CI lokal saja.

## Backup dan latihan pemulihan

Buat direktori tujuan mode `0700` di volume privat. Jalankan di host layanan, bukan di CI:

```sh
umask 077
python -m gateway.operations --source /var/lib/nexa/jobs.db /var/backups/nexa/jobs-2026-12-31.db
```

Tool mengambil snapshot SQLite konsisten termasuk perubahan yang sudah commit ke WAL, mengecek integritas, lalu menulis file mode `0600` tanpa menimpa backup. File dapat memuat prompt dan hasil chat; simpan terenkripsi dengan retensi terpisah, bukan sebagai artifact publik.

Uji restore ke volume terisolasi tanpa worker. Jangan memulai worker langsung dari snapshot lama: job yang masih `queued` di backup bisa sudah diproses di production. Rekonsiliasi status sebelum pemulihan live dan jangan mengirim ulang job yang statusnya belum jelas.

**Belum ada deployment atau verifikasi DNS, TLS, dan Lucif live pada batch ini.** Tes backend memakai data sintetis.
