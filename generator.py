import csv
import sqlite3
from contextlib import closing
from math import isfinite
from pathlib import Path
from random import Random
from statistics import correlation, fmean, median, pstdev

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'data' / 'source.csv'
FIELDS = ['zone', 'km', 'minutes', 'cost']


def parse_row(values):
    zone, km, minutes, cost = values
    zone = zone.strip()
    km, minutes, cost = float(km), int(minutes), int(cost)
    if (not zone or len(zone) > 60 or not isfinite(km)
            or not 0.1 <= km <= 10000
            or not 1 <= minutes <= 100000 or not 1 <= cost <= 10000000):
        raise ValueError("Недопустимый район, путь, время или цена.")
    return zone, km, minutes, cost


def read_source(path):
    rows = []
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.reader(stream)
        if next(reader, None) != FIELDS:
            raise ValueError('Ожидается заголовок zone,km,minutes,cost и разделитель запятая.')
        for line, values in enumerate(reader, 2):
            try:
                rows.append(parse_row(values))
            except ValueError:
                raise ValueError(f'Проверьте значения в строке {line} CSV.') from None
    if len(rows) < 2:
        raise ValueError('Для сравнения нужны как минимум две строки.')
    return rows


def generate(source, count, seed):
    if not 100 <= count <= 50000:
        raise ValueError('Количество строк должно быть от 100 до 50 000.')
    rng = Random(seed)
    result = []
    for _ in range(count):
        zone, km, minutes, cost = rng.choice(source)
        km = min(10000, max(0.1, round(km + rng.uniform(-0.3, 0.3), 1)))
        minutes = min(100000, max(1, minutes + rng.randint(-2, 2)))
        cost = min(10000000, max(1, cost + rng.randint(-10, 10)))
        result.append((zone, km, minutes, cost))
    return result


def shuffled(rows, seed):
    rng = Random(seed + 1)
    columns = [list(col) for col in zip(*rows)]
    for col in columns:
        rng.shuffle(col)
    return list(zip(*columns))


def metrics(rows):
    zones, km, minutes, cost = zip(*rows)
    result = {'Строк': len(rows)}
    for title, col in [('Расстояние, км', km), ('Время, мин', minutes), ('Цена, руб.', cost)]:
        result[title + ' · среднее'] = fmean(col)
        result[title + ' · σ'] = pstdev(col)
        result[title + ' · медиана'] = median(col)
    pairs = [('км и время', km, minutes), ('км и цена', km, cost),
             ('время и цена', minutes, cost)]
    for name, x, y in pairs:
        result['r · ' + name] = correlation(x, y) if min(x) != max(x) and min(y) != max(y) else None
    result['От 10 км и 50 мин, %'] = 100 * sum(x >= 10 and y >= 50 for x, y in zip(km, minutes)) / len(rows)
    return result


def write_db(path, rows):
    zones = {name: i for i, name in enumerate(sorted({r[0] for r in rows}), 1)}
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript((ROOT / 'schema.sql').read_text(encoding='utf-8'))
        db.executemany('INSERT INTO zones(name,id) VALUES (?,?)', zones.items())
        db.executemany('INSERT INTO deliveries(zone_id,km,minutes,cost) VALUES (?,?,?,?)',
                       ((zones[z], km, t, c) for z, km, t, c in rows))
        if db.execute('PRAGMA foreign_key_check').fetchall():
            raise ValueError('Нарушена связь с районами.')
        if db.execute('PRAGMA integrity_check').fetchone() != ('ok',):
            raise ValueError('Ошибка проверки базы.')
        return db.execute('SELECT COUNT(*) FROM deliveries WHERE km >= 10 AND minutes >= 50').fetchone()[0]


def save_csv(path, header, rows):
    with path.open('w', newline='', encoding='utf-8-sig') as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)


def run(path, count, seed, folder):
    source = read_source(path)
    sample = generate(source, count, seed)
    control = shuffled(sample, seed)
    stats = [metrics(group) for group in (source, sample, control)]
    comparison = [(key, *(s[key] for s in stats)) for key in stats[0]]
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    write_db(folder / 'source.db', source)
    for name, rows in [('synthetic', sample), ('control', control)]:
        write_db(folder / (name + '.db'), rows)
        save_csv(folder / (name + '.csv'), FIELDS, rows)
    save_csv(folder / 'metrics.csv', ['Показатель', 'Исходные', 'Синтез', 'Контроль'], comparison)
    (folder / 'settings.txt').write_text(f'file={Path(path).name}\ncount={count}\nseed={seed}\n', encoding='utf-8')
    return comparison
