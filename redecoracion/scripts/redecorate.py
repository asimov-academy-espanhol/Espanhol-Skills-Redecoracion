# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "pillow",
# ]
# ///
"""
Orquestador de la skill de redecoración.

Arma el prompt (preámbulo de preservación FUERTE + contexto + estilo), detecta y FIJA la
proporción de la foto, y genera las imágenes mediante la skill nano-banana-pro. Guarda con numeración
de versión (v01, v02, ...) y lo registra todo en manifest.json para permitir iterar.

MODOS DE USO
------------
1) Directo (genera todo de una vez, en paralelo con threads):
    uv run redecorate.py --input-image foto.jpg --output-dir ./proy \
        --styles japandi,industrial,mid-century,minimalista,dark-moody \
        --resolution 2K --tonality claro --palette "madera y verde" --density equilibrada

2) Mediante subagents (planificar -> correr cada job en un subagent -> finalizar):
    a. uv run redecorate.py --plan  --input-image foto.jpg --output-dir ./proy --styles a,b,c,d,e [contexto...]
       -> escribe ./proy/_plan.json con los jobs numerados (NO genera nada).
    b. para cada índice i (0..N-1), un subagent corre:
       uv run redecorate.py --run-job ./proy/_plan.json i
    c. uv run redecorate.py --finalize ./proy/_plan.json
       -> registra en manifest.json los jobs cuyas imágenes existen.

3) Listar estilos:  uv run redecorate.py --list

4) Iterar sobre una versión:  --base-version N (usa la salida de esa versión como nueva entrada).
"""
import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

from PIL import Image

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(SCRIPT_DIR)
STYLES_PATH = os.path.join(SKILL_DIR, "styles.json")
NANO_SCRIPT = os.path.expanduser(
    os.environ.get("NANO_BANANA_SCRIPT",
                   "~/.claude/skills/nano-banana-pro/scripts/generate_image.py")
)

# Backend por defecto: OpenRouter (una sola clave da acceso a varios modelos). Requiere
# OPENROUTER_API_KEY. Para usar la API de Gemini directa: --provider gemini (requiere GEMINI_API_KEY).
DEFAULT_PROVIDER = "openrouter"
# Modelo por defecto: Nano Banana 2 (Gemini 3.1 Flash Image), rápido y barato. Para calidad y
# fidelidad máximas en una versión aprobada, cambia a la Pro con --model.
#   OpenRouter: google/gemini-3.1-flash-image-preview | google/gemini-3-pro-image-preview (Pro)
#   Gemini    : gemini-3.1-flash-image-preview        | gemini-3-pro-image-preview (Pro)
DEFAULT_MODEL = {
    "openrouter": "google/gemini-3.1-flash-image-preview",
    "gemini": "gemini-3.1-flash-image-preview",
}

SUPPORTED_ASPECTS = {
    "1:1": 1 / 1, "2:3": 2 / 3, "3:2": 3 / 2, "3:4": 3 / 4, "4:3": 4 / 3,
    "4:5": 4 / 5, "5:4": 5 / 4, "9:16": 9 / 16, "16:9": 16 / 9, "21:9": 21 / 9,
}

# Bloqueo de layout: INVIOLABLE en TODOS los niveles. Lo que varía entre niveles es solo el conjunto de
# operaciones permitidas (ver LEVELS/OP_CLAUSES). La arquitectura y el encuadre nunca cambian.
PREAMBLE_INTRO = (
    "INSTRUCCIÓN DE EDICIÓN: vas a REDECORAR un ambiente real a partir de esta fotografía, "
    "respetando estrictamente los límites siguientes."
)

