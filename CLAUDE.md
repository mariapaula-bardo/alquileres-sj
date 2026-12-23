# Alquileres San Juan: actualización diaria

Página: `docs/` servida por GitHub Pages desde la rama main. Se actualiza sola con cada push.
Criterios: casa o depto, 2+ dormitorios, 2+ baños, en Rivadavia o en Capital al oeste de la calle
Paula Albarracín de Sarmiento (hacia Rivadavia). Nada del lado del centro.

## Pasos (gastar lo mínimo: no revisar lo que ya está)
1. `pip install pillow` si falta. `python3 actualizar.py`. Leer `salida/resumen.json`.
   Si el script corta con ERROR: no commitear nada, explicar el error y terminar.
2. Si `candidatos` = 0 y `fotos_a_revisar` está vacío: ir directo al paso 5.
3. Por cada candidato de `salida/candidatos.json`: mirar su hoja `salida/hojas/ID.jpg` (las fotos tienen que ser
   de la propiedad o placas del aviso; nada ofensivo ni ajeno) y leer su descripción.
   - Comparar con `posible_duplicado` y con la lista `parecidas` (descripción, m², precio, barrio). Si es la misma
     casa publicada por otra inmobiliaria → `duplicado` hacia esa ficha. Si no, aceptar.
   - Si `zona_dudosa`: decidir por calle/barrio. Del lado del centro → rechazar.
     Barrios del lado oeste (entran): Del Bono, Bancario, Ausonia, Jardín Municipal, Tulum, Cooperarq.
     Calles del lado oeste (entran): Hermógenes Ruiz, Pedro Echagüe, Juan Jufré, Meglioli y todo lo que queda entre
     Paula A. de Sarmiento y Rivadavia. Sin pin pero con calle o barrio conocido del lado oeste → aceptar.
     Del lado del centro (no entran): Las Acacias, SMATA, Mutual Banco SJ, Perito Moreno, Matías Zavalla, Haití, Falucho.
   - Si el texto muestra 1 dormitorio o 1 baño, uso comercial, venta o temporario → rechazar.
   - Mirar también las hojas de `fotos_a_revisar` (fichas existentes con fotos nuevas); si no sirven → `sacar_fotos`.
   - Para cada aceptado, escribir el resumen normalizado en `ajustes.ID.res`, leyendo la descripción completa:
     `{"amb": ..., "ext": ..., "eq": ..., "cond": ...}` (ambientes / exterior / equipamiento y confort / condiciones:
     precio si está en el texto, ajuste, garantías, mascotas, barrio). Frases cortas separadas por comas, en castellano
     rioplatense neutro, sin emojis ni mayúsculas sostenidas ni adjetivos de venta ("espectacular", "exclusiva").
     Solo lo que dice el aviso; omitir la clave si no hay nada. Ejemplo:
     `{"amb": "Living-comedor, cocina, 3 dormitorios (suite con vestidor), 2 baños", "ext": "Jardín, pileta, cochera para 2",
       "eq": "Aires, alarma", "cond": "USD 2.000. 24 meses, ajuste cuatrimestral ICL, 2 garantes. Bº Ayres Village"}`
   - Revisar el título automático (`rec.tit`, formato "Casa en Bº Del Bono", "Depto en Palmares del Sol"): si quedó raro
     o genérico, corregirlo en `ajustes.ID.tit` con tipo + barrio o calle, sin adjetivos.
4. Escribir `decisiones.json` (formato en `aplicar.py`) y correr `python3 aplicar.py`.
5. `git add -A estado docs && git commit -m "Actualización AAAA-MM-DD" && git push origin HEAD:main` (la sesión arranca con HEAD desacoplado).
6. Resumen final corto en español: nuevas (título y precio), bajas, cambios de precio.

## Reglas
- No usar Mercado Libre (su robots.txt prohíbe agentes Claude). No tocar el botón "Ver teléfono" (captcha) ni
  formularios de contacto. No contactar a nadie.
- `salida/` no se commitea.
