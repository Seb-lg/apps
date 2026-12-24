#!/usr/bin/env python3
"""Construit lieux.json (curiosités) et restos.json (restaurants) à partir des données ouvertes Overture Maps.

Usage : pip install pyarrow && python3 lieux.py 2026-12-16.0 [lieux|restos]
Versions disponibles : https://docs.overturemaps.org/release-calendar/
"""
import json, os, re, sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlparse

import pyarrow.compute as pc
import pyarrow.dataset as ds
from pyarrow.fs import S3FileSystem

RELEASE = sys.argv[1] if len(sys.argv) > 1 else '2026-12-16.0'
BOX = (-5.3, 41.3, 9.7, 51.2)

# type Overture -> (curiosité, libellé)
PLACES = {
    'winery': ('vin', 'Domaine viticole'),
    'cheese_shop': ('gout', 'Fromagerie'), 'distillery': ('gout', 'Distillerie'), 'honey_farm_shop': ('gout', 'Miellerie'),
    'farmers_market': ('gout', 'Marché de producteurs'), 'farm': ('gout', 'Vente à la ferme'), 'chocolatier': ('gout', 'Chocolatier'),
    'castle': ('chateau', 'Château'), 'palace': ('chateau', 'Palais'), 'fort': ('chateau', 'Fort'),
    'museum': ('musee', 'Musée'), 'history_museum': ('musee', 'Musée d’histoire'), 'art_museum': ('musee', 'Musée d’art'), 'science_museum': ('musee', 'Musée des sciences'),
    'cave': ('nature', 'Grotte'), 'waterfall': ('nature', 'Cascade'), 'scenic_viewpoint': ('vue', 'Point de vue'), 'lookout': ('vue', 'Point de vue'),
    'historic_site': ('patrimoine', 'Site historique'), 'monument': ('patrimoine', 'Monument'),
}
BASE = {'viewpoint': ('vue', 'Point de vue'), 'waterfall': ('nature', 'Cascade'), 'cave_entrance': ('nature', 'Grotte'), 'arch': ('nature', 'Arche naturelle')}
# Restaurants proposés pour un repas en route : ni pizzerias, ni restauration rapide
RESTOS = {
    'french_restaurant': 'Cuisine française', 'restaurant': 'Restaurant', 'brasserie': 'Brasserie', 'bistro': 'Bistrot', 'pancake_house': 'Crêperie',
    'seafood_restaurant': 'Poissons et fruits de mer', 'haute_cuisine_restaurant': 'Gastronomique', 'basque_restaurant': 'Cuisine basque', 'steakhouse': 'Grill',
}
FASTFOOD = re.compile(r"mcdo|burger|kebab|pizza|quick|kfc|subway|o'?tacos|flunch|buffalo|hippopotamus|sushi|wok|tacos|snack", re.I)
PER_CELL = 8  # restaurants gardés par case d'environ 4 x 5 km, les plus fiables d'abord
# « farm » mélange exploitations et vente directe : on ne garde que les noms parlants
FARM = re.compile(r'\b(ferme|fromage|ch[eè]vre|foie gras|miel|cueillette|producteur|cidre|safran|truffe|escargot|noix|olive)', re.I)
CHAINS = re.compile(r'^(jeff de bruges|leonidas|l[eé]onidas|de neuville|r[eé]auté|la mie c[aâ]line)', re.I)

def s3():
    proxy = urlparse(os.environ.get('HTTPS_PROXY', ''))
    opts = {'proxy_options': {'scheme': proxy.scheme, 'host': proxy.hostname, 'port': proxy.port}} if proxy.hostname else {}
    if os.environ.get('SSL_CERT_FILE'):
        opts['tls_ca_file_path'] = os.environ['SSL_CERT_FILE']
    return S3FileSystem(anonymous=True, region='us-west-2', **opts)

def read(theme, kind, columns, extra):
    d = ds.dataset(f'overturemaps-us-west-2/release/{RELEASE}/theme={theme}/type={kind}/', filesystem=s3(), format='parquet')
    x, y = pc.field('bbox', 'xmin'), pc.field('bbox', 'ymin')
    return d.to_table(columns=columns + ['bbox'], filter=(x > BOX[0]) & (x < BOX[2]) & (y > BOX[1]) & (y < BOX[3]) & extra)

def mid(b):
    return round((b['xmin'] + b['xmax']) / 2, 4), round((b['ymin'] + b['ymax']) / 2, 4)

