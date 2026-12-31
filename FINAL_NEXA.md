# FINAL NeXa — Ecosystem Roadmap
31 Desember 2026 | Branch `mega-batch/nexa-dev-rebuild`

Dokumen induk ekosistem; detail teknis owner tetap mengikuti [Ultimate Roadmap](NEXA_DEV_ULTIMATE_ROADMAP.md) dan [checkpoint](docs/rebuild-checkpoint.md). Ini target, bukan klaim implementasi.

## Urutan eksekusi
- [ ] 01 Audit HEAD, CI, arsitektur dan checkpoint. Prioritas: diagnosis release smoke API 35, signing permanen, migrasi vault, backup terenkripsi dan production DNS/TLS.
- [ ] 02 UI native premium NeXa: composer, keyboard, Markdown, tabel, code, aktivitas agent, aksesibilitas, portrait/landscape.
- [ ] 03 AI Core: katalog capability, adapter provider resmi, routing, health, failover aman; Xemarux live harus dibuktikan.
- [ ] 04 Performance: TTFT, throughput, SSE, durable jobs, cancel/resume, RAM, baterai, idempotency.
- [ ] 05 Agent: plan/execute/verify/recover, coding, checkpoint, aktivitas real-time, persetujuan aksi sensitif.
- [ ] 06 MCP/GitHub/terminal: sandbox, izin granular, allowlist, audit, branch protection.
- [ ] 07 Web search/research: sumber, sitasi, browser berizin, mitigasi prompt injection.
- [ ] 08 Memory: lintas chat/proyek, retrieval, auto compact, kontrol pengguna, ekspor/impor dan penghapusan.
- [ ] 09 Multimedia: vision/OCR, image generation, audio/video, PDF/DOCX/XLSX/ZIP/source; validasi capability, ukuran, privasi.
- [ ] 10 Auth/cloud: MFA owner, sesi/revoke, akun publik terisolasi, sinkronisasi dan recovery.
- [ ] 11 Kredit: ledger server-side, estimasi biaya, metering token aktual, reservasi/settlement idempotent, refund/reconciliation, batas belanja. Owner tanpa kuota internal tambahan, tetap tunduk batas provider.
- [ ] 12 QRIS: integrasi merchant resmi setelah kelayakan dan verifikasi pihak penyedia; webhook signature, nominal server-side, anti replay, sandbox, rekonsiliasi. Jangan mengaktifkan transaksi nyata sebelum persetujuan dan pengujian.
- [ ] 13 Website hainexa.com dan API api.hainexa.com: responsif, chat web, akun, harga transparan, bantuan, status, unduh APK publik; audit DNS/hosting dahulu.
- [ ] 14 Owner Control Center: AI + owner, model, akun, kredit, biaya, maintenance, audit, rollback; AI tidak memberikan hak kepada dirinya.
- [ ] 15 Security/privacy: wajib sejak phase 01, bukan ditunda; secret backend, TLS, rate limit, isolasi akun, kebijakan data, dependency audit dan safety.
- [ ] 16 QA: unit/integration/E2E, Android API 26–36, signer pin, SHA-256, update tanpa uninstall, staging recovery, load test dan production probe.
- [ ] 17 Public release: APK publik terpisah dari com.nexa.dev, package/signing sendiri, tanpa hak admin; beta bertahap, dukungan, persetujuan owner sebelum deploy.
- [ ] 18 Continuous improvement: observability, feedback, regresi, biaya, kualitas model, patch keamanan.

## Aturan wajib
NeXa Dev adalah aplikasi owner native Android; NeXa publik dan website adalah klien terpisah. Jangan menyentuh main, repo KeeyX, membuat branch baru atau deploy tanpa arahan. Jangan commit secret. Pertahankan data dan signing. Tidak menjanjikan token unlimited atau kemampuan provider tanpa bukti. Semua phase wajib memiliki status, commit, hasil tes, blocker dan checkpoint. Security & stability dari roadmap teknis Batch 1 mendahului pengembangan fitur baru.

## Handoff
LANJUT FINAL NEXA — START FROM CHECKPOINT. Baca dokumen induk, Ultimate Roadmap dan checkpoint; audit HEAD/CI aktual, kerjakan prioritas belum selesai, commit hanya pada branch aktif dan verifikasi. Jangan mengulang pekerjaan atau mengklaim sukses tanpa bukti.
