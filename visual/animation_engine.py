"""1920x1080 30 FPS motion graphics & storytelling compositor with consistent opening bumper & outro CTA."""

import math
from pathlib import Path
from typing import Dict, List, Optional, Union
import numpy as np
from PIL import Image, ImageDraw

from ai.storyboard_generator import CharacterProfile, StoryboardScene
from visual.character_engine import CharacterEngine
from visual.infographic_engine import InfographicEngine, load_ui_font


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - ((1.0 - t) ** 3)


class AnimationEngine:
    """Composites fluid backgrounds, data diagrams, characters, channel bumper, and outro CTA."""

    def __init__(
        self,
        width: int = 1920,
        height: int = 1080,
        characters_dir: Optional[Path] = None,
        flow_imports_dir: Optional[Path] = None,
    ) -> None:
        self.width = width
        self.height = height
        self.char_engine = CharacterEngine(characters_dir or Path("assets/characters"))
        self.info_engine = InfographicEngine()
        self.flow_imports_dir = flow_imports_dir or Path("assets/flow_imports")
        self._bg_cache: Dict[str, Image.Image] = {}

    def _get_gradient_background(self, style: str, scene_number: int) -> Image.Image:
        key = f"{style}_{scene_number % 4}"
        if key in self._bg_cache:
            return self._bg_cache[key].copy()

        palettes = [
            ((12, 20, 38), (28, 48, 88)),
            ((15, 23, 42), (30, 58, 138)),
            ((17, 24, 39), (15, 118, 110)),
            ((20, 22, 42), (67, 56, 202)),
        ]
        top_c, bot_c = palettes[scene_number % len(palettes)]
        grad = np.zeros((self.height, self.width, 4), dtype=np.uint8)
        y_ratios = np.linspace(0.0, 1.0, self.height)[:, None]
        for ch in range(3):
            grad[:, :, ch] = (top_c[ch] + (bot_c[ch] - top_c[ch]) * y_ratios).astype(np.uint8)
        grad[:, :, 3] = 255
        img = Image.fromarray(grad, mode="RGBA")
        self._bg_cache[key] = img
        return img.copy()

    def _find_optional_flow_asset(self, scene_id: str) -> Optional[Path]:
        if not self.flow_imports_dir.exists():
            return None
        for ext in ("*.png", "*.jpg", "*.jpeg"):
            matches = sorted(self.flow_imports_dir.glob(f"{scene_id}*{ext[1:]}"))
            if matches:
                return matches[0]
        return None

    @staticmethod
    def _select_primary_character(
        scene: StoryboardScene,
        characters: Union[Dict[str, CharacterProfile], List[CharacterProfile]],
    ) -> Optional[CharacterProfile]:
        if not characters:
            return None
        if isinstance(characters, dict):
            for ref_id in scene.character_references:
                if ref_id in characters:
                    return characters[ref_id]
            return next(iter(characters.values()))
        for c in characters:
            if c.character_id in scene.character_references:
                return c
        return characters[0]

    def _draw_channel_opening_bumper(
        self,
        canvas: Image.Image,
        scene: StoryboardScene,
        primary_char: Optional[CharacterProfile],
        progress: float,
        t_seconds: float,
    ) -> None:
        """Render the consistent 3.5-second channel opening screen used across all videos."""
        draw = ImageDraw.Draw(canvas, "RGBA")
        eased = ease_out_cubic(min(1.0, progress * 1.6))
        cx, cy = self.width // 2, self.height // 2 - 40

        for idx, base_r in enumerate((190, 270, 350)):
            r = int(base_r * (0.4 + 0.6 * eased))
            alpha = max(30, 140 - idx * 35)
            draw.ellipse(
                [cx - r, cy - r, cx + r, cy + r],
                outline=(56, 189, 248, alpha),
                width=4,
            )

        for angle_deg in (-30, 30, 90):
            rad = math.radians(angle_deg + t_seconds * 45.0)
            pts = []
            for step in range(49):
                theta = (step / 48.0) * 2.0 * math.pi
                ox = 230 * eased * math.cos(theta)
                oy = 72 * eased * math.sin(theta)
                rx = cx + ox * math.cos(rad) - oy * math.sin(rad)
                ry = cy + ox * math.sin(rad) + oy * math.cos(rad)
                pts.append((rx, ry))
            draw.line(pts, fill=(250, 204, 21, 180), width=4)

        if primary_char is not None:
            char_x = int(-120 + 360 * eased)
            self.char_engine.draw_character(
                canvas=canvas,
                profile=primary_char,
                center_x=char_x,
                bottom_y=1060,
                scale=1.15,
                t_seconds=t_seconds,
                expression="happy",
                is_speaking=False,
                pointing=True,
            )

        brand_font = load_ui_font(64, bold=True)
        sub_font = load_ui_font(34, bold=True)
        card_w = int(980 * eased)
        if card_w > 120:
            draw.rounded_rectangle(
                [cx - card_w // 2, cy - 75, cx + card_w // 2, cy + 95],
                radius=24,
                fill=(15, 23, 42, 235),
                outline=(250, 204, 21, 255),
                width=4,
            )
            if eased > 0.55:
                draw.text(
                    (cx - 285, cy - 52),
                    "FIZZLETHEORY",
                    fill=(250, 204, 21, 255),
                    font=brand_font,
                )
                draw.text(
                    (cx - 255, cy + 30),
                    "Curiosity, with a Twist!",
                    fill=(248, 250, 252, 255),
                    font=sub_font,
                )
    def _draw_outro_cta_overlay(
        self,
        canvas: Image.Image,
        progress: float,
        t_seconds: float,
    ) -> None:
        """Render friendly animated Like & Subscribe cards on the final scene."""
        draw = ImageDraw.Draw(canvas, "RGBA")
        eased = ease_out_cubic(min(1.0, progress * 2.0))
        pulse = 1.0 + 0.04 * math.sin(t_seconds * 5.0)
        card_y = int(1080 - 210 * eased)

        like_w = int(280 * pulse)
        draw.rounded_rectangle(
            [520, card_y, 520 + like_w, card_y + 84],
            radius=20,
            fill=(37, 99, 235, 240),
            outline=(255, 255, 255, 220),
            width=3,
        )
        btn_font = load_ui_font(34, bold=True)
        draw.text((565, card_y + 22), "LIKE VIDEO", fill=(255, 255, 255, 255), font=btn_font)

        sub_w = int(340 * pulse)
        draw.rounded_rectangle(
            [840, card_y, 840 + sub_w, card_y + 84],
            radius=20,
            fill=(220, 38, 38, 245),
            outline=(255, 255, 255, 220),
            width=3,
        )
        draw.text((885, card_y + 22), "SUBSCRIBE +", fill=(255, 255, 255, 255), font=btn_font)

    def render_frame(
        self,
        scene: StoryboardScene,
        characters: Union[Dict[str, CharacterProfile], List[CharacterProfile]],
        t_seconds: float,
        duration_seconds: float,
        is_final_scene: bool = False,
    ) -> Image.Image:
        """Render a single 1920x1080 RGB PIL Image frame at timestamp t_seconds."""
        progress = min(1.0, max(0.0, t_seconds / max(0.1, duration_seconds)))
        eased_in = ease_out_cubic(min(1.0, progress * 3.0))

        canvas = self._get_gradient_background(scene.visual_style, scene.scene_number)
        draw = ImageDraw.Draw(canvas, "RGBA")

        for p_idx in range(14):
            px = int((p_idx * 149 + t_seconds * (18 + p_idx % 4 * 6)) % self.width)
            py = int((p_idx * 89 + math.sin(t_seconds + p_idx) * 28) % self.height)
            r = 4 + (p_idx % 4) * 3
            draw.ellipse([px - r, py - r, px + r, py + r], fill=(148, 163, 184, 42))

        primary_char = self._select_primary_character(scene, characters)

        if scene.infographic_template == "channel_opening_bumper":
            self._draw_channel_opening_bumper(canvas, scene, primary_char, progress, t_seconds)
            return canvas.convert("RGB")

        is_cartoon_focus = scene.visual_style == "cartoon_storytelling"
        panel_size = (1040, 660) if is_cartoon_focus else (1260, 720)
        base_x = 800 if is_cartoon_focus else 580
        base_y = 175 if is_cartoon_focus else 155
        slide_offset_x = int((1.0 - eased_in) * 85)

        flow_asset = self._find_optional_flow_asset(scene.scene_id)
        if flow_asset is not None:
            try:
                imported = Image.open(flow_asset).convert("RGBA").resize(panel_size)
                canvas.alpha_composite(imported, dest=(base_x + slide_offset_x, base_y))
            except Exception:
                pass
        else:
            info_panel = self.info_engine.render_infographic_panel(
                scene=scene,
                progress=progress,
                panel_size=panel_size,
            )
            canvas.alpha_composite(info_panel, dest=(base_x + slide_offset_x, base_y))

        if progress < 0.30:
            expr = "curious"
        elif progress < 0.72:
            expr = "surprised" if "!" in scene.narration_segment else "curious"
        else:
            expr = "happy"

        if primary_char is not None:
            char_x = int((390 if is_cartoon_focus else 275) - (1.0 - eased_in) * 60)
            char_scale = 1.28 if is_cartoon_focus else 1.02
            self.char_engine.draw_character(
                canvas=canvas,
                profile=primary_char,
                center_x=char_x,
                bottom_y=1025,
                scale=char_scale,
                t_seconds=t_seconds,
                expression=expr,
                is_speaking=True,
                pointing=True,
            )

        if is_final_scene or "outro" in scene.chapter_title.lower():
            self._draw_outro_cta_overlay(canvas, progress, t_seconds)

        badge_font = load_ui_font(26, bold=True)
        badge_text = f"CHAPTER {scene.scene_number}: {scene.chapter_title.upper()}"
        draw.rounded_rectangle(
            [48, 36, 48 + len(badge_text) * 14 + 36, 86],
            radius=12,
            fill=(15, 23, 42, 215),
            outline=(56, 189, 248, 190),
            width=2,
        )
        draw.text((66, 46), badge_text, fill=(224, 242, 254, 255), font=badge_font)

        fade_alpha = 0
        if progress < 0.04:
            fade_alpha = int((1.0 - (progress / 0.04)) * 180)
        elif progress > 0.96:
            fade_alpha = int(((progress - 0.96) / 0.04) * 180)

        if fade_alpha > 0:
            fade_layer = Image.new("RGBA", (self.width, self.height), (10, 15, 28, fade_alpha))
            canvas = Image.alpha_composite(canvas, fade_layer)

        return canvas.convert("RGB")