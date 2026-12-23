"""Actualización diaria incremental de los alquileres (Comprá en San Juan).

Corre solo, sin Claude. Hace todo lo automático y deja para revisar únicamente lo nuevo:
  1. Baja el listado completo (unas 1.300 filas, ~30 llamadas a /api/busqueda).
  2. Compara contra estado/vistos.json. Solo abre el detalle de los avisos NUNCA vistos,
     y de los que ya están en el artifact y cambiaron de fecha de actualización.
  3. Bajas: saca del artifact los avisos que ya no están publicados (si otra inmobiliaria
     sigue publicando la misma casa, la ficha queda con ese aviso).
  4. Actualiza precio y visitas de los que siguen.
  5. Filtra los nuevos (2+ dorm, 2+ baños, zona oeste) y arma para cada candidato su ficha,
     sus fotos achicadas (salida/img/) y una hoja de contacto (salida/hojas/ID.jpg).

Escribe salida/resumen.json. Si no hay candidatos ni cambios, no hay nada que hacer.
Uso: python3 actualizar.py   (desde la carpeta del repo)
"""
import base64, html, io, json, os, re, sys, time, unicodedata, urllib.parse, urllib.request, http.cookiejar
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from titulos import titulo

BASE = 'https://www.compraensanjuan.com/'
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"}
CATS = {"1000204": "casa-riv", "1000213": "casa-cap", "1020204": "dto-riv", "1020213": "dto-cap"}
HOY = date.today().isoformat()
import glob
os.makedirs('salida/img', exist_ok=True); os.makedirs('salida/hojas', exist_ok=True)
for d in ('salida/img', 'salida/hojas'):
    for f in os.listdir(d): os.remove(os.path.join(d, f))

def load(p, default):
    return json.load(open(p)) if os.path.exists(p) else default
def save(p, o, **kw):
    json.dump(o, open(p, 'w'), ensure_ascii=False, **kw)
def norm(s): return unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
def num(s):
    m = re.search(r'\d+', s or ''); return int(m.group()) if m else None

# ---------- 1. listado ----------
cj = http.cookiejar.CookieJar(); op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
def get(u, xhr=False):
    h = dict(UA);
    if xhr: h["X-Requested-With"] = "XMLHttpRequest"
    for k in range(3):
        try: return op.open(urllib.request.Request(u, headers=h), timeout=40).read()
        except Exception:
            if k == 2: raise
            time.sleep(3)

rows = []
for cat, name in CATS.items():
    p, got = 1, 0
    while True:
        h = get(f"{BASE}b.php?cat={cat}&orden=0&pagina={p}").decode('latin1')
        qp = json.loads(re.search(r"var queryParams = (\{.*?\})\s*;", h).group(1)); qp['pagina'] = p
        # el sitio cambia el nombre de la API (busqueda, busqueda_meili...): se lee de la propia página
        m = re.search(r'\$\.ajax\("/?(api/busqueda[\w]*)"', h); api = m.group(1) if m else 'api/busqueda'
        r = json.loads(get(BASE + api + "?" + urllib.parse.urlencode({k: str(v).lower() if isinstance(v, bool) else v for k, v in qp.items()}), xhr=True))
        if not r.get('ok'): sys.exit(f"ERROR listado {name} pág {p}: {r.get('error')}")
        rs = r['data']['rows']
        for x in rs: x['_cat'] = name
        rows += rs; got += len(rs)
        if not rs or got >= int(r['data']['total']): break
        p += 1; time.sleep(1.0)
if len(rows) < 300: sys.exit(f"ERROR: el listado trajo solo {len(rows)} avisos; algo cambió en el sitio. No toco nada.")
L = {x['cod_pub']: x for x in rows}
print('listado', len(L), flush=True)

vistos = load('estado/vistos.json', {})
excl = load('estado/excluidos.json', {})
data = load('docs/data.json', [])
meta = load('docs/meta.json', {})
by = {h['id']: h for h in data}
en_artifact = set(by) | {a['id'] for h in data for a in h.get('also', []) if a.get('id')}

def precio(x):
    cur = 'USD' if 'U$S' in x['moneda'] else 'ARS'
    pr = float(x['precio'] or 0) or None
    ars = float(x.get('precio_pesos') or 0) or pr
    return cur, pr, ars
fmtp = lambda cur, pr: ('USD ' if cur == 'USD' else '$ ') + f"{int(pr):,}".replace(',', '.') if pr else 'consultar'

