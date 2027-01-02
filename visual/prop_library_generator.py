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
CHIBI_PROPS_DIR = Path("assets/props/chibi")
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
                try:
                    draw.polygon(pts, fill=fill, outline=outline, width=width)
                except TypeError:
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


def builtin_chibi_prop_specs() -> Dict[str, Dict[str, object]]:
    """Built-in kawaii/chibi vector prop blueprints with thick dark outlines and soft glossy highlights."""
    outline = "#1A1E30"
    return {
        "rocket": {
            "placement": "stage_prop",
            "style": "chibi",
            "shapes": [
                # Cute puffy flame
                {"type": "ellipse", "x0": 280, "y0": 258, "x1": 360, "y1": 338, "fill": "#FB923C", "outline": outline, "width": 5},
                {"type": "ellipse", "x0": 298, "y0": 264, "x1": 342, "y1": 318, "fill": "#FDE047", "outline": "#F97316", "width": 3},
                # Chunky side fins
                {"type": "rounded_rect", "x0": 212, "y0": 195, "x1": 282, "y1": 268, "radius": 24, "fill": "#F43F5E", "outline": outline, "width": 6},
                {"type": "rounded_rect", "x0": 358, "y0": 195, "x1": 428, "y1": 268, "radius": 24, "fill": "#F43F5E", "outline": outline, "width": 6},
                # Squishy chibi body
                {"type": "ellipse", "x0": 248, "y0": 48, "x1": 392, "y1": 274, "fill": "#F8FAFC", "outline": outline, "width": 6},
                # Nose cap
                {"type": "ellipse", "x0": 274, "y0": 48, "x1": 366, "y1": 122, "fill": "#F43F5E", "outline": outline, "width": 6},
                # Specular highlight
                {"type": "ellipse", "x0": 270, "y0": 120, "x1": 292, "y1": 182, "fill": "#FFFFFF"},
                # Cute window
                {"type": "ellipse", "x0": 282, "y0": 130, "x1": 358, "y1": 206, "fill": "#38BDF8", "outline": outline, "width": 6},
                {"type": "ellipse", "x0": 298, "y0": 144, "x1": 320, "y1": 164, "fill": "#E0F2FE"},
                # Cute rosy cheeks
                {"type": "ellipse", "x0": 266, "y0": 210, "x1": 288, "y1": 224, "fill": "#FDA4AF"},
                {"type": "ellipse", "x0": 352, "y0": 210, "x1": 374, "y1": 224, "fill": "#FDA4AF"},
                # Smile
                {"type": "rounded_rect", "x0": 308, "y0": 218, "x1": 332, "y1": 228, "radius": 5, "fill": outline},
            ],
        },
        "brain": {
            "placement": "stage_prop",
            "style": "chibi",
            "shapes": [
                # Soft cloud lobes
                {"type": "ellipse", "x0": 195, "y0": 95, "x1": 345, "y1": 255, "fill": "#F9A8D4", "outline": outline, "width": 6},
                {"type": "ellipse", "x0": 295, "y0": 95, "x1": 445, "y1": 255, "fill": "#F472B6", "outline": outline, "width": 6},
                {"type": "ellipse", "x0": 240, "y0": 68, "x1": 395, "y1": 210, "fill": "#F9A8D4", "outline": outline, "width": 6},
                {"type": "ellipse", "x0": 212, "y0": 148, "x1": 332, "y1": 268, "fill": "#F472B6", "outline": outline, "width": 5},
                {"type": "ellipse", "x0": 308, "y0": 148, "x1": 428, "y1": 268, "fill": "#F472B6", "outline": outline, "width": 5},
                # Inner soft fill to blend lobes cleanly
                {"type": "ellipse", "x0": 228, "y0": 108, "x1": 412, "y1": 244, "fill": "#F9A8D4"},
                # Cute fold lines
                {"type": "line", "x0": 320, "y0": 92, "x1": 320, "y1": 242, "fill": "#DB2777", "width": 5},
                {"type": "ellipse", "x0": 256, "y0": 102, "x1": 294, "y1": 120, "fill": "#FCE7F3"},
                # Cute kawaii eyes
                {"type": "ellipse", "x0": 266, "y0": 162, "x1": 290, "y1": 188, "fill": outline},
                {"type": "ellipse", "x0": 350, "y0": 162, "x1": 374, "y1": 188, "fill": outline},
                {"type": "ellipse", "x0": 272, "y0": 166, "x1": 281, "y1": 175, "fill": "#FFFFFF"},
                {"type": "ellipse", "x0": 356, "y0": 166, "x1": 365, "y1": 175, "fill": "#FFFFFF"},
                # Rosy cheeks
                {"type": "ellipse", "x0": 248, "y0": 188, "x1": 272, "y1": 202, "fill": "#FB7185"},
                {"type": "ellipse", "x0": 368, "y0": 188, "x1": 392, "y1": 202, "fill": "#FB7185"},
                # Tiny sparkle
                {"type": "ellipse", "x0": 420, "y0": 72, "x1": 444, "y1": 96, "fill": "#FDE047", "outline": outline, "width": 4},
            ],
        },
        "earth_planet": {
            "placement": "environment",
            "style": "chibi",
            "shapes": [
                {"type": "ellipse", "x0": 205, "y0": 62, "x1": 435, "y1": 292, "fill": "#38BDF8", "outline": outline, "width": 7},
                # Chunky cute continents
                {"type": "ellipse", "x0": 236, "y0": 100, "x1": 318, "y1": 178, "fill": "#4ADE80", "outline": outline, "width": 4},
                {"type": "ellipse", "x0": 334, "y0": 182, "x1": 414, "y1": 252, "fill": "#4ADE80", "outline": outline, "width": 4},
                # Specular gloss
                {"type": "ellipse", "x0": 252, "y0": 82, "x1": 318, "y1": 108, "fill": "#BAE6FD"},
                # Cute eyes
                {"type": "ellipse", "x0": 274, "y0": 162, "x1": 298, "y1": 188, "fill": outline},
                {"type": "ellipse", "x0": 342, "y0": 162, "x1": 366, "y1": 188, "fill": outline},
                {"type": "ellipse", "x0": 280, "y0": 166, "x1": 289, "y1": 175, "fill": "#FFFFFF"},
                {"type": "ellipse", "x0": 348, "y0": 166, "x1": 357, "y1": 175, "fill": "#FFFFFF"},
                # Blush cheeks
                {"type": "ellipse", "x0": 252, "y0": 188, "x1": 278, "y1": 204, "fill": "#FDA4AF"},
                {"type": "ellipse", "x0": 362, "y0": 188, "x1": 388, "y1": 204, "fill": "#FDA4AF"},
                # Happy mouth
                {"type": "ellipse", "x0": 308, "y0": 192, "x1": 332, "y1": 208, "fill": "#FB7185", "outline": outline, "width": 4},
            ],
        },
        "dna_helix": {
            "placement": "stage_prop",
            "style": "chibi",
            "shapes": [
                {"type": "line", "x0": 236, "y0": 52, "x1": 404, "y1": 308, "fill": outline, "width": 20},
                {"type": "line", "x0": 404, "y0": 52, "x1": 236, "y1": 308, "fill": outline, "width": 20},
                {"type": "line", "x0": 236, "y0": 52, "x1": 404, "y1": 308, "fill": "#38BDF8", "width": 12},
                {"type": "line", "x0": 404, "y0": 52, "x1": 236, "y1": 308, "fill": "#F472B6", "width": 12},
                {"type": "rounded_rect", "x0": 256, "y0": 80, "x1": 384, "y1": 100, "radius": 10, "fill": "#FDE047", "outline": outline, "width": 4},
                {"type": "rounded_rect", "x0": 280, "y0": 134, "x1": 360, "y1": 154, "radius": 10, "fill": "#4ADE80", "outline": outline, "width": 4},
                {"type": "rounded_rect", "x0": 280, "y0": 208, "x1": 360, "y1": 228, "radius": 10, "fill": "#4ADE80", "outline": outline, "width": 4},
                {"type": "rounded_rect", "x0": 256, "y0": 262, "x1": 384, "y1": 282, "radius": 10, "fill": "#FDE047", "outline": outline, "width": 4},
                # Cute bobble ends
                {"type": "ellipse", "x0": 220, "y0": 36, "x1": 252, "y1": 68, "fill": "#38BDF8", "outline": outline, "width": 5},
                {"type": "ellipse", "x0": 388, "y0": 36, "x1": 420, "y1": 68, "fill": "#F472B6", "outline": outline, "width": 5},
                {"type": "ellipse", "x0": 220, "y0": 292, "x1": 252, "y1": 324, "fill": "#F472B6", "outline": outline, "width": 5},
                {"type": "ellipse", "x0": 388, "y0": 292, "x1": 420, "y1": 324, "fill": "#38BDF8", "outline": outline, "width": 5},
            ],
        },
        "lightning_energy": {
            "placement": "stage_prop",
            "style": "chibi",
            "shapes": [
                {"type": "polygon", "points": [[355, 38], [218, 198], [312, 198], [282, 322], [426, 152], [328, 152]], "fill": "#FDE047", "outline": outline, "width": 7},
                {"type": "polygon", "points": [[338, 72], [254, 178], [308, 178]], "fill": "#FEF9C3"},
                {"type": "ellipse", "x0": 384, "y0": 72, "x1": 408, "y1": 96, "fill": "#38BDF8", "outline": outline, "width": 4},
                {"type": "ellipse", "x0": 212, "y0": 238, "x1": 236, "y1": 262, "fill": "#FB7185", "outline": outline, "width": 4},
            ],
        },
        "hot_mug": {
            "placement": "handheld",
            "style": "chibi",
            "shapes": [
                # Cute steam puffs
                {"type": "ellipse", "x0": 272, "y0": 56, "x1": 304, "y1": 96, "fill": "#E0F2FE", "outline": outline, "width": 4},
                {"type": "ellipse", "x0": 316, "y0": 42, "x1": 352, "y1": 88, "fill": "#E0F2FE", "outline": outline, "width": 4},
                # Handle
                {"type": "ellipse", "x0": 358, "y0": 152, "x1": 438, "y1": 244, "fill": "#FDA4AF", "outline": outline, "width": 6},
                {"type": "ellipse", "x0": 376, "y0": 172, "x1": 414, "y1": 224, "fill": "#FFFFFF", "outline": outline, "width": 4},
                # Chunky mug body
                {"type": "rounded_rect", "x0": 224, "y0": 122, "x1": 392, "y1": 292, "radius": 42, "fill": "#FB7185", "outline": outline, "width": 6},
                # Top coffee rim
                {"type": "ellipse", "x0": 234, "y0": 106, "x1": 382, "y1": 150, "fill": "#92400E", "outline": outline, "width": 6},
                # Gloss
                {"type": "ellipse", "x0": 244, "y0": 168, "x1": 262, "y1": 222, "fill": "#FECDD3"},
                # Cute eyes & cheeks
                {"type": "ellipse", "x0": 272, "y0": 196, "x1": 292, "y1": 218, "fill": outline},
                {"type": "ellipse", "x0": 326, "y0": 196, "x1": 346, "y1": 218, "fill": outline},
                {"type": "ellipse", "x0": 258, "y0": 220, "x1": 278, "y1": 232, "fill": "#FCA5A5"},
                {"type": "ellipse", "x0": 340, "y0": 220, "x1": 360, "y1": 232, "fill": "#FCA5A5"},
            ],
        },
        "magnifying_lens": {
            "placement": "handheld",
            "style": "chibi",
            "shapes": [
                {"type": "line", "x0": 356, "y0": 214, "x1": 442, "y1": 300, "fill": outline, "width": 32},
                {"type": "line", "x0": 356, "y0": 214, "x1": 442, "y1": 300, "fill": "#F59E0B", "width": 20},
                {"type": "ellipse", "x0": 206, "y0": 64, "x1": 376, "y1": 234, "fill": "#F43F5E", "outline": outline, "width": 7},
                {"type": "ellipse", "x0": 228, "y0": 86, "x1": 354, "y1": 212, "fill": "#BAE6FD", "outline": outline, "width": 5},
                {"type": "ellipse", "x0": 248, "y0": 106, "x1": 292, "y1": 144, "fill": "#FFFFFF"},
            ],
        },
        "volcano": {
            "placement": "environment",
            "style": "chibi",
            "shapes": [
                {"type": "ellipse", "x0": 246, "y0": 26, "x1": 392, "y1": 104, "fill": "#CBD5E1", "outline": outline, "width": 5},
                {"type": "ellipse", "x0": 296, "y0": 18, "x1": 424, "y1": 88, "fill": "#E2E8F0", "outline": outline, "width": 5},
                {"type": "polygon", "points": [[130, 318], [262, 114], [378, 114], [510, 318]], "fill": "#64748B", "outline": outline, "width": 7},
                {"type": "rounded_rect", "x0": 258, "y0": 104, "x1": 382, "y1": 152, "radius": 22, "fill": "#FB923C", "outline": outline, "width": 6},
                {"type": "ellipse", "x0": 288, "y0": 140, "x1": 324, "y1": 196, "fill": "#F97316", "outline": outline, "width": 4},
                {"type": "ellipse", "x0": 322, "y0": 144, "x1": 354, "y1": 214, "fill": "#EF4444", "outline": outline, "width": 4},
                # Cute volcano face
                {"type": "ellipse", "x0": 272, "y0": 222, "x1": 294, "y1": 246, "fill": outline},
                {"type": "ellipse", "x0": 346, "y0": 222, "x1": 368, "y1": 246, "fill": outline},
                {"type": "ellipse", "x0": 252, "y0": 248, "x1": 276, "y1": 262, "fill": "#FDA4AF"},
                {"type": "ellipse", "x0": 364, "y0": 248, "x1": 388, "y1": 262, "fill": "#FDA4AF"},
            ],
        },
        "bridge": {
            "placement": "environment",
            "style": "chibi",
            "shapes": [
                {"type": "rounded_rect", "x0": 28, "y0": 252, "x1": 612, "y1": 332, "radius": 28, "fill": "#38BDF8", "outline": outline, "width": 6},
                {"type": "rounded_rect", "x0": 28, "y0": 196, "x1": 612, "y1": 228, "radius": 14, "fill": "#F59E0B", "outline": outline, "width": 6},
                {"type": "rounded_rect", "x0": 162, "y0": 62, "x1": 200, "y1": 268, "radius": 16, "fill": "#F8FAFC", "outline": outline, "width": 6},
                {"type": "rounded_rect", "x0": 440, "y0": 62, "x1": 478, "y1": 268, "radius": 16, "fill": "#F8FAFC", "outline": outline, "width": 6},
                {"type": "line", "x0": 181, "y0": 78, "x1": 64, "y1": 198, "fill": "#F43F5E", "width": 6},
                {"type": "line", "x0": 181, "y0": 78, "x1": 298, "y1": 198, "fill": "#F43F5E", "width": 6},
                {"type": "line", "x0": 459, "y0": 78, "x1": 342, "y1": 198, "fill": "#F43F5E", "width": 6},
                {"type": "line", "x0": 459, "y0": 78, "x1": 576, "y1": 198, "fill": "#F43F5E", "width": 6},
                # Cute tower caps
                {"type": "ellipse", "x0": 156, "y0": 48, "x1": 206, "y1": 80, "fill": "#F43F5E", "outline": outline, "width": 5},
                {"type": "ellipse", "x0": 434, "y0": 48, "x1": 484, "y1": 80, "fill": "#F43F5E", "outline": outline, "width": 5},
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


def generate_builtin_chibi_prop_pack(props_dir: Path = CHIBI_PROPS_DIR) -> List[Path]:
    props_dir.mkdir(parents=True, exist_ok=True)
    generated: List[Path] = []
    for name, spec in builtin_chibi_prop_specs().items():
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
    context_text: str = "",
    style: str = "flat",
) -> Path:
    slug = _slugify(object_name)
    json_path = props_dir / f"{slug}.json"
    png_path = props_dir / f"{slug}.png"
    if png_path.exists():
        return png_path

    context_block = ""
    if context_text and context_text.strip():
        context_block = (
            f"\nSCRIPT / NARRATION CONTEXT (match the visual mood, details, and meaning to this context):\n"
            f"{context_text.strip()[:900]}\n"
        )

    is_chibi = (style or "").strip().lower() == "chibi"
    if is_chibi:
        style_directive = (
            f"Create a CUTE KAWAII CHIBI-STYLE 2D vector illustration blueprint for the object: '{object_name}'. "
            "Visual style rules: chunky, squishy, rounded proportions; thick dark cartoon outlines "
            "(outline '#1A1E30', width 5 to 7); bright playful pastel-vibrant colors; glossy white highlight ellipses; "
            "and optionally adorable minimal kawaii eyes/rosy blush cheeks if natural for the object. "
            "It must visually match a cute 2D chibi mascot character! "
        )
    else:
        style_directive = (
            f"Create a rich, clean 2D flat-vector illustration blueprint for the object: '{object_name}'. "
        )

    prompt = (
        f"{style_directive}"
        f"{context_block}"
        "Canvas size is 640x360 pixels. Center the main subject nicely with balanced proportions. "
        "Return ONLY valid JSON with keys 'placement' (one of: 'handheld', 'stage_prop', 'environment'), "
        f"'style' ('{'chibi' if is_chibi else 'flat'}'), "
        "and 'shapes' (10 to 26 layered geometric primitives for shading, highlights, and crisp details). "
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
        res = gemini_client.generate_json(prompt)
        response_text = res if isinstance(res, str) else json.dumps(res)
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
    if is_chibi and not spec.get("style"):
        spec["style"] = "chibi"

    props_dir.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    return render_vector_spec_to_png(spec, png_path)


def auto_generate_props_from_script(
    script_text: str,
    gemini_client: object,
    props_dir: Path = PROPS_DIR,
    max_props: int = 5,
    style: str = "flat",
) -> List[Path]:
    extract_prompt = (
        f"Read this science video script and list up to {max_props} concrete physical objects "
        "or concepts that would make great 2D vector illustrations (short English names, 1-3 words each). "
        'Return ONLY a JSON list of strings, e.g. ["suspension bridge", "cargo ship", "sound wave"].\n\n'
        f"SCRIPT:\n{script_text[:4000]}"
    )
    if hasattr(gemini_client, "generate_text"):
        try:
            raw = str(gemini_client.generate_text(extract_prompt, stage="Extracting Props"))
        except TypeError:
            raw = str(gemini_client.generate_text(extract_prompt))
    elif hasattr(gemini_client, "generate_json"):
        res = gemini_client.generate_json(extract_prompt)
        raw = res if isinstance(res, str) else json.dumps(res)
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
            created.append(
                generate_ai_prop(
                    name,
                    gemini_client,
                    props_dir=props_dir,
                    context_text=script_text[:1200],
                    style=style,
                )
            )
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
    if not blob.strip():
        return None

    best_match: Optional[Path] = None
    best_score = 0
    for png in sorted(props_dir.glob("*.png")):
        stem = png.stem.lower()
        tokens = [t for t in stem.split("_") if len(t) >= 3]
        if not tokens:
            continue
        # Require whole-word matches to avoid false positives (e.g. "usa" in "because")
        matched_tokens = [t for t in tokens if re.search(rf"\b{re.escape(t)}\b", blob)]
        if not matched_tokens:
            continue
        # Require all tokens for multi-word props, or exact single-word match
        if len(tokens) > 1 and len(matched_tokens) < len(tokens):
            continue
        score = sum(len(t) for t in matched_tokens) + (10 if len(matched_tokens) == len(tokens) and len(tokens) > 1 else 0)
        if score > best_score:
            best_score = score
            best_match = png
    return best_match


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


def _build_prop_info(png_path: Path) -> Dict[str, object]:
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


def _is_bumper_or_outro_scene(scene_dict: Dict[str, object]) -> bool:
    template = str(scene_dict.get("infographic_template", "")).lower()
    scene_id = str(scene_dict.get("scene_id", "")).lower()
    title = str(scene_dict.get("chapter_title") or scene_dict.get("title") or "").lower()
    if template == "channel_opening_bumper":
        return True
    if any(k in scene_id for k in ("bumper", "outro", "cta")):
        return True
    if any(k in title for k in ("channel bumper", "fizzle theory", "outro")):
        return True
    return False


def _call_client_text(gemini_client: object, prompt: str, stage: str = "Identifying Scene Prop") -> str:
    if hasattr(gemini_client, "generate_text"):
        try:
            return str(gemini_client.generate_text(prompt, stage=stage))
        except TypeError:
            return str(gemini_client.generate_text(prompt))
    if hasattr(gemini_client, "generate_json"):
        res = gemini_client.generate_json(prompt)
        return res if isinstance(res, str) else json.dumps(res)
    if hasattr(gemini_client, "generate_content"):
        return str(gemini_client.generate_content(prompt))
    if hasattr(gemini_client, "generate"):
        return str(gemini_client.generate(prompt))
    raise RuntimeError("Gemini client does not expose a supported text generation method.")


def resolve_scene_prop(
    scene_dict: Dict[str, object],
    props_dir: Path = PROPS_DIR,
) -> Optional[Dict[str, object]]:
    png_path = find_matching_prop_png(scene_dict, props_dir=props_dir)
    if png_path is None:
        return None
    return _build_prop_info(png_path)


def resolve_or_generate_scene_prop(
    scene_dict: Dict[str, object],
    props_dir: Path = PROPS_DIR,
    gemini_client: Optional[object] = None,
    auto_generate: bool = True,
    logger: Optional[object] = None,
    style: str = "flat",
) -> Optional[Dict[str, object]]:
    """Find a matching cached prop, or generate a context-aware prop with AI if missing."""
    if _is_bumper_or_outro_scene(scene_dict):
        return None

    existing = resolve_scene_prop(scene_dict, props_dir=props_dir)
    if existing is not None:
        return existing

    if not auto_generate or gemini_client is None:
        return None

    title = str(scene_dict.get("chapter_title") or scene_dict.get("title") or "").strip()
    narration = str(scene_dict.get("narration_segment") or "").strip()
    visual_desc = str(scene_dict.get("visual_description") or "").strip()
    context_text = "\n".join(
        part for part in (f"Title: {title}" if title else "", f"Narration: {narration}" if narration else "", f"Visual: {visual_desc}" if visual_desc else "") if part
    )
    if not context_text.strip():
        return None

    try:
        pick_prompt = (
            "From this science explainer scene, identify the SINGLE best concrete physical object "
            "or visual diagram prop that illustrates what the narrator is talking about.\n"
            'Return ONLY valid JSON: {"object_name": "short 1-3 word English name", '
            '"placement": "stage_prop" | "environment" | "handheld"}.\n\n'
            f"{context_text[:1200]}"
        )
        raw = _call_client_text(gemini_client, pick_prompt, stage="Selecting Contextual Prop")
        match = re.search(r"\{.*\}", raw, flags=re.S)
        if not match:
            return None
        picked = json.loads(match.group(0))
        object_name = str(picked.get("object_name", "")).strip()
        if not object_name:
            return None

        slug = _slugify(object_name)
        cached_png = props_dir / f"{slug}.png"
        if cached_png.exists():
            return _build_prop_info(cached_png)

        if logger and hasattr(logger, "info"):
            style_label = "gaya chibi" if (style or "").strip().lower() == "chibi" else "vector"
            logger.info("[Props] Prop '%s' belum ada di %s. Generate otomatis dengan AI (%s) sesuai konteks script...", object_name, props_dir, style_label)

        generated_png = generate_ai_prop(
            object_name=object_name,
            gemini_client=gemini_client,
            props_dir=props_dir,
            context_text=context_text,
            style=style,
        )
        if generated_png.exists():
            return _build_prop_info(generated_png)
    except Exception as exc:
        if logger and hasattr(logger, "warning"):
            logger.warning("[Props] Gagal generate prop AI otomatis (%s); menggunakan ilustrasi prosedural.", exc)
    return None


def composite_prop_layer(
    canvas: Image.Image,
    prop_info: Optional[Dict[str, object]],
    box: Tuple[int, int, int, int],
    target_role: str,
    opacity: float = 1.0,
    inner_padding: Optional[int] = None,
    clip_radius: int = 0,
) -> bool:
    if not prop_info or prop_info.get("role") != target_role:
        return False
    prop_path = prop_info.get("path")
    if not isinstance(prop_path, Path) or not prop_path.exists():
        return False
    try:
        from PIL import ImageChops, ImageDraw

        x0, y0, x1, y1 = box
        bw, bh = max(10, x1 - x0), max(10, y1 - y0)
        if inner_padding is None:
            pad = 14 if ("pip" in str(target_role).lower() or max(bw, bh) <= 420) else 0
        else:
            pad = max(0, int(inner_padding))
        pad = min(pad, max(0, (min(bw, bh) - 10) // 2))
        iw, ih = max(1, bw - pad * 2), max(1, bh - pad * 2)

        prop = Image.open(prop_path).convert("RGBA")
        scale_r = min(iw / max(1, prop.width), ih / max(1, prop.height))
        nw = max(1, min(iw, int(round(prop.width * scale_r))))
        nh = max(1, min(ih, int(round(prop.height * scale_r))))
        prop = prop.resize((nw, nh), Image.Resampling.LANCZOS)

        if 0.0 <= opacity < 1.0:
            r, g, b, a = prop.split()
            a = a.point(lambda px: int(px * opacity))
            prop = Image.merge("RGBA", (r, g, b, a))

        clipped = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        px = pad + (iw - nw) // 2
        py = pad + (ih - nh) // 2
        clipped.alpha_composite(prop, dest=(px, py))

        if clip_radius > 0 or pad > 0:
            mask = Image.new("L", (bw, bh), 0)
            md = ImageDraw.Draw(mask)
            bounds = [pad, pad, max(pad, bw - pad - 1), max(pad, bh - pad - 1)]
            if clip_radius > 0:
                md.rounded_rectangle(bounds, radius=clip_radius, fill=255)
            else:
                md.rectangle(bounds, fill=255)
            r, g, b, a = clipped.split()
            a = ImageChops.multiply(a, mask)
            clipped = Image.merge("RGBA", (r, g, b, a))

        if canvas.mode == "RGBA":
            canvas.alpha_composite(clipped, dest=(x0, y0))
        else:
            canvas.paste(clipped, (x0, y0), clipped)
        return True
    except Exception:
        return False
