# NeXa Dev gateway runtime

`gateway/runtime.py` menyatukan sesi owner yang diverifikasi server, daftar model yang diizinkan, adapter Xemarux pada origin tetap `https://ai.xemarux.com`, HTTP SSE dan persistent job SQLite. Aplikasi APK tidak dapat menerbitkan sesi sendiri. `GET /v1/models`, SSE dan akses job pada runtime ini tetap owner-only. Token dan API key bukan hal yang sama.

## Siapkan staging terpisah

- Inject `NEXA_OWNER_SUBJECT`, `NEXA_SESSION_SECRET` (acak, minimal 32 byte), `XEMARUX_API_KEY`, `NEXA_APPROVED_MODELS` (ID dipisah koma) dan `NEXA_JOBS_DB` (path absolut ke volume persisten privat) di hosting, bukan di repo, chat atau APK. Pakai konfigurasi dan database staging yang terpisah dari production.
- Jalankan factory `gateway.runtime:create_application()` di server WSGI yang dikelola, di balik reverse proxy TLS. Worker `python -m gateway.worker` berjalan sebagai proses terpisah pada host dan volume yang sama, dengan pengguna layanan non-root. Jangan gunakan server fixture atau volume jaringan SQLite untuk production.
- `/healthz` hanya memeriksa proses HTTP. `/readyz` memeriksa database yang sudah ada secara baca-saja (`503` jika gagal); tidak memeriksa heartbeat worker, kemampuan tulis, kredensial Xemarux ataupun inferensi. Keduanya melayani GET/HEAD dan tidak menampilkan rahasia atau data job. Probe worker dan alert antrean harus ditambahkan terpisah.
- Sebelum buka akses: pasang batas ukuran request, rate dan concurrency di proxy, matikan buffering untuk SSE, jangan retry POST otomatis, dan jangan log header Authorization, prompt atau hasil. Tetapkan batas antrean dan retensi terminal yang menjaga idempotensi. Batas operasional bukan kuota pemakaian tambahan owner.
- Verifikasi DNS dan sertifikat staging terlebih dahulu. Dengan sesi owner yang diterbitkan melalui control plane tepercaya, periksa katalog, satu inferensi sintetis, serta job yang selesai ketika klien terputus. Ulangi dengan sesi tidak sah untuk memastikan akses ditolak. Jangan pindahkan trafik ke `api.hainexa.com` hanya karena CI lokal hijau.

## Backup dan latihan pemulihan

Pada host layanan, buat direktori tujuan terpisah dengan mode `0700` di volume privat. Jalankan lewat operator atau scheduler privat, di luar checkout:

```sh
umask 077
python -m gateway.operations --source /var/lib/nexa/jobs.db /var/backups/nexa/jobs-2026-12-31.db
```

Gunakan nama tujuan unik. Tool mengambil snapshot SQLite yang konsisten (termasuk transaksi yang sudah commit ke WAL), mengecek integritas, dan menerbitkan file mode `0600` tanpa menimpa backup. Jangan mengunggah snapshot ke artifact CI atau membagikannya: isinya bisa termasuk prompt yang menunggu dan hasil chat. Simpan salinan terenkripsi dengan retensi yang disepakati.

Uji restore ke volume terisolasi dengan worker dinonaktifkan. Jangan memasang snapshot lama langsung ke worker live: row queued dalam snapshot bisa sudah diproses setelah snapshot diambil. Rekonsiliasi status dengan catatan produksi sebelum membuka worker; tanpa bukti, jangan memutar ulang job yang statusnya tidak diketahui.

Belum ada deployment atau verifikasi DNS/TLS/Xemarux live pada batch ini. Tes CI memakai data sintetis.
