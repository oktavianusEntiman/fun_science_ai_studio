"""1920x1080 30 FPS Kok Bisa-inspired Chibi story-scene & data-visualization compositor."""

import math
from pathlib import Path
from typing import Dict, List, Optional, Union
import numpy as np
from PIL import Image, ImageDraw

from ai.storyboard_generator import CharacterProfile, StoryboardScene
from visual.character_engine import CharacterEngine
from visual.infographic_engine import InfographicEngine, load_ui_font


def ease_out_back(t: float) -> float:
    t = max(0.0, min(1.0, t))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


class AnimationEngine:
    """Composites story-driven Chibi illustrations for narrative scenes and crisp charts for data scenes."""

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
        key = f"{style}_{scene_number % 4}"
        if key in self._bg_cache:
            return self._bg_cache[key].copy()

        themes = [
            ((24, 38, 72), (37, 63, 118), (56, 189, 248)),
            ((30, 34, 68), (58, 52, 128), (250, 204, 21)),
            ((20, 48, 58), (28, 84, 96), (52, 211, 153)),
            ((34, 30, 62), (76, 48, 112), (244, 114, 182)),
        ]
        top_c, mid_c, accent_c = themes[scene_number % len(themes)]

        grad = np.zeros((self.height, self.width, 4), dtype=np.uint8)
        y_ratios = np.linspace(0.0, 1.0, self.height)[:, None]
        for ch in range(3):
            grad[:, :, ch] = (top_c[ch] + (mid_c[ch] - top_c[ch]) * y_ratios).astype(np.uint8)
        grad[:, :, 3] = 255
        img = Image.fromarray(grad, mode="RGBA")
        draw = ImageDraw.Draw(img, "RGBA")

        for gx in range(0, self.width, 120):
            draw.line([(gx, 0), (gx, self.height)], fill=(255, 255, 255, 10), width=2)
        for gy in range(0, self.height, 120):
            draw.line([(0, gy), (self.width, gy)], fill=(255, 255, 255, 10), width=2)

        draw.ellipse([-260, 820, 1180, 1340], fill=(accent_c[0], accent_c[1], accent_c[2], 32))
        draw.ellipse([740, 850, 2240, 1380], fill=(15, 23, 42, 95))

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

    @staticmethod
    def _detect_story_motif(scene: StoryboardScene) -> str:
        """Infer visual story illustration theme from narration & visual description."""
        blob = f"{scene.narration_segment} {scene.visual_description} {scene.chapter_title}".lower()
        if any(k in blob for k in ("slushie", "ice", "cold", "freeze", "sip", "drink", "summer")):
            return "cold_stimulus"
        if any(k in blob for k in ("brain", "nerve", "trigeminal", "blood", "vessel", "artery", "pain", "signal")):
            return "brain_nerve"
        if any(k in blob for k in ("study", "experiment", "scientist", "research", "percent", "data")):
            return "experiment_lab"
        return "curiosity_story"

    def _draw_story_illustration_stage(
        self,
        canvas: Image.Image,
        scene: StoryboardScene,
        motif: str,
        progress: float,
        t_seconds: float,
    ) -> None:
        """Draw full-stage story visuals illustrating what is happening instead of a static prompter box."""
        draw = ImageDraw.Draw(canvas, "RGBA")
        cx, cy = 1260, 460
        pulse = 1.0 + 0.06 * math.sin(t_seconds * 4.5)

        # Glowing circular story spotlight (no white presentation card!)
        for r, alpha in [(310, 26), (225, 42), (145, 65)]:
            rad = int(r * pulse)
            draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(56, 189, 248, alpha))

        if motif == "cold_stimulus":
            # Animated Ice Crystals & Cold Wave Ripples
            for ring in range(3):
                wave_r = int(((t_seconds * 95 + ring * 90) % 280) + 40)
                fade = max(20, int(190 * (1.0 - wave_r / 320.0)))
                draw.ellipse(
                    [cx - wave_r, cy - wave_r, cx + wave_r, cy + wave_r],
                    outline=(125, 211, 252, fade),
                    width=5,
                )
            # Giant stylized icy drink / snowflake emblem
            for arm in range(6):
                ang = math.radians(arm * 60 + t_seconds * 18.0)
                ex = int(cx + math.cos(ang) * 145)
                ey = int(cy + math.sin(ang) * 145)
                draw.line([(cx, cy), (ex, ey)], fill=(224, 242, 254, 235), width=10)
                draw.ellipse([ex - 14, ey - 14, ex + 14, ey + 14], fill=(56, 189, 248, 255))

        elif motif == "brain_nerve":
            # Animated Stylized Brain Lobes + Firing Nerve Lightning Bolt
            lobe_r = int(125 * pulse)
            draw.ellipse(
                [cx - lobe_r - 35, cy - lobe_r + 10, cx + 25, cy + lobe_r - 10],
                fill=(244, 114, 182, 235),
                outline=(255, 255, 255, 210),
                width=4,
            )
            draw.ellipse(
                [cx - 25, cy - lobe_r, cx + lobe_r + 40, cy + lobe_r],
                fill=(236, 72, 153, 235),
                outline=(255, 255, 255, 210),
                width=4,
            )
            # Pulsing nerve signal bolt shooting up to brain
            bolt_y = int(math.sin(t_seconds * 9.0) * 10)
            draw.polygon(
                [
                    (cx - 20, cy + 190 + bolt_y),
                    (cx + 28, cy + 75 + bolt_y),
                    (cx - 6, cy + 75 + bolt_y),
                    (cx + 34, cy - 35 + bolt_y),
                    (cx - 32, cy + 95 + bolt_y),
                    (cx + 4, cy + 95 + bolt_y),
                ],
                fill=(250, 204, 21, 255),
                outline=(15, 23, 42, 255),
            )

        elif motif == "experiment_lab":
            # Animated Bubbling Science Flask + Comparison Magnifier
            draw.polygon(
                [(cx - 35, cy - 130), (cx + 35, cy - 130), (cx + 125, cy + 130), (cx - 125, cy + 130)],
                fill=(52, 211, 153, 215),
                outline=(255, 255, 255, 230),
            )
            for b_i in range(6):
                by = int(cy + 100 - ((t_seconds * 85 + b_i * 42) % 210))
                bx = int(cx + math.sin(t_seconds * 3.0 + b_i) * 45)
                br = 10 + (b_i % 3) * 5
                draw.ellipse([bx - br, by - br, bx + br, by + br], fill=(209, 250, 229, 220))

        else:
            # Curiosity Orbiting Thought Bubbles & Question Emblem
            q_font = load_ui_font(150, bold=True)
            bob_q = int(math.sin(t_seconds * 3.5) * 14)
            draw.text((cx - 42, cy - 95 + bob_q), "?", fill=(250, 204, 21, 245), font=q_font)

        # Floating clean keyword pills (maximum 2 concise callouts, zero slide boxes)
        pill_font = load_ui_font(30, bold=True)
        keywords = [k.strip() for k in scene.on_screen_text if k.strip()][:2]
        pill_positions = [(880, 170), (1320, 720)]
        for idx, kw in enumerate(keywords):
            if progress < idx * 0.25:
                continue
            px, py = pill_positions[idx]
            py_anim = py + int(math.sin(t_seconds * 2.5 + idx) * 8)
            short_kw = kw[:26]
            box_w = len(short_kw) * 16 + 48
            draw.rounded_rectangle(
                [px, py_anim, px + box_w, py_anim + 64],
                radius=32,
                fill=(15, 23, 42, 220),
                outline=(250, 204, 21, 220),
                width=3,
            )
            draw.text((px + 24, py_anim + 14), short_kw, fill=(248, 250, 252, 255), font=pill_font)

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
        """Render a single 1920x1080 frame alternating between full story illustrations and data visuals."""
        progress = min(1.0, max(0.0, t_seconds / max(0.1, duration_seconds)))
        eased_in = ease_out_back(min(1.0, progress * 3.2))

        canvas = self._get_modern_studio_background(scene.visual_style, scene.scene_number)
        draw = ImageDraw.Draw(canvas, "RGBA")

        for p_idx in range(12):
            px = int((p_idx * 167 + t_seconds * (14 + p_idx % 3 * 5)) % self.width)
            py = int((p_idx * 97 + math.sin(t_seconds * 0.8 + p_idx) * 22) % self.height)
            r = 8 + (p_idx % 4) * 6
            draw.ellipse([px - r, py - r, px + r, py + r], fill=(255, 255, 255, 22))

        primary_char = self._select_primary_character(scene, characters)

        if scene.infographic_template == "channel_opening_bumper":
            self._draw_channel_opening_bumper(canvas, scene, primary_char, progress, t_seconds)
            return canvas.convert("RGB")

        is_cartoon_story = scene.visual_style == "cartoon_storytelling"
        motif = self._detect_story_motif(scene)

        if progress < 0.30:
            expr = "curious"
        elif progress < 0.72:
            expr = "surprised" if "!" in scene.narration_segment else "curious"
        else:
            expr = "happy"

        flow_asset = self._find_optional_flow_asset(scene.scene_id)
        if flow_asset is not None:
            try:
                imported = Image.open(flow_asset).convert("RGBA").resize((1240, 720))
                canvas.alpha_composite(imported, dest=(600, 155))
            except Exception:
                pass
        elif is_cartoon_story:
            # Full-stage dynamic story illustration (no white prompter card)
            self._draw_story_illustration_stage(canvas, scene, motif, progress, t_seconds)
        else:
            # Data visualization, charts, and structured scientific diagrams
            panel_size = (1240, 740)
            slide_offset_x = int((1.0 - min(1.0, eased_in)) * 75)
            info_panel = self.info_engine.render_infographic_panel(
                scene=scene,
                progress=progress,
                panel_size=panel_size,
            )
            canvas.alpha_composite(info_panel, dest=(600 + slide_offset_x, 145))

        if primary_char is not None:
            char_x = int((430 if is_cartoon_story else 290) - (1.0 - min(1.0, eased_in)) * 55)
            char_scale = 1.36 if is_cartoon_story else 1.08
            prop_name = "slushie" if (is_cartoon_story and motif == "cold_stimulus") else ""
            self.char_engine.draw_character(
                canvas=canvas,
                profile=primary_char,
                center_x=char_x,
                bottom_y=1025,
                scale=char_scale,
                t_seconds=t_seconds,
                expression=expr,
                is_speaking=True,
                pointing=not is_cartoon_story,
                holding_prop=prop_name,
            )

        if is_final_scene or "outro" in scene.chapter_title.lower():
            self._draw_outro_cta_overlay(canvas, progress, t_seconds)

        fade_alpha = 0
        if progress < 0.03:
            fade_alpha = int((1.0 - (progress / 0.03)) * 160)
        elif progress > 0.97:
            fade_alpha = int(((progress - 0.97) / 0.03) * 160)

        if fade_alpha > 0:
            fade_layer = Image.new("RGBA", (self.width, self.height), (12, 18, 34, fade_alpha))
            canvas = Image.alpha_composite(canvas, fade_layer)

        return canvas.convert("RGB")