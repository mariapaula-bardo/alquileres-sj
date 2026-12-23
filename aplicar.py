"""Aplica las decisiones sobre los candidatos que dejó actualizar.py.

Lee salida/candidatos.json y decisiones.json:
{
  "aceptar":   ["ID", ...],                      # entran como ficha nueva
  "duplicado": {"ID": "ID_FICHA_EXISTENTE"},     # misma casa: va a "También la publican"
  "rechazar":  {"ID": "motivo"},                  # no entra (fuera de zona, 1 baño, fotos ajenas, etc.)
  "ajustes":   {"ID": {"res": {...}, "campo": valor}},  # res es obligatorio para cada aceptado (ver CLAUDE.md);
                                                       # también sirve para corregir zona, loc, pet, warn...
  "sacar_fotos": ["ID", ...]                      # opcional: fichas de fotos_a_revisar cuyas fotos no sirven
}
Los candidatos que no figuren en ninguna lista quedan para mañana.
"""
import glob, json, os, shutil
R = os.path.dirname(os.path.abspath(__file__))
os.chdir(R)
C = {c['rec']['id']: c for c in json.load(open('salida/candidatos.json'))}
D = json.load(open('decisiones.json')) if os.path.exists('decisiones.json') else {}
data = json.load(open('docs/data.json')); vistos = json.load(open('estado/vistos.json'))
by = {h['id']: h for h in data}
fmtp = lambda o: ('USD ' if o['cur'] == 'USD' else '$ ') + f"{int(o['price']):,}".replace(',', '.') if o['price'] else 'consultar'
hechos = {'aceptados': [], 'duplicados': [], 'rechazados': []}

for pid in D.get('aceptar', []):
    rec = dict(C[pid]['rec']); fch = rec.pop('_fchact')
    rec.update(D.get('ajustes', {}).get(pid, {}))
    if not rec.get('res'): print(f"AVISO: {pid} entra sin resumen (falta ajustes.{pid}.res)")
    for f in rec['fotos']: shutil.copy(os.path.join('salida', f), os.path.join('docs', f))
    data.append(rec); by[pid] = rec; vistos[pid] = fch
    hechos['aceptados'].append(f"{rec['title']} ({fmtp(rec)})")
for pid, prim in D.get('duplicado', {}).items():
    rec = C[pid]['rec']; p = by[prim]
    p.setdefault('also', []).append(dict(id=pid, anun=rec['anun'], price=fmtp(rec), url=rec['url'], src=rec['src'], tel=rec['tel']))
    vistos[pid] = rec['_fchact']; hechos['duplicados'].append(f"{rec['anun']} → {p['title']}")
for pid, motivo in D.get('rechazar', {}).items():
    vistos[pid] = C[pid]['rec']['_fchact']; hechos['rechazados'].append(f"{C[pid]['rec']['title']}: {motivo}")
for pid in D.get('sacar_fotos', []):
    for f in glob.glob(f'docs/img/{pid}_*.jpg'): os.remove(f)
    by[pid]['fotos'] = []

json.dump(data, open('docs/data.json', 'w'), ensure_ascii=False, separators=(',', ':'))
json.dump(vistos, open('estado/vistos.json', 'w'), ensure_ascii=False, indent=0)
pend = [i for i in C if i not in D.get('aceptar', []) and i not in D.get('duplicado', {}) and i not in D.get('rechazar', {})]
print(json.dumps(dict(hechos, pendientes=pend, total_fichas=len(data)), ensure_ascii=False, indent=1))
if os.path.exists('decisiones.json'): os.remove('decisiones.json')
