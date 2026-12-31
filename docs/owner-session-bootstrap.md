# Bootstrap sesi owner lewat operator host

Ini alat **operator tepercaya**, bukan endpoint login, self-service signup, MFA, atau bukti autentikasi production dari perangkat. Hanya jalankan pada shell administrasi host yang sudah diautentikasi, memakai environment layanan yang diinjeksi secara privat. Tidak mengeksekusi/source file konfigurasi dari internet dan tidak menulis secret baru.

Setelah host operator memperoleh environment `NEXA_OWNER_SUBJECT` dan `NEXA_SESSION_SECRET` asli dengan mekanisme hosting:

```sh
umask 077
install -d -m 700 /private/operator-session
python -m gateway.owner_session --output /private/operator-session/owner-session.private --ttl 900
```

Sesuaikan lokasi dengan direktori privat milik UID operator yang menjalankan alat. CLI meminta konfirmasi eksplisit `ISSUE OWNER SESSION`; menolak CI/pipeline non-interaktif, direktori group/world-readable, path relatif, symlink tujuan dan overwrite. Token ditulis satu kali mode 0600, tidak ke stdout, argv, log, chat, artifact atau clipboard. Output berhasil/ambigu harus diperiksa sebelum retry; jangan otomatis mengulang penerbitan.

Sesi menggunakan verifier server yang sudah ada, subject owner dari env dan scope `owner`, berlaku 15 menit default (rentang 60..3600 detik). Tidak menerima subject/scope dari klien dan tidak memberi scope publik. Jangan membagikan master `NEXA_SESSION_SECRET`; ia dapat menerbitkan sesi penuh. Transfer sesi singkat ke perangkat hanya melalui saluran rahasia yang disetujui pemilik, masukkan ke dialog Gateway/Owner Console yang sesuai, lalu hapus file lokal setelah selesai. Sesi tidak dicetak oleh tool dan tidak boleh ditaruh di issue/chat untuk meminta bantuan.

Bila sesi bocor, tutup akses dan lakukan revokasi/rotasi server terencana sesuai prosedur operator; CLI ini tidak punya endpoint revocation per-token. Login production/MFA serta penerbit sesi publik terhubung masih pekerjaan terpisah. Gunakan bootstrap hanya untuk staging/acceptance owner yang dikendalikan, bukan pengganti login pengguna publik.
