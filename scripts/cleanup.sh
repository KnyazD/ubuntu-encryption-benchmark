#!/usr/bin/env bash
# При сбое сохраняем файлы, если не удалось закрыть хотя бы один том.
set -euo pipefail
export LC_ALL=C
D=${1:-}
[[ $EUID -eq 0 && $D =~ ^/var/tmp/enc-lab\.[a-zA-Z0-9]{10}$ ]] || exit 2
[[ ! -L $D && $(stat -c '%u:%a' "$D") == 0:700 && -f $D/.owner ]] || exit 2
[[ $(cat "$D/.owner") == "$D" ]] || exit 2
cd "$D"
export HOME=$D GNUPGHOME=$D/session
mapper="enc-${D##*.}"
if [[ -f vc-created ]] && { mountpoint -q vera || ./vc/usr/bin/veracrypt -t -l "$D/volume.hc" >/dev/null 2>&1; }; then
    ./vc/usr/bin/veracrypt -t --non-interactive --dismount "$D/volume.hc"
fi
for m in ec go; do
    if mountpoint -q "$m"; then umount "$D/$m"; fi
done
if [[ -e ids ]]; then
    while read -r sig; do
        [[ $sig =~ ^[0-9a-f]{16}$ ]] || continue
        if key=$(keyctl search @u user "$sig" 2>/dev/null); then
            keyctl unlink "$key" @u
        fi
    done <ids
fi
if mountpoint -q base; then
    if [[ -e fs-ready ]] && fscrypt status "$D/base/fs" | grep -q 'Unlocked: Yes'; then
        fscrypt lock --quiet "$D/base/fs"
    fi
    umount "$D/base"
fi
if mountpoint -q luks; then umount "$D/luks"; fi
if [[ -e luks-open && -b /dev/mapper/$mapper ]]; then cryptsetup close "$mapper"; fi
for g in session sender; do
    if [[ -d $g ]]; then gpgconf --homedir "$D/$g" --kill gpg-agent; fi
done
cd /
python3 - "$D" <<'PY'
from pathlib import Path
import shutil, sys
p = Path(sys.argv[1])
for line in Path('/proc/self/mountinfo').read_text().splitlines():
    target = Path(line.split()[4])
    if p == target or p in target.parents:
        raise SystemExit(f'Mount still present: {target}')
for file in Path('/sys/block').glob('loop*/loop/backing_file'):
    try:
        if file.read_text().startswith(str(p) + '/'):
            raise SystemExit(f'Loop device still present: {file}')
    except FileNotFoundError:
        pass
shutil.rmtree(p)
PY
echo 'CLEANUP OK'
