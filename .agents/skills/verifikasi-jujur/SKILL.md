---
name: verifikasi-jujur
description: Buktikan klaim sebelum melapor selesai. Pakai setiap kali akan menulis hasil eksekusi, tes lolos, atau fitur beres.
---

# verifikasi-jujur

## Langkah
1. Jangan menulis output yang tidak benar-benar keluar.
2. Jalankan kode dan tempel output asli.
3. Kalau tidak bisa menjalankan, tulis 'belum dijalankan'.
4. Untuk algoritma, bandingkan dengan brute force pada ribuan input acak kecil.

## Format hasil
Apa yang diuji, hasil asli, apa yang belum diuji.

## Alat
`python3 scripts/banding.py solusi.py brute.py` (path relatif ke folder skill ini). Untuk bentuk input lain, ubah pembuat input acaknya.

## Dilarang
- Menulis "Hasil:" tanpa menjalankan kode.
- Menganggap lolos satu contoh berarti benar.

## Contoh
Buruk: "Hasil: 4." (tidak dijalankan; aslinya 2)
Baik: "Saya jalankan: keluar 2, harusnya 4. Kodenya salah, saya perbaiki."
