# Astra lokal di NeXa Dev dan klien di perangkat yang sama

## APK terintegrasi

`com.nexa.dev`, varian **astraLocal**, Android 9/API 28+ ARM64. Buka NeXa Dev, verifikasi kunci layar/biometrik, biarkan verifikasi dan salinan model selesai, lalu pilih **Kirim**. Siapkan sekitar 2 GB ruang kosong untuk instalasi dan salinan privat model. Mode ini tidak perlu login, URL, API key, internet atau proses Linux. Ini **Qwen3-0.6B Q8_0**, bukan Claude Opus. Model kecil bisa keliru. Beberapa fitur seperti Model Lab adalah simulasi terpisah.

- APK uji non-debuggable memakai signer debug lokal yang sudah ada, bukan keystore distribusi. Paket sama dengan NeXa Dev biasa; pemasangan sebagai pembaruan memerlukan sertifikat yang cocok dan versi yang diterima Android. Jika sistem menolak, jangan hapus aplikasi/data lama. `com.nexa.dev.astra` (NeXa-1 terpisah) tidak diperbarui oleh file ini.
- Pada varian lokal saja, kelas `ChatActivity` mewarisi `AstraActivity` dan `OwnerAccess`. Tombol Kirim memanggil inferensi JNI dengan riwayat lokal, bukan sekadar menyimpan catatan. Kunci layar membatalkan generasi dan melepaskan model. Chat bisa dihentikan. Batas teknis: konteks 16.384, maksimal 4.096 token keluaran, hingga 8 pasangan percakapan terbaru yang muat. Perhitungan token memakai tokenizer Qwen.
- Riwayat dan Studio memakai vault SQLCipher serta alias Keystore terpisah. Arsip chat gateway dan draf lama tidak dimigrasi atau dihapus. Backup dan Studio beroperasi pada data varian lokal. Impor eksplisit tidak melanjutkan proses server. Ekspor ke berkas eksternal tetap keputusan pengguna; pilih format terenkripsi.
- Manifes hanya mengizinkan biometrik, bukan jaringan. Kontrol server tidak tersedia. APK Dev biasa masih merupakan varian berbeda (API 26+, tanpa model). Jangan mencampur hasil audit APK tersendiri, APK gateway, dan APK Dev Astra.

### Build pemilik

Di root `nexadev`, gunakan Gradle 8.11.1/JDK 17, SDK 36, dependensi lokal di `../.nexa-astra/deps`, model dan lisensi di `../models`. Bila perlu atur `-PastraDeps` dan `-PastraModels` ke direktori absolut privat. Digest model dan lisensi dipatok di `gradle/astra-model.gradle`, sedangkan lima dependensi offline dipatok di `gradle/astra-deps.sha256`. Tidak ada unduhan model saat build. Jangan commit GGUF, JNI, APK, token atau file lokal. AAPT2 host ARM memerlukan override lokal sesuai lingkungan.

```sh
sh gradlew --offline -PdevAstra=true :app:testAstraLocalUnitTest :app:assembleAstraLocal :app:lintAstraLocal
python3 checks/verify_dev_astra_apk.py app/build/outputs/apk/astraLocal/app-astraLocal.apk /opt/aapt2wrap/aapt2 /opt/android-sdk/build-tools/35.0.0/apksigner ../NeXa-Dev-debug.apk
```

Tes perangkat setelah instalasi: aktifkan mode pesawat, verifikasi kunci layar, kirim pertanyaan singkat, coba pertanyaan lanjutan, Hentikan, buka sesi baru, pulihkan sesi lama, pindah ke Studio lalu kembali. Verifikasi ulang kontrol pemilik dan tidak ada sesi gateway yang ikut terbuka. Bukti build bukan bukti runtime perangkat.

## Alternatif untuk RikkaHub

Untuk klien di perangkat yang sama saja, `python3 scripts/start-astra-local.py` menyalakan layanan teks di **127.0.0.1:8792** dan satu mesin llama.cpp di soket Unix privat dengan model yang sama. Membutuhkan Python 3.11+ dan runtime lokal yang sudah disiapkan di `local-runtime/`, tidak disertakan di Git. Bukan server permanen: bila workspace/proses dihentikan, jalankan lagi dari workspace atau minta asisten menyalakan Astra kembali. Model tidur setelah 180 detik tidak aktif. Kunci lokal yang dibuat satu kali digunakan kembali. Tidak diperlukan untuk APK Astra.

