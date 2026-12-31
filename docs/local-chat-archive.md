# Riwayat chat lokal transaksional

Chat Android sekarang memiliki fondasi `ChatArchive` SQLite WAL dengan tabel sesi, pesan, metadata sesi aktif, foreign key, index pagination, dan migrasi satu transaksi dari snapshot v1 lama. Snapshot lama tidak dihapus otomatis; migrasi diaktifkan oleh lapisan activity berikutnya setelah verifikasi.

- Tidak ada batas jumlah sesi atau pesan yang ditetapkan oleh schema baru. Batas ukuran pesan tetap 64.000 unit UTF-16 dan batas request/context gateway tetap berlaku.
- `ChatHistoryPage` hanya mengambil 40 pesan per halaman dari database. Ini batas viewport, bukan batas arsip.
- Import mengubah pending SSE lama tanpa `jobId` menjadi `interrupted`; pending durable dengan UUID tetap bisa dilanjutkan melalui endpoint status.
- Semua perubahan pesan penting memakai transaksi/UPDATE terarah. Database diberi WAL, foreign key, dan index `messages(session_id,id)`.
- Backup Android dan ekspor/impor lintas perangkat belum menjadi fitur UI. Database lokal dapat memuat prompt dan balasan; jangan salin ke artifact CI.

Uji Java/Android berikutnya harus mencakup migrasi snapshot v1, rollback ketika JSON invalid, lebih dari 200 pesan, force-stop, pending durable UUID, dan pagination awal/lanjutan.
