# Domain `hainexa.com`

## Status

Landing page NeXa sudah disiapkan di folder `site/` dan workflow deploy tersedia di `.github/workflows/deploy-site.yml`. Workflow tersebut membutuhkan Pages diaktifkan pada repository dengan source **GitHub Actions** satu kali melalui **Settings → Pages**.

Saya tidak menyimpan credential registrar, DNS token, API key, atau private key di repository.

## DNS yang dibutuhkan untuk landing page

Setelah GitHub Pages diaktifkan dan halaman Pages menampilkan alamat target, tambahkan record berikut di DNS provider:

- `@` / apex: gunakan record A yang diberikan GitHub Pages pada halaman Settings → Pages.
- `www`: CNAME ke hostname GitHub Pages yang diberikan GitHub.
- Custom domain Pages: `hainexa.com`.

Jangan membuat record berdasarkan contoh lama jika GitHub memberikan target berbeda. Tunggu propagasi DNS dan aktifkan HTTPS setelah verifikasi domain berhasil.

## Rencana subdomain

Subdomain tidak dibuat sebelum layanan benar-benar tersedia:

- `www.hainexa.com` — alias landing page;
- `dev.hainexa.com` — console NeXa Dev setelah hosting yang memiliki autentikasi siap;
- `api.hainexa.com` — backend staging/production setelah gateway, rate limit, logging aman, dan secret manager siap;
- `status.hainexa.com` — status layanan setelah ada service yang dipantau.

Jangan arahkan `api` ke GitHub Pages. Jangan memasukkan Xemarux API key ke aplikasi Android atau static site.

## Checklist DNS

- DNSSEC aktif jika registrar/provider mendukungnya.
- WHOIS privacy aktif jika tersedia.
- Transfer lock dan MFA aktif di registrar.
- Email `hello@hainexa.com` hanya dibuat melalui layanan email terpisah; jangan menaruh password di repo.
- Verifikasi `hainexa.com`, `www.hainexa.com`, dan sertifikat HTTPS dari jaringan berbeda setelah DNS berubah.
