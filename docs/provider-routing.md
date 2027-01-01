# NeXa Dev — provider routing and owner-local model policy

Batch 2 introduces a tested, opt-in local provider path alongside Lucif. The local adapter targets an operator-managed Ollama-compatible endpoint and is never reachable by URL, model policy, or credential supplied by an HTTP client.

## Owner default model: Lucif via lucif.ai

Decision recorded 31 Dec 2026: the owner default model for NeXa Dev is Lucif, served through the adapter `gateway/lucif.py` (origin `https://lucif.ai`). No new adapter or code path is required; Lucif is registered by ID only.

- Configure `NEXA_APPROVED_MODELS=<id>` with the ID exactly as returned by `GET https://lucif.ai/v1/models`. If the ID differs from the assumed `lucif`, the owner catalog returns nothing for it and requests fail closed with `403 model_not_allowed`.
- Lucif is remote: it requires the API key and network access. It is not an Ollama-local model, so it does not replace `nexa-local/<model>` and the two namespaces stay separate. Ollama-compatible endpoint is only for the owner-local `nexa-local/<model>` namespace.
- `nexa_usage_quota: null` means no additional NeXa owner quota. It does not mean unlimited provider capacity, context, cost, or throughput.
- The gateway adds no content filtering of its own, but the gateway cannot disable or guarantee provider-side filtering. "Uncensored" is a property of the model/provider, not something this codebase can assert.

## Responsivitas Lucif (2 Jan 2027)

- Katalog `GET /v1/models` hasil sukses di-cache **per proses gateway** selama paling lama 10 detik. Pemeriksaan model untuk katalog, submit chat dan durable job yang berdekatan berbagi hasil; request paralel dikoaleskan. Setelah TTL berlalu, kegagalan refresh ditolak, tidak memakai hasil lama. Ini bukan cache jawaban AI atau perubahan izin owner.
- Streaming tetap langsung diteruskan. Keberhasilan/latensi provider baru dicatat setelah stream benar-benar selesai; error parsial menandai breaker gagal dan tidak otomatis diulang ke penyedia lain. Durasi diagnostik menggunakan milidetik.
- Android memilih `lucif` sebagai ID awal bila belum ada model tersimpan, menolak ID kosong, membatasi render teks parsial setiap 80 ms (sebelumnya 300 ms), dan memberi timeout baca gateway 120 detik agar respons upstream >60 detik tidak diputus prematur. Batas model, jaringan, dan server upstream tetap berlaku; tidak ada jaminan throughput atau latensi respons AI.
- Katalog live: satu GET 230 ms, 5 model approved aktif dari workspace. Prompt sintetis satu kali per model: `lucif` TTFT 54.819 ms/total 54.849 ms; `lucif-flash` TTFT 44.588 ms/total 44.592 ms. Angka adalah sampel tunggal dari workspace dan **bukan** perbandingan benchmark; waktu upstream dominan, jadi tidak otomatis mengubah model default. Produksi dan UI perangkat belum diverifikasi.

## Security contract

- Provider endpoints, approved model IDs, credentials and fallback order are server-side configuration only. The APK only receives a filtered catalog after owner authentication.
- `gateway/provider_router.py` validates bounded NDJSON, limits output, uses connect/read deadlines, and only retries before any output is yielded. A partially streamed response is never replayed into the same request.
- The circuit breaker temporarily removes a failing adapter from selection. A secondary provider must be explicitly configured and must share the requested model ID; otherwise no failover is attempted.
- `nexa_usage_quota: null` means no additional NeXa owner quota, not unlimited provider capacity, context, cost, or hardware.

## Local endpoint configuration

`NEXA_LOCAL_PROVIDER_URL` is an operator-only endpoint such as `http://127.0.0.1:11434`. It must not include credentials, paths, queries, or fragments. `NEXA_LOCAL_MODELS` is a comma-separated approved list. Both are optional; when absent, Lucif remains the only active adapter. The local adapter is not enabled merely because a model name says “uncensored”; actual model behavior/capability must be verified by the owner.

No provider secret is stored in the repository, APK, logs, or artifacts. The public API remains separately gated and does not inherit owner-local models.
