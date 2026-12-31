# Backup/restore riwayat Android

Format `nexa-chat-archive` v1 adalah JSON Lines UTF-8: header, sesi, pesan, lalu footer jumlah record. Ekspor membaca SQLite dalam satu snapshot/transaksi, satu sesi dan pesan per record; tidak merakit seluruh arsip di RAM. Tidak ada batas tetap jumlah pesan/sesi; storage perangkat dan file provider tetap berlaku. Tiap pesan/draf tetap maksimal 64.000 unit UTF-16. Tiap record impor dibatasi sebelum parsing untuk menghindari alokasi/rekursi berlebihan.

Impor **menambah salinan sesi dengan ID lokal baru**, tidak menghapus atau menimpa riwayat lama. Sesi pilihan, draf, pesan, status dan UUID durable dipertahankan. Pending SSE tanpa UUID menjadi interrupted. Tidak ada request jaringan, POST ulang, cancel server, atau penerbitan kredensial akibat import. UUID durable hanya dapat dicek manual setelah owner memasukkan sesi gateway yang sesuai.

Seluruh impor adalah satu transaksi. Footer hilang, record invalid, duplicate ID dalam file, invalid UTF-8, batas field terlampaui atau kehabisan ruang menyebabkan rollback semua sesi baru. Identitas sesi sementara dilacak dalam SQLite, bukan set Java tanpa batas. Restore file yang sama dua kali membuat dua salinan baru setelah konfirmasi pengguna, bukan merge diam-diam.

**File ekspor memuat isi chat dan draf dalam plaintext**, bukan encrypted backup. Tidak menyertakan token sesi, provider key atau secret owner. Simpan di lokasi privat/terenkripsi, jangan bagikan ke chat publik atau artifact CI. Android cloud/document provider dapat mengunggah file sesuai pilihannya sendiri. Ekspor yang terputus bisa menyisakan file parsial; jangan menganggap sukses sebelum aplikasi mengonfirmasi dan uji restore pada salinan.

Core ini tidak mengubah schema arsip aktif dan tidak menghapus snapshot legacy. UI memakai Storage Access Framework dan konfirmasi eksplisit; tidak membutuhkan broad storage permission. Lihat checkpoint batch untuk status build dan pengujian aktual, bukan menganggap penambahan kode otomatis berarti sudah lulus perangkat.
