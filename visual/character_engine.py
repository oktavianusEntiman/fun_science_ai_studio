"""Modern Chibi 2D female host character engine matching af_heart voice with 2x anti-aliasing."""

import json
import math
from pathlib import Path
from typing import List, Tuple
from PIL import Image, ImageDraw

from ai.storyboard_generator import CharacterProfile


def hex_to_rgba(hex_str: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    cleaned = hex_str.strip().lstrip("#")
    if len(cleaned) != 6:
        return (59, 130, 246, alpha)
    r = int(cleaned[0:2], 16)
    g = int(cleaned[2:4], 16)
    b = int(cleaned[4:6], 16)
    return (r, g, b, alpha)


class CharacterEngine:
    """Renders expressive, smooth anti-aliased female Chibi host matching af_heart narration."""

    def __init__(self, characters_dir: Path) -> None:
        self.characters_dir = characters_dir
        self.characters_dir.mkdir(parents=True, exist_ok=True)

    def register_characters(self, profiles: List[CharacterProfile]) -> None:
        for profile in profiles:
            self.save_character_sheet(profile)

    def save_character_sheet(self, profile: CharacterProfile) -> Path:
        sheet_path = self.characters_dir / f"{profile.character_id}.json"
        if not sheet_path.exists():
            sheet_path.write_text(
                json.dumps(profile.model_dump(), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        return sheet_path

    def draw_character(
        self,
        canvas: Image.Image,
        profile: CharacterProfile,
        center_x: int,
        bottom_y: int,
        scale: float = 1.0,
        t_seconds: float = 0.0,
        expression: str = "curious",
        is_speaking: bool = True,
        pointing: bool = False,
        holding_prop: str = "",
    ) -> None:
        """Render crisp 2x-supersampled female Chibi character with dynamic acting poses."""
        ss = 2
        patch_w = int(540 * scale * ss)
        patch_h = int(640 * scale * ss)
        patch = Image.new("RGBA", (patch_w, patch_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(patch, "RGBA")

        s = scale * ss
        px_center = patch_w // 2
        py_bottom = patch_h - int(28 * s)

        primary_col = hex_to_rgba(
            profile.color_palette[0] if len(profile.color_palette) > 0 else "#3B82F6"
        )
        accent_col = hex_to_rgba(
            profile.color_palette[1] if len(profile.color_palette) > 1 else "#FACC15"
        )
        hair_col = (46, 36, 68, 255)  # Deep indigo-plum bob hair
        hair_hi = (88, 72, 126, 255)
        coat_col = (248, 250, 252, 255)
        skin_col = (255, 226, 204, 255)
        blush_col = (251, 113, 133, 130)
        outline_col = (26, 30, 48, 255)
        line_w = max(3, int(4.5 * s))

        bounce = (
            abs(math.sin(t_seconds * 4.2)) * 8.0 * s
            if is_speaking
            else math.sin(t_seconds * 2.5) * 3.0 * s
        )
        sway_x = math.sin(t_seconds * 2.1) * 6.0 * s
        head_tilt = math.sin(t_seconds * 3.0) * 4.0 * s

        cx = int(px_center + sway_x)
        by = int(py_bottom - bounce)

        # Ground contact shadow
        sh_w = int(115 * s)
        sh_h = int(18 * s)
        draw.ellipse(
            [px_center - sh_w, py_bottom - sh_h // 2, px_center + sh_w, py_bottom + sh_h],
            fill=(10, 15, 28, 105),
        )

        # Cute Chibi shoes
        foot_y = by - int(14 * s)
        for side in (-1, 1):
            fx = cx + side * int(32 * s)
            draw.rounded_rectangle(
                [fx - int(21 * s), foot_y - int(15 * s), fx + int(21 * s), by],
                radius=int(12 * s),
                fill=primary_col,
                outline=outline_col,
                width=line_w,
            )

        # Compact Chibi torso (stylish cardigan / science jacket)
        torso_w = int(118 * s)
        torso_h = int(124 * s)
        torso_top = foot_y - torso_h + int(8 * s)
        draw.rounded_rectangle(
            [cx - torso_w // 2, torso_top, cx + torso_w // 2, foot_y],
            radius=int(44 * s),
            fill=coat_col,
            outline=outline_col,
            width=line_w,
        )
        draw.polygon(
            [
                (cx - int(26 * s), torso_top + int(4 * s)),
                (cx + int(26 * s), torso_top + int(4 * s)),
                (cx, torso_top + int(68 * s)),
            ],
            fill=primary_col,
        )
        # Yellow FizzleTheory star/atom badge
        draw.ellipse(
            [
                cx + int(20 * s),
                torso_top + int(42 * s),
                cx + int(42 * s),
                torso_top + int(64 * s),
            ],
            fill=accent_col,
            outline=outline_col,
            width=max(2, int(2.5 * s)),
        )

        # Head anchor calculated early so back hair sits naturally behind torso
        head_rx = int(112 * s)
        head_ry = int(98 * s)
        head_cx = int(cx + sway_x * 0.4)
        head_cy = int(torso_top - head_ry + int(18 * s) + head_tilt * 0.4)

        # Shoulder-length curved bob hair + playful side ponytail (drawn behind torso/head)
        pony_sway = math.sin(t_seconds * 3.8) * 12.0 * s
        draw.ellipse(
            [
                head_cx + head_rx - int(22 * s),
                head_cy - int(48 * s),
                head_cx + head_rx + int(54 * s) + int(pony_sway),
                head_cy + int(46 * s),
            ],
            fill=hair_col,
            outline=outline_col,
            width=line_w,
        )
        # Hair scrunchy / ribbon
        draw.ellipse(
            [
                head_cx + head_rx - int(18 * s),
                head_cy - int(24 * s),
                head_cx + head_rx + int(10 * s),
                head_cy + int(4 * s),
            ],
            fill=accent_col,
            outline=outline_col,
            width=max(2, int(3 * s)),
        )
        # Main bob hair volume framing shoulders
        draw.rounded_rectangle(
            [
                head_cx - head_rx - int(16 * s),
                head_cy - head_ry - int(10 * s),
                head_cx + head_rx + int(16 * s),
                head_cy + head_ry + int(34 * s),
            ],
            radius=int(88 * s),
            fill=hair_col,
            outline=outline_col,
            width=line_w,
        )

        # Re-draw torso on top of back hair
        draw.rounded_rectangle(
            [cx - torso_w // 2, torso_top, cx + torso_w // 2, foot_y],
            radius=int(44 * s),
            fill=coat_col,
            outline=outline_col,
            width=line_w,
        )
        draw.polygon(
            [
                (cx - int(26 * s), torso_top + int(4 * s)),
                (cx + int(26 * s), torso_top + int(4 * s)),
                (cx, torso_top + int(68 * s)),
            ],
            fill=primary_col,
        )
        draw.ellipse(
            [
                cx + int(20 * s),
                torso_top + int(42 * s),
                cx + int(42 * s),
                torso_top + int(64 * s),
            ],
            fill=accent_col,
            outline=outline_col,
            width=max(2, int(2.5 * s)),
        )

        # Left & Right Arms
        l_shoulder = (cx - torso_w // 2 + int(12 * s), torso_top + int(28 * s))
        l_swing = math.sin(t_seconds * 3.4) * 14.0 * s
        l_hand = (cx - torso_w // 2 - int(24 * s), torso_top + int(74 * s + l_swing))
        draw.line([l_shoulder, l_hand], fill=coat_col, width=max(10, int(25 * s)))
        draw.ellipse(
            [
                l_hand[0] - int(14 * s),
                l_hand[1] - int(14 * s),
                l_hand[0] + int(14 * s),
                l_hand[1] + int(14 * s),
            ],
            fill=skin_col,
            outline=outline_col,
            width=line_w,
        )

        r_shoulder = (cx + torso_w // 2 - int(12 * s), torso_top + int(28 * s))
        if pointing or holding_prop:
            wave = math.sin(t_seconds * 4.8) * 10.0 * s
            r_hand = (cx + torso_w // 2 + int(58 * s), torso_top - int(8 * s + wave))
        else:
            wave = math.cos(t_seconds * 3.6) * 16.0 * s
            r_hand = (cx + torso_w // 2 + int(26 * s), torso_top + int(64 * s + wave))
        draw.line([r_shoulder, r_hand], fill=coat_col, width=max(10, int(25 * s)))
        draw.ellipse(
            [
                r_hand[0] - int(14 * s),
                r_hand[1] - int(14 * s),
                r_hand[0] + int(14 * s),
                r_hand[1] + int(14 * s),
            ],
            fill=skin_col,
            outline=outline_col,
            width=line_w,
        )

        # Optional held story prop (e.g., icy slushie cup during cold stimulus scenes)
        if holding_prop == "slushie":
            cup_x, cup_y = r_hand[0] + int(8 * s), r_hand[1] - int(28 * s)
            draw.polygon(
                [
                    (cup_x - int(18 * s), cup_y - int(22 * s)),
                    (cup_x + int(18 * s), cup_y - int(22 * s)),
                    (cup_x + int(12 * s), cup_y + int(24 * s)),
                    (cup_x - int(12 * s), cup_y + int(24 * s)),
                ],
                fill=(56, 189, 248, 255),
                outline=outline_col,
                width=max(2, int(3 * s)),
            )
            # Dome lid & straw
            draw.chord(
                [cup_x - int(20 * s), cup_y - int(38 * s), cup_x + int(20 * s), cup_y - int(6 * s)],
                start=180,
                end=360,
                fill=(224, 242, 254, 240),
                outline=outline_col,
                width=2,
            )
            draw.line(
                [(cup_x, cup_y - int(32 * s)), (cup_x + int(14 * s), cup_y - int(58 * s))],
                fill=(244, 63, 94, 255),
                width=max(3, int(5 * s)),
            )

        # Face base
        draw.ellipse(
            [head_cx - head_rx, head_cy - head_ry, head_cx + head_rx, head_cy + head_ry],
            fill=skin_col,
            outline=outline_col,
            width=line_w,
        )

        # Soft swept bangs + hair highlight arc
        draw.chord(
            [
                head_cx - head_rx - int(4 * s),
                head_cy - head_ry - int(12 * s),
                head_cx + head_rx + int(4 * s),
                head_cy + int(8 * s),
            ],
            start=185,
            end=355,
            fill=hair_col,
        )
        draw.arc(
            [
                head_cx - int(72 * s),
                head_cy - head_ry + int(16 * s),
                head_cx + int(72 * s),
                head_cy - int(12 * s),
            ],
            start=200,
            end=340,
            fill=hair_hi,
            width=max(4, int(7 * s)),
        )

        # Rosy Chibi cheeks
        cheek_y = head_cy + int(24 * s)
        for side in (-1, 1):
            ch_x = head_cx + side * int(62 * s)
            draw.ellipse(
                [ch_x - int(19 * s), cheek_y - int(10 * s), ch_x + int(19 * s), cheek_y + int(10 * s)],
                fill=blush_col,
            )

        # Expressive female Chibi eyes with eyelashes & catchlights
        blink_cycle = t_seconds % 3.5
        is_blinking = 3.34 <= blink_cycle <= 3.48
        eye_x_off = int(42 * s)
        eye_y = head_cy + int(6 * s)
        eye_rx = int(18 * s)
        eye_ry = int(22 * s)

        for side in (-1, 1):
            ex = head_cx + side * eye_x_off
            if is_blinking:
                draw.arc(
                    [ex - eye_rx, eye_y - int(8 * s), ex + eye_rx, eye_y + int(10 * s)],
                    start=10,
                    end=170,
                    fill=outline_col,
                    width=line_w,
                )
            elif expression == "happy":
                draw.arc(
                    [ex - eye_rx, eye_y - int(12 * s), ex + eye_rx, eye_y + int(12 * s)],
                    start=190,
                    end=350,
                    fill=outline_col,
                    width=line_w + 1,
                )
            else:
                draw.ellipse(
                    [ex - eye_rx, eye_y - eye_ry, ex + eye_rx, eye_y + eye_ry],
                    fill=(30, 41, 68, 255),
                    outline=outline_col,
                    width=max(2, int(3 * s)),
                )
                # Outer eyelash flick
                lash_x = ex + side * eye_rx
                draw.line(
                    [(lash_x, eye_y - int(8 * s)), (lash_x + side * int(10 * s), eye_y - int(15 * s))],
                    fill=outline_col,
                    width=max(3, int(4 * s)),
                )
                # Eye sparkle catchlights
                look_x = int(math.sin(t_seconds * 1.5) * 3.0 * s)
                draw.ellipse(
                    [
                        ex - int(8 * s) + look_x,
                        eye_y - int(12 * s),
                        ex + int(4 * s) + look_x,
                        eye_y - int(1 * s),
                    ],
                    fill=(255, 255, 255, 255),
                )
                draw.ellipse(
                    [
                        ex + int(2 * s) + look_x,
                        eye_y + int(4 * s),
                        ex + int(8 * s) + look_x,
                        eye_y + int(10 * s),
                    ],
                    fill=(255, 255, 255, 220),
                )

            brow_y = eye_y - eye_ry - (int(13 * s) if expression in ("surprised", "curious") else int(8 * s))
            tilt = (4 * side * s) if expression == "curious" else 0
            draw.line(
                [ex - int(13 * s), brow_y - tilt, ex + int(13 * s), brow_y + tilt],
                fill=hair_col,
                width=max(3, int(4 * s)),
            )

        # Cute Chibi mouth
        mouth_y = head_cy + int(42 * s)
        if is_speaking:
            open_h = int((6 + 13 * abs(math.sin(t_seconds * 12.0))) * s)
            mouth_w = int(15 * s)
            draw.rounded_rectangle(
                [head_cx - mouth_w, mouth_y - open_h // 2, head_cx + mouth_w, mouth_y + open_h],
                radius=int(10 * s),
                fill=(244, 63, 94, 255),
                outline=outline_col,
                width=max(2, int(3 * s)),
            )
        else:
            draw.arc(
                [head_cx - int(13 * s), mouth_y - int(6 * s), head_cx + int(13 * s), mouth_y + int(10 * s)],
                start=10,
                end=170,
                fill=outline_col,
                width=max(2, int(3.5 * s)),
            )

        final_w = patch_w // ss
        final_h = patch_h // ss
        smooth_patch = patch.resize((final_w, final_h), resample=Image.Resampling.LANCZOS)

        paste_x = int(center_x - final_w // 2)
        paste_y = int(bottom_y - final_h + 14)
        canvas.alpha_composite(smooth_patch, dest=(paste_x, paste_y))