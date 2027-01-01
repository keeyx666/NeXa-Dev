# Pinning TLS gateway NeXa Dev

Aplikasi hanya berbicara ke gateway `https://api.hainexa.com`. Pinning SPKI
mengikat APK ke kunci publik sertifikat gateway, sehingga CA yang disusupi atau
proxy MITM dengan sertifikat palsu tidak bisa membaca token sesi owner.

## Perilaku

- `NEXA_TLS_PINS` kosong: validasi TLS platform tetap berlaku, tanpa pin.
- `NEXA_TLS_PINS` berisi satu atau lebih pin: rantai sertifikat wajib cocok
  dengan salah satu pin. Tidak cocok berarti koneksi ditolak (fail-closed).
- Pin dicocokkan ke seluruh rantai, jadi pin sertifikat leaf maupun intermediate
  sama-sama sah. Sertakan minimal dua pin (leaf sekarang + cadangan) agar
  rotasi sertifikat tidak memutus aplikasi.
- Nilai pin masuk ke `BuildConfig.TLS_PINS` saat build, bukan hardcoded di
  source. Karakter kutip, backslash, dan newline ditolak oleh Gradle.

## Mengisi pin

Ambil SPKI SHA-256 sertifikat yang sedang aktif:

```bash
openssl s_client -connect api.hainexa.com:443 -servername api.hainexa.com </dev/null \
  | openssl x509 -pubkey -noout \
  | openssl pkey -pubin -outform der \
  | openssl dgst -sha256 -binary | openssl enc -base64
```

Ulangi untuk sertifikat intermediate (rantai dari `openssl s_client -showcerts`)
bila ingin pin cadangan. Gabungkan dengan koma:

```
NEXA_TLS_PINS=PinLeafBase64,PinIntermediateBase64
```

Simpan sebagai GitHub Actions **variable** `NEXA_TLS_PINS` (bukan secret,
karena nilainya publik dan hanya mengikat kunci, bukan rahasia). Workflow
`release-build.yml` meneruskannya ke `assembleRelease`.

## Status saat ini

`api.hainexa.com` belum memiliki record DNS, sehingga pin belum bisa diambil
dari host build. Selama `NEXA_TLS_PINS` kosong, APK memakai validasi TLS
platform. Setelah DNS dan sertifikat aktif, isi variable tersebut lalu build
ulang rilis.

## Verifikasi

`checks/TlsPinCheck.java` menguji parser pin, perhitungan SPKI, dan perilaku
fail-closed di host JVM tanpa dependensi Android. Workflow rilis menjalankannya
sebelum `assembleRelease`.
