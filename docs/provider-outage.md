# Perilaku NeXa saat provider terganggu

- Gangguan pada situs Xemarux tidak menentukan kesehatan API. Baru anggap AI live terganggu jika jalur inference gagal atau operator menyatakan layanan tidak tersedia.
- Xemarux tetap provider utama. NeXa Dev tidak otomatis mengirim ulang, berpindah provider, atau mengunggah chat lokal ketika koneksi pulih. Mode offline menyimpan pesan di perangkat dan tidak menghasilkan balasan AI.
- Gateway persisten mencatat `failed` dengan kode publik `provider_unavailable` jika adapter yang dipilih melaporkan gangguan. Detail internal tidak dikirim ke Android. Untuk job yang sudah selesai, riwayat dan hasil tidak terpengaruh oleh gangguan baru pada provider, selama gateway/penyimpanan tetap dapat diakses. Kegagalan tersimpan bukan balasan yang berhasil.
- Jika provider kembali tersedia, pengiriman baru memerlukan tindakan pengguna. Jangan menyimpulkan bahwa provider tidak menerima request hanya karena koneksi putus. Jika status belum diketahui, cek ID job yang sama; jangan membuat job pengganti otomatis.
- Jika Xemarux berhenti permanen, tambahkan pengganti melalui gateway tepercaya. Pilih model secara eksplisit dan jelaskan tujuan pemrosesan, biaya dan perubahan kebijakan penggunaan data sebelum mengirim percakapan ke provider baru. Tidak ada provider cadangan atau kontrak berbayar yang diaktifkan oleh perubahan ini.

## Status implementasi

Penanganan `provider_unavailable` berada di worker persisten dan diuji dengan model sintetis. Adapter Xemarux live belum terpasang pada jalur ini; APK masih berbicara dengan endpoint streaming yang ada. Jalur lokal Android tetap tersedia. Tidak ada perubahan DNS, deployment, produksi, atau APK publik.
