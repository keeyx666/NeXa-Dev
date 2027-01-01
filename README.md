# NeXa Dev

NeXa Dev (`com.nexa.dev`) adalah aplikasi chat AI resmi milik pribadi, dikembangkan dan digunakan hanya oleh pemiliknya. Mendukung dua provider aktif: Lucif melalui lucif.ai dan provider lokal Ollama-compatible (`nexa-local/<model>`) di HP, dengan percakapan, katalog model, dan pemilihan model. Seluruh kode, desain, dan antarmuka dibuat orisinal untuk NeXa dengan UI/UX berbahasa Indonesia. Branch pengembangan aktif: `NeXa-Dev-Final`.

## Fitur

- **Obrolan**: percakapan tersimpan lokal di perangkat, tanpa batas jumlah pesan.
- **Provider AI**: satu provider aktif Lucif (origin `https://lucif.ai`), daftar model dipilih dari `NEXA_APPROVED_MODELS`; plus provider lokal Ollama-compatible di HP sebagai `nexa-local/<model>`. Tidak ada provider OpenAI, Claude, Gemini atau Xemarux.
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
- Kunci Lucif untuk gateway remote disimpan server-side, bukan di APK; kredensial provider yang diinput manual di APK disimpan dalam vault terenkripsi perangkat.
- Lalu lintas jaringan dibatasi ke HTTPS (`usesCleartextTraffic=false`).

## Gerbang rilis

- UI/UX orisinal NeXa: palet malam biru-ungu dengan aksen amber.
- Perubahan yang menyentuh produksi atau branch `main` memerlukan persetujuan pemilik.

Build release R8/non-debuggable sudah disiapkan, tetapi **APK unsigned tidak dapat dipasang langsung**. [Signing permanen](docs/signing-permanent.md) memakai keystore asli pemilik, empat GitHub Secrets dan pin sertifikat publik. Tidak ada key distribusi pengganti buatan CI. Pemilik Android dapat menggunakan [setup Termux](docs/signing-permanent.md#android-termux-provisioning-satu-kali) untuk membuat/menggunakan kembali key, memverifikasi backup terenkripsi dan mengisi Secrets langsung dari HP. Uji emulator QA tidak menjadikan artifact unsigned sebagai APK distribusi.

[Checkpoint](docs/rebuild-checkpoint.md) mencatat commit, CI dan batas bukti. [Gate production](.github/workflows/production-probe.yml) memeriksa fixed-host HTTPS secara read-only, terpisah dari build. Kelulusan host/emulator tidak membuktikan DNS/TLS, owner login, Lucif live atau recovery production.

## Dokumentasi

- [NeXa Dev — Ultimate Roadmap dan instruksi handoff](NEXA_DEV_ULTIMATE_ROADMAP.md)
- [Batch implementasi dan blocker](docs/batch-implementation.md)
- [Release dan verifikasi APK](docs/release-build.md)
- [Gateway runtime](docs/gateway-runtime.md), [deployment/recovery](docs/deployment-recovery.md), [worker readiness](docs/worker-readiness.md)
- [Owner Console](docs/owner-console.md), [akses publik](docs/public-access.md), [MCP read-only](docs/mcp-readonly.md), [katalog alat owner (metadata saja)](docs/tool-discovery.md)
- [Backup Android](docs/android-backup.md), [arsip lokal](docs/local-chat-archive.md), [Studio lokal](docs/studio-local.md)

## Kepemilikan

NeXa Dev adalah aplikasi resmi milik pemiliknya sendiri. Tidak untuk distribusi publik.

Tidak ada credential production, keystore distribusi atau provider secret yang boleh disimpan di repository, APK, chat atau artifact publik.
