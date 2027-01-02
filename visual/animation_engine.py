"""1920x1080 30 FPS action-driven Chibi story compositor & anatomical/data visualizer."""

import logging
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union
import numpy as np
from PIL import Image, ImageDraw

from ai.storyboard_generator import CharacterProfile, StoryboardScene
from visual.character_engine import CharacterEngine
from visual.infographic_engine import InfographicEngine, load_ui_font
from visual.infographic_engine import render_annotated_prop_stage
from visual.prop_library_generator import (
    CHIBI_PROPS_DIR,
    composite_prop_layer,
    resolve_or_generate_scene_prop,
)


def ease_out_back(t: float) -> float:
    t = max(0.0, min(1.0, t))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


class AnimationEngine:
    """Composites dynamic Chibi acting sequences, anatomical cross-sections, and data cards."""

    def __init__(
        self,
        width: int = 1920,
        height: int = 1080,
        characters_dir: Optional[Path] = None,
        flow_imports_dir: Optional[Path] = None,
        props_dir: Optional[Path] = None,
        gemini_client: Optional[object] = None,
        auto_generate_props: bool = True,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.width = width
        self.height = height
        self.char_engine = CharacterEngine(characters_dir or Path("assets/characters"))
        self.info_engine = InfographicEngine()
        self.flow_imports_dir = flow_imports_dir or Path("assets/flow_imports")
        self.props_dir = props_dir or CHIBI_PROPS_DIR
        self.gemini_client = gemini_client
        self.auto_generate_props = auto_generate_props
        self.logger = logger or logging.getLogger("fun_science_ai_studio.visual")
        self._bg_cache: Dict[str, Image.Image] = {}
        self._scene_prop_cache: Dict[str, Optional[Dict[str, object]]] = {}

    def _get_scene_prop(self, scene: StoryboardScene) -> Optional[Dict[str, object]]:
        """Resolve or AI-generate a chibi prop once per scene and cache it for all frames."""
        cache_key = str(getattr(scene, "scene_id", ""))
        if cache_key and cache_key in self._scene_prop_cache:
            return self._scene_prop_cache[cache_key]

        scene_dict = scene.model_dump() if hasattr(scene, "model_dump") else dict(scene.__dict__)
        prop_info = resolve_or_generate_scene_prop(
            scene_dict=scene_dict,
            props_dir=self.props_dir,
            gemini_client=self.gemini_client,
            auto_generate=self.auto_generate_props,
            logger=self.logger,
            style="chibi",
        )
        if cache_key:
            self._scene_prop_cache[cache_key] = prop_info
        return prop_info

    def _draw_chibi_prop(
        self,
        canvas: Image.Image,
        prop_info: Optional[Dict[str, object]],
        is_cartoon_story: bool,
        t_seconds: float,
        progress: float,
        slide_offset_x: int = 0,
    ) -> None:
        """Composite a chibi prop with a gentle bob and soft sticker halo/shadow."""
        if not prop_info:
            return
        role = str(prop_info.get("role", "stage_prop"))
        bob_y = int(math.sin(t_seconds * 2.6) * 8)
        eased = min(1.0, ease_out_back(min(1.0, progress * 3.0)))
        opacity = min(0.98, 0.25 + 0.73 * eased)

        if is_cartoon_story:
            if role == "environment":
                box: Tuple[int, int, int, int] = (900, 175 + bob_y, 1740, 745 + bob_y)
            elif role == "handheld":
                box = (605, 435 + bob_y, 925, 755 + bob_y)
            else:
                box = (980, 195 + bob_y, 1660, 715 + bob_y)
        else:
            if role == "handheld":
                # Keep handheld prop cleanly left of infographic panel (x=600)
                box = (330, 480 + bob_y, 565, 715 + bob_y)
            else:
                # Dedicated right-side companion column, 100% outside the 950px window card (ends at x=1550)
                box = (1586 + slide_offset_x, 360 + bob_y, 1866 + slide_offset_x, 640 + bob_y)

        draw = ImageDraw.Draw(canvas, "RGBA")
        x0, y0, x1, y1 = box
        cx = (x0 + x1) // 2
        cy = (y0 + y1) // 2
        if is_cartoon_story and role != "handheld":
            # Ground shadow only under grounded stage/environment props (never floating under handheld items)
            rx = max(70, int((x1 - x0) * 0.34))
            ry = 22
            draw.ellipse([cx - rx, y1 - 36, cx + rx, y1 - 36 + ry * 2], fill=(10, 15, 28, 72))
        is_pip_box = (not is_cartoon_story) and (role != "handheld")
        if is_pip_box:
            draw.rounded_rectangle(
                [x0 - 12, y0 - 12, x1 + 12, y1 + 12],
                radius=28,
                fill=(15, 23, 42, 185),
                outline=(250, 204, 21, 180),
                width=3,
            )
            composite_prop_layer(
                canvas, prop_info, box, role, opacity=opacity, inner_padding=14, clip_radius=20
            )
            draw.rounded_rectangle(
                [x0 - 12, y0 - 12, x1 + 12, y1 + 12],
                radius=28,
                fill=None,
                outline=(250, 204, 21, 215),
                width=3,
            )
        else:
            composite_prop_layer(canvas, prop_info, box, role, opacity=opacity)

    def _get_modern_studio_background(self, style: str, scene_number: int) -> Image.Image:
        key = f"{style}_{scene_number % 4}"
        if key in self._bg_cache:
            return self._bg_cache[key].copy()

        themes = [
            ((22, 36, 70), (38, 68, 128), (56, 189, 248)),
            ((28, 32, 68), (62, 54, 134), (250, 204, 21)),
            ((18, 46, 58), (28, 88, 102), (52, 211, 153)),
            ((36, 28, 64), (82, 48, 118), (244, 114, 182)),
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

        draw.ellipse([-260, 820, 1180, 1340], fill=(accent_c[0], accent_c[1], accent_c[2], 36))
        draw.ellipse([740, 850, 2240, 1380], fill=(15, 23, 42, 95))

        self._bg_cache[key] = img
        return img.copy()

    def _find_optional_flow_asset(self, scene_id: str, scene_number: Optional[int] = None) -> Optional[Path]:
        """Search project-scoped flow_imports subfolder first, supporting ordered naming space."""
        if not self.flow_imports_dir or not self.flow_imports_dir.exists():
            return None

        # Extract numeric index from scene_id (e.g., 'scene_01' -> 1) if scene_number not passed
        if scene_number is None:
            digits = "".join(ch for ch in scene_id if ch.isdigit())
            scene_number = int(digits) if digits else 0

        ordered_prefix = f"{scene_number:02d}_{scene_id}" if scene_number > 0 else scene_id
        patterns = [
            f"{ordered_prefix}.*",
            f"{scene_id}.*",
            f"{scene_number:02d}_*.*" if scene_number > 0 else f"{scene_id}*.*",
            f"{scene_id}*.*",
        ]
        valid_exts = {".png", ".jpg", ".jpeg", ".webp"}
        for pat in patterns:
            for match in sorted(self.flow_imports_dir.glob(pat)):
                if match.suffix.lower() in valid_exts:
                    return match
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
        blob = f"{scene.narration_segment} {scene.visual_description} {scene.chapter_title}".lower()
        if any(k in blob for k in ("slushie", "ice", "cold", "freeze", "sip", "drink", "summer", "gulp")):
            return "cold_stimulus"
        if any(k in blob for k in ("brain", "nerve", "trigeminal", "blood", "vessel", "artery", "pain", "palate", "forehead")):
            return "brain_nerve"
        if any(k in blob for k in ("warm", "tongue", "water", "stop", "relief", "fix", "cure", "trick")):
            return "warm_relief"
        if any(k in blob for k in ("study", "experiment", "scientist", "research", "percent", "data", "migraine")):
            return "experiment_lab"
        return "curiosity_story"

    def _draw_anatomical_head_diagram(
        self,
        canvas: Image.Image,
        scene: StoryboardScene,
        progress: float,
        t_seconds: float,
    ) -> None:
        """Draw a stylized head cross-section showing palate cooling -> trigeminal nerve -> forehead referred pain."""
        draw = ImageDraw.Draw(canvas, "RGBA")
        cx, cy = 1280, 490
        pulse = 1.0 + 0.05 * math.sin(t_seconds * 5.0)

        # Stylized translucent head profile silhouette
        draw.ellipse(
            [cx - 210, cy - 260, cx + 220, cy + 210],
            fill=(248, 250, 252, 34),
            outline=(148, 163, 184, 180),
            width=4,
        )
        # Jaw / mouth profile cutout
        draw.rounded_rectangle(
            [cx - 235, cy + 20, cx - 60, cy + 160],
            radius=36,
            fill=(248, 250, 252, 34),
            outline=(148, 163, 184, 180),
            width=4,
        )

        # Brain organ inside skull
        b_rad = int(135 * pulse)
        draw.ellipse(
            [cx - 80, cy - 215, cx + 165, cy - 15],
            fill=(244, 114, 182, 225),
            outline=(255, 255, 255, 230),
            width=4,
        )

        # Roof of mouth (Palate) cold spot
        palate_pt = (cx - 145, cy + 55)
        forehead_pt = (cx - 155, cy - 135)
        ganglion_pt = (cx - 45, cy - 30)

        # Glowing cold blue zone on palate
        cold_r = int(28 + 10 * math.sin(t_seconds * 6.0))
        draw.ellipse(
            [palate_pt[0] - cold_r, palate_pt[1] - cold_r, palate_pt[0] + cold_r, palate_pt[1] + cold_r],
            fill=(56, 189, 248, 235),
            outline=(224, 242, 254, 255),
            width=3,
        )

        # Trigeminal nerve pathway: Palate -> Ganglion -> Forehead
        draw.line([palate_pt, ganglion_pt, forehead_pt], fill=(250, 204, 21, 255), width=8)
        draw.ellipse(
            [ganglion_pt[0] - 16, ganglion_pt[1] - 16, ganglion_pt[0] + 16, ganglion_pt[1] + 16],
            fill=(250, 204, 21, 255),
            outline=(15, 23, 42, 255),
            width=3,
        )

        # Animated nerve signal spark traveling from palate to forehead
        sig_t = (t_seconds * 1.4) % 1.0
        if sig_t < 0.5:
            u = sig_t * 2.0
            sx = int(palate_pt[0] + (ganglion_pt[0] - palate_pt[0]) * u)
            sy = int(palate_pt[1] + (ganglion_pt[1] - palate_pt[1]) * u)
        else:
            u = (sig_t - 0.5) * 2.0
            sx = int(ganglion_pt[0] + (forehead_pt[0] - ganglion_pt[0]) * u)
            sy = int(ganglion_pt[1] + (forehead_pt[1] - ganglion_pt[1]) * u)
        draw.ellipse([sx - 13, sy - 13, sx + 13, sy + 13], fill=(239, 68, 68, 255))

        # Forehead referred-pain flash ring
        pain_r = int(34 + 14 * abs(math.sin(t_seconds * 7.0)))
        draw.ellipse(
            [forehead_pt[0] - pain_r, forehead_pt[1] - pain_r, forehead_pt[0] + pain_r, forehead_pt[1] + pain_r],
            outline=(248, 113, 113, 245),
            width=5,
        )

        # Clean anatomical callout tags
        tag_font = load_ui_font(26, bold=True)
        callouts = [
            (forehead_pt[0] - 250, forehead_pt[1] - 24, "Referred Pain (Forehead)"),
            (palate_pt[0] - 250, palate_pt[1] + 12, "Cold Palate Trigger"),
            (ganglion_pt[0] + 35, ganglion_pt[1] - 18, "Trigeminal Nerve"),
        ]
        for tx, ty, label in callouts:
            clean_label = str(label or "").strip()
            if not clean_label:
                continue
            _tb = draw.textbbox((0, 0), clean_label, font=tag_font)
            bw = (_tb[2] - _tb[0]) + 56
            draw.rounded_rectangle([tx, ty, tx + bw, ty + 48], radius=24, fill=(15, 23, 42, 225), outline=(250, 204, 21, 210), width=2)
            draw.text((tx + 20, ty + 10), clean_label, fill=(248, 250, 252, 255), font=tag_font)

    def _draw_story_action_stage(
        self,
        canvas: Image.Image,
        scene: StoryboardScene,
        motif: str,
        progress: float,
        t_seconds: float,
    ) -> None:
        """Render dynamic visual events matching what the Chibi character is currently acting out."""
        if motif == "brain_nerve":
            self._draw_anatomical_head_diagram(canvas, scene, progress, t_seconds)
            return

        draw = ImageDraw.Draw(canvas, "RGBA")
        cx, cy = 1310, 470

        if motif == "cold_stimulus":
            if progress < 0.42:
                # Phase 1: Refreshing icy slushie & summer sun vibes while sipping
                draw.ellipse([cx - 120, cy - 120, cx + 120, cy + 120], fill=(56, 189, 248, 55))
                for ring in range(2):
                    r = 140 + ring * 55 + int(math.sin(t_seconds * 4.0) * 10)
                    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(125, 211, 252, 130), width=4)
            else:
                # Phase 2 (>42%): Sudden Brain Freeze shockwave & frost burst!
                for ring in range(3):
                    wave_r = int(((t_seconds * 140 + ring * 95) % 310) + 45)
                    fade = max(25, int(225 * (1.0 - wave_r / 355.0)))
                    draw.ellipse(
                        [cx - wave_r, cy - wave_r, cx + wave_r, cy + wave_r],
                        outline=(125, 211, 252, fade),
                        width=6,
                    )
                for arm in range(6):
                    ang = math.radians(arm * 60 + t_seconds * 35.0)
                    ex = int(cx + math.cos(ang) * 165)
                    ey = int(cy + math.sin(ang) * 165)
                    draw.line([(cx, cy), (ex, ey)], fill=(224, 242, 254, 245), width=11)
                    draw.ellipse([ex - 16, ey - 16, ex + 16, ey + 16], fill=(56, 189, 248, 255))

        elif motif == "warm_relief":
            # Warm sun waves melting away ice cube
            for ring in range(3):
                wr = int(((t_seconds * 95 + ring * 85) % 270) + 50)
                fade = max(25, int(210 * (1.0 - wr / 320.0)))
                draw.ellipse([cx - wr, cy - wr, cx + wr, cy + wr], outline=(251, 191, 36, fade), width=6)
            draw.ellipse([cx - 95, cy - 95, cx + 95, cy + 95], fill=(245, 158, 11, 240))
            draw.ellipse([cx - 65, cy - 65, cx + 65, cy + 65], fill=(254, 240, 138, 255))

        elif motif == "experiment_lab":
            draw.polygon(
                [(cx - 38, cy - 135), (cx + 38, cy - 135), (cx + 130, cy + 135), (cx - 130, cy + 135)],
                fill=(52, 211, 153, 225),
                outline=(255, 255, 255, 240),
            )
            for b_i in range(7):
                by = int(cy + 105 - ((t_seconds * 95 + b_i * 38) % 220))
                bx = int(cx + math.sin(t_seconds * 3.2 + b_i) * 48)
                br = 10 + (b_i % 3) * 5
                draw.ellipse([bx - br, by - br, bx + br, by + br], fill=(209, 250, 229, 235))

        else:
            q_font = load_ui_font(160, bold=True)
            bob_q = int(math.sin(t_seconds * 1.4) * 4)
            draw.text((cx - 45, cy - 100 + bob_q), "?", fill=(250, 204, 21, 250), font=q_font)

        # Floating concise story labels (max 2)
        pill_font = load_ui_font(30, bold=True)
        keywords = [k.strip() for k in scene.on_screen_text if k.strip()][:2]
        pill_positions = [(950, 160), (1260, 755)]
        for idx, kw in enumerate(keywords):
            if progress < idx * 0.25:
                continue
            px, py = pill_positions[idx]
            py_anim = py + int(math.sin(t_seconds * 2.8 + idx) * 8)
            from visual.infographic_engine import fit_wrapped_text
            clean_kw = kw.strip()
            if not clean_kw:
                continue
            max_pill_text_w = max(240, 1880 - px - 56)
            p_font, p_lines = fit_wrapped_text(draw, clean_kw, max_pill_text_w, max_lines=2, start_size=30, min_size=18, bold=True)
            line_ws = [draw.textbbox((0, 0), ln, font=p_font)[2] - draw.textbbox((0, 0), ln, font=p_font)[0] for ln in p_lines]
            line_hs = [draw.textbbox((0, 0), ln, font=p_font)[3] - draw.textbbox((0, 0), ln, font=p_font)[1] for ln in p_lines]
            box_w = max(line_ws) + 56
            total_th = sum(line_hs) + max(0, len(p_lines) - 1) * 4
            box_h = max(66, total_th + 30)
            draw.rounded_rectangle(
                [px, py_anim, px + box_w, py_anim + box_h],
                radius=33,
                fill=(15, 23, 42, 228),
                outline=(250, 204, 21, 235),
                width=3,
            )
            ty_p = py_anim + (box_h - total_th) // 2
            for ln, lh in zip(p_lines, line_hs):
                bb = draw.textbbox((0, 0), ln, font=p_font)
                draw.text((px + 28 - bb[0], ty_p - bb[1]), ln, fill=(248, 250, 252, 255), font=p_font)
                ty_p += lh + 4

    def _draw_channel_opening_bumper(
        self,
        canvas: Image.Image,
        scene: StoryboardScene,
        primary_char: Optional[CharacterProfile],
        progress: float,
        t_seconds: float,
    ) -> None:
        draw = ImageDraw.Draw(canvas, "RGBA")
        eased = ease_out_back(min(1.0, progress * 1.6))
        cx, cy = self.width // 2, self.height // 2 - 40

        for idx, base_r in enumerate((190, 270, 350)):
            r = int(base_r * max(0.2, 0.4 + 0.6 * eased))
            alpha = max(30, 140 - idx * 35)
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(56, 189, 248, alpha), width=4)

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
                action_pose="talking",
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
                brand_text = "FIZZLE THEORY"
                sub_text = "Curiosity, with a twist!"
                bb = draw.textbbox((0, 0), brand_text, font=brand_font)
                sb = draw.textbbox((0, 0), sub_text, font=sub_font)
                draw.text((cx - (bb[2] - bb[0]) // 2 - bb[0], cy - 54), brand_text, fill=(250, 204, 21, 255), font=brand_font)
                draw.text((cx - (sb[2] - sb[0]) // 2 - sb[0], cy + 32), sub_text, fill=(248, 250, 252, 255), font=sub_font)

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

    @staticmethod
    def _resolve_twist_bubble(scene: StoryboardScene, progress: float) -> str:
        if not (0.26 <= progress <= 0.72):
            return ""
        custom = str(getattr(scene, "speech_bubble", "") or "").strip()
        if custom:
            return custom
        blob = " ".join([
            str(getattr(scene, "chapter_title", "") or ""),
            " ".join(str(x) for x in (getattr(scene, "on_screen_text", None) or [])),
        ]).lower()
        for kws, quip in (
            (("blue blood", "optical"), "Not blue!"),
            (("nociceptor", "pain blindness"), "Zero pain!"),
            (("stomach", "ph 1.5"), "Acid-proof!"),
            (("tadpole", "hiccup"), "Ancient glitch!"),
            (("spine", "morning height", "spinal"), "Like a sponge!"),
            (("nasal", "airway"), "Shift change!"),
            (("20 watt", "twenty-watt", "supercomputer"), "Just 20 watts!"),
            (("glow", "bioluminesc"), "We glow!"),
            (("osteoblast", "skeleton", "bones"), "Brand-new bones!"),
        ):
            if any(k in blob for k in kws):
                return quip
        return ""

    def render_frame(
        self,
        scene: StoryboardScene,
        characters: Union[Dict[str, CharacterProfile], List[CharacterProfile]],
        t_seconds: float,
        duration_seconds: float,
        is_final_scene: bool = False,
    ) -> Image.Image:
        progress = min(1.0, max(0.0, t_seconds / max(0.1, duration_seconds)))
        eased_in = ease_out_back(min(1.0, progress * 3.2))

        canvas = self._get_modern_studio_background(scene.visual_style, scene.scene_number)
        draw = ImageDraw.Draw(canvas, "RGBA")

        for p_idx in range(12):
            px = int((p_idx * 167 + t_seconds * (12 + p_idx % 3 * 4)) % self.width)
            py = int((p_idx * 97 + math.sin(t_seconds * 0.9 + p_idx) * 18) % self.height)
            r = 3 + (p_idx % 4) * 2
            draw.ellipse([px - r, py - r, px + r, py + r], fill=(255, 255, 255, 11))

        primary_char = self._select_primary_character(scene, characters)

        if scene.infographic_template == "channel_opening_bumper":
            self._draw_channel_opening_bumper(canvas, scene, primary_char, progress, t_seconds)
            return canvas.convert("RGB")

        is_cartoon_story = scene.visual_style == "cartoon_storytelling"
        motif = self._detect_story_motif(scene)

        # Determine dynamic acting pose & camera framing based on narrative action!
        action_pose = "talking"
        char_x = 460 if is_cartoon_story else 290
        char_scale = 1.40 if is_cartoon_story else 1.08

        if is_cartoon_story:
            if motif == "cold_stimulus":
                if progress < 0.42:
                    action_pose = "explaining"
                    char_x = 520
                    char_scale = 1.48
                else:
                    # Sudden camera push-in & head-clutching shock reaction!
                    action_pose = "explaining"
                    char_x = 580
                    char_scale = 1.62
            elif motif == "warm_relief":
                action_pose = "idle"
                char_x = 500
                char_scale = 1.45
            elif motif == "brain_nerve":
                action_pose = "talking"
                char_x = 340
                char_scale = 1.24

        flow_asset = self._find_optional_flow_asset(scene.scene_id)
        prop_info = None
        if flow_asset is None and not (is_final_scene or "outro" in scene.chapter_title.lower()):
            prop_info = self._get_scene_prop(scene)

        use_annotated_stage = False
        if flow_asset is not None:
            try:
                imported = Image.open(flow_asset).convert("RGBA").resize((1240, 720))
                canvas.alpha_composite(imported, dest=(600, 155))
            except Exception:
                pass
        elif is_cartoon_story:
            if prop_info is not None and str(prop_info.get("role", "stage_prop")) in ("environment", "stage_prop"):
                use_annotated_stage = True
                raw_pp = prop_info.get("path")
                stage_pp = raw_pp if isinstance(raw_pp, Path) else (Path(str(raw_pp)) if raw_pp else None)
                render_annotated_prop_stage(
                    canvas=canvas,
                    scene=scene,
                    prop_path=stage_pp,
                    progress=progress,
                    t_seconds=t_seconds,
                    stage_box=(580, 110, 1860, 930),
                )
            else:
                self._draw_story_action_stage(canvas, scene, motif, progress, t_seconds)
        else:
            has_side_prop = (
                prop_info is not None
                and str(prop_info.get("role", "stage_prop")) != "handheld"
            )
            panel_size = (950, 740) if has_side_prop else (1240, 740)
            slide_offset_x = int((1.0 - min(1.0, eased_in)) * (30 if has_side_prop else 75))
            info_panel = self.info_engine.render_infographic_panel(
                scene=scene,
                progress=progress,
                panel_size=panel_size,
            )
            canvas.alpha_composite(info_panel, dest=(600 + slide_offset_x, 145))

        if primary_char is not None:
            if use_annotated_stage:
                char_x = min(char_x, 300)
                char_scale = min(char_scale, 1.14)
            choreo = getattr(scene, "choreography", None)
            raw_expr = str(getattr(choreo, "host_expression", "") or "curious").lower()
            expr_map = {"idle": "happy", "talk": "curious", "shocked": "shocked", "thinking": "thinking", "happy": "happy"}
            char_expr = expr_map.get(raw_expr, "curious")
            raw_act = str(getattr(choreo, "host_action", "") or "").lower()
            if action_pose == "talking" and raw_act in ("walk_in_bounce", "lean_explain"):
                action_pose = raw_act
            beat_idx = int(getattr(scene, "scene_number", 0) or 0) + int(progress * 3)
            micro_z = 1.0 + (0.025 if progress > 0.5 else 0.0)
            bubble_txt = self._resolve_twist_bubble(scene, progress)
            use_pointing = False if use_annotated_stage else ((not is_cartoon_story and (beat_idx % 2 == 0)) or motif == "brain_nerve")
            enter_x = int(char_x - (1.0 - min(1.0, eased_in)) * 85)
            self.char_engine.draw_character(
                canvas=canvas,
                profile=primary_char,
                center_x=enter_x,
                bottom_y=1030,
                scale=char_scale,
                t_seconds=t_seconds,
                expression=char_expr,
                is_speaking=True,
                pointing=use_pointing,
                action_pose=action_pose,
                speech_bubble=bubble_txt,
                beat_index=beat_idx,
                micro_zoom=micro_z,
            )

        # Render foreground chibi props (handheld in story mode, or floating badge/handheld in infographic mode)
        if prop_info is not None:
            prop_role = str(prop_info.get("role", "stage_prop"))
            if is_cartoon_story and prop_role == "handheld":
                self._draw_chibi_prop(canvas, prop_info, is_cartoon_story=True, t_seconds=t_seconds, progress=progress)
            elif not is_cartoon_story:
                panel_slide = int((1.0 - min(1.0, eased_in)) * (30 if prop_role != "handheld" else 0))
                self._draw_chibi_prop(
                    canvas, prop_info, is_cartoon_story=False, t_seconds=t_seconds, progress=progress, slide_offset_x=panel_slide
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
