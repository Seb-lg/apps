#!/usr/bin/env python3
"""Sert l'application et relaie le trafic de Bison Futé, que le navigateur ne peut pas lire directement.

Usage : python3 serveur.py [port]     (8000 par défaut, sans rien à installer)

/infos-route.json résume, en quelques Ko, les événements et les vitesses mesurées du réseau
routier national non concédé (Licence Ouverte 2.0). Le résultat est gardé 3 minutes.
"""
import json, math, re, sys, threading, time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

BASE = 'https://tipi.bison-fute.gouv.fr/bison-fute-ouvert/publicationsDIR/'
EVENTS, SPEEDS, SITES = BASE + 'Evenementiel-DIR/grt/RRN/', BASE + 'QTV-DIR/qtvDir.xml', BASE + 'QTV-DIR/refDir.csv'
KEEP = 180  # secondes

# Type DATEX II -> (famille affichée, libellé). Le premier champ trouvé dans l'événement donne le détail.
LABELS = {
    'roadClosed': ('closed', 'Route fermée'), 'carriagewayClosures': ('closed', 'Chaussée fermée'), 'closedPermanentlyForTheWinter': ('closed', 'Fermée pour l’hiver'),
    'laneClosures': ('works', 'Voie neutralisée'), 'singleAlternateLineTraffic': ('works', 'Circulation alternée'), 'contraflow': ('works', 'Circulation basculée sur l’autre chaussée'),
    'stationaryTraffic': ('jam', 'Trafic à l’arrêt'), 'queuingTraffic': ('jam', 'Bouchon'), 'slowTraffic': ('jam', 'Ralentissement'), 'heavyTraffic': ('jam', 'Trafic dense'),
    'objectOnTheRoad': ('jam', 'Objet sur la chaussée'), 'peopleOnRoadway': ('jam', 'Personnes sur la chaussée'), 'incident': ('jam', 'Incident'), 'obstructionOnTheRoad': ('jam', 'Obstacle sur la chaussée'),
    'rockfalls': ('jam', 'Chute de pierres'), 'subsidence': ('jam', 'Affaissement de la chaussée'), 'flooding': ('jam', 'Route inondée'), 'avalanches': ('jam', 'Avalanche'),
    'snowOnTheRoad': ('snow', 'Neige sur la chaussée'), 'freshSnow': ('snow', 'Neige fraîche sur la chaussée'), 'deepSnow': ('snow', 'Neige épaisse sur la chaussée'), 'packedSnow': ('snow', 'Neige tassée sur la chaussée'),
    'ice': ('snow', 'Verglas'), 'blackIce': ('snow', 'Verglas'), 'slushOnRoad': ('snow', 'Neige fondue sur la chaussée'), 'icyPatches': ('snow', 'Plaques de verglas'),
    'fog': ('fog', 'Brouillard'), 'denseFog': ('fog', 'Brouillard épais'), 'patchyFog': ('fog', 'Bancs de brouillard'), 'freezingFog': ('fog', 'Brouillard givrant'),
}
KINDS = {
    'Accident': ('jam', 'Accident'), 'AbnormalTraffic': ('jam', 'Ralentissement'), 'VehicleObstruction': ('jam', 'Véhicule en panne'), 'GeneralObstruction': ('jam', 'Obstacle sur la chaussée'),
    'AnimalPresenceObstruction': ('jam', 'Animaux sur la chaussée'), 'EnvironmentalObstruction': ('jam', 'Danger naturel'), 'InfrastructureDamageObstruction': ('jam', 'Chaussée abîmée'),
    'WinterDrivingManagement': ('chains', 'Équipement neige exigé par la signalisation'), 'MaintenanceWorks': ('works', 'Travaux'), 'ConstructionWorks': ('works', 'Travaux'),
}
NOISE = re.compile(r'(sur )?\d+ m\.?$|la mesure est obligatoire|arrêtés? |[A-Z]-?\d+.*-\d{4}|sur \d+ m à|cause ', re.I)  # mentions internes, inutiles au conducteur
ORDER = ['closed', 'chains', 'jam', 'snow', 'fog', 'works']
BEARING = {'northBound': 0, 'northEastBound': 45, 'eastBound': 90, 'southEastBound': 135, 'southBound': 180, 'southWestBound': 225, 'westBound': 270, 'northWestBound': 315}
CARDINAL = {'SUD_NORD': 0, 'OUEST_EST': 90, 'NORD_SUD': 180, 'EST_OUEST': 270}


