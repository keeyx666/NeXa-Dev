# Kebijakan Nexa publik di gateway Dev

Fitur nonaktif secara default. Untuk pengujian terisolasi, set `NEXA_OWNER_POLICY=1` pada proses HTTP staging, lalu restart. Set `0` dan restart untuk menutup API tanpa menghapus revisi. Wajib TLS dan sesi owner aktif dengan subject yang cocok. Jangan memasukkan token di URL, APK, log, atau repo.

- GET `/v1/owner/public-policy` membaca `revision` dan `policy`. Revisi 0 menolak semua akses.
- PUT pada URL yang sama mengganti seluruh kebijakan dengan `expected_revision` dan `policy` berisi `models`, `subjects`, serta `features` (boolean `chat`, `attachments`, `workspaces`). Model harus ada di `NEXA_APPROVED_MODELS` dan belum tentu tersedia di provider.
- GET `/v1/owner/public-policy/audit` mengembalikan 50 event terbaru tanpa isi kebijakan. Gunakan `?before=` dengan `next_before` untuk halaman berikutnya.
- POST `/v1/owner/public-policy/rollback` memerlukan `expected_revision` dan `target_revision`. Ini membuat revisi baru setelah validasi ulang. Target 0 menutup seluruh akses di kebijakan.
- HTTP 409: muat ulang dan tinjau perubahan sebelum menyimpan. Jika koneksi terputus saat menulis, baca revisi dan audit sebelum mencoba lagi.

Kebijakan ini tidak mengaktifkan inferensi publik. Runtime Dev tetap owner-only. Database dan backup sekarang juga memuat ID akun dalam revisi; batasi akses dan retensi. Audit SQLite tidak kebal terhadap modifikasi oleh administrator host. Jangan aktifkan di production tanpa kontrol penerbit sesi, otorisasi tindakan sensitif dan audit independen.
