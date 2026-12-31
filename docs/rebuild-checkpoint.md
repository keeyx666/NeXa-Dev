# NeXa Dev — checkpoint branch rebuild

Branch `mega-batch/nexa-dev-rebuild` adalah aplikasi owner `com.nexa.dev`, bukan Nexa publik. Tidak ada merge ke `main` atau deployment production dalam batch ini.

- Pemulihan job Android tanpa kirim ulang dibuktikan di [CI API 26/35](https://github.com/keeyx666/NeXa-Dev/actions/runs/52868424344) pada penyimpanan lama. Suite yang sama tetap dijalankan setelah perpindahan ke SQLite, bersama uji [migrasi arsip](local-chat-archive.md). [Build/lint dan APK debug untuk integrasi SQLite](https://github.com/keeyx666/NeXa-Dev/actions/runs/52878429695#artifacts) lulus; lihat workflow emulator untuk status uji per commit.
- Gateway punya probe HTTP/baca SQLite, batas job aktif, backup privat, dan [retensi hasil](job-result-retention.md) yang tidak mengulang pekerjaan lama. Ini bukan bukti staging aktif. Heartbeat worker, uji pemulihan di host staging, penerbit sesi owner, HTTPS dan inferensi Xemarux live masih perlu disiapkan.
- [Owner Console](owner-console.md) membaca katalog dan dapat mengelola revisi kebijakan, audit serta rollback jika API staging diaktifkan. Kebijakan tidak membuka inferensi publik; otorisasi pengguna Nexa publik belum diterapkan.
- Lampiran, workspace, memory/prompt, MCP, backup/restore riwayat Android, signing distribusi dan Nexa publik belum selesai. APK debug bukan rilis production.
