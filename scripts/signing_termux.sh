#!/usr/bin/env bash
# Run from a trusted owner's Android Termux, never Actions. No key enters Git.
set -euo pipefail
umask 077

if ! command -v pkg >/dev/null || ! command -v termux-setup-storage >/dev/null; then
  echo "Jalankan di aplikasi Termux pada HP pemilik." >&2
  exit 1
fi
if [[ ! -t 0 || ! -t 1 || -n "${CI:-}" || -n "${GITHUB_ACTIONS:-}" ]]; then
  echo "Setup memerlukan terminal interaktif; jangan jalankan di CI." >&2
  exit 1
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
owner_dir="$HOME/.local/share/nexa-signing/permanent-v1"
if [[ $# == 0 ]]; then
  if [[ -e "$owner_dir" ]]; then
    echo "Folder signing sudah ada. Jangan buat key baru. Jalankan dengan --resume." >&2
    exit 1
  fi
  set -- --new
fi

pkg update
pkg install -y python openjdk-17 gh age
if ! gh auth status --hostname github.com >/dev/null 2>&1; then
  gh auth login --hostname github.com --git-protocol https --web
fi
echo "Repository: keeyx666/NeXa-Dev; package: com.nexa.dev"
echo "Branch aktif: NeXa-Dev-Final"

# Check if signing already exists
if python3 "$script_dir/signing_setup.py" --status >/dev/null 2>&1; then
  echo "Status: Signing sudah dikonfigurasi. Build signed akan menggunakan kunci yang ada."
else
  echo "Status: Signing belum dikonfigurasi. Perlu buat kunci baru."
fi

downloads="$HOME/storage/downloads"
if [[ ! -d "$downloads" || ! -w "$downloads" ]]; then
  termux-setup-storage
  if [[ ! -d "$downloads" || ! -w "$downloads" ]]; then
    echo "Izinkan akses penyimpanan Termux, lalu jalankan ulang. Belum ada key dibuat." >&2
    exit 1
  fi
fi
backup="$downloads/NeXa-Dev-signing-$(date +%Y%m%d-%H%M%S).tar.age"
python3 "$script_dir/signing_setup.py" "$@" --encrypted-backup "$backup"

echo "Signing Secrets dan pin telah dikonfirmasi. Backup terenkripsi: $backup"
echo "Simpan salinan backup OFFLINE dan passphrase secara terpisah."
# The release workflow is present on the rebuild branch, not necessarily registered on main.
if gh workflow run release-build.yml --repo keeyx666/NeXa-Dev --ref mega-batch/nexa-dev-rebuild -f require_signed=true; then
  echo "Build signed diminta. Periksa Actions / Release readiness gate."
else
  echo "Signing SUKSES; dispatch belum dapat dilakukan. Minta build pada branch rebuild, jangan merge/push main."
fi
