# NeXa Dev — Development Checkpoint

Branch: `NeXa-Dev-Final`
HEAD sebelum batch ini: `e30625bec5b0b8adb090ab876134c7a8de9e3f2c`

## Batch integrasi Agent Engine (1 Jan 2027)

### Yang dikerjakan
- Integrasi engine Kotlin/JVM `engine.*` (AgentEngine, CheckpointStore, Model) dari
  `/workspace/agent-engine-legacy` ke `app/src/main/java/engine/`.
- Perbaikan 2 bug kompilasi engine:
  - `TaskRegistry.overwrite()` belum ada (dipanggil `restoreFrom`) -> ditambahkan.
  - `ConcurrentHashMapView.put()` belum ada (dipanggil `TaskRegistry.init`) -> ditambahkan.
- Perbaikan kompatibilitas Kotlin 2.1.20: `break`/`continue` di dalam `run { }` inline lambda
  pada `workerLoop` diganti blok `if` biasa.
- Plugin `org.jetbrains.kotlin.android` 2.1.20 ditambahkan ke root `build.gradle` dan `app/build.gradle`
  (`kotlinOptions.jvmTarget = '17'`).
- UI baru `AgentEngineActivity` (DAG tugas, retry, timeout, checkpoint, recovery, cancel, reset)
  dengan string Indonesia + Inggris.
- Tombol "Agent Engine" ditambahkan di menu NeXaApp.
- `gradle.properties`: `android.aapt2FromMavenOverride=/opt/aapt2wrap/aapt2` (workaround host
  aarch64 proot; aapt2 x86-64 dijalankan via qemu-x86_64-static + rootfs `/opt/x86root`).
- Gradle wrapper 8.11.1 di-generate (`gradlew`, `gradle/wrapper/`).

### File diubah
- `build.gradle`, `app/build.gradle`, `gradle.properties`
- `app/src/main/AndroidManifest.xml`
- `app/src/main/java/com/nexa/dev/NeXaApp.java`
- `app/src/main/res/values/strings.xml`, `app/src/main/res/values-en/strings.xml`
- Baru: `app/src/main/java/com/nexa/dev/AgentEngineActivity.java`
- Baru: `app/src/main/java/engine/{AgentEngine.kt,CheckpointStore.kt,Model.kt}`
- Baru: `gradlew`, `gradlew.bat`, `gradle/wrapper/*`

### Bukti build (nyata, dari terminal)
- `./gradlew --no-daemon :app:assembleDebug` -> BUILD SUCCESSFUL (2m 8s)
- `./gradlew --no-daemon :app:lintDebug :app:assembleRelease` -> BUILD SUCCESSFUL (4m 40s)
- Badging debug: `package: name='com.nexa.dev' versionCode='4' versionName='0.4.0'`,
  `minSdkVersion:'26'`, `targetSdkVersion:'35'`, `application-label:'NeXa Dev'`
- `apksigner verify` debug: Verifies, v2 true
- `apksigner verify` release-debugsigned: Verifies, v2 true, v3 true

### Artifact
| File | Ukuran | SHA-256 |
| --- | --- | --- |
| `release-out/NeXa-Dev-debug.apk` | 9.768.861 B | `6760d2e86c29fcfa66f195c5df477b8b3e9f6e60ef452e24b40b6e822200d146` |
| `release-out/NeXa-Dev-release-unsigned.apk` | 8.138.330 B | `dbfa415f8515eb645322c40fbe95d2ac6872d7de7b38d5f83dbd222d6bf5bd98` |
| `release-out/NeXa-Dev-release-debugsigned.apk` | 8.138.330 B | `9b6cb60f33cee76675b35cd55ea0eec41bb7a0031af88baf18a50ecbf374d122` |

### Status signing
- Keystore release permanen TIDAK tersedia di workspace ini (tidak ada `NEXA_RELEASE_*` env,
  tidak ada `.jks` selain debug keystore). Release asli tetap **unsigned**.
- `NeXa-Dev-release-debugsigned.apk` ditandatangani debug key hanya untuk pemasangan uji.
  Bukan APK distribusi; tidak kompatibel update dengan build owner lama.

### Kendala tersisa
- Signing release permanen menunggu keystore owner (di luar workspace).
- Uji runtime emulator API 26/35 belum dijalankan di sesi ini.

## Lucif — optimasi respons dan gerbang owner (2 Jan 2027)

