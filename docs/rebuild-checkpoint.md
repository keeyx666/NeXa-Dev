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

## Batch 2 — fondasi provider lokal selesai sebagian

Commit terbaru: [`e55ce57`](https://github.com/keeyx666/NeXa-Dev/commit/e55ce573019bd9cb7c3bdb741d19e9cb7a11fc07).

- Ada adapter OpenAI-compatible llama.cpp owner-only yang opt-in (`gateway/provider_router.py`) dengan endpoint loopback, daftar model eksplisit, validasi SSE, batas ukuran, dan penolakan model yang tidak diizinkan. Model lokal diprefix `local/` dan tidak masuk katalog/public policy.
- Ada tes protokol provider lokal dan circuit/fallback foundation di `checks/test_provider_router.py`; bukti CI terbaru [durable checks](https://github.com/keeyx666/NeXa-Dev/actions/runs/52957481988), [gateway deploy checks](https://github.com/keeyx666/NeXa-Dev/actions/runs/52957481887), dan [rebuild verification](https://github.com/keeyx666/NeXa-Dev/actions/runs/52957481941) sukses. Emulator [run 52957481957](https://github.com/keeyx666/NeXa-Dev/actions/runs/52957481957) masih berlangsung pada checkpoint sebelumnya.
- **Sesudah commit ini**, runtime belum mengaktifkan adapter lokal secara default; integrasi `GatewayRuntime`, public catalog filtering, capability metadata/health, dan uji API end-to-end masih pekerjaan berikutnya. Lucif tetap adapter aktif yang terverifikasi; provider lokal belum live-tested.

## Gerbang eksternal

- **Signing distribusi:** tetap belum terverifikasi. Provisioning [keystore asli dan pin](signing-permanent.md) dilakukan secara privat oleh owner. Jangan membuat kunci pengganti, menghapus data aplikasi, atau mengirim kredensial melalui chat.
- **Production:** [probe terakhir yang tercatat](https://github.com/keeyx666/NeXa-Dev/actions/runs/52915659446) gagal pada resolusi DNS; tidak menyatakan kondisi live saat ini. TLS, otorisasi akun, inferensi live dan pemulihan hosting perlu bukti terpisah. Tidak ada deploy atau perubahan DNS.
- **Batch 3–15:** tetap target lanjutan. APK publik, aktivasi pembayaran, dan rollout tetap di luar izin perubahan branch ini.

## Historis

Baseline sebelum vault dan backup portable: [`9de1180`](https://github.com/keeyx666/NeXa-Dev/commit/9de118000e6f9f529714cad7eb0b0796d21e532d), [runtime](https://github.com/keeyx666/NeXa-Dev/actions/runs/52894786815), [debug build](https://github.com/keeyx666/NeXa-Dev/actions/runs/52894786870), [gateway](https://github.com/keeyx666/NeXa-Dev/actions/runs/52894786861). Jangan menggunakan APK historis untuk downgrade vault atau memaksa update berbeda penandatangan.
