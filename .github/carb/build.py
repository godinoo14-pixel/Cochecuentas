"""Precios de carburantes del Ministerio (geoportal de gasolineras).

Genera en <out>:
- pXX.json      gasolineras por provincia (formato de siempre, con campos nuevos al final)
- g/LAT_LON.json gasolineras por celda de 1 grado (para el mapa y «cerca de mí»)
- index.json    fecha, medias y medianas nacionales, provincias (centro, medianas, nº) y las más baratas de España
- lugares.json  municipios y códigos postales con su posición (buscador)

Fila: [rótulo, dirección, municipio, lat, lon, g95, gasóleo A, g98, GLP, horario, gasóleo premium, GNC, IDProvincia, CP]
"""
import json, re, sys, urllib.request, os, collections, statistics

out = sys.argv[1]
os.makedirs(out + "/g", exist_ok=True)
src = sys.argv[2] if len(sys.argv) > 2 else None
if src:
    d = json.loads(open(src, 'rb').read().decode('utf-8-sig'))
else:
    # 15/12/2026: el Ministerio movió el servicio a energia.serviciosmin.gob.es (mismas rutas y formato);
    # sedeaplicaciones.minetur.gob.es da 503 de forma permanente y queda solo como reserva.
    HOSTS = ["https://energia.serviciosmin.gob.es", "https://sedeaplicaciones.minetur.gob.es"]
    import time
    H = {'User-Agent': 'Mozilla/5.0 (CocheCuentas)', 'Accept': 'application/json'}
    BASE = HOSTS[0] + "/ServiciosRESTCarburantes/PreciosCarburantes/EstacionesTerrestres/"
    d = None
    for host in HOSTS:
        for intento in range(2):
            try:
                req = urllib.request.Request(host + "/ServiciosRESTCarburantes/PreciosCarburantes/EstacionesTerrestres/", headers=H)
                d = json.loads(urllib.request.urlopen(req, timeout=120).read().decode('utf-8-sig'))
                print('precios descargados de', host, '| estaciones:', len(d.get('ListaEESSPrecio') or []))
                break
            except Exception as ex:
                print(host, 'intento', intento + 1, 'fallido:', ex)
                time.sleep(15 * (intento + 1))
        if d is not None and d.get('ListaEESSPrecio'):
            break
        d = None
    if d is None:
        # Plan B (15/12/2026): el mismo servicio oficial, provincia a provincia (respuestas mucho más pequeñas)
        print('Probando provincia a provincia')
        lista, fecha, fallos = [], None, []
        t0 = time.time()
        for prov in range(1, 53):
            ok = False
            if time.time() - t0 > 600 or (len(fallos) >= 3 and not lista):
                fallos.append(prov)  # sin respuesta: no alargar la publicación de los demás datos
                continue
            for intento in range(2):
                try:
                    r = json.loads(urllib.request.urlopen(urllib.request.Request(BASE + "FiltroProvincia/%02d" % prov, headers=H), timeout=25).read().decode('utf-8-sig'))
                    lista += r.get('ListaEESSPrecio') or []
                    fecha = fecha or r.get('Fecha')
                    ok = True
                    break
                except Exception as ex:
                    time.sleep(3)
            if not ok:
                fallos.append(prov)
            time.sleep(1)
        print('provincias sin datos:', fallos or 'ninguna', '| estaciones:', len(lista))
        if len(fallos) > 5 or not lista:
            raise SystemExit('No se pudieron descargar los precios de carburantes')
        d = {'Fecha': fecha, 'ListaEESSPrecio': lista}

F = [('g95', 'Precio Gasolina 95 E5'), ('gA', 'Precio Gasoleo A'), ('g98', 'Precio Gasolina 98 E5'),
     ('glp', 'Precio Gases licuados del petróleo'), ('gP', 'Precio Gasoleo Premium'), ('gnc', 'Precio Gas Natural Comprimido')]
POS = {'g95': 5, 'gA': 6, 'g98': 7, 'glp': 8, 'gP': 10, 'gnc': 11}


def num(s):
    try:
        return float(s.replace(',', '.')) if s and s.strip() else None
    except Exception:
        return None