# Bloqueo de cámara: ABSOLUTO, vale para TODOS los niveles (incluso reforma). La cámara es fija.
CAMERA_LOCK = (
    " BLOQUEO DE CÁMARA (regla absoluta, vale para TODOS los niveles, incluso reforma): la cámara es "
    "FIJA. Mantén EXACTAMENTE el mismo ángulo, altura, distancia, lente, zoom y encuadre de la "
    "foto original: la MISMA porción de la habitación visible y la MISMA perspectiva de las paredes, del techo y "
    "del piso. NO gires, NO alejes, NO acerques, NO endereces, NO nivelees y NO reposiciones la "
    "cámara. Es como si la nueva foto se tomara desde el mismísimo trípode, en el mismo instante."
)

LAYOUT_LOCK = (
    " REGLA INVIOLABLE (vale para cualquier nivel): el LAYOUT y la ARQUITECTURA NO pueden cambiar de "
    "ninguna manera: no muevas, crees, quites ni redimensiones paredes, divisiones, columnas, techo o "
    "piso; no muevas, redimensiones, crees ni quites VENTANAS y PUERTAS: cada abertura permanece en el "
    "MISMO lugar, tamaño y forma. No cambies el ángulo, la distancia, el zoom ni el encuadre de la "
    "cámara. No alteres a la PERSONA (rostro, cabello, barba, expresión, ropa y logos, pose) ni el "
    "micrófono de solapa. El punto de vista y la estructura son exactamente los de la foto original."
)

# Bloqueo relajado: se usa SOLO en el nivel 'reforma'. Permite obra estructural solicitada, pero preserva
# el encuadre y la planta general, para que el resultado siga siendo la MISMA habitación, desde el mismo punto.
LAYOUT_LOCK_REFORMA = (
    " REGLA DE ENCUADRE (nivel reforma): mantén el MISMO punto de vista, ángulo y "
    "encuadre de la cámara y las DIMENSIONES y proporciones generales de la habitación (misma forma de planta, "
    "misma perspectiva, mismas paredes principales en las mismas posiciones). PUEDES ejecutar las "
    "modificaciones ESTRUCTURALES pedidas de forma explícita en el contexto (ej.: transformar la ventana en puerta "
    "de vidrio/balcón), pero NO inventes cambios estructurales no solicitados y NO reposiciones las "
    "paredes ni el punto de vista. El resultado debe ser claramente la MISMA habitación, reformada."
)

# Cada operación que la IA puede tener permiso de hacer.
OP_CLAUSES = {
    "paint": "pintar o repintar las paredes y superficies existentes (color y acabado)",
    "decor": "cambiar y agregar objetos decorativos, cuadros, plantas y macetas",
    "lighting": "cambiar y agregar iluminación (lámparas de mesa, luminarias, tiras LED, spots), ajustando color e intensidad",
    "curtains": "cambiar o agregar cortinas y persianas en las aberturas que YA existen (sin crear ventanas nuevas)",
    "fixtures": "instalar o cambiar revestimientos y acabados de superficie fijos (ej.: panel con listones, papel tapiz, revestimiento de piso), SIN cambiar la estructura",
    "furniture": "agregar mobiliario nuevo (fijo o móvil) y quitar o cambiar el mobiliario actual",
    "structure": "realizar las modificaciones ESTRUCTURALES pedidas de forma explícita en el contexto "
                 "(ej.: transformar una ventana en puerta de vidrio/balcón, abrir un vano, crear un "
                 "nicho), manteniendo el mismo punto de vista de la cámara y las dimensiones generales de la habitación",
}

# Niveles de complejidad -> operaciones permitidas.
# 'reforma' es el único que afloja el bloqueo de layout (permite obra estructural solicitada).
LEVELS = {
    "ligero":   ["paint", "decor", "lighting"],
    "medio":    ["paint", "decor", "lighting", "curtains", "fixtures"],
    "agresivo": ["paint", "decor", "lighting", "curtains", "fixtures", "furniture"],
    "reforma":  ["paint", "decor", "lighting", "curtains", "fixtures", "furniture", "structure"],
}


