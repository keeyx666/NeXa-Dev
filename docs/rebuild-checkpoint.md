# NeXa Dev — checkpoint branch rebuild

Branch `mega-batch/nexa-dev-rebuild` adalah aplikasi owner `com.nexa.dev`, bukan Nexa publik. Tidak ada merge ke `main` atau deployment production dalam batch ini.

## Kandidat terverifikasi — 31 Desember 2026

Commit kode dan APK: `9de118000e6f9f529714cad7eb0b0796d21e532d`. Bukti di bawah berlaku untuk commit tersebut, bukan otomatis untuk perubahan kode sesudahnya.

| Pemeriksaan | Hasil | Bukti |
| --- | --- | --- |
| Backend durable jobs | 45 tes lulus | [Run 52894786861](https://github.com/keeyx666/NeXa-Dev/actions/runs/52894786861) |
| Snapshot SQLite host | 5 tes lulus, termasuk WAL belum checkpoint dan kegagalan baca sidecar | [Run 52894786861](https://github.com/keeyx666/NeXa-Dev/actions/runs/52894786861) |
| Model Lab, lint, assemble debug, metadata dan tanda tangan APK | Lulus | [Run 52894786870](https://github.com/keeyx666/NeXa-Dev/actions/runs/52894786870) |
| Runtime Android API 26 | Lulus: composer/draf, durable jobs, migrasi arsip dan Owner Console | [Job 163755249004](https://github.com/keeyx666/NeXa-Dev/actions/runs/52894786815/job/163755249004) |
| Runtime Android API 35 | Lulus: suite yang sama, termasuk navigasi sesi lama → terbaru → lama | [Job 163755248532](https://github.com/keeyx666/NeXa-Dev/actions/runs/52894786815/job/163755248532) |

[Run emulator 52894786815](https://github.com/keeyx666/NeXa-Dev/actions/runs/52894786815) selesai sukses pada `2026-12-31T03:44:27Z`. Pengujian memakai emulator CI disposable dan APK fixture terpisah; tidak membaca atau menghapus data perangkat pengguna, dan tidak menguji inferensi production.

Perbaikan batch ini:

- Pembaca snapshot fixture menghentikan proses aplikasi, memeriksa sidecar dengan builtin shell di bawah UID fixture, lalu menyalin database beserta `-wal`/`-shm` yang ada. Kegagalan membaca file yang dinyatakan ada tidak diabaikan.
- Tombol `Sesi lebih lama` dipindah ke atas ListView dengan tinggi terbatas agar tetap terlihat di layar kecil. Halaman lama menyediakan `Sesi terbaru`.
- Uji runtime [arsip lokal](local-chat-archive.md) membuktikan rollback impor invalid, snapshot lama tetap utuh, navigasi pesan dan sesi dua arah, 41 sesi, 201 pesan pada sesi pilihan, pilihan sesi setelah force-stop, serta status SSE terputus dan UUID durable pending yang tetap tersimpan.

## APK debug kandidat

- [Unduh artifact 18300203083](https://github.com/keeyx666/NeXa-Dev/actions/runs/52894786870/artifacts/18300203083), bernama `NeXa-Dev-rebuild-debug-9de118000e6f9f529714cad7eb0b0796d21e532d`.
- ZIP berisi `NeXa-Dev-rebuild-debug.apk`, `badging.txt`, `commit.txt`, dan `SHA256SUMS`. Ekstrak ZIP untuk memperoleh APK; unduhan artifact GitHub dapat meminta login.
- Package `com.nexa.dev`, label `NeXa Dev`, minimum Android API 26. Tanda tangan debug terverifikasi; ini bukan signing distribusi atau rilis production.
- Artifact berakhir pada `2027-01-07T03:35:02Z`. Digest ZIP adalah `sha256:00569e6a4a92ed98c5e44bcd4dd34548378c9b1bd8f976720484d665c0f12135`, **bukan hash APK**; hash APK ada di `SHA256SUMS` dalam ZIP.
- Kompatibilitas pembaruan di atas APK lama bergantung pada kesamaan sertifikat penandatangan. Jangan menghapus aplikasi/data untuk memaksa instalasi; backup/restore riwayat Android belum tersedia. Jangan downgrade ke build arsip JSON lama untuk mengakses pesan baru SQLite.

## Batas kesiapan dan pekerjaan berikutnya

- Gateway punya probe HTTP/baca SQLite, batas job aktif, backup privat, dan [retensi hasil](job-result-retention.md) yang tidak mengulang pekerjaan lama. Ini bukan bukti staging aktif. Heartbeat worker, uji pemulihan di host staging, penerbit sesi owner tepercaya, HTTPS dan inferensi Xemarux live masih perlu disiapkan/diverifikasi.
- [Owner Console](owner-console.md) membaca katalog dan dapat mengelola revisi kebijakan, audit serta rollback jika API staging diaktifkan. Kebijakan tidak membuka inferensi publik; otorisasi pengguna Nexa publik belum diterapkan.
- Lampiran, workspace, memory/prompt, MCP, backup/restore riwayat Android, signing distribusi dan Nexa publik belum selesai. Kelulusan CI tidak membuktikan gateway live dapat diakses dari perangkat pengguna.
