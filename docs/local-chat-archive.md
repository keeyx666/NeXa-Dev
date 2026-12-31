# Arsip chat lokal

`ChatArchive` menyediakan database SQLite privat, foreign key, indeks sesi/pesan, serta pembacaan dengan kursor ID 64-bit. Migrasi snapshot v1 memvalidasi data lama dan mengimpor semuanya lewat satu transaksi. Snapshot lama tetap disimpan; database aktif tidak ditimpa jika snapshot masih ada. SSE yang terputus ditandai lokal, sedangkan UUID pending durable dipertahankan.

Ukuran per pesan tetap 64.000 unit UTF-16. `ChatHistory.context` membatasi konteks gateway secara terpisah hingga 200 pesan, termasuk prompt baru, dengan anggaran konservatif untuk serialisasi JSON. Riwayat lokal lama tidak perlu dimuat sekaligus atau dihapus saat konteks dipotong.

Fondasi ini belum mengganti penyimpanan layar sampai `ChatActivity` dihubungkan dan uji migrasi berjalan. Tidak ada operasi pada data perangkat pengguna di CI.
