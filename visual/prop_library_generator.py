"""Extensible visual prop library generator for Fun Science AI Studio.

Supports:
1. Built-in Pack Generator (Local, $0): Batch-renders common props to assets/props/.
2. AI Blueprint Generator (Gemini Free Tier -> JSON vector spec -> local PNG).
3. Auto-Extract Props from Script (skips already cached assets).
4. Unified 3-Role Resolver: handheld | stage_prop | environment.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw

PROPS_DIR = Path("assets/props")
PROP_SIZE = (640, 360)

_ENV_KEYWORDS = (
    "bridge", "jembatan", "volcano", "gunung", "earth", "planet",
    "city", "kota", "mountain", "ocean", "laut", "forest", "building",
    "sky", "space", "galaxy", "dam", "tunnel",
)
_HANDHELD_KEYWORDS = (
    "mic", "microphone", "thermometer", "cup", "flask", "beaker",
    "magnet", "phone", "book", "lens", "magnifying", "tool", "pen",
)


def _slugify(name: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    return clean or "custom_prop"


def _hex_to_rgba(color: str, fallback: Tuple[int, int, int, int] = (56, 189, 248, 255)) -> Tuple[int, int, int, int]:
    if not isinstance(color, str):
        return fallback
    raw = color.strip().lstrip("#")
    if len(raw) == 6:
        try:
            return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16), 255)
        except ValueError:
            return fallback
    return fallback


def render_vector_spec_to_png(spec: Dict[str, object], output_path: Path, size: Tuple[int, int] = PROP_SIZE) -> Path:
    w, h = size
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    shapes = spec.get("shapes")
    if not isinstance(shapes, list):
        shapes = []

    for item in shapes:
        if not isinstance(item, dict):
            continue
        stype = str(item.get("type", "")).lower()
        fill = _hex_to_rgba(str(item.get("fill", "#38BDF8")))
        outline = _hex_to_rgba(str(item.get("outline", "#0F172A"))) if item.get("outline") else None
        width = max(1, int(item.get("width", 3)))

        if stype in ("rect", "rounded_rect"):
            x0, y0, x1, y1 = int(item.get("x0", 0)), int(item.get("y0", 0)), int(item.get("x1", 50)), int(item.get("y1", 50))
            rad = int(item.get("radius", 8))
            if stype == "rounded_rect":
                draw.rounded_rectangle([x0, y0, x1, y1], radius=rad, fill=fill, outline=outline, width=width)
            else:
                draw.rectangle([x0, y0, x1, y1], fill=fill, outline=outline, width=width)
        elif stype == "ellipse":
            x0, y0, x1, y1 = int(item.get("x0", 0)), int(item.get("y0", 0)), int(item.get("x1", 50)), int(item.get("y1", 50))
            draw.ellipse([x0, y0, x1, y1], fill=fill, outline=outline, width=width)
        elif stype == "polygon":
            raw_pts = item.get("points") or []
            pts = [(int(p[0]), int(p[1])) for p in raw_pts if isinstance(p, (list, tuple)) and len(p) == 2]
            if len(pts) >= 3:
                draw.polygon(pts, fill=fill, outline=outline)
        elif stype == "line":
            x0, y0, x1, y1 = int(item.get("x0", 0)), int(item.get("y0", 0)), int(item.get("x1", 50)), int(item.get("y1", 50))
            draw.line([(x0, y0), (x1, y1)], fill=fill, width=width)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, "PNG")
    return output_path


def builtin_prop_specs() -> Dict[str, Dict[str, object]]:
    return {
        "bridge": {
            "placement": "environment",
            "shapes": [
                {"type": "rounded_rect", "x0": 20, "y0": 260, "x1": 620, "y1": 340, "radius": 14, "fill": "#0EA5E9", "outline": "#0F172A", "width": 3},
                {"type": "rect", "x0": 20, "y0": 200, "x1": 620, "y1": 220, "fill": "#475569", "outline": "#0F172A", "width": 3},
                {"type": "rect", "x0": 170, "y0": 50, "x1": 196, "y1": 270, "fill": "#CBD5E1", "outline": "#0F172A", "width": 3},
                {"type": "rect", "x0": 444, "y0": 50, "x1": 470, "y1": 270, "fill": "#CBD5E1", "outline": "#0F172A", "width": 3},
                {"type": "line", "x0": 183, "y0": 62, "x1": 50, "y1": 200, "fill": "#EF4444", "width": 4},
                {"type": "line", "x0": 183, "y0": 62, "x1": 110, "y1": 200, "fill": "#EF4444", "width": 4},
                {"type": "line", "x0": 183, "y0": 62, "x1": 260, "y1": 200, "fill": "#EF4444", "width": 4},
                {"type": "line", "x0": 457, "y0": 62, "x1": 380, "y1": 200, "fill": "#EF4444", "width": 4},
                {"type": "line", "x0": 457, "y0": 62, "x1": 530, "y1": 200, "fill": "#EF4444", "width": 4},
                {"type": "line", "x0": 457, "y0": 62, "x1": 590, "y1": 200, "fill": "#EF4444", "width": 4},
            ],
        },
        "rocket": {
            "placement": "stage_prop",
            "shapes": [
                {"type": "polygon", "points": [[320, 35], [270, 120], [370, 120]], "fill": "#EF4444", "outline": "#0F172A"},
                {"type": "rounded_rect", "x0": 270, "y0": 110, "x1": 370, "y1": 270, "radius": 24, "fill": "#F8FAFC", "outline": "#0F172A", "width": 4},
                {"type": "ellipse", "x0": 295, "y0": 145, "x1": 345, "y1": 195, "fill": "#38BDF8", "outline": "#0F172A", "width": 4},
                {"type": "polygon", "points": [[270, 210], [220, 285], [270, 270]], "fill": "#EF4444", "outline": "#0F172A"},
                {"type": "polygon", "points": [[370, 210], [420, 285], [370, 270]], "fill": "#EF4444", "outline": "#0F172A"},
                {"type": "polygon", "points": [[290, 272], [320, 340], [350, 272]], "fill": "#FACC15", "outline": "#EA580C"},
            ],
        },
        "volcano": {
            "placement": "environment",
            "shapes": [
                {"type": "polygon", "points": [[120, 320], [270, 110], [370, 110], [520, 320]], "fill": "#475569", "outline": "#0F172A"},
                {"type": "polygon", "points": [[265, 110], [375, 110], [345, 165], [295, 165]], "fill": "#EF4444", "outline": "#0F172A"},
                {"type": "ellipse", "x0": 250, "y0": 35, "x1": 390, "y1": 105, "fill": "#94A3B8", "outline": "#0F172A", "width": 3},
                {"type": "ellipse", "x0": 295, "y0": 20, "x1": 430, "y1": 85, "fill": "#CBD5E1", "outline": "#0F172A", "width": 2},
            ],
        },
        "earth_planet": {
            "placement": "environment",
            "shapes": [
                {"type": "ellipse", "x0": 210, "y0": 70, "x1": 430, "y1": 290, "fill": "#0EA5E9", "outline": "#0F172A", "width": 4},
                {"type": "ellipse", "x0": 250, "y0": 115, "x1": 320, "y1": 185, "fill": "#22C55E", "outline": "#0F172A", "width": 2},
                {"type": "ellipse", "x0": 330, "y0": 175, "x1": 400, "y1": 240, "fill": "#22C55E", "outline": "#0F172A", "width": 2},
            ],
        },
        "dna_helix": {
            "placement": "stage_prop",
            "shapes": [
                {"type": "line", "x0": 240, "y0": 50, "x1": 400, "y1": 310, "fill": "#38BDF8", "width": 10},
                {"type": "line", "x0": 400, "y0": 50, "x1": 240, "y1": 310, "fill": "#EC4899", "width": 10},
                {"type": "line", "x0": 265, "y0": 90, "x1": 375, "y1": 90, "fill": "#FACC15", "width": 7},
                {"type": "line", "x0": 290, "y0": 140, "x1": 350, "y1": 140, "fill": "#22C55E", "width": 7},
                {"type": "line", "x0": 290, "y0": 220, "x1": 350, "y1": 220, "fill": "#22C55E", "width": 7},
                {"type": "line", "x0": 265, "y0": 270, "x1": 375, "y1": 270, "fill": "#FACC15", "width": 7},
            ],
        },
        "lightning_energy": {
            "placement": "stage_prop",
            "shapes": [
                {"type": "polygon", "points": [[350, 35], [220, 195], [315, 195], [285, 325], [420, 155], [325, 155]], "fill": "#FACC15", "outline": "#0F172A"},
            ],
        },
    }


def generate_builtin_prop_pack(props_dir: Path = PROPS_DIR) -> List[Path]:
    props_dir.mkdir(parents=True, exist_ok=True)
    generated: List[Path] = []
    for name, spec in builtin_prop_specs().items():
        json_path = props_dir / f"{name}.json"
        png_path = props_dir / f"{name}.png"
        json_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")
        render_vector_spec_to_png(spec, png_path)
        generated.append(png_path)
    return generated


def generate_ai_prop(
    object_name: str,
    gemini_client: object,
    props_dir: Path = PROPS_DIR,
) -> Path:
    slug = _slugify(object_name)
    json_path = props_dir / f"{slug}.json"
    png_path = props_dir / f"{slug}.png"
    if png_path.exists():
        return png_path

    prompt = (
        f"Create a clean 2D flat-vector illustration blueprint for the object: '{object_name}'. "
        "Canvas size is 640x360 pixels. "
        "Return ONLY valid JSON with keys 'placement' (one of: 'handheld', 'stage_prop', 'environment') "
        "and 'shapes' (5 to 18 geometric primitives). "
        "Each shape must be an object with: "
        "'type' ('rect', 'rounded_rect', 'ellipse', 'polygon', or 'line'), "
        "'fill' (#RRGGBB), optional 'outline' (#RRGGBB), optional 'width' (int), "
        "and coordinates ('x0','y0','x1','y1' for rect/ellipse/line, or 'points': [[x,y],...] for polygon)."
    )

    if hasattr(gemini_client, "generate_text"):
        try:
            response_text = str(gemini_client.generate_text(prompt, stage="Generating Custom Prop"))
        except TypeError:
            response_text = str(gemini_client.generate_text(prompt))
    elif hasattr(gemini_client, "generate_json"):
        import json as _json
        res = gemini_client.generate_json(prompt)
        response_text = res if isinstance(res, str) else _json.dumps(res)
    elif hasattr(gemini_client, "generate_content"):
        response_text = str(gemini_client.generate_content(prompt))
    elif hasattr(gemini_client, "generate"):
        response_text = str(gemini_client.generate(prompt))
    else:
        avail = [m for m in dir(gemini_client) if not m.startswith("_") and callable(getattr(gemini_client, m, None))]
        raise RuntimeError(f"Gemini client tidak memiliki method generate yang didukung. Method tersedia: {avail}")

    match = re.search(r"\{.*\}", response_text, flags=re.S)
    if not match:
        raise ValueError(f"AI did not return valid JSON for prop '{object_name}'.")
    spec = json.loads(match.group(0))

    props_dir.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    return render_vector_spec_to_png(spec, png_path)


def auto_generate_props_from_script(
    script_text: str,
    gemini_client: object,
    props_dir: Path = PROPS_DIR,
    max_props: int = 5,
) -> List[Path]:
    extract_prompt = (
        f"Read this science video script and list up to {max_props} concrete physical objects "
        "or concepts that would make great 2D vector illustrations (short English names, 1-3 words each). "
        'Return ONLY a JSON list of strings, e.g. ["suspension bridge", "cargo ship", "sound wave"].\n\n'
        f"SCRIPT:\n{script_text[:4000]}"
    )
    if hasattr(gemini_client, "generate_text"):
        raw = str(gemini_client.generate_text(extract_prompt))
    elif hasattr(gemini_client, "generate"):
        raw = str(gemini_client.generate(extract_prompt))
    else:
        raise RuntimeError("Gemini client does not expose generate_text() or generate().")

    match = re.search(r"\[.*\]", raw, flags=re.S)
    if not match:
        return []
    names = json.loads(match.group(0))
    if not isinstance(names, list):
        return []

    created: List[Path] = []
    for item in names[:max_props]:
        name = str(item).strip()
        if not name:
            continue
        try:
            created.append(generate_ai_prop(name, gemini_client, props_dir=props_dir))
        except Exception:
            continue
    return created


def find_matching_prop_png(scene_dict: Dict[str, object], props_dir: Path = PROPS_DIR) -> Optional[Path]:
    if not props_dir.exists():
        return None
    blob = " ".join(
        [
            str(scene_dict.get("chapter_title", "")),
            str(scene_dict.get("title", "")),
            str(scene_dict.get("narration_segment", "")),
            str(scene_dict.get("visual_description", "")),
        ]
    ).lower()
    for png in sorted(props_dir.glob("*.png")):
        tokens = [t for t in png.stem.lower().split("_") if len(t) >= 3]
        if tokens and any(t in blob for t in tokens):
            return png
    return None


def infer_prop_placement(name: str, spec: Optional[Dict[str, object]] = None) -> str:
    if isinstance(spec, dict):
        raw = str(spec.get("placement", "")).strip().lower()
        if raw in ("handheld", "stage_prop", "environment"):
            return raw
    low = name.lower()
    if any(k in low for k in _ENV_KEYWORDS):
        return "environment"
    if any(k in low for k in _HANDHELD_KEYWORDS):
        return "handheld"
    return "stage_prop"


def resolve_scene_prop(
    scene_dict: Dict[str, object],
    props_dir: Path = PROPS_DIR,
) -> Optional[Dict[str, object]]:
    png_path = find_matching_prop_png(scene_dict, props_dir=props_dir)
    if png_path is None:
        return None
    spec: Optional[Dict[str, object]] = None
    json_path = png_path.with_suffix(".json")
    if json_path.exists():
        try:
            spec = json.loads(json_path.read_text(encoding="utf-8"))
        except Exception:
            spec = None
    return {
        "name": png_path.stem,
        "path": png_path,
        "role": infer_prop_placement(png_path.stem, spec),
        "scale": 1.0,
    }


def composite_prop_layer(
    canvas: Image.Image,
    prop_info: Optional[Dict[str, object]],
    box: Tuple[int, int, int, int],
    target_role: str,
    opacity: float = 1.0,
) -> bool:
    if not prop_info or prop_info.get("role") != target_role:
        return False
    prop_path = prop_info.get("path")
    if not isinstance(prop_path, Path) or not prop_path.exists():
        return False
    try:
        x0, y0, x1, y1 = box
        bw, bh = max(10, x1 - x0), max(10, y1 - y0)
        prop = Image.open(prop_path).convert("RGBA")
        prop.thumbnail((bw, bh), Image.Resampling.LANCZOS)
        if 0.0 <= opacity < 1.0:
            r, g, b, a = prop.split()
            a = a.point(lambda px: int(px * opacity))
            prop = Image.merge("RGBA", (r, g, b, a))
        px = x0 + (bw - prop.width) // 2
        py = y0 + (bh - prop.height) // 2
        canvas.paste(prop, (px, py), prop)
        return True
    except Exception:
        return False