def tit(s):  # «PALMAS (LAS)» -> «Las Palmas»
    s = s.strip().title()
    m = re.match(r'^(.*) \((.*)\)$', s)
    return f"{m.group(2)} {m.group(1)}" if m else s


def rot(s):  # rótulo: respeta siglas cortas (BP, GM…)
    return ' '.join(w if len(w) <= 2 and w.isalpha() else w.title() for w in s.strip().upper().split())


prov = collections.defaultdict(list); cell = collections.defaultdict(list); names = {}
allp = collections.defaultdict(list); provp = collections.defaultdict(lambda: collections.defaultdict(list))
cent = collections.defaultdict(list); mun = collections.defaultdict(list); cps = collections.defaultdict(list)
for e in d['ListaEESSPrecio']:
    if e.get('Tipo Venta', 'P') == 'R':        # venta restringida a socios: no es para el público
        continue
    lat, lon = num(e.get('Latitud', '')), num(e.get('Longitud (WGS84)', ''))
    if lat is None or lon is None or not (26 < lat < 45 and -19 < lon < 5):
        continue
    pr = {k: num(e.get(v, '')) for k, v in F}
    pr = {k: (v if v and 0.3 < v < 5 else None) for k, v in pr.items()}
    if not any(pr.values()):
        continue
    p = e['IDProvincia']; names[p] = tit(e['Provincia'])
    cp = (e.get('C.P.') or '').strip()
    row = [rot(e['Rótulo']) or 'Sin rótulo', tit(e['Dirección']), tit(e['Municipio']), round(lat, 5), round(lon, 5),
           pr['g95'], pr['gA'], pr['g98'], pr['glp'], (e.get('Horario') or '').strip(), pr['gP'], pr['gnc'], p, cp]
    prov[p].append(row)
    cell[f"{int(lat // 1)}_{int(lon // 1)}"].append(row)
    cent[p].append((lat, lon))
    mun[(row[2], p)].append((lat, lon))
    if len(cp) == 5:
        cps[cp].append((lat, lon))
    for k, v in pr.items():
        if v:
            allp[k].append((v, row)); provp[p][k].append(v)

J = dict(ensure_ascii=False, separators=(',', ':'))
for p, lst in prov.items():
    json.dump(lst, open(f"{out}/p{p}.json", 'w'), **J)
for c, lst in cell.items():
    json.dump(lst, open(f"{out}/g/{c}.json", 'w'), **J)
avg = lambda xs: round(sum(xs) / len(xs), 3)
med = lambda xs: round(statistics.median(xs), 3)
idx = {"fecha": d.get('Fecha'),
       "medias": {k: avg([v for v, _ in xs]) for k, xs in allp.items() if xs},
       "medianas": {k: med([v for v, _ in xs]) for k, xs in allp.items() if xs},
       "total": sum(len(v) for v in prov.values()),
       # [id, nombre, lat, lon, nº gasolineras, {combustible: mediana}]
       "provincias": sorted([[p, names[p], round(sum(a for a, _ in c) / len(c), 4), round(sum(b for _, b in c) / len(c), 4), len(c),
                              {k: med(v) for k, v in provp[p].items() if v}] for p, c in cent.items()], key=lambda x: x[1]),
       # las 10 más baratas de España por combustible: [precio, rótulo, municipio, provincia, lat, lon]
       "top": {k: [[v, r[0], r[2], names[r[12]], r[3], r[4]] for v, r in sorted(xs, key=lambda t: t[0])[:10]] for k, xs in allp.items()},
       "celdas": sorted(cell.keys())}
json.dump(idx, open(f"{out}/index.json", 'w'), **J)
c2 = lambda pts: [round(sum(a for a, _ in pts) / len(pts), 4), round(sum(b for _, b in pts) / len(pts), 4)]
lug = {"m": sorted([[m, names[p]] + c2(pts) for (m, p), pts in mun.items()], key=lambda x: (x[0], x[1])),
       "cp": {cp: c2(pts) for cp, pts in sorted(cps.items())}}
json.dump(lug, open(f"{out}/lugares.json", 'w'), **J)
print('gasolineras', idx['total'], 'provincias', len(prov), 'celdas', len(cell), 'municipios', len(lug['m']), 'cp', len(lug['cp']), idx['medias'])
