# Deployment dan recovery single-host (belum diaktifkan)

Template di `deploy/` tidak mengubah DNS, membuat server, memasang sertifikat, atau mengirim secret. Diperlukan akses hosting/VPS dan DNS pemilik. Jangan menaruh provider key/sesi di GitHub Actions artifact atau repo publik.

## Staging lebih dulu

1. Siapkan host Linux dan user service non-root `nexa`, direktori `/opt/nexa/releases/<commit>` untuk kode read-only, symlink `/opt/nexa/current`, serta state `/var/lib/nexa` mode 0700.
2. Buat virtualenv Python 3.12 pada release dan install `deploy/requirements.txt`. Gunicorn dipin 27.0.1; evaluasi advisory sebelum deploy. Jalankan seluruh host tests terhadap commit yang dipromosikan.
3. Isi `/etc/nexa/gateway.env` privat melalui mekanisme secret host, bukan file repo. Gunakan konfigurasi pada `gateway-runtime.md`, database `/var/lib/nexa/jobs.db`, secret sesi acak, approved model IDs yang benar dari provider. Pisahkan staging/production. Set `NEXA_PUBLIC_API=0` sampai login, rate limiting per akun dan seluruh acceptance tests siap.
4. Tinjau dan pasang unit systemd HTTP/worker. Keduanya harus memakai env/volume lokal yang sama. Restart otomatis tidak berarti job dikirim ulang; lease yang terputus menjadi terminal. Jangan jalankan banyak host pada SQLite jaringan.
5. Konfigurasikan reverse proxy dengan template Nginx, sertifikat sah dan DNS `api.hainexa.com` ke host yang benar. Template menonaktifkan retry upstream, buffering SSE, cache dan access log. Batasi port 8000 hanya loopback. Verifikasi `nginx -t` sebelum reload; belum diuji terhadap host production pada batch ini.
6. Jalankan `python scripts/gateway_probe.py`: memeriksa DNS/TLS melalui koneksi HTTPS tervalidasi, health/baca database, penolakan anonim dan token invalid. Tidak mengikuti redirect. Output tersanitasi. Probe tidak membuat job atau menjalankan inferensi. Opsi env lokal `NEXA_OWNER_PROBE_TOKEN` menambah GET katalog owner (jangan aktifkan shell tracing/logging token).
7. Uji sesi owner tepercaya, katalog live, satu inferensi sintetis berizin, putus klien lalu baca hasil UUID yang sama, dan recovery pada volume terisolasi. Hasil probe anonim tidak membuktikan login owner, worker sehat, atau Xemarux inference live.

## Recovery tanpa replay

Backup tetap menggunakan `python -m gateway.operations` ke lokasi privat. Restore harus dari **backup tepercaya**, bukan file unduhan tak dikenal. Untuk menyiapkan salinan baru:

```sh
umask 077
python -m gateway.recovery --source /private/backups/jobs.db /private/recovery/candidate.db
```

Tujuan harus belum ada dan parent mode 0700. Source wajib file privat, bukan symlink. Tool membuat snapshot konsisten di staging tersembunyi, lalu:

- mempertahankan UUID+fingerprint+hasil terminal;
- menjadikan semua `queued`/`running` terminal `failed: restore_requires_review`, menghapus request/claim agar backup lama tidak memanggil provider lagi;
- jika revisi kebijakan ada, menambah rollback ke kebijakan deny-all dan mencatat actor `recovery-tool`;
- mengecek integritas dan memublikasikan file mode 0600 secara atomik tanpa overwrite.

Tool **tidak** menimpa database live, tidak memulai service dan tidak otomatis mempromosikan backup. Operator wajib menghentikan HTTP/worker, mempertahankan salinan DB live lama, merekonsiliasi pekerjaan yang sudah terjadi setelah backup, meninjau kebijakan deny-all dan rotasi/revokasi sesi, lalu mempromosikan secara eksplisit. Jangan mengaktifkan job karantina dengan SQL atau membuat UUID baru sebagai retry otomatis. Tool menghindari replay dari row snapshot, tetapi tidak mengetahui job yang dibuat setelah snapshot dan tidak bisa menjamin exactly-once pada provider.

Belum ada akses/deployment server atau drill restore pada host live dari sesi ini. CI hanya menguji database dan upstream sintetis.
