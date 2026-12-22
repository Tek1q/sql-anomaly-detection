"""Локальный HTTP-интерфейс для анализа показаний температуры в SQLite."""
import argparse
import csv
import html
import io
import json
import math
import sqlite3
import webbrowser
from contextlib import closing, contextmanager
from functools import partial
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Timer
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
PORT = 8765
DEFAULT = (1.5, 3.0)
METHODS = {'flag_lag': 'LAG', 'flag_z': 'Скользящий z'}
EVENTS = (24, 48, 72, 97, 98, 99, 100)


@contextmanager
def open_detector():
    with closing(sqlite3.connect(':memory:')) as db:
        db.row_factory = sqlite3.Row
        db.create_function('sqrt', 1, math.sqrt, deterministic=True)
        db.executescript((ROOT / 'sql' / 'setup.sql').read_text(encoding='utf-8'))
        db.execute('PRAGMA query_only=ON')
        query = (ROOT / 'sql' / 'detect.sql').read_text(encoding='utf-8')

        def run(delta=DEFAULT[0], k=DEFAULT[1]):
            return [dict(row) for row in db.execute(query, {'delta': delta, 'k': k})]

        yield run


def detect(delta=DEFAULT[0], k=DEFAULT[1]):
    with open_detector() as run:
        return run(delta, k)


def report(rows):
    # Строки без оценки хотя бы одного метода исключаются из обеих выборок.
    out = {m: dict(n=0, tp=0, fp=0, fn=0, tn=0, alerts=[], false=[], missed=[])
           for m in METHODS}
    for r in rows:
        if any(r[m] is None for m in METHODS):
            continue
        marked = r['is_anomaly']
        for m, result in out.items():
            result['n'] += 1
            if r[m]:
                result['alerts'].append(r['i'])
                if marked:
                    result['tp'] += 1
                else:
                    result['fp'] += 1
                    result['false'].append(r['i'])
            elif marked:
                result['fn'] += 1
                result['missed'].append(r['i'])
            else:
                result['tn'] += 1
    for result in out.values():
        tp, fp, fn = result['tp'], result['fp'], result['fn']
        result.update(
            precision=tp / (tp + fp) if tp + fp else None,
            recall=tp / (tp + fn) if tp + fn else None,
            f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
        )
    return out


def chart(rows):
    low, high = 16.5, 24.5
    def point(r):
        return 55 + (r['i']-1)*715/119, 18+(high-r['value'])*180/(high-low)
    paths = []
    for value in (17, 18, 19, 20, 21, 22, 23, 24):
        y = 18+(high-value)*180/(high-low)
        paths.append(f'<path d="M55 {y}H770" stroke="#dce5ef"/><text x="28" y="{y+4}">{value}</text>')
    line = ' '.join(f'{x:.2f},{y:.2f}' for x, y in map(point, rows))
    paths.append(f'<polyline points="{line}" fill="none" stroke="#2968b2" stroke-width="2"/>')
    for r in rows:
        x, y = point(r)
        if r['is_anomaly']:
            paths.append(f'<circle cx="{x}" cy="{y}" r="5" fill="#d64c32"><title>Контрольная точка №{r["i"]}</title></circle>')
        if r['flag_lag']:
            paths.append(f'<rect x="{x-7}" y="{y-7}" width="14" height="14" fill="none" stroke="#178260"><title>LAG №{r["i"]}</title></rect>')
        if r['flag_z']:
            paths.append(f'<circle cx="{x}" cy="{y}" r="10" fill="none" stroke="#7b48a3"><title>z №{r["i"]}</title></circle>')
    for i in (1, 24, 48, 72, 96, 120):
        x = 55+(i-1)*715/119
        paths.append(f'<text x="{x}" y="218" text-anchor="middle">{i}</text>')
    return '<svg viewBox="0 0 800 238" role="img" aria-label="График температуры и срабатываний">' + ''.join(paths) + '</svg>'


