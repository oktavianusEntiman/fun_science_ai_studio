"""Generates original 1280x720 (16:9) high-contrast YouTube thumbnails for FizzleTheory."""

import math
from pathlib import Path
from typing import Optional
from PIL import Image, ImageDraw

from ai.storyboard_generator import CharacterProfile
from visual.character_engine import CharacterEngine
from visual.infographic_engine import load_ui_font


class ThumbnailGenerator:
    """Composes high-contrast 1280x720 thumbnails combining original character art and bold typography."""

    WIDTH = 1280
    HEIGHT = 720

    def __init__(self, characters_dir: Optional[Path] = None) -> None:
        self.char_engine = CharacterEngine(characters_dir or Path("assets/characters"))

    @staticmethod
    def _extract_punchy_headline(selected_title: str, concept_headline: Optional[str] = None) -> str:
        """Keep thumbnail text strictly 3-4 high-impact uppercase words."""
        if concept_headline and 2 <= len(concept_headline.split()) <= 5:
            return concept_headline.strip().upper()
        stop_words = {"why", "how", "what", "the", "a", "an", "do", "does", "is", "are", "of", "to", "in"}
        words = [w.strip("?!.,:;\"'") for w in selected_title.split()]
        keywords = [w for w in words if w.lower() not in stop_words and w]
        chosen = keywords[:3] if len(keywords) >= 2 else words[:4]
        return " ".join(chosen).upper() or "FIZZLETHEORY"

    def generate(
        self,
        selected_title: str,
        output_png: Path,
        character: Optional[CharacterProfile] = None,
        concept_headline: Optional[str] = None,
        accent_seed: int = 0,
    ) -> Path:
        """Render and save a 1280x720 PNG thumbnail."""
        output_png.parent.mkdir(parents=True, exist_ok=True)
        canvas = Image.new("RGBA", (self.WIDTH, self.HEIGHT))
        draw = ImageDraw.Draw(canvas)

        palettes = [
            ((11, 19, 43), (29, 78, 216), (250, 204, 21)),   # Deep Navy -> Electric Blue + Yellow
            ((17, 24, 39), (124, 58, 237), (56, 189, 248)),   # Charcoal -> Vivid Violet + Cyan
            ((15, 23, 42), (14, 116, 144), (251, 146, 60)),   # Slate -> Deep Teal + Orange
        ]
        c_top, c_bot, c_accent = palettes[accent_seed % len(palettes)]

        for y in range(self.HEIGHT):
            ratio = y / float(self.HEIGHT - 1)
            r = int(c_top[0] + (c_bot[0] - c_top[0]) * ratio)
            g = int(c_top[1] + (c_bot[1] - c_top[1]) * ratio)
            b = int(c_top[2] + (c_bot[2] - c_top[2]) * ratio)
            draw.line([(0, y), (self.WIDTH, y)], fill=(r, g, b, 255))

        cx_spot, cy_spot = 960, 380
        for radius, alpha in [(340, 28), (240, 45), (150, 70)]:
            draw.ellipse(
                [cx_spot - radius, cy_spot - radius, cx_spot + radius, cy_spot + radius],
                fill=(c_accent[0], c_accent[1], c_accent[2], alpha),
            )

        for angle_deg in (-28, 28, 84):
            rad = math.radians(angle_deg)
            pts = []
            for step in range(61):
                theta = (step / 60.0) * 2 * math.pi
                ox = 185 * math.cos(theta)
                oy = 62 * math.sin(theta)
                rx = cx_spot + ox * math.cos(rad) - oy * math.sin(rad)
                ry = cy_spot - 60 + ox * math.sin(rad) + oy * math.cos(rad)
                pts.append((rx, ry))
            draw.line(pts, fill=(255, 255, 255, 95), width=4)

        active_char = character or CharacterProfile(
            character_id="char_nova",
            name="Professor Nova",
            role="Science Host",
            description="Original stylized 2D scientist host",
            color_palette=["#2563EB", "#FBBF24", "#1E293B", "#F8FAFC"],
            proportions="2.5-head stylized vector proportions",
            clothing="White lab coat over blue sweater",
            facial_features="Round glasses and expressive eyebrows",
            expression_states=["surprised"],
            animation_states=["pointing_diagram"],
        )
        self.char_engine.draw_character(
            canvas=canvas,
            profile=active_char,
            center_x=965,
            bottom_y=715,
            scale=1.42,
            t_seconds=0.8,
            expression="surprised",
            is_speaking=True,
            pointing=False,
        )

        headline = self._extract_punchy_headline(selected_title, concept_headline)
        words = headline.split()
        if len(words) <= 2:
            lines = words
        else:
            mid = math.ceil(len(words) / 2)
            lines = [" ".join(words[:mid]), " ".join(words[mid:])]

        # Lencana Brand FizzleTheory di sudut kiri atas
        badge_font = load_ui_font(28, bold=True)
        draw.rounded_rectangle(
            [64, 76, 330, 126],
            radius=12,
            fill=(c_accent[0], c_accent[1], c_accent[2], 255),
        )
        draw.text((86, 85), "FIZZLETHEORY", fill=(15, 23, 42, 255), font=badge_font)

        big_font = load_ui_font(88, bold=True)
        y_cursor = 165
        for idx, line_text in enumerate(lines[:3]):
            fill_col = (255, 255, 255, 255) if idx == 0 else (c_accent[0], c_accent[1], c_accent[2], 255)
            for dx in (-4, 0, 4):
                for dy in (-4, 0, 4):
                    if dx != 0 or dy != 0:
                        draw.text((64 + dx, y_cursor + dy), line_text, fill=(9, 13, 22, 255), font=big_font)
            draw.text((64, y_cursor), line_text, fill=fill_col, font=big_font)
            y_cursor += 108

        sub_font = load_ui_font(30, bold=True)
        draw.rounded_rectangle(
            [64, 575, 675, 642],
            radius=14,
            fill=(15, 23, 42, 225),
            outline=(255, 255, 255, 160),
            width=2,
        )
        draw.text((88, 591), "WHAT REALLY HAPPENS INSIDE?", fill=(248, 250, 252, 255), font=sub_font)

        canvas.convert("RGB").save(output_png, format="PNG", optimize=True)
        return output_png