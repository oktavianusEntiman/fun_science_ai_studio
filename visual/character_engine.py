"""Action-driven 2D Chibi female character engine with expressive storytelling poses."""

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
    """Renders 2x-supersampled Chibi character capable of acting out scene actions."""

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
        action_pose: str = "talking",
    ) -> None:
        """Render expressive Chibi character executing contextual acting poses."""
        ss = 2
        patch_w = int(620 * scale * ss)
        patch_h = int(680 * scale * ss)
        patch = Image.new("RGBA", (patch_w, patch_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(patch, "RGBA")

        s = scale * ss
        px_center = patch_w // 2
        py_bottom = patch_h - int(32 * s)

        primary_col = hex_to_rgba(
            profile.color_palette[0] if len(profile.color_palette) > 0 else "#3B82F6"
        )
        accent_col = hex_to_rgba(
            profile.color_palette[1] if len(profile.color_palette) > 1 else "#FACC15"
        )
        hair_col = (46, 36, 68, 255)
        hair_hi = (88, 72, 126, 255)
        coat_col = (248, 250, 252, 255)
        skin_col = (255, 226, 204, 255)
        blush_col = (251, 113, 133, 130)
        outline_col = (26, 30, 48, 255)
        line_w = max(3, int(4.5 * s))

        # Dynamic motion based on acting pose
        if action_pose == "brain_freeze_shock":
            shiver_x = math.sin(t_seconds * 42.0) * 11.0 * s
            bounce = abs(math.sin(t_seconds * 14.0)) * 12.0 * s
            sway_x = shiver_x
            head_tilt = math.sin(t_seconds * 28.0) * 9.0 * s
        elif action_pose == "sipping_cold":
            bounce = math.sin(t_seconds * 3.0) * 4.0 * s
            sway_x = math.sin(t_seconds * 2.0) * 5.0 * s
            head_tilt = -8.0 * s
        else:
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

        # Shoes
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

        torso_w = int(118 * s)
        torso_h = int(124 * s)
        torso_top = foot_y - torso_h + int(8 * s)

        head_rx = int(112 * s)
        head_ry = int(98 * s)
        head_cx = int(cx + sway_x * 0.4)
        head_cy = int(torso_top - head_ry + int(18 * s) + head_tilt * 0.4)

        # Back ponytail + bob hair
        pony_sway = math.sin(t_seconds * (12.0 if action_pose == "brain_freeze_shock" else 3.8)) * 14.0 * s
        draw.ellipse(
            [
                head_cx + head_rx - int(22 * s),
                head_cy - int(48 * s),
                head_cx + head_rx + int(56 * s) + int(pony_sway),
                head_cy + int(46 * s),
            ],
            fill=hair_col,
            outline=outline_col,
            width=line_w,
        )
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

        # Torso cardigan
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

        # Face base
        draw.ellipse(
            [head_cx - head_rx, head_cy - head_ry, head_cx + head_rx, head_cy + head_ry],
            fill=skin_col,
            outline=outline_col,
            width=line_w,
        )

        # Forehead blue frost tint during brain_freeze_shock
        if action_pose == "brain_freeze_shock":
            draw.chord(
                [head_cx - head_rx + int(6 * s), head_cy - head_ry + int(4 * s), head_cx + head_rx - int(6 * s), head_cy + int(12 * s)],
                start=185,
                end=355,
                fill=(147, 197, 253, 145),
            )

        # Bangs + hair highlight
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

        # Cheeks
        cheek_y = head_cy + int(24 * s)
        for side in (-1, 1):
            ch_x = head_cx + side * int(62 * s)
            draw.ellipse(
                [ch_x - int(19 * s), cheek_y - int(10 * s), ch_x + int(19 * s), cheek_y + int(10 * s)],
                fill=blush_col,
            )

        # Eyes
        blink_cycle = t_seconds % 3.5
        is_blinking = (3.34 <= blink_cycle <= 3.48) and action_pose != "brain_freeze_shock"
        eye_x_off = int(42 * s)
        eye_y = head_cy + int(6 * s)
        eye_rx = int(18 * s)
        eye_ry = int(22 * s)

        for side in (-1, 1):
            ex = head_cx + side * eye_x_off
            if action_pose == "brain_freeze_shock":
                # Comic shock eyes (> < or wide pinprick pupils!)
                draw.ellipse(
                    [ex - int(22 * s), eye_y - int(24 * s), ex + int(22 * s), eye_y + int(24 * s)],
                    fill=(255, 255, 255, 255),
                    outline=outline_col,
                    width=line_w,
                )
                draw.ellipse(
                    [ex - int(7 * s), eye_y - int(7 * s), ex + int(7 * s), eye_y + int(7 * s)],
                    fill=(30, 41, 68, 255),
                )
            elif is_blinking:
                draw.arc(
                    [ex - eye_rx, eye_y - int(8 * s), ex + eye_rx, eye_y + int(10 * s)],
                    start=10,
                    end=170,
                    fill=outline_col,
                    width=line_w,
                )
            elif expression == "happy" or action_pose == "relief_sip":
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
                lash_x = ex + side * eye_rx
                draw.line(
                    [(lash_x, eye_y - int(8 * s)), (lash_x + side * int(10 * s), eye_y - int(15 * s))],
                    fill=outline_col,
                    width=max(3, int(4 * s)),
                )
                look_x = int(math.sin(t_seconds * 1.5) * 3.0 * s)
                draw.ellipse(
                    [ex - int(8 * s) + look_x, eye_y - int(12 * s), ex + int(4 * s) + look_x, eye_y - int(1 * s)],
                    fill=(255, 255, 255, 255),
                )

            brow_y = eye_y - eye_ry - (int(14 * s) if action_pose == "brain_freeze_shock" else int(8 * s))
            tilt = (-6 * side * s) if action_pose == "brain_freeze_shock" else ((4 * side * s) if expression == "curious" else 0)
            draw.line(
                [ex - int(13 * s), brow_y - tilt, ex + int(13 * s), brow_y + tilt],
                fill=hair_col,
                width=max(3, int(4 * s)),
            )

        # Mouth
        mouth_y = head_cy + int(42 * s)
        if action_pose == "brain_freeze_shock":
            # Wavy shivering shock mouth
            draw.rounded_rectangle(
                [head_cx - int(22 * s), mouth_y - int(14 * s), head_cx + int(22 * s), mouth_y + int(16 * s)],
                radius=int(12 * s),
                fill=(147, 197, 253, 255),
                outline=outline_col,
                width=line_w,
            )
        elif action_pose == "sipping_cold":
            # Small 'o' mouth around straw
            draw.ellipse(
                [head_cx - int(10 * s), mouth_y - int(10 * s), head_cx + int(10 * s), mouth_y + int(10 * s)],
                fill=(244, 63, 94, 255),
                outline=outline_col,
                width=max(2, int(3 * s)),
            )
        elif is_speaking:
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

        # Action-specific Arms & Interactive Props (drawn in foreground so hands can hold head/cup/pointer!)
        l_shoulder = (cx - torso_w // 2 + int(12 * s), torso_top + int(28 * s))
        r_shoulder = (cx + torso_w // 2 - int(12 * s), torso_top + int(28 * s))

        if action_pose == "brain_freeze_shock":
            # Both hands raised clutching temples in pain/shock!
            l_hand = (head_cx - head_rx + int(6 * s), head_cy + int(8 * s))
            r_hand = (head_cx + head_rx - int(6 * s), head_cy + int(8 * s))
            draw.line([l_shoulder, l_hand], fill=coat_col, width=max(10, int(25 * s)))
            draw.line([r_shoulder, r_hand], fill=coat_col, width=max(10, int(25 * s)))
            for hx, hy in (l_hand, r_hand):
                draw.ellipse(
                    [hx - int(15 * s), hy - int(15 * s), hx + int(15 * s), hy + int(15 * s)],
                    fill=skin_col,
                    outline=outline_col,
                    width=line_w,
                )

        elif action_pose == "sipping_cold":
            # Right hand lifts slushie cup right up so the straw touches her mouth!
            l_hand = (cx - torso_w // 2 - int(20 * s), torso_top + int(72 * s))
            draw.line([l_shoulder, l_hand], fill=coat_col, width=max(10, int(25 * s)))
            draw.ellipse(
                [l_hand[0] - int(14 * s), l_hand[1] - int(14 * s), l_hand[0] + int(14 * s), l_hand[1] + int(14 * s)],
                fill=skin_col,
                outline=outline_col,
                width=line_w,
            )

            cup_x = head_cx + int(42 * s)
            cup_y = mouth_y + int(52 * s)
            r_hand = (cup_x + int(14 * s), cup_y + int(6 * s))
            draw.line([r_shoulder, r_hand], fill=coat_col, width=max(10, int(25 * s)))

            # Slushie cup
            draw.polygon(
                [
                    (cup_x - int(22 * s), cup_y - int(26 * s)),
                    (cup_x + int(22 * s), cup_y - int(26 * s)),
                    (cup_x + int(15 * s), cup_y + int(30 * s)),
                    (cup_x - int(15 * s), cup_y + int(30 * s)),
                ],
                fill=(56, 189, 248, 255),
                outline=outline_col,
                width=max(2, int(3 * s)),
            )
            draw.chord(
                [cup_x - int(24 * s), cup_y - int(44 * s), cup_x + int(24 * s), cup_y - int(8 * s)],
                start=180,
                end=360,
                fill=(224, 242, 254, 245),
                outline=outline_col,
                width=2,
            )
            # Straw going directly from cup to mouth!
            draw.line(
                [(cup_x - int(4 * s), cup_y - int(36 * s)), (head_cx, mouth_y)],
                fill=(244, 63, 94, 255),
                width=max(4, int(6 * s)),
            )
            draw.ellipse(
                [r_hand[0] - int(14 * s), r_hand[1] - int(14 * s), r_hand[0] + int(14 * s), r_hand[1] + int(14 * s)],
                fill=skin_col,
                outline=outline_col,
                width=line_w,
            )

        elif action_pose == "relief_sip":
            # Holding warm steaming mug with both hands
            mug_x, mug_y = cx, torso_top + int(62 * s)
            l_hand = (mug_x - int(24 * s), mug_y)
            r_hand = (mug_x + int(24 * s), mug_y)
            draw.line([l_shoulder, l_hand], fill=coat_col, width=max(10, int(25 * s)))
            draw.line([r_shoulder, r_hand], fill=coat_col, width=max(10, int(25 * s)))
            draw.rounded_rectangle(
                [mug_x - int(22 * s), mug_y - int(20 * s), mug_x + int(22 * s), mug_y + int(22 * s)],
                radius=int(8 * s),
                fill=(245, 158, 11, 255),
                outline=outline_col,
                width=line_w,
            )
            # Rising warm steam curls
            for st_i in (-1, 1):
                sy_off = int(((t_seconds * 45 + (st_i + 1) * 15) % 35) * s)
                sx = mug_x + st_i * int(10 * s)
                draw.arc(
                    [sx - int(6 * s), mug_y - int(55 * s) - sy_off, sx + int(6 * s), mug_y - int(25 * s) - sy_off],
                    start=90,
                    end=270,
                    fill=(255, 255, 255, 210),
                    width=max(2, int(3 * s)),
                )
            for hx, hy in (l_hand, r_hand):
                draw.ellipse(
                    [hx - int(13 * s), hy - int(13 * s), hx + int(13 * s), hy + int(13 * s)],
                    fill=skin_col,
                    outline=outline_col,
                    width=line_w,
                )

        else:
            # Standard lively explaining / pointing pose with presenter wand
            l_swing = math.sin(t_seconds * 3.4) * 14.0 * s
            l_hand = (cx - torso_w // 2 - int(24 * s), torso_top + int(74 * s + l_swing))
            draw.line([l_shoulder, l_hand], fill=coat_col, width=max(10, int(25 * s)))
            draw.ellipse(
                [l_hand[0] - int(14 * s), l_hand[1] - int(14 * s), l_hand[0] + int(14 * s), l_hand[1] + int(14 * s)],
                fill=skin_col,
                outline=outline_col,
                width=line_w,
            )

            wave = math.sin(t_seconds * 4.8) * 10.0 * s
            r_hand = (cx + torso_w // 2 + int(58 * s), torso_top - int(8 * s + wave))
            draw.line([r_shoulder, r_hand], fill=coat_col, width=max(10, int(25 * s)))
            if pointing:
                tip = (r_hand[0] + int(85 * s), r_hand[1] - int(65 * s))
                draw.line([r_hand, tip], fill=accent_col, width=max(3, int(5 * s)))
                draw.ellipse(
                    [tip[0] - int(8 * s), tip[1] - int(8 * s), tip[0] + int(8 * s), tip[1] + int(8 * s)],
                    fill=(244, 63, 94, 255),
                )
            draw.ellipse(
                [r_hand[0] - int(14 * s), r_hand[1] - int(14 * s), r_hand[0] + int(14 * s), r_hand[1] + int(14 * s)],
                fill=skin_col,
                outline=outline_col,
                width=line_w,
            )

        final_w = patch_w // ss
        final_h = patch_h // ss
        smooth_patch = patch.resize((final_w, final_h), resample=Image.Resampling.LANCZOS)

        paste_x = int(center_x - final_w // 2)
        paste_y = int(bottom_y - final_h + 14)
        canvas.alpha_composite(smooth_patch, dest=(paste_x, paste_y))