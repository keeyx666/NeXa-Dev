# Build release NeXa Dev

Release: `debuggable=false`, `jniDebuggable=false`, R8/minify dan resource shrinking. Package `com.nexa.dev`, label `NeXa Dev`, min API 26, target 35. Origin tetap `https://api.hainexa.com`; build tidak mengaktifkan production.

## Signing permanen

Ikuti [provisioning pemilik](signing-permanent.md). Empat repository Secrets harus lengkap: `NEXA_RELEASE_KEYSTORE_BASE64`, `NEXA_RELEASE_STORE_PASSWORD`, `NEXA_RELEASE_KEY_ALIAS`, `NEXA_RELEASE_KEY_PASSWORD`. Tambahkan variable publik **NEXA_RELEASE_CERT_SHA256** dari sertifikat keystore yang sama. Script pemilik menyiapkan/memverifikasi semuanya tanpa password di argv/chat/source.

Workflow dispatch `require_signed=true` default mewajibkan material permanen dan pin. Konfigurasi kosong/parsial atau pin invalid gagal. Push biasa dapat menghasilkan **UNSIGNED audit**, berlabel not-installable, bila keempat Secrets kosong. Tidak ada fallback debug/QA untuk artifact distribusi. Keystore CI berada di direktori privat runner sementara dan dihapus pada cleanup.

Key yang sama wajib dipakai untuk update instalasi lama. Jangan membuat key pengganti, uninstall atau menghapus data untuk memaksa update. Simpan backup key+password di media privat terenkripsi milik pemilik.

Build lokal memakai env `NEXA_RELEASE_STORE_FILE`, `NEXA_RELEASE_STORE_PASSWORD`, `NEXA_RELEASE_KEY_ALIAS`, `NEXA_RELEASE_KEY_PASSWORD` lalu `gradle --no-daemon :app:lintRelease :app:assembleRelease`. Tanpa semua env, unsigned; jika parsial, ditolak. Local build harus diverifikasi pin secara terpisah sebelum distribusi.

## Verifikasi dan gate

Compiled manifest/metadata memeriksa package, label, launcher, SDK, non-debuggable, non-testOnly, cleartext OFF dan Android automatic backup OFF. Backup manual di layar Arsip tidak menyalakan automatic cloud backup.

Signed APK wajib lolos apksigner, certificate SHA-256 cocok satu pin pemilik, v2 aktif, bukan subject debug/QA. Artifact menyertakan commit, SHA256SUMS APK, metadata manifest, signing-status dan signer publik bila signed. Hash ZIP artifact berbeda dari hash APK di SHA256SUMS.

Release runtime API 26/35 memakai APK yang sama. Jika unsigned, hanya salinan QA diberi key ephemeral untuk emulator disposable; salinan/key QA tidak diunggah. Artifact asli tetap unsigned. Mapping R8 tersimpan terpisah. Job **Release readiness gate** mensyaratkan build dan kedua smoke lulus; upload artifact saja tidak berarti release passed.

Tes backup roundtrip/malformed rollback berjalan terpisah pada fixture Android. CI tidak membuktikan perangkat fisik, semua provider SAF/cloud, login owner atau inferensi live. Signed release pun tidak otomatis berarti ekosistem production siap.
