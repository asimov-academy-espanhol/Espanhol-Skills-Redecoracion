---
name: busqueda-productos
description: Búsqueda por imagen (Google Lens / reverse image search) para descubrir DÓNDE COMPRAR un producto. Úsala cuando el usuario envíe (o mencione) la foto o el recorte de un mueble, objeto de decoración, luminaria, etc. y quiera encontrar productos iguales o parecidos a la venta, con tienda, precio y enlace, en marketplaces y tiendas de Latinoamérica como Mercado Libre, Amazon, Falabella, Sodimac, Liverpool o Coppel. Complementa la skill de redecoración: después de generar un mockup, identifica y rastrea los productos de la escena para que el cliente los compre. Sube la imagen y consulta Google Lens mediante SerpApi.
---

# Skill de búsqueda de productos por imagen

Recibe la imagen de un producto (foto real, recorte o un mockup generado por la skill
**redecoracion**) y descubre **dónde comprar** ítems iguales o parecidos, devolviendo **tienda,
precio y enlace**, y dando prioridad a las tiendas del país del usuario y a los marketplaces de
Latinoamérica (Mercado Libre, Amazon, Falabella, Sodimac, Homecenter, Liverpool, Coppel, Ripley, IKEA, etc.).

Por debajo usa la **Google Lens API de SerpApi** (`engine=google_lens`). Como Google Lens solo
acepta imagen por **URL pública**, el script hace la **subida automática** de la imagen local antes
de buscar.

Responde siempre al usuario en español.

## Cuándo usar
- "¿Dónde compro este sofá, esta lámpara o esta alfombra?" + una foto.
- Después de aprobar un mockup de redecoración: rastrear los productos de la escena para el cliente.
- Encontrar alternativas más baratas de un ítem (búsqueda por similitud visual).

## Requisitos previos
- **Clave de SerpApi**: `SERPAPI_API_KEY` en el `.env` (o variable de entorno), o mediante `--api-key`.
  Créala en https://serpapi.com/manage-api-key (el plan gratuito da ≈ 100 búsquedas al mes).
- (Opcional) `IMGBB_API_KEY` para alojar la imagen en imgbb (más estable). Sin ella, el script
  usa hosts anónimos (catbox.moe → tmpfiles.org) automáticamente.

## Flujo (sigue este orden)

### 1. Obtener la imagen
- Si el usuario dio una ruta de archivo, úsala.
- Si **pegó la imagen en el chat** y no está en disco, extráela del transcript de la sesión
  (`.jsonl` en `~/.claude/projects/<proyecto>/`): toma el último bloque `type: "image"` con
  `source.data` en base64 y guárdalo en disco antes de buscar. (Misma técnica de la skill `redecoracion`.)

### 2. Saber en qué país busca el usuario
Las tiendas y los precios cambian de un país a otro. **Si el usuario todavía no dijo en qué país vive,
pregúntalo una sola vez** (por ejemplo: México, Colombia, Argentina, Chile, Perú...) y úsalo en todas las
búsquedas de la sesión mediante `--country` (código de 2 letras: `mx`, `co`, `ar`, `cl`, `pe`, `uy`, `ec`,
`bo`, `py`, `cr`, `pa`, `gt`, `do`, `ve`). Si no lo sabes y no quieres preguntar, el valor por defecto es `mx`.

### 3. Aislar UN producto por búsqueda (paso crítico de calidad)
Google Lens funciona **mucho mejor con un recorte cerrado de un solo ítem** que con la
foto de toda la habitación. Antes de buscar:
- **Lee la imagen (Read)** para identificar el ítem objetivo y estimar el cuadro que lo envuelve.
- Recorta con `--crop "izq,arriba,der,abajo"` (píxeles), O usa `--auto-crop` para dejar que Google
  detecte el objeto principal. Para varios ítems de la misma escena, haz **una búsqueda por ítem**.
- Si el usuario ya envió el recorte del producto, pasa directo al paso 4.

### 4. Buscar
```bash
uv run ~/.claude/skills/busqueda-productos/scripts/find_products.py \
  --input-image "<imagen-o-recorte>" \
  --output-dir "<carpeta>" \
  --query "<descripción corta del ítem: ej. 'sofá 3 plazas gris lino'>" \
  --country mx \
  --max 20
```
Opciones útiles:
- `--crop "120,340,680,720"`: recorta antes de subir (coords en píxeles que estimaste en el paso 3).
- `--auto-crop`: Google detecta el objeto principal por sí solo.
- `--only-shopping`: descarta blogs y Pinterest y muestra solo tiendas o ítems con precio.
- `--type products|visual_matches|exact_matches|all`: por defecto `visual_matches` (rico en tienda y precio).
- `--image-url "https://..."`: si la imagen ya está alojada (omite la subida).
- `--country` / `--hl`: por defecto `mx` / `es-419`. Cambia `--country` al país del usuario.

El `--query` ayuda mucho a desambiguar: describe siempre el ítem en pocas palabras, en español.

### 5. Presentar los resultados
El script guarda `resultados.json` y `resultados.md` en la `--output-dir` e imprime un resumen.
Muestra al usuario una **tabla compacta** (producto · tienda · precio · enlace), destacando las
tiendas de su país (marcadas con 📍/`[PAÍS]`), luego las de Latinoamérica (🛒/`[LATAM]`) y los ítems con precio.
Si viene vacío o malo, sugiere: un recorte más cerrado, `--auto-crop` o un `--query` mejor, y vuelve a intentar.

### 6. Buscar varios ítems de una escena (en paralelo)
Para rastrear una escena completa (sofá + luminaria + alfombra + cuadro), identifica cada ítem en el
paso 3 y lanza **una llamada por ítem EN PARALELO** (varios Agent/Bash en un solo mensaje),
cada una con su `--crop`/`--query` y una `--output-dir` propia (ej.: `busqueda/sofa`, `busqueda/alfombra`).
Después consolida todo en una única lista de compras.

## Integración con las otras skills
- **redecoracion** genera el mockup → **busqueda-productos** encuentra dónde comprar los ítems del mockup.
- Para el papel de "arquitecto": entrega al cliente el ambiente redecorado **+** la lista de compras
  con tiendas y precios reales.

## Notas
- La búsqueda por imagen devuelve **similares**, no siempre el producto exacto: deja eso claro al usuario.
- Los precios aparecen en la moneda de cada tienda (pesos mexicanos, colombianos, chilenos, soles, dólares...);
  no los conviertas ni los compares sin avisar.
- Los hosts de subida anónimos tienen imágenes temporales; eso no afecta la búsqueda (la URL solo necesita
  existir en el momento de la consulta).
- Costo: cada ejecución consume 1 búsqueda de la cuota de SerpApi.
