---
name: redecoracion
description: Redecora ambientes a partir de una foto y genera 10 mockups variados de una sola vez. Úsala cuando el usuario envíe (o mencione) la foto de una habitación y quiera propuestas de redecoración, variaciones de estilo o mockups para clientes o arquitectos. Flujo ágil: analiza la foto, hace como máximo 1 pregunta de brief (si falta contexto) y luego genera 10 variaciones bien distintas, en complejidad (poco→mucho cambio), tonalidad (clara/media/oscura) y estilo, en paralelo mediante subagents. Conserva siempre el layout (paredes, ventanas, ángulo, personas) y cambia solo acabados, colores, objetos, iluminación y (en niveles altos) mobiliario. Usa la skill nano-banana-pro para generar las imágenes.
---

# Skill de redecoración de ambientes

Genera mockups de redecoración a partir de la foto de un ambiente real, aplicando estilos de
arquitectura y decoración. **El LAYOUT siempre se conserva** (paredes, posición y tamaño de
ventanas y puertas, ángulo y encuadre de la cámara, y la persona). Lo que la IA puede tocar depende del
**nivel de complejidad** elegido con el usuario. Las imágenes las genera la skill **nano-banana-pro** y
se guardan con numeración de versión para permitir iterar.

Responde siempre al usuario en español.

## Niveles de complejidad (operaciones permitidas)
- **Ligero** (`ligero`): pintar paredes; cambiar o agregar objetos, cuadros y plantas; cambiar o agregar
  iluminación (lámparas de mesa, luminarias, tiras LED). **Conserva todos los muebles.**
- **Medio** (`medio`): todo lo del Ligero + cambiar o agregar cortinas y persianas (en las aberturas existentes) +
  instalar o cambiar revestimientos de superficie (panel, papel tapiz, piso). **Conserva los muebles.**
- **Agresivo** (`agresivo`): todo lo del Medio + **agregar y quitar o cambiar mobiliario** (fijo o móvil).
- **Reforma** (`reforma`): único nivel que permite obra estructural, y SOLO la pedida de forma explícita (ver más abajo).
- **En cualquier nivel** está PROHIBIDO tocar el layout: mover, crear o quitar paredes, y mover,
  redimensionar o cambiar de lugar ventanas y puertas.

## Estructura de carpetas del proyecto (úsala SIEMPRE)
Al empezar un proyecto, crea UNA carpeta de trabajo y **quédate solo en ella**. Convención:
```
~/redecoracion/<slug-del-proyecto>/   ← raíz del proyecto (--output-dir apunta aquí)
├── _original.<ext>                   ← foto original
├── manifest.json                     ← historial de TODAS las versiones (numeración global)
├── exploracion/                      ← versiones iniciales (lotes de 10)  [--subdir exploracion]
│   ├── v01-japandi.png ...
├── ediciones/                        ← reiteraciones sobre una versión    [--subdir ediciones]
│   ├── v11-contemporaneo.png ...
├── aprobado/                         ← escenario final aprobado (Pro/2K-4K)
│   └── final-<estilo>.png
└── productos/                        ← objetos aislados en fondo blanco para buscar dónde comprar
    ├── producto-01-*.png ... + products.json
```
- `--output-dir` = **raíz del proyecto** (el `manifest.json` y el `_plan.json` quedan aquí).
- `--subdir` = la fase: `exploracion` (por defecto), `ediciones`, etc. La numeración `vNN` es **global** al
  proyecto (continúa entre fases); el `manifest.json` guarda `parent_version` para seguir el linaje.
- Slug del proyecto: derívalo de la habitación o del objetivo (ej.: `cuarto-estudio`, `sala-cliente-juan`).

## Flujo (sigue este orden)

### 1. Crear el proyecto y obtener la foto
- Define la raíz `~/redecoracion/<slug>/` y trabaja solo dentro de ella.
- Si el usuario dio una ruta de archivo, úsala como entrada (cópiala o derívala a la raíz si quieres).
- Si el usuario **pegó la imagen en el chat** y no está en disco, extráela del transcript
  de la sesión (archivo `.jsonl` en `~/.claude/projects/<proyecto>/`): busca el último bloque
  `type: "image"` con `source.data` en base64 y guárdalo en `<raíz>/_original.<ext>`.
- Confirma visualmente (Read) que es la foto correcta antes de continuar.

