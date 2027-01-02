# Astra lokal di NeXa Dev dan klien di perangkat yang sama

## APK terintegrasi

`com.nexa.dev`, varian **astraLocal**, Android 9/API 28+ ARM64. Buka NeXa Dev, verifikasi kunci layar/biometrik, biarkan verifikasi dan salinan model selesai, lalu pilih **Kirim**. Siapkan sekitar 2 GB ruang kosong untuk instalasi dan salinan privat model. Mode ini tidak perlu login, URL, API key, internet atau proses Linux. Ini **Qwen3-0.6B Q8_0**, bukan Claude Opus. Model kecil bisa keliru. Beberapa fitur seperti Model Lab adalah simulasi terpisah.

- APK uji non-debuggable memakai signer debug lokal yang sudah ada, bukan keystore distribusi. Paket sama dengan NeXa Dev biasa; pemasangan sebagai pembaruan memerlukan sertifikat yang cocok dan versi yang diterima Android. Jika sistem menolak, jangan hapus aplikasi/data lama. `com.nexa.dev.astra` (NeXa-1 terpisah) tidak diperbarui oleh file ini.
- Pada varian lokal saja, kelas `ChatActivity` mewarisi `AstraActivity` dan `OwnerAccess`. Tombol Kirim memanggil inferensi JNI dengan riwayat lokal, bukan sekadar menyimpan catatan. Kunci layar membatalkan generasi dan melepaskan model. Chat bisa dihentikan. Batas teknis: konteks 16.384, maksimal 4.096 token keluaran, hingga 8 pasangan percakapan terbaru yang muat. Perhitungan token memakai tokenizer Qwen.
- Riwayat dan Studio memakai vault SQLCipher serta alias Keystore terpisah. Arsip chat gateway dan draf lama tidak dimigrasi atau dihapus. Backup dan Studio beroperasi pada data varian lokal. Impor eksplisit tidak melanjutkan proses server. Ekspor ke berkas eksternal tetap keputusan pengguna; pilih format terenkripsi.
- Manifes hanya mengizinkan biometrik, bukan jaringan. Kontrol server tidak tersedia. APK Dev biasa masih merupakan varian berbeda (API 26+, tanpa model). Jangan mencampur hasil audit APK tersendiri, APK gateway, dan APK Dev Astra.

### Build pemilik

Di root `nexadev`, gunakan Gradle 8.11.1/JDK 17, SDK 36, dependensi lokal di `../.nexa-astra/deps`, model dan lisensi di `../models`. Bila perlu atur `-PastraDeps` dan `-PastraModels` ke direktori absolut privat. Digest yang diharapkan dipatok di `gradle/astra-model.gradle`. Tidak ada unduhan model saat build. Jangan commit GGUF, JNI, APK, token atau file lokal. AAPT2 host ARM memerlukan override lokal sesuai lingkungan.

```sh
sh gradlew --offline -PdevAstra=true :app:testAstraLocalUnitTest :app:assembleAstraLocal :app:lintAstraLocal
python3 checks/verify_dev_astra_apk.py app/build/outputs/apk/astraLocal/app-astraLocal.apk /opt/aapt2wrap/aapt2 /opt/android-sdk/build-tools/35.0.0/apksigner ../NeXa-Dev-debug.apk
```

Tes perangkat setelah instalasi: aktifkan mode pesawat, verifikasi kunci layar, kirim pertanyaan singkat, coba pertanyaan lanjutan, Hentikan, buka sesi baru, pulihkan sesi lama, pindah ke Studio lalu kembali. Verifikasi ulang kontrol pemilik dan tidak ada sesi gateway yang ikut terbuka. Bukti build bukan bukti runtime perangkat.

## Alternatif untuk RikkaHub

Untuk klien di perangkat yang sama saja, `python3 scripts/start-astra-local.py` menyalakan proses llama.cpp di **127.0.0.1:8792** dengan model yang sama. Membutuhkan Python 3.11+ dan runtime lokal yang sudah disiapkan di `local-runtime/`, tidak disertakan di Git. Bukan server permanen: bila workspace/proses dihentikan, jalankan lagi dari workspace atau minta asisten menyalakan Astra kembali. Model tidur setelah 180 detik tidak aktif. Kunci lokal yang dibuat satu kali digunakan kembali. Tidak diperlukan untuk APK Astra.

1. Pengaturan → Penyedia → Tambah → OpenAI kompatibel (Chat Completions, bukan Responses).
2. Ganti URL bawaan **sebelum** memasukkan kunci: `http://127.0.0.1:8792/v1`. Jangan gunakan layanan eksternal, domain publik atau jaringan LAN.
3. Masukkan isi file privat `../.nexa-astra/rikka-lokal.txt` sebagai API key, tanpa awalan Bearer. Jangan kirim kuncinya ke chat, tangkapan layar, log atau Git.
4. Pilih model `Astra`, aktifkan streaming dan simpan. Buat obrolan baru. Gunakan prompt sistem pendek, misalnya “Kamu Astra, asisten lokal NeXa Dev. Jawab ringkas dalam bahasa Indonesia.” Nonaktifkan web, tools dan fallback penyedia eksternal jika menghendaki pemrosesan sepenuhnya lokal. RikkaHub mengatur sendiri fungsi lain seperti pembuatan judul otomatis.
5. Uji lokal dengan `python3 checks/astra_local_endpoint.py`. Skrip memeriksa penolakan tanpa kunci dan dengan kunci salah, daftar model, SSE dan dialog dua giliran. `401` berarti periksa kunci; koneksi ditolak berarti proses tidak berjalan atau klien tidak berbagi perangkat/loopback.

Jangan arahkan DNS ke `127.0.0.1`, membuka server ke `0.0.0.0`, mengirim kunci ini ke domain atau meneruskan port ini ke internet. `api.hainexa.com` memerlukan server dengan HTTPS, DNS dan otorisasi server tersendiri. Tujuan keamanan lama tetap berlaku: ID Astra tidak boleh dialihkan oleh gateway. Tidak ada penagihan API pihak ketiga di kedua jalur ini; daya, RAM dan penyimpanan berasal dari perangkat.
