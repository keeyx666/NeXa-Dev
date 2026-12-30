# Membawa fitur Nexus ke NeXa Dev

NeXa Dev tetap memakai `com.nexa.dev` dan basis native dari repositori ini. Nexus merupakan referensi perilaku; paket, data, izin, aset dan kredensial Nexus tidak disalin. Tidak ada migrasi otomatis atau perubahan pada Hub.

| Kapabilitas | Status pada tahap ini |
| --- | --- |
| Chat, draf dan beberapa sesi | Layar native, snapshot lokal; mode offline hanya menyimpan pesan |
| Streaming | Klien SSE ke gateway tetap; endpoint Xemarux tidak dihubungi langsung oleh APK |
| Pemulihan | Balasan pending dibuka sebagai terputus; tidak ada pengiriman ulang otomatis. Potongan terakhir sebelum checkpoint bisa hilang. |
| Provider/model | Pengaturan ID model yang disetujui gateway; belum ada katalog atau verifikasi koneksi live |
| Model Lab dan Kontrol lokal | Tetap tersedia melalui tombol Model Lab; bukan pengelolaan produksi |
| Attachment/media, prompt/memory, workspace, backup/import | Belum diimplementasikan pada tahap ini |
| MCP | Belum diintegrasikan; rancang untuk alat yang diizinkan dengan konfirmasi eksplisit untuk perubahan eksternal |
| Owner Console jarak jauh | Memerlukan otorisasi server, audit perubahan, dan rollback; belum tersedia |

Token yang digunakan adalah token sesi gateway, bukan API key Xemarux. Token hanya berada di memori proses/layar saat dipakai. ID model disimpan di perangkat. Gateway harus mengautentikasi pengguna dan mengizinkan model pada server. Mode offline tidak membuat jawaban palsu dan tidak mengirim pesan di latar belakang. Saat gateway diaktifkan lalu pengguna mengirim pesan, riwayat pesan yang selesai pada sesi tersebut ikut dikirim sebagai konteks.

CI branch ini memeriksa regresi Model Lab, lint, build debug, nama paket, label, launcher, tanda tangan debug, dan checksum. Ini bukan bukti uji perangkat, pemulihan paksa, koneksi Xemarux live, atau kelayakan rilis. Uji penerimaan selanjutnya: cold start, dua sesi dengan draf independen, force-stop saat SSE, cancel manual, TLS/timeout dan status kuota pada gateway staging tiruan. Jangan mengganti sumber APK dengan build Hub.
