# Retensi balasan job NeXa

Perintah ini ditujukan untuk operator gateway single-host. Default-nya **pratinjau**, tanpa mengubah status atau hasil job. Uji di staging atau salinan database terisolasi dulu; jangan memakai database live dalam CI.

```sh
python -m gateway.retention --database /var/lib/nexa/jobs.db --days 30 --limit 500
```

Bila periode retensi sudah disetujui dan jumlah kandidat sudah diperiksa, tambahkan `--apply` untuk menghapus maksimal satu batch. Jalankan hanya dengan akun layanan yang berizin. `--database` dapat memakai nilai `NEXA_JOBS_DB`; path wajib absolut dan file harus sudah ada. Perintah mencetak jumlah, bukan ID, isi chat, atau kredensial. Tidak ada scheduler otomatis.

Hanya balasan sukses yang mencapai umur tersebut yang dihapus. Statusnya menjadi `failed` dengan kode `result_expired`. ID, akun dan fingerprint dipertahankan: pengajuan ulang dengan payload identik tetap mengembalikan row lama dan tidak memanggil provider; UUID sama dengan payload berbeda ditolak. Antrean, job berjalan, dan pembatalan tidak diubah. Ini hanya retensi hasil server, bukan penghapusan chat di Android.

Penghapusan bersifat logis. Backup lama, WAL, dan halaman penyimpanan dapat masih mengandung data. Atur retensi dan proteksi salinan itu terpisah; jangan mengklaim penghapusan fisik. Lihat [backup/restore](gateway-runtime.md). Perubahan batch tidak menghapus metadata tombstone dan tidak membuka akses publik.
