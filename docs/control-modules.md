# Modul kontrol NeXa Dev (batch 1 Januari 2027)

Lima modul server-side baru, semuanya default OFF lewat `NEXA_CONTROL_MODULES=1`.
Tidak ada modul yang memberi izin tambahan: semuanya hanya mempersempit akses.

## 1. Feature Flag Engine — `gateway/feature_flags.py`

Flag berbentuk `{"enabled": bool, "rollout": 0..100, "segments": [subject]}`.
Evaluasi deterministik: subject di `segments` selalu masuk, sisanya di-bucket
dengan SHA-256 `nama:subject` sehingga subject yang sama selalu dapat hasil sama.

- `GET /v1/owner/feature-flags` — revisi + seluruh flag.
- `PUT /v1/owner/feature-flags` — `{expected_revision, flags}`.
- `POST /v1/owner/feature-flags/rollback` — `{expected_revision, target_revision}`.
- `POST /v1/owner/feature-flags/kill` — `{expected_revision, name}`; mematikan satu
  flag segera tanpa menghapus segmentasinya.
- `GET /v1/owner/feature-flags/audit?before=N` — riwayat revisi.

Setiap tulis direvisi, diaudit, dan bisa di-rollback. Revisi basi ditolak 409.

## 2. Cost Guardian — `gateway/cost_guardian.py`

Metering memakai unit output aktual (UTF-16) yang dikembalikan provider, bukan
estimasi klien. Anggaran per subject dan per periode (`day`/`month`).

- `GET /v1/owner/cost` — ringkasan agregat (tanpa prompt, respons, atau kredensial).
- `PUT /v1/owner/cost` — `{subject, period, limit_micros}`.

Permintaan yang ditolak tidak pernah menghubungi provider dan tidak menulis baris
pemakaian. Tagihan provider tetap otoritatif; modul ini penjaga internal.

## 3. Permission Center — `gateway/permissions.py`

Grant terikat actor, action, scope, dan expiry (60 detik sampai 7 hari).

- `GET /v1/owner/permissions` — daftar grant beserta status kedaluwarsa.
- `POST /v1/owner/permissions` — `{actor, action, scope, ttl_seconds}`.
- `DELETE /v1/owner/permissions` — `{grant_id}`.
- `GET /v1/owner/permissions/audit?before=N`.

Aksi sensitif (`deploy`, `merge`, `delete`, `rotate_credential`,
`change_permission`, `change_billing`, `change_dns`) juga butuh approval owner
yang terikat pada scope yang sama. `revoke_actor` adalah emergency stop.

## 4. Knowledge Base & RAG — `gateway/knowledge.py`

Retrieval lokal deterministik (skor BM25-style), tanpa provider embedding.
Chunk maksimal 1.200 karakter dengan overlap 120; dokumen maksimal 200.000 karakter.

- `GET /v1/owner/knowledge?workspace=ID` — daftar dokumen.
- `POST /v1/owner/knowledge` — `{workspace, doc_id, title, text}`.
- `DELETE /v1/owner/knowledge` — `{doc_id, workspace}`; dokumen workspace lain tidak ikut terhapus.
- `POST /v1/owner/knowledge/reindex` — `{doc_id}`.

Pencarian dibatasi satu workspace sehingga dokumen tidak bocor lintas scope.
Setiap hit membawa sitasi `doc_id#chunk_index`. Blok konteks menandai isi
dokumen sebagai bukan instruksi tepercaya.

## 5. Automation Engine — `gateway/automation.py`

Jadwal dengan interval 60 detik sampai 30 hari. Slot diklaim atomik sebelum
aksi berjalan, jadi restart atau worker ganda tidak pernah menjalankan slot sama
dua kali. Kegagalan di-retry maksimal 5 kali lalu ditandai `failed`.

- `GET /v1/owner/automation` — daftar jadwal.
- `POST /v1/owner/automation` — `{name, action, interval_seconds}`.
- `DELETE /v1/owner/automation` — `{name}`.
- `POST /v1/owner/automation/pause|resume|cancel` — `{name}`.
- `GET /v1/owner/automation/runs?name=ID` — riwayat eksekusi.
- `GET /v1/owner/automation/audit?before=N`.

Jadwal tidak memberi izin: tugas yang dihasilkan tetap melewati batas izin dan
kebijakan yang sudah ada.

## 6. Autonomous Task Ledger — `gateway/orchestrator.py` + `gateway/orchestrator_api.py`

Batch 16: rencana tugas otonom dengan siklus Plan → Inspect → Execute → Test →
Verify → Report, ledger SQLite, audit, approval owner, dan resume.

- `GET /v1/owner/tasks` — daftar tugas terbaru (tanpa isi rencana).
- `POST /v1/owner/tasks` — `{task_id, goal, plan, budget}`; idempoten per UUID.
- `GET /v1/owner/tasks/{id}` — detail tugas.
- `POST /v1/owner/tasks/{id}/approve` — `{action}`; hanya untuk tugas yang
  menunggu approval aksi sensitif.
- `POST /v1/owner/tasks/{id}/pause`, `/resume` dan `/cancel`.
- `GET /v1/owner/tasks/{id}/audit?before=N` — jejak audit per tugas.

Langkah yang menyebut aksi sensitif (`deploy`, `merge`, `delete`, `dns`,
`billing`, `credential`, `signing`, `production`) berhenti di
`waiting_approval` sampai owner menyetujui aksi yang sama persis. Approval
terikat pada aksi, bukan pada tugas secara umum, dan dikonsumsi oleh satu
langkah: langkah sensitif berikutnya butuh approval sendiri. Route ini selalu
terpasang (owner-only) dan tidak bergantung pada `NEXA_CONTROL_MODULES`.

## Aktivasi

```
NEXA_CONTROL_MODULES=1
```

Tanpa variabel itu, seluruh route di atas tidak terpasang (404) dan modul tidak
dibuat. Ini menjaga perilaku gateway yang sudah ada tetap sama.

## Batas yang belum selesai

- Automation hanya mengeksekusi handler bernama (`backup`, `health`); aksi lain
  gagal tertutup dan tidak pernah menjadi eksekusi kode.
- Knowledge retrieval memakai workspace = subject owner; belum ada pemilihan
  workspace per percakapan.
- Cost Guardian memblokir saat anggaran habis, tetapi belum memotong di tengah
  stream yang sudah berjalan.
- UI Android sudah mencakup baca dan mutasi untuk izin, biaya, otomasi, flag,
  pengetahuan (baca, cari, hapus ber-scope workspace, reindex) dan tugas otonom.
- Penghapusan dokumen pengetahuan kini wajib menyebut `workspace`, sehingga
  dokumen milik workspace lain tidak ikut terhapus.
- Approval tugas otonom memeriksa goal tugas dan goal langkah; sebelumnya hanya
  goal langkah, sehingga tugas dengan goal sensitif bisa lolos tanpa approval.
