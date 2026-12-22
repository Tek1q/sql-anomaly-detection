import unittest
from contextlib import closing
from experiments import benchmark as bench, thresholds_compare as thresholds


class ExperimentTests(unittest.TestCase):
    def test_metrics(self):
        rows = list(thresholds.compare())
        self.assertEqual([(r['tp'], r['fp'], r['fn']) for r in rows],
                         [(4,4,3),(5,0,2),(3,3,4),(5,0,2),(3,3,4),(4,0,3)])
        self.assertEqual({r['n'] for r in rows}, {108})

    def test_plans(self):
        with closing(bench.prepare(1000)) as db:
            self.assertIn('SEARCH', bench.plan(db, bench.INDEXED))
            self.assertIn('SCAN', bench.plan(db, bench.SCAN))
            self.assertEqual(sorted(db.execute(bench.INDEXED)), sorted(db.execute(bench.SCAN)))

    def test_measurement(self):
        row, plan = bench.measure(1000)
        self.assertEqual((row['rows'], row['range_rows'], row['repeats']), (1000, 60, 3))
        self.assertIn('measurements', plan)
        self.assertGreater(row['full_ms'], 0)
