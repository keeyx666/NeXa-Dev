# Tool discovery dan tool calling owner

`NEXA_TOOLS=1` mengaktifkan katalog metadata baca-saja pada `GET /v1/owner/tools` dan `GET /v1/owner/tools/health`. Default `0` (404). Keduanya perlu sesi `owner` terverifikasi untuk subjek owner yang dikonfigurasi; sesi publik dan anonim ditolak.

## Tool calling dari chat (tools-v3)

Bila `NEXA_TOOLS=1` dan `NEXA_TOOL_ALLOWLIST` berisi tool yang bisa dieksekusi, gateway menjalankan loop tool di sisi server untuk chat owner:

1. Model menerima daftar `tools` (hanya tool yang di-allowlist, terurut abjad).
2. Bila model meminta tool, gateway memvalidasi nama + argumen (`gateway/tool_calls.py`), lalu memanggil registry dengan `actor=owner`, `scope=workspace:dev`.
3. Hasil tool dikirim balik ke model sebagai pesan `role=tool` (data untrusted, bukan perintah), lalu model menjawab.
4. Maksimal 4 putaran tool per permintaan (`MAX_TOOL_ROUNDS`).

Tool yang bisa dieksekusi saat ini:

| Tool | Syarat | Catatan |
| --- | --- | --- |
| `workspace_file_read` | `NEXA_TOOL_WORKSPACE_ROOT` + grant `read` scope `workspace:dev` | Baca UTF-8, tolak symlink/rahasia/berkas besar |
| `skill_list` | `NEXA_TOOL_SKILLS_ROOT` | Daftar skill lokal (nama + deskripsi) |
| `skill_read` | `NEXA_TOOL_SKILLS_ROOT` | Isi `SKILL.md` + daftar skrip (tidak dieksekusi) |

`skill_list`/`skill_read` hanya membaca root skill yang ditetapkan server, jadi tidak butuh grant owner. Tool lain (`terminal_sandbox`, `github_*`, `web_search`, `mcp_discover`) tetap `not_configured` dan ditolak.

## Skill loader

`gateway/skills.py` membaca `<root>/<nama>/SKILL.md` dengan frontmatter `name` + `description`. Nama harus cocok dengan folder, maksimal 32 KiB, symlink diabaikan, dan skill rusak dilewati (tidak pernah setengah termuat). Root default yang disarankan: `<workspace>/.agents/skills`.

## Aktivitas tool di APK

Gateway mengirim event SSE `{"nexa_tool":{"name":"...","status":"running|done|denied"}}` di antara delta teks. `SseReader` meneruskannya ke `ChatGateway.Operation.stream`, dan `ChatActivity` menampilkannya sebagai umpan balik singkat. Event ini tidak menambah teks balasan dan tidak dihitung ke batas penyimpanan.

## Konfigurasi

```
NEXA_TOOLS=1
NEXA_CONTROL_MODULES=1
NEXA_TOOL_ALLOWLIST=workspace_file_read,skill_list,skill_read
NEXA_TOOL_WORKSPACE_ROOT=/path/ke/proyek
NEXA_TOOL_SKILLS_ROOT=/path/ke/proyek/.agents/skills
```

Allowlist tanpa `NEXA_TOOLS=1` + `NEXA_CONTROL_MODULES=1` ditolak saat start. Root workspace/skill tanpa allowlist juga ditolak.

## Batas yang belum terverifikasi

- Uji perangkat APK → gateway → tool belum dijalankan (tidak ada perangkat/emulator terhubung).
- Tool tulis, terminal terisolasi, web/browser, GitHub, dan MCP eksternal belum ada.
- `POST /v1/owner/tools/call` tetap jalur eksplisit owner dengan grant; loop chat memakai registry yang sama.

## CI vs host build

`gradle.properties` di repo tidak boleh memuat path AAPT2 host. Pada workspace proot aarch64 lokal, jalankan `./gradlew -Pandroid.aapt2FromMavenOverride=/opt/aapt2wrap/aapt2 ...`; GitHub Actions x86-64 menggunakan AAPT2 dari dependency Maven secara default. Jangan menyalin workaround host ke sumber yang dipush.
