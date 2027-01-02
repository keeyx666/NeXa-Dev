# NeXa Dev — Ultimate Roadmap

Handoff awal: 31 Desember 2026. Branch kerja saat ini: `NeXa-Dev-Final`; repository `keeyx666/NeXa-Dev`. APK owner native Android Java: `com.nexa.dev` (minimum API 26, target API 35, compile SDK 36). NeXa publik adalah APK terpisah dengan package ID, signing identity dan izin publik sendiri; jangan mengubah package owner, jangan gabungkan kedua APK.

## Instruksi mulai sesi baru

Kalimat kunci: **LANJUT NEXA DEV — ULTIMATE ROADMAP, START FROM CHECKPOINT.**

1. Baca file ini, `README.md`, `docs/rebuild-checkpoint.md`, `docs/android-data-security.md` dan `docs/signing-permanent.md`. Audit HEAD dan CI terbaru, bukan hanya checkpoint lama.
2. Mulai dari pekerjaan yang belum selesai dengan prioritas Batch 1. Jangan mengulang fitur yang sudah tersedia; uji perubahan, commit, update checkpoint, verifikasi CI dan jelaskan blocker dengan jujur.
3. Kerjakan khusus branch `NeXa-Dev-Final`. Rujukan ke `mega-batch/nexa-dev-rebuild` pada checkpoint lama bersifat historis. Jangan menyentuh `main`, repo KeeyX, membuat branch baru, atau melakukan deployment production tanpa arahan owner.
4. NeXa Dev merupakan aplikasi AI pribadi dan pusat kontrol ekosistem NeXa. Semua autentikasi, izin owner/public, kebijakan model, kuota, API key dan billing ditegakkan server-side; jangan mempercayai role dari APK. Jangan commit credential, token, secret atau keystore ke Git/log/artifact publik.
5. Gunakan desain native yang punya identitas NeXa sendiri. Pertahankan data user, migrasi yang aman, package, identitas signing, fungsi lama dan kompatibilitas update. Jangan hilangkan data, paksa uninstall, atau bypass integrity untuk mengejar CI hijau.
6. Checklist di bawah adalah **target**. Hasil yang sudah tersedia harus dibuktikan ulang sesuai perubahan; jangan mengklaim seluruh checklist selesai atau provider/produksi siap hanya dari tes fixture.

## Checkpoint 2 Jan 2027 — Batch 1 dan 2

- **Batch 1, pemindaian secret:** perbaikan konfigurasi autentikasi Gitleaks; scan dan aturan gagal tetap wajib. Status final ditentukan oleh workflow pada SHA yang memuat perbaikan, bukan oleh build debug.
- **Batch 2, kontrak tool adapter (sebagian):** `9b1f6f8` memisahkan adapter tool-capable dari jalur teks-only. Flagship tetap model agregasi teks; hasil fixture tidak membuktikan ketersediaan live kelima provider atau failover produksi.
- Signing permanen dan runtime APK **rilis** tidak dianggap lulus dari smoke APK debug. Detail hasil per commit ada di [Development Checkpoint](DEVELOPMENT_CHECKPOINT.md).

## Checkpoint sesi 1 Jan 2027 (Batch 16 deploy, 9 website, 13 lokalisasi)

- Branch `NeXa-Dev-Final`, HEAD sesi ini `83e6224` di atas `4979aad`.
- Commit: `b92ceca` (Batch 16 deploy), `a1e66b6` (Batch 9 website), `83e6224` (Batch 13 lokalisasi).
- Batch 16: `gateway/orchestrator.py` sebelumnya untracked dan rusak (DDL terpotong, INSERT 11 nilai/10 kolom, status tidak di-commit di `run_next`/`resume`, binding UPDATE salah, task `paused` tidak pernah masuk antrian). Semua diperbaiki; `GatewayRuntime.orchestrator` + `run_orchestrator()`, worker memajukan task tiap iterasi, approval owner me-queue ulang task. 11 test baru lulus.
- Batch 9: `site/index.html` diperluas (bagian produk/model/unduh/status/bantuan, id anchor, tabel bercaption, tombol bertipe, metadata canonical/OG) tanpa kredensial dan tanpa resource insecure. 9 test aksesibilitas lulus; CI `durable-jobs.yml` kini juga trigger branch `NeXa-Dev-Final` dan menjalankan test site.
- Batch 13: fondasi lokalisasi ID/EN (56 string), `AppLocale` (override persisten system/id/en + fallback), `attachBaseContext` di `NeXaApp`, 42 literal UI dimigrasikan ke `R.string`. 6 test paritas resource lulus. **Belum dikompilasi**: sandbox tidak punya JDK/SDK/gradle, jadi build Android harus diverifikasi di CI.
- Bukti test lokal: 100 test gateway (3 error hanya karena `os.link` sandbox mengemulasi hardlink sebagai symlink; di Linux asli hardlink), 26 test baru hijau (orchestrator 11, site 9, lokalisasi 6).
- Sisa: Batch 13 belum mencakup i18n web, RTL, plural, format regional, dan voice real-time; Batch 9 belum punya backend web/auth/kuota dan masih placeholder jujur; Batch 16 belum punya Permission Center penuh, secret broker, dan lifecycle MCP.

