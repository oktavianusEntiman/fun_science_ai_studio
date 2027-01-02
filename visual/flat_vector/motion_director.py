from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = ImageDraw = ImageFont = None  # type: ignore

SCENE_TYPES = [
    "hero_illustration",
    "split_comparison",
    "process_flow",
    "zoom_diagram",
    "character_reaction",
    "kinetic_typography",
]

TRANSITIONS = ["slide", "fast_dissolve", "cross_zoom"]

# Easing functions (t in [0.0, 1.0])
def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3

def ease_out_back(t: float, s: float = 1.70158) -> float:
    t = max(0.0, min(1.0, t))
    t -= 1.0
    return t * t * ((s + 1.0) * t + s) + 1.0

def ease_in_out_quad(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 2.0 * t * t if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 2) / 2.0

EASING_MAP: Dict[str, Callable[[float], float]] = {
    "ease_out_cubic": ease_out_cubic,
    "ease_out_back": ease_out_back,
    "ease_in_out_quad": ease_in_out_quad,
}


@dataclass
class ScenePlan:
    index: int
    scene_type: str
    title: str
    callout_labels: List[str]
    narration: str
    duration_sec: float = 4.0
    transition_out: str = "slide"
    palette: Tuple[Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]] = (
        (16, 24, 48),   # Deep navy background
        (36, 59, 107),  # Midground indigo
        (255, 193, 7),  # Accent amber
    )
    meta: Dict[str, Any] = field(default_factory=dict)


def assign_varied_scene_types(segments: List[Dict[str, Any]]) -> List[ScenePlan]:
    """Pastikan tidak ada dua segmen berturut-turut memakai layout yang sama."""
    plans: List[ScenePlan] = []
    prev_type: Optional[str] = None
    for idx, seg in enumerate(segments):
        requested = seg.get("scene_type")
        if requested in SCENE_TYPES and requested != prev_type:
            scene_type = requested
        else:
            candidates = [s for s in SCENE_TYPES if s != prev_type]
            scene_type = candidates[idx % len(candidates)]
        prev_type = scene_type

        # Hindari label generik hardcoded (Hook/Setup/Twist/Cause/Effect/Result)
        title = str(seg.get("title") or "").strip()
        if not title or title.lower() in {"hook", "setup", "twist", "cause", "effect", "result"}:
            words = str(seg.get("narration", "")).split()
            title = " ".join(words[:5]).upper() if words else f"BAGIAN {idx + 1}"

        callouts = [
            str(c).strip()
            for c in seg.get("callout_labels", [])
            if str(c).strip().lower() not in {"hook", "setup", "twist", "cause", "effect", "result"}
        ]
        transition = TRANSITIONS[idx % len(TRANSITIONS)]

        plans.append(
            ScenePlan(
                index=idx,
                scene_type=scene_type,
                title=title,
                callout_labels=callouts,
                narration=str(seg.get("narration", "")),
                duration_sec=float(seg.get("duration_sec", 4.0)),
                transition_out=transition,
                meta=seg,
            )
        )
    return plans


def apply_camera_drift(frame: "Image.Image", progress: float, zoom_amount: float = 0.06) -> "Image.Image":
    """Subtle Ken Burns zoom & drift tanpa distorsi."""
    w, h = frame.size
    eased = ease_in_out_quad(progress)
    scale = 1.0 + zoom_amount * eased
    new_w, new_h = int(w * scale), int(h * scale)
    resized = frame.resize((new_w, new_h), Image.Resampling.LANCZOS)
    dx = int((new_w - w) * (0.5 + 0.15 * math.sin(progress * math.pi)))
    dy = int((new_h - h) * 0.5)
    dx = max(0, min(new_w - w, dx))
    dy = max(0, min(new_h - h, dy))
    return resized.crop((dx, dy, dx + w, dy + h))


def composite_transition(
    frame_a: "Image.Image",
    frame_b: "Image.Image",
    progress: float,
    kind: str = "slide",
) -> "Image.Image":
    """Terapkan transisi antar-scene: slide, wipe, atau cross_zoom."""
    w, h = frame_a.size
    t = ease_in_out_quad(progress)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 255))

    if kind == "wipe":
        kind = "fast_dissolve"
    if kind == "_disabled_wipe":
        split_x = int(w * t)
        out.paste(frame_a.convert("RGBA"), (0, 0))
        if split_x > 0:
            crop_b = frame_b.convert("RGBA").crop((0, 0, split_x, h))
            out.paste(crop_b, (0, 0))
        return out.convert("RGB")

    if kind == "cross_zoom":
        scale_a = 1.0 + 0.18 * t
        zoom_a = frame_a.resize((int(w * scale_a), int(h * scale_a)), Image.Resampling.LANCZOS)
        ax, ay = (zoom_a.width - w) // 2, (zoom_a.height - h) // 2
        zoom_a = zoom_a.crop((ax, ay, ax + w, ay + h)).convert("RGBA")
        return Image.blend(zoom_a, frame_b.convert("RGBA"), t).convert("RGB")

    # Default: slide
    offset = int(w * t)
    out.paste(frame_a.convert("RGBA"), (-offset, 0))
    out.paste(frame_b.convert("RGBA"), (w - offset, 0))
    return out.convert("RGB")


def get_cameo_placement(layout: str, beat_index: int = 0) -> Dict[str, Any]:
    """Dynamic cameo_female position and scale by Stage 3 layout."""
    if layout == "animated_demo":
        return {"position": "hidden", "scale": 0.0}
    if layout == "comic_cutaway":
        return {"position": "slide-in-left", "scale": 1.15}
    side = "bottom-right" if (beat_index % 2 == 0) else "bottom-left"
    return {"position": side, "scale": 0.68 if layout in ("myth_vs_fact", "process_flow") else 0.78}
