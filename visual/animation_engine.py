"""1920x1080 30 FPS modern flat-vector & Chibi motion compositor without school-slide titles."""

import math
from pathlib import Path
from typing import Dict, List, Optional, Union
import numpy as np
from PIL import Image, ImageDraw

from ai.storyboard_generator import CharacterProfile, StoryboardScene
from visual.character_engine import CharacterEngine
from visual.infographic_engine import InfographicEngine, load_ui_font


def ease_out_back(t: float) -> float:
    """Smooth spring-like ease-out curve for modern motion graphics."""
    t = max(0.0, min(1.0, t))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


class AnimationEngine:
    """Composites flat-vector layered studio backgrounds, Chibi host, and floating data cards."""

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

    def _get_modern_studio_background(self, style: str, scene_number: int) -> Image.Image:
        """Render clean, layered flat-vector studio backdrop inspired by Kok Bisa?."""
        key = f"{style}_{scene_number % 4}"
        if key in self._bg_cache:
            return self._bg_cache[key].copy()

        themes = [
            ((24, 38, 72), (37, 63, 118), (56, 189, 248)),   # Crisp Cobalt Studio
            ((30, 34, 68), (58, 52, 128), (250, 204, 21)),   # Royal Indigo & Gold
            ((20, 48, 58), (28, 84, 96), (52, 211, 153)),    # Deep Teal Science Lab
            ((34, 30, 62), (76, 48, 112), (244, 114, 182)),  # Warm Plum Curiosity
        ]
        top_c, mid_c, accent_c = themes[scene_number % len(themes)]

        grad = np.zeros((self.height, self.width, 4), dtype=np.uint8)
        y_ratios = np.linspace(0.0, 1.0, self.height)[:, None]
        for ch in range(3):
            grad[:, :, ch] = (top_c[ch] + (mid_c[ch] - top_c[ch]) * y_ratios).astype(np.uint8)
        grad[:, :, 3] = 255
        img = Image.fromarray(grad, mode="RGBA")
        draw = ImageDraw.Draw(img, "RGBA")

        # Subtle architectural grid lines
        for gx in range(0, self.width, 120):
            draw.line([(gx, 0), (gx, self.height)], fill=(255, 255, 255, 12), width=2)
        for gy in range(0, self.height, 120):
            draw.line([(0, gy), (self.width, gy)], fill=(255, 255, 255, 12), width=2)

        # Layered flat-vector studio floor hills
        draw.ellipse(
            [-260, 820, 1180, 1340],
            fill=(accent_c[0], accent_c[1], accent_c[2], 32),
        )
        draw.ellipse(
            [740, 850, 2240, 1380],
            fill=(15, 23, 42, 95),
        )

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
        """Render the consistent 3.5-second FizzleTheory opening screen."""
        draw = ImageDraw.Draw(canvas, "RGBA")
        eased = ease_out_back(min(1.0, progress * 1.6))
        cx, cy = self.width // 2, self.height // 2 - 40

        for idx, base_r in enumerate((190, 270, 350)):
            r = int(base_r * max(0.2, 0.4 + 0.6 * eased))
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
                ox = 230 * max(0.1, eased) * math.cos(theta)
                oy = 72 * max(0.1, eased) * math.sin(theta)
                rx = cx + ox * math.cos(rad) - oy * math.sin(rad)
                ry = cy + ox * math.sin(rad) + oy * math.cos(rad)
                pts.append((rx, ry))
            draw.line(pts, fill=(250, 204, 21, 185), width=4)

        if primary_char is not None:
            char_x = int(-140 + 390 * min(1.0, progress * 1.8))
            self.char_engine.draw_character(
                canvas=canvas,
                profile=primary_char,
                center_x=char_x,
                bottom_y=1050,
                scale=1.18,
                t_seconds=t_seconds,
                expression="happy",
                is_speaking=False,
                pointing=True,
            )

        brand_font = load_ui_font(68, bold=True)
        sub_font = load_ui_font(36, bold=True)
        card_w = int(920 * max(0.1, eased))
        if card_w > 120:
            draw.rounded_rectangle(
                [cx - card_w // 2, cy - 78, cx + card_w // 2, cy + 98],
                radius=28,
                fill=(15, 23, 42, 240),
                outline=(250, 204, 21, 255),
                width=4,
            )
            if progress > 0.22:
                draw.text(
                    (cx - 265, cy - 54),
                    "FIZZLETHEORY",
                    fill=(250, 204, 21, 255),
                    font=brand_font,
                )
                draw.text(
                    (cx - 220, cy + 32),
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
        """Render friendly animated Like & Subscribe pills on the final scene."""
        draw = ImageDraw.Draw(canvas, "RGBA")
        eased = ease_out_back(min(1.0, progress * 2.0))
        pulse = 1.0 + 0.04 * math.sin(t_seconds * 5.0)
        card_y = int(1080 - 200 * eased)

        like_w = int(280 * pulse)
        draw.rounded_rectangle(
            [540, card_y, 540 + like_w, card_y + 84],
            radius=24,
            fill=(37, 99, 235, 245),
            outline=(255, 255, 255, 230),
            width=3,
        )
        btn_font = load_ui_font(34, bold=True)
        draw.text((585, card_y + 22), "LIKE VIDEO", fill=(255, 255, 255, 255), font=btn_font)

        sub_w = int(340 * pulse)
        draw.rounded_rectangle(
            [860, card_y, 860 + sub_w, card_y + 84],
            radius=24,
            fill=(220, 38, 38, 245),
            outline=(255, 255, 255, 230),
            width=3,
        )
        draw.text((905, card_y + 22), "SUBSCRIBE +", fill=(255, 255, 255, 255), font=btn_font)

    def render_frame(
        self,
        scene: StoryboardScene,
        characters: Union[Dict[str, CharacterProfile], List[CharacterProfile]],
        t_seconds: float,
        duration_seconds: float,
        is_final_scene: bool = False,
    ) -> Image.Image:
        """Render a single 1920x1080 RGB PIL Image frame without school-slide chapter labels."""
        progress = min(1.0, max(0.0, t_seconds / max(0.1, duration_seconds)))
        eased_in = ease_out_back(min(1.0, progress * 3.2))

        canvas = self._get_modern_studio_background(scene.visual_style, scene.scene_number)
        draw = ImageDraw.Draw(canvas, "RGBA")

        # Subtle floating bokeh circles
        for p_idx in range(12):
            px = int((p_idx * 167 + t_seconds * (14 + p_idx % 3 * 5)) % self.width)
            py = int((p_idx * 97 + math.sin(t_seconds * 0.8 + p_idx) * 22) % self.height)
            r = 8 + (p_idx % 4) * 6
            draw.ellipse([px - r, py - r, px + r, py + r], fill=(255, 255, 255, 22))

        primary_char = self._select_primary_character(scene, characters)

        if scene.infographic_template == "channel_opening_bumper":
            self._draw_channel_opening_bumper(canvas, scene, primary_char, progress, t_seconds)
            return canvas.convert("RGB")

        is_cartoon_focus = scene.visual_style == "cartoon_storytelling"
        panel_size = (1040, 680) if is_cartoon_focus else (1240, 740)
        base_x = 800 if is_cartoon_focus else 600
        base_y = 175 if is_cartoon_focus else 145
        slide_offset_x = int((1.0 - min(1.0, eased_in)) * 75)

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
            char_x = int((395 if is_cartoon_focus else 290) - (1.0 - min(1.0, eased_in)) * 55)
            char_scale = 1.32 if is_cartoon_focus else 1.08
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

        # Clean cinema crossfade without any "CHAPTER X: ..." text overlay
        fade_alpha = 0
        if progress < 0.03:
            fade_alpha = int((1.0 - (progress / 0.03)) * 160)
        elif progress > 0.97:
            fade_alpha = int(((progress - 0.97) / 0.03) * 160)

        if fade_alpha > 0:
            fade_layer = Image.new("RGBA", (self.width, self.height), (12, 18, 34, fade_alpha))
            canvas = Image.alpha_composite(canvas, fade_layer)

        return canvas.convert("RGB")