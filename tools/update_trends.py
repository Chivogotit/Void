#!/usr/bin/env python3
"""Merges a new scan into Void's public trends file.

  python3 tools/update_trends.py --scan scan.json [--void db.txt] [--out outdir]

scan.json: {"shop":[trend,...],"depop":[...], ...}. Any of shop, depop, youtube, tiktok, roblox, steam, digi, free, ai, fb, trade. Leave out the ones not scanned.
db.txt:    optional, Void's saved scans, one JSON object per line (id, data, version)
outdir:    optional, gets one JSON document per section to write back into Void
New trends join the pot. A trend that stops turning up cools by 2 heat a day and drops out after 10 days.
Each section also keeps "hist", the past readings behind Void's time machine: [name, [[minute, heat, stage, figure, label], ...], minute it left].
"""
import argparse, json, re, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANES, STAGES = ('shop', 'depop', 'youtube', 'tiktok', 'roblox', 'steam', 'digi', 'free', 'ai', 'fb', 'trade'), ('Early', 'Rising', 'Steady', 'Peaking', 'Fading')
KEEP, DAY, NOW = 80, 864e5, int(time.time() * 1000)

slug = lambda s: re.sub(r'^-|-$', '', re.sub(r'[^a-z0-9]+', '-', str(s).lower()))[:80] or 'x'
cut = lambda v, n: ' '.join(str(v if v is not None else '').split())[:n]
STOP = {'and', 'the', 'a', 'for', 'of', 'in', 'to', 'at', 'with'}
words = lambda s: {re.sub(r'(ing|able|ies|es|s)$', '', w) if len(w) > 3 else w for w in slug(s).split('-') if w not in STOP}


def num(v, d, lo, hi):
    try: return max(lo, min(hi, round(float(v))))
    except (TypeError, ValueError): return d


def edits(a, b):
    p = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        c = [i]
        for j, y in enumerate(b, 1): c.append(min(p[j] + 1, c[-1] + 1, p[j - 1] + (x != y)))
        p = c
    return p[-1]


def same(a, b):
    x, y = slug(a['name']), slug(b['name'])
    if x == y: return True
    if re.findall(r'\d+', x) == re.findall(r'\d+', y) and abs(len(x) - len(y)) <= 2 and min(len(x), len(y)) > 9 and edits(x, y) <= 2: return True
    if a['metric'] == b['metric'] and a['label'] == b['label'] and a['src']['u'] == b['src']['u']: return True
    p, q = words(a['name']), words(b['name']); k = len(p & q)
    return len(p) > 1 and len(q) > 1 and k / (len(p) + len(q) - k) >= .66


def clean(x, lane, t):
    """Keeps only known fields, so nothing unexpected can reach people's apps. None means it can't be used."""
    try:
        src = x.get('src') or {}
        if not (x.get('name') and x.get('metric') and re.match(r'https://[^\s]+$', str(src.get('u', '')))): return None
        f = x['f'] if isinstance(x.get('f'), list) and len(x['f']) == 4 else [x.get('cost'), x.get('hours'), 1 if x.get('face') else 0, x.get('crowd')]
        return {'name': cut(x['name'], 48), 'lane': lane, 'heat': num(x.get('heat'), 60, 20, 99), 'stage': x['stage'] if x.get('stage') in STAGES else 'Rising', 'metric': cut(x['metric'], 18), 'label': cut(x.get('label'), 110), 'what': cut(x.get('what'), 340),
                'plays': {k: cut(v, 260) for k, v in (x.get('plays') or {}).items() if k in LANES and v}, 'first': cut(x.get('first'), 240), 'watch': cut(x.get('watch'), 240),
                'f': [num(f[0], 50, 0, 99999), num(f[1], 6, 1, 80), 1 if f[2] else 0, num(f[3], 3, 1, 5)], 'src': {'t': cut(src.get('t'), 90), 'u': cut(src['u'], 600)}, 't': int(x.get('t') or t), **({'c': int(x['c'])} if isinstance(x.get('c'), (int, float)) else {})}
    except (AttributeError, TypeError): return None


cool = lambda x: max(1, round(x['heat'] - max(0, (NOW - x['t']) / DAY - 1) * 2))


