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
