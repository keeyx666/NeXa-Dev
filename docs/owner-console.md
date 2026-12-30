# NeXa Dev Owner Console

Owner Console pada branch `mega-batch/nexa-dev-rebuild` adalah UI native untuk menyiapkan operasi pemilik tanpa memberi klaim palsu bahwa client dapat mengubah production.

## Guardrail

- APK tidak menyimpan API key provider, signing key, atau credential backend.
- Katalog, feature flag, dan audit pada tahap ini adalah **draft lokal** di perangkat.
- Toggle lokal tidak memberi akses dan tidak mengubah NeXa publik.
- Mutasi production wajib dilakukan gateway/backend dengan autentikasi owner, policy check per tindakan, audit trail server, dan rollback.
- Model ID tidak ditebak dari label; katalog production dianggap kosong sampai backend mengirim data yang terotorisasi.

## Permukaan yang tersedia

- **Overview**: batas kontrol, status gateway, Model Lab, dan state lokal.
- **Catalog**: placeholder aman untuk katalog server; permintaan sinkronisasi hanya dicatat lokal.
- **Feature flags**: draft rollout lokal yang eksplisit diberi label.
- **Audit trail**: event lokal terbatas 100 item, dapat dihapus dari perangkat.

Belum diklaim selesai: autentikasi owner server, sinkronisasi katalog live, mutasi feature flag production, multi-user access control, audit server, rollback production, dan koneksi live Xemarux.
