# Kebijakan Nexa publik di gateway Dev

Default OFF. Pengelolaan kebijakan membutuhkan `NEXA_OWNER_POLICY=1`, TLS, dan sesi owner dengan subject cocok. `NEXA_PUBLIC_API=0` tetap menutup seluruh endpoint inferensi publik walau revisi tersimpan. Untuk menguji public durable jobs terisolasi, gunakan [public-access.md](public-access.md), aktifkan kedua flag pada HTTP/worker dan gunakan sesi public:chat dari control plane tepercaya. Tidak ada login/penerbit sesi terbuka yang ditambahkan.

- GET `/v1/owner/public-policy`: baca revision/policy. Revisi 0 deny-all.
- PUT: seluruh policy dengan `expected_revision`, `models`, `subjects`, dan boolean `features` chat/attachments/workspaces. Model wajib approved server; provider availability tetap diperiksa terpisah.
- GET `.../audit`: 50 event, paginasi `?before=` dan next_before; tidak mengirim isi kebijakan.
- POST `.../rollback`: `expected_revision` dan `target_revision`, menambah revisi setelah validasi ulang. Target 0 menutup seluruh akses.
- HTTP 409: muat ulang/tinjau konflik. Putus koneksi saat menulis: baca revisi/audit sebelum mencoba lagi, jangan retry mutasi otomatis.

Akses publik kini dicek di admission dan sebelum worker memanggil provider; tidak mengaktifkan attachment/workspace/MCP. Tidak ada deployment live pada perubahan kode ini. Database/backup memuat ID akun; lindungi akses, enkripsi backup dan retensi. Audit SQLite tidak kebal administrator host. Jangan aktifkan production tanpa autentikasi tepercaya, rate limiting per akun, monitoring dan audit independen.