def build_permissions(level, ops_override=None):
    ops = ops_override or LEVELS.get(level, LEVELS["ligero"])
    allowed = "; ".join(OP_CLAUSES[o] for o in ops if o in OP_CLAUSES)
    txt = f" PUEDES (nivel '{level}'): {allowed}."
    if "furniture" not in ops:
        txt += (" Mantén TODOS los muebles y equipos existentes exactamente donde están (mesa, "
                "escritorio, monitor, laptop, teclado, mouse, luminarias, macetas): no muevas, cambies, "
                "agregues ni quites muebles o electrónicos.")
    else:
        txt += (" Puedes agregar, quitar o cambiar muebles libremente, siempre que respetes la "
                "REGLA INVIOLABLE de layout y arquitectura y mantengas coherencia con la persona y los "
                "equipos que usa en primer plano.")
    return ops, txt

TONALITY_HINT = {
    "claro": "Usa una tonalidad general CLARA y luminosa.",
    "medio": "Usa una tonalidad general MEDIA y equilibrada.",
    "oscuro": "Usa una tonalidad general OSCURA e íntima.",
}

DENSITY_HINT = {
    "minimalista": "Composición MINIMALISTA: pocos objetos, superficies limpias, bastante espacio vacío.",
    "equilibrada": "Composición equilibrada: ni vacía ni sobrecargada.",
    "completa": "Composición COMPLETA y rica: muchas capas, varios objetos decorativos, ambiente lleno y acogedor.",
}


def load_styles():
    with open(STYLES_PATH, "r", encoding="utf-8") as f:
        return {s["id"]: s for s in json.load(f)["styles"]}


def detect_aspect_ratio(image_path):
    with Image.open(image_path) as im:
        w, h = im.size
    ratio = w / h
    return min(SUPPORTED_ASPECTS.items(), key=lambda kv: abs(kv[1] - ratio))[0]


def manifest_path(output_dir):
    return os.path.join(output_dir, "manifest.json")


def load_manifest(output_dir):
    p = manifest_path(output_dir)
    if os.path.isfile(p):
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"entries": []}


def save_manifest(output_dir, manifest):
    with open(manifest_path(output_dir), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)


def next_version(manifest):
    return 1 if not manifest["entries"] else max(e["version"] for e in manifest["entries"]) + 1


def build_prompt(style, ctx):
    ops, permissions = build_permissions(ctx.get("level", "ligero"))

    bits = []
    if ctx.get("room"):
        bits.append(f"Tipo de ambiente: {ctx['room']}.")
    if ctx.get("objective"):
        bits.append(f"Objetivo del ambiente: {ctx['objective']}.")
    if ctx.get("palette"):
        bits.append(f"Paleta de colores deseada: {ctx['palette']}.")
    if ctx.get("tonality") in TONALITY_HINT:
        bits.append(TONALITY_HINT[ctx["tonality"]])
    if ctx.get("density") in DENSITY_HINT:
        bits.append(DENSITY_HINT[ctx["density"]])
    if ctx.get("notes"):
        bits.append(f"Observaciones adicionales: {ctx['notes']}.")
    context = (" CONTEXTO: " + " ".join(bits)) if bits else ""

    if "furniture" in ops:
        style_block = (
            " DIRECCIÓN DE ESTILO: lleva el ambiente hacia el estilo siguiente usando las operaciones "
            "permitidas arriba (incluso cambiar o agregar muebles), respetando siempre la REGLA "
            f"INVIOLABLE de layout y arquitectura. Estilo: {style['prompt']}"
        )
    else:
        style_block = (
            " DIRECCIÓN DE ESTILO: acerca la decoración al estilo siguiente aplicándolo SOLO mediante las "
            "operaciones permitidas arriba. Usa la descripción como inspiración de PALETA, MATERIALES y "
            "AMBIENTE; NO insertes los muebles citados si no existen en la foto y NO muevas los muebles "
            f"existentes. Estilo: {style['prompt']}"
        )
    lock = LAYOUT_LOCK_REFORMA if ctx.get("level") == "reforma" else LAYOUT_LOCK
    return f"{PREAMBLE_INTRO}{CAMERA_LOCK}{lock}{permissions}{context}{style_block}"


