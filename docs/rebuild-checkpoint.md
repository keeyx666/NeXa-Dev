# NeXa Dev — checkpoint branch rebuild

`mega-batch/nexa-dev-rebuild` berisi aplikasi owner `com.nexa.dev`, terpisah dari Nexa publik. Tidak ada merge ke `main` atau aktivasi production pada batch ini.

## Terverifikasi

- Commit [`84a8dbd`](https://github.com/keeyx666/NeXa-Dev/commit/84a8dbd028a960d8bbbb22e1265105dbb5b63d6b): [emulator API 26/35](https://github.com/keeyx666/NeXa-Dev/actions/runs/52868424344), [tes backend](https://github.com/keeyx666/NeXa-Dev/actions/runs/52868424365), dan [build/lint serta artifact debug](https://github.com/keeyx666/NeXa-Dev/actions/runs/52868424307#artifacts) lulus. Emulator mencakup alur offline, draf dua sesi, Model Lab, policy lokal, dan [durable job](resumable-chat-jobs.md) dengan fixture terpisah.
- Commit [`c7b1b9c`](https://github.com/keeyx666/NeXa-Dev/commit/c7b1b9c37075eb18cd9ee11afff78752b98d5fdc): [tes backend](https://github.com/keeyx666/NeXa-Dev/actions/runs/52869863878) lulus untuk liveness, kesiapan baca SQLite, dan backup privat. Ini implementasi operasional, bukan deployment.

## Batas yang masih berlaku

- Riwayat layar berhalaman 40 pesan. Penyimpanan masih snapshot maksimum 40 sesi, 200 pesan per sesi, 64.000 unit UTF-16 per pesan, dan 1.000.000 unit UTF-16 per snapshot. Target berikutnya: migrasi lokal transaksional ke SQLite, paginasi berdasarkan ID pesan, dan pembatasan konteks gateway yang independen. Jangan hapus snapshot lama sebelum hasil migrasi diverifikasi.
- Owner Console masih draft lokal. Kontrol model, fitur, dan akses Nexa publik memerlukan API owner terautentikasi, audit server dan rollback sebelum bisa diaktifkan.
- [Staging](gateway-runtime.md) masih menunggu hosting, TLS, penerbit sesi owner tepercaya, volume privat, dan verifikasi Xemarux. Batas lonjakan trafik dan antrean, heartbeat worker, retensi, dan latihan restore masih harus disiapkan sebelum buka akses publik.
- Attachment, workspace, memory/prompt, MCP, backup/restore Android, signing distribusi, dan Nexa publik belum selesai. APK debug bukan rilis production.
