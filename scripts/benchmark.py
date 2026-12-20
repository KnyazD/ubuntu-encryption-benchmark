"""Шесть проходов в уже подключённом стенде. Запускается только из setup.sh."""
import hashlib
import os
from pathlib import Path
import subprocess
from time import perf_counter_ns

MIB = 1024**2
PATHS = ['base/plain', 'luks', 'base/fs', 'ec', 'vera', 'go']


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def cold():
    os.sync()
    Path('/proc/sys/vm/drop_caches').write_text('1\n')


def timed(fn, *args):
    start = perf_counter_ns()
    fn(*args)
    return (perf_counter_ns() - start) / 1e9


def write(path, source):
    with path.open('wb', buffering=0) as f:
        for i in range(0, len(source), MIB):
            require(f.write(source[i:i + MIB]) == MIB, 'Short write')
        os.fsync(f.fileno())


def read(path, dest):
    with path.open('rb', buffering=0) as f:
        for i in range(0, len(dest), MIB):
            require(f.readinto(dest[i:i + MIB]) == MIB, 'Short read')


def small(directory, source):
    for k in range(64):
        with (directory / str(k)).open('wb', buffering=0) as f:
            require(f.write(source[k*4096:(k+1)*4096]) == 4096, 'Short write')
            os.fsync(f.fileno())


def process(command, output):
    subprocess.run(command, check=True)
    with Path(output).open('rb') as f:
        os.fsync(f.fileno())


def main():
    root = Path.cwd()
    require(root.parent == Path('/var/tmp') and root.name.startswith('enc-lab.')
            and (root / '.owner').read_text().strip() == str(root)
            and os.environ.get('GNUPGHOME') == str(root / 'session'),
            'Run via setup.sh')
    for mount in ['base', 'luks', 'ec', 'vera', 'go']:
        require(os.path.ismount(mount), mount)
        subprocess.run(['findmnt', '-no', 'SOURCE,TARGET,FSTYPE', '-T', mount], check=True)
    status = subprocess.check_output(['fscrypt', 'status', root/'base/fs'], text=True)
    require('Unlocked: Yes' in status, 'fscrypt locked')
    buf = os.urandom(96*MIB)
    out = bytearray(len(buf))
    src, dest = memoryview(buf), memoryview(out)
    print('sha256', hashlib.sha256(buf).hexdigest())
    # Первый проход выделяет блоки до начала измерений.
    for name in PATHS:
        d = Path(name)
        write(d/'data', src)
        require((d/'data').read_bytes() == buf, name)
        (d/'set').mkdir()
        small(d/'set', src)
    print('preflight OK')
    for i in range(6):
        for name in PATHS[i:] + PATHS[:i]:
            d = Path(name)
            cold()
            w = timed(write, d/'data', src)
            cold()
            reads = []
            for _ in range(2):
                out[:] = bytes(len(buf))
                reads.append(timed(read, d/'data', dest))
                require(out == buf, name)
            s = timed(small, d/'set', src)
            for k in range(64):
                require((d/'set'/str(k)).read_bytes() == src[k*4096:(k+1)*4096], name)
            print('SEQ', i+1, name, w, *reads, s, 'OK', sep=',')
    # Временный профиль с одноразовым ключом, без реальных документов.
    user = 'Lab19 <lab19@example.invalid>'
    gpg = ['gpg', '--batch', '--yes', '--quiet', '--pinentry-mode', 'loopback',
           '--passphrase', '']
    subprocess.run(gpg + ['--quick-generate-key', user, 'rsa3072', 'encr', '1d'], check=True)
    plain = 'base/plain/data'
    operations = [
        ('copy', ['cp', '--reflink=never', plain, 'base/copy'], 'base/copy'),
        ('enc', gpg + ['--cipher-algo', 'AES256', '--compress-algo', 'none',
                       '-o', 'base/msg', '-r', user, '-e', plain], 'base/msg'),
        ('dec', gpg + ['-o', 'base/backfile', '-d', 'base/msg'], 'base/backfile'),
    ]
    for i in range(7):  # Нулевой проход служит для прогрева.
        for key, command, output in operations:
            cold()
            seconds = timed(process, command, output)
            if key != 'enc':
                require(Path(output).read_bytes() == buf, key)
            print('FILE', i, key, seconds, 'OK', sep=',')


if __name__ == '__main__':
    main()
