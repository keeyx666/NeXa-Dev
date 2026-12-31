# Signing permanen: satu kali di perangkat pemilik

Tidak ada alat MCP pada sesi pengerjaan ini yang dapat menulis GitHub Secrets. Jangan kirim keystore/password lewat chat, issue, source, artifact publik atau clipboard bersama. CI tidak membuat kunci distribusi pengganti.

## Android (Termux): provisioning satu kali

Pada HP pemilik yang tepercaya, gunakan Termux resmi dan clone branch rebuild (bukan `main`). Periksa sumber `scripts/signing_termux.sh` dan `scripts/signing_setup.py` sebelum menjalankan:

```sh
pkg install -y git
git clone --single-branch --branch mega-batch/nexa-dev-rebuild https://github.com/keeyx666/NeXa-Dev.git "$HOME/nexa-signing-setup"
cd "$HOME/nexa-signing-setup"
bash scripts/signing_termux.sh
```

Wrapper memasang Python, OpenJDK 17, GitHub CLI, dan age, membuka login GitHub resmi bila belum login, lalu meminta izin penyimpanan Termux. Tidak perlu memilih password **signing**; dibuat secara acak. Pastikan ini benar-benar kunci distribusi pertama sebelum mengetik `CREATE FIRST PERMANENT KEY`.

- Keystore dan kredensial asli hanya disimpan di `$HOME/.local/share/nexa-signing/permanent-v1` (storage privat Termux). Tidak ada key/password di Git, log, atau chat.
- Di Downloads hanya ada arsip `.tar.age` terenkripsi yang dibuat sebelum upload. Pilih passphrase backup terpisah pada prompt age; simpan secara privat (jangan kirim ke siapa pun). Masukkan ulang untuk verifikasi dekripsi. Salin arsip terenkripsi ke penyimpanan offline/perangkat lain; baru konfirmasi `BACKUP VERIFIED`.
- Empat Actions Secrets dikirim langsung dari HP melalui GitHub CLI; digest sertifikat dipasang sebagai variable publik. Script tidak membuat kunci baru jika ada pin atau satu saja signing Secret.
- Jika key asli sudah pernah dibuat oleh setup ini, jalankan `bash scripts/signing_termux.sh --resume`. Jika upload sebelumnya parsial, periksa nama Secrets dan pin; hanya untuk key asli yang sama gunakan `--resume --replace-secrets`. Jika memiliki keystore distribusi lama dari tempat lain gunakan `--existing /path/private/original.p12 --alias ALIAS_ASLI`, bukan key baru.
- Setelah pengisian dan verifikasi metadata berhasil, wrapper mencoba dispatch release signed. Bila GitHub menolak karena workflow tidak terdaftar di default branch, minta push terkontrol ke branch rebuild; jangan merge ke main semata-mata untuk dispatch.
- Backup dipulihkan di terminal privat yang tepercaya: buat direktori baru privat (`umask 077; mkdir -m 700 recovery`), lalu `age -d /path/file.tar.age | tar -x -C recovery`. Jangan tampilkan isi kredensial ke layar/chat dan jangan ekstrak di storage bersama. Pakai key pemulihan asli saja. Jangan hapus data aplikasi agar update lolos.

## Linux/macOS: sebelum mulai

- Gunakan komputer pribadi tepercaya (Linux/macOS), Python 3, JDK `keytool`, dan GitHub CLI `gh`; login menggunakan `gh auth login` sebagai pemilik repo.
- Checkout branch `mega-batch/nexa-dev-rebuild`, baca/audit `scripts/signing_setup.py` sebelum menjalankannya.
- Jika pernah membagikan APK release bertanda tangan, **wajib gunakan keystore asli**. Key baru tidak dapat memperbarui instalasi berbeda sertifikat. Jangan uninstall atau menghapus data untuk memaksa update.

Untuk kunci distribusi pertama saja:

```sh
python3 scripts/signing_setup.py --new
```

Script meminta konfirmasi, membuat PKCS12 RSA 3072 dengan password acak, menyimpan key dan kredensial dalam direktori baru mode 0700 di luar Git checkout, lalu meminta verifikasi backup privat/offline sebelum mengunggah. File sensitif mode 0600. Direktori tidak pernah ditimpa. **Backup berisi key dan password; simpan salinannya di media terenkripsi milik pemilik.**

Jika sudah ada kunci asli:

```sh
python3 scripts/signing_setup.py --existing /path/private/original.p12 --alias ALIAS_ASLI
```

Password diminta tanpa echo. Script mengirim empat Secrets lewat stdin `gh`, bukan argumen command line, dan menyetel variable publik `NEXA_RELEASE_CERT_SHA256` dari sertifikat. Jangan mengarang nilai atau mengganti sertifikat hanya supaya CI hijau. Secret yang sudah ada tidak ditimpa kecuali pemilik secara eksplisit memilih `--replace-secrets` setelah memeriksa identitas key.

Bila operasi terputus/gagal, **jangan membuat key baru atau mengulang upload secara buta**. Periksa nama Secrets di Settings → Secrets and variables → Actions. Pertahankan folder backup lokal; lanjutkan memakai `--existing` dengan key yang sama jika memang perlu. Nilai Secrets tidak bisa dibaca balik dari GitHub.

## Build yang benar-benar installable

Jalankan workflow `NeXa Dev release` pada branch rebuild dengan input `require_signed=true` (default untuk dispatch). Konfigurasi kosong/parsial, pin hilang, sertifikat tidak cocok, debug/QA certificate atau signature v2 tidak valid menyebabkan gagal, bukan fallback.

```sh
gh workflow run release-build.yml --repo keeyx666/NeXa-Dev \
  --ref mega-batch/nexa-dev-rebuild -f require_signed=true
```

Workflow juga harus tersedia di default branch agar GitHub menerima dispatch; bila GitHub menolak karena workflow belum terdaftar di main, gunakan push terkontrol ke branch rebuild setelah provisioning, atau tambahkan entrypoint melalui review pemilik. Jangan merge seluruh rebuild hanya untuk tombol dispatch.

Pada push biasa, konfigurasi kosong tetap boleh menghasilkan **UNSIGNED audit** yang berlabel jelas. Kelulusan audit itu bukan bukti signing permanen selesai. Setelah Secrets lengkap, push memakai key permanen dan mewajibkan pin yang sama. Periksa job `Release readiness gate`, `signing-status.txt`, `signer-public.txt`, `release-verification.json`, commit dan SHA256SUMS sebelum distribusi. API 26/35 menggunakan APK release yang sama; unsigned hanya diberi signature QA pada salinan emulator yang tidak diunggah.

Keystore tidak pernah disimpan dalam repo. Gunakan prosedur terpisah dan persetujuan pemilik untuk rotasi/recovery key. Menyimpan fingerprint publik mencegah salah key pada CI, bukan pengganti perlindungan akun GitHub.