def page(rows, delta, k, only):
    def fmt(x):
        return '—' if x is None else f'{x:.3f}'
    summary = report(rows)
    metrics = ''.join(f'<tr><th>{METHODS[key]}</th>' + ''.join(f'<td>{x}</td>' for x in
        [m['tp'], m['fp'], m['fn'], m['tn'], fmt(m['precision']), fmt(m['recall']), fmt(m['f1'])]) + '</tr>'
        for key, m in summary.items())
    selected = (r for r in rows if not only or r['flag_lag'] or r['flag_z'] or r['is_anomaly'])
    table = []
    for r in selected:
        sig = lambda x: '—' if x is None else ('да' if x else 'нет')
        vals = [r['i'], r['ts'][11:16], f"{r['value']:.2f}", fmt(r['prev']), fmt(r['mu']),
                fmt(math.sqrt(r['variance']) if r['variance'] is not None else None), r['n'],
                sig(r['is_anomaly']), sig(r['flag_lag']), sig(r['flag_z'])]
        table.append('<tr'+ (' class="known"' if r['is_anomaly'] else '') +'>'+''.join(f'<td>{v}</td>' for v in vals)+'</tr>')
    dest = f'/results.csv?delta={delta}&k={k}'
    if only:
        dest += '&only=1'
    return f"""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Аномалии температуры</title><style>
*{{box-sizing:border-box}}body{{margin:36px auto;padding:0 20px;max-width:1060px;
font:16px/1.5 system-ui,sans-serif;color:#14283d;background:#f4f7fb}}h1{{line-height:1.15}}
h2{{margin:0 0 12px}}section{{padding:22px;background:#fff;border:1px solid #dce5ef;border-radius:12px;margin:18px 0}}
form{{display:flex;flex-wrap:wrap;gap:14px;align-items:end}}label{{display:block}}input[type=number]{{display:block;width:110px;padding:7px}}
button{{background:#174d80;color:white;border:0;border-radius:5px;padding:9px 15px;cursor:pointer}}a{{color:#174d80}}
table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}td,th{{text-align:left;padding:7px;border-bottom:1px solid #e6ecf2}}
.known{{background:#fff2eb}}.scroll{{overflow-x:auto}}svg{{width:100%;font-size:12px;display:block}}
</style><main><p>Учебная демонстрация • SQLite</p><h1>Детектирование аномалий температуры</h1>
<p>120 синтетических измерений от датчика T-01, одно измерение в минуту. Контрольные метки известны только для оценки.</p>
<section><form><label>Порог LAG, °C<input name="delta" type="number" step="any" min="0.01" max="100" value="{delta}" required></label>
<label>Порог |z|<input name="k" type="number" step="any" min="0.01" max="100" value="{k}" required></label>
<label><input name="only" type="checkbox" value="1" {'checked' if only else ''}> Только метки и сигналы</label>
<button>Пересчитать</button><a href="{html.escape(dest)}">Скачать CSV</a></form></section>
<section><h2>График измерений</h2>{chart(rows)}
<p>Синяя линия: температура. Красные точки: контроль. Зелёные квадраты: LAG. Фиолетовые кольца: z.</p></section>
<section class="scroll"><h2>Сравнение методов</h2><table><thead><tr><th>Правило</th><th>TP</th><th>FP</th><th>FN</th><th>TN</th><th>Precision</th><th>Recall</th><th>F1</th></tr></thead><tbody>{metrics}</tbody></table>
<p>Метрики считаются на общей выборке пригодных строк; при выбранных настройках их {summary['flag_z']['n']}. Первые 12 строк не оцениваются.</p></section>
<section class="scroll"><h2>Показания</h2><table><thead><tr><th>№</th><th>Время</th><th>°C</th><th>Пред.</th><th>Сред.</th><th>σ</th><th>n</th><th>Метка</th><th>LAG</th><th>z</th></tr></thead><tbody>{''.join(table)}</tbody></table></section>
</main></html>"""


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, detector=detect, **kwargs):
        self.detector = detector
        super().__init__(*args, **kwargs)

    def reply(self, status, content_type, data, filename=None):
        data = data.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        if filename:
            self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        req = urlsplit(self.path)
        if req.path not in ('/', '/results.csv'):
            return self.reply(404, 'text/plain; charset=utf-8', 'Страница не найдена')
        q = parse_qs(req.query, keep_blank_values=True)
        try:
            delta = float(q.get('delta', [DEFAULT[0]])[0])
            k = float(q.get('k', [DEFAULT[1]])[0])
            if not all(math.isfinite(x) and 0.01 <= x <= 100 for x in (delta, k)):
                raise ValueError
        except ValueError:
            return self.reply(400, 'text/plain; charset=utf-8', 'Пороги должны быть числами от 0.01 до 100')
        only = q.get('only') == ['1']
        rows = self.detector(delta, k)
        if req.path == '/':
            return self.reply(200, 'text/html; charset=utf-8', page(rows, delta, k, only))
        f = io.StringIO(newline='')
        w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter=';')
        w.writeheader()
        w.writerows(r for r in rows if not only or r['flag_lag'] or r['flag_z'] or r['is_anomaly'])
        return self.reply(200, 'text/csv; charset=utf-8', '\ufeff'+f.getvalue(), 'results.csv')


def main():
    parser = argparse.ArgumentParser(description='Детектирование аномалий в SQLite')
    parser.add_argument('--metrics', action='store_true', help='показать результаты в терминале без браузера')
    parser.add_argument('--no-browser', action='store_true', help='не открывать браузер автоматически')
    parser.add_argument('--port', type=int, default=PORT)
    parser.add_argument('--container', action='store_true', help='режим сети контейнера')
    args = parser.parse_args()
    if args.metrics:
        print(json.dumps(report(detect()), ensure_ascii=True, indent=2))
        return
    with open_detector() as run, HTTPServer(
        ('0.0.0.0' if args.container else '127.0.0.1', args.port), partial(Handler, detector=run)
    ) as server:
        url = f'http://127.0.0.1:{server.server_port}'
        print(f'{url} — Ctrl+C для выхода', flush=True)
        if not args.no_browser and not args.container:
            t = Timer(0.4, webbrowser.open, (url,))
            t.daemon = True
            t.start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