cell = lambda lon, lat: (int(lon * 20), int(lat * 20))
def website(r):
    return next((w for w in r['websites'] or [] if re.match(r'https?://', w) and 'facebook.' not in w and len(w) < 90), None)

def write(name, rows):
    """rows : (curiosité, libellé, nom, lon, lat, score, url)"""
    types = sorted({(r[0], r[1]) for r in rows})
    data = {'source': f'Overture Maps {RELEASE}, dont OpenStreetMap (ODbL)', 'types': types,
            'lieux': [[types.index((r[0], r[1])), *r[2:6], *([r[6]] if r[6] else [])] for r in sorted(rows, key=lambda r: (r[4], r[3]))]}
    dest = Path(__file__).with_name(name)
    dest.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(name, len(rows), 'lieux,', dest.stat().st_size // 1024, 'Ko', Counter(r[1] for r in rows))

def restos():
    cells = defaultdict(list)
    for r in read('places', 'place', ['names', 'taxonomy', 'confidence', 'websites', 'addresses', 'operating_status'], (pc.field('basic_category') == 'restaurant') & (pc.field('confidence') >= 0.9)).to_pylist():
        kind, name, web = r['taxonomy']['primary'], (r['names'] or {}).get('primary'), website(r)
        if kind not in RESTOS or not name or len(name) > 60 or not web or FASTFOOD.search(name) or (r['addresses'] or [{}])[0].get('country') != 'FR' or r['operating_status'] == 'permanently_closed':
            continue
        lon, lat = mid(r['bbox'])
        # un type précis vaut mieux que « restaurant » tout court
        cells[cell(lon, lat)].append(('resto', RESTOS[kind], name, lon, lat, round(r['confidence'] + (0 if kind == 'restaurant' else 0.3), 2), web))
    write('restos.json', [r for c in cells.values() for r in sorted(c, key=lambda r: -r[5])[:PER_CELL]])

def lieux():
    rows, land = [], defaultdict(Counter)
    prim = pc.field('taxonomy', 'primary')
    for r in read('places', 'place', ['names', 'taxonomy', 'confidence', 'websites', 'addresses', 'operating_status'], prim.isin([*PLACES, 'restaurant', 'french_restaurant', 'bakery', 'hotel'])).to_pylist():
        lon, lat = mid(r['bbox'])
        country = (r['addresses'] or [{}])[0].get('country')
        land[cell(lon, lat)][country] += 1
        kind, name = r['taxonomy']['primary'], (r['names'] or {}).get('primary')
        if kind not in PLACES or country != 'FR' or not name or r['operating_status'] == 'permanently_closed':
            continue
        web = website(r)
        conf = r['confidence'] or 0
        if conf < 0.75 or (kind == 'farm' and not FARM.search(name)) or (kind in ('winery', 'farm', 'chocolatier', 'cheese_shop', 'historic_site', 'monument', 'cave') and (not web or conf < 0.9)):
            continue
        if CHAINS.search(name):
            continue
        if name.lower() == (r['addresses'][0].get('locality') or '').lower():  # la commune elle-même, pas un lieu
            continue
        rows.append((*PLACES[kind], name, lon, lat, round(conf + (0.5 if web else 0), 2), web))

    for theme_type in ('infrastructure', 'land', 'water'):
        for r in read('base', theme_type, ['names', 'class', 'wikidata'], pc.field('class').isin(list(BASE))).to_pylist():
            name = (r['names'] or {}).get('primary')
            if r['class'] == 'cave_entrance' and not r['wikidata']:  # surtout des gouffres de spéléo
                continue
            lon, lat = mid(r['bbox'])
            cx, cy = cell(lon, lat)
            near = sum((land[cx + i, cy + j] for i in (-1, 0, 1) for j in (-1, 0, 1)), Counter())
            if name and near and near.most_common(1)[0][0] == 'FR':
                rows.append((*BASE[r['class']], name, lon, lat, 1.5 if r['wikidata'] else 1, f"https://www.wikidata.org/wiki/{r['wikidata']}" if r['wikidata'] else None))

    seen, out = set(), []
    for r in sorted(rows, key=lambda r: -r[5]):
        key = (r[2].lower(), round(r[3], 2), round(r[4], 2))
        if key not in seen and len(r[2]) <= 80:
            seen.add(key)
            out.append(r)
    write('lieux.json', out)

if __name__ == '__main__':
    only = sys.argv[2] if len(sys.argv) > 2 else None
    if only != 'lieux':
        restos()
    if only != 'restos':
        lieux()
