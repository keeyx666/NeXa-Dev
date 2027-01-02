---
name: git-aman
description: Kelola commit dan branch dengan aman. Pakai sebelum commit, push, reset, atau hapus file.
---

# git-aman

## Langkah
1. Cek git status dan diff.
2. Pastikan tidak ada API key, token, atau keystore.
3. Minta izin sebelum push paksa, reset --hard, atau menghapus.
4. Satu commit untuk satu perubahan.

## Format hasil
Ringkasan commit dan status.

## Contoh
Buruk: git add . lalu push --force.
Baik: Cek diff, cari rahasia, minta izin sebelum push paksa.

## Aturan tetap
Jangan melapor selesai tanpa bukti. Kalau belum diuji, katakan belum diuji.
