"""Проверка полноты журнала и пересчёт таблиц 6–8 без сторонних библиотек."""
import argparse
import csv
from math import isfinite
from pathlib import Path
from statistics import median

STORES = {'base/plain': 'ext4', 'luks': 'LUKS2', 'base/fs': 'fscrypt',
          'ec': 'eCryptfs', 'vera': 'VeraCrypt', 'go': 'gocryptfs'}
OPS = {'copy': 'copy', 'enc': 'encrypt', 'dec': 'decrypt'}
METRICS = ['write_MiB_s', 'read_MiB_s', 'repeat_MiB_s', 'small_ms', 'file_s']


def parse(log):
    data = {}
    lines = log.read_text(encoding='utf-8').splitlines()
    if 'done' not in lines or 'preflight OK' not in lines:
        raise ValueError('Журнал не завершён или нет проверки данных')
    for num, line in enumerate(lines, 1):
        if not line.startswith(('SEQ,', 'FILE,')):
            continue
        kind, step, key, *raw, status = line.split(',')
        step = int(step)
        seq = kind == 'SEQ'
        name = (STORES if seq else OPS)[key]
        values = list(map(float, raw))
        if (len(values) != (4 if seq else 1) or status != 'OK'
                or not all(isfinite(v) and v > 0 for v in values)
                or (step, name) in data):
            raise ValueError(f'Некорректная запись или повтор в строке {num}')
        data[step, name] = values
    expected = {(i, name) for i in range(1, 7) for name in STORES.values()}
    expected.update((i, name) for i in range(7) for name in OPS.values())
    if data.keys() != expected:
        raise ValueError(f'Нарушен состав проходов: {expected ^ data.keys()}')
    return data


def write_csv(path, rows):
    with path.open('w', newline='', encoding='utf-8') as file:
        csv.writer(file, lineterminator='\n').writerows(rows)


def analyze(log, out):
    data = parse(log)
    raw = [['round', 'variant', *METRICS]]
    series = {}
    for (i, name), values in sorted(data.items()):
        if i == 0:
            continue
        if name in STORES.values():
            metrics = [96/v for v in values[:3]] + [values[3]*1000, None]
        else:
            metrics = [None]*4 + values
        raw.append([i, name, *('' if v is None else f'{v:.9f}' for v in metrics)])
        for k, v in zip(METRICS, metrics):
            if v is not None:
                series.setdefault((name, k), []).append(v)
    summary = [['variant', 'metric', 'n', 'min', 'median', 'max', 'baseline', 'delta_pct']]
    for name in [*STORES.values(), *OPS.values()]:
        base = 'ext4' if name in STORES.values() else 'copy'
        for metric in METRICS:
            if (name, metric) not in series:
                continue
            row = series[name, metric]
            delta = 100 * (median(row) / median(series[base, metric]) - 1)
            digits = 3 if metric == 'file_s' else 1
            summary.append([name, metric, len(row),
                            *(f'{fn(row):.{digits}f}' for fn in (min, median, max)),
                            base, f'{delta:.1f}'])
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out/'results.csv', raw)
    write_csv(out/'summary.csv', summary)
    print(f'{out}: 36 SEQ + 18 FILE, 3 warm-ups excluded, {len(summary)-1} medians')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    analyze(args.log, args.out)