### 2. Análisis rápido + brief (como máximo 1 pregunta): sé ÁGIL
- Mira la foto (Read) rápidamente: lectura **interna**, SIN diagnóstico largo en el chat.
- Si el usuario **ya dio un brief** (qué habitación es + qué espera), úsalo y pasa directo al paso 3.
- Si falta, haz **UNA sola pregunta corta** (AskUserQuestion, 1 pregunta): "¿Qué habitación es esta y
  qué esperas de ella?", con 3-4 opciones comunes + Otro.
- **NO** preguntes nivel, tonalidad, paleta ni estilo: la variedad la defines TÚ en el paso 3.

### 3. Armar 10 combos MUY VARIADOS y generar los 10 EN PARALELO
Con el brief, **elige tú 10 combinaciones deliberadamente distintas**. Varía a propósito:
- **Complejidad** (`level`): mezcla `ligero`, `medio` y `agresivo` (de poco a mucho cambio).
- **Tonalidad**: incluye versiones claras/neutras, medias y oscuras.
- **Estilos**: 10 estilos distintos del catálogo, que cubran direcciones diferentes (`--list` muestra todos).

**(a) Planificar** con `--combos` (10 ítems en un JSON; cada ítem se vuelve 1 imagen):
```bash
uv run ~/.claude/skills/redecoracion/scripts/redecorate.py --plan \
  --input-image "<raíz>/_original.<ext>" --output-dir "<raíz>" --subdir exploracion --resolution 1K \
  --room "<habitación>" --objective "<lo que el usuario espera>" \
  --notes "<elementos fijos que conservar EN ESTA foto>" \
  --combos '[{"style":"japandi","level":"ligero","tonality":"claro"},{"style":"minimalismo-calido","level":"medio","tonality":"medio"},{"style":"industrial","level":"medio","tonality":"oscuro"}, ... 10 ítems ...]'
```
El comando imprime los índices (`[0]`..`[9]`).

**(b) Lanzar los 10 subagents EN PARALELO**: UN solo mensaje con **10 llamadas al Agent**,
cada una ejecutando solo un job (nada más que el comando):
```bash
uv run ~/.claude/skills/redecoracion/scripts/redecorate.py --run-job "<carpeta>/_plan.json" <índice>
```

**(c) Finalizar**:
```bash
uv run ~/.claude/skills/redecoracion/scripts/redecorate.py --finalize "<carpeta>/_plan.json"
```

