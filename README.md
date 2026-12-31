# NeXa Dev

NeXa Dev (`com.nexa.dev`) adalah aplikasi chat AI multi-provider milik pribadi. Basis fiturnya mengadopsi konsep dari RikkaHub (rikkahub/rikkahub): dukungan banyak provider LLM, percakapan, katalog model, dan pemilihan model. Seluruh kode, desain, dan antarmuka ditulis ulang untuk NeXa dengan UI/UX orisinal dan berbahasa Indonesia. Tidak ada kode, aset, atau materi visual RikkaHub yang disalin.

## Fitur

- **Obrolan**: percakapan tersimpan lokal di perangkat, tanpa batas jumlah pesan.
- **Provider AI**: tambah provider OpenAI-compatible (endpoint, kunci API, daftar model) langsung dari aplikasi; kunci API hanya disimpan lokal.
- **Muat model**: tarik katalog model dari endpoint provider, pilih model aktif.
- **Mode Demo**: tanpa provider, aplikasi tetap berjalan dengan jawaban contoh offline.
- **Mode & Model**: pilih model aktif per provider.

## Privasi & keamanan

- Tidak ada kredensial, signing key, atau secret di repository.
- Kunci API provider disimpan hanya di `SharedPreferences` aplikasi dan dikirim hanya ke endpoint yang diatur pengguna.
- Lalu lintas jaringan dibatasi ke HTTPS (`usesCleartextTraffic=false`).

## Prinsip

- UI/UX orisinal NeXa: palet malam biru-ungu dengan aksen amber, bukan meniru RikkaHub.
- Perubahan yang menyentuh produksi atau branch `main` memerlukan persetujuan pemilik.

## Lisensi proyek pihak ketiga

RikkaHub adalah proyek pihak ketiga berlisensi GPL-3.0. Proyek ini tidak menyalin source code RikkaHub; hanya mengadopsi konsep umum produk chat AI (multi-provider, percakapan, katalog model) yang diimplementasikan ulang dari nol.
