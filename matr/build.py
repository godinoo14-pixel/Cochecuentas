"""Matriculaciones de la DGT (microdatos MATRABA) -> ficheros pequeños para la web (matr/).
Uso: build.py SALIDA CACHE
Fuente: https://www.dgt.es/menusecundario/dgt-en-cifras/matraba-listados/matriculaciones-automoviles-mensual.html
Meses cerrados: fichero mensual export_mensual_mat_AAAAMM.zip. Mes en curso y meses aún sin fichero mensual: suma de los ficheros diarios export_mat_AAAAMMDD.zip.
Cuenta las matriculaciones definitivas (trámites 1 ordinaria, 5 rematriculación, 8 vehículo especial y B paso de temporal a definitiva); no cuenta matrículas temporales (9) ni prórrogas (A)."""
import sys, os, io, json, zipfile, datetime, collections, urllib.request, urllib.error
OUT, CACHE = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True); os.makedirs(CACHE, exist_ok=True)
BASE = "https://www.dgt.es/microdatos/salida/{y}/{m}/vehiculos/matriculaciones/"
TRAMITES = set("158B")
P = ["VI","AB","A","AL","AV","BA","IB","B","BU","CC","CA","CS","CR","CO","C","CU","GI","GR","GU","SS","H","HU","J","LE","L","LO","LU","M","MA","MU","NA","OU","O","P","GC","PO","SA","TF","S","SG","SE","SO","T","TE","TO","V","VA","BI","ZA","Z","CE","ML","EX","DS"]
PI = {p: i for i, p in enumerate(P)}

def tg(c):
    c = c.strip()
    if c == "40": return 1
    if c == "25": return 2
    if c in ("50", "51", "52", "53", "54"): return 3
    if c in ("90", "91", "92"): return 4
    if c in ("20", "21", "22", "23", "24", "0G"): return 5
    if len(c) == 2 and (c[0] in "01" or c == "81"): return 6
    if len(c) == 2 and c[0] == "3": return 7
    if c in ("80", "82") or (len(c) == 2 and c[0] == "7"): return 8
    if len(c) == 2 and c[0] in "RS": return 9
    return 0

def fg(prop, cat):
    cat = cat.strip()
    if cat == "BEV" or prop == "2": return 3
    if cat in ("PHEV", "REEV"): return 4
    if cat == "HEV": return 5
    if prop == "0": return 1
    if prop == "1": return 2
    if prop in "678": return 6
    return 0

def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (CocheCuentas)"}), timeout=300) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code == 404: return None
        raise

def parse(data):
    z = zipfile.ZipFile(io.BytesIO(data)); c = collections.Counter()
    for name in z.namelist():
        for raw in io.TextIOWrapper(z.open(name), encoding="latin-1"):
            l = raw.rstrip("\r\n")
            if len(l) < 460 or not l[:8].isdigit() or l[156:157] not in TRAMITES: continue
            p = l[152:154].strip() or "DS"
            ine = l[192:197].strip(); mun = " ".join(l[197:227].split()) or " ".join(l[128:152].split())
            marca = " ".join(l[17:47].split()) or "SIN MARCA"; mod = " ".join(l[47:69].split()) or "-"
            c[(p, ine, mun, marca, mod, tg(l[91:93]), fg(l[93:94], l[453:457]), l[178:179] if l[178:179] in "NU" else "N")] += 1
    return c

def load(path):
    if not os.path.exists(path): return None
    return collections.Counter({tuple(k[:-1]): k[-1] for k in json.load(open(path))})
def save(path, c):
    json.dump([list(k) + [n] for k, n in c.items()], open(path, "w"), ensure_ascii=False, separators=(",", ":"))

hoy = datetime.date.today()
DESDE = (hoy.year - 1, 1)   # el año pasado completo y el actual
meses = []; y, m = DESDE
while (y, m) <= (hoy.year, hoy.month):
    meses.append((y, m)); y, m = (y + 1, 1) if m == 12 else (y, m + 1)

