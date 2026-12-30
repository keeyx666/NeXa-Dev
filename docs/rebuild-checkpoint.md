# NeXa Dev — checkpoint branch rebuild

NeXa Dev (`com.nexa.dev`) adalah aplikasi pemilik yang terpisah dari NeXa publik. Branch `mega-batch/nexa-dev-rebuild` melanjutkan kode native milik repositori ini, bukan APK dari Hub.

## Batch Android

- Chat native: indikator mode, ruang sesi, transkrip dengan pemisahan pesan, state kosong, petunjuk gateway, indikator respons, aksi berhenti, dan padding system bars/IME. Navigasi tetap dapat digeser pada lebar sempit.
- Draf lokal memiliki checkpoint setelah jeda ketik dan ketika meninggalkan layar. Pembukaan ulang menandai balasan pending sebagai terputus tanpa mengirim ulang. Tidak ada perubahan skema data atau migrasi dari Hub.
- Gateway tetap memakai endpoint NeXa yang sudah ditetapkan. Pengaturan menjelaskan bahwa tindakan kirim juga menyertakan konteks sesi yang selesai, termasuk pesan offline. Token sesi tidak disimpan dalam snapshot dan tidak dipraisi ulang.
- Ikon launcher adaptive untuk API 26+, dengan varian monochrome untuk API 33+. Model Lab dan kontrol lokal tetap memakai implementasi yang ada.

## Gerbang dan batasan

Workflow `rebuild-check.yml` menjalankan regresi Model Lab, lint, kompilasi debug, pemeriksaan package/label/minSdk/launcher, verifikasi tanda tangan debug, dan checksum. Hanya run dengan SHA yang cocok yang membuktikan hasil untuk commit ini. Debug artifact bukan kandidat release atau bukti bahwa alur UI lolos uji runtime.

Checklist runtime berikutnya: peluncuran API 26/35, IME/landscape serta font besar, draf pada dua sesi, force-stop saat SSE staging, pembatalan, penolakan akses/kuota, dan retensi riwayat saat storage penuh. Gateway Xemarux live, desain ulang Model Lab, owner console jarak jauh, audit server, dan signing distribusi belum diklaim selesai.
