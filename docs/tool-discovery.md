# Tool discovery (Batch 16, fondasi saja)

`NEXA_TOOLS=1` mengaktifkan **katalog metadata baca-saja** pada `GET /v1/owner/tools` dan `GET /v1/owner/tools/health`. Default `0` (404). Keduanya perlu sesi `owner` terverifikasi untuk subjek owner yang dikonfigurasi; sesi publik dan anonim ditolak. `POST /v1/owner/tools/call` selalu 403. Setiap alat berstatus `not_configured` dan `executable: false`: identifier tool adalah rencana, **bukan** eksekusi GitHub, terminal, workspace, web, atau MCP.

APK menyediakan layar Katalog Alat dari beranda. Bearer dimasukkan untuk setiap permintaan, tidak dipersistenkan, tidak dicatat, dan request memakai `OwnerControlClient` (gateway tetap, timeout, TLS pinning, batas respons). Jika flag server nonaktif, layar menyatakan katalog tidak tersedia. Tidak ada kredensial provider di catalog/API.

Eksekusi tool di masa depan harus diimplementasikan terpisah dengan allowlist per agen, scope proyek/branch, validasi skema, sandbox, idempotensi, audit persisten, dan persetujuan owner yang terikat tindakan. Jangan mengubah `executable` menjadi `true` atau menghubungkan dispatcher sebelum seluruh gate tersebut diuji. Belum ada bukti uji perangkat/produksi untuk fitur ini.

## CI vs host build

`gradle.properties` di repo tidak boleh memuat path AAPT2 host. Pada workspace proot aarch64 lokal, jalankan `./gradlew -Pandroid.aapt2FromMavenOverride=/opt/aapt2wrap/aapt2 ...`; GitHub Actions x86-64 menggunakan AAPT2 dari dependency Maven secara default. Jangan menyalin workaround host ke sumber yang dipush.
