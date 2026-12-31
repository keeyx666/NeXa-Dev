# NeXa Dev

Aplikasi native Android pemilik NeXa, package `com.nexa.dev` (API 26–35). Branch pengembangan aktif: `mega-batch/nexa-dev-rebuild`; situs statis pada `main` tidak otomatis memuat rebuild ini. Nexa publik adalah produk terpisah, bukan nama lain APK owner.

## Kapabilitas kode

- Chat/draf multi-sesi SQLite privat dengan pagination; mode offline hanya menyimpan, tidak menghasilkan jawaban palsu.
- Gateway SSE dan durable jobs; UUID disimpan sebelum POST, status/hasil dapat dicek manual tanpa pengiriman ulang diam-diam.
- Model Lab sintetis, katalog owner, kebijakan model/akun publik ber-revisi, audit dan rollback server-side.
- **Chat → Arsip**: backup JSONL streaming dan restore additive transaksional. Backup plaintext, bukan terenkripsi; tanpa token/secret.
- **Chat → Arsip → Studio lokal**: workspace, prompt/memory manual dan lampiran teks UTF-8. Penerapan konteks perlu konfirmasi, hanya mengubah draf dan tidak mengirim request.
- Public durable jobs opt-in dengan scope/subject/model enforcement; MCP owner read-only dua alat opt-in. Keduanya default OFF; bukan aplikasi publik/login atau integrasi server MCP eksternal yang selesai.
- Template Gunicorn/systemd/Nginx, progress worker, backup privat dan staging recovery tanpa replay otomatis.

## Gerbang rilis

Build release R8/non-debuggable sudah disiapkan, tetapi **APK unsigned tidak dapat dipasang langsung**. [Signing permanen](docs/signing-permanent.md) memakai keystore asli pemilik, empat GitHub Secrets dan pin sertifikat publik. Tidak ada key distribusi pengganti buatan CI. Pemilik Android dapat menggunakan [setup Termux](docs/signing-permanent.md#android-termux-provisioning-satu-kali) untuk membuat/menggunakan kembali key, memverifikasi backup terenkripsi dan mengisi Secrets langsung dari HP. Uji emulator QA tidak menjadikan artifact unsigned sebagai APK distribusi.

[Checkpoint](docs/rebuild-checkpoint.md) mencatat commit, CI dan batas bukti. [Gate production](.github/workflows/production-probe.yml) memeriksa fixed-host HTTPS secara read-only, terpisah dari build. Kelulusan host/emulator tidak membuktikan DNS/TLS, owner login, Xemarux live atau recovery production.

## Dokumentasi

- [NeXa Dev — Ultimate Roadmap dan instruksi handoff](NEXA_DEV_ULTIMATE_ROADMAP.md)

- [Batch implementasi dan blocker](docs/batch-implementation.md)
- [Release dan verifikasi APK](docs/release-build.md)
- [Gateway runtime](docs/gateway-runtime.md), [deployment/recovery](docs/deployment-recovery.md), [worker readiness](docs/worker-readiness.md)
- [Owner Console](docs/owner-console.md), [akses publik](docs/public-access.md), [MCP read-only](docs/mcp-readonly.md)
- [Backup Android](docs/android-backup.md), [arsip lokal](docs/local-chat-archive.md), [Studio lokal](docs/studio-local.md)

Tidak ada credential production, keystore distribusi atau provider secret yang boleh disimpan di repository, APK, chat atau artifact publik.
