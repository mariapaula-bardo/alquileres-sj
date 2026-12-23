"""Título normalizado de cada ficha: "Casa en Palmares del Sol", "Depto en Bº Del Bono"."""
import re, unicodedata

def norm(s): return unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()

# (patrón sin acentos, nombre a mostrar). Los barrios privados y countries van sin "Bº".
BARRIOS = [
    (r'palmares del sol', 'Palmares del Sol'), (r'la delfina', 'La Delfina'), (r'el huarpe|el huape', 'Country El Huarpe'),
    (r'ayres village', 'Ayres Village'), (r'ayres (de )?libertador', 'Ayres Libertador'), (r'casitas village', 'Casitas Village'),
    (r'la fontana', 'La Fontana'), (r'las marias', 'Las Marías'), (r'cooperaq? ?7|cooperarq', 'Cooperarq 7'),
    (r'antigua destileria', 'La Antigua Destilería'), (r'san juan de los olivos', 'San Juan de los Olivos'), (r'natania residencial ii', 'Bº Natania Residencial II'),
    (r'natania xv', 'Bº Natania XV'), (r'(barrio|b[o°º]?\.?) ?profesionales', 'Bº Profesionales'), (r'jardines del oeste', 'Bº Jardines del Oeste'),
    (r'el ceibo', 'Country El Ceibo'), (r'portal de los andes', 'Bº Portal de los Andes'), (r'bancario', 'Bº Bancario'),
    (r'\btulum\b', 'Bº Tulum'), (r'los olivos|ausonia', 'Bº Los Olivos, Ausonia'), (r'\bcamus\b', 'Bº Camus'),
    (r'jardin policial', 'Bº Jardín Policial'), (r'udap', 'Bº UDAP 2'), (r'\batsa\b', 'Bº ATSA IV'), (r'huazihul', 'Bº Huazihul'),
    (r'2 de agosto', 'Bº Jardín 2 de Agosto'), (r'\bcgt\b', 'Bº CGT'), 
    (r'terrazas al oeste', 'Terrazas al Oeste'), (r'el remanso', 'El Remanso'), (r'condominio village', 'Condominio Village'),
    (r'medalla milagrosa', 'zona Medalla Milagrosa'), (r'(barrio|b[o°º]?\.?) ?(la )?cabana', 'Bº La Cabaña'), (r'del bono|del boni', 'Bº Del Bono'),
]

def barrio_de(h):
    # primero lo más confiable (barrio de la ficha, título, resumen); la descripción, al final
    for texto in (norm(' '.join([h.get('barrio') or '', h.get('title') or '', ' '.join((h.get('res') or {}).values())])), norm(h.get('desc'))):
        for pat, nom in BARRIOS:
            if re.search(pat, texto): return nom
    b = re.sub(r'^(barrio|b[°º]|bº)\s*', '', (h.get('barrio') or '').strip(), flags=re.I).strip(' ,.')
    if b and not re.search(r'country|consorcio|privado|residencial|rivadavia|capital|complejo', norm(b)): return 'Bº ' + b.title()
    return None

def titulo(h):
    tipo = 'Dúplex' if re.search(r'duplex', norm(h.get('title', ''))) else h['tipo']
    b = barrio_de(h)
    if b: return f'{tipo} en {b}'
    c = (h.get('calle') or '').strip()
    if c and len(c) < 32: return f"{tipo} en {c[0].upper() + c[1:].lower() if c.isupper() else c}"
    return f"{tipo} en {'Rivadavia' if h['zona'] == 'Rivadavia' else 'Capital oeste'}"
