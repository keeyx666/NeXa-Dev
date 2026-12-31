# Nexa publik: kebijakan server benar-benar diterapkan (opt-in)

`NEXA_PUBLIC_API=0` adalah default. Mengaktifkannya memerlukan `NEXA_OWNER_POLICY=1` pada proses HTTP **dan worker**. Revisi awal menolak semua. Belum ada deployment production atau penerbit sesi publik/login yang dihubungkan oleh perubahan ini.

Endpoint terpisah:

- `GET /v1/public/models`: irisan model kebijakan owner dan katalog provider aktif.
- `POST /v1/public/chat/jobs`, `GET /v1/public/chat/jobs/{uuid}`, dan `POST .../{uuid}/cancel` mengikuti kontrak durable jobs yang sama.
- Sesi singkat harus diterbitkan control plane tepercaya setelah autentikasi akun, dengan subject stabil dan scope **public:chat**. APK/request tidak dapat memilih subject atau memberikan izin. Tidak ada endpoint penerbit sesi terbuka.

Setiap permintaan memeriksa subject dan flag `chat` dari revisi owner terkini. Model diperiksa pada admission dan sekali lagi oleh worker setelah claim sebelum inferensi. Penghapusan subject/penonaktifan chat juga menutup pembacaan hasil dan replay lama. Kebijakan disimpan dalam SQLite yang sama dan terbaca oleh worker yang dibuka ulang. Job yang dicabut sebelum dieksekusi menjadi terminal `model_not_allowed`, tidak dikirim ulang. Perubahan tidak dapat menarik kembali pemrosesan yang **sudah** diterima provider; lakukan cancel eksplisit bila diperlukan.

Route owner tetap owner-only. Tidak ada anonymous inference, streaming publik, attachment upload, workspace API atau MCP dalam patch ini. `capabilities` selalu melaporkan attachment/workspace false, walau flag draft owner true, agar fitur belum diimplementasikan tidak diklaim tersedia. Client tidak boleh memperlakukan feature flag sebagai izin menjalankan alat.

Sebelum membuka layanan publik: hubungkan login/penerbit sesi, atur rate limit dan concurrency per akun/IP di gateway tepercaya, batasi signup, uji rotasi/revokasi sesi, lindungi database/audit, lakukan load test dan verifikasi HTTPS serta Xemarux live. Batas job aktif global yang tersedia bukan perlindungan penyalahgunaan lengkap. NeXa Dev tetap aplikasi owner, bukan aplikasi Nexa publik yang selesai dirilis.