# ---------- 2. bajas, precios, visitas ----------
bajas, cambios = [], []
def borrar_fotos(pid):
    for f in glob.glob(f'docs/img/{pid}_*.jpg'): os.remove(f)
# Un aviso que falta del listado puede estar pausado o haber cambiado de rubro: se saca recién
# cuando falta dos días seguidos. Si faltan muchos de golpe, es un problema del sitio: no se saca nada.
falt = load('estado/faltantes.json', {})
faltan = [h['id'] for h in data if not h['id'].startswith('zp') and h['id'] not in L]
if len(faltan) > 15: sys.exit(f"ERROR: faltan {len(faltan)} avisos del artifact en el listado; no saco nada.")
falt = {i: falt.get(i, HOY) for i in faltan}  # id -> primer día que faltó
save('estado/faltantes.json', falt, indent=0)
for h in list(data):
    if h['id'].startswith('zp'): continue  # Zonaprop/Argenprop: no se revisan a diario
    if h['id'] not in L and falt.get(h['id'], HOY) >= HOY:
        if all(a.get('id') not in L for a in h.get('also', [])): continue  # esperar a mañana
    if h['id'] not in L:
        vivos = [a for a in h.get('also', []) if a.get('id') in L]
        if vivos:  # otra publicación de la misma casa sigue activa: pasa a ser la principal
            a = vivos[0]; x = L[a['id']]
            h['also'] = [o for o in h['also'] if o is not a]
            old = h['id']; h['id'] = a['id']; h['url'] = a['url']; h['anun'] = a['anun']; h['tel'] = a.get('tel') or []
            h['lic'] = ''
            h['cur'], h['price'], h['ars'] = precio(x)
            h['_ph_renombrar'] = old; borrar_fotos(old)
            cambios.append(f"{h['title']}: el aviso original se dio de baja; queda el de {a['anun']}")
        else:
            data.remove(h); bajas.append(h['title']); borrar_fotos(h['id'])
            continue
    x = L[h['id']]
    cur, pr, ars = precio(x)
    if (cur, pr) != (h['cur'], h['price']):
        cambios.append(f"{h['title']}: precio {fmtp(h['cur'], h['price'])} → {fmtp(cur, pr)}")
        h['cur'], h['price'], h['ars'] = cur, pr, ars
    h['visitas'] = int(x['visitas'] or 0); h['act'] = x['fchact_original'][:10]
    h['also'] = [a for a in h.get('also', []) if not a.get('id') or a['id'] in L or a['src'] != 'Comprá en San Juan']

# ---------- 3. detalle solo de los nuevos ----------
def bad_title(t):
    t = t.lower()
    return bool(re.search(r'\b(1|un|una)\s*(dorm|hab)|monoamb|mono ambiente|por d[ií]a|x ?d[ií]a|temporari|por noche|estudiante|pensi[oó]n|habitaci[oó]n para|cuarto|loft|\bventa\b|se vende', t))
def txt(s): return re.sub(r'[ \t]+', ' ', html.unescape(re.sub(r'<br\s*/?>', '\n', re.sub(r'<(?!br)[^>]+>', ' ', s)))).strip()
def detalle(x):
    pid = x['cod_pub']
    h = get(BASE + x['url']).decode('latin1')
    d = {}
    m = re.search(r'class="comentario-caracteristicas-anuncio">(.*?)</p>', h, re.S); d['desc'] = txt(m.group(1)) if m else ''
    i = h.find('comentario-caracteristicas-anuncio'); seg = h[i:i + 20000] if i >= 0 else ''
    j = seg.find('Consultas al Vendedor'); seg = seg[:j] if j > 0 else seg
    t = [html.unescape(s.strip()) for s in re.sub(r'<[^>]+>', '\n', seg).split('\n') if s.strip()]
    f = {}
    for k, s in enumerate(t):
        if s.endswith(':') and k + 1 < len(t) and len(s) < 40: f.setdefault(s[:-1].strip(), t[k + 1])
    d['f'] = f
    m = re.search(r'L\.marker\(\[([-\d.]+),\s*([-\d.]+)\]', h); d['ll'] = [float(m.group(1)), float(m.group(2))] if m else None
    m = re.search(r'Anunciante\s*</[^>]+>(.*?)(Ver Tel|Antiguedad)', h, re.S); d['anun'] = txt(m.group(1))[:600] if m else ''
    d['fotos'] = sorted(set(re.findall(r'fotos_inmuebles/(' + pid + r'_\d+)\.jpg', h)), key=lambda s: int(s.split('_')[1]))
    time.sleep(0.6)
    return d

