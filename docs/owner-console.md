# NeXa Dev Owner Console

- **Catalog → Ambil katalog gateway** membaca `GET /v1/models` dengan sesi owner. Hanya ID model aktif yang diizinkan gateway ditampilkan. Tidak ada mutasi, redirect atau penyimpanan token/hasil katalog.
- **Overview → Kelola kebijakan server** membaca/mengedit model, subject akun terverifikasi serta flag `chat`, `attachments`, `workspaces`. Ini bukan tempat memasukkan email/password/kredensial. Perubahan dan rollback perlu konfirmasi. **Audit server** memuat jejak revisi gateway; menu **Audit trail** biasa tetap lokal.
- **Feature flags** utama tetap draft lokal; toggle itu bukan mutasi server.

API kebijakan default OFF (`NEXA_OWNER_POLICY=0`). Pada kegagalan koneksi setelah penerapan, baca revisi dan audit; aplikasi tidak mengulang mutasi otomatis. Sesi owner tidak disimpan. APK normal memakai HTTPS `api.hainexa.com`; fixture memakai loopback.

Kini kebijakan **diterapkan pada kode public durable jobs** jika `NEXA_PUBLIC_API=1` dinyalakan secara eksplisit pada HTTP dan worker. Lihat [akses publik](public-access.md). Scope publik tidak memberi akses owner. Revisi awal menolak semua; subject/flag chat diperiksa tiap request dan model diperiksa lagi sebelum inferensi. Lampiran/workspace belum tersedia walau flag disimpan.

Ini bukan bukti backend production terhubung. Login/penerbit sesi owner dan publik, DNS/TLS, deployment, rate limit per akun dan inferensi Xemarux live masih memerlukan konfigurasi serta acceptance test. Probe production adalah gate terpisah; CI lokal tidak menggantikannya.