def pour(*batches):
    out = []
    for x in sorted((x for b in batches for x in b), key=lambda x: -x['t']):
        if NOW - x['t'] < 10 * DAY and not any(same(x, y) for y in out): out.append(x)
    return sorted(out, key=lambda x: -cool(x))[:KEEP]


def track(hist, before, after, now):
    """Adds this run's readings to the history. A renamed trend keeps its past, and one that left the pot gets the minute it left."""
    m = now // 60000; H = {slug(r[0]): [r[0], [list(q) for q in r[1]], *r[2:3]] for r in hist or []}; here = {slug(x['name']) for x in after}
    for x in after:
        k = slug(x['name'])
        if k not in H:
            o = next((slug(y['name']) for y in before if slug(y['name']) in H and slug(y['name']) not in here and same(x, y)), None)
            H[k] = [x['name'], H.pop(o)[1] if o else []]
        q = [min(m, int(x['t']) // 60000), x['heat'], STAGES.index(x['stage']), x['metric'], x['label']]; r = H[k][1]
        if not r or (q[0] > r[-1][0] and (q[1:] != r[-1][1:] or q[0] - r[-1][0] >= 60)): r.append(q)
        elif q[1:] != r[-1][1:]: r[-1] = [r[-1][0], *q[1:]]
        H[k] = [x['name'], r[-40:]]
    for k, r in H.items():
        if k not in here and len(r) < 3: r.append(m)
    old = [r for r in H.values() if not (len(r) > 2 and m - r[2] > 30 * 1440)]
    return sorted(old, key=lambda r: -r[1][-1][0])[:400]


def main():
    a = argparse.ArgumentParser(); a.add_argument('--scan'); a.add_argument('--void'); a.add_argument('--out'); a = a.parse_args()
    old = json.loads((ROOT / 'trends.json').read_text()); scan = json.loads(Path(a.scan).read_text()) if a.scan else {}; db, radar = {}, {}
    if a.void:
        for line in open(a.void, encoding='utf-8'):
            i = line.find('{"')
            try: d = json.loads(line[i:]) if i >= 0 else {}
            except ValueError: continue
            if d.get('id') and 'data' in d: db[d['id']] = d['data']
    for lane in LANES:
        was = old['radar'].get(lane, {}); mine = db.get(lane, {}); raw = scan.get(lane) or []
        tidy = lambda xs, t: [y for y in (clean(x, lane, t) for x in xs or []) if y]
        fresh = [{**x, 't': NOW, 'c': NOW} for x in tidy(raw, NOW)]
        before = pour(tidy(was.get('signals'), was.get('at') or NOW), tidy(mine.get('signals'), mine.get('at') or NOW)); after = pour(fresh, before)
        new = [x['name'] for x in after if x['t'] == NOW and not any(same(x, y) for y in before)]
        radar[lane] = {'at': NOW if fresh else max(was.get('at') or 0, mine.get('at') or 0), 'signals': after, 'prev': {slug(x['name']): cool(x) for x in before} if fresh else (mine.get('prev') or was.get('prev') or {})}
        radar[lane]['hist'] = track(was.get('hist') or mine.get('hist'), before, after, NOW)
        print(f"{lane}: {len(raw)} scanned, {len(raw) - len(fresh)} unusable, {len(new)} new, {len(after)} in the pot. New: {', '.join(new) or 'none'}")
    for k, v in {**old['radar'], **db}.items():
        if k.startswith('win-') and isinstance(v, dict): radar[k] = {'at': v.get('at'), 'list': v.get('list', [])}
    if any(len(radar[l]['signals']) < 5 and (scan.get(l) or len(old['radar'].get(l, {}).get('signals', [])) > 9) for l in LANES): sys.exit('A section came out nearly empty. Nothing was written.')
    rel = json.loads((ROOT / 'release.json').read_text())
    (ROOT / 'trends.json').write_text(json.dumps({'v': 1, 'made': NOW, **rel, 'radar': radar}, ensure_ascii=False, separators=(',', ':')))
    if a.out:
        out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
        for lane in LANES: (out / f'{lane}.json').write_text(json.dumps(radar[lane], ensure_ascii=False, separators=(',', ':')))
    print('Total in the pot:', sum(len(radar[l]['signals']) for l in LANES))


if __name__ == '__main__': main()
