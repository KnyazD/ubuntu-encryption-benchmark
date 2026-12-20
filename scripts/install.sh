#!/usr/bin/env bash
# Установка только недостающих пакетов для отдельной учебной ВМ.
set -euo pipefail
export LC_ALL=C
[[ $EUID -eq 0 ]] || { echo 'Запустите через sudo bash scripts/install.sh' >&2; exit 1; }
. /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 && $(dpkg --print-architecture) == amd64 ]] ||
    { echo 'Нужна Ubuntu 24.04 amd64' >&2; exit 1; }
packages=(python3 python3-pil fonts-dejavu-core cryptsetup-bin e2fsprogs fscrypt
          gocryptfs ecryptfs-utils keyutils gpg gpg-agent openssl libfuse2t64
          fuse3 util-linux wget ca-certificates)
missing=()
for pkg in "${packages[@]}"; do
    if [[ $(dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null || true) != 'install ok installed' ]]; then
        missing+=("$pkg")
    fi
done
if (( ${#missing[@]} )); then
    apt-get update
    apt-get --no-remove --no-install-recommends install -y "${missing[@]}"
fi
if [[ ! -e /etc/fscrypt.conf ]]; then fscrypt setup --quiet; fi
python3 -c 'from PIL import Image, ImageFont'
dpkg-query -W "${packages[@]}"
echo 'Dependencies OK. VeraCrypt is unpacked separately by setup.sh.'
