# Security++ untuk NeXaF

**Standar v1.0 · 1 Januari 2027**

Cakupan branch `keeyx666/NeXa-Dev` · `NeXaF`.

Dokumen ini menetapkan syarat keamanan untuk aplikasi, situs, API, proses latar belakang dan layanan AI NeXa. **Status implementasi harus dibuktikan per rilis.** Menambahkan dokumen ini tidak mengaktifkan kontrol apa pun.

## Siapa yang boleh melakukan apa

| Profil | Akses yang diizinkan | Batas kewenangan |
| --- | --- | --- |
| NeXa Dev · Owner | Mengatur layanan, model, anggaran, izin, perangkat dan pemulihan | Hanya pemilik terverifikasi. Tindakan sensitif memerlukan persetujuan baru dan catatan audit. |
| NeXaF · Keluarga | Menggunakan model dan fitur sesuai kebijakan keluarga pada perangkat yang disetujui | Tanpa konsol admin, kunci layanan, transaksi Top-Up atau akses otomatis ke data anggota lain. |
| NeXa Public · Free | Menggunakan fitur dan kuota gratis milik akun | Tidak dapat mengaktifkan hak berbayar, keluarga atau owner. |
| NeXa Public · Top-Up | Menggunakan fitur berbayar sesuai saldo dan kebijakan aktif | Pembayaran tidak memberikan hak keluarga atau admin. Perlindungan data sama dengan Free. |
| Agent, alat dan proses otomatis | Menjalankan tugas tertentu dalam batas izin pemberi tugas | Tidak boleh menambah izin sendiri, menyetujui tindakannya atau meneruskan hak yang lebih luas. |

Server memeriksa identitas, tujuan sesi, izin, kepemilikan objek dan kebijakan terkini pada setiap permintaan. Ulangi pemeriksaan saat pekerjaan keluar dari antrean, sebelum tindakan sensitif dan saat hasil diambil. Jika pemeriksaan gagal, tolak tindakan yang dilindungi. Nama aplikasi, salinan APK, nilai lokal dan teks percakapan tidak memberikan hak akses.

## Ketentuan khusus NeXaF

NeXaF hanya untuk keluarga yang diundang. Kendali keanggotaan berada di NeXa Dev. **Memiliki APK atau tautan undangan saja tidak cukup untuk memakai layanan.** Nama lama NeXa Dev pada sebagian berkas tidak memberikan hak owner. Pastikan label, identitas paket dan riwayat penandatanganan sesuai sebelum distribusi keluarga.

| ID | Keputusan keamanan | Uji penerimaan |
| --- | --- | --- |
| F01 | Owner mengundang akun tertentu dengan undangan sekali pakai yang memiliki masa berlaku dan dapat dibatalkan. Verifikasi identitas penerima sebelum aktivasi. Tutup pendaftaran umum. | Undangan yang dibatalkan, kedaluwarsa, sudah dipakai atau diterima akun lain gagal. Penggunaan bersamaan hanya boleh menghasilkan satu aktivasi. |
| F02 | Setiap perangkat baru perlu persetujuan owner. Ikat sesi ke akun dan perangkat terdaftar. Perangkat pengganti harus didaftarkan ulang tanpa menyalin sesi lama. | Instalasi baru maupun pemulihan cadangan tetap menunggu persetujuan perangkat. Sesi Public atau Dev tidak berlaku sebagai sesi keluarga. |
| F03 | Pisahkan data setiap anggota. Berbagi harus memilih objek dan penerima, dapat dicabut dan tidak membuka riwayat lain. Tampilkan pengaturan keluarga secara transparan. | Dua anggota yang berbagi anggaran tetap memiliki riwayat terpisah. Pengelola kuota tidak otomatis dapat membaca pesan. |
| F04 | Terapkan perlindungan sesuai usia dan kontrol wali yang berwenang untuk model, konten, web, alat, media serta waktu penggunaan. Akun anak tidak dapat melonggarkan batasnya sendiri. | Perubahan dari klien atau instruksi AI tidak dapat menonaktifkan perlindungan. Batas tetap berlaku setelah pindah perangkat atau berganti model. |
| F05 | Owner mengatur model, fitur, kuota per anggota dan anggaran keluarga. Biaya penggunaan dibebankan ke anggaran keluarga. Nonaktifkan Top-Up, pengelolaan provider dan alat admin untuk anggota. | Ketika anggaran habis, hentikan pemakaian berbiaya dan beri tahu anggota. Saldo Public tetap utuh dan riwayat tidak dihapus. |
| F06 | Owner dapat mencabut satu perangkat atau seluruh akses anggota dari jarak jauh. Cabut sesi dan token pembaruan, blokir sinkronisasi dan periksa ulang tugas yang mengantre. | Setelah pencabutan, permintaan berikutnya ditolak dan tugas tertunda tidak dimulai. Perangkat yang kembali daring harus memeriksa izin sebelum sinkronisasi. |

