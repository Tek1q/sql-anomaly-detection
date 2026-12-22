import csv
import json
import math
import sqlite3
import unittest
from datetime import datetime, timedelta
from fractions import Fraction

from app import ROOT, detect, open_detector, report


def records(values, sensor='A'):
    start = datetime(2026, 1, 1)
    return [(sensor, str(start + timedelta(minutes=i)), v, 0)
            for i, v in enumerate(values)]


class TestReviewedDemo(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.create_function('sqrt', 1, math.sqrt)
        self.db.executescript((ROOT / 'sql' / 'setup.sql').read_text(encoding='utf-8'))
        self.sql = (ROOT / 'sql' / 'detect.sql').read_text(encoding='utf-8')

    def replace(self, rows):
        self.db.execute('DELETE FROM measurements')
        self.db.executemany('INSERT INTO measurements VALUES (?, ?, ?, ?)', rows)

    def flags(self, k):
        return list(self.db.execute(self.sql, {'delta': 1.5, 'k': k}))

    def test_fractional_z_boundary(self):
        for current, k in [(20.05, 1.), (20.01, .2), (19.99, .2)]:
            with self.subTest(current=current):
                self.replace(records([19.95, 20.05] * 6 + [current]))
                self.assertEqual(self.flags(k - .000001)[-1]['flag_z'], 1)
                self.assertEqual(self.flags(k)[-1]['flag_z'], 1)
                self.assertEqual(self.flags(k + .000001)[-1]['flag_z'], 0)

    def test_separate_series_order_and_zero_spread(self):
        self.replace(list(reversed(records([20.] * 13) + records([22.] * 13, 'B'))))
        rows = self.flags(3)
        for group, value in [(rows[:13], 20.), (rows[13:], 22.)]:
            self.assertEqual([r['n'] for r in group], list(range(13)))
            self.assertEqual([r['i'] for r in group], list(range(1, 14)))
            self.assertIsNone(group[0]['prev'])
            self.assertEqual(group[-1]['mu'], value)
            self.assertIsNone(group[-1]['flag_z'])

    def test_input_contract(self):
        for rec in [('T-01', '2026-01-01 09:00:00', 20., 0),
                    (' ', '2025-01-01 00:00:00', 20., 0),
                    ('A', 'not-a-date', 20., 0),
                    ('A', '2025-02-31 00:00:00', 20., 0),
                    ('A', '2025-01-01 00:00:00', 'broken', 0),
                    ('A', '2025-01-01 00:00:00', 20.123, 0),
                    ('A', '2025-01-01 00:00:00', 1000001, 0),
                    ('A', '2025-01-01 00:00:00', 20., 2)]:
            with self.subTest(row=rec), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute('INSERT INTO measurements VALUES (?, ?, ?, ?)', rec)

    def test_exact_oracle_at_several_thresholds(self):
        for delta, k in [('0.30', '0.2'), ('1.15', '1'), ('1.5', '3'), ('4.15', '4')]:
            rows = detect(float(delta), float(k))
            values = [Fraction(str(r['value'])) for r in rows]
            for i in range(12, len(rows)):
                past = values[i-12:i]
                mean = sum(past)/12
                var = sum((x-mean)**2 for x in past)/12
                self.assertEqual(rows[i]['flag_lag'], abs(values[i]-past[-1]) >= Fraction(delta))
                self.assertEqual(rows[i]['flag_z'],
                                 (values[i]-mean)**2 >= Fraction(k)**2 * var if var else None)

    def test_shared_session_keeps_independent_thresholds(self):
        with open_detector() as query:
            repeat = report(query())
            self.assertNotEqual(report(query(100, 100)), repeat)
            self.assertEqual(report(query()), repeat)
        self.assertEqual(json.loads((ROOT / 'results' / 'expected_metrics.json').read_text(encoding='utf-8')),
                         repeat)

    def test_example_csv(self):
        with (ROOT / 'results' / 'example_results.csv').open(encoding='utf-8-sig', newline='') as sample:
            rows = list(csv.DictReader(sample, delimiter=';'))
        expected = [{k: '' if v is None else str(v) for k, v in r.items()} for r in detect()]
        self.assertEqual(rows, expected)

    def test_existing_table_is_preserved(self):
        row = ('extra', '2026-01-01 10:00:00', 21., 0)
        self.db.execute('INSERT INTO measurements VALUES (?, ?, ?, ?)', row)
        with self.assertRaises(sqlite3.OperationalError):
            self.db.executescript((ROOT / 'sql' / 'setup.sql').read_text(encoding='utf-8'))
        saved = self.db.execute("SELECT * FROM measurements WHERE sensor_id='extra'").fetchone()
        self.assertEqual(tuple(saved), row)
