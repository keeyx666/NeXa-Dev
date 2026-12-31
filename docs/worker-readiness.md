# Worker progress dan readiness

Runtime menyimpan hanya generation UUID dan timestamp progress worker di tabel `worker_runtime_health` pada SQLite lokal yang sama. HTTP startup tidak menerbitkan heartbeat. Worker memberi pulse sebelum/sesudah satu iterasi; ini tidak mengulang job, tidak memuat prompt/result dan tidak memanggil provider tambahan. Stop normal menghapus hanya generation miliknya; kill/hang dideteksi lewat kedaluwarsa.

Aktifkan pada staging dan production HTTP/worker:

```ini
NEXA_WORKER_REQUIRED=1
NEXA_WORKER_MAX_AGE=180
```

Saat requirement ON, `/readyz` memerlukan akses baca DB **dan** progress valid dengan umur 0..180 detik. Tabel/row hilang, future timestamp atau progress usang menghasilkan 503 minimal `not_ready`. `/healthz` tetap proses HTTP saja. `GET` dan `HEAD` tidak memaparkan ID job, model, path database atau waktu internal.

Default requirement adalah OFF untuk kompatibilitas deployment lama dan fixture. Template deployment baru mengharuskan operator mengaktifkannya; restart HTTP dan worker setelah konfigurasi. Umur dapat 30..600 detik, tetapi gunakan >=180 untuk lease 120 detik dan transport provider saat ini. Nilai terlalu kecil dapat menandai job sah sebagai tidak siap. Bukan background thread yang tetap melaporkan sehat ketika job macet; heartbeat hanya maju saat loop membuat kemajuan.

Restore ke candidate baru mengosongkan heartbeat, selain karantina queued/running dan deny-all public policy. Salinan backup baru tidak boleh dianggap worker sehat. Satu heartbeat ini hanya menunjukkan ada loop yang baru maju pada database single-host, bukan jumlah worker, exactly-once, kondisi katalog/Xemarux, login owner, kemampuan storage penuh atau load capacity. Jangan memakainya untuk membuka akses publik otomatis.

Pengujian host mencakup missing/fresh/expired/future progress, HEAD, isolasi generation, shutdown, kegagalan worker, dan restore tidak menghidupkan heartbeat lama. Verifikasi host live tetap memerlukan operator dan akses deployment.
