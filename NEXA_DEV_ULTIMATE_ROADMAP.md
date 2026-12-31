# NEXA_DEV_ULTIMATE_ROADMAP

Dokumen ini adalah peta jalan kanonik untuk **NeXa Dev**, aplikasi Android chat gateway
personal. Ia memisahkan apa yang sudah diverifikasi dari apa yang masih rencana, dan
menetapkan gerbang rilis yang tidak boleh dilewati.

> Status: dokumen hidup. Setiap batch yang selesai harus mengubah berkas ini, bukan
> membuat peta jalan baru.

---

## 1. Prinsip produk

1. **Owner first.** Semua kendali tingkat tinggi (model, kebijakan, backup, signing)
   milik owner dan hanya bisa dibuka lewat sesi terverifikasi.
2. **Public is opt-in.** Akses publik mati secara default. Ia hanya hidup bila owner
   mengaktifkannya lewat policy editor, dan tetap terbatas pada model yang disetujui.
3. **Data stays private.** Percakapan, prompt, dan artefak studio terenkripsi di
   perangkat. Ekspor selalu eksplisit, bernilai sekali pakai, dan dibatasi durasi.
4. **No silent replay.** Kegagalan jaringan tidak pernah memicu pengulangan call
   provider secara diam-diam.
5. **Fail closed.** Konfigurasi tidak lengkap, sertifikat hilang, atau state tidak
   konsisten selalu menghasilkan penolakan, bukan degradasi senyap.

---

## 2. Gerbang rilis

Sebuah rilis hanya boleh dibuat bila semua butir berikut berstatus **terverifikasi**:

| # | Gerbang | Bukti yang dibutuhkan |
|---|---------|------------------------|
| G1 | Build release APK tanpa fallback debug signing | Artefak CI + laporan `release_apk.py` |
| G2 | Sertifikat distribution tersematkan dan cocok | Verifikasi pinned signer |
| G3 | Vault SQLCipher lulus roundtrip cold reopen | Instrumentasi API 26 dan 35 |
| G4 | Backup dan restore arkive portable roundtrip | Instrumentasi `PortableBackupInstrumentation` |
| G5 | Public access mati secara default | Tes kebijakan dan admission gateway |
| G6 | Durable job tidak me-replay pekerjaan selesai | Tes retensi dan recovery |
| G7 | Tidak ada plaintext di log atau artefak | Audit source dan log |

---

## 3. Batch

### Batch 1 — Portable encrypted backup: SELESAI

- Format arkive streaming dengan catatan transactional.
- Envelope terautentikasi dengan verifikasi read-back.
- Finalisasi hanya setelah ekspor berhasil.
- Roundtrip chat dan studio terverifikasi di emulator API 26 dan 35.

### Batch 2 — Owner policy dan provider lokal: SELESAI

- Editor kebijakan transaksional dengan revisi, audit, dan rollback.
- Provider lokal owner-only, terisolasi dari katalog publik.
- Gagal tertutup pada katalog lokal yang rusak.
- Penolakan replay provider.

### Batch 3 — Deploy dan konfigurasi runtime: SELESAI

- Konfigurasi gunicorn, unit systemd, nginx, dan contoh env.
- Worker berdiri sendiri dengan graceful shutdown.

### Batch 9 — Public landing page: SELESAI

- Bagian produk, unduhan, status, dan bantuan yang accessible.

### Batch 13 — Lokalisasi: SELESAI

- Sumber daya ID dan EN dengan override locale.

### Batch 16 — Chief Orchestrator: SELESAI

- Deploy orchestrator ke runtime dan worker.

### Batch 4 — Studio lanjutan: BELUM DIKERJAKAN

- Versioning artefak studio.
- Diff antar versi.
- Ekspor selektif per artefak.

### Batch 5 — Observability: BELUM DIKERJAKAN

- Metrik durable job yang diekspos ke owner console.
- Jejak audit read-only untuk aksi owner.

### Batch 6 — Sinkronisasi lintas perangkat: BELUM DIKERJAKAN

- Restore arkive antar perangkat dengan konfirmasi eksplisit.
- Resolusi konflik tanpa kehilangan pesan.

### Batch 7 — Model routing lanjutan: BELUM DIKERJAKAN

- Rute fallback antar provider dengan batas biaya.
- Pelaporan outage per provider.

### Batch 8 — Owner Control Center penuh: BELUM DIKERJAKAN

- Persetujuan berjenjang untuk aksi sensitif.
- Riwayat persetujuan yang tidak bisa dihapus owner sendiri.

### Batch 10 — Akses publik berjenjang: BELUM DIKERJAKAN

- Free dan top-up entitlement.
- Kuota per identitas publik yang terverifikasi.

### Batch 11 — Streaming tingkat lanjut: BELUM DIKERJAKAN

- Resume stream setelah putus tanpa duplikasi teks.
- Backpressure pada worker.

### Batch 12 — Signing otomatis: BELUM DIKERJAKAN

- Rilis bertanda tangan dari Termux owner dengan verifikasi pin.

### Batch 14 — Performa dan baterai: BELUM DIKERJAKAN

- Ukur startup, streaming TTFT, dan konsumsi daya.

### Batch 15 — Dokumentasi operator: BELUM DIKERJAKAN

- Runbook insiden untuk gateway dan worker.

---

## 4. Yang sengaja tidak dikerjakan

- Replay otomatis pekerjaan yang sudah selesai.
- Backup implisit tanpa niat owner.
- Pengungkapan kredensial di log, artefak, atau dokumentasi publik.
- Penurunan SDK minimum atau target demi kompatibilitas dependensi.

---

## 5. Cara membaca dokumen ini

- **SELESAI** berarti ada bukti terverifikasi, bukan sekadar kode tertulis.
- **BELUM DIKERJAKAN** berarti belum ada implementasi.
- Setiap perubahan batch harus menyertakan bukti pada bagian gerbang rilis terkait.