def build_jobs(output_dir, chosen_styles, ctx, start_version):
    jobs = []
    ver = start_version
    for s in chosen_styles:
        jobs.append({
            "version": ver, "style": s["id"], "style_name": s["name"],
            "out_path": os.path.join(output_dir, f"v{ver:02d}-{s['id']}.png"),
            "prompt": build_prompt(s, ctx), "ctx": ctx,
        })
        ver += 1
    return jobs


# Campos que un combo puede sobrescribir por job.
COMBO_FIELDS = ("level", "tonality", "palette", "density", "notes", "room", "objective")


def build_jobs_from_combos(output_dir, combos, base_ctx, styles, start_version):
    """combos: lista de dicts con al menos 'style' y, opcionalmente, level/tonality/palette/etc.
    Cada job tiene su PROPIO contexto (variación de nivel/tonalidad/estilo por imagen)."""
    jobs = []
    ver = start_version
    for c in combos:
        s = styles.get(c.get("style"))
        if not s:
            print(f"AVISO: estilo desconocido ignorado en el combo: {c.get('style')}", file=sys.stderr)
            continue
        ctx = dict(base_ctx)
        for k in COMBO_FIELDS:
            if c.get(k) is not None:
                ctx[k] = c[k]
        jobs.append({
            "version": ver, "style": s["id"], "style_name": s["name"],
            "out_path": os.path.join(output_dir, f"v{ver:02d}-{s['id']}.png"),
            "prompt": build_prompt(s, ctx), "ctx": ctx,
        })
        ver += 1
    return jobs


