from __future__ import annotations

import math
from typing import Iterable, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from visual.flat_vector.animation.easing import apply_easing


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "arialbd.ttf",
        "DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


class KineticTypography:
    """Renders animated flat-vector style kinetic typography overlays."""

    def __init__(self, font_size: int = 56) -> None:
        self.font_size = font_size
        self.font = _load_font(font_size)

    def render_words(
        self,
        canvas_size: Tuple[int, int],
        text: str,
        t: float,
        duration: float = 2.0,
        position: Tuple[int, int] = (960, 180),
        color: Tuple[int, int, int, int] = (255, 255, 255, 255),
        highlight_color: Tuple[int, int, int, int] = (250, 204, 21, 255),
        highlight_words: Optional[Iterable[str]] = None,
        mode: str = "pop_up",  # pop_up, slide_up, shake
    ) -> Image.Image:
        width, height = canvas_size
        overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        words: List[str] = [w for w in text.split() if w.strip()]
        if not words:
            return overlay

        hl_set = {w.lower().strip(".,!?") for w in (highlight_words or [])}
        per_word = max(0.08, duration / max(1, len(words)))

        # Measure full line width for centering
        space_w = draw.textbbox((0, 0), " ", font=self.font)[2]
        word_widths = [draw.textbbox((0, 0), w, font=self.font)[2] for w in words]
        total_w = sum(word_widths) + space_w * max(0, len(words) - 1)
        cursor_x = position[0] - total_w // 2
        base_y = position[1]

        for idx, word in enumerate(words):
            start_t = idx * per_word * 0.65
            local_p = (t - start_t) / max(0.18, per_word)
            if local_p <= 0.0:
                cursor_x += word_widths[idx] + space_w
                continue

            eased = apply_easing(min(1.0, local_p), "ease_out_back" if mode == "pop_up" else "ease_out")
            alpha = int(max(0, min(255, 255 * min(1.0, local_p * 1.4))))
            offset_y = 0
            offset_x = 0

            if mode == "pop_up":
                offset_y = int((1.0 - eased) * 24)
            elif mode == "slide_up":
                offset_y = int((1.0 - eased) * 48)
            elif mode == "shake":
                offset_x = int(math.sin(t * 48.0 + idx) * 6 * max(0.0, 1.0 - local_p))

            clean_w = word.lower().strip(".,!?")
            base_c = highlight_color if clean_w in hl_set else color
            fill = (base_c[0], base_c[1], base_c[2], alpha)

            draw.text((cursor_x + offset_x, base_y + offset_y), word, font=self.font, fill=fill)
            cursor_x += word_widths[idx] + space_w

        return overlay


def format_concept_headline(raw_title: str, context: str = "", chapter_title: str = "") -> str:
    from visual.flat_vector.headline_sanitizer import sanitize_beat_headline
    return sanitize_beat_headline(raw_title, context, chapter_title)

def format_subtitle_line(text: str) -> str:
    from visual.flat_vector.headline_sanitizer import capitalize_subtitle
    return capitalize_subtitle(text)
