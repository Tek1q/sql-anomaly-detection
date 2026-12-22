"""Медианы трёх запусков SQLite. Время подготовки таблиц не учитывается."""
import argparse
import csv
import math
import platform
import sqlite3
from contextlib import closing
from pathlib import Path
from statistics import median
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
PARAMS = {'delta': 1.5, 'k': 3}
SIZES = (1000, 10000, 100000, 1000000)
RANGE = """SELECT ts,value FROM sample {}
WHERE sensor_id='T-01' AND ts >= '2026-01-01 10:00:00' AND ts < '2026-01-01 11:00:00'"""
INDEXED = RANGE.format('INDEXED BY sensor_time')
SCAN = RANGE.format('NOT INDEXED')


def prepare(size):
    db = sqlite3.connect(':memory:')
    db.create_function('sqrt', 1, math.sqrt)
    db.executescript((ROOT / 'sql/setup.sql').read_text(encoding='utf-8'))
    db.executescript("""
        CREATE TEMP TABLE pattern AS SELECT row_number() OVER (ORDER BY ts) AS pos,
            value, is_anomaly FROM measurements;
        DELETE FROM measurements;
    """)
    db.execute("""WITH RECURSIVE seq(i) AS (
        SELECT 0 UNION ALL SELECT i+1 FROM seq WHERE i+1 < ?
    ) INSERT INTO measurements
    SELECT 'T-01', datetime('2026-01-01 09:00:00', '+' || i || ' minutes'),
           value, is_anomaly FROM seq JOIN pattern ON pos = i % 120 + 1""", (size,))
    # Для отключения индекса берём отдельную копию с rowid.
    db.executescript("""CREATE TABLE sample AS SELECT * FROM measurements;
                        CREATE INDEX sensor_time ON sample(sensor_id,ts);""")
    return db


def plan(db, query):
    rows = db.execute('EXPLAIN QUERY PLAN ' + query, PARAMS)
    return '\n'.join(str(row) for row in rows)


def timed(db, sql, expected):
    def run():
        start = perf_counter()
        count = sum(1 for _ in db.execute(sql, PARAMS))
        elapsed = (perf_counter() - start) * 1000
        if count != expected:
            raise RuntimeError(f'Получено {count} строк вместо {expected}')
        return elapsed
    return round(median(run() for _ in range(3)), 5)


def measure(size):
    full = (ROOT / 'sql/detect.sql').read_text(encoding='utf-8')
    with closing(prepare(size)) as db:
        plans = '\n'.join(f'{title}\n{plan(db, sql)}' for title, sql in
                          [('detect.sql', full), (INDEXED, INDEXED), (SCAN, SCAN)])
        return dict(rows=size, repeats=3, full_ms=timed(db, full, size),
                    index_ms=timed(db, INDEXED, 60), scan_ms=timed(db, SCAN, 60),
                    range_rows=60), plans


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'results')
    out = parser.parse_args().output_dir
    out.mkdir(exist_ok=True, parents=True)
    env = f'{platform.platform()} Python {platform.python_version()} SQLite {sqlite3.sqlite_version}'
    print(env)
    with (out / 'benchmark.csv').open('w', newline='', encoding='utf-8') as file, (
            out / 'query_plan.txt').open('w', encoding='utf-8') as plans:
        print(env, file=plans)
        for size in SIZES:
            row, details = measure(size)
            if size == SIZES[0]:
                writer = csv.DictWriter(file, fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            print(row, flush=True)
            print(f'\n{size} rows\n{details}', file=plans)


if __name__ == '__main__':
    main()
