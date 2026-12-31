# Arsip chat lokal

`ChatActivity` menggunakan SQLite privat lewat executor I/O serial. Sesi dan pesan disimpan sebagai baris, tanpa batas tetap jumlah sesi/pesan atau ukuran snapshot aktif. Ruang penyimpanan perangkat tetap berlaku. Daftar sesi dimuat per 30 dan pesan per 40, dengan navigasi berdasarkan ID database 64-bit.

Snapshot v1 dari SharedPreferences diimpor hanya sebelum arsip memiliki sesi aktif. Import memilih ulang sesi lama dan memulihkan draf; bila gagal, transaksi dibatalkan. Snapshot lama dipertahankan, tidak ditimpa atau dihapus otomatis. Setelah sukses, SQLite menjadi sumber riwayat; jangan downgrade ke build JSON lama bila ingin melihat pesan yang sudah ditambah ke SQLite.

Prompt dan ID job pending disimpan bersama sebelum POST. ID job yang ada tetap dipakai untuk mengecek status; SSE lama yang masih pending tanpa ID ditandai terputus tanpa pengiriman ulang. Sesi gateway tidak disimpan. Pesan tetap dibatasi 64.000 unit UTF-16 per item. Gateway hanya menerima konteks terbaru yang muat dalam anggaran ukuran JSON dan maksimal 200 pesan termasuk prompt baru; arsip lokal tidak dipotong.

CI emulator API 26/35 mencakup `checks/emulator_archive.py`: migrasi gagal harus rollback, migrasi ulang dari data valid mempertahankan snapshot, pagination dua arah, menambah sesi/pesan melampaui batas lama (41/201), menyimpan kembali pilihan setelah force-stop, dan memeriksa status SSE/pending durable langsung di salinan database fixture. Tidak ada data perangkat pengguna atau trafik production dalam uji ini.