Pencabutan menghentikan akses layanan. File yang sudah disalin ke luar aplikasi atau perangkat yang masih luring tidak dapat dijamin terhapus dari jarak jauh. Jaga data lokal tetap terenkripsi dan jangan menyimpan izin online tanpa masa berlaku.

## 15 kontrol wajib

Gunakan data sintetis dan lingkungan uji terisolasi. Kolom terakhir menjelaskan hasil yang harus dibuktikan sebelum rilis.

### Aplikasi, identitas dan data

| ID | Ketentuan | Hasil uji yang diharapkan |
| --- | --- | --- |
| S01 | **Integritas APK.** Deteksi APK yang dimodifikasi atau dikemas ulang. Verifikasi identitas paket dan sertifikat distribusi. Untuk kanal Google Play, gabungkan Play Integrity dengan sinyal risiko lain. | Paket dengan sertifikat yang keliru gagal verifikasi rilis. Perubahan lokal tidak membuka izin server. Satu sinyal risiko tidak memicu pemblokiran permanen otomatis. |
| S02 | **Enkripsi.** Lindungi basis data privat Android dengan SQLCipher dan kunci yang dibungkus menggunakan AES-GCM di Android Keystore. Enkripsi data server dan cadangan dengan kunci terpisah. | Salinan basis data tidak menampilkan isi pesan. Jika kunci hilang atau data rusak, aplikasi menghentikan pembacaan dan mempertahankan data untuk pemulihan tanpa beralih ke teks biasa. |
| S03 | **Rahasia layanan.** Simpan kunci provider milik layanan di server. Pisahkan lingkungan uji dan produksi. Batasi akses, jadwalkan rotasi kunci dan cabut kunci yang berisiko. Larang rahasia dalam APK, JavaScript, Git, prompt, log, laporan crash dan artefak publik. | Pemindaian paket serta log uji tidak menemukan kredensial contoh. Kunci yang sudah dicabut ditolak. |
| S04 | **Akun dan sesi.** Verifikasi identitas saat pendaftaran dan pemulihan. Batasi percobaan masuk. Tetapkan masa berlaku kode sekali pakai (OTP). Dukung autentikasi multifaktor (MFA), notifikasi perangkat baru, sesi singkat, rotasi token dan pencabutan per perangkat. MFA wajib untuk owner. | Server menolak OTP yang sudah digunakan, sesi kedaluwarsa dan sesi yang dicabut. Pemulihan akun tidak menghapus kewajiban MFA owner. |
| S05 | **Isolasi pengguna.** Pisahkan chat, memori, indeks pencarian, file, proyek, hasil tugas, cache dan cadangan per akun. Periksa izin berbagi secara eksplisit. | Dua akun uji tidak dapat melihat, mengubah, mengunduh atau menghapus objek privat satu sama lain. Pergantian akun tidak menampilkan data akun sebelumnya. |

### Biaya, AI dan eksekusi

| ID | Ketentuan | Hasil uji yang diharapkan |
| --- | --- | --- |
| S06 | **Kredit dan kuota.** Server menentukan harga, model, saldo serta kuota. Catat reservasi, biaya aktual dan pelepasan sisa secara atomik dengan ID operasi unik. | Dua permintaan bersamaan tidak menghasilkan saldo negatif. Percobaan ulang tidak memotong dua kali. Perubahan angka di aplikasi tidak memengaruhi saldo server. |
| S07 | **Pembayaran.** Cocokkan identitas transaksi, akun, nominal, mata uang dan status akhir dengan penyedia melalui server. Verifikasi keaslian notifikasi dan rekonsiliasi refund. | Tangkapan layar dan status tertunda tidak menambah kredit. Tiga notifikasi sukses untuk transaksi yang sama menghasilkan satu penambahan. Refund berulang hanya diproses sekali. |
| S08 | **Penyalahgunaan dan biaya.** Batasi frekuensi, permintaan bersamaan, token, durasi, ukuran dan biaya per akun serta layanan. Pantau anomali dan beri peringatan sebelum batas anggaran. | Ketika batas tercapai, server menahan pekerjaan baru, memberi alasan aman dan mencegah pengulangan tanpa batas. |
| S09 | **Pertahanan terhadap prompt injection.** Perlakukan isi situs, dokumen, memori, keluaran model dan hasil alat sebagai data yang tidak tepercaya. Pisahkan instruksi sistem dari konten. Validasi keluaran sebelum digunakan. | Instruksi di dalam file uji tidak dapat mengubah izin, menyimpan aturan permanen, memicu pengiriman data atau membuka rahasia. |
| S10 | **Agent dan MCP.** Batasi alat, argumen, direktori, tujuan jaringan dan biaya di luar model. Jalankan alat dalam sandbox terisolasi. Ikat persetujuan sekali pakai pada identitas, tindakan, target, parameter dan masa berlaku. | Perubahan target memerlukan persetujuan baru. Pembatalan mencegah langkah berikutnya, termasuk pada subagent. Operasi tanpa izin gagal walau model menyetujuinya. |

### Pertukaran data, distribusi dan pemulihan

