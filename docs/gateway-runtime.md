# NeXa Dev gateway runtime

Backend runtime kini memiliki tiga lapisan yang bisa diuji tanpa secret produksi:

- `gateway/session.py` memverifikasi sesi owner berumur pendek dengan HMAC. Secret hanya dibaca di server; APK tidak dapat membuat atau memperpanjang sesi.
- `gateway/xemarux.py` mengakses origin tetap `https://ai.xemarux.com` melalui TLS, mengambil katalog model dari upstream, hanya mempertahankan ID yang ada di `NEXA_APPROVED_MODELS`, dan meneruskan SSE yang tervalidasi.
- `gateway/runtime.py` menyatukan verifier, provider, penyimpanan SQLite job, dan `DevGateway`. `GET /v1/models` serta `POST /v1/chat/completions` hanya menerima sesi owner yang terverifikasi.

## Konfigurasi server

Sediakan melalui secret manager atau environment hosting, bukan commit/APK:

- `NEXA_OWNER_SUBJECT` — subject akun owner yang sudah diverifikasi control plane;
- `NEXA_SESSION_SECRET` — secret acak minimal 32 byte;
- `XEMARUX_API_KEY` — credential provider, hanya di backend;
- `NEXA_APPROVED_MODELS` — daftar ID model dipisahkan koma;
- `NEXA_JOBS_DB` — path volume SQLite privat yang persisten.

Contoh integrasi host:

```python
from gateway.runtime import create_runtime
runtime = create_runtime()
application = runtime.application
# Jalankan runtime.run_one() di worker terpisah, bukan dari request thread.
```

Kode ini belum melakukan deployment atau membuat DNS `api.hainexa.com`. Sebelum dibuka ke internet, host tetap harus memakai TLS, secret manager, rotasi sesi, backup/retensi SQLite, rate/concurrency control, health monitoring, dan adapter control plane untuk menerbitkan sesi owner.

Semua tes runtime menggunakan credential fixture lokal; tidak ada pengujian live atau secret yang disimpan di repository.
