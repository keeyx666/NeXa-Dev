# Mega batch 31 Desember 2026 — implementasi dan batas akses

Branch kerja tetap `mega-batch/nexa-dev-rebuild`. Tidak ada merge ke main, key distribusi buatan CI, deployment otomatis, penghapusan data pengguna atau perubahan DNS.

## Yang diimplementasikan

- Provisioning signing pemilik melalui `scripts/signing_setup.py`, backup privat di luar checkout, verifikasi alias private-key dengan keytool/CSR, empat Secrets via stdin gh, public certificate pin, penolakan penggantian key yang tidak cocok. Identitas signing asli tidak dirotasi otomatis.
- Release workflow membedakan unsigned audit dari distribusi installable, memeriksa pin sertifikat dan signature v2, serta gate setelah runtime API 26/35.
- Build regression APK satu kali untuk dua API dan retry terbatas khusus kegagalan transport dependensi. Error kompilasi, test atau emulator tidak di-retry untuk menyamarkan kegagalan.
- Public durable job API terpisah dan default OFF; subject/scope, flag chat, model policy, katalog aktif, isolasi akun, pencabutan akses dan pengecekan ulang sebelum inferensi diterapkan server-side. Attachment/workspace tetap tidak diklaim tersedia.
- Restore database server ke file baru dengan karantina queued/running, retensi UUID/fingerprint dan rollback public policy ke deny-all. Tidak mempromosikan DB live atau mengirim ulang job backup.
- Template Gunicorn/systemd/Nginx untuk single-host, WSGI loopback integration test, dan probe read-only fixed-host `api.hainexa.com` dengan TLS tervalidasi dan diagnostik tersanitasi.
- Backup Android JSONL streaming, parser flat ketat, UTF-8/field/record limits, footer dan transaksi additive restore. Staging uniqueness disk-backed dibuat/dihapus dalam transaksi yang sama; tidak menambah schema permanen. Token/secret tidak diekspor. UI Storage Access Framework, konfirmasi plaintext, additive import dan koordinasi rotasi layar.

## Akses yang masih diperlukan

Signing installable belum selesai sebelum pemilik memasok key asli (atau membuat key pertama di komputer pribadinya) dan provisioning Secrets berhasil. Tool MCP sesi ini tidak memiliki operasi penulisan Secrets atau terminal lokal pemilik. Jangan kirim password/keystore ke chat.

DNS/TLS/API production belum lulus probe. Template deployment dan test Gunicorn loopback bukan bukti server live. Diperlukan akses hosting/DNS, env privat, penerbit sesi owner tepercaya dan Xemarux live acceptance. Tidak ada provider key atau sesi production dipakai dalam CI ini.

Lampiran, workspace UI/API lengkap, memory/prompt dan MCP belum diimplementasikan dalam batch ini. Aplikasi Nexa publik final serta login pengguna publik juga belum selesai. Integrasi alat eksternal nantinya wajib allowlist server, batas hak akses dan konfirmasi untuk mutasi.

## Verifikasi

Bukti per commit dan tautan CI dicatat pada checkpoint setelah seluruh job terbaru selesai. Jangan memperluas hasil dari commit lama ke perubahan yang belum selesai diuji. Pengujian core backup di fixture Android membuktikan format SQLite roundtrip/rollback, bukan kompatibilitas semua penyedia cloud SAF atau uji perangkat fisik. File backup adalah plaintext; simpan di media privat/terenkripsi.
