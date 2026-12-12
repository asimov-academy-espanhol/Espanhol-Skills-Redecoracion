# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "pillow",
#     "python-dotenv",
#     "requests",
# ]
# ///
"""
Búsqueda de productos por imagen (reverse image search) mediante Google Lens (SerpApi).

Entra con una imagen (foto o recorte de un producto, o un mockup de redecoración) y devuelve
DÓNDE COMPRAR productos iguales o parecidos, con nombre de la tienda, precio y enlace, dando prioridad a
los marketplaces y tiendas de Latinoamérica (Mercado Libre, Amazon, Falabella, Sodimac, etc.) y, dentro
de ellos, a las tiendas del país elegido con --country.

CÓMO FUNCIONA
-------------
1. La imagen local se sube a un host público (Google Lens solo acepta URL de imagen).
   Hosts admitidos (sin necesidad de clave): catbox.moe y tmpfiles.org. Con IMGBB_API_KEY,
   usa imgbb (más estable). Si ya tienes la imagen en una URL pública, pasa --image-url.
2. Llama a la Google Lens API de SerpApi (engine=google_lens) con hl=es-419 y country=mx (por defecto).
3. Normaliza, elimina duplicados y ORDENA los resultados (primero tiendas de tu país, luego marketplaces
   de Latinoamérica, y los ítems con precio antes que los demás).
4. Guarda resultados.json + resultados.md en --output-dir e imprime una tabla en la terminal.

USO
---
    uv run find_products.py --input-image recorte_sofa.png --output-dir ./busqueda \
        --query "sofá 3 plazas gris" --country mx --max 20

    # recortar solo el producto antes de buscar (coords en píxeles: izq,arriba,der,abajo):
    uv run find_products.py --input-image mockup.png --crop "120,340,680,720" ...

    # imagen ya alojada:
    uv run find_products.py --image-url "https://.../sofa.jpg" ...

CLAVE
-----
SERPAPI_API_KEY en el .env / variable de entorno, o --api-key. (Plan gratuito de SerpApi:
~100 búsquedas al mes.) Créala en https://serpapi.com/manage-api-key.
"""
import argparse
import json
import os
import re
import sys
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv

load_dotenv()

SERPAPI_ENDPOINT = "https://serpapi.com/search.json"

# Marketplaces y tiendas de Latinoamérica priorizados en el orden (peso mayor = aparece antes).
# Se busca el nombre dentro del nombre de la tienda y del enlace, en minúsculas.
LATAM_STORES = {
    "mercadolibre": 100, "mercado libre": 100, "amazon": 95,
    "falabella": 92, "sodimac": 92, "homecenter": 90, "homedepot": 90, "promart": 88,
    "liverpool": 90, "coppel": 88, "ripley": 88, "ikea": 88, "paris.cl": 86,
    "easy.cl": 84, "easy.com.ar": 84, "easy.com.co": 84, "casaideas": 82,
    "walmart": 80, "elektra": 80, "oechsle": 80, "exito": 80, "alkosto": 78,
    "carrefour": 78, "tottus": 76, "dafiti": 70, "shopee": 70, "aliexpress": 70,
    "shein": 68, "temu": 66,
}

# Dominios de cada país (para subir las tiendas locales). Código de país de 2 letras (--country).
COUNTRY_DOMAINS = {
    "mx": (".com.mx", ".mx"), "co": (".com.co", ".co"), "ar": (".com.ar", ".ar"),
    "cl": (".cl",), "pe": (".com.pe", ".pe"), "uy": (".com.uy", ".uy"),
    "ec": (".com.ec", ".ec"), "bo": (".com.bo", ".bo"), "py": (".com.py", ".py"),
    "cr": (".co.cr", ".cr"), "pa": (".com.pa", ".pa"), "gt": (".com.gt", ".gt"),
    "do": (".com.do", ".do"), "ve": (".com.ve", ".ve"), "es": (".es",),
}
LOCAL_BOOST = 20  # puntos extra para una tienda cuyo dominio es del país elegido


def log(msg):
    print(msg, file=sys.stderr)


