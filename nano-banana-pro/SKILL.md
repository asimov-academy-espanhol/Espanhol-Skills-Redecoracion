---
name: nano-banana-pro
description: Genera y edita imágenes con la API Nano Banana Pro de Google (Gemini 3 Pro Image). Úsala cuando el usuario pida generar, crear, editar, modificar, cambiar, alterar o actualizar imágenes. Úsala también cuando el usuario mencione un archivo de imagen existente y pida modificarlo de cualquier forma (ej.: "modifica esta imagen", "cambia el fondo", "reemplaza X por Y"). Admite tanto texto→imagen como edición imagen→imagen, con resolución configurable (1K por defecto, 2K o 4K para alta resolución). NO leas primero el archivo de imagen: usa esta skill directamente con el parámetro --input-image.
source: https://github.com/garg-aayush/tutorials/tree/main/claude-skills/nano-banana-pro
---

# Generación y edición de imágenes con Nano Banana Pro

Genera imágenes nuevas o edita las existentes con la API Nano Banana Pro de Google (Gemini 3 Pro Image).

## Uso

Ejecuta el script con la ruta absoluta (NO entres antes a la carpeta de la skill):

**Generar una imagen nueva:**
```bash
uv run ~/.claude/skills/nano-banana-pro/scripts/generate_image.py --prompt "descripción de tu imagen" --filename "nombre-de-salida.png" [--resolution 1K|2K|4K] [--api-key CLAVE]
```

**Editar una imagen existente:**
```bash
uv run ~/.claude/skills/nano-banana-pro/scripts/generate_image.py --prompt "instrucciones de edición" --filename "nombre-de-salida.png" --input-image "ruta/de/entrada.png" [--resolution 1K|2K|4K] [--api-key CLAVE]
```

**Importante:** ejecútalo siempre desde el directorio de trabajo actual del usuario, para que las imágenes se guarden donde el usuario está trabajando y no en la carpeta de la skill.

## Opciones de resolución

La API de Gemini 3 Pro Image admite tres resoluciones (la K va en mayúscula):

- **1K** (por defecto): ~1024 px
- **2K**: ~2048 px
- **4K**: ~4096 px

Equivalencias entre lo que pide el usuario y el parámetro de la API:
- Sin mención de resolución → `1K`
- "baja resolución", "1080", "1080p", "1K" → `1K`
- "2K", "2048", "normal", "resolución media" → `2K`
- "alta resolución", "high-res", "hi-res", "4K", "ultra" → `4K`

## Clave de API

El script busca la clave de API en este orden:
1. El argumento `--api-key` (úsalo si el usuario dio la clave en el chat)
2. La variable de entorno `GEMINI_API_KEY`

Si no existe ninguna, el script termina con un mensaje de error.

## Generación del nombre de archivo

Genera los nombres de archivo con el patrón: `aaaa-mm-dd-hh-mm-ss-nombre.png`

**Formato:** `{timestamp}-{nombre-descriptivo}.png`
- Timestamp: fecha y hora actuales en el formato `aaaa-mm-dd-hh-mm-ss` (24 horas)
- Nombre: texto descriptivo en minúsculas, con guiones
- Mantén la parte descriptiva concisa (normalmente 1 a 5 palabras)
- Usa el contexto del prompt del usuario o de la conversación
- Si no está claro, usa un identificador aleatorio (ej.: `x9k2`, `a7b3`)

Ejemplos:
- Prompt "Un sereno jardín japonés" → `2025-11-23-14-23-05-jardin-japones.png`
- Prompt "atardecer sobre las montañas" → `2025-11-23-15-30-12-atardecer-montanas.png`
- Prompt "crea una imagen de un robot" → `2025-11-23-16-45-33-robot.png`
- Contexto poco claro → `2025-11-23-17-12-48-x9k2.png`

## Edición de imágenes

Cuando el usuario quiere modificar una imagen existente:
1. Comprueba si proporciona una ruta de imagen o menciona una imagen del directorio actual
2. Usa el parámetro `--input-image` con la ruta de la imagen de entrada
3. El prompt debe contener las instrucciones de edición (ej.: "haz el cielo más dramático", "quita a la persona", "cambia a estilo de caricatura")
4. Tareas de edición comunes: agregar o quitar elementos, cambiar el estilo, ajustar colores, desenfocar el fondo, etc.

## Manejo del prompt

**Para generar:** pasa la descripción de imagen del usuario tal cual a `--prompt`. Reformúlala solo si es claramente insuficiente.

**Para editar:** pasa las instrucciones de edición en `--prompt` (ej.: "agrega un arcoíris en el cielo", "hazlo parecer una pintura en acuarela")

Preserva la intención creativa del usuario en ambos casos.

## Salida

- Guarda el PNG en el directorio actual (o en la ruta indicada, si el nombre de archivo incluye un directorio)
- El script imprime la ruta completa de la imagen generada
- **No vuelvas a leer la imagen**: solo informa al usuario la ruta donde quedó guardada

## Ejemplos

**Generar una imagen nueva:**
```bash
uv run ~/.claude/skills/nano-banana-pro/scripts/generate_image.py --prompt "Un sereno jardín japonés con cerezos en flor" --filename "2025-11-23-14-23-05-jardin-japones.png" --resolution 4K
```

**Editar una imagen existente:**
```bash
uv run ~/.claude/skills/nano-banana-pro/scripts/generate_image.py --prompt "haz el cielo más dramático con nubes de tormenta" --filename "2025-11-23-14-25-30-cielo-dramatico.png" --input-image "foto-original.jpg" --resolution 2K
```