| ID | Ketentuan | Hasil uji yang diharapkan |
| --- | --- | --- |
| S11 | **File.** Validasi format dan isi, batasi jumlah serta ukuran setelah ekstraksi, pindai unggahan, simpan terisolasi dan larang eksekusi otomatis. Batasi akses unduhan. | Arsip yang melampaui batas atau menulis ke luar direktori tujuan ditolak. File pengguna tidak dipublikasikan otomatis. |
| S12 | **Jaringan dan web.** Gunakan HTTPS/TLS dengan validasi sertifikat dan nama host. Batasi tujuan pengiriman kredensial. Lindungi sesi web dengan cookie Secure, HttpOnly dan SameSite yang sesuai, perlindungan CSRF dan perenderan konten yang aman. | Koneksi dengan sertifikat tidak valid gagal. Pengalihan lintas tujuan tidak membawa token. Konten chat tidak dapat menjalankan skrip dan permintaan lintas situs tanpa izin ditolak. |
| S13 | **Rantai rilis.** Pisahkan identitas aplikasi dan akses penandatanganan. Lindungi kunci distribusi di CI, pindai dependensi dan verifikasi sertifikat dan SHA-256 artefak. Uji migrasi serta rencana pemulihan versi. | Pembaruan sah mempertahankan data tanpa instal ulang. Artefak debug, tanpa tanda tangan atau dengan identitas yang tidak sesuai gagal pada pemeriksaan distribusi. |
| S14 | **Privasi dan keselamatan.** Minimalkan data dan masa simpan. Sediakan kontrol memori, ekspor, penghapusan, izin media, moderasi sesuai usia dan pelaporan respons AI. Jelaskan data yang dikirim ke provider. | Chat sementara tidak masuk memori permanen. Data yang dihapus tidak muncul lagi lewat sinkronisasi atau indeks. Penolakan izin mikrofon menghentikan akses audio. |
| S15 | **Audit dan pemulihan.** Catat pelaku, tindakan, sasaran, waktu, keputusan dan ID korelasi tanpa isi chat, OTP atau token. Lindungi audit dari perubahan. Sediakan penghentian darurat dan cadangan terenkripsi yang diuji. | Simulasi insiden dapat menghentikan layanan terdampak. Pemulihan menolak cadangan rusak tanpa menimpa data aktif, menghidupkan sesi lama atau mengulang transaksi. |

## Keputusan rilis

- [ ] Tentukan kontrol yang berlaku pada fitur, kanal distribusi dan lingkungan yang diuji. Untuk fitur yang dilarang, buktikan bahwa server menolak aksesnya.
- [ ] Jalankan uji kontrol bersama dan uji khusus profil. Uji jalur yang diizinkan dan yang harus ditolak, termasuk saat jaringan terputus dan izin berubah.
- [ ] Rekam ID kontrol, commit, versi aplikasi dan backend, lingkungan, hasil aktual, tanggal, penanggung jawab serta tautan bukti yang sudah disamarkan.
- [ ] Tandai setiap kontrol dengan **Lulus**, **Gagal**, **Belum diuji** atau **Tidak berlaku** disertai alasan. Tahan rilis yang terdampak bila kontrol wajib gagal atau belum diuji. Hasil kompilasi saja tidak membuktikan keamanan.
- [ ] Verifikasi jalur pembaruan, pencabutan akses, pemulihan cadangan dan penanganan insiden sebelum distribusi. Uji ulang kontrol yang terdampak setiap kali kebijakan, kode atau konfigurasi berubah.

## Jika terjadi insiden

1. Laporkan secara privat kepada pengelola keamanan. Sertakan versi, waktu, dampak dan ID korelasi. Hindari mengunggah data pengguna, bukti pembayaran atau kredensial ke isu publik.
2. Batasi dampak dengan menghentikan fungsi yang terdampak, mencabut sesi dan merotasi rahasia yang berisiko. Pertahankan bukti audit dengan akses terbatas.
3. Periksa data dan transaksi terdampak, perbaiki penyebab, lalu uji pemulihan dan regresi di lingkungan terisolasi.
4. Aktifkan kembali layanan secara bertahap setelah verifikasi dan persetujuan owner. Pantau kejadian berulang, beri tahu pengguna yang terdampak dan catat tindakan pencegahan.

## Rujukan teknis

- OWASP · [Keamanan aplikasi seluler](https://mas.owasp.org/MASVS/), [otorisasi](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html), [MFA](https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html) dan [manajemen sesi](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).
- OWASP · [Keamanan agent AI](https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html), [unggahan file](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html), [rahasia layanan](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html) dan [integrasi pembayaran](https://cheatsheetseries.owasp.org/cheatsheets/Third_Party_Payment_Gateway_Integration_Cheat_Sheet.html).
- Android Developers · [Android Keystore](https://developer.android.com/privacy-and-security/keystore), [penandatanganan aplikasi](https://developer.android.com/studio/publish/app-signing) dan [Play Integrity](https://developer.android.com/google/play/integrity/overview).