# ---------------------------------------------------------------- hosts de subida
def upload_catbox(path):
    with open(path, "rb") as f:
        r = requests.post(
            "https://catbox.moe/user/api.php",
            data={"reqtype": "fileupload"},
            files={"fileToUpload": (os.path.basename(path), f)},
            timeout=120,
        )
    r.raise_for_status()
    url = r.text.strip()
    if not url.startswith("http"):
        raise RuntimeError(f"catbox respuesta inesperada: {url[:200]}")
    return url


def upload_tmpfiles(path):
    with open(path, "rb") as f:
        r = requests.post(
            "https://tmpfiles.org/api/v1/upload",
            files={"file": (os.path.basename(path), f)},
            timeout=120,
        )
    r.raise_for_status()
    url = r.json()["data"]["url"]
    # convierte página de preview -> enlace directo: tmpfiles.org/123/x -> tmpfiles.org/dl/123/x
    return url.replace("tmpfiles.org/", "tmpfiles.org/dl/", 1)


def upload_imgbb(path, key):
    import base64
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    r = requests.post(
        "https://api.imgbb.com/1/upload",
        data={"key": key, "image": b64},
        timeout=120,
    )
    r.raise_for_status()
    return r.json()["data"]["url"]


def host_image(path, prefer=None):
    """Sube la imagen y devuelve una URL pública. Prueba los hosts en orden, con respaldo."""
    imgbb_key = os.environ.get("IMGBB_API_KEY")
    order = []
    if prefer:
        order.append(prefer)
    if imgbb_key:
        order.append("imgbb")
    order += ["catbox", "tmpfiles"]
    seen, ordered = set(), []
    for h in order:
        if h not in seen:
            seen.add(h); ordered.append(h)

    last_err = None
    for host in ordered:
        try:
            if host == "imgbb":
                if not imgbb_key:
                    continue
                url = upload_imgbb(path, imgbb_key)
            elif host == "catbox":
                url = upload_catbox(path)
            elif host == "tmpfiles":
                url = upload_tmpfiles(path)
            else:
                continue
            log(f"  imagen alojada en {host}: {url}")
            return url
        except Exception as e:  # prueba el siguiente host
            last_err = e
            log(f"  el host {host} falló: {e}")
    raise RuntimeError(f"No pude alojar la imagen en ningún host. Último error: {last_err}")


# ---------------------------------------------------------------- recorte
def crop_image(path, crop_spec, out_dir):
    from PIL import Image
    try:
        l, t, r, b = (int(x.strip()) for x in crop_spec.split(","))
    except Exception:
        raise SystemExit('ERROR: --crop debe ser "izq,arriba,der,abajo" en píxeles. Ej.: "120,340,680,720"')
    img = Image.open(path).convert("RGB")
    cropped = img.crop((l, t, r, b))
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "_recorte.png")
    cropped.save(out)
    log(f"  recorte guardado: {out} ({cropped.width}x{cropped.height})")
    return out


# ---------------------------------------------------------------- serpapi
def google_lens(image_url, api_key, search_type, country, hl, query, auto_crop):
    params = {
        "engine": "google_lens",
        "url": image_url,
        "type": search_type,
        "country": country,
        "hl": hl,
        "api_key": api_key,
    }
    if query:
        params["q"] = query
    if auto_crop:
        params["auto_crop"] = "true"
    r = requests.get(SERPAPI_ENDPOINT, params=params, timeout=180)
    if r.status_code != 200:
        raise RuntimeError(f"SerpApi HTTP {r.status_code}: {r.text[:400]}")
    data = r.json()
    if data.get("error"):
        raise RuntimeError(f"SerpApi error: {data['error']}")
    return data


def collect_matches(data):
    """Junta candidatos de las varias claves posibles de la respuesta."""
    out = []
    for key in ("products", "shopping_results", "exact_matches", "visual_matches"):
        for item in (data.get(key) or []):
            item = dict(item)
            item["_section"] = key
            out.append(item)
    return out