def generate_one(input_image, out_path, resolution, aspect, prompt, model, provider):
    cmd = [
        "uv", "run", NANO_SCRIPT,
        "--prompt", prompt,
        "--filename", out_path,
        "--resolution", resolution,
        "--aspect-ratio", aspect,
        "--input-image", input_image,
        "--provider", provider,
        "--model", model,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    ok = proc.returncode == 0 and os.path.isfile(out_path)
    return ok, proc.stdout.strip(), proc.stderr.strip()


def resolve_styles(styles, styles_arg):
    if styles_arg.strip().lower() == "all":
        return list(styles.values())
    chosen = []
    for sid in [s.strip() for s in styles_arg.split(",") if s.strip()]:
        if sid in styles:
            chosen.append(styles[sid])
        else:
            print(f"AVISO: estilo desconocido ignorado: {sid}", file=sys.stderr)
    return chosen


def write_manifest_entries(output_dir, plan, results):
    """results: dict version -> ok(bool)."""
    manifest = load_manifest(output_dir)
    now = datetime.now(timezone.utc).isoformat()
    for j in plan["jobs"]:
        ctx = j.get("ctx", plan["context"])
        ok = results.get(j["version"], os.path.isfile(j["out_path"]))
        manifest["entries"].append({
            "version": j["version"], "style": j["style"], "style_name": j["style_name"],
            "out_path": j["out_path"], "input_image": plan["input_image"],
            "parent_version": plan.get("parent_version"),
            "resolution": plan["resolution"], "aspect_ratio": plan["aspect_ratio"],
            "provider": plan.get("provider"), "model": plan.get("model"),
            "room": ctx.get("room"), "objective": ctx.get("objective"),
            "tonality": ctx.get("tonality"), "palette": ctx.get("palette"),
            "density": ctx.get("density"), "level": ctx.get("level"), "notes": ctx.get("notes"),
            "prompt": j["prompt"], "ok": ok, "created_at": now,
        })
    save_manifest(output_dir, manifest)


def make_plan(args, styles):
    os.makedirs(args.output_dir, exist_ok=True)
    manifest = load_manifest(args.output_dir)

    input_image = args.input_image
    parent_version = None
    if args.base_version is not None:
        match = [e for e in manifest["entries"] if e["version"] == args.base_version]
        if not match:
            print(f"ERROR: versión base {args.base_version} no encontrada.", file=sys.stderr)
            sys.exit(1)
        input_image = match[-1]["out_path"]
        parent_version = args.base_version

    if not input_image or not os.path.isfile(input_image):
        print(f"ERROR: imagen de entrada no encontrada: {input_image}", file=sys.stderr)
        sys.exit(1)

    aspect = args.aspect_ratio or detect_aspect_ratio(input_image)
    base_ctx = {"room": args.room, "objective": args.objective, "tonality": args.tonality,
                "palette": args.palette, "density": args.density, "level": args.level,
                "notes": args.notes}

    dest_dir = os.path.join(args.output_dir, args.subdir) if args.subdir else args.output_dir
    if args.combos:
        raw = args.combos.strip()
        combos = json.loads(raw) if raw.startswith("[") else json.load(open(raw, encoding="utf-8"))
        jobs = build_jobs_from_combos(dest_dir, combos, base_ctx, styles, next_version(manifest))
    else:
        chosen = resolve_styles(styles, args.styles or "")
        if not chosen:
            print("ERROR: ningún estilo válido seleccionado.", file=sys.stderr)
            sys.exit(1)
        jobs = build_jobs(dest_dir, chosen, base_ctx, next_version(manifest))

    if not jobs:
        print("ERROR: ningún job válido para generar.", file=sys.stderr)
        sys.exit(1)
    ctx = base_ctx
    model = args.model or DEFAULT_MODEL[args.provider]
    return {
        "input_image": input_image, "output_dir": args.output_dir, "aspect_ratio": aspect,
        "resolution": args.resolution, "provider": args.provider, "model": model,
        "parent_version": parent_version, "context": ctx, "jobs": jobs,
    }


def main():
    p = argparse.ArgumentParser(description="Orquestador de redecoración (Nano Banana Pro)")
    p.add_argument("--input-image")
    p.add_argument("--output-dir", default="./redecoracion", help="Raíz del PROYECTO (el manifest queda aquí)")
    p.add_argument("--subdir", default="exploracion",
                   help="Subcarpeta de la fase donde guardar las imágenes (ej.: exploracion, ediciones, productos)")
    p.add_argument("--styles", help="IDs separados por coma (o 'all')")
    p.add_argument("--combos", help="JSON (string o archivo) con 1 combo por job: "
                                    "[{\"style\":id,\"level\":..,\"tonality\":..,\"palette\":..,\"notes\":..}]. "
                                    "Permite variar estilo/nivel/tonalidad por imagen. Tiene prioridad sobre --styles.")
    p.add_argument("--resolution", default="1K", choices=["1K", "2K", "4K"])
    p.add_argument("--aspect-ratio", default=None, help="Por defecto: se detecta de la foto")
    p.add_argument("--room", default=None)
    p.add_argument("--objective", default=None)
    p.add_argument("--tonality", default=None, choices=["claro", "medio", "oscuro"])
    p.add_argument("--palette", default=None)
    p.add_argument("--density", default=None, choices=["minimalista", "equilibrada", "completa"])
    p.add_argument("--level", default="ligero", choices=["ligero", "medio", "agresivo", "reforma"],
                   help="Nivel de complejidad (reforma = permite obra estructural solicitada)")
    p.add_argument("--notes", default=None)
    p.add_argument("--provider", default=DEFAULT_PROVIDER, choices=["openrouter", "gemini"],
                   help=f"Backend (por defecto: {DEFAULT_PROVIDER})")
    p.add_argument("--model", default=None,
                   help="ID del modelo (el valor por defecto depende del provider: Flash)")
    p.add_argument("--base-version", type=int, default=None)
    # Modos especiales (subagents):
    p.add_argument("--plan", action="store_true", help="Planifica y escribe _plan.json (no genera)")
    p.add_argument("--run-job", nargs=2, metavar=("PLAN", "INDEX"), help="Ejecuta 1 job del plan")
    p.add_argument("--finalize", metavar="PLAN", help="Registra en el manifest los jobs del plan")
    p.add_argument("--list", action="store_true")
    args = p.parse_args()

    styles = load_styles()

    if args.list:
        by_cat = {}
        for s in styles.values():
            by_cat.setdefault(s["category"], []).append(s)
        for cat in sorted(by_cat):
            print(f"\n## {cat}")
            for s in by_cat[cat]:
                print(f"  - {s['id']:<20} {s['name']} [{s['tonality']}]")
        return

    # --- Modo: ejecutar un job (subagent) ---
    if args.run_job:
        plan_path, idx = args.run_job[0], int(args.run_job[1])
        with open(plan_path, "r", encoding="utf-8") as f:
            plan = json.load(f)
        j = plan["jobs"][idx]
        provider = plan.get("provider", DEFAULT_PROVIDER)
        ok, out, err = generate_one(plan["input_image"], j["out_path"], plan["resolution"],
                                    plan["aspect_ratio"], j["prompt"],
                                    plan.get("model") or DEFAULT_MODEL[provider], provider)
        print(f"[{'OK' if ok else 'FALLÓ'}] v{j['version']:02d}-{j['style']} -> {j['out_path']}")
        if not ok:
            print(err or out, file=sys.stderr)
            sys.exit(1)
        return

    # --- Modo: finalizar (registrar manifest) ---
    if args.finalize:
        with open(args.finalize, "r", encoding="utf-8") as f:
            plan = json.load(f)
        write_manifest_entries(plan["output_dir"], plan, results={})
        ok = sum(1 for j in plan["jobs"] if os.path.isfile(j["out_path"]))
        print(f"Manifest actualizado: {ok}/{len(plan['jobs'])} imágenes registradas en {plan['output_dir']}")
        return

    # --- Modo: planificar (subagents) ---
    if args.plan:
        plan = make_plan(args, styles)
        plan_file = os.path.join(args.output_dir, "_plan.json")
        with open(plan_file, "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=2)
        print(f"Plan creado: {plan_file}")
        print(f"Proporción fijada: {plan['aspect_ratio']} | Resolución: {plan['resolution']} | Jobs: {len(plan['jobs'])}")
        for i, j in enumerate(plan["jobs"]):
            print(f"  [{i}] v{j['version']:02d}-{j['style']} -> {j['out_path']}")
        return

    # --- Modo: directo (genera todo en paralelo con threads) ---
    plan = make_plan(args, styles)
    print(f"Proporción fijada: {plan['aspect_ratio']} | Resolución: {plan['resolution']} | Estilos: {len(plan['jobs'])}")
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(5, len(plan["jobs"]))) as ex:
        futs = {
            ex.submit(generate_one, plan["input_image"], j["out_path"], plan["resolution"],
                      plan["aspect_ratio"], j["prompt"], plan["model"], plan["provider"]): j
            for j in plan["jobs"]
        }
        for fut in concurrent.futures.as_completed(futs):
            j = futs[fut]
            ok, out, err = fut.result()
            results[j["version"]] = ok
            print(f"  [{'OK' if ok else 'FALLÓ'}] v{j['version']:02d}-{j['style']}")
            if not ok:
                print(f"        {err or out}", file=sys.stderr)
    write_manifest_entries(plan["output_dir"], plan, results)
    ok_count = sum(1 for v in results.values() if v)
    print(f"\nConcluido: {ok_count}/{len(plan['jobs'])} imágenes en {plan['output_dir']}")


if __name__ == "__main__":
    main()
