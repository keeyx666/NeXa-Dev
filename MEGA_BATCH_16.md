# Mega Batch 16 — Kesetaraan Fitur dan Produktivitas Lanjutan NeXa Dev

Status: rencana, belum diimplementasikan. Audit roadmap, checkpoint dan kode terbaru terlebih dahulu; jangan menduplikasi fitur yang sudah tersedia. Khusus branch mega-batch/nexa-dev-rebuild.

## Kesetaraan fitur Public
- [ ] Model Battle: bandingkan respons beberapa model secara berdampingan.
- [ ] Split Chat: beberapa percakapan dengan tata letak adaptif.
- [ ] Smart Folder: pengelompokan, pencarian dan pengarsipan percakapan.
- [ ] Prompt Library: simpan, kategorikan, edit dan gunakan ulang prompt.
- [ ] Temporary Chat: tanpa memori permanen; jelaskan retensi penyedia.
- [ ] Floating Assistant dan widget Android: akses cepat dengan izin eksplisit dan kontrol privasi.
- [ ] Latar belakang chat kustom, keterbacaan dan personalisasi tema.
- [ ] Deep Research: riset bertahap, sumber dan verifikasi referensi.
- [ ] Pembuatan gambar melalui penyedia yang mendukung.
- [ ] Pencarian web dengan sumber.
- [ ] Sinkronisasi cloud: percakapan, pengaturan, konflik data dan keamanan.

## Integrasi dan kontrol pemilik
- [ ] Pertahankan Agent Engine, MCP, GitHub, Terminal, memori persisten, checkpoint otomatis, Projects, Artifacts, Knowledge Base, Skills, Plugins, Automation, Multi-Agent, suara dan multimodal; audit ketersediaannya sebelum mengklaim selesai.
- [ ] Integrasikan pengelolaan harga, kredit, promo, transaksi, refund, kuota dan hak akses Public melalui backend dengan autentikasi pemilik, audit log dan konfirmasi tindakan sensitif.
- [ ] Jangan terapkan Top Up atau kuota kredit internal kepada pemilik Dev; tetap patuhi batas dan biaya penyedia API.
- [ ] Pertahankan UI Dev yang berbeda dari Public, Bahasa Indonesia dan dukungan bahasa sistem yang sudah direncanakan.
- [ ] Jangan mengekspos alat internal, kredensial atau kontrol administratif kepada pengguna Public.

## Kriteria selesai
- Audit kesenjangan fitur terhadap roadmap Public terbaru dan tandai fitur yang sudah tersedia, parsial atau belum tersedia.
- Implementasikan hanya kesenjangan yang terverifikasi; uji regresi, keamanan, privasi, performa dan kompatibilitas Android.
- Perbarui checkpoint dan dokumentasi roadmap utama, verifikasi CI serta catat bukti pengujian. Jangan mengubah main, repository Public atau melakukan deployment produksi tanpa persetujuan.
