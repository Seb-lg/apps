#!/usr/bin/env python3
"""Construit zones-hiver.json : zones où pneus hiver ou chaînes sont obligatoires du 1er novembre au 31 mars.

Usage : pip install openpyxl shapely && python3 zones-hiver.py

Communes : tableur national de la Sécurité routière (octobre 2022), corrigé par les arrêtés plus récents de MISES_A_JOUR.
Contours : georef-france-commune-millesime (IGN, INSEE), via public.opendatasoft.com, dans les limites de 2022 comme la liste.
Les communes concernées « en partie » sont laissées de côté : l'obligation y vise des routes de montagne précises, pas la vallée.
"""
import io, json, re, unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import openpyxl
from shapely.geometry import shape
from shapely.ops import unary_union

LIST = 'https://www.securite-routiere.gouv.fr/sites/default/files/2022-10/221022_liste_communes_equipements_hivernaux.xlsx'
TOWNS = 'https://public.opendatasoft.com/api/explore/v2.1/catalog/datasets/georef-france-commune-millesime/records?'
TOLERANCE = 0.0012  # degrés, soit une centaine de mètres
# Arrêté 38-2026-01-12-00005 : https://www.securite-routiere.gouv.fr/sites/default/files/2026-03/2026_ap_pneuhiver_038.pdf
MISES_A_JOUR = {'38': """Les Adrets, Allemond, Allevard, Ambel, Auris, Avignonet, Beaufin, Besse, Bilieu, Le Bourg-d'Oisans, Chamrousse, Chantepérier, La Chapelle-du-Bard,
Charavines, Château-Bernard, Châtelus, Chichilianne, Chirens, Cholonge, Choranche, Clavans-en-Haut-Oisans, Clelles, Saint-Martin-de-la-Cluze, Cognet, La Combe-de-Lancey, Cornillon-en-Trièves,
Corps, Corrençon-en-Vercors, Les Côtes-de-Corps, Engins, Entraigues, Entre-deux-Guiers, Le Haut-Bréda, Le Freney-d'Oisans, La Garde, Gresse-en-Vercors, Huez, Hurtières, Laffrey, Lalley,
Lans-en-Vercors, Laval-en-Belledonne, Lavaldens, Lavars, Livet-et-Gavet, Malleval-en-Vercors, Marcieu, Massieu, Mayres-Savel, Autrans-Méaudre en Vercors, Mens, Merlas, Miribel-Lanchâtre,
Miribel-les-Échelles, Mizoën, Monestier-d'Ambel, Monestier-de-Clermont, Le Monestier-du-Percy, Montaud, Les Deux Alpes, Monteynard, Montferrat, Mont-Saint-Martin, La Morte, La Motte-d'Aveillans,
La Motte-Saint-Martin, Le Moutaret, La Mure, Nantes-en-Ratier, Notre-Dame-de-Commiers, Notre-Dame-de-Mésage, Notre-Dame-de-Vaulx, Oris-en-Rattier, Ornon, Oulles, Oz, Pellafol, Percy,
Pierre-Châtel, Ponsonnas, Prébois, Presles, Proveysieux, Prunières, Quaix-en-Chartreuse, Quet-en-Beaumont, Rencurel, Revel, Roissard, Sainte-Agnès, Saint-Andéol, Saint-Arey, Saint-Aupre,
Saint-Barthélemy-de-Séchilienne, Saint-Baudille-et-Pipet, Saint-Bueil, Saint-Christophe-en-Oisans, Saint-Christophe-sur-Guiers, Saint-Étienne-de-Crossey, Saint-Geoire-en-Valdaine, Saint-Guillaume,
Plateau-des-Petites-Roches, Saint-Honoré, Saint-Jean-de-Vaulx, Saint-Jean-d'Hérans, Saint-Jean-le-Vieux, Saint-Joseph-de-Rivière, La Sure en Chartreuse, Saint-Laurent-du-Pont, Saint-Laurent-en-Beaumont,
Sainte-Luce, Sainte-Marie-du-Mont, Saint-Martin-de-Clelles, Saint-Maurice-en-Trièves, Saint-Michel-en-Beaumont, Saint-Michel-les-Portes, Saint-Mury-Monteymond, Saint-Nicolas-de-Macherin,
Saint-Nizier-du-Moucherotte, Saint-Paul-lès-Monestier, Crêts en Belledonne, Saint-Pierre-de-Chartreuse, Saint-Pierre-de-Méaroz, Saint-Pierre-de-Mésage, Saint-Pierre-d'Entremont, Châtel-en-Trièves,
Saint-Sulpice-des-Rivoires, Saint-Théoffrey, La Salette-Fallavaux, La Salle-en-Beaumont, Le Sappey-en-Chartreuse, Sarcenas, Séchilienne, Siévoz, Sinard, Sousville, Susville, Theys, Treffort, Tréminis,
Valbonnais, La Valette, Valjouffrey, Vaujany, Velanne, Villard-de-Lans, Villard-Notre-Dame, Villard-Reculas, Villard-Reymond, Villard-Saint-Christophe, Voissant"""}


