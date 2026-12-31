# Arsip chat lokal

`ChatActivity` menggunakan SQLite privat lewat executor I/O serial. Sesi dan pesan disimpan sebagai baris, tanpa batas tetap jumlah sesi/pesan atau ukuran snapshot aktif. Ruang penyimpanan perangkat tetap berlaku. Daftar sesi dimuat per 30 dan pesan per 40, dengan navigasi berdasarkan ID database 64-bit.

Tombol `Sesi lebih lama` berada di atas ListView dengan tinggi terbatas, bukan di footer dialog, agar tetap terlihat pada layar kecil. Halaman lama menyediakan item `Sesi terbaru`. Navigasi tidak harus memuat seluruh arsip ke memori.

Snapshot v1 dari SharedPreferences diimpor hanya sebelum arsip memiliki sesi aktif. Import memilih ulang sesi lama dan memulihkan draf; bila gagal, transaksi dibatalkan. Snapshot lama dipertahankan, tidak ditimpa atau dihapus otomatis. Setelah sukses, SQLite menjadi sumber riwayat; jangan downgrade ke build JSON lama bila ingin melihat pesan yang sudah ditambah ke SQLite.

Prompt dan ID job pending disimpan bersama sebelum POST. ID job yang ada tetap dipakai untuk mengecek status; SSE lama yang masih pending tanpa ID ditandai terputus tanpa pengiriman ulang. Sesi gateway tidak disimpan. Pesan tetap dibatasi 64.000 unit UTF-16 per item. Gateway hanya menerima konteks terbaru yang muat dalam anggaran ukuran JSON dan maksimal 200 pesan termasuk prompt baru; arsip lokal tidak dipotong.

## Verifikasi

Pada commit `9de118000e6f9f529714cad7eb0b0796d21e532d`, [CI emulator API 26/35](https://github.com/keeyx666/NeXa-Dev/actions/runs/52894786815) lulus, termasuk `checks/emulator_archive.py`:

- Migrasi gagal harus rollback; migrasi ulang dari data valid mempertahankan snapshot dan draf lama.
- Navigasi pesan lama/baru serta sesi lama → terbaru → lama.
- Menambah sesi/pesan melampaui batas format lama: 41 sesi dan 201 pesan pada sesi pilihan.
- Memulihkan pilihan sesi dan pesan setelah force-stop.
- Memeriksa SSE pending tanpa job menjadi `interrupted`, sedangkan UUID durable pending tetap dipertahankan.

Inspeksi database hanya memakai salinan fixture yang sudah dihentikan. Pembaca menyalin database utama dan sidecar WAL/SHM yang ada sebelum membuka salinan, lalu mewajibkan `PRAGMA quick_check(1)` bernilai `ok`. Pemeriksaan keberadaan sidecar dijalankan sebagai builtin shell di bawah UID fixture agar kompatibel dengan API 26. Sidecar yang dinyatakan ada tetapi gagal dibaca menyebabkan tes gagal, bukan dilewati.

[Lima regression tests host](https://github.com/keeyx666/NeXa-Dev/actions/runs/52894786861) memakai SQLite sungguhan dan adb mock untuk menguji pemulihan schema/data dari WAL belum checkpoint, database tanpa sidecar, kegagalan baca WAL, kegagalan baca database utama, dan respons pemeriksaan keberadaan yang invalid:

```sh
python -m unittest discover -s checks -p 'test_archive_*.py' -v
```

Tidak ada data perangkat pengguna atau trafik production dalam pengujian ini. Pembaca snapshot fixture bukan fitur backup/restore Android; fitur tersebut belum tersedia. Lihat [checkpoint kandidat](rebuild-checkpoint.md) untuk tautan APK dan batas kesiapan.
