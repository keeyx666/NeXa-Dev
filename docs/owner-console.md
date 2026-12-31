# NeXa Dev Owner Console

- **Catalog → Ambil katalog gateway** membaca `GET /v1/models` dengan sesi owner. Hanya ID model aktif yang diizinkan gateway ditampilkan. Tidak ada mutasi, redirect, atau penyimpanan token dan hasil katalog.
- **Overview → Kelola kebijakan server** membaca dan mengedit daftar ID model, subjek akun yang sudah dikenal sistem autentikasi, serta flag `chat`, `attachments`, dan `workspaces` untuk Nexa publik. Daftar bukan tempat memasukkan email, kata sandi, atau kredensial. Perubahan dan rollback perlu konfirmasi. **Audit server** memuat jejak revisi dari gateway; menu **Audit trail** biasa tetap jejak lokal.
- **Feature flags** di navigasi utama tetap draft lokal; toggle tersebut tidak mengubah server.

API kebijakan nonaktif secara default. Lihat [cara menguji gateway staging](remote-policy.md). Pada kegagalan koneksi setelah penerapan, muat ulang revisi dan tinjau audit; aplikasi tidak mengulang mutasi secara otomatis. Sesi tidak dipertahankan setelah dialog ditutup atau aplikasi ditinggalkan. APK normal memakai HTTPS `api.hainexa.com`; APK fixture menggunakan loopback.

Kebijakan bisa disimpan melalui API yang diaktifkan tetapi **belum diterapkan ke layanan inferensi publik**. Belum ada deployment staging/live atau penerbit sesi owner terhubung pada batch ini.