def store_weight(source, link):
    hay = f"{(source or '').lower()} {(link or '').lower()}"
    best = 0
    for needle, w in LATAM_STORES.items():
        if needle in hay:
            best = max(best, w)
    return best


def is_local(link, country):
    """True si el dominio del enlace es del país elegido (ej.: .com.mx para mx)."""
    country = (country or "").lower()
    parsed = urlparse(link or "")
    host = (parsed.hostname or "").lower()
    if any(host.endswith(sfx) for sfx in COUNTRY_DOMAINS.get(country, ())):
        return True
    # tiendas con un único dominio .com y el país en la ruta (ej.: falabella.com/falabella-cl/...)
    return bool(country) and re.search(rf"[-/]{re.escape(country)}(/|$)", parsed.path.lower()) is not None


def normalize(item, country=None):
    price = item.get("price")
    price_str, price_val = None, None
    if isinstance(price, dict):
        price_str = price.get("value")
        price_val = price.get("extracted_value")
    elif isinstance(price, (int, float, str)):
        price_str = str(price)
    link = item.get("link")
    source = item.get("source")
    if not source and link:
        source = urlparse(link).netloc.replace("www.", "")
    local = is_local(link, country)
    weight = store_weight(source, link)
    return {
        "title": item.get("title"),
        "source": source,
        "link": link,
        "price": price_str,
        "price_value": price_val,
        "in_stock": item.get("in_stock"),
        "condition": item.get("condition"),
        "rating": item.get("rating"),
        "reviews": item.get("reviews"),
        "thumbnail": item.get("thumbnail"),
        "section": item.get("_section"),
        "local": local,
        "_store_weight": weight,
        "_rank": weight + (LOCAL_BOOST if local else 0),
    }


def rank_and_dedupe(items, only_shopping, country=None):
    seen, uniq = set(), []
    for it in items:
        n = normalize(it, country)
        link = n["link"]
        if not link or link in seen:
            continue
        seen.add(link)
        uniq.append(n)
    if only_shopping:
        uniq = [n for n in uniq if n["_store_weight"] > 0 or n["price"]]
    # ordena: tienda del país y de Latinoamérica (peso) desc, luego con precio, luego con valoración
    uniq.sort(key=lambda n: (
        n["_rank"],
        1 if n["price"] else 0,
        n["reviews"] or 0,
    ), reverse=True)
    return uniq