def fetch(url):
    with urlopen(Request(url, headers={'User-Agent': 'trajet'}), timeout=25) as r:
        return r.read()


def name(e):
    return e.tag.rsplit('}', 1)[-1]


def values(e, tag):
    return [x.text.strip() for x in e.iter() if name(x) == tag and x.text and x.text.strip()]


def kind_of(e):
    return next((v.split(':')[-1] for k, v in e.attrib.items() if k.endswith('}type')), '')


def comments(rec):
    """Textes publics, séparés de la description du lieu."""
    said, place = [], []
    for c in (x for x in rec.iter() if name(x) == 'generalPublicComment'):
        lines, role = [' '.join(x.split()) for v in values(c, 'value') for x in v.splitlines()], (values(c, 'commentType') or [''])[0]
        (place if role == 'locationDescriptor' else said if role == 'description' else []).extend(x for x in lines if x)
    return said, place


def coordinates(e):
    lat, lon = values(e, 'latitude'), values(e, 'longitude')
    return [round(float(lon[0]), 5), round(float(lat[0]), 5)] if lat and lon else None


def record(rec):
    """Un élément d'événement -> dict, ou None s'il ne gêne pas une voiture qui passe."""
    kind, (said, place) = kind_of(rec), comments(rec)
    if 'true' in values(rec, 'end') + values(rec, 'cancel'):  # terminé ou annulé
        return None
    if re.search(r'bretelle|hors voie|aire de|\baire\b', ' '.join(place), re.I):
        return None
    if kind.endswith('Management') and kind != 'WinterDrivingManagement':
        if values(rec, 'grossVehicleWeight') or (values(rec, 'vehicleType') and set(values(rec, 'vehicleType')) <= {'lorry', 'heavyVehicle', 'articulatedVehicle', 'vehicleWithTrailer'}):
            return None
    detail = next((LABELS[x.text.strip()] for x in rec.iter() if name(x).endswith('Type') and x.text and x.text.strip() in LABELS), None)
    family = detail or KINDS.get(kind)
    if not family and kind == 'GeneralNetworkManagement' and re.search(r'fermeture d|coupure d|ferm[ée]e? (à|dans)', ' '.join(said), re.I):
        family = ('closed', 'Route fermée')
    if not family:
        return None
    if family[0] == 'snow' and 'impossible' in values(rec, 'drivingConditionType'):
        family = ('closed', 'Fermée pour l’hiver')
    ends = {name(x): coordinates(x) for x in rec.iter() if name(x) in ('from', 'to')}
    way = (values(rec, 'tpegDirection') or [''])[0]
    a, b = ends.get('from'), ends.get('to')
    if not a or not b:
        a, b = coordinates(rec), None
    if not a:
        return None
    road = re.sub(r'^([A-Z]+)0*(\d+)', r'\1\2', (values(rec, 'roadNumber') or [''])[0])
    return {'type': family[0], 'titre': family[1], 'route': road, 'de': a, 'a': b, 'cap': BEARING.get(way), 'double': way == 'bothWays' or 'hiver' in family[1] or bool(re.search(r'(2|deux) sens', ' '.join(said), re.I)),
            'debut': (values(rec, 'overallStartTime') or [None])[0], 'fin': (values(rec, 'overallEndTime') or [None])[0], 'texte': next((x for x in said if not NOISE.match(x)), '')[:160]}


def situations(xml):
    """Numéro du dernier envoi compris dans le fichier, et ses événements par identifiant (None : rien à signaler)."""
    root, out = ET.fromstring(xml), {}
    for sit in (x for x in root.iter() if name(x) == 'situation'):
        found = sorted((r for r in (record(x) for x in sit if name(x) == 'situationRecord') if r), key=lambda r: ORDER.index(r['type']))
        titles = list(dict.fromkeys(r['titre'] for r in found))
        out[sit.get('id')] = {**found[0], 'titre': ', '.join([titles[0], *(t[0].lower() + t[1:] for t in titles[1:3])])} if found else None
    return int((values(root, 'feedType') or [0])[0]), out


