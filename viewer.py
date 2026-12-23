import sqlite3
from contextlib import closing
from math import isfinite
from pathlib import Path
from time import monotonic

from generator import ROOT, metrics

BASES = {'Исходные': 'source.db', 'Синтез': 'synthetic.db', 'Контроль': 'control.db'}
ALL = 'Все три базы'
COLUMNS = ('№', 'Район', 'Путь, км', 'Время, мин', 'Цена, руб.')
DEMO = ROOT / 'runs' / 'demo'
QUERIES = {
    'Отбор по двум условиям': """SELECT COUNT(*) AS "Всего",
       SUM(km >= 10) AS "От 10 км",
       SUM(minutes >= 50) AS "От 50 мин",
       SUM(km >= 10 AND minutes >= 50) AS "Оба условия"
FROM deliveries;""",
    'По районам': """SELECT z.name AS "Район", COUNT(*) AS "Доставок",
       ROUND(AVG(d.minutes), 2) AS "Время, мин",
       ROUND(AVG(d.cost), 2) AS "Цена, руб."
FROM deliveries AS d JOIN zones AS z ON z.id = d.zone_id
GROUP BY z.id, z.name ORDER BY COUNT(*) DESC;""",
    'Дальние и долгие по районам': """SELECT z.name AS "Район",
       COUNT(d.id) AS "Всего доставок",
       COUNT(CASE WHEN d.km >= 10 THEN 1 END) AS "Дальние",
       COUNT(CASE WHEN d.minutes >= 50 THEN 1 END) AS "Долгие",
       COUNT(CASE WHEN d.km >= 10 AND d.minutes >= 50 THEN 1 END)
           AS "Дальние и долгие",
       ROUND(100.0 *
           COUNT(CASE WHEN d.km >= 10 AND d.minutes >= 50 THEN 1 END) /
           NULLIF(COUNT(CASE WHEN d.km >= 10 THEN 1 END), 0), 2)
           AS "Доля долгих среди дальних, %"
FROM zones AS z LEFT JOIN deliveries AS d ON d.zone_id = z.id
GROUP BY z.id, z.name ORDER BY z.name;""",
    'Средние значения': """SELECT COUNT(*) AS "Строк", ROUND(AVG(km), 3) AS "Путь, км",
       ROUND(AVG(minutes), 3) AS "Время, мин",
       ROUND(AVG(cost), 3) AS "Цена, руб."
FROM deliveries;""",
    'Самые долгие поездки': """SELECT id, km, minutes, cost FROM deliveries
ORDER BY minutes DESC, id LIMIT 20;""",
    'Структура базы': """SELECT type, name, sql FROM sqlite_schema WHERE sql IS NOT NULL;""",
    'План запроса': """EXPLAIN QUERY PLAN
SELECT COUNT(*) FROM deliveries WHERE km >= 10 AND minutes >= 50;""",
    'Внешние ключи': """PRAGMA foreign_key_check;""",
    'Целостность файла': """PRAGMA integrity_check;""",
}
JOIN = """SELECT d.id, z.name, d.km, d.minutes, d.cost
          FROM deliveries d JOIN zones z ON z.id = d.zone_id"""


def connect(folder, label):
    path = (Path(folder) / BASES[label]).resolve()
    db = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=1)
    db.execute('PRAGMA trusted_schema = OFF')
    db.execute('PRAGMA query_only = ON')
    return db


def conditions(zone, bounds):
    clauses, values = [], []
    if zone:
        clauses.append('z.name = ?')
        values.append(zone)
    for column, (lo, hi) in zip(('d.km', 'd.minutes', 'd.cost'), bounds):
        a, b = None, None
        for sign, value in [('>=', lo), ('<=', hi)]:
            if not value.strip():
                continue
            try:
                number = float(value.strip().replace(',', '.'))
            except ValueError:
                raise ValueError('Укажите число или оставьте поле пустым.') from None
            if not isfinite(number) or number < 0:
                raise ValueError('Граница должна быть конечным неотрицательным числом.')
            if sign == '>=':
                a = number
            else:
                b = number
            clauses.append(f'{column} {sign} ?')
            values.append(number)
        if a is not None and b is not None and a > b:
            raise ValueError('Значение «от» не должно превышать «до».')
    return (' WHERE ' + ' AND '.join(clauses) if clauses else ''), values


def select_rows(folder, label, where='', params=()):
    with closing(connect(folder, label)) as db:
        return db.execute(JOIN + where + ' ORDER BY d.id', params).fetchall()


def overview(folder):
    samples, stats, zones = {}, {}, set()
    for label in BASES:
        rows = [r[1:] for r in select_rows(folder, label)]
        if len(rows) < 2:
            raise ValueError('Для сравнения нужно не менее двух строк в каждой базе.')
        samples[label] = rows
        zones.update(row[0] for row in rows)
        stats[label] = metrics(rows)
    table = [(key, *(s[key] for s in stats.values())) for key in stats['Исходные']]
    return samples, table, sorted(zones)


def authorize(action, arg, detail, database, trigger):
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_RECURSIVE):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and detail.lower() != 'load_extension':
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_PRAGMA and arg.lower() in ('integrity_check', 'foreign_key_check'):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def query(folder, choice, sql):
    if not sql.strip():
        raise ValueError('Введите один запрос или выберите готовый пример.')
    labels = BASES if choice == ALL else [choice]
    result = []
    for label in labels:
        with closing(connect(folder, label)) as db:
            db.set_authorizer(authorize)
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1000000)
            deadline = monotonic() + 3
            db.set_progress_handler(lambda: int(monotonic() > deadline), 5000)
            try:
                cursor = db.execute(sql)
                if cursor.description is None:
                    raise ValueError('Нужен запрос, возвращающий строки.')
                header = ['База'] + [col[0] for col in cursor.description]
                rows = cursor.fetchmany(50001)
                if len(rows) > 50000:
                    raise ValueError('Слишком много строк. Добавьте LIMIT 50000 или фильтр.')
                result.extend((label, *row) for row in rows)
            except sqlite3.Error as error:
                if 'authorized' in str(error) or 'prohibited' in str(error):
                    raise ValueError('Здесь разрешены только запросы на чтение и проверки базы.') from None
                if 'interrupted' in str(error):
                    raise ValueError('Запрос выполнялся дольше 3 секунд. Уточните условия.') from None
                raise ValueError(f'Проверьте SQL. {error}') from None
    return header, result
