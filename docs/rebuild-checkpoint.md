# NeXa Dev — checkpoint branch rebuild

Ruang kerja owner `com.nexa.dev` (minimum API 26, target 35, compile 36), terpisah dari NeXa publik. Catatan ini hanya berlaku untuk branch `mega-batch/nexa-dev-rebuild`. Tidak ada perubahan ke `main`, DNS, hosting, atau deployment production.

## Batch 1 — baseline terverifikasi, 31 Desember 2026

Commit yang diuji: [`f20393b`](https://github.com/keeyx666/NeXa-Dev/commit/f20393b5fcf63835b0eaa63aef91928179198b43).

| Pemeriksaan | Bukti |
| --- | --- |
| Lint, debug build, metadata dan tanda tangan debug | [Rebuild verification](https://github.com/keeyx666/NeXa-Dev/actions/runs/52952361455) lulus |
| Gateway dan snapshot SQLite host | [Durable job checks](https://github.com/keeyx666/NeXa-Dev/actions/runs/52952361453) lulus |
| Runtime debug dan fixture Android API 26/35 | [Emulator smoke](https://github.com/keeyx666/NeXa-Dev/actions/runs/52952361377) lulus |
| R8, lint release, runtime release API 26/35 | [Release audit](https://github.com/keeyx666/NeXa-Dev/actions/runs/52952361379) lulus; [artifact bertanda UNSIGNED](https://github.com/keeyx666/NeXa-Dev/actions/runs/52952361379/artifacts/18324897071), **bukan APK distribusi** |

- Backup Chat dan Studio terenkripsi tersedia terpisah via Android SAF. Fixture menguji ekspor/impor multi-segmen, password salah, tag rusak, truncation, trailing bytes, ekspor terputus, isolasi format, rollback, dan cold reopen. Impor JSONL lama tetap eksplisit, tanpa otomatis jatuh kembali ke plaintext. Lihat [panduan backup](android-backup.md).
- Suite fixture juga mencakup vault SQLCipher/Keystore, data legacy, integritas dan kegagalan tanpa reset data. Bukti ini tidak menggantikan uji perangkat fisik, semua penyedia SAF, atau instalasi update di atas build owner lama.
- Regresi release API 35 yang dicatat di roadmap lama tidak muncul pada run di atas. Cakupan runtime API 31/32/36, kunci layar aplikasi, MFA/revokasi sesi owner, dan audit keamanan tambahan tetap pekerjaan terbuka.

## Gerbang eksternal

- **Signing distribusi:** tetap belum terverifikasi. Provisioning [keystore asli dan pin](signing-permanent.md) dilakukan secara privat oleh owner. Jangan membuat kunci pengganti, menghapus data aplikasi, atau mengirim kredensial melalui chat.
- **Production:** [probe terakhir yang tercatat](https://github.com/keeyx666/NeXa-Dev/actions/runs/52915659446) gagal pada resolusi DNS; tidak menyatakan kondisi live saat ini. TLS, otorisasi akun, inferensi live dan pemulihan hosting perlu bukti terpisah. Tidak ada deploy atau perubahan DNS.
- **Batch 2–15:** lanjut dari fitur yang sudah ada. Provider/model tambahan perlu persetujuan untuk konfigurasi nyata dan bukti live. APK publik, aktivasi pembayaran, dan rollout tetap di luar izin perubahan branch ini.

## Historis

Baseline sebelum vault dan backup portable: [`9de1180`](https://github.com/keeyx666/NeXa-Dev/commit/9de118000e6f9f529714cad7eb0b0796d21e532d), [runtime](https://github.com/keeyx666/NeXa-Dev/actions/runs/52894786815), [debug build](https://github.com/keeyx666/NeXa-Dev/actions/runs/52894786870), [gateway](https://github.com/keeyx666/NeXa-Dev/actions/runs/52894786861). Jangan menggunakan APK historis untuk downgrade vault atau memaksa update berbeda penandatangan.
