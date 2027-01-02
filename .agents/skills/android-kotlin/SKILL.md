---
name: android-kotlin
description: Kerjakan aplikasi Android/Kotlin. Pakai untuk Gradle, Compose, XML, coroutine, atau APK.
---

# android-kotlin

## Langkah
1. Baca struktur proyek dan versi Gradle sebelum mengubah.
2. Lempar ulang CancellationException di catch umum.
3. Jangan blok main thread.
4. Build setelah perubahan dan laporkan hasilnya.

## Format hasil
Daftar file berubah, diff, status build.

## Contoh
Buruk: catch (e: Exception) menelan pembatalan coroutine.
Baik: Tangkap CancellationException dan throw ulang lebih dulu.

## Aturan tetap
Jangan melapor selesai tanpa bukti. Kalau belum diuji, katakan belum diuji.