class Events:
    """Le fichier complet ne sort qu'une fois par heure : entre deux, on y ajoute les envois numérotés qui suivent."""
    def __init__(self):
        self.last, self.known, self.full = 0, {}, 0

    def read(self):
        newest = int(fetch(EVENTS + 'index.txt').strip())
        if time.time() - self.full > 1800 or newest - self.last > 400:
            self.last, self.known = situations(fetch(EVENTS + 'content.xml'))
            self.full = time.time()
        todo = range(max(self.last, newest - 400) + 1, newest + 1)
        with ThreadPoolExecutor(8) as pool:
            for number, update in zip(todo, pool.map(self.update, todo)):
                if update is not None:
                    self.known.update(update)
                    self.last = number  # le tout dernier numéro est parfois annoncé avant d'être lisible
        now = time.time()
        return [{**e, 'id': k} for k, e in self.known.items() if e and not (e['fin'] and seconds(e['fin']) < now)]

    @staticmethod
    def update(number):
        try:
            return situations(fetch(f'{EVENTS}{number}.xml'))[1]
        except Exception:  # numéro sauté ou pas encore lisible : le prochain passage ou le prochain fichier complet rattrapera
            return None


def seconds(iso):
    return datetime.fromisoformat(iso).timestamp()


def lambert93(x, y):
    """Lambert 93 -> longitude, latitude (IGN, algorithme ALG0004)."""
    n, c, xs, ys, e = 0.7256077650532670, 11754255.426096, 700000.0, 12655612.049876, 0.08181919106
    iso = -math.log(math.hypot(x - xs, y - ys) / c) / n
    lat = 2 * math.atan(math.exp(iso)) - math.pi / 2
    for _ in range(8):
        s = e * math.sin(lat)
        lat = 2 * math.atan(((1 + s) / (1 - s)) ** (e / 2) * math.exp(iso)) - math.pi / 2
    return round(3 + math.degrees(math.atan((x - xs) / (ys - y)) / n), 5), round(math.degrees(lat), 5)


def speeds(xml, csv):
    """Vitesse mesurée sur les 6 dernières minutes, pour les stations dont la position et le sens sont connus."""
    sites = {}
    for line in csv.decode('utf-8', 'replace').splitlines()[1:]:
        f = line.split(';')
        if len(f) == 19 and f[9] in CARDINAL and f[14] and f[15]:
            x0, y0 = float(f[14]), float(f[15])
            x1, y1 = float(f[16] or x0), float(f[17] or y0)
            sites[f[0]] = (*lambert93((x0 + x1) / 2, (y0 + y1) / 2), CARDINAL[f[9]], f[3])
    out = []
    for m in (x for x in ET.fromstring(xml).iter() if name(x) == 'siteMeasurements'):
        ref = next((x.get('id') for x in m if name(x) == 'measurementSiteReference'), None)
        speed, flow, at = values(m, 'speed'), values(m, 'vehicleFlowRate'), values(m, 'measurementTimeDefault')
        if ref in sites and speed and flow and at and float(speed[0]) > 0 and float(flow[0]) > 0 and time.time() - seconds(at[0]) < 1800:
            lon, lat, cap, road = sites[ref]
            out.append({'at': [lon, lat], 'cap': cap, 'route': re.sub(r'^([A-Z]+)0*(\d+)', r'\1\2', road), 'kmh': round(float(speed[0])), 'heure': at[0]})
    return out


class Traffic:
    def __init__(self):
        self.lock, self.events, self.saved, self.body = threading.Lock(), Events(), 0, None

    def read(self):
        with self.lock:
            if time.time() - self.saved > KEEP:
                with ThreadPoolExecutor(3) as pool:
                    jobs = [pool.submit(self.events.read), pool.submit(fetch, SPEEDS), pool.submit(fetch, SITES)]
                    data = {'lu': int(time.time())}
                    for key, build in (('evenements', jobs[0].result), ('vitesses', lambda: speeds(jobs[1].result(), jobs[2].result()))):
                        try:
                            data[key] = build()
                        except Exception as e:  # une source en panne ne prive pas de l'autre
                            print('Bison Futé,', key, ':', e, '(Python de python.org : lancer « Install Certificates.command »)' if 'CERTIFICATE' in str(e) else '', file=sys.stderr)
                            data[key] = None
                self.saved, self.body = time.time(), json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()
            return self.body


class Handler(SimpleHTTPRequestHandler):
    traffic = Traffic()

    def do_GET(self):
        if self.path.startswith('/trajet/'):  # l'adresse d'avant, quand on servait tout le dépôt, marche encore
            self.path = self.path[len('/trajet'):]
        if self.path.split('?')[0] != '/infos-route.json':
            return super().do_GET()
        body = self.traffic.read()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    print(f'Trajet : http://localhost:{port}')
    ThreadingHTTPServer(('', port), partial(Handler, directory=str(Path(__file__).resolve().parent))).serve_forever()
