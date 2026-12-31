# Build release NeXa Dev

Build type `release` berbeda dari `debug`: `debuggable=false`, `jniDebuggable=false`, R8/minify dan resource shrinking aktif. Identitas tetap `com.nexa.dev`, label `NeXa Dev`, minimum API 26. Endpoint bawaan tetap HTTPS `https://api.hainexa.com`; build release tidak mengaktifkan atau membuktikan backend production.

## Signing distribusi

Workflow `.github/workflows/release-build.yml` memakai empat GitHub Actions repository secrets berikut jika tersedia lengkap:

- `NEXA_RELEASE_KEYSTORE_BASE64`: isi file keystore dalam Base64.
- `NEXA_RELEASE_STORE_PASSWORD`: password keystore.
- `NEXA_RELEASE_KEY_ALIAS`: alias private key.
- `NEXA_RELEASE_KEY_PASSWORD`: password private key.

Jangan menempelkan key/password di chat, source, issue atau artifact. Simpan backup keystore dan password di penyimpanan privat pemilik. Pembaruan aplikasi harus memakai sertifikat yang sama; key baru tidak dapat memperbarui APK lama yang memakai key berbeda. Jangan menghapus aplikasi/data untuk memaksa pembaruan.

Workflow tidak pernah memakai debug key atau membuat key distribusi sekali pakai sebagai pengganti. Jika semua secret belum tersedia, workflow menghasilkan APK **release unsigned**, dilabeli jelas dan belum dapat diinstal langsung. Konfigurasi parsial menyebabkan workflow gagal. Keystore CI hanya didekode ke direktori privat runner sementara dan dihapus setelah build.

Variabel lingkungan untuk build lokal/Gradle (keystore sudah berupa file):

- `NEXA_RELEASE_STORE_FILE`
- `NEXA_RELEASE_STORE_PASSWORD`
- `NEXA_RELEASE_KEY_ALIAS`
- `NEXA_RELEASE_KEY_PASSWORD`

```sh
gradle --no-daemon :app:lintRelease :app:assembleRelease
```

Tanpa seluruh variabel, build lokal release tetap unsigned. Tanpa salah satunya saat variabel lain terisi, konfigurasi ditolak. Tidak ada fallback ke `signingConfigs.debug`.

## Verifikasi dan artifact

Workflow memeriksa compiled manifest APK: package/label/min SDK/launcher benar, `debuggable`, `testOnly`, dan cleartext nonaktif, backup nonaktif. APK signed harus lolos `apksigner verify` dan tidak boleh memakai subject sertifikat Android Debug. Artifact menyertakan APK, metadata, commit, status signing, sertifikat publik bila signed, serta `SHA256SUMS`.

Runtime smoke API 26 dan 35 memakai salinan APK release yang sama. Bila unsigned, hanya salinan QA sementara ditandatangani dengan key uji ephemeral agar bisa dipasang pada emulator disposable. Salinan/key QA itu **tidak diunggah** dan bukan artifact distribusi. APK di artifact tetap unsigned. Smoke ini memeriksa offline composer, draf/sesi setelah force-stop, Model Lab, dan kontrol lokal, bukan inferensi live.

Mapping R8 disimpan sebagai artifact diagnostik terpisah untuk menelusuri crash versi release. APK release signed tidak otomatis berarti layanan production, autentikasi owner, atau seluruh fitur aplikasi sudah siap.
