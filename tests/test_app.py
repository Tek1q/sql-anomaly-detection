import csv
import io
import unittest
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import urlopen
from app import detect, report, EVENTS, Handler, HTTPServer


class TestCourseDemo(unittest.TestCase):
    def test_exact_results(self):
        rows = detect()
        self.assertEqual(len(rows), 120)
        self.assertEqual(tuple(r['i'] for r in rows if r['is_anomaly']), EVENTS)
        self.assertTrue(all(r['flag_lag'] is None and r['flag_z'] is None for r in rows[:12]))
        self.assertEqual([r['n'] for r in rows], list(range(12)) + [12]*108)
        self.assertAlmostEqual(rows[23]['jump'], 4.15)
        self.assertAlmostEqual(rows[71]['value'] - rows[71]['mu'], 1.0, places=6)
        a, b = (report(rows)[m] for m in ('flag_lag', 'flag_z'))
        self.assertEqual([a[x] for x in ('tp','fp','fn','tn')], [3,3,4,98])
        self.assertEqual([b[x] for x in ('tp','fp','fn','tn')], [5,0,2,101])

    def test_thresholds(self):
        rs = report(detect(100, 100))
        self.assertTrue(all(r['recall'] == 0 and not r['alerts'] for r in rs.values()))

    def test_lag_decimal_boundary(self):
        self.assertEqual(detect(1.15)[71]["flag_lag"], 1)
        self.assertEqual(detect(1.150001)[71]["flag_lag"], 0)

    def test_http_and_csv(self):
        with HTTPServer(('127.0.0.1', 0), Handler) as server, ThreadPoolExecutor(1) as pool:
            result = pool.submit(server.serve_forever)
            origin = f'http://127.0.0.1:{server.server_port}'
            try:
                html = urlopen(origin + '/?delta=100&k=100&only=1').read().decode()
                self.assertIn('Детектирование аномалий температуры', html)
                self.assertEqual(html.count('<tr class="known">'), 7)
                res = urlopen(origin + '/results.csv?delta=1.5&k=3&only=1').read().decode('utf-8-sig')
                self.assertEqual(len(list(csv.DictReader(io.StringIO(res), delimiter=';'))), 10)
                for path in ('/?k=nan', '/?k=', '/results.csv?delta=', '/?k=101'):
                    with self.assertRaises(HTTPError) as err:
                        urlopen(origin + path)
                    err.exception.close()
                    self.assertEqual(err.exception.code, 400)
            finally:
                server.shutdown()
                result.result(4)


if __name__ == '__main__':
    unittest.main()