1. Pengaturan → Penyedia → Tambah → OpenAI kompatibel (Chat Completions, bukan Responses).
2. Ganti URL bawaan **sebelum** memasukkan kunci: `http://127.0.0.1:8792/v1`. Jangan gunakan layanan eksternal, domain publik atau jaringan LAN.
3. Masukkan isi file privat `../.nexa-astra/rikka-lokal.txt` sebagai API key, tanpa awalan Bearer. Jangan kirim kuncinya ke chat, tangkapan layar, log atau Git.
4. Aktifkan streaming lalu pilih ID di bawah. Bila daftar lama tersimpan, muat ulang daftar model atau tambahkan ID secara manual. ID ini hanya berlaku untuk loopback, bukan untuk pengaturan inferensi di APK.
   - **`Astra-NoContext`** untuk respons singkat atau saat riwayat GPT panjang. Hanya teks pesan `user` terakhir yang dikirim ke mesin; tanpa prompt sistem, riwayat, definisi tool atau penggunaan kembali cache prompt. Ini tidak menghapus riwayat RikkaHub. Materi yang ditempel klien langsung dalam teks terakhir tetap dikirim.
   - **`Astra`** untuk tanya jawab bersambung. Buka chat baru untuk membedakan masalah model dari waktu membaca riwayat lama. Nonaktifkan web, alat, dan fallback eksternal bila menghendaki chat lokal. Pengaturan pembuat judul dan penyedia lain tetap di sisi aplikasi.
5. Untuk keduanya, biarkan **Max Tokens** tidak disetel bila tidak ingin batas keluaran dari klien. Batas positif eksplisit tetap dihormati. Tidak ada kuota pesan atau batas token keluaran buatan NeXa, tetapi bukan memori tak terbatas: RAM, kemampuan model, waktu baca, baterai dan kebijakan proses Android tetap berlaku.

### Kecepatan streaming lokal

- Kedua ID menggunakan worker yang sama. Saat dua inti berkinerja tinggi terdeteksi di antara CPU yang diizinkan OS, generasi memakai pasangan itu. Pembacaan prompt memakai hingga enam thread dari CPU yang diizinkan. Bila topologi tidak diketahui, sistem mengatur penempatan. Tidak ada perubahan frekuensi CPU, prioritas sistem, ataupun proteksi suhu.
- Jika `MemAvailable` saat start ≥ 3.328 MiB, bobot ditata ulang di RAM (`--repack --load-mode none`, sekitar 2.655 MiB RSS worker pada perangkat uji). Jika tidak, pemuatan lebih ringan tanpa repack. Streaming meneruskan setiap potongan SSE langsung tanpa menunggu akhir jawaban. Setelah 180 detik tanpa aktivitas, model bisa tertidur; permintaan pertama setelah bangun memerlukan waktu muat tambahan.
- Untuk membandingkan **layanan yang sudah aktif**, `python3 checks/astra_local_endpoint.py --speed` menjalankan smoke test dan tiga balasan `Astra-NoContext` tanpa cache. Hasilnya median waktu ke teks pertama, waktu selesai, kecepatan membaca prompt dan kecepatan generasi dari statistik model. Batas 48 token diterapkan hanya pada sampel uji agar bisa dibandingkan, bukan pada chat biasa. Angka bukan jaminan: panjang prompt, beban, suhu dan RAM memengaruhi hasil. Tes ini mengukur loopback, bukan waktu menggambar teks di UI.

### Konteks dan pemulihan

- Model menggunakan 40.960 token (`-c 0`, diverifikasi lewat metadata saat siap), `--predict -1` dan `--context-shift`. Ketika jendela bergeser, model bisa lupa bagian awal. Jika input melebihi kapasitas, `Astra` mempertahankan instruksi dan giliran terakhir, membuang giliran lengkap terlama hingga muat menurut tokenizer asli, lalu mengulang sekali hanya sebelum generasi. Tidak mengubah riwayat pada disk. Jika instruksi dan pertanyaan terkini saja terlalu panjang, bagi pesannya; teks terakhir tidak dipotong diam-diam.
- Satu inferensi pada satu waktu. Hentikan chat yang terus memuat lalu coba **chat baru → `Astra-NoContext` → Halo**. Jangan mengirim berkali-kali. Saat klien menutup koneksi, pembatalan diteruskan ke soket mesin termasuk saat menunggu token pertama. Server sibuk membalas `503 server_busy` setelah menunggu slot dua detik. Batas badan HTTP 8 MiB melindungi RAM. `401` berarti periksa kunci; koneksi ditolak berarti proses tidak berjalan atau loopback berbeda.
- Tes `python3 -m unittest checks.test_astra_chat checks.test_astra_local` tidak butuh model. Jalankan `python3 checks/astra_local_endpoint.py` saat layanan tidak dipakai untuk katalog, autentikasi, streaming SSE lengkap, dua giliran, pemangkasan riwayat, dan isolasi pesan terakhir. Jangan masukkan prompt asli atau kunci ke laporan. `GET /health` bukan bukti jawaban berhasil. Untuk dependensi APK, `gradle/astra-deps.sha256` berisi lima SHA-256 terverifikasi (format `sha256sum -c`), bukan kunci.

Jangan arahkan DNS ke `127.0.0.1`, membuka server ke `0.0.0.0`, mengirim kunci ini ke domain atau meneruskan port ini ke internet. `api.hainexa.com` memerlukan server dengan HTTPS, DNS dan otorisasi server tersendiri. Tujuan keamanan lama tetap berlaku: ID Astra tidak boleh dialihkan oleh gateway. Tidak ada penagihan API pihak ketiga di kedua jalur ini; daya, RAM dan penyimpanan berasal dari perangkat.