# ---------------------------------------------------------------- salida
def write_markdown(results, out_path, image_url, query):
    lines = ["# Dónde comprar: resultados de la búsqueda por imagen", ""]
    if query:
        lines.append(f"**Búsqueda de texto:** {query}  ")
    lines.append(f"**Imagen buscada:** {image_url}  ")
    lines.append(f"**Total de resultados:** {len(results)}")
    lines.append("")
    lines.append("| # | Producto | Tienda | Precio | Enlace |")
    lines.append("|---|----------|--------|--------|--------|")
    for i, n in enumerate(results, 1):
        title = (n["title"] or "—").replace("|", "\\|")[:80]
        store = (n["source"] or "—").replace("|", "\\|")
        flag = " 📍" if n["local"] else (" 🛒" if n["_store_weight"] > 0 else "")
        price = n["price"] or "—"
        link = n["link"] or ""
        lines.append(f"| {i} | {title} | {store}{flag} | {price} | [abrir]({link}) |")
    lines.append("")
    lines.append("📍 = tienda de tu país · 🛒 = tienda conocida de Latinoamérica")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    # En Windows la consola puede no ser UTF-8; así no fallan las tildes ni los títulos de las tiendas.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    p = argparse.ArgumentParser(description="Busca productos por imagen mediante Google Lens (SerpApi)")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--input-image", help="Ruta de la imagen local que se va a buscar")
    src.add_argument("--image-url", help="URL pública de una imagen ya alojada")
    p.add_argument("--output-dir", default=".", help="Carpeta donde guardar resultados.json/.md")
    p.add_argument("--query", "-q", default=None, help="Texto opcional para afinar (ej.: 'sofá gris 3 plazas')")
    p.add_argument("--crop", default=None, help='Recortar antes de buscar: "izq,arriba,der,abajo" en píxeles')
    p.add_argument("--type", default="visual_matches",
                   choices=["visual_matches", "products", "exact_matches", "all"],
                   help="Tipo de búsqueda de Google Lens (por defecto: visual_matches)")
    p.add_argument("--country", default="mx",
                   help="Código del país, 2 letras: mx, co, ar, cl, pe, uy, ec... (por defecto: mx)")
    p.add_argument("--hl", default="es-419", help="Idioma (por defecto: es-419, español latinoamericano)")
    p.add_argument("--max", type=int, default=20, help="Máx. de resultados (por defecto: 20)")
    p.add_argument("--only-shopping", action="store_true",
                   help="Solo ítems de tiendas conocidas o con precio")
    p.add_argument("--auto-crop", action="store_true",
                   help="Deja que Google detecte automáticamente el objeto principal")
    p.add_argument("--upload-host", default=None, choices=["catbox", "tmpfiles", "imgbb"],
                   help="Forzar el host de subida (por defecto: prueba imgbb→catbox→tmpfiles)")
    p.add_argument("--api-key", default=None, help="Sobrescribe SERPAPI_API_KEY")
    args = p.parse_args()
    args.country = args.country.strip().lower()

    api_key = args.api_key or os.environ.get("SERPAPI_API_KEY")
    if not api_key:
        print("ERROR: define SERPAPI_API_KEY (.env/env) o pasa --api-key. "
              "Créala en https://serpapi.com/manage-api-key", file=sys.stderr)
        sys.exit(1)

    os.makedirs(args.output_dir, exist_ok=True)

    # 1) obtener la URL pública de la imagen
    if args.image_url:
        image_url = args.image_url
    else:
        if not os.path.isfile(args.input_image):
            print(f"ERROR: imagen no encontrada: {args.input_image}", file=sys.stderr)
            sys.exit(1)
        path = args.input_image
        if args.crop:
            path = crop_image(path, args.crop, args.output_dir)
        log("Alojando la imagen...")
        try:
            image_url = host_image(path, prefer=args.upload_host)
        except Exception as e:
            print(f"ERROR: {e}", file=sys.stderr)
            sys.exit(1)

    # 2) buscar
    log(f"Buscando en Google Lens (type={args.type}, country={args.country})...")
    try:
        data = google_lens(image_url, api_key, args.type, args.country, args.hl,
                            args.query, args.auto_crop)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    matches = collect_matches(data)
    # respaldo: si pidió products/exact y vino vacío, prueba visual_matches
    if not matches and args.type != "visual_matches":
        log("Sin resultados de ese tipo; probando visual_matches...")
        try:
            data = google_lens(image_url, api_key, "visual_matches", args.country,
                               args.hl, args.query, args.auto_crop)
            matches = collect_matches(data)
        except Exception:
            pass

    results = rank_and_dedupe(matches, args.only_shopping, args.country)[: args.max]

    if not results:
        print("No se encontró ningún resultado. Prueba un recorte más cerrado del producto "
              "(--crop), usa --auto-crop o agrega --query.", file=sys.stderr)

    # 3) guardar
    json_path = os.path.join(args.output_dir, "resultados.json")
    md_path = os.path.join(args.output_dir, "resultados.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"image_url": image_url, "query": args.query, "country": args.country,
                   "count": len(results), "results": results}, f,
                  ensure_ascii=False, indent=2)
    write_markdown(results, md_path, image_url, args.query)

    # 4) imprimir un resumen en stdout (el agente lee esto)
    print(f"\n{len(results)} resultado(s), imagen: {image_url}")
    print(f"JSON: {json_path}\nMarkdown: {md_path}\n")
    for i, n in enumerate(results, 1):
        flag = " [PAÍS]" if n["local"] else (" [LATAM]" if n["_store_weight"] > 0 else "")
        price = f" · {n['price']}" if n["price"] else ""
        print(f"{i}. {n['source']}{flag}{price}\n   {n['title']}\n   {n['link']}")


if __name__ == "__main__":
    main()
