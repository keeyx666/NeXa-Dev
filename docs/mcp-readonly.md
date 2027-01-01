# MCP owner: fondasi read-only, default OFF

`NEXA_MCP_READONLY=0` adalah default. Opt-in `1` menyediakan POST `/v1/owner/mcp` dengan sesi owner terverifikasi dan subject pemilik yang sama seperti Owner Console. Token dengan scope publik atau subject lain ditolak. Tidak ada endpoint yang menerbitkan sesi anonim.

Transport JSON-RPC stateless ini mendukung versi `2025-03-26`, initialize, initialized notification, ping, tools/list dan dua tools/call:

- `nexa_capabilities`: kapabilitas kode gateway tanpa rahasia atau isi chat.
- `nexa_policy_revision`: hanya nomor revisi kebijakan publik aktif.

Keduanya tidak menerima argumen. Tidak ada shell, eksekusi SQL, arbitrary URL, pembacaan file/chat, kredensial provider, server MCP eksternal atau tool mutasi. Origin browser hanya `https://hainexa.com` dan `https://dev.hainexa.com`; request non-browser tanpa Origin tetap wajib sesi owner. Input dibatasi 16 KiB, nama field ganda dan JSON batch/rekursif tidak didukung. Error tool tersanitasi.

Ini **bukan klien MCP Android lengkap** atau bukti kompatibilitas semua SDK. Belum ada UI koneksi server, OAuth MCP, tool discovery lintas server, SSE transport, resumable session atau uji vendor SDK. Integrasi eksternal nanti wajib allowlist tujuan, least privilege, perlindungan SSRF dan konfirmasi eksplisit sebelum mutasi. Jangan menambah endpoint eksekusi generik untuk mengejar parity.

Host tests memakai WSGI dan data sintetis: default OFF, isolasi subject/scope, dua tool read-only, penolakan Origin, method/media/protocol/ukuran/envelope, tidak ada panggilan provider atau eksekusi alat eksternal. Lihat checkpoint untuk commit dan CI yang benar-benar selesai.
