# NeXa Dev Owner Console

NeXa Dev menyediakan ruang kerja lokal dan akses **baca saja** ke katalog gateway. Tetap terpisah dari Nexa publik.

- **Overview**: batas antara kontrol server dan state lokal.
- **Catalog** → **Ambil katalog gateway**: masukkan token sesi owner (bukan API key provider), lalu tekan **Ambil katalog**. Aplikasi membaca `GET /v1/models` dari origin yang ditetapkan saat build. Hanya ID model aktif yang diizinkan gateway ditampilkan. Token dan hasil katalog tidak disimpan, tidak ada redirect, dan tidak ada mutasi. Jika sesi ditolak, masukkan sesi owner aktif; tidak ada retry otomatis.
- **Feature flags**: draft lokal untuk menyiapkan rollout, bukan konfigurasi gateway.
- **Audit trail**: maksimal 100 tindakan lokal terbaru; bukan audit server.

Build debug/release biasa hanya menggunakan HTTPS `api.hainexa.com`; varian fixture memakai loopback. Infrastruktur staging/live dan penerbit sesi yang tepercaya tetap harus disiapkan. Mutasi model, fitur, dan akses Nexa publik masih memerlukan otorisasi server, audit, dan rollback sebelum dapat digunakan.
