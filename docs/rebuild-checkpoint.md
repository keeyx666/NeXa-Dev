# NeXa Dev — checkpoint branch rebuild

NeXa Dev (`com.nexa.dev`) adalah aplikasi pemilik yang terpisah dari NeXa publik. Branch `mega-batch/nexa-dev-rebuild` melanjutkan kode native milik repositori ini, bukan APK dari Hub.

## Batch Android

- Chat native: indikator mode, ruang sesi, transkrip dengan pemisahan pesan, state kosong, petunjuk gateway, indikator respons, aksi berhenti, dan padding system bars/IME. Navigasi tetap dapat digeser pada lebar sempit.
- Draf lokal memiliki checkpoint setelah jeda ketik dan ketika meninggalkan layar. Pembukaan ulang menandai balasan pending sebagai terputus tanpa mengirim ulang. Tidak ada perubahan skema data atau migrasi dari Hub.
- Gateway tetap memakai endpoint NeXa yang sudah ditetapkan. Pengaturan menjelaskan bahwa tindakan kirim juga menyertakan konteks sesi yang selesai, termasuk pesan offline. Token sesi tidak disimpan dalam snapshot dan tidak dipraisi ulang.
- Ikon launcher adaptive untuk API 26+, dengan varian monochrome API 33+.
- Owner Console native sudah tersedia dengan Overview, Catalog, Feature flags, dan Audit trail. Semua operasi pada tahap ini lokal dan diberi label draft; tidak ada klaim kontrol production.

## Gerbang dan batasan

Workflow `rebuild-check.yml` menjalankan regresi Model Lab, lint, kompilasi debug, pemeriksaan package/label/minSdk/launcher, verifikasi tanda tangan debug, dan checksum. Workflow emulator terpisah menguji alur chat offline, draf dua sesi, cold relaunch, Model Lab, dan policy lokal pada API 26/35.

Belum diklaim selesai: gateway Xemarux live, autentikasi owner server, katalog model production, mutasi rollout production, audit server, rollback, attachment, memory/prompt, workspace, MCP, backup/import, dan signing distribusi. Debug artifact bukan kandidat release production.
