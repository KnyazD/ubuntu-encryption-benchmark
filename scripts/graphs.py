"""Построение четырёх диаграмм из summary.csv. Зависимость: Pillow."""
import argparse
import csv
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

CHARTS = [
    ('write_MiB_s', 'Запись файла объёмом 96 МиБ', 'МиБ/с', 'write_speed'),
    ('read_MiB_s', 'Первое чтение файла объёмом 96 МиБ', 'МиБ/с', 'read_speed'),
    ('small_ms', 'Запись 64 файлов по 4 КиБ', 'мс', 'small_files'),
    ('file_s', 'Обработка файла объёмом 96 МиБ в GnuPG', 'с', 'gnupg'),
]
LABELS = {'copy': 'Копирование', 'encrypt': 'Шифрование', 'decrypt': 'Расшифрование'}
NAVY, TEAL, INK = '#365675', '#007979', '#122F4D'


def font(size, bold=False):
    if os.name == 'nt':
        name = 'arialbd.ttf' if bold else 'arial.ttf'
    else:
        name = 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'
    return ImageFont.truetype(name, size)


def chart(rows, metric, title, unit, filename, out):
    values = [(r['variant'], r['median']) for r in rows if r['metric'] == metric]
    if len(values) != (3 if metric == 'file_s' else 6):
        raise ValueError(f'Неполная таблица для {metric}')
    speed = unit == 'МиБ/с'
    if metric != 'file_s':
        values.sort(key=lambda t: float(t[1]), reverse=speed)
    maximum = max(float(v) for _, v in values)
    img = Image.new('RGB', (1600, 850), 'white')
    d = ImageDraw.Draw(img)
    d.text((62, 42), title, font=font(50, True), fill=INK)
    note = 'выше скорость' if speed else 'меньше время'
    d.text((65, 123), f'Медиана шести проходов, {unit}   /   Лучше, когда {note}',
           font=font(30), fill=NAVY)
    step = 546 // len(values)
    for i, (name, value) in enumerate(values):
        y = 201 + i*step + step//2
        x = 420 + round(920*float(value)/maximum)
        d.text((390, y), LABELS.get(name, name), anchor='rm', font=font(35), fill=INK)
        d.rectangle((420, y-28, x, y+28), fill=NAVY if name in ('ext4', 'copy') else TEAL)
        d.text((x+22, y), value.replace('.', ','), anchor='lm', font=font(35, True), fill=INK)
    control = 'копирование файла' if metric == 'file_s' else 'ext4 без шифрования'
    d.text((65, 775), 'Синим показан контрольный вариант (' + control + ').',
           font=font(27), fill=NAVY)
    img.save(out/(filename + '.png'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('summary', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with args.summary.open(encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f))
    for options in CHARTS:
        chart(rows, *options, args.out)
    print(f'{args.out}: {len(CHARTS)} PNG')