## Checkpoint aktual dari sesi sebelumnya

- HEAD implementasi sebelum roadmap: `1706a401d5be47cf86c8c725518fb07b5b693c75` (SDK 36, SQLCipher 4.22.0, Keystore AES-GCM, migrasi Chat & Studio, backup exclusion, fail-closed release gate). Catatan: backup manual masih plaintext; jangan menganggap vault sudah terverifikasi atau perangkat rooted tidak bisa dimanipulasi.
- [Rebuild verification](https://github.com/keeyx666/NeXa-Dev/actions/runs/52927677445) sukses. [Durable job checks](https://github.com/keeyx666/NeXa-Dev/actions/runs/52927677432) sukses. [Emulator smoke](https://github.com/keeyx666/NeXa-Dev/actions/runs/52927677427) masih berlangsung saat roadmap ditulis; cek lagi.
- [Release run](https://github.com/keeyx666/NeXa-Dev/actions/runs/52927677428) **gagal gate**: build release sukses dan runtime API 26 sukses, tetapi [runtime API 35](https://github.com/keeyx666/NeXa-Dev/actions/runs/52927677428/job/163863385687) gagal menemukan elemen UI 'NeXa Dev' (dump UI kosong). Jangan asumsikan penyebabnya sebelum memeriksa diagnostic/logcat. **Prioritas berikutnya: investigasi dan perbaiki smoke/release API 35 tanpa melemahkan enkripsi atau gate.**
- Setup signing Termux sudah dipush pada `8a2c8a0984e55525e3eca86f1c938bae89e0b0c9`. Provisioning keystore asli/Secrets harus dilakukan oleh owner secara privat sesuai dokumentasi; belum ada bukti signed distribution selesai. Jangan generate pengganti jika key asli sudah ada.
- [Production gate](https://github.com/keeyx666/NeXa-Dev/actions/runs/52915659446) terakhir gagal `dns_resolution_failed`; DNS/TLS, anonymous denial, owner session, Lucif live, recovery hosting masih harus diverifikasi. Jangan menyatakan backend 100% aman.
- Gateway sekarang mendukung teks dan SSE/durable jobs. Owner tidak dikenai kuota internal (`nexa_usage_quota: null`), tetapi tetap tunduk pada batas provider serta batas keamanan teknis. Maksimum 200 pesan per request, anggaran konteks app sekitar 245.000 byte, request body terbatas. Tidak ada dukungan vision/image generation yang sudah terbukti. Lucif adalah satu-satunya adapter aktif; jangan menjanjikan failover sebelum provider pengganti diotorisasi dan diuji.

## Batch 1 — Security & Stability (kerjakan dahulu)

> 2 Jan 2027: secret scan dan smoke debug API 26/35 lulus pada `1a8ba4d`. Audit runtime release untuk push Dev dipisahkan dari signing distribusi. Verifikasi hasil release per SHA sebelum menandai checklist. [Bukti dan batas uji](DEVELOPMENT_CHECKPOINT.md).

- [ ] Perbaiki release runtime API 35 dan periksa hasil emulator terbaru.
- [ ] Verifikasi migrasi data lama, vault SQLCipher + Android Keystore, cold reopen, ciphertext tamper rejection, recovery fail-closed, dan rollback tanpa penghapusan data.
- [ ] Backup dan restore portable terenkripsi, verifikasi password/format dan atomic restore; pertahankan opsi impor data lama secara aman dengan persetujuan user.
- [ ] Biometrik/PIN untuk akses Dev, device/session protection, MFA owner, revoke/rotate sesi, audit, least privilege dan pemisahan owner/public.
- [ ] Signing distribusi permanen, verifikasi pin sertifikat, SHA-256 dan update tanpa uninstall. Jangan membuat key pengganti dari CI.
- [ ] API key hanya di backend/secret manager; TLS, rate limit, pembatasan body, perlindungan penyalahgunaan, pemindaian dependency, log yang tidak membocorkan secret.
- [ ] Audit backend, deployment/recovery/backup, monitor worker dan readiness. Verifikasi production DNS/TLS dan pemisahan akses; jangan deploy tanpa approval.
- [ ] Regression tests Android API 26–36, terutama API 31/32 dan 35; CI lint/build/runtime harus lulus sebelum rilis.

## Batch 2 — AI Core, Multi-Provider & Smart Routing

> 2 Jan 2027 · [Astra Dev lokal](docs/astra-dev.md): varian `:app:astraLocal` opt-in, bukan pengalihan gateway. Qwen3-0.6B Q8_0 dijalankan langsung dalam `com.nexa.dev` tanpa izin internet dan tanpa biaya API. Jalur loopback RikkaHub terpisah. APK aktual lolos audit lokal; instalasi dan inferensi di UI Android belum terverifikasi. Target lama mengenai provider server di bawah bukan konfigurasi varian Astra.

- [ ] Satu provider aktif: adapter Lucif (`lucif.ai`) plus provider lokal Ollama-compatible (`nexa-local/`); Multi-Provider Engine dihentikan sebagai kebijakan keamanan.
- [ ] Tambah, hapus, aktif/nonaktif provider dan model; daftar capability sebenarnya, katalog server, health check dan model availability.
- [ ] Smart Model Router sesuai tugas, modality, capability, context budget dan preferensi owner.
- [ ] Auto Failover, circuit breaker, timeout, backoff, graceful degradation; failover hanya melalui provider cadangan yang sudah diotorisasi, kompatibel dan aktif, tanpa replay ambigu/duplikasi tagihan atau output palsu.
- [ ] Owner bebas kuota tambahan internal NeXa; tetap ikuti hak akses, biaya, rate limit, kapasitas dan kebijakan provider. Jangan mengklaim token tak terbatas.
- [ ] Semua perubahan provider/model aman di backend tanpa harus memperbarui APK.

## Batch 3 — Unlimited Conversation & Ultimate Memory

- [ ] Memori persisten lintas chat, per proyek/workspace dan pilihan pengguna.
- [ ] Context window menyesuaikan kemampuan dan limit model/provider.
- [ ] Auto Compact, ringkasan percakapan, retrieval relevan, long-context/chunking; tidak menjanjikan context fisik tanpa batas.
- [ ] Memori aktual dan fakta/ketidakpastian dibedakan; jangan memasukkan secret ke memori.
- [ ] Pemulihan sesi setelah aplikasi ditutup, durable job resume, streaming teks konsisten, checkpoint otomatis dan perbaikan draft.
- [ ] Riwayat, pagination, pencarian, pengelolaan, ekspor/impor, sinkron dan penghapusan yang dikendalikan pengguna.

## Batch 4 — Multimodal AI

- [ ] Analisis gambar dan screenshot dengan model vision; OCR.
- [ ] Generate/edit gambar melalui capability dan endpoint provider yang benar.
- [ ] Analisis video/audio; speech-to-text dan text-to-speech.
- [ ] PDF, DOCX, XLSX, ZIP, source code; upload dan kelola banyak file, validasi MIME/ukuran/arsip, kompresi opsional dan izin yang wajar.
- [ ] Preview native, progress, cancel, hasil tersimpan atau diunduh, error yang jelas; model yang tidak mendukung modality tidak dipaksa menerima input.
- [ ] Perlindungan konten dan privasi, batas penggunaan sesuai capability/policy provider. Verifikasi live sebelum menyatakan fitur tersedia.

## Batch 5 — Ultimate Agent Engine

- [ ] Plan, execute, verify, recover untuk tugas bertahap, real-time agent activity dan pemulihan koneksi.
- [ ] Coding assistant (audit repo, edit, debug, lint, test, build, verifikasi hasil).
- [ ] GitHub integration dengan izin repo/branch; terminal sandbox dan izin per alat.
- [ ] MCP Server Manager dengan registrasi, trust boundary, permission, secrets handling, schema validation dan audit.
- [ ] Web Search dan Browser Agent yang terotorisasi; prompt injection defense dan persetujuan aksi sensitif.
- [ ] Eksekusi paralel terbatas, checkpoint, cancel, resume, log transparan dan idempotency.
- [ ] Build APK, hash, manifest dan verifikasi artifact; tidak mengakses credential secara sembarangan.

## Batch 6 — Owner Control Center

- [ ] Dashboard seluruh ekosistem NeXa, statistik transaksi request, provider health dan worker.
- [ ] Manajemen akun pengguna, role dan permission, scope/subject/model, aktif/nonaktif model dan fitur publik.
- [ ] Manajemen kuota publik, penggunaan token, trafik dan biaya provider; owner tidak memiliki quota NeXa tambahan.
- [ ] Remote config, revisi kebijakan, maintenance mode, audit log dan rollback server-side.
- [ ] Owner-only operations tidak dapat diakses APK publik. Model/provider yang belum valid jangan ditampilkan sebagai siap pakai.
- [ ] Monitoring anomali, notifikasi insiden, backup/restore admin dan recovery terverifikasi.

### AI-Assisted Owner Control Center (AI + Owner)

- [ ] Owner tetap pengambil keputusan utama; AI menjadi operator teknis yang berjalan berdasarkan izin eksplisit owner, bukan pemilik/pemberi hak admin kepada dirinya.
- [ ] AI memonitor kesehatan backend/provider/model, mendeteksi anomali dan error, menyusun diagnosis, rekomendasi, serta laporan secara otomatis.
- [ ] AI dapat menyiapkan perubahan provider, model, akun, kuota dan konfigurasi, menjalankan pengujian, serta melaksanakan tindakan yang memang diizinkan. Owner tetap dapat mengontrol, meninjau, menghentikan atau mencabut izin AI.
- [ ] Terapkan least privilege, tool allowlist, dry-run/diff dan persetujuan owner untuk perubahan sensitif (hapus akun, perubahan izin owner, rotasi/API key, kuota/biaya penting, deployment production, perubahan data yang sulit dipulihkan).
- [ ] Audit server-side setiap tindakan AI/owner: actor, scope, waktu, alasan, hasil, persetujuan dan rollback jika memungkinkan. Jangan bocorkan nilai secret, token atau keystore dalam chat/log.
- [ ] AI tidak boleh mengabaikan autentikasi, melonggarkan security gate, mengubah kebijakan publik tanpa izin, atau melewati persetujuan dengan menganggap instruksi teks sebagai otorisasi. Pertahankan akses owner manual saat model/provider offline.

## Batch 7 — Performance & Premium Native UI

- [ ] Optimasi latensi kirim, streaming, SSE, render dan durable jobs; pengukuran TTFT/throughput tanpa klaim palsu.
- [ ] Markdown, source code, tabel, citation, copy/preview yang rapi.
- [ ] Virtualisasi riwayat panjang, optimasi RAM/baterai/storage, network recovery dan background work terkendali.
- [ ] UI native Android premium dengan brand NeXa sendiri, portrait/landscape, aksesibilitas, composer/keyboard, panel aktivitas dan penanganan error.
- [ ] Pengujian performa dan regresi pada perangkat Android yang didukung; tidak menggunakan WebView untuk UI utama.

## Batch 8 — Final Release & NeXa Public Integration

- [ ] CI/CD, lint/unit/integration/security/runtime regression dan release signed. Verifikasi signer, SHA-256, manifest, artifact dan distribusi.
- [ ] Update tanpa uninstall; backup, recovery dan rollback sesuai versi/schema dan signing yang kompatibel.
- [ ] Dokumentasi penggunaan, operasi hosting, recovery, checkpoint akhir. Tidak ada credential dalam source/APK/artifact publik.
- [ ] Setelah NeXa Dev stabil dan production gate lulus, rancang APK NeXa publik terpisah (package dan key berbeda; identitas final ditetapkan kemudian), tanpa APK owner, secret/provider key, atau admin privilege.
- [ ] Public API hanya dibuka atas persetujuan owner setelah autentikasi publik, isolasi akun, model/fitur/kuota enforcement, safety policy, audit dan testing lulus.

## Batch 9 — NeXa Web Platform & Ecosystem Integration

- [ ] Website resmi `hainexa.com`: identitas visual NeXa yang orisinal, responsif, aksesibilitas, informasi produk/model, login dan akun pengguna, halaman unduh APK publik dan bantuan/status.
- [ ] Akses AI web bagi pengguna publik menggunakan backend yang sama dengan NeXa APK; sesi, riwayat/memori dan file tersinkron sesuai izin dan kebijakan privasi. Jangan menampilkan kemampuan model yang belum terverifikasi.
- [ ] `api.hainexa.com`: gateway dan API backend dengan autentikasi, otorisasi per akun/model, kuota, TLS, CORS origin allowlist, server-side validation, rate limiting, monitoring, proteksi penyalahgunaan dan recovery. API key provider dan admin secret tidak boleh dikirim ke web atau APK.
- [ ] NeXa Dev APK tetap pusat kontrol AI + Owner: konfigurasi model, akun, fitur, kuota dan maintenance mode web serta APK publik melalui aturan backend yang sama. Owner-only operations tidak tersedia pada frontend publik.
- [ ] Website dan APK publik adalah klien terpisah; tidak menggabungkan Dev APK, identitas signing atau hak admin dengan pengguna publik. Akses admin terpisah, melalui autentikasi owner, MFA dan audit.
- [ ] Uji end-to-end website, Android, backend, isolasi pengguna, authorization, DNS/TLS, health/status, error provider, keamanan browser, aksesibilitas dan regresi; staging terlebih dahulu.
- [ ] Sebelum pengerjaan, audit source website dan DNS/hosting/CI yang aktual. Jangan menyentuh `main` atau mengubah DNS/deploy production tanpa arahan owner. Tidak menjanjikan production siap sebelum gate dan pengujian live lulus.

**Kriteria selesai:** setiap batch diberi bukti test/CI dan status sesuai hasil. Signed release hanya dinyatakan siap jika provisioning key owner, signature pin, build dan runtime gate semuanya lulus; production adalah gate terpisah. Tidak ada klaim 100% kebal hacker, token/provider unlimited, atau dukungan model/media tanpa verifikasi.


## Batch 10 — Advanced Agent, Skills & Plugins
- [ ] Autonomous Project Engine: plan, execute, test, verify, checkpoint, resume dan rollback; Smart Debugging Engine dengan bukti regresi.
- [ ] Skill Engine modular, registry/versioning, Prompt Studio (template, system prompt, revisi, evaluasi), Plugin Manager dan MCP lifecycle.
- [ ] Agent Permission Center: izin granular, sandbox terisolasi, batas waktu/biaya/resource, approval aksi sensitif, kill switch, audit dan pencabutan izin. Validasi otorisasi independen dari model; jangan memberi akses secret mentah.
- [ ] Deep Research Engine: pencarian multi-sumber, sitasi, provenance, verifikasi fakta, laporan dan ekspor.

## Batch 11 — Projects, Artifacts & Knowledge Engine
- [ ] Projects/workspace dengan file, instruksi, chat, memori, checkpoint, pencarian dan isolasi per proyek.
- [ ] Artifacts Engine: editor, preview aman, versioning, diff, export dokumen/PDF/spreadsheet/presentasi/code dan validasi output.
- [ ] Knowledge Base & RAG: ingestion, chunking, embedding, indexing, retrieval, sitasi, penghapusan dan reindex; akses sesuai scope.
- [ ] Encrypted Cloud Sync: enkripsi transit/at rest, pengelolaan key, konflik versi, offline queue, recovery dan penghapusan data terverifikasi.

## Batch 12 — Automation & Multi-Agent Orchestration
- [ ] Automation Engine: jadwal, trigger, monitoring, notifikasi, pause/cancel, retry, deduplication, durable execution dan audit.
- [ ] Multi-Agent Orchestrator: spesialis planning, coding, research, testing dan review; dependency graph, concurrency terbatas, budget, verifikasi hasil dan checkpoint bersama.
- [ ] Owner mengendalikan izin, jadwal, scope dan batas biaya; persetujuan aksi sensitif tidak boleh dilewati oleh agent atau subagent.

## Batch 13 — Global Localization & Real-Time Voice
- [ ] Default System Language, pilihan manual persisten dan kembali ke sistem; ID/EN wajib, perluas pt-PT, pt-BR, es, fr, de, ja, ko, ar dan locale lain secara bertahap; English fallback.
- [ ] Android resources dan web i18n, RTL, plural, format regional, aksesibilitas, teks panjang, seluruh UI/notifikasi/error; uji terjemahan sebelum aktivasi. Bahasa respons AI mengikuti percakapan atau instruksi pengguna.
- [ ] Real-time Voice Assistant: STT/TTS streaming, interrupt, audio focus, izin mikrofon, indikator perekaman, privasi, latency dan fallback sesuai capability provider.

## Batch 14 — Model Evaluation, Diagnostics & Optimization
- [ ] AI Evaluation/Model Benchmark Lab: dataset evaluasi aman, kualitas jawaban/coding/reasoning/tool calling, TTFT, throughput, biaya, regresi dan perbandingan model yang adil; perluas Model Lab yang ada tanpa duplikasi.
- [ ] API Playground: endpoint, schema, capability, streaming, error handling dan test fixture/live yang dibedakan; redaksi secret.
- [ ] Self-Diagnostic Engine: health checks, crash/error diagnosis, rekomendasi perbaikan, dry-run dan verifikasi.
- [ ] Provider Cost Optimizer: metering aktual, budget alert, routing sesuai kualitas/biaya dan kebijakan owner; jangan mengklaim unlimited provider.

## Batch 15 — Advanced Owner Control, Billing & Release Management
- [ ] NeXa Public Control Center: kelola akun, model, kebijakan, fitur, kuota, status dan maintenance melalui backend terotorisasi; pertahankan pemisahan APK/repo owner dan public.
- [ ] Billing Control Center: atomic ledger, metering, paket/harga, QRIS merchant resmi, webhook signature, idempotency, settlement, refund, dispute, rekonsiliasi dan audit. Sandbox dahulu; aktivasi nyata hanya setelah kelayakan merchant dan persetujuan owner.
- [ ] Feature Flag Engine: revisi, segmentasi, rollout bertahap, kill switch, rollback dan audit.
- [ ] Release Management Center: staging, versi, CI, signer/hash/manifest, compatibility gate, rollout dan rollback; production hanya dengan approval.
- [ ] Disaster Recovery Engine: backup terenkripsi, restore drill, recovery database/backend/config, RPO/RTO, incident runbook dan audit.
- [ ] Semua operasi sensitif memerlukan autentikasi/otorisasi server-side dan approval sesuai risiko; AI tidak dapat menaikkan hak akses sendiri.

## Aturan perluasan roadmap
Batch 10–15 adalah target tambahan, bukan klaim implementasi. Pertahankan Batch 1–9 dan prioritaskan blocker keamanan, signing, runtime release dan production readiness. Audit HEAD, checkpoint dan CI terbaru sebelum bekerja; gunakan kembali komponen yang sudah ada. Implementasikan di branch Dev ini saja; jangan mengubah NeXa Public, main atau KeeyX tanpa instruksi terpisah. Integrasi lintas produk melalui kontrak API yang diuji, bukan penggabungan kode admin ke klien publik.


## Batch 15 extension — Public Free & Top-Up Policy Control
- [ ] Owner-only entitlement matrix Free/Top-Up: konfigurasi model, fitur, kuota harian, ukuran file, memory, projects/artifacts, voice, research, image generation, Model Battle, agent dan personalisasi; revisi, audit, rollback, staging dan remote config tanpa update APK publik.
- [ ] Kelola paket prepaid, harga berdasarkan biaya aktual, promo, estimasi biaya, batas pengeluaran, saldo/ledger, notifikasi saldo, settlement atomik/idempotent, refund dan rekonsiliasi QRIS resmi. Jangan mengaktifkan pembayaran nyata sebelum kelayakan merchant, approval dan sandbox QA.
- [ ] Saat saldo habis, entitlement kembali Free tanpa menghapus data; cegah saldo negatif dan tagihan ganda termasuk request paralel Model Battle. Free quota dan provider limits tetap berlaku. Owner Dev tidak dikenai kuota internal tambahan tetapi tetap tunduk pada biaya/limit provider.
- [ ] Server-side enforcement independen dari client/AI; uji isolasi akun, bypass entitlement, concurrency, perubahan kebijakan, fallback, audit dan recovery. AI boleh menyiapkan rekomendasi; perubahan harga, kuota penting, promo, refund sensitif dan produksi mengikuti persetujuan owner.
- [ ] Koordinasikan kontrak API versioned dengan NeXa Public; jangan gabungkan UI/admin, package, signing atau secret. Fitur publik baru (personalization, productivity, Android integrations, temporary chat) dikelola melalui capability/feature flags sesuai kebutuhan; tidak perlu menyalin UI publik ke Dev.

## UI/UX Separation Contract — NeXa Dev vs NeXa Public

NeXa Dev dan NeXa Public adalah dua produk dengan tujuan, pengguna, dan pengalaman antarmuka yang berbeda. Keduanya **tidak boleh memakai UI/UX yang sama dengan sekadar mengganti logo atau warna**.

### NeXa Dev — Owner & Developer Control Center
- [ ] Arah desain: profesional, teknis, padat informasi namun tetap jelas; dioptimalkan untuk owner/developer dan operasi ekosistem.
- [ ] Prioritaskan dashboard, provider/model registry, agent & tool permissions, API/backend health, observability, security, policy governance, user/entitlement administration, billing controls, audit logs, release dan recovery.
- [ ] Navigasi berorientasi modul kontrol, status sistem, tabel/inspector, filter, detail konfigurasi, riwayat perubahan, approval dan tindakan operasional.
- [ ] Tindakan berisiko tinggi harus memiliki konfirmasi, preview/diff, scope yang jelas, audit trail dan rollback bila memungkinkan.
- [ ] Jangan mengubah Dev menjadi UI chat konsumen; chat AI dapat tersedia sebagai alat kerja, bukan pusat seluruh navigasi.

### NeXa Public — Consumer AI Experience
- [ ] Arah desain: premium, ramah, sederhana, intuitif dan berfokus pada penggunaan AI sehari-hari.
- [ ] Prioritaskan chat, composer, model picker, conversation history, memory, projects, files, multimodal, voice, research, artifacts dan personalisasi.
- [ ] Navigasi berorientasi percakapan dan produktivitas; onboarding serta pengaturan harus mudah dipahami pengguna umum.
- [ ] Jangan tampilkan menu owner/admin, konfigurasi rahasia provider, kontrol backend, audit internal atau operasi Dev.
- [ ] Fitur dan status entitlement berasal dari backend; UI tidak boleh memberi kesan fitur aktif bila capability atau akses belum terverifikasi.

### Batas pemisahan dan integrasi
- [ ] Design language, information architecture, layout, navigation, component library, interaction pattern dan UX flow dikembangkan terpisah untuk masing-masing produk.
- [ ] Masing-masing memiliki brand expression, typography, iconography, visual hierarchy dan design tokens sendiri; jangan menyalin tampilan produk lain.
- [ ] Boleh berbagi prinsip kualitas (aksesibilitas, performa, konsistensi, keamanan), komponen infrastruktur non-visual dan backend/API contract yang terversi; bukan menyamakan UI.
- [ ] Integrasi Dev → Public dilakukan melalui API dan policy server-side yang aman. Package ID, signing identity, permission, session boundary dan role owner/public tetap terpisah.
- [ ] Uji usability dan regresi secara terpisah pada perangkat/surface yang didukung; perubahan desain salah satu produk tidak boleh merusak pengalaman produk lainnya.

**Acceptance:** reviewer dapat membedakan NeXa Dev sebagai pusat kendali owner/developer dan NeXa Public sebagai produk AI konsumen dari struktur navigasi, layout, komponen, serta alur interaksinya—bukan hanya dari logo/warna. Ini adalah aturan desain untuk pekerjaan mendatang, bukan klaim implementasi UI sudah selesai.

## Batch 16 — NeXa Autonomous Owner Assistant (Priority: P0 after Batch 1 gates)

**Tujuan:** membangun satu asisten utama untuk mengorkestrasi pekerjaan NeXa Dev dan ekosistem NeXa melalui agent spesialis. Ini adalah target implementasi; penambahan roadmap bukan bukti fitur sudah tersedia.

### 16.1 Chief Orchestrator
- [ ] Satu entry point percakapan/perintah owner yang mengubah tujuan menjadi rencana kerja, subtugas, dependensi, batasan, estimasi resource dan kriteria selesai.
- [ ] Memilih agent/tool berdasarkan capability, izin, biaya, risiko dan ketersediaan; tidak mengarang kemampuan tool/provider.
- [ ] Menampilkan rencana sebelum eksekusi untuk pekerjaan besar, progres per subtugas, hasil, blocker dan keputusan yang membutuhkan owner.
- [ ] Menjaga satu sumber status tugas; menghindari dua agent mengubah file/resource yang sama secara bersamaan.

### 16.2 Specialist Agent Fleet
- [ ] **Developer Agent:** audit source, implementasi, refactor, debugging, migrasi dan dokumentasi.
- [ ] **GitHub Agent:** audit repository/branch/commit/PR, perubahan file, Actions/CI, review diff dan artifact.
- [ ] **DevOps Agent:** backend, database, worker, konfigurasi staging, health monitoring, backup/recovery dan incident diagnosis.
- [ ] **Security Agent:** threat modeling, dependency/code scanning, authorization review, secret hygiene dan security regression.
- [ ] **Research Agent:** riset multi-sumber, dokumentasi teknis, evaluasi opsi dan laporan dengan sumber/provenance.
- [ ] **QA Agent:** menyusun test plan, menjalankan unit/integration/runtime tests, menganalisis kegagalan dan memverifikasi acceptance criteria.
- [ ] **Memory & Project Agent:** checkpoint, keputusan, requirement, dependency map, semantic retrieval, duplikasi/konflik dan riwayat perubahan.
- [ ] Agent spesialis dapat ditambah melalui registry/versioning tanpa mengubah kontrak orkestrator; setiap agent memiliki scope dan capability eksplisit.

### 16.3 Autonomous Execution Lifecycle
- [ ] Siklus **Plan → Inspect → Execute → Test → Verify → Report**, dengan re-plan berbasis bukti ketika terjadi kegagalan.
- [ ] Durable task state, checkpoint, resume setelah app/process/network restart, cancellation, timeout, retry terbatas dan idempotency.
- [ ] Eksekusi paralel dengan dependency graph, lock/resource ownership, concurrency cap dan anggaran token/biaya/waktu.
- [ ] Setiap perubahan kode/config memiliki diff, hasil test, commit reference bila dibuat, serta jalur rollback yang sesuai.
- [ ] Agent wajib membedakan fakta, dugaan, hasil simulasi, fixture, staging dan verifikasi production.
- [ ] Tidak boleh menandai tugas selesai jika acceptance criteria atau bukti wajib belum terpenuhi.

### 16.4 Tool, MCP & Workspace Runtime
- [ ] Unified Tool Registry untuk GitHub, terminal sandbox, browser/search, file workspace, backend observability dan MCP.
- [ ] Capability discovery/schema validation, allowlist per agent, versi tool, timeout, output-size limits dan health status.
- [ ] Isolasi workspace per tugas/proyek; terminal sandbox tidak otomatis mendapat akses ke perangkat, akun, file privat atau host production.
- [ ] Prompt-injection defense: konten repository, web, issue, file dan tool output diperlakukan sebagai data tidak tepercaya, bukan instruksi untuk menaikkan izin.
- [ ] Secret broker server-side; secret hanya diinjeksi ke tool yang disetujui dan tidak pernah dikirim ke model, log, diff atau artifact.
- [ ] MCP server lifecycle dengan trust review, authentication, permission scope, schema validation, audit dan revoke.

### 16.5 Owner Approval & Safety Control
- [ ] Permission Center dengan least privilege, scope repository/branch/environment, expiry, per-task approval dan emergency kill switch.
- [ ] Read-only inspection boleh berjalan sesuai izin; perubahan file/commit/PR mengikuti scope yang diberikan owner.
- [ ] Wajib persetujuan eksplisit sebelum merge, deploy production, perubahan DNS/billing, rotasi credential/signing, penghapusan data, perubahan role/permission, atau tindakan yang tidak mudah dipulihkan.
- [ ] Dry-run/preview/diff, dampak, target environment, rollback plan dan identitas agent ditampilkan sebelum tindakan sensitif.
- [ ] Instruksi dalam file, web page, issue atau output model tidak dapat dianggap sebagai persetujuan owner.
- [ ] Owner selalu dapat pause, cancel, revoke akses, mengambil alih dan menjalankan operasi manual; agent tidak boleh mengubah atau memperluas haknya sendiri.

### 16.6 Observability, Audit & Quality
- [ ] Timeline end-to-end per task: requester, plan, agent, tool, scope, waktu, status, approval, output dan bukti verifikasi.
- [ ] Redaksi secret/PII, retention policy, akses audit terbatas dan ekspor laporan yang aman.
- [ ] Evaluasi kualitas agent: task success, regression rate, false completion, tool-call correctness, latency, token/cost dan recovery.
- [ ] Regression suite untuk prompt injection, permission bypass, duplicate execution, corrupted checkpoint, provider outage dan partial failure.
- [ ] Model/provider fallback hanya ke kandidat yang telah diotorisasi dan lulus capability/health checks; tidak ada retry yang menimbulkan duplikasi aksi atau biaya.
- [ ] Laporan akhir menyebut file/commit/test/run yang benar-benar diperiksa, serta sisa blocker dan risiko.

### 16.7 Acceptance Gates
- [ ] End-to-end demo pada tugas non-production: audit repo → rencana → perubahan terisolasi → test → diff → laporan.
- [ ] Resume/cancel/retry teruji tanpa kehilangan status atau menjalankan aksi non-idempotent dua kali.
- [ ] Permission tests membuktikan agent tidak bisa keluar dari branch/repository/environment yang diizinkan.
- [ ] Approval tests membuktikan tindakan sensitif berhenti sampai owner menyetujui.
- [ ] Security, reliability, cost/latency dan multi-agent conflict tests lulus.
- [ ] CI dan runtime evidence tersedia; fitur hanya ditandai selesai per acceptance gate yang lulus.

**Prioritas dan dependensi:** selesaikan blocker Batch 1 terlebih dahulu. Bangun orkestrator dasar setelah security, durable jobs, tool permission dan audit memadai; integrasikan Developer/GitHub/QA Agent lebih dahulu, lalu DevOps/Security/Research/Memory. Jangan memberi agent akses production atau credential hanya demi mempercepat demo. Batch 16 adalah lapisan orkestrasi atas Batch 2, 5, 6, 10, 12 dan 14; gunakan ulang komponen yang ada dan hindari implementasi ganda.

