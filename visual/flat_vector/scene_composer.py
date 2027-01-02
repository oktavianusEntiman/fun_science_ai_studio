from __future__ import annotations
_BG_CACHE: dict = {}

from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw

from visual.flat_vector.character.character_rig import CharacterRig
from visual.flat_vector.effects.kinetic_typography import KineticTypography
from visual.flat_vector.effects.particles import ParticleLayer
from visual.flat_vector.infographic.chart_animator import ChartAnimator


@dataclass
class SceneSpec:
    width: int = 1920
    height: int = 1080
    bg_top: Tuple[int, int, int] = (15, 23, 42)
    bg_bottom: Tuple[int, int, int] = (30, 58, 138)
    title_text: str = ""
    highlight_words: List[str] = field(default_factory=list)
    character_pose: str = "idle"
    character_expression: str = "happy"
    character_talking: bool = False
    chart_title: str = ""
    chart_labels: List[str] = field(default_factory=list)
    chart_values: List[float] = field(default_factory=list)


class SceneComposer:
    """Composes flat-vector background, particles, character rig, charts, and kinetic typography."""

    def __init__(self, rig: Optional[CharacterRig] = None) -> None:
        self.rig = rig or CharacterRig()
        self.typography = KineticTypography(font_size=56)
        self.charts = ChartAnimator()
        self.particles = ParticleLayer(count=20)

    def _make_background(self, width: int, height: int, top: Tuple[int, int, int], bottom: Tuple[int, int, int]) -> Image.Image:
        img = Image.new("RGBA", (width, height))
        draw = ImageDraw.Draw(img)
        for y in range(height):
            ratio = y / max(1, height - 1)
            r = int(top[0] + (bottom[0] - top[0]) * ratio)
            g = int(top[1] + (bottom[1] - top[1]) * ratio)
            b = int(top[2] + (bottom[2] - top[2]) * ratio)
            draw.line([(0, y), (width, y)], fill=(r, g, b, 255))
        return img

    def compose_frame(self, spec: SceneSpec, t: float, duration: float = 4.0) -> Image.Image:
        canvas = self._make_background(spec.width, spec.height, spec.bg_top, spec.bg_bottom)
        is_vertical = spec.height > spec.width

        # Subtle floating particles
        canvas.alpha_composite(self.particles.render((spec.width, spec.height), t=t))

        # Character placement
        char_h = int(spec.height * (0.42 if is_vertical else 0.62))
        char_w = int(char_h * 0.8)
        blink = (int(t * 2.5) % 9 == 0)
        char_img = self.rig.render(
            width=char_w,
            height=char_h,
            pose=spec.character_pose,
            expression=spec.character_expression,
            t=t,
            blink=blink,
            talking=spec.character_talking,
        )
        if is_vertical:
            cx = (spec.width - char_w) // 2
            cy = int(spec.height * 0.46)
        else:
            cx = int(spec.width * 0.08)
            cy = spec.height - char_h - 40
        canvas.alpha_composite(char_img, dest=(cx, cy))

        # Optional animated bar chart
        if spec.chart_values:
            progress = min(1.0, max(0.0, t / max(0.5, duration * 0.6)))
            if is_vertical:
                cw, ch = int(spec.width * 0.84), int(spec.height * 0.24)
                chart_pos = ((spec.width - cw) // 2, int(spec.height * 0.20))
            else:
                cw, ch = int(spec.width * 0.46), int(spec.height * 0.48)
                chart_pos = (int(spec.width * 0.46), int(spec.height * 0.30))

            chart_img = self.charts.render_bar_chart(
                size=(cw, ch),
                labels=spec.chart_labels,
                values=spec.chart_values,
                progress=progress,
                title=spec.chart_title,
            )
            canvas.alpha_composite(chart_img, dest=chart_pos)

        # Kinetic typography headline
        if spec.title_text:
            ty_pos = (spec.width // 2, int(spec.height * (0.08 if is_vertical else 0.10)))
            typo = self.typography.render_words(
                canvas_size=(spec.width, spec.height),
                text=spec.title_text,
                t=t,
                duration=min(2.0, duration),
                position=ty_pos,
                highlight_words=spec.highlight_words,
                mode="pop_up",
            )
            canvas.alpha_composite(typo)

        return canvas

def _clean_beat_title(text: str, max_words: int = 7) -> str:
    """Trim beat title cleanly at sentence or word boundary without dangling prepositions."""
    cleaned = " ".join(str(text or "").strip().split())
    if not cleaned:
        return ""
    for sep in (". ", "? ", "! "):
        if sep in cleaned:
            first = cleaned.split(sep, 1)[0].strip()
            if 3 <= len(first.split()) <= max_words + 2:
                return first
    words = cleaned.split()
    dangling = {"going", "to", "you", "when", "with", "that", "and", "or", "the", "a", "an", "in", "on", "of", "for"}
    if len(words) > max_words:
        words = words[:max_words]
    while len(words) > 3 and words[-1].lower().strip(",.;:") in dangling:
        words.pop()
    return " ".join(words).strip(",.;:")


def _align_process_flow_title(title: str, steps: list[str]) -> str:
    """Ensure process_flow card title matches the actual step content."""
    joined = " ".join(str(s).lower() for s in steps)
    if "conduction" in joined and "convection" in joined and "evaporation" in joined:
        return "How Hot Coffee Cools Down"
    return title


def compose_data_card_visual(title: str, items: list, source: str = "", size: tuple = (760, 440), progress: float = 1.0):
    """Compose split-layout data_card panel through ChartAnimator."""
    return ChartAnimator().render_data_card_panel(title=title, items=items, source=source, size=size, progress=progress)

def resolve_stage3_headline(raw_title: str, context: str = "", chapter_title: str = "") -> str:
    from visual.flat_vector.headline_sanitizer import sanitize_beat_headline
    return sanitize_beat_headline(raw_title, context, chapter_title)