- Resolución por defecto **1K** (rápido y barato; upscale o 2K/4K solo en la versión aprobada).
- La proporción se detecta y se fija automáticamente.
- **Siempre** pasa en `--notes` los elementos fijos críticos de la foto (ej.: "conservar a la
  segunda persona en la esquina", "mantener el panel LED de la derecha", "no hay ventana").

### 4. Mostrar las 10 en el chat
- Muestra (Read) las 10 imágenes **en el chat**, agrupadas por tonalidad (claras / medias / oscuras) o
  por complejidad, indicando el **estilo + nivel** de cada una y comentando brevemente la fidelidad.

### 5. Iterar sobre las versiones que le gustaron al usuario (fase de edición)
Cuando el usuario diga "me gustó la vX, pero cambia Y", itera usando esa versión como nueva
entrada (la salida pasa a ser la nueva entrada), guardando en la subcarpeta `ediciones/`:

```bash
uv run ~/.claude/skills/redecoracion/scripts/redecorate.py \
  --output-dir "<raíz>" --subdir ediciones \
  --base-version <X> --styles "<mismo-estilo>" \
  --notes "<qué cambiar: ej. iluminación más cálida, agregar alfombra>"
```
El `manifest.json` guarda `parent_version` para rastrear el linaje de las iteraciones.
(Para generar N variaciones nuevas a partir de la ORIGINAL en el mismo estilo, usa `--combos` con varios
ítems de ese estilo, `--subdir ediciones`, y `--input-image` apuntando a `_original`.)

### 6. Versión APROBADA → comparación y extracción de productos
Cuando el usuario **apruebe un escenario**:

**(a) Finaliza en alta calidad** (opcional, recomendado): regenera la versión aprobada en **Pro +
2K/4K** y guárdala en `aprobado/final-<estilo>.png` (usa `--base-version` de la aprobada o regenera con el
mismo prompt; `--provider openrouter --model google/gemini-3-pro-image-preview --resolution 2K`).

**(b) Compara original × aprobada y lista lo que se AGREGÓ.** Abre las dos (Read) y escribe en el
chat una lista **completa** de todo lo que entró en la escena: mobiliario, decoración, cortinas y persianas,
plantas y macetas, luminarias, alfombras, cuadros y arte, objetos de mesa y electrónicos, etc. Para cada ítem,
escribe un nombre corto + una descripción objetiva (tipo, color, material, forma): esa descripción se vuelve
el prompt del producto. **Pide la aprobación del usuario** sobre esa lista antes de generar.

**(c) Genera cada ítem aislado en FONDO BLANCO** (foto de producto para la búsqueda de compra), en paralelo:
```bash
uv run ~/.claude/skills/redecoracion/scripts/extract_products.py \
  --input-image "<raíz>/aprobado/final-<estilo>.png" \
  --output-dir "<raíz>/productos" \
  --items '[{"name":"Escritorio en L","desc":"escritorio en L de madera de nogal con estructura de metal negro"},{"name":"Silla de oficina","desc":"silla ergonómica negra con respaldo de malla"}, ...]'
```
Genera `producto-NN-*.png` (fondo blanco, 1:1) + `productos/products.json`. El `extract_products.py`
**siempre corre los ítems EN PARALELO** (y en baja resolución por defecto: 1K). Muestra los recortes en el chat.

**(d) Busca dónde comprar.** Antes de buscar, **pregunta en qué país vive el usuario** (si todavía no lo dijo)
para pasar el `--country` correcto a la skill de búsqueda. Para cada producto generado, activa la skill
**busqueda-productos** (Google Lens vía SerpAPI) pasando la imagen en fondo blanco, para obtener
tiendas, precios y enlaces (Mercado Libre, Amazon, Falabella, Sodimac, Liverpool, Coppel...).

## Reglas importantes
- **Sé ágil**: como máximo **1 pregunta** (brief), y solo si el usuario no dio el contexto.
  Sin diagnóstico largo, sin preguntar nivel, tonalidad, paleta ni estilo.
- **Tú** defines la variedad: **siempre 10 combos** bien distintos (complejidad + tonalidad +
  estilo), generados **en paralelo mediante subagents** (paso 3) y mostrados en el chat (paso 4).
- **La CÁMARA es SIEMPRE fija**, en TODOS los niveles (incluso `reforma`): mismo ángulo, altura,
  distancia, zoom y encuadre de la foto original. Nunca gires, alejes, acerques ni reposiciones la cámara.
- **El LAYOUT es inmutable** en los niveles `ligero`/`medio`/`agresivo`: paredes y **posición y tamaño de
  ventanas y puertas**. El mobiliario solo cambia en `agresivo`. El nivel **`reforma`** es el ÚNICO que permite
  obra estructural, y SOLO la pedida de forma explícita (ej.: ventana→puerta de vidrio), manteniendo la cámara y la
  planta general. El preámbulo del script lo impone según el `--level` de cada combo.
- **Trabaja siempre dentro de la carpeta del proyecto** (`~/redecoracion/<slug>/`), con las subcarpetas
  `exploracion/`, `ediciones/`, `aprobado/`, `productos/`. No esparzas archivos fuera de ella.
- **Al aprobar un escenario** (paso 6): compáralo con la original, lista todo lo que se AGREGÓ,
  confirma con el usuario, genera cada ítem en **fondo blanco** (`extract_products.py`) y luego activa la
  skill **busqueda-productos** para encontrar dónde comprar.
- El punto más frágil es la **fidelidad del rostro** de las personas en la foto; avisa al usuario cuando
  el parecido varíe y, si es crítico, sugiere generar solo el ambiente.
- El catálogo de estilos vive en `styles.json` y es **ampliable**: agrega estilos nuevos
  con el mismo formato (`id`, `name`, `category`, `tonality`, `prompt`).

## Modelo y provider
- El generador admite dos backends, mediante `--provider`:
  - `openrouter` (**por defecto**): una clave da acceso a varios modelos. Requiere `OPENROUTER_API_KEY`.
    Modelos: `google/gemini-3-pro-image-preview` (Pro) o `google/gemini-3.1-flash-image-preview` (Flash, el predeterminado).
  - `gemini`: API de Google directa. Requiere `GEMINI_API_KEY`.
    Modelos: `gemini-3-pro-image-preview` (Pro) o `gemini-3.1-flash-image-preview` (Flash, el predeterminado).
- **Por defecto: Flash + 1K** (rápido y barato, ideal para generar 10 de una vez). Para la versión final
  aprobada, regenera en **Pro** (`--model google/gemini-3-pro-image-preview`) y 2K/4K.

## Requisitos previos
- Skill **nano-banana-pro** instalada (en `~/.claude/skills/nano-banana-pro/`).
- Clave del provider elegido en el `.env` (o variable de entorno): `OPENROUTER_API_KEY`
  (por defecto) y/o `GEMINI_API_KEY`.
