"""Сравнение окон из 6, 12 и 18 измерений на общей выборке строк 19–120."""
import math
import sqlite3
from pathlib import Path
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = (6, 12, 18)


def run(db, width):
    sql = (ROOT / 'sql' / 'detect.sql').read_text(encoding='utf-8')
    if sql.count('12 PRECEDING') != 1 or sql.count('n < 12') != 2:
        raise ValueError('Изменились условия окна в detect.sql, проверьте запрос.')
    query = sql.replace('12 PRECEDING', f'{width} PRECEDING').replace('n < 12', f'n < {width}')
    rows = db.execute(query, {'delta': 1.5, 'k': 3}).fetchall()
    sample = [r for r in rows if r['i'] > max(WINDOWS)]
    if len(sample) != 102 or any(r['flag_z'] is None for r in sample):
        raise ValueError('Выборка отличается от условий опыта.')
    labels = {r['i'] for r in sample if r['is_anomaly']}
    alerts = {r['i'] for r in sample if r['flag_z']}
    print(width, sorted(alerts), len(labels & alerts), len(alerts-labels),
          len(labels-alerts), round(2*len(labels & alerts)/(len(labels)+len(alerts)), 3))


if __name__ == '__main__':
    with closing(sqlite3.connect(':memory:')) as connection:
        connection.row_factory = sqlite3.Row
        connection.create_function('sqrt', 1, math.sqrt)
        connection.executescript((ROOT / 'sql' / 'setup.sql').read_text(encoding='utf-8'))
        print('Окно | Номера сигналов z | TP FP FN F1')
        for size in WINDOWS:
            run(connection, size)
