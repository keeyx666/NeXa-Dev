# Balasan yang dapat diambil setelah NeXa Dev ditutup

Kode `gateway/jobs.py` adalah inti penyimpanan dan worker SQLite yang diuji dengan provider sintetis. Belum ada endpoint, deployment, integrasi Android, atau panggilan Xemarux di jalur baru ini. Chat Android tetap menggunakan SSE lama, memulihkan potongan lokal, dan tidak mengulang permintaan otomatis.

## Alur staging yang dituju

1. Android menyimpan UUID permintaan ke sesi lokal **sebelum** mengirim. `POST /v1/chat/jobs` menerima UUID, model, dan riwayat yang disetujui pengguna. Setelah penyimpanan persisten, server mengembalikan `202` dan ID. Kiriman identik untuk akun dan UUID yang sama mengembalikan pekerjaan lama; payload berbeda menghasilkan `409`.
2. Worker terpisah menjalankan job terlepas dari koneksi Android. Server memeriksa hak model ketika menerima dan sebelum mengeksekusi pekerjaan. Bila worker hilang setelah mulai, job ditandai gagal saat lease kedaluwarsa dan tidak diteruskan otomatis ke provider; pengguna dapat membuat permintaan baru secara eksplisit. Atur timeout provider lebih pendek daripada lease.
3. Setelah dibuka ulang dan login kembali, Android menggunakan `GET /v1/chat/jobs/{id}` untuk mengambil status dan hasil menggunakan token sesi baru. Jangan melakukan `POST` otomatis setelah force-stop. Jika pengakuan `POST` hilang, cek status dengan UUID yang tersimpan dulu. Jangan menyamakan koneksi terputus dengan pembatalan.
4. `POST /v1/chat/jobs/{id}/cancel` membatalkan job di NeXa dan membuang hasil yang datang terlambat. Jangan mengklaim Xemarux berhenti atau biaya batal tanpa konfirmasi upstream. UI perlu membedakan pekerjaan belum diterima, antre, berjalan, selesai, gagal, dan dibatalkan.

## Syarat sebelum aktivasi

- Gunakan autentikasi server yang sudah tepercaya. `subject` berasal dari akun terverifikasi, bukan body atau header identitas yang ditentukan klien. Daftar model dan izin tetap dikelola server. Job milik akun lain tidak dapat dibaca atau dibatalkan. Terapkan TLS, pembatasan request/kuota/antrean, dan batas waktu upstream.
- SQLite prototipe ini untuk worker pada penyimpanan lokal yang persisten; bukan desain multi-host. Tetapkan retensi hasil dan tombstone idempotensi sebelum staging live, lindungi volume dan backup, dan jangan mencatat prompt, hasil, atau token di log. Tidak ada migrasi data produksi.
- Uji Android API 26/35 dengan gateway tiruan: konfirmasi job diterima, force-stop saat worker berjalan, buka ulang, autentikasi ulang, lalu ambil hasil tanpa eksekusi kedua. Uji juga kehilangan respons POST, akses akun berbeda, kedaluwarsa, dan pembatalan. Setelah itu baru verifikasi staging Xemarux sesuai kuota dan aturan IP provider.
