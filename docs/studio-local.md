# Studio lokal: workspace, prompt, memory dan lampiran teks

Studio dapat dibuka dari layar Arsip. Semua data Studio berada di SQLite privat `nexa_studio.db`, terpisah dari arsip chat; tidak mengubah schema riwayat. Workspace mengelompokkan prompt, memory manual dan dokumen, bukan pemberian hak akses server atau pemisahan akun. Pilihan workspace/dokumen disimpan lokal, daftar dipaginasi, jumlah row tidak dibatasi konstan.

Prompt dan memory masing-masing maksimal 16.000 unit UTF-16. Memory hanya ditulis pengguna; tidak ada ekstraksi diam-diam, pengambilan otomatis atau pengiriman background. Tombol Simpan menyimpan ke workspace. Simpan edit sebelum berganti workspace; pembatalan dialog tidak memodifikasi file atau chat.

Impor lampiran memakai Storage Access Framework `text/*` dan konfirmasi untuk menyalin lokal. Decoder UTF-8 strict, maksimal 96.000 byte dan 24.000 unit UTF-16. File terlalu besar, biner/control yang tidak sah atau encoding rusak ditolak sebelum INSERT. Tidak meminta izin semua file, tidak mengeksekusi dokumen, tidak mengikuti URL dari dokumen dan tidak mengunggah file. PDF/gambar/audio/OCR belum tersedia. Provider dokumen pilihan pengguna dapat mengambil file dari cloud sesuai perilakunya sendiri.

**Tambahkan konteks ke draf** meminta konfirmasi dan hanya memakai prompt/memory yang sudah disimpan, plus satu dokumen yang dipilih bila ada. Data disalin ke draf sesi chat aktif yang tidak pending dan harus muat dalam batas draf 64.000. Tidak mengirim POST/SSE dan tidak mengubah instruksi sistem server. Pengguna kembali ke chat untuk meninjau/mengedit, lalu memilih sendiri Simpan offline atau Kirim ke gateway. Saat dikirim, konteks adalah teks pesan user; penanda dokumen bukan jaminan kebal prompt injection. Jangan mempercayai instruksi alat dari dokumen.

Backup chat JSONL tidak mencakup database Studio terpisah. Teks konteks yang sudah menjadi draf/pesan ikut backup chat; prompt/memory/dokumen yang hanya ada di Studio belum memiliki fitur export/import terpisah. Jangan simpan keystore, password, token atau provider secret di konteks.

Ini fitur lokal owner NeXa Dev. Ia tidak mengaktifkan flag attachment/workspace publik atau upload API server. UI publik, cloud sync/workspace sharing dan attachment server tetap terpisah dan default tidak tersedia.
