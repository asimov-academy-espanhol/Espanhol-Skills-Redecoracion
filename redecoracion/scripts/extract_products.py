# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""
Genera fotos de PRODUCTO AISLADO en FONDO BLANCO a partir de un escenario aprobado, para alimentar la
búsqueda inversa (skill busqueda-productos / SerpAPI Google Lens) y descubrir dónde comprar cada ítem.

Recibe la imagen aprobada + una lista de ítems (JSON) y genera, EN PARALELO, una foto estilo
e-commerce de cada ítem (fondo blanco, ítem centrado), guardando en <output-dir>/ y registrando
un products.json.

Uso:
    uv run extract_products.py \
        --input-image aprobado.png \
        --output-dir "<proyecto>/productos" \
        --items '[{"name":"Escritorio en L","desc":"escritorio en L de madera de nogal con estructura negra"}, ...]' \
        [--resolution 1K|2K] [--provider openrouter|gemini] [--model ...]
"""
import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import unicodedata

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
NANO_SCRIPT = os.path.expanduser(
    os.environ.get("NANO_BANANA_SCRIPT", "~/.claude/skills/nano-banana-pro/scripts/generate_image.py")
)

PROMPT_TMPL = (
    "Foto de PRODUCTO para catálogo de e-commerce. Muestra SOLO este ítem, aislado y completo: {desc}. "
    "Usa como referencia el mismo ítem que aparece en la imagen proporcionada (mismo tipo, color, material, "
    "forma y proporciones). FONDO BLANCO PURO (#FFFFFF), ítem centrado y totalmente dentro del "
    "encuadre, iluminación de estudio suave y uniforme, sombra de contacto sutil, SIN texto, SIN marca "
    "de agua, SIN personas y SIN ningún otro objeto o escenario. Estilo de foto de producto "
    "(Mercado Libre / Amazon / Falabella), nítida y realista."
)


def slug(s):
    # quita tildes y ñ para que el nombre del archivo sea seguro en cualquier sistema
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"[^\w\s-]", "", s.lower()).strip()
    return re.sub(r"[\s_]+", "-", s)[:40] or "item"


def gen_one(input_image, out_path, prompt, resolution, provider, model):
    cmd = ["uv", "run", NANO_SCRIPT, "--prompt", prompt, "--filename", out_path,
           "--resolution", resolution, "--aspect-ratio", "1:1",
           "--input-image", input_image, "--provider", provider]
    if model:
        cmd += ["--model", model]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode == 0 and os.path.isfile(out_path), proc.stderr.strip() or proc.stdout.strip()


def main():
    p = argparse.ArgumentParser(description="Genera fotos de producto aislado en fondo blanco")
    p.add_argument("--input-image", required=True, help="Escenario aprobado (referencia de los ítems)")
    p.add_argument("--output-dir", required=True, help="Carpeta de salida (ej.: <proyecto>/productos)")
    p.add_argument("--items", required=True, help="JSON (string o archivo): [{\"name\":..,\"desc\":..}]")
    p.add_argument("--resolution", default="1K", choices=["1K", "2K", "4K"])
    p.add_argument("--provider", default="openrouter", choices=["openrouter", "gemini"])
    p.add_argument("--model", default=None)
    args = p.parse_args()

    raw = args.items.strip()
    items = json.loads(raw) if raw.startswith("[") else json.load(open(raw, encoding="utf-8"))
    os.makedirs(args.output_dir, exist_ok=True)

    jobs = []
    for i, it in enumerate(items, 1):
        name = it.get("name") or it.get("desc", f"ítem {i}")
        desc = it.get("desc") or name
        out = os.path.join(args.output_dir, f"producto-{i:02d}-{slug(name)}.png")
        jobs.append({"i": i, "name": name, "desc": desc, "out": out,
                     "prompt": PROMPT_TMPL.format(desc=desc)})

    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(12, len(jobs))) as ex:
        futs = {ex.submit(gen_one, args.input_image, j["out"], j["prompt"],
                          args.resolution, args.provider, args.model): j for j in jobs}
        for fut in concurrent.futures.as_completed(futs):
            j = futs[fut]
            ok, msg = fut.result()
            results[j["i"]] = ok
            print(f"  [{'OK' if ok else 'FALLÓ'}] producto {j['i']:02d}: {j['name']}")
            if not ok:
                print(f"        {msg}", file=sys.stderr)

    catalog = [{"name": j["name"], "desc": j["desc"], "file": j["out"], "ok": results[j["i"]]}
               for j in jobs]
    with open(os.path.join(args.output_dir, "products.json"), "w", encoding="utf-8") as f:
        json.dump({"input_image": args.input_image, "products": catalog}, f, ensure_ascii=False, indent=2)

    ok_count = sum(1 for v in results.values() if v)
    print(f"\nConcluido: {ok_count}/{len(jobs)} productos en {args.output_dir}")
    print(f"Catálogo: {os.path.join(args.output_dir, 'products.json')}")


if __name__ == "__main__":
    main()