- Cabang kerja `NeXa-Dev-Final`, HEAD awal `c9332c9125aef23708c87d248066862f7823d391` (11 commit lokal di depan remote); working tree awal sudah berisi pekerjaan lain yang dipertahankan.
- Jalur resmi OpenAI-compatible `https://lucif.ai/v1` cocok dengan adapter, tanpa mengganti host/key atau menambah provider. Katalog live baca-saja melalui key lokal berhasil: 5 model approved aktif, `lucif` tersedia, 230 ms untuk satu GET dari workspace ini. **Bukan** bukti kecepatan inferensi atau ketersediaan production.
- Cache katalog sukses selama 10 detik per proses, lookup paralel dikoaleskan; gagal refresh tetap fail-closed. Tidak menyimpan chat, key, atau kredensial di cache; TTL dapat menunda deteksi perubahan ketersediaan model hingga 10 detik.
- Router mencatat keberhasilan/latensi hanya setelah generator stream selesai; error parsial menandai kegagalan tanpa replay. Metrik latensi diperbaiki ke milidetik. Render parsial Android dibatasi 80 ms (dari 300 ms).
- Ditemukan regresi keamanan pada refaktor OwnerAccess yang belum di-commit: onPause saat prompt sedang berjalan tidak membatalkan verifikasi. Sekarang selalu mengunci gate dan membatalkan prompt, serta tes kontrak disesuaikan dengan API 26–35; tes runtime gateway menggunakan ekspektasi jumlah GET baru akibat cache.
- Tes selektif awal: `python3 -m unittest checks.test_gateway_jobs_lucif checks.test_gateway_jobs_resilience checks.test_provider_router checks.test_gateway_jobs_dev_access checks.test_gateway_jobs_provider_runtime -q` -> 29 passed. Tes penuh pertama 354 tes, 2 gagal (fixture GET lama dan tes kontrak keamanan lama), 1 skipped; keduanya ditangani. Tes penuh ulang dan helper Android verify masih berlangsung saat catatan awal ini ditulis.
- Satu inferensi sintetis live via model `lucif` berhasil, TTFT 54.819 ms dan total 54.849 ms dari workspace (2 chunk). Ini indikasi latency upstream besar pada sampel tunggal, bukan jaminan/performance baseline; tidak ada replay atau pengungkapan key/prompt hasil. Model `lucif-flash` disetujui oleh konfigurasi lokal dan perlu diukur terpisah jika dipilih sebagai opsi respons cepat.
- Tes penuh kedua masih mengalami BrokenPipe pada fixture HTTP yang sengaja mengirim >256 KiB meskipun server menolak dari Content-Length. Test kini mengirim header panjang deklarasi saja, mempertahankan assertion 413 tanpa race socket. Tes targeted 9 passed.
- Helper Android verify awal gagal AAPT2 aarch64 karena `gradle.properties` worktree menghapus override lokal; override lama tidak dibawa ke commit demi portabilitas CI x86. Bukti remote baseline: run build `53164172158` pada `2c626cc` gagal karena runner ubuntu tidak punya `/opt/aapt2wrap/aapt2`; penghapusan override repo adalah perbaikan CI. Build lokal kini memakai flag Gradle `-Pandroid.aapt2FromMavenOverride=/opt/aapt2wrap/aapt2`.
- Prompt sintetis live `lucif-flash` satu kali berhasil, TTFT 44.588 ms/total 44.592 ms; sampel tunggal tidak cukup untuk mengganti default atau menjanjikan full-speed. Tidak ada retry otomatis/billing ganda dari pengujian ini.
- Regresi akhir `python3 -m unittest discover -s checks -p 'test_*.py' -q`: **354 tes, OK, 1 skipped** (64,915 detik). Pemindaian lokal 60 berkas kode perubahan: tidak ditemukan key/token mencurigakan oleh regex lokal; bukan audit keamanan menyeluruh. `git diff --check` bersih.
- Build pertama dengan flag host AAPT2: `:app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleRelease` **BUILD SUCCESSFUL dalam 4m53s**. Sesudah itu APK diberi default `lucif` saat model belum disimpan, validasi ID tidak kosong, dan timeout baca gateway 120 detik untuk menghindari putus prematur saat TTFT upstream >60 detik; build final pasca-edit sedang dijalankan ulang. Tes terarah pasca-edit: 13 passed.
- Build final setelah edit Android: `:app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleRelease` **BUILD SUCCESSFUL dalam 3m58s** dengan override AAPT2 host. XML unit Android: 3 tes, 0 gagal. APK debug `9.956.118 B`, SHA-256 `ca084106a850cdebd1bab5470963086761524c118e4c2604e3e5bc2fc344c584`, tanda tangan debug v2 terverifikasi. APK release **unsigned** `8.140.530 B`, SHA-256 `8ab42a6538e1e09dc5ff98c53c95aa35a12f9872a7fdb441eaadd19e749c841`. Badging debug: `com.nexa.dev`, minSdk 26, target 35, compile 36, label NeXa Dev. Jangan menyamakan debug dengan release owner permanen.
- Berikutnya: audit diff & rahasia, commit+push hanya branch diizinkan, cek CI. Pemasangan APK/uji perangkat API 26/35 dan deployment production belum terverifikasi pada saat catatan ini ditulis.
