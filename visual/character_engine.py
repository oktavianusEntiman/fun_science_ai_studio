"""Modern Chibi 2D vector-style character engine (inspired by Kok Bisa?) with 2x supersampled anti-aliasing."""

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
    """Renders expressive, smooth anti-aliased Chibi characters with dynamic storytelling poses."""

    def __init__(self, characters_dir: Path) -> None:
        self.characters_dir = characters_dir
        self.characters_dir.mkdir(parents=True, exist_ok=True)

    def register_characters(self, profiles: List[CharacterProfile]) -> None:
        """Persist character definitions to assets/characters/ for cross-video reuse."""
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
    ) -> None:
        """Render a crisp 2x-supersampled Chibi character onto the target RGBA canvas."""
        # Render on a local 2x supersampled patch for razor-sharp vector-like curves
        ss = 2
        patch_w = int(520 * scale * ss)
        patch_h = int(620 * scale * ss)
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
        hair_col = hex_to_rgba(
            profile.color_palette[2] if len(profile.color_palette) > 2 else "#1E293B"
        )
        coat_col = hex_to_rgba(
            profile.color_palette[3] if len(profile.color_palette) > 3 else "#F8FAFC"
        )
        skin_col = (255, 224, 198, 255)
        blush_col = (251, 113, 133, 115)
        outline_col = (24, 30, 48, 255)
        line_w = max(3, int(4.5 * s))

        # Lively Chibi bounce & sway
        bounce = abs(math.sin(t_seconds * 4.2)) * 8.0 * s if is_speaking else math.sin(t_seconds * 2.5) * 3.0 * s
        sway_x = math.sin(t_seconds * 2.1) * 6.0 * s
        head_tilt = math.sin(t_seconds * 3.0) * 4.0 * s

        cx = int(px_center + sway_x)
        by = int(py_bottom - bounce)

        # Soft ground shadow
        sh_w = int(115 * s)
        sh_h = int(18 * s)
        draw.ellipse(
            [px_center - sh_w, py_bottom - sh_h // 2, px_center + sh_w, py_bottom + sh_h],
            fill=(10, 15, 28, 105),
        )

        # Cute Chibi shoes & short legs
        foot_y = by - int(14 * s)
        for side in (-1, 1):
            fx = cx + side * int(34 * s)
            draw.rounded_rectangle(
                [fx - int(22 * s), foot_y - int(16 * s), fx + int(22 * s), by],
                radius=int(12 * s),
                fill=hair_col,
                outline=outline_col,
                width=line_w,
            )

        # Chibi compact hoodie/coat torso (1.8-head chibi proportion)
        torso_w = int(124 * s)
        torso_h = int(128 * s)
        torso_top = foot_y - torso_h + int(8 * s)
        draw.rounded_rectangle(
            [cx - torso_w // 2, torso_top, cx + torso_w // 2, foot_y],
            radius=int(44 * s),
            fill=coat_col,
            outline=outline_col,
            width=line_w,
        )
        # Inner colorful tee & lapel
        draw.polygon(
            [
                (cx - int(26 * s), torso_top + int(4 * s)),
                (cx + int(26 * s), torso_top + int(4 * s)),
                (cx, torso_top + int(68 * s)),
            ],
            fill=primary_col,
        )
        # Chibi star/atom pin
        draw.ellipse(
            [
                cx + int(22 * s),
                torso_top + int(42 * s),
                cx + int(44 * s),
                torso_top + int(64 * s),
            ],
            fill=accent_col,
            outline=outline_col,
            width=max(2, int(2.5 * s)),
        )

        # Stubby cute Chibi arms with dynamic gestures
        l_shoulder = (cx - torso_w // 2 + int(12 * s), torso_top + int(28 * s))
        l_swing = math.sin(t_seconds * 3.4) * 14.0 * s
        l_hand = (cx - torso_w // 2 - int(26 * s), torso_top + int(76 * s + l_swing))
        draw.line([l_shoulder, l_hand], fill=coat_col, width=max(10, int(26 * s)))
        draw.ellipse(
            [
                l_hand[0] - int(15 * s),
                l_hand[1] - int(15 * s),
                l_hand[0] + int(15 * s),
                l_hand[1] + int(15 * s),
            ],
            fill=skin_col,
            outline=outline_col,
            width=line_w,
        )

        r_shoulder = (cx + torso_w // 2 - int(12 * s), torso_top + int(28 * s))
        if pointing:
            wave = math.sin(t_seconds * 5.0) * 10.0 * s
            r_hand = (cx + torso_w // 2 + int(62 * s), torso_top - int(12 * s + wave))
        else:
            wave = math.cos(t_seconds * 3.6) * 16.0 * s
            r_hand = (cx + torso_w // 2 + int(28 * s), torso_top + int(66 * s + wave))
        draw.line([r_shoulder, r_hand], fill=coat_col, width=max(10, int(26 * s)))
        draw.ellipse(
            [
                r_hand[0] - int(15 * s),
                r_hand[1] - int(15 * s),
                r_hand[0] + int(15 * s),
                r_hand[1] + int(15 * s),
            ],
            fill=skin_col,
            outline=outline_col,
            width=line_w,
        )

        # Oversized Chibi Head (wide & cute)
        head_rx = int(112 * s)
        head_ry = int(98 * s)
        head_cx = int(cx + sway_x * 0.4)
        head_cy = int(torso_top - head_ry + int(18 * s) + head_tilt * 0.4)

        # Back hair volume
        draw.ellipse(
            [
                head_cx - head_rx - int(10 * s),
                head_cy - head_ry - int(12 * s),
                head_cx + head_rx + int(10 * s),
                head_cy + head_ry - int(8 * s),
            ],
            fill=hair_col,
            outline=outline_col,
            width=line_w,
        )

        # Face base
        draw.ellipse(
            [head_cx - head_rx, head_cy - head_ry, head_cx + head_rx, head_cy + head_ry],
            fill=skin_col,
            outline=outline_col,
            width=line_w,
        )

        # Cute Chibi front bangs / hair tuft
        draw.chord(
            [
                head_cx - head_rx - int(4 * s),
                head_cy - head_ry - int(14 * s),
                head_cx + head_rx + int(4 * s),
                head_cy + int(4 * s),
            ],
            start=185,
            end=355,
            fill=hair_col,
        )
        # Signature playful hair ahoge (cowlick) on top
        ahoge_sway = math.sin(t_seconds * 4.0) * 8.0 * s
        draw.arc(
            [
                head_cx - int(18 * s) + int(ahoge_sway),
                head_cy - head_ry - int(42 * s),
                head_cx + int(34 * s) + int(ahoge_sway),
                head_cy - head_ry + int(12 * s),
            ],
            start=160,
            end=340,
            fill=hair_col,
            width=max(5, int(9 * s)),
        )

        # Rosy Chibi cheeks
        cheek_y = head_cy + int(22 * s)
        for side in (-1, 1):
            ch_x = head_cx + side * int(62 * s)
            draw.ellipse(
                [ch_x - int(18 * s), cheek_y - int(10 * s), ch_x + int(18 * s), cheek_y + int(10 * s)],
                fill=blush_col,
            )

        # Large expressive Chibi eyes with catchlights
        blink_cycle = t_seconds % 3.5
        is_blinking = 3.34 <= blink_cycle <= 3.48
        eye_x_off = int(42 * s)
        eye_y = head_cy + int(4 * s)
        eye_rx = int(17 * s)
        eye_ry = int(21 * s)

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
                # Happy inverted-U anime/chibi eyes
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
                    fill=(28, 36, 56, 255),
                    outline=outline_col,
                    width=max(2, int(3 * s)),
                )
                # Large bright eye sparkle (catchlight)
                look_x = int(math.sin(t_seconds * 1.5) * 3.0 * s)
                draw.ellipse(
                    [
                        ex - int(8 * s) + look_x,
                        eye_y - int(12 * s),
                        ex + int(3 * s) + look_x,
                        eye_y - int(1 * s),
                    ],
                    fill=(255, 255, 255, 255),
                )
                draw.ellipse(
                    [
                        ex + int(2 * s) + look_x,
                        eye_y + int(3 * s),
                        ex + int(8 * s) + look_x,
                        eye_y + int(9 * s),
                    ],
                    fill=(255, 255, 255, 220),
                )

            # Expressive floating eyebrows
            brow_y = eye_y - eye_ry - (int(14 * s) if expression in ("surprised", "curious") else int(8 * s))
            tilt = (4 * side * s) if expression == "curious" else 0
            draw.line(
                [ex - int(14 * s), brow_y - tilt, ex + int(14 * s), brow_y + tilt],
                fill=hair_col,
                width=max(3, int(4.5 * s)),
            )

        # Stylish thin round glasses
        glass_r = int(28 * s)
        for side in (-1, 1):
            gx = head_cx + side * eye_x_off
            draw.ellipse(
                [gx - glass_r, eye_y - glass_r, gx + glass_r, eye_y + glass_r],
                outline=accent_col,
                width=max(2, int(3.5 * s)),
            )
        draw.line(
            [head_cx - eye_x_off + glass_r, eye_y, head_cx + eye_x_off - glass_r, eye_y],
            fill=accent_col,
            width=max(2, int(3.5 * s)),
        )

        # Cute Chibi mouth (cat-smile / expressive talk)
        mouth_y = head_cy + int(42 * s)
        if is_speaking:
            open_h = int((6 + 13 * abs(math.sin(t_seconds * 12.0))) * s)
            mouth_w = int(16 * s)
            draw.rounded_rectangle(
                [head_cx - mouth_w, mouth_y - open_h // 2, head_cx + mouth_w, mouth_y + open_h],
                radius=int(10 * s),
                fill=(225, 29, 72, 255),
                outline=outline_col,
                width=max(2, int(3 * s)),
            )
        else:
            draw.arc(
                [head_cx - int(14 * s), mouth_y - int(6 * s), head_cx + int(14 * s), mouth_y + int(10 * s)],
                start=10,
                end=170,
                fill=outline_col,
                width=max(2, int(3.5 * s)),
            )

        # Floating idea lightbulb / question mark prop above head for Kok Bisa-style storytelling
        if expression in ("curious", "surprised"):
            prop_x = head_cx + head_rx + int(18 * s)
            prop_y = head_cy - head_ry + int(math.sin(t_seconds * 4.5) * 8 * s)
            if expression == "surprised":
                # Glowing idea bulb
                draw.ellipse(
                    [prop_x - int(18 * s), prop_y - int(18 * s), prop_x + int(18 * s), prop_y + int(18 * s)],
                    fill=(250, 204, 21, 240),
                    outline=outline_col,
                    width=max(2, int(3 * s)),
                )
                draw.rectangle(
                    [prop_x - int(8 * s), prop_y + int(16 * s), prop_x + int(8 * s), prop_y + int(26 * s)],
                    fill=(148, 163, 184, 255),
                    outline=outline_col,
                    width=2,
                )

        # Downsample 2x patch with LANCZOS for silky-smooth anti-aliased edges
        final_w = patch_w // ss
        final_h = patch_h // ss
        smooth_patch = patch.resize((final_w, final_h), resample=Image.Resampling.LANCZOS)

        paste_x = int(center_x - final_w // 2)
        paste_y = int(bottom_y - final_h + 14)
        canvas.alpha_composite(smooth_patch, dest=(paste_x, paste_y))