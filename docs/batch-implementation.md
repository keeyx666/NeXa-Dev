# Mega batch 31 Desember 2026 — implementasi dan batas akses

Branch tetap `mega-batch/nexa-dev-rebuild`, aplikasi owner `com.nexa.dev`. Tidak ada merge ke main, key distribusi buatan CI, deployment otomatis, penghapusan data pengguna atau perubahan DNS.

## Implementasi

- Signing pemilik melalui `scripts/signing_setup.py`: backup privat di luar checkout, verifikasi alias private key/password dengan keytool/CSR, empat Secrets via stdin gh, public certificate pin, larangan mengganti identitas yang sudah dipin. Tidak retry operasi tulis secara buta.
- Release workflow memisahkan unsigned audit dan distribusi installable. Signed APK wajib apksigner, pin owner tunggal, signature v2, compiled flags aman serta smoke API 26/35. Jika identitas sudah dipin tetapi Secrets hilang, push juga gagal; tidak downgrade diam-diam ke unsigned.
- Build regression APK sekali untuk dua API; retry terbatas hanya transport dependensi, tidak error kompilasi/test/emulator.
- Public durable jobs default OFF: scope/subject, chat flag, model policy, katalog aktif, isolasi akun, revocation dan pengecekan ulang worker sebelum inferensi. Public attachment/workspace API tidak diaktifkan.
- Server restore ke file baru: karantina queued/running, pertahankan UUID/fingerprint terminal, reset policy deny-all, hapus heartbeat lama. Tidak mempromosikan DB live atau mengirim ulang job backup.
- Template Gunicorn/systemd/Nginx, host-only bootstrap sesi owner ke file privat, heartbeat progress worker dan optional readiness. Template env baru mengaktifkan requirement worker.
- Fixed-host HTTPS probe read-only dengan TLS dan diagnostik tersanitasi. Workflow production menyimpan bukti timestamp/commit bahkan saat gate gagal. Tidak memakai token atau menjalankan inferensi pada CI production gate.
- Android backup JSONL streaming, UTF-8/field/record limits, parser ketat, footer dan additive restore satu transaksi. UI SAF, plaintext consent dan koordinasi rotasi; token/secret tidak diekspor.
- Studio lokal kini dapat dibuka **Chat → Arsip → Studio lokal**: SQLite workspace terpisah, prompt/memory manual, impor teks UTF-8 terbatas, konfirmasi sebelum menambah draf. Tidak ada auto-memory, upload file atau pengiriman chat otomatis. Pembatalan consent file mengaktifkan kembali kontrol UI.
- MCP default OFF: owner-only, dua tool read-only, batas request dan Origin allowlist; tidak ada arbitrary URL, shell, file, provider calls atau server eksternal.

## Batas fitur

Lampiran hanya teks UTF-8 lokal, bukan PDF/gambar/audio/OCR. Studio belum termasuk backup chat; hanya konteks yang sudah masuk draf/pesan ikut backup. Workspace bukan akun terpisah atau sinkronisasi cloud. MCP adalah fondasi JSON stateless, bukan klien Android/SDK interoperability lengkap. Nexa publik final serta login pengguna publik belum selesai.

## Penghambat eksternal

**Signing installable:** key asli/pertama harus dibuat/disediakan pemilik dan masuk ke empat Secrets + `NEXA_RELEASE_CERT_SHA256`. MCP sesi ini tidak menyediakan penulisan Secrets atau terminal komputer pemilik. Jangan mengirim password/keystore di chat. Dispatch `require_signed=true` adalah gate sebenarnya, bukan unsigned push audit.

**Production:** diperlukan hosting/VPS, DNS/TLS, env privat, approved model IDs nyata, trusted owner/public login dan acceptance Xemarux live. Template dan Gunicorn loopback bukan deployment. Periksa [checkpoint](rebuild-checkpoint.md) serta production evidence; jangan menyebut backend live hanya karena build hijau.

## Verifikasi

Bukti commit dan tautan CI ada pada checkpoint. Studio instrumentasi menguji pagination, isolasi workspace, UTF-8/batas, draf oversize/pending dan cold reopen pada SQLite Android terisolasi; UI suite menguji navigasi dan konfirmasi draf. Backup fixture menguji roundtrip dan rollback input invalid. Uji tersebut bukan kompatibilitas seluruh provider SAF, uji perangkat fisik, atau inferensi live.
