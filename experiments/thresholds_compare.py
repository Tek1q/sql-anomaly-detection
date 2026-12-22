"""Сравнение трёх пар порогов на исходных 120 измерениях."""
import argparse
import csv
import math
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def compare():
    with closing(sqlite3.connect(':memory:')) as db:
        db.row_factory = sqlite3.Row
        db.create_function('sqrt', 1, math.sqrt)
        db.executescript((ROOT / 'sql/setup.sql').read_text(encoding='utf-8'))
        sql = (ROOT / 'sql/detect.sql').read_text(encoding='utf-8')
        for delta, k in [(1, 2), (1.5, 3), (2, 4)]:
            data = db.execute(sql, dict(delta=delta, k=k))
            rows = [r for r in data if r['flag_lag'] is not None and r['flag_z'] is not None]
            for method in ('lag', 'z'):
                pairs = [(r['is_anomaly'], r['flag_' + method]) for r in rows]
                tp, fp, fn, tn = (pairs.count(p) for p in [(1,1), (0,1), (1,0), (0,0)])
                yield dict(delta=delta, k=k, method=method, n=len(rows),
                           tp=tp, fp=fp, fn=fn, tn=tn, precision=tp/(tp+fp),
                           recall=tp/(tp+fn), f1=2*tp/(2*tp+fp+fn))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'results')
    out = parser.parse_args().output_dir
    out.mkdir(exist_ok=True, parents=True)
    rows = list(compare())
    with (out / 'thresholds.csv').open('w', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    main()
