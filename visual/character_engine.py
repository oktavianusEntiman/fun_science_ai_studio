"""Original stylized 2D vector-inspired cartoon character engine with fluid body & facial animation."""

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
    """Renders consistent, lively 2D cartoon characters with fluid breathing, sway, and lip-sync."""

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
        """Draw expressive 2D character with organic sway, head nod, blinking, and gestures."""
        draw = ImageDraw.Draw(canvas, "RGBA")

        primary_col = hex_to_rgba(
            profile.color_palette[0] if len(profile.color_palette) > 0 else "#2563EB"
        )
        accent_col = hex_to_rgba(
            profile.color_palette[1] if len(profile.color_palette) > 1 else "#FBBF24"
        )
        hair_col = hex_to_rgba(
            profile.color_palette[2] if len(profile.color_palette) > 2 else "#1E293B"
        )
        coat_col = hex_to_rgba(
            profile.color_palette[3] if len(profile.color_palette) > 3 else "#F8FAFC"
        )
        skin_col = (248, 211, 182, 255)
        outline_col = (20, 27, 45, 255)

        bob = math.sin(t_seconds * 3.4) * 5.0 * scale
        sway_x = math.sin(t_seconds * 1.9) * 7.0 * scale
        head_nod = math.sin(t_seconds * 4.2) * 3.5 * scale if is_speaking else 0.0

        cx = int(center_x + sway_x)
        by = int(bottom_y + bob)

        shadow_w = int(125 * scale)
        shadow_h = int(22 * scale)
        draw.ellipse(
            [center_x - shadow_w, bottom_y - shadow_h // 2, center_x + shadow_w, bottom_y + shadow_h],
            fill=(15, 23, 42, 95),
        )

        torso_w = int(136 * scale)
        torso_h = int(165 * scale)
        torso_top = by - torso_h
        draw.rounded_rectangle(
            [cx - torso_w // 2, torso_top, cx + torso_w // 2, by],
            radius=int(36 * scale),
            fill=coat_col,
            outline=outline_col,
            width=max(2, int(4 * scale)),
        )
        draw.polygon(
            [
                (cx - int(28 * scale), torso_top),
                (cx + int(28 * scale), torso_top),
                (cx, torso_top + int(76 * scale)),
            ],
            fill=primary_col,
        )
        draw.rounded_rectangle(
            [
                cx + int(22 * scale),
                torso_top + int(52 * scale),
                cx + int(48 * scale),
                torso_top + int(66 * scale),
            ],
            radius=4,
            fill=accent_col,
        )

        left_shoulder = (cx - torso_w // 2 + int(10 * scale), torso_top + int(32 * scale))
        arm_wave_l = math.sin(t_seconds * 2.8) * 14.0 * scale
        left_hand = (
            cx - torso_w // 2 - int(24 * scale),
            torso_top + int(105 * scale + arm_wave_l),
        )
        draw.line([left_shoulder, left_hand], fill=coat_col, width=max(6, int(22 * scale)))
        draw.ellipse(
            [
                left_hand[0] - int(13 * scale),
                left_hand[1] - int(13 * scale),
                left_hand[0] + int(13 * scale),
                left_hand[1] + int(13 * scale),
            ],
            fill=skin_col,
            outline=outline_col,
            width=2,
        )

        right_shoulder = (cx + torso_w // 2 - int(10 * scale), torso_top + int(32 * scale))
        if pointing:
            gesture_y = math.sin(t_seconds * 4.5) * 12.0 * scale
            right_hand = (
                cx + torso_w // 2 + int(85 * scale),
                torso_top - int(18 * scale + gesture_y),
            )
        else:
            gesture_y = math.cos(t_seconds * 3.2) * 18.0 * scale
            right_hand = (
                cx + torso_w // 2 + int(32 * scale),
                torso_top + int(82 * scale + gesture_y),
            )
        draw.line([right_shoulder, right_hand], fill=coat_col, width=max(6, int(22 * scale)))
        draw.ellipse(
            [
                right_hand[0] - int(13 * scale),
                right_hand[1] - int(13 * scale),
                right_hand[0] + int(13 * scale),
                right_hand[1] + int(13 * scale),
            ],
            fill=skin_col,
            outline=outline_col,
            width=2,
        )

        head_r = int(76 * scale)
        head_cx = int(cx + sway_x * 0.35)
        head_cy = int(torso_top - head_r + int(10 * scale) + head_nod)
        draw.ellipse(
            [head_cx - head_r, head_cy - head_r, head_cx + head_r, head_cy + head_r],
            fill=skin_col,
            outline=outline_col,
            width=max(2, int(4 * scale)),
        )

        draw.chord(
            [
                head_cx - head_r - int(4 * scale),
                head_cy - head_r - int(14 * scale),
                head_cx + head_r + int(4 * scale),
                head_cy + int(12 * scale),
            ],
            start=190,
            end=355,
            fill=hair_col,
        )

        blink_cycle = t_seconds % 3.6
        is_blinking = 3.42 <= blink_cycle <= 3.56
        eye_offset_x = int(26 * scale)
        eye_y = head_cy - int(6 * scale)
        eye_r = int(10 * scale)

        for side in (-1, 1):
            ex = head_cx + side * eye_offset_x
            if is_blinking:
                draw.line(
                    [ex - eye_r, eye_y, ex + eye_r, eye_y],
                    fill=outline_col,
                    width=max(2, int(3 * scale)),
                )
            else:
                draw.ellipse(
                    [ex - eye_r, eye_y - eye_r, ex + eye_r, eye_y + eye_r],
                    fill=(255, 255, 255, 255),
                    outline=outline_col,
                    width=2,
                )
                pupil_r = max(2, int(5 * scale))
                look_x = int(math.sin(t_seconds * 1.4) * 2.5 * scale)
                draw.ellipse(
                    [
                        ex - pupil_r + look_x,
                        eye_y - pupil_r,
                        ex + pupil_r + look_x,
                        eye_y + pupil_r,
                    ],
                    fill=outline_col,
                )

            brow_lift = (
                int(-8 * scale)
                if expression in ("surprised", "curious")
                else int(-3 * scale)
            )
            draw.line(
                [
                    ex - eye_r,
                    eye_y - eye_r + brow_lift,
                    ex + eye_r,
                    eye_y - eye_r + brow_lift - (2 * side if expression == "curious" else 0),
                ],
                fill=hair_col,
                width=max(2, int(4 * scale)),
            )

        glass_r = int(19 * scale)
        for side in (-1, 1):
            gx = head_cx + side * eye_offset_x
            draw.ellipse(
                [gx - glass_r, eye_y - glass_r, gx + glass_r, eye_y + glass_r],
                outline=accent_col,
                width=max(2, int(3 * scale)),
            )
        draw.line(
            [
                head_cx - eye_offset_x + glass_r,
                eye_y,
                head_cx + eye_offset_x - glass_r,
                eye_y,
            ],
            fill=accent_col,
            width=max(2, int(3 * scale)),
        )

        mouth_y = head_cy + int(30 * scale)
        if is_speaking:
            open_h = int((5 + 11 * abs(math.sin(t_seconds * 11.5))) * scale)
            mouth_w = int(20 * scale)
            draw.ellipse(
                [head_cx - mouth_w, mouth_y - open_h // 2, head_cx + mouth_w, mouth_y + open_h],
                fill=(185, 28, 28, 255),
                outline=outline_col,
                width=2,
            )
        else:
            draw.arc(
                [
                    head_cx - int(18 * scale),
                    mouth_y - int(8 * scale),
                    head_cx + int(18 * scale),
                    mouth_y + int(10 * scale),
                ],
                start=10,
                end=170,
                fill=outline_col,
                width=max(2, int(3 * scale)),
            )