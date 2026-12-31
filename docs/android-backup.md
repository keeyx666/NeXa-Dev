# Backup dan restore Android

Buka **Chat → Arsip NeXa Dev**. Pilih ekspor/impor **riwayat terenkripsi** untuk chat dan draf, atau **Studio terenkripsi** untuk workspace, prompt, memori manual, dan lampiran teks. Kedua format terpisah. Gunakan pemilih dokumen Android, masukkan kata sandi unik, dan simpan kata sandi terpisah. Kata sandi tidak disimpan oleh aplikasi. Tanpanya file terenkripsi tidak dapat dipulihkan.

- `.nexabackup` memakai enkripsi autentikasi dalam segmen dengan kata sandi; file dibaca secara streaming. Batas isi sebelum enkripsi 512 MiB per file. Dokumen yang rusak, tidak lengkap, memiliki data tambahan setelah penutup, atau memakai kata sandi yang salah ditolak. Jika ekspor terputus, dokumen tujuan mungkin kosong atau parsial; jangan mengandalkannya sampai ekspor dinyatakan berhasil dan diuji pada data nonproduksi.
- JSONL **Format lama** tetap tersedia secara eksplisit dengan konfirmasi. File itu **plaintext**; pilih hanya sumber tepercaya dan penyimpanan privat. Aplikasi tidak mencoba impor plaintext setelah dekripsi gagal.
- Impor menambahkan salinan dengan ID lokal baru dalam satu transaksi per arsip. File invalid tidak menimpa data lama atau mengganti pilihan yang sudah ada. Impor file yang sama dua kali menambah dua salinan, bukan merge. Arsip Studio tidak mengubah draf atau chat.
- Isi chat/draf, status, dan UUID durable ikut disalin; pending SSE tanpa UUID menjadi interrupted. Impor tidak menjalankan perintah, mengulang POST, atau menggunakan token. Kredensial aplikasi tidak ikut diekspor, tetapi rahasia yang diketik sendiri ke chat atau lampiran menjadi bagian isi arsip.
- Format data dalam adalah JSON Lines UTF-8 versi 1 dengan header, record, dan footer. Batas per record dan validasi field juga berlaku untuk file plaintext. Tidak ada izin akses penyimpanan luas atau pengiriman file ke gateway. Penyedia dokumen/cloud bisa menyinkronkan file sesuai pengaturannya.

[Bukti CI dan batas pengujian](rebuild-checkpoint.md) mencakup fixture API 26 dan 35, bukan semua penyedia dokumen atau perangkat fisik.
