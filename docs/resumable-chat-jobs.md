# Balasan yang dapat diambil setelah NeXa Dev ditutup

## Memakai mode job

1. Buka **Gateway**, isi ID model dan token sesi owner, lalu aktifkan **Simpan job di server agar bisa dilanjutkan**. Ini opsional; default tetap SSE ketika terhubung. Mode offline tetap lokal.
2. Saat mengirim, Android menyimpan UUID dan balasan pending secara lokal sebelum `POST /v1/chat/jobs`. Worker terpisah memproses job tanpa bergantung pada koneksi Android.
3. Setelah aplikasi dibuka kembali, masukkan token sesi aktif untuk akun owner yang sama dan tekan **Cek status**. Android memakai `GET /v1/chat/jobs/{id}` saja; tidak ada pengiriman ulang otomatis maupun fallback ke SSE, termasuk saat konfirmasi POST hilang.
4. **Jeda cek** menghentikan polling lokal saja. **Batalkan job** meminta pembatalan di server setelah konfirmasi; ini tidak menjamin Xemarux berhenti atau membatalkan biaya. **Lepas pelacakan** tidak membatalkan job server.

Token hanya di memori. `401` saat cek mengosongkan sesi lokal tetapi mempertahankan UUID. `404` mempertahankan UUID dan tidak memicu POST. Balasan SSE pending lama tanpa UUID ditandai terputus saat dibuka ulang. Riwayat lokal masih memakai snapshot; pagination layar bukan penghapusan batas penyimpanan.

## Kontrak gateway

- `POST /v1/chat/jobs` menerima `{id, model, messages}` dan mengembalikan `202` serta `{id, status, result, error}` setelah penyimpanan berhasil. UUID dan payload yang identik pada akun yang sama mengembalikan row lama; payload berbeda menghasilkan `409`.
- Gateway memeriksa izin model saat membuat dan menjalankan job. Lease worker yang kedaluwarsa menyebabkan job gagal, bukan diputar ulang otomatis. Deadline provider harus lebih pendek dari lease.
- `GET /v1/chat/jobs/{id}` membaca status. `POST /v1/chat/jobs/{id}/cancel` membatalkan di NeXa dan membuang hasil terlambat. Job akun lain diperlakukan seperti ID yang tak ditemukan. Respons tidak boleh dicache.

## Bukti uji Android

[CI commit `84a8dbd`](https://github.com/keeyx666/NeXa-Dev/actions/runs/52868424344) lulus pada API 26 dan 35: force-stop saat worker berjalan, pemulihan UUID dan balasan yang sama, hanya satu POST pembuatan per job, balasan POST yang hilang, akses ditolak (`401` dan `404`), jeda lokal, cancel, dan hasil terlambat yang dibuang.

CI memakai APK `com.nexa.dev.fixture`, SQLite sementara dan provider sintetis di `127.0.0.1:18765` melalui `adb reverse`; bukan bukti konektivitas Xemarux. APK debug dan release biasa tetap memakai HTTPS `api.hainexa.com`. Untuk opsi staging dan backup, lihat [gateway runtime](gateway-runtime.md).

Tes backend dari root: `python -m unittest discover -s checks -p 'test_gateway_jobs*.py' -v`.
