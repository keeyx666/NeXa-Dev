# NeXa Dev

NeXa Dev (`com.nexa.f`) adalah aplikasi chat AI multi-provider milik pribadi. Basis fiturnya mengadopsi konsep dari RikkaHub (rikkahub/rikkahub): dukungan banyak provider LLM, percakapan, katalog model, dan pemilihan model. Seluruh kode, desain, dan antarmuka ditulis ulang untuk NeXa dengan UI/UX orisinal dan berbahasa Indonesia. Tidak ada kode, aset, atau materi visual RikkaHub yang disalin. Branch pengembangan aktif: `NeXa-Dev-Final`; situs statis pada `main` tidak otomatis memuat branch ini. Nexa publik adalah produk terpisah, bukan nama lain APK owner.

## Fitur

- **Obrolan**: percakapan tersimpan lokal di perangkat, tanpa batas jumlah pesan.
- **Provider AI**: tambah provider OpenAI-compatible (endpoint, kunci API, daftar model) langsung dari aplikasi; kunci API hanya disimpan lokal.
- **Muat model**: tarik katalog model dari endpoint provider, pilih model aktif.
- **Karakter & Prompt Cepat**: persona sistem per karakter, pencarian percakapan, ekspor, prompt cepat.
- **Mode Demo**: tanpa provider, aplikasi tetap berjalan dengan jawaban contoh offline.
- **Mode & Model**: pilih model aktif per provider.

## Kapabilitas kode

- Gateway SSE dan durable jobs; UUID disimpan sebelum POST, status/hasil dapat dicek manual tanpa pengiriman ulang diam-diam.
- Model Lab sintetis, katalog owner, kebijakan model/akun publik ber-revisi, audit dan rollback server-side.
- **Chat → Arsip**: backup JSONL streaming dan restore additive transaksional. Backup plaintext, bukan terenkripsi; tanpa token/secret.
- **Chat → Arsip → Studio lokal**: workspace, prompt/memory manual dan lampiran teks UTF-8. Penerapan konteks perlu konfirmasi, hanya mengubah draf dan tidak mengirim request.
- Public durable jobs opt-in dengan scope/subject/model enforcement; MCP owner read-only dua alat opt-in. Keduanya default OFF; bukan aplikasi publik/login atau integrasi server MCP eksternal yang selesai.
- Template Gunicorn/systemd/Nginx, progress worker, backup privat dan staging recovery tanpa replay otomatis.

## Privasi & keamanan

- Tidak ada kredensial, signing key, atau secret di repository.
- Kunci API provider disimpan hanya di perangkat dan dikirim hanya ke endpoint yang diatur pengguna.
- Lalu lintas jaringan dibatasi ke HTTPS (`usesCleartextTraffic=false`).

## Gerbang rilis

- UI/UX orisinal NeXa: palet malam biru-ungu dengan aksen amber, bukan meniru RikkaHub.
- Perubahan yang menyentuh produksi atau branch `main` memerlukan persetujuan pemilik.

Build release R8/non-debuggable sudah disiapkan, tetapi **APK unsigned tidak dapat dipasang langsung**. [Signing permanen](docs/signing-permanent.md) memakai keystore asli pemilik, empat GitHub Secrets dan pin sertifikat publik. Tidak ada key distribusi pengganti buatan CI. Pemilik Android dapat menggunakan [setup Termux](docs/signing-permanent.md#android-termux-provisioning-satu-kali) untuk membuat/menggunakan kembali key, memverifikasi backup terenkripsi dan mengisi Secrets langsung dari HP. Uji emulator QA tidak menjadikan artifact unsigned sebagai APK distribusi.

[Checkpoint](docs/rebuild-checkpoint.md) mencatat commit, CI dan batas bukti. [Gate production](.github/workflows/production-probe.yml) memeriksa fixed-host HTTPS secara read-only, terpisah dari build. Kelulusan host/emulator tidak membuktikan DNS/TLS, owner login, Xemarux live atau recovery production.

## Dokumentasi

- [NeXa Dev — Ultimate Roadmap dan instruksi handoff](NEXA_DEV_ULTIMATE_ROADMAP.md)
- [Batch implementasi dan blocker](docs/batch-implementation.md)
- [Release dan verifikasi APK](docs/release-build.md)
- [Gateway runtime](docs/gateway-runtime.md), [deployment/recovery](docs/deployment-recovery.md), [worker readiness](docs/worker-readiness.md)
- [Owner Console](docs/owner-console.md), [akses publik](docs/public-access.md), [MCP read-only](docs/mcp-readonly.md)
- [Backup Android](docs/android-backup.md), [arsip lokal](docs/local-chat-archive.md), [Studio lokal](docs/studio-local.md)

## Lisensi proyek pihak ketiga

RikkaHub adalah proyek pihak ketiga berlisensi GPL-3.0. Proyek ini tidak menyalin source code RikkaHub; hanya mengadopsi konsep umum produk chat AI (multi-provider, percakapan, katalog model) yang diimplementasikan ulang dari nol.

Tidak ada credential production, keystore distribusi atau provider secret yang boleh disimpan di repository, APK, chat atau artifact publik.
