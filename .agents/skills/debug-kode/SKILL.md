---
name: debug-kode
description: Cari akar masalah dan perbaiki bug. Pakai saat ada error, crash, build gagal, atau hasil salah.
---

# debug-kode

## Langkah
1. Reproduksi dulu: catat input, output asli, dan output yang diharapkan.
2. Baca pesan error lengkap dari baris pertama penyebabnya.
3. Buat satu dugaan, uji, baru ubah kode.
4. Ubah sesedikit mungkin.
5. Jalankan ulang kasus yang gagal dan tes lain.

## Format hasil
Akar masalah, diff, bukti tes.

## Contoh
Buruk: Langsung menebak lalu mengubah tiga file.
Baik: 'Crash di baris 12 karena list kosong; diubah 1 baris; tes lolos.'

## Aturan tetap
Jangan melapor selesai tanpa bukti. Kalau belum diuji, katakan belum diuji.
