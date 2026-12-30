# Balasan yang dapat diambil setelah NeXa Dev ditutup

`gateway/jobs.py` adalah inti penyimpanan dan worker SQLite. `gateway/chat_jobs_api.py` menyediakan adapter WSGI untuk submit, baca, dan cancel. CI menjalankannya dengan gateway loopback, identitas uji dan hasil sintetis. **Tidak ada deployment, integrasi Android, atau koneksi Xemarux pada jalur baru ini.** Chat Android tetap menggunakan SSE lama, memulihkan potongan lokal, dan tidak mengulang permintaan otomatis.

## Kontrak staging

1. Android menyimpan UUID ke sesi lokal **sebelum** mengirim. `POST /v1/chat/jobs` menerima `{id, model, messages}` dan mengembalikan `202` dengan `{id, status, result, error}` setelah penyimpanan berhasil. UUID identik dan payload sama pada akun yang sama mengembalikan pekerjaan lama; payload berbeda menghasilkan `409`.
2. Worker terpisah menjalankan job terlepas dari koneksi Android. Server memeriksa hak model saat menerima job baru dan sebelum menjalankannya. Bila worker hilang setelah mulai, job ditandai gagal saat lease kedaluwarsa dan tidak dikirim ulang otomatis. Timeout provider harus lebih pendek dari lease.
3. Setelah login kembali, Android menggunakan `GET /v1/chat/jobs/{id}` untuk mengambil status dan hasil menggunakan token sesi baru akun yang sama. Jangan melakukan `POST` otomatis setelah force-stop atau ketika konfirmasi submit hilang. Jangan menyamakan koneksi terputus dengan pembatalan. Status: `queued`, `running`, `succeeded`, `failed`, `cancelled`.
4. `POST /v1/chat/jobs/{id}/cancel` membatalkan job di NeXa dan membuang hasil yang datang terlambat. Jangan mengklaim Xemarux berhenti atau biaya batal tanpa konfirmasi upstream. Job milik akun lain tidak dapat dibaca atau dibatalkan; API menggunakan `404` seperti job yang tak dikenal. Respons tidak boleh disimpan cache perantara.

## Syarat sebelum aktivasi

- Mount adapter lewat `make_app(jobs, authenticate=..., allows=...)` di gateway tepercaya. `authenticate` wajib memvalidasi token server, masa berlaku, scope, dan mengembalikan identitas akun stabil; jangan mempercayai identitas dari body atau header klien. Izin model tetap di server. Terapkan TLS, batas request/kuota per akun, batas antrean dan periode retensi sebelum terekspos.
- SQLite untuk aplikasi dan worker single-host dengan volume persisten privat; bukan untuk multi-host. Tetapkan retensi hasil dan tombstone idempotensi, lindungi volume dan backup, serta jangan log prompt, hasil atau token. Jalur lokal Android belum memakai kontrak ini. Tidak ada migrasi data produksi.
- Uji penerimaan akhir Android API 26/35: terima konfirmasi job, force-stop saat worker berjalan, buka ulang, login kembali, ambil hasil yang sama tanpa membuat job kedua. Uji juga kehilangan respons POST, akses akun berbeda, kedaluwarsa dan pembatalan. Setelah itu baru gunakan staging Xemarux sesuai kuota dan aturan IP.

Jalankan tes dari root: `python -m unittest discover -s checks -p 'test_gateway_jobs*.py' -v`.
