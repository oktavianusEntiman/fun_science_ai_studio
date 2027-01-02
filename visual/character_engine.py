"""Action-driven 2D Chibi female character engine with expressive storytelling poses."""

import json
import math
from pathlib import Path
from typing import List, Tuple
from PIL import Image, ImageDraw, ImageFont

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
        speech_bubble: str = "",
        beat_index: int = 0,
        micro_zoom: float = 1.0,
    ) -> None:
        """Render expressive Chibi character executing contextual acting poses."""
        ss = 2
        patch_w = int(660 * scale * ss)
        patch_h = int(720 * scale * ss)
        patch = Image.new("RGBA", (patch_w, patch_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(patch, "RGBA")

        beat_zoom = max(0.92, min(1.05, float(micro_zoom) * (1.0 + 0.028 * math.sin(t_seconds * 1.45 + beat_index * 1.7))))
        s = scale * beat_zoom * ss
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
        blush_col = (253, 172, 182, 255)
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
        elif action_pose == "walk_in_bounce":
            hop = abs(math.sin(t_seconds * 8.5)) * 18.0 * s * max(0.0, 1.0 - t_seconds / 1.1)
            bounce = hop + (abs(math.sin(t_seconds * 4.5 + beat_index)) * 9.0 * s)
            sway_x = math.sin(t_seconds * 2.6 + beat_index) * 8.0 * s
            head_tilt = math.sin(t_seconds * 3.6 + beat_index) * 5.0 * s
        elif action_pose == "lean_explain":
            bounce = abs(math.sin(t_seconds * 4.0 + beat_index * 0.9)) * 7.5 * s if is_speaking else math.sin(t_seconds * 2.4) * 3.0 * s
            sway_x = (8.0 + math.sin(t_seconds * 2.2) * 5.0) * s
            head_tilt = (5.0 + math.sin(t_seconds * 2.9 + beat_index) * 3.5) * s
        else:
            phase = beat_index * 1.15
            bounce = (
                abs(math.sin(t_seconds * 4.2 + phase)) * 9.0 * s
                if is_speaking
                else math.sin(t_seconds * 2.5 + phase) * 3.5 * s
            )
            sway_x = math.sin(t_seconds * 2.1 + phase) * 7.0 * s
            head_tilt = math.sin(t_seconds * 3.0 + phase) * 4.5 * s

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

        # Cheeks (consistent soft pink, clear of scaled eye outlines)
        cheek_y = head_cy + int(32 * s)
        for side in (-1, 1):
            ch_x = head_cx + side * int(64 * s)
            draw.ellipse(
                [ch_x - int(18 * s), cheek_y - int(9 * s), ch_x + int(18 * s), cheek_y + int(9 * s)],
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
            if is_blinking:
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
                if action_pose == "brain_freeze_shock":
                    eye_scale = 1.15
                elif expression == "shocked":
                    eye_scale = 1.10
                elif expression == "curious":
                    eye_scale = 1.03
                else:
                    eye_scale = 1.00
                cur_rx = int(eye_rx * eye_scale)
                cur_ry = int(eye_ry * eye_scale)
                draw.ellipse(
                    [ex - cur_rx, eye_y - cur_ry, ex + cur_rx, eye_y + cur_ry],
                    fill=(30, 41, 68, 255),
                    outline=outline_col,
                    width=max(2, int(3 * s)),
                )
                lash_x = ex + side * cur_rx
                draw.line(
                    [(lash_x, eye_y - int(8 * s * eye_scale)), (lash_x + side * int(10 * s), eye_y - int(15 * s * eye_scale))],
                    fill=outline_col,
                    width=max(3, int(4 * s)),
                )
                look_x = int(math.sin(t_seconds * 1.5) * 3.0 * s)
                draw.ellipse(
                    [
                        ex - int(8 * s * eye_scale) + look_x,
                        eye_y - int(12 * s * eye_scale),
                        ex + int(4 * s * eye_scale) + look_x,
                        eye_y - int(1 * s * eye_scale),
                    ],
                    fill=(255, 255, 255, 255),
                )
                draw.ellipse(
                    [
                        ex + int(2 * s * eye_scale) + look_x,
                        eye_y + int(3 * s * eye_scale),
                        ex + int(7 * s * eye_scale) + look_x,
                        eye_y + int(8 * s * eye_scale),
                    ],
                    fill=(255, 255, 255, 225),
                )
            shocked_hi = action_pose == "brain_freeze_shock" or expression == "shocked"
            brow_y = eye_y - eye_ry - (int(14 * s) if shocked_hi else int(8 * s))
            if action_pose == "brain_freeze_shock":
                tilt = -6 * side * s
            elif expression == "shocked":
                tilt = -3 * side * s
            elif expression == "thinking":
                tilt = (5 * s) if side == -1 else (-2 * s)
            elif expression == "curious":
                tilt = 4 * side * s
            else:
                tilt = 0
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
            m_boost = 1.22 if expression == "shocked" else 1.0
            open_h = int((6 + 13 * abs(math.sin(t_seconds * 12.0))) * s * m_boost)
            mouth_w = int(15 * s * (1.12 if expression == "shocked" else 1.0))
            draw.rounded_rectangle(
                [head_cx - mouth_w, mouth_y - open_h // 2, head_cx + mouth_w, mouth_y + open_h],
                radius=int(10 * s),
                fill=(244, 63, 94, 255),
                outline=outline_col,
                width=max(2, int(3 * s)),
            )
        elif expression == "shocked":
            draw.ellipse(
                [head_cx - int(11 * s), mouth_y - int(11 * s), head_cx + int(11 * s), mouth_y + int(11 * s)],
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
            # Varied lively poses across points/scenes (beat_index % 3)
            pose_variant = int(beat_index) % 3
            if not pointing and pose_variant == 1:
                # Thinking-chin pose
                l_hand = (cx - torso_w // 2 - int(10 * s), torso_top + int(78 * s))
                r_hand = (head_cx + int(34 * s), head_cy + int(78 * s + math.sin(t_seconds * 3.0) * 3.0 * s))
                draw.line([l_shoulder, l_hand], fill=coat_col, width=max(10, int(25 * s)))
                draw.line([r_shoulder, r_hand], fill=coat_col, width=max(10, int(25 * s)))
                for hx, hy in (l_hand, r_hand):
                    draw.ellipse(
                        [hx - int(14 * s), hy - int(14 * s), hx + int(14 * s), hy + int(14 * s)],
                        fill=skin_col, outline=outline_col, width=line_w,
                    )
            elif not pointing and pose_variant == 2:
                # Open-present / curious shrug pose
                lift = math.sin(t_seconds * 4.2 + beat_index) * 8.0 * s
                l_hand = (cx - torso_w // 2 - int(48 * s), torso_top + int(22 * s + lift))
                r_hand = (cx + torso_w // 2 + int(48 * s), torso_top + int(18 * s - lift))
                draw.line([l_shoulder, l_hand], fill=coat_col, width=max(10, int(25 * s)))
                draw.line([r_shoulder, r_hand], fill=coat_col, width=max(10, int(25 * s)))
                for hx, hy in (l_hand, r_hand):
                    draw.ellipse(
                        [hx - int(14 * s), hy - int(14 * s), hx + int(14 * s), hy + int(14 * s)],
                        fill=skin_col, outline=outline_col, width=line_w,
                    )
            else:
                l_swing = math.sin(t_seconds * 3.4 + beat_index) * 14.0 * s
                l_hand = (cx - torso_w // 2 - int(24 * s), torso_top + int(74 * s + l_swing))
                draw.line([l_shoulder, l_hand], fill=coat_col, width=max(10, int(25 * s)))
                draw.ellipse(
                    [l_hand[0] - int(14 * s), l_hand[1] - int(14 * s), l_hand[0] + int(14 * s), l_hand[1] + int(14 * s)],
                    fill=skin_col,
                    outline=outline_col,
                    width=line_w,
                )

                wave = math.sin(t_seconds * 4.8 + beat_index) * 10.0 * s
                r_hand = (cx + torso_w // 2 + int(58 * s), torso_top - int((8 + 6 * (pose_variant == 1)) * s + wave))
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

        clean_bubble = " ".join((speech_bubble or "").split())
        if clean_bubble:
            abs_head_cx = paste_x + head_cx / ss
            abs_head_top = paste_y + (head_cy - head_ry) / ss
            prefer_right = center_x < (canvas.width * 0.58)
            self._draw_speech_bubble(
                canvas,
                anchor_x=int(abs_head_cx),
                head_top_y=int(abs_head_top),
                text=clean_bubble,
                outline_col=outline_col,
                accent_col=accent_col,
                scale=scale,
                t_seconds=t_seconds,
                prefer_right=prefer_right,
            )

    def _load_bubble_font(self, size: int) -> ImageFont.ImageFont:
        for fname in ("segoeuib.ttf", "arialbd.ttf", "calibrib.ttf", "DejaVuSans-Bold.ttf"):
            try:
                return ImageFont.truetype(fname, size=size)
            except Exception:
                continue
        return ImageFont.load_default()

    def _draw_speech_bubble(
        self,
        canvas: Image.Image,
        anchor_x: int,
        head_top_y: int,
        text: str,
        outline_col: Tuple[int, int, int, int],
        accent_col: Tuple[int, int, int, int],
        scale: float = 1.0,
        t_seconds: float = 0.0,
        prefer_right: bool = True,
    ) -> None:
        words = text.split()[:5]
        if not words:
            return
        tmp_draw = ImageDraw.Draw(canvas, "RGBA")
        max_w = min(290, max(160, canvas.width // 5))
        lines = []
        font = self._load_bubble_font(22)
        for sz in range(24, 15, -1):
            font = self._load_bubble_font(sz)
            cur = words[0]
            built = []
            for w in words[1:]:
                cand = f"{cur} {w}"
                bb = tmp_draw.textbbox((0, 0), cand, font=font)
                if (bb[2] - bb[0]) <= max_w - 36:
                    cur = cand
                else:
                    built.append(cur)
                    cur = w
            built.append(cur)
            if len(built) <= 2 and all((tmp_draw.textbbox((0, 0), ln, font=font)[2] - tmp_draw.textbbox((0, 0), ln, font=font)[0]) <= max_w - 32 for ln in built):
                lines = built
                break
        if not lines:
            lines = [" ".join(words)]

        bbs = [tmp_draw.textbbox((0, 0), ln, font=font) for ln in lines]
        text_w = max(b[2] - b[0] for b in bbs)
        line_hs = [b[3] - b[1] for b in bbs]
        line_gap = 4
        text_h = sum(line_hs) + max(0, len(lines) - 1) * line_gap
        pad_x, pad_y = 20, 12
        bw = max(96, text_w + pad_x * 2 + 6)
        bh = max(46, text_h + pad_y * 2)
        tail_h = 20
        bob_y = int(math.sin(t_seconds * 3.2) * 3.0)

        bx0 = int(anchor_x + 36 * scale) if prefer_right else int(anchor_x - bw - 36 * scale)
        by0 = int(head_top_y - bh * 0.52) + bob_y
        bx0 = max(16, min(canvas.width - bw - 16, bx0))
        by0 = max(16, min(canvas.height - bh - tail_h - 16, by0))

        patch = Image.new("RGBA", (bw + 16, bh + tail_h + 16), (0, 0, 0, 0))
        pd = ImageDraw.Draw(patch, "RGBA")
        ox, oy = 8, 8

        # Comic shadow
        pd.rounded_rectangle([ox + 4, oy + 5, ox + bw + 4, oy + bh + 5], radius=20, fill=(15, 23, 42, 70))

        # Tail pointing toward character head
        if prefer_right:
            tb_l, tb_r, tip_x = ox + 22, ox + 46, ox + 8
        else:
            tb_l, tb_r, tip_x = ox + bw - 46, ox + bw - 22, ox + bw - 8
        tail_pts = [(tb_l, oy + bh - 6), (tb_r, oy + bh - 6), (tip_x, oy + bh + tail_h)]
        pd.polygon(tail_pts, fill=(255, 255, 255, 250), outline=outline_col, width=4)

        # Bubble body + yellow left accent bar
        pd.rounded_rectangle([ox, oy, ox + bw, oy + bh], radius=20, fill=(255, 255, 255, 250), outline=outline_col, width=4)
        pd.polygon([(tb_l + 3, oy + bh - 10), (tb_r - 3, oy + bh - 10), (tip_x, oy + bh + tail_h - 5)], fill=(255, 255, 255, 250))
        pd.rounded_rectangle([ox + 8, oy + 11, ox + 14, oy + bh - 11], radius=3, fill=accent_col)

        ty = oy + (bh - text_h) // 2
        for ln, bb, lh in zip(lines, bbs, line_hs):
            lw = bb[2] - bb[0]
            tx = ox + 6 + (bw - 6 - lw) // 2 - bb[0]
            pd.text((tx, ty - bb[1]), ln, fill=(15, 23, 42, 255), font=font)
            ty += lh + line_gap

        if canvas.mode == "RGBA":
            canvas.alpha_composite(patch, dest=(bx0 - ox, by0 - oy))
        else:
            canvas.paste(patch, (bx0 - ox, by0 - oy), patch)