# Calle Paula Albarracín de Sarmiento (OSM), lat -> lon. Al oeste (lon menor) = adentro.
LINE = [(-31.5114, -68.5588), (-31.5177, -68.5573), (-31.5271, -68.5549), (-31.5349, -68.5526),
        (-31.5415, -68.5508), (-31.5452, -68.5498), (-31.5489, -68.5487), (-31.5522, -68.5478), (-31.5538, -68.5474)]
def line_lon(lat):
    pts = sorted(LINE, reverse=True)
    if lat >= pts[0][0]: a, b = pts[0], pts[1]
    elif lat <= pts[-1][0]: a, b = pts[-2], pts[-1]
    else:
        for a, b in zip(pts, pts[1:]):
            if a[0] >= lat >= b[0]: break
    return a[1] + (lat - a[0]) / (b[0] - a[0]) * (b[1] - a[1])
W = {'un': 1, 'una': 1, 'uno': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5}
def from_text(t, pat):
    m = re.search(r'(\d|un|una|uno|dos|tres|cuatro|cinco)\s*(?:\(\d\)\s*)?' + pat, t)
    if not m: return None
    v = m.group(1); return int(v) if v.isdigit() else W[v]
OESTE_BARRIOS = r'del bono|bancario|ausonia|jardin municipal|\btulum\b|cooperarq'
ESTE_BARRIOS = r'las acacias|smata|mutual banco|perito moreno|freedom park|matias zavalla|\bhaiti\b|falucho'
def phones(t):
    out = []
    for m in re.findall(r'(?:\+?54\s?9?\s?)?\(?0?264\)?[\s.-]?\d{3}[\s.-]?\d{4}|\b15[\s-]?\d{3}[\s-]?\d{4}\b|\b4\d{2}[\s-]?\d{4}\b', t):
        d = re.sub(r'\D', '', m)
        d = re.sub(r'^(54)?9?0?', '', d) if len(d) > 10 else d
        if len(d) == 10 and d.startswith('264'): f = f'264 {d[3:6]}-{d[6:]}'
        elif len(d) == 7: f = f'264 {d[:3]}-{d[3:]} (fijo)'
        elif len(d) == 9 and d.startswith('15'): f = f'264 15 {d[2:5]}-{d[5:]}'
        else: continue
        if f not in out: out.append(f)
    return out[:3]
def title(s):
    s = html.unescape(s); s = re.sub(r'[\U0001F000-\U0001FFFF☀-➿️]', '', s).strip(' .-|')
    return re.sub(r'^(alquiler|alquilo|se alquila|alqiler|alquier)[.:\s-]*', '', s, flags=re.I).strip(' .-|') or s

def ficha(x, d):
    """Devuelve (registro, motivo_rechazo, zona_dudosa)."""
    f = d['f']; t = norm(x['titulo'] + ' \n ' + d['desc'] + ' ' + (f.get('Barrio') or ''))
    dorm = num(f.get('Dormitorios')); bano = num(f.get('Baños'))
    dorm2 = max([v for v in (dorm, from_text(t, r'(dorm|habitac)')) if v] or [0])
    bano2 = max([v for v in (bano, from_text(t, r'bano')) if v] or [0])
    if dorm2 < 2 or bano2 < 2: return None, f'{dorm2} dorm / {bano2} baños', False
    if re.search(r'por dia|x dia|temporari|por noche|turist', t): return None, 'temporario', False
    if re.search(r'\bse vende\b|\bventa\b', norm(x['titulo'])): return None, 'venta', False
    riv = x['_cat'].endswith('riv'); ll = d['ll']; side = None
    if ll and -31.62 < ll[0] < -31.45 and -68.70 < ll[1] < -68.45:
        side = 'oeste' if ll[1] < line_lon(ll[0]) else 'este'
    warn = []; dudosa = False
    if riv:
        loc = 'Rivadavia'
        if side == 'este': warn.append('Ubicación a confirmar: el pin del mapa cae en Capital, del lado del centro'); dudosa = True
    elif side == 'oeste': loc = 'Capital oeste (pin del mapa)'
    elif side == 'este': return None, 'Capital, del lado del centro (pin)', False
    elif re.search(OESTE_BARRIOS, t): loc = 'Capital oeste (por el barrio)'
    elif re.search(ESTE_BARRIOS, t): return None, 'Capital, barrio del lado del centro', False
    else: loc = 'Capital'; warn.append('Ubicación a confirmar: el aviso no tiene pin en el mapa'); dudosa = True
    pool = bool(re.search(r'pileta|piscina|natatorio', t)) and not re.search(r'sin (pileta|piscina)|no (tiene|posee|cuenta con) (pileta|piscina)', t)
    pet = None
    if re.search(r'no (se )?(aceptan?|admiten?|permiten?)\s*(mascota|animal|perro|gato)|sin mascota|no mascota|mascotas:\s*no|no apto mascota', t): pet = 'no'
    elif re.search(r'(aceptan?|admiten?|permiten?|apto|apta|pet ?friendly|se aceptan|con) ?(pequenas |chicas )?mascota|mascotas:\s*si|pet friendly', t): pet = 'si'
    a_lines = [l.strip() for l in (d['anun'] or '').split('\n') if l.strip()]
    anun = a_lines[0] if a_lines else ''
    particular = bool(re.match(r'^usr\d+', norm(anun))) or 'dueno' in t
    if re.match(r'^usr\d+', norm(anun)): anun = 'Particular (dueño directo)'
    lic = next((l for l in a_lines[1:4] if re.search(r'matr|cpcisj|corredor|martiller', norm(l))), '')
    amob = 'semi' if re.search(r'semi ?amoblad|semi ?amueblad', t) else ('si' if re.search(r'(?<!sin )(amoblad|amueblad)', t) and not re.search(r'sin amoblar|sin muebles|no amoblad', t) else 'no')
    if dorm and bano and (dorm != dorm2 or bano != bano2): warn.append(f"La ficha del sitio dice {dorm} dorm. y {bano} baños; el texto del aviso dice otra cosa")
    if not (re.search(r'\b([2-9]|dos|tres|cuatro)\s*(\(\d\)\s*)?bano', t) or 'toilette' in t or 'suite' in t):
        warn.append(f"Los {bano2} baños salen de la ficha del sitio; el texto no lo confirma")
    req = re.search(r'(requisitos?[^\n]{0,220})', d['desc'], re.I)
    cur, pr, ars = precio(x)
    bar = (f.get('Barrio') or '').strip()
    rec = dict(id=x['cod_pub'], src='Comprá en San Juan', url=BASE + x['url'], url2=None, title=title(x['titulo']),
               tipo='Casa' if x['_cat'].startswith('casa') else 'Depto', zona='Rivadavia' if riv else 'Capital oeste', loc=loc,
               barrio=bar if bar and 'Número' not in bar and bar != 'Sin especificar' else '',
               calle=' '.join(v for v in [f.get('Calle'), f.get('Número')] if v and v not in ('Barrio:', 'Número:', 'Sin especificar')),
               cur=cur, price=pr, ars=ars, dorm=dorm2, bano=bano2, m2c=num(f.get('Superficie cubierta')), m2t=num(f.get('Superficie total')),
               coch=num(f.get('Garages')), pool=pool, pet=pet, amob=amob, anun=anun, lic=lic, tel=phones(d['desc']) or phones(d['anun'] or ''),
               particular=particular, desc=d['desc'].strip(), req=req.group(1).strip() if req else '', pub=x['fchpub'][:10],
               act=x['fchact_original'][:10], visitas=int(x['visitas'] or 0), warn=warn, also=[], alta=HOY)
    rec['tit'] = titulo(rec)
    return rec, None, dudosa

