# Kapabilitas NeXa Dev

NeXa Dev tetap `com.nexa.dev` dengan basis native dari repo ini. Tidak menyalin paket/data/izin/aset/kredensial Nexus atau memigrasikan Hub otomatis.

| Kapabilitas | Implementasi dan batas |
| --- | --- |
| Chat/draf multi-sesi | SQLite privat, pagination 30 sesi/40 pesan; tanpa batas tetap jumlah arsip, tetap bergantung storage |
| Gateway | SSE dan durable jobs; prompt/UUID commit sebelum POST, status manual, tidak resubmit otomatis |
| Katalog/model | API owner dan irisan approved ID dengan katalog provider; production belum terverifikasi |
| Model Lab | Evaluasi sintetis dan kontrol lokal, bukan klaim kualitas/live |
| Backup/import chat | JSONL streaming, additive transaction, consent plaintext; token/secret tidak diekspor |
| Workspace/prompt/memory | Studio lokal dari Arsip, memory manual, konfirmasi append ke draf; bukan system prompt/server permission |
| Lampiran | Teks UTF-8 lokal terbatas; belum PDF/gambar/audio/upload API |
| MCP | Opt-in backend owner read-only dua tool; belum klien Android/server eksternal |
| Owner Console | Katalog, policy revision, audit, rollback; otorisasi server, tidak retry mutasi ambigu |
| Nexa publik | Policy enforcement pada durable job endpoint opt-in; login/aplikasi publik final belum selesai |
| Deployment/recovery | Template single-host, worker readiness, backup dan staging restore tanpa replay; bukan bukti live |
| Signing release | Keystore owner dan pin wajib untuk distribusi; audit unsigned bukan APK siap pasang |

Token sesi gateway bukan API key provider; tidak dipersistenkan atau diekspor otomatis. Mode offline tidak mengirim di background. Teks yang ditambahkan dari Studio harus ditinjau; jika nanti Kirim ditekan, konteks ikut sebagai user message dan dapat memuat instruksi dokumen yang tidak tepercaya.

Lihat [checkpoint per commit](rebuild-checkpoint.md), [Studio](studio-local.md), [backup Android](android-backup.md), [akses publik](public-access.md), [MCP](mcp-readonly.md) dan [signing](signing-permanent.md). CI host/emulator tidak membuktikan perangkat fisik, login/deployment production atau inferensi Xemarux live.
