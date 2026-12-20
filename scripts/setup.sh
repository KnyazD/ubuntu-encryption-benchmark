#!/usr/bin/env bash
# Один полный цикл в Ubuntu Desktop 24.04 amd64. Вывод направляется в журнал.
set -euo pipefail
export LC_ALL=C
umask 077
[[ $EUID -eq 0 ]] || { echo 'Запустите через sudo bash' >&2; exit 2; }
[[ $# -le 1 && -f /etc/fscrypt.conf ]] || { echo 'Сначала выполните install.sh' >&2; exit 2; }
[[ $(df -Pk /var/tmp | awk 'END {print $4}') -ge 4194304 ]] ||
    { echo 'Требуется не менее 4 ГиБ в /var/tmp' >&2; exit 2; }
script=$(cd "$(dirname "$0")" && pwd -P)
pkg=
if [[ $# -eq 1 ]]; then pkg=$(realpath -e "$1"); [[ -f $pkg ]]; fi
D=$(mktemp -d /var/tmp/enc-lab.XXXXXXXXXX)
echo "$D" >"$D/.owner"
finish() {
    rc=$?
    trap - EXIT INT TERM
    cd /
    if ! bash "$script/cleanup.sh" "$D"; then
        echo "Не удалось очистить $D. Проверьте подключения и повторите cleanup.sh." >&2
        exit 1
    fi
    exit "$rc"
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
cd "$D"
export HOME=$D GNUPGHOME=$D/session
echo "Workspace $D"
date -u +%FT%TZ
uname -r
dpkg-query -W cryptsetup-bin fscrypt gocryptfs ecryptfs-utils gpg
# Хеш относится к проверенному пакету из исходного опыта.
file=veracrypt-console-1.26.31-Ubuntu-24.04-amd64.deb
if [[ -n $pkg ]]; then
    cp -- "$pkg" vc.deb
else
    wget -nv --timeout=45 --tries=2 -O vc.deb "https://github.com/veracrypt/VeraCrypt/releases/download/VeraCrypt_1.26.31/$file"
fi
echo 'a2bf0462ca3d4198bd82f24f23ce006cf38d711b5ceec51bd61d22ebe4563fcc  vc.deb' | sha256sum -c -
dpkg-deb -x vc.deb vc
v=$D/vc/usr/bin/veracrypt
"$v" -t --version
mkdir session base luks ec go vera
truncate -s 1024M base.img
truncate -s 1024M luks.img
mkext() { mkfs.ext4 -q -O encrypt -E lazy_itable_init=0,lazy_journal_init=0 "$1"; }
mkext base.img
mount -o loop base.img base
mkdir base/{plain,lower,back,fs}
mapper="enc-${D##*.}"
head -c 32 /dev/urandom >luks.key
cryptsetup luksFormat --type luks2 --batch-mode -d luks.key luks.img
cryptsetup open -d luks.key luks.img "$mapper"
touch luks-open
cryptsetup status "$mapper"
mkext "/dev/mapper/$mapper"
mount "/dev/mapper/$mapper" luks
fscrypt setup --quiet "$D/base"
head -c 32 /dev/urandom >fs.key
fscrypt encrypt --quiet --source=raw_key --name=lab --key="$D/fs.key" "$D/base/fs"
touch fs-ready
fscrypt status "$D/base/fs"
openssl rand -hex 32 >go.key
gocryptfs -q -init -passfile "$D/go.key" "$D/base/back" >go-init.log 2>&1
gocryptfs -q -passfile "$D/go.key" "$D/base/back" "$D/go"
gocryptfs -info base/back
openssl rand -hex 16 >ec.key
keyctl link @u @s
ecryptfs-add-passphrase --fnek - <ec.key | sed -n 's/.*\[\([a-f0-9]*\)\].*/\1/p' >ids
[[ $(wc -l <ids) == 2 ]]
a=$(head -1 ids)
b=$(tail -1 ids)
mount -i -t ecryptfs "$D/base/lower" "$D/ec" \
    -o "ecryptfs_sig=$a,ecryptfs_fnek_sig=$b,ecryptfs_cipher=aes,ecryptfs_key_bytes=32"
echo 'VeraCrypt: creating 1 GiB volume'
openssl rand -hex 24 >vc.key
"$v" -t --non-interactive --create "$D/volume.hc" --volume-type=normal \
    --size=1024M --encryption=AES --hash=SHA-512 --filesystem=ext4 \
    --random-source=/dev/urandom --pim=0 --keyfiles="" --stdin <vc.key
touch vc-created
"$v" -t --non-interactive --stdin --pim=0 --keyfiles="" "$D/volume.hc" "$D/vera" <vc.key
python3 -I -u "$script/benchmark.py"
# Проверка с раздельными профилями отправителя и получателя.
mkdir sender
addr=lab19@example.invalid
gpg --export "$addr" | gpg --homedir "$D/sender" --batch --import
gpg --homedir "$D/sender" --batch --trust-model always --cipher-algo AES256 \
    --compress-algo none -o base/letter -r "$addr" -e base/plain/data
if gpg --homedir "$D/sender" --batch --status-fd 1 -o /dev/null --yes -d base/letter >denied 2>error; then
    echo 'Unexpected sender access' >&2
    exit 1
fi
grep -q 'NO_SECKEY' denied
gpg --batch -o base/received -d base/letter
cmp base/received base/plain/data
echo 'GPG sender NO_SECKEY, receiver OK'
fscrypt lock --quiet "$D/base/fs"
fscrypt status "$D/base/fs" | grep 'Unlocked: No'
[[ ! -e base/fs/data ]]
fscrypt unlock --key="$D/fs.key" --quiet "$D/base/fs"
cmp base/fs/data base/plain/data
echo 'FSCRYPT lock/unlock OK'
echo done