def descargar_fotos(pid, fotos, dest):
    """Baja las fotos achicadas a dest/ y arma la hoja de contacto. Devuelve las rutas img/... para data.json."""
    from PIL import Image
    arr, thumbs = [], []
    for fo in fotos:
        try: b = get(f"{BASE}fotos_inmuebles/{fo}.jpg")
        except Exception: continue
        try: im = Image.open(io.BytesIO(b)).convert('RGB')
        except Exception: continue
        im.thumbnail((640, 640)); out = io.BytesIO(); im.save(out, 'JPEG', quality=55)
        open(f'{dest}/{fo}.jpg', 'wb').write(out.getvalue()); arr.append(f'img/{fo}.jpg')
        th = im.copy(); th.thumbnail((200, 150)); thumbs.append(th); time.sleep(0.2)
    if thumbs:
        cols = 6; rows_ = (len(thumbs) + cols - 1) // cols
        sh = Image.new('RGB', (cols * 205, rows_ * 155), 'white')
        for i, th in enumerate(thumbs): sh.paste(th, ((i % cols) * 205, (i // cols) * 155))
        sh.save(f'salida/hojas/{pid}.jpg', quality=70)
    return arr

def clave(s): return re.sub(r'[^a-z0-9]', '', norm(s))[:160]
claves = {}
for h in data:
    if clave(h['desc']): claves[clave(h['desc'])] = h['id']

nuevos = [pid for pid in L if pid not in vistos and pid not in excl]
candidatos, rechazados = [], {}
print('nuevos en el sitio', len(nuevos), flush=True)
for pid in nuevos:
    x = L[pid]
    if bad_title(x['titulo']): rechazados[pid] = 'título'; continue
    try: d = detalle(x)
    except Exception as e: print('no pude abrir', pid, e); continue  # queda sin marcar como visto: se reintenta mañana
    rec, motivo, dudosa = ficha(x, d)
    if not rec: rechazados[pid] = motivo; vistos[pid] = x['fchact_original']; continue
    rec['_fchact'] = x['fchact_original']  # se marca como visto recién en aplicar.py
    k = clave(rec['desc'])
    posible = claves.get(k) if k else None
    if not posible:  # misma casa, otra inmobiliaria: mismo tipo, dorm, baños y barrio o calle
        for h in data:
            if h['tipo'] == rec['tipo'] and h['dorm'] == rec['dorm'] and h['bano'] == rec['bano'] and (
               (rec['barrio'] and norm(h['barrio']) == norm(rec['barrio'])) or (rec['calle'] and norm(rec['calle'])[:12] == norm(h['calle'])[:12])):
                posible = h['id']; break
    rec['fotos'] = descargar_fotos(pid, d['fotos'], 'salida/img')
    # fichas que podrían ser la misma casa publicada por otra inmobiliaria, para comparar a mano
    parecidas = [dict(id=h['id'], title=h['title'], barrio=h['barrio'], calle=h['calle'], precio=fmtp(h['cur'], h['price']),
                      m2c=h['m2c'], m2t=h['m2t'], pool=h['pool'], desc=h['desc'][:300])
                 for h in data if h['tipo'] == rec['tipo'] and h['zona'] == rec['zona'] and h['dorm'] == rec['dorm']
                 and (h['price'] == rec['price'] or (rec['barrio'] and norm(rec['barrio']) in norm(h['title'] + h['barrio'] + h['desc']))
                      or (h['barrio'] and norm(h['barrio']) in norm(rec['title'] + rec['desc'])))]
    candidatos.append(dict(rec=rec, zona_dudosa=dudosa, posible_duplicado=posible,
                           posible_duplicado_titulo=by[posible]['title'] if posible in by else None, parecidas=parecidas[:10]))
for pid in L:
    if pid not in vistos and pid in rechazados: vistos[pid] = L[pid]['fchact_original']

# ---------- 4. avisos del artifact que cambiaron de texto/fotos ----------
fotos_cambiadas = []
for h in data:
    if h['id'].startswith('zp') or h['id'] not in L: continue
    if vistos.get(h['id']) == L[h['id']]['fchact_original'] and not h.get('_ph_renombrar'): continue
    try: d = detalle(L[h['id']])
    except Exception: continue
    vistos[h['id']] = L[h['id']]['fchact_original']
    if d['desc'].strip() and d['desc'].strip() != h['desc']: h['desc'] = d['desc'].strip()
    if h.pop('_ph_renombrar', None) or len(d['fotos']) != len(h.get('fotos', [])):
        borrar_fotos(h['id']); h['fotos'] = descargar_fotos(h['id'], d['fotos'], 'docs/img'); fotos_cambiadas.append(h['id'])
for h in data: h.pop('_ph_renombrar', None)

meta.update(actualizado=HOY, revisados=len(L))
save('docs/data.json', data, separators=(',', ':')); save('docs/meta.json', meta)
save('estado/vistos.json', vistos, indent=0)
save('salida/candidatos.json', candidatos, indent=1)
resumen = dict(fecha=HOY, listado=len(L), nuevos_en_sitio=len(nuevos), candidatos=len(candidatos),
               rechazados=len(rechazados), bajas=bajas, cambios=cambios, fotos_a_revisar=fotos_cambiadas)
save('salida/resumen.json', resumen, indent=1)
print(json.dumps(resumen, ensure_ascii=False, indent=1))