def get(url):
    with urlopen(Request(url, headers={'User-Agent': 'trajet'}), timeout=90) as r:
        return r.read()


def plain(text):
    text = unicodedata.normalize('NFD', text.replace('œ', 'oe').replace('Œ', 'OE').lower())
    return re.sub(r'[^a-z0-9]+', ' ', ''.join(c for c in text if not unicodedata.combining(c))).strip()


def department(dep):
    """Communes d'un département : code -> (nom, contour)."""
    out, offset = {}, 0
    while True:
        page = json.loads(get(TOWNS + urlencode({'where': f'dep_code="{dep}" and year=date\'2022\'', 'select': 'com_code,com_name,geo_shape', 'limit': 100, 'offset': offset, 'order_by': 'com_code'})))['results']
        for r in page:
            out[r['com_code'][0]] = (r['com_name'][0], shape(r['geo_shape']['geometry']).buffer(0))
        if len(page) < 100:
            return out
        offset += 100


def main():
    listed = defaultdict(dict)  # département -> code -> nom, communes entières seulement
    for row in openpyxl.load_workbook(io.BytesIO(get(LIST)), read_only=True)['liste communes'].iter_rows(min_row=2, max_col=4, values_only=True):
        if row[1] and row[2] == 1:
            code = str(row[1]).strip().zfill(5)
            listed[code[:2]][code] = str(row[0]).strip()
    zones = []
    with ThreadPoolExecutor(4) as pool:
        towns = dict(zip(sorted(listed), pool.map(department, sorted(listed))))
    for dep, here in towns.items():
        names = {plain(n): c for c, (n, _) in here.items()}
        if dep in MISES_A_JOUR:
            wanted = {n.strip(): names.get(plain(n)) for n in MISES_A_JOUR[dep].replace('\n', ' ').split(',')}
        else:
            wanted = {f'{n} ({c})': c if c in here else names.get(plain(n)) for c, n in listed[dep].items()}
        lost = [n for n, c in wanted.items() if not c]
        area = unary_union([here[c][1] for c in {c for c in wanted.values() if c}]).buffer(0.0003).buffer(-0.0003).simplify(TOLERANCE)
        rings = [[round(v, 4) for xy in ring.coords[:-1] for v in xy[:2]] for p in getattr(area, 'geoms', [area]) for ring in (p.exterior, *p.interiors) if len(ring.coords) > 3]
        zones.append({'dep': dep, 'box': [round(v, 4) for v in area.bounds], 'rings': rings})
        print(dep, len(wanted) - len(lost), 'communes sur', len(here), '; introuvables :', ', '.join(lost) or 'aucune')
    out = Path(__file__).with_name('zones-hiver.json')
    out.write_text(json.dumps({'source': 'Sécurité routière (octobre 2022), Isère : arrêté du 7 janvier 2026', 'zones': zones}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(out.name, round(out.stat().st_size / 1024), 'Ko')


if __name__ == '__main__':
    main()
