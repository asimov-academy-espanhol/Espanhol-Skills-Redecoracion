# Skills de redecoración para Claude

Tres skills que trabajan juntas para redecorar ambientes a partir de una foto:

- **redecoracion**: genera mockups de redecoración a partir de la foto de una habitación (varios estilos a la vez).
- **nano-banana-pro**: motor de generación y edición de imágenes (Google Nano Banana Pro / Gemini). Lo usan las otras dos.
- **busqueda-productos**: búsqueda por imagen (Google Lens a través de SerpAPI) para descubrir **dónde comprar** los objetos de la escena, con tiendas de tu país.

## Cómo instalar

### Opción 1: pídeselo a Claude (la más fácil)

Clona el repositorio y pídele a Claude que lo instale:

```bash
git clone https://github.com/asimov-academy-espanhol/Espanhol-Skills-Redecoracion.git
```

Después, en Claude Code, basta con pedirlo:

> "Instala las skills que están en `~/Espanhol-Skills-Redecoracion` en mi Claude."

Claude copia las tres carpetas a `~/.claude/skills/` por ti.

### Opción 2: manual

Copia las tres carpetas al directorio de skills de Claude:

```bash
git clone https://github.com/asimov-academy-espanhol/Espanhol-Skills-Redecoracion.git
cp -r Espanhol-Skills-Redecoracion/nano-banana-pro     ~/.claude/skills/
cp -r Espanhol-Skills-Redecoracion/busqueda-productos  ~/.claude/skills/
cp -r Espanhol-Skills-Redecoracion/redecoracion        ~/.claude/skills/
```

Conserva los nombres de las carpetas: las skills se referencian entre sí por ruta.

## Requisitos previos

- [uv](https://docs.astral.sh/uv/) instalado (los scripts se ejecutan con `uv run`).
- Claves de API en el `.env` (o como variables de entorno). **El repositorio no incluye ninguna clave.**

| Variable | Para qué sirve | ¿Obligatoria? |
|---|---|---|
| `OPENROUTER_API_KEY` | generación de imágenes (por defecto) | una de las dos |
| `GEMINI_API_KEY` | generación de imágenes (alternativa) | una de las dos |
| `SERPAPI_API_KEY` | búsqueda de productos (dónde comprar) | solo para `busqueda-productos` |
| `IMGBB_API_KEY` | subida de imagen para la búsqueda (opcional) | no |

## Cómo usar

En Claude, basta con pedirlo en lenguaje natural, por ejemplo:

> "Redecora este cuarto como un estudio de grabación." (adjunta la foto)

Claude activa la skill **redecoracion**, genera los mockups y, si quieres, usa **busqueda-productos** para encontrar dónde comprar cada objeto.

### Tiendas y país

La búsqueda de productos funciona con tiendas de Latinoamérica (Mercado Libre, Amazon, Falabella, Sodimac, Homecenter, Liverpool, Coppel, Ripley, entre otras). Por defecto busca como si estuvieras en México (`--country mx`). Si estás en otro país, dile a Claude cuál es ("busca en Colombia") o pasa `--country co`, `--country cl`, `--country ar`, `--country pe` y así sucesivamente. Los resultados de tiendas de tu país aparecen primero.

> La búsqueda por imagen devuelve productos **parecidos**, no siempre el mismo. Los precios y la disponibilidad dependen de cada tienda.