def write(k, c):
    od = f"{OUT}/{k}"; os.makedirs(od + "/p", exist_ok=True)
    M = sorted({x[3] for x in c}); MI = {s: i for i, s in enumerate(M)}
    O = sorted({x[4] for x in c}); OI = {s: i for i, s in enumerate(O)}
    nac = collections.Counter(); por = collections.defaultdict(collections.Counter)
    for (p, ine, mun, marca, mod, t, f, nu), n in c.items():
        pi = PI.get(p, PI["DS"])
        nac[(pi, MI[marca], OI[mod], t, f, nu)] += n
        por[P[pi]][(ine, mun, marca, mod, t, f, nu)] += n
    json.dump({"mes": k, "P": P, "M": M, "O": O,
               "r": [list(x) + [n] for x, n in sorted(nac.items())]}, open(f"{od}/es.json", "w"), ensure_ascii=False, separators=(",", ":"))
    for p, pc in por.items():
        U = sorted({(x[0], x[1]) for x in pc}, key=lambda u: u[1]); UI = {u: i for i, u in enumerate(U)}
        pm = sorted({x[2] for x in pc}); pmi = {s: i for i, s in enumerate(pm)}
        po = sorted({x[3] for x in pc}); poi = {s: i for i, s in enumerate(po)}
        rows = collections.Counter()
        for (ine, mun, marca, mod, t, f, nu), n in pc.items():
            rows[(UI[(ine, mun)], pmi[marca], poi[mod], t, f, nu)] += n
        json.dump({"U": [list(u) for u in U], "M": pm, "O": po, "r": [list(x) + [n] for x, n in sorted(rows.items())]},
                  open(f"{od}/p/{p}.json", "w"), ensure_ascii=False, separators=(",", ":"))

idx = []; POR_MES = {}
for (y, m) in meses:
    k = f"{y}{m:02d}"; cm = f"{CACHE}/{k}.mensual.json"
    c = load(cm); fuente = "mensual"; hasta = None
    if c is None and (y, m) < (hoy.year, hoy.month):
        d = get(BASE.format(y=y, m=m) + f"export_mensual_mat_{k}.zip")
        if d:
            c = parse(d); save(cm, c); print(k, "mensual", sum(c.values()))
    if c is None:
        fuente = "diario"; c = collections.Counter(); dia = datetime.date(y, m, 1)
        while dia.month == m and dia <= hoy:
            ds = dia.strftime("%Y%m%d"); cd = f"{CACHE}/d{ds}.json"; cn = f"{CACHE}/d{ds}.none"
            dc = load(cd)
            if dc is None and not os.path.exists(cn):
                d = get(BASE.format(y=y, m=m) + f"export_mat_{ds}.zip")
                if d:
                    dc = parse(d); save(cd, dc); print(ds, "diario", sum(dc.values()))
                elif (hoy - dia).days > 7:
                    open(cn, "w").write("")
            if dc:
                c.update(dc); hasta = dia
            dia += datetime.timedelta(days=1)
        if not c:
            print(k, "sin datos"); continue
    write(k, c)
    POR_MES[k] = c
    idx.append({"mes": k, "fuente": fuente, "hasta": hasta.strftime("%d/%m/%Y") if hasta else None, "total": sum(c.values())})
    print(k, fuente, "total", sum(c.values()))
anios = []
for an in sorted({k[:4] for k in POR_MES}):
    c = collections.Counter()
    ks = [k for k in POR_MES if k[:4] == an]
    for k in ks: c.update(POR_MES[k])
    write(an, c); ult = [x for x in idx if x["mes"] in ks][-1]
    anios.append({"mes": an, "fuente": "anual", "meses": len(ks), "hasta": ult["hasta"] if ult["fuente"] == "diario" else None, "ultimo": max(ks), "total": sum(c.values())})
    print(an, "año", len(ks), "meses", sum(c.values()))
json.dump({"meses": idx, "anios": anios, "actualizado": hoy.strftime("%d/%m/%Y")}, open(f"{OUT}/index.json", "w"), ensure_ascii=False)
