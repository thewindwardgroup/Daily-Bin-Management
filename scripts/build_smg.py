"""Build smg/index.html from an SMG "ComparisonReport" export (.csv or .xlsx).

Usage: python3 -I scripts/build_smg.py REPORT smg/index.html [--updated "Thu 12/31"]
Exits with an error, writing nothing, if the report is not complete and consistent.
"""
import argparse, csv, datetime, html, pathlib, re, sys

STORES = {'74318': 'Pontotoc', '74394': 'Philadelphia', '74538': 'West Point', '75041': 'Tupelo'}
COLS = [('Overall Satisfaction', None), ('Temperature of Food', 'Temperature'),
        ('Accuracy of Order', 'Accuracy'), ('Speed of Service', 'Speed')]

def read(path):
    if open(path, 'rb').read(2) == b'PK':
        import openpyxl
        ws = openpyxl.load_workbook(path, data_only=True).active
        return [['' if c is None else c for c in r] for r in ws.iter_rows(values_only=True)]
    return list(csv.reader(open(path, encoding='utf-8-sig', newline='')))

def num(v, pct=False):
    """A percentage as a whole number, or a count. '**' and blanks are None."""
    if isinstance(v, (int, float)):
        return round(v * 100) if pct and 0 <= v <= 1 else round(v)
    s = str(v).strip().replace(',', '')
    if s in ('', '**', '-', 'N/A'):
        return None
    m = re.fullmatch(r'(\d+(?:\.\d+)?)\s*%?', s)
    if not m:
        sys.exit(f'Unreadable value in report: {v!r}')
    return round(float(m[1]))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('report'); ap.add_argument('out'); ap.add_argument('--updated', default='')
    a = ap.parse_args()
    rows = read(a.report)
    h = next((i for i, r in enumerate(rows) if r and str(r[0]).strip() == 'Store'), None)
    if h is None:
        sys.exit('No "Store" header row: not an SMG comparison report.')
    found = re.findall(r'\d{1,2}/\d{1,2}/\d{4}', ' '.join(str(c) for r in rows[:h] for c in r))
    if not found:
        sys.exit('No report dates found above the header row.')
    d0, d1 = [datetime.datetime.strptime(x, '%m/%d/%Y') for x in (found[0], found[min(1, len(found) - 1)])]
    head = [str(c).strip() for c in rows[h]]
    missing = [c for c, _ in COLS if c not in head]
    if missing:
        sys.exit(f'Missing columns: {missing}')
    ix = [head.index(c) for c, _ in COLS]

    total, stores = None, {}
    for r in rows[h + 1:]:
        name = str(r[0]).strip() if r else ''
        rec = lambda: dict(n=num(r[1]) or 0, v=[num(r[i], True) for i in ix], c=[num(r[i + 1]) for i in ix])
        if name == 'Combined':
            total = rec()
        elif name[:5] in STORES:
            stores[STORES[name[:5]]] = rec()
    if total is None:
        sys.exit('No "Combined" row.')
    if total['v'][0] is None:
        sys.exit('NO RESPONSES: the report has no survey scores yet.')
    if sum(s['n'] for s in stores.values()) != total['n']:
        sys.exit('Store survey counts do not add up to Combined.')
    for i, (c, _) in enumerate(COLS):   # store scores must average to Combined, within rounding
        p = [(s['v'][i], s['c'][i]) for s in stores.values() if s['v'][i] is not None and s['c'][i]]
        if p and total['v'][i] is not None and abs(sum(v * n for v, n in p) / sum(n for _, n in p) - total['v'][i]) > 1.01:
            sys.exit(f'Store scores for "{c}" do not average to Combined.')
    for s in STORES.values():           # a store with no surveys can be left out of the export
        stores.setdefault(s, dict(n=0, v=[None] * 4, c=[None] * 4))

    score = lambda s: -1 if s['v'][0] is None else s['v'][0]
    best = [max((s['v'][i] for s in stores.values() if s['v'][i] is not None), default=None) for i in range(4)]
    plural = lambda n: f'{n} survey' + ('' if n == 1 else 's')
    pct = lambda v: '–' if v is None else f'{v}%'
    cards = ''
    for name, s in sorted(stores.items(), key=lambda x: (-score(x[1]), x[0])):
        if s['v'][0] is None:
            rank, cls = '–', ''
        else:
            k = 1 + sum(score(o) > score(s) for o in stores.values())
            rank = ('T' if sum(score(o) == score(s) for o in stores.values()) > 1 else '#') + str(k)
            cls = 'first' if k == 1 else ''
        m = ''
        for i in (1, 2, 3):
            v, ref = s['v'][i], total['v'][i]
            tag = '<em>Best</em>' if v is not None and v == best[i] else ''
            fill = '' if v is None else f'<i class="{"lo" if ref is not None and v < ref else ""}" style="width:{v}%"></i>'
            line = '' if ref is None else f'<u style="left:{ref}%"></u>'
            m += f'<div class="m"><div class="ml"><span>{COLS[i][1]}</span>{tag}<b>{pct(v)}</b></div><div class="t">{fill}{line}</div></div>'
        cards += (f'<article class="{cls}"><div class="h"><span class="r">{rank}</span><h2>{name}</h2></div>'
                  f'<div class="big">{pct(s["v"][0])}</div><div class="n">overall satisfaction<br>{plural(s["n"]) if s["n"] else "No surveys yet"}</div>{m}</article>')

    if d0 == d1:
        dates = f'{d0:%B} {d0.day}, {d0.year}'
    elif d0.year != d1.year:
        dates = f'{d0:%b} {d0.day}, {d0.year} to {d1:%b} {d1.day}, {d1.year}'
    else:
        dates = f'{d0:%B} {d0.day} to ' + (f'{d1.day}' if d0.month == d1.month else f'{d1:%B} {d1.day}') + f', {d1.year}'
    page = (pathlib.Path(__file__).parent / 'smg_template.html').read_text(encoding='utf-8')
    for k, v in {'DATES': dates, 'ALL': f'All stores {pct(total["v"][0])} on {plural(total["n"])}', 'CARDS': cards,
                 'REFS': f'All stores: temperature {pct(total["v"][1])}, accuracy {pct(total["v"][2])}, speed {pct(total["v"][3])}',
                 'UPDATED': html.escape(f'Updated {a.updated}' if a.updated else '')}.items():
        page = page.replace(f'@@{k}@@', v)
    out = pathlib.Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding='utf-8')
    print(f'Built {out}: {d0:%Y-%m-%d} to {d1:%Y-%m-%d}, {plural(total["n"])}')
    for n, s in stores.items():
        print(' ', n, s['n'], s['v'])

main()
