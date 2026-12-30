# NeXa Dev: gerbang uji sandbox dan integrasi model

NeXa Dev (`com.nexa.dev`) dan NeXa publik adalah aplikasi berbeda. Build sandbox hanya memakai jawaban sintetis. Workflow `NeXa Dev emulator smoke` memasang debug APK dari commit yang diuji, memeriksa API emulator aktual, lalu menguji perbandingan buta, penilaian, detail riwayat, kebijakan model, dan penyimpanan setelah proses aplikasi dihentikan. Uji berjalan pada Android API 26 dan 35, terpisah dari workflow build dan verifikasi tanda tangan. Hasil emulator tidak menggantikan uji perangkat fisik.

## Tahap berikutnya: Xemarux di staging

1. Backend staging memakai adapter OpenAI-compatible dengan asal tetap `https://ai.xemarux.com/v1`. Android memanggil backend NeXa, bukan endpoint provider langsung. Tidak ada API key atau endpoint provider yang dapat diedit dari klien.
2. Backend mengautentikasi akun pengelola, membatasi model pada katalog yang disetujui, dan memeriksa kebijakan lagi sebelum menjalankan tiap perbandingan. Status kontrol di Android bukan sumber otorisasi. Jangan menebak model atau mengandalkan label tampilan sebagai ID.
3. CI memakai upstream tiruan untuk memeriksa respons parsial, timeout, kuota, model nonaktif, dan kesalahan kredensial. Simpan hanya metadata yang diperlukan, misalnya latensi dan jumlah token apabila dilaporkan. Kunci milik backend disediakan melalui konfigurasi rahasia di lingkungan hosting, bukan dari APK atau commit. Pengujian live menunggu konfigurasi staging dan konfirmasi penggunaan gateway, kuota, serta aturan IP dari provider.
4. Setelah staging lulus, gunakan skenario yang sama dan penilaian buta untuk membandingkan kualitas, waktu respons, dan biaya. Jangan memakai hasil sintetis sebagai klaim keunggulan terhadap produk lain.

NeXa publik tidak perlu mewarisi UI pengelola. Ia kelak memakai backend yang sama melalui endpoint dengan hak akses berbeda; perubahan produksi memerlukan otorisasi server, riwayat audit, dan rollback.
