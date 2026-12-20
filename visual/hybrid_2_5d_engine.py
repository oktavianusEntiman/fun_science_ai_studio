"""Hybrid 2.5D Dynamic animation engine for Fun Science AI Studio.

Provides layered 2.5D parallax depth, smooth dynamic camera motion, grounded
shadows, consistent character identity (reusing assets/characters/*.json),
optional WAV lip-sync, and responsive layouts for both 16:9 long-form and
9:16 vertical Shorts. Runs 100% locally at zero cost (Pillow + NumPy).
"""

from __future__ import annotations

import json
import math
import wave
from pathlib import Path
from typing import Callable, Dict, Generator, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a crisp local system font with safe fallback."""
    candidates = (
        ("C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/seguisb.ttf", "arialbd.ttf")
        if bold
        else ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf", "arial.ttf")
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def _hex_to_rgb(hex_color: str, fallback: Tuple[int, int, int] = (56, 189, 248)) -> Tuple[int, int, int]:
    """Safely convert #RRGGBB hex string to an RGB tuple."""
    if not isinstance(hex_color, str):
        return fallback
    raw = hex_color.strip().lstrip("#")
    if len(raw) == 6:
        try:
            return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))
        except ValueError:
            return fallback
    return fallback


def _ease_in_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 4 * x * x * x if x < 0.5 else 1 - math.pow(-2 * x + 2, 3) / 2


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> List[str]:
    words = text.split()
    if not words:
        return []
    lines: List[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        bbox = draw.textbbox((0, 0), trial, font=font)
        if bbox[2] - bbox[0] <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _extract_audio_envelope(wav_path: Optional[Path], fps: int, duration_seconds: float) -> List[float]:
    """Compute normalized per-frame RMS amplitude for lightweight local lip-sync."""
    total_frames = max(1, int(round(duration_seconds * fps)))
    if not wav_path or not wav_path.exists():
        return [0.0] * total_frames
    try:
        with wave.open(str(wav_path), "rb") as wf:
            sample_rate = wf.getframerate()
            n_channels = wf.getnchannels()
            n_frames = wf.getnframes()
            sample_width = wf.getsampwidth()
            raw = wf.readframes(n_frames)
        if sample_width == 2:
            data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        else:
            return [0.0] * total_frames
        if n_channels > 1:
            data = data.reshape(-1, n_channels).mean(axis=1)
        samples_per_video_frame = max(1, int(sample_rate / max(1, fps)))
        envelope: List[float] = []
        for idx in range(total_frames):
            start = idx * samples_per_video_frame
            end = start + samples_per_video_frame
            chunk = data[start:end]
            rms = float(np.sqrt(np.mean(chunk * chunk))) if chunk.size else 0.0
            raw_open = min(0.65, rms * 2.4)
            prev = envelope[-1] if envelope else 0.0
            smooth = prev * 0.72 + raw_open * 0.28
            envelope.append(smooth)
        return envelope
    except Exception:
        return [0.0] * total_frames


class Hybrid25DDynamicEngine:
    """Layered 2.5D dynamic engine supporting 16:9 long-form and 9:16 vertical Shorts."""

    def __init__(
        self,
        assets_dir: Optional[Path] = None,
        width: int = 1920,
        height: int = 1080,
        fps: int = 30,
    ) -> None:
        self.assets_dir = Path(assets_dir) if assets_dir else Path("assets")
        self.width = int(width)
        self.height = int(height)
        self.fps = int(fps)
        self.is_vertical = self.height > self.width
        self._characters_cache: Dict[str, Dict[str, object]] = {}
        self._load_character_profiles()
        self._bg_base = self._build_gradient_background()

    def _load_character_profiles(self) -> None:
        """Load reusable character JSON profiles so identity stays consistent across scenes."""
        chars_dir = self.assets_dir / "characters"
        if not chars_dir.exists():
            return
        for json_file in sorted(chars_dir.glob("*.json")):
            try:
                data = json.loads(json_file.read_text(encoding="utf-8"))
                cid = str(data.get("character_id", json_file.stem)).strip().lower()
                self._characters_cache[cid] = data
            except Exception:
                continue

    def _get_character_palette(self, scene_dict: Dict[str, object]) -> Tuple[str, Tuple[int, int, int], Tuple[int, int, int]]:
        """Resolve character display name and consistent primary/accent colors."""
        char_ids = scene_dict.get("characters_present") or scene_dict.get("character_ids") or []
        chosen_id = ""
        if isinstance(char_ids, list) and char_ids:
            chosen_id = str(char_ids[0]).strip().lower()
        elif isinstance(char_ids, str):
            chosen_id = char_ids.strip().lower()

        profile = self._characters_cache.get(chosen_id)
        if not profile and self._characters_cache:
            chosen_id, profile = next(iter(self._characters_cache.items()))

        if profile:
            name = str(profile.get("name", chosen_id.replace("char_", "").title() or "Pip"))
            primary = _hex_to_rgb(str(profile.get("primary_color", "#38BDF8")), (56, 189, 248))
            accent = _hex_to_rgb(str(profile.get("accent_color", "#FACC15")), (250, 204, 21))
            return name, primary, accent
        return "Pip", (56, 189, 248), (250, 204, 21)

    def _build_gradient_background(self) -> Image.Image:
        """Create a smooth vertical studio gradient background using NumPy."""
        top = np.array([15, 23, 42], dtype=np.float32)     # #0F172A
        bottom = np.array([30, 58, 138], dtype=np.float32) # #1E3A8A
        t = np.linspace(0.0, 1.0, self.height, dtype=np.float32)[:, None, None]
        grad = (top * (1.0 - t) + bottom * t).astype(np.uint8)
        arr = np.repeat(grad, self.width, axis=1)
        return Image.fromarray(arr, mode="RGB")

    def _extract_bullet_points(self, scene_dict: Dict[str, object]) -> List[str]:
        """Extract concise, contextual talking points from the scene dictionary."""
        raw_points = scene_dict.get("key_points") or scene_dict.get("infographic_points")
        if isinstance(raw_points, list) and raw_points:
            return [str(p).strip() for p in raw_points if str(p).strip()][:4]

        narration = str(scene_dict.get("narration_segment", "")).strip()
        if not narration:
            desc = str(scene_dict.get("visual_description", "")).strip()
            return [desc[:95]] if desc else ["Core science concept explained step by step."]

        sentences = [s.strip() for s in narration.replace("!", ".").replace("?", ".").split(".") if s.strip()]
        return [s[:90] + ("..." if len(s) > 90 else "") for s in sentences[:3]] or [narration[:90]]

    def _draw_parallax_midground(self, draw: ImageDraw.ImageDraw, cam_x: float, cam_y: float, t_sec: float) -> None:
        """Layer 2: subtle 2.5D midground geometric depth rings and floating bokeh."""
        shift_x = -cam_x * 0.35
        shift_y = -cam_y * 0.25

        # Subtle horizon grid / studio floor plane
        floor_y = int(self.height * (0.80 if not self.is_vertical else 0.86))
        draw.rectangle([0, floor_y, self.width, self.height], fill=(13, 27, 46))
        draw.line([(0, floor_y), (self.width, floor_y)], fill=(56, 189, 248), width=3)

        # Parallax background orbs
        orbs = [
            (0.18, 0.26, 210, (30, 64, 175)),
            (0.82, 0.22, 260, (15, 118, 110)),
            (0.60, 0.68, 180, (51, 65, 85)),
        ]
        for ox, oy, radius, color in orbs:
            cx = int(self.width * ox + shift_x + math.sin(t_sec * 0.5 + ox * 5) * 18)
            cy = int(self.height * oy + shift_y + math.cos(t_sec * 0.4 + oy * 4) * 14)
            draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=color)

    def _draw_character_2_5d(
        self,
        draw: ImageDraw.ImageDraw,
        cx: int,
        base_y: int,
        scale: float,
        primary: Tuple[int, int, int],
        accent: Tuple[int, int, int],
        t_sec: float,
        mouth_open: float,
        char_name: str,
    ) -> None:
        """Layer 3: grounded shadow + 2.5D mascot with breathing, blinking, and lip-sync."""
        bob = math.sin(t_sec * 1.4) * 3.5 * scale
        head_r = int(86 * scale)
        body_w = int(124 * scale)
        body_h = int(150 * scale)

        # Ground shadow (stays anchored on floor plane)
        sw = int(150 * scale * (1.0 - bob / (220.0 * max(0.5, scale))))
        sh = int(28 * scale)
        draw.ellipse([cx - sw // 2, base_y - sh // 2, cx + sw // 2, base_y + sh // 2], fill=(9, 16, 30))

        # Torso
        body_y0 = int(base_y - body_h - 14 * scale + bob)
        draw.rounded_rectangle(
            [cx - body_w // 2, body_y0, cx + body_w // 2, body_y0 + body_h],
            radius=int(42 * scale),
            fill=primary,
            outline=(248, 250, 252),
            width=max(2, int(4 * scale)),
        )

        # Interactive floating science orb prop held beside character
        orb_x = int(cx + body_w * 0.72 + math.sin(t_sec * 2.1) * 10 * scale)
        orb_y = int(body_y0 + body_h * 0.35 + math.cos(t_sec * 2.8) * 12 * scale)
        orb_r = int(28 * scale)
        draw.ellipse([orb_x - orb_r, orb_y - orb_r, orb_x + orb_r, orb_y + orb_r], fill=accent, outline=(255, 255, 255), width=max(2, int(3 * scale)))

        # Head
        head_cy = int(body_y0 - head_r * 0.78)
        draw.ellipse(
            [cx - head_r, head_cy - head_r, cx + head_r, head_cy + head_r],
            fill=(248, 250, 252),
            outline=primary,
            width=max(3, int(6 * scale)),
        )

        # Blinking eyes
        is_blinking = (int(t_sec * 10) % 38 == 0)
        eye_y = head_cy - int(14 * scale)
        eye_dx = int(30 * scale)
        if is_blinking:
            draw.line([(cx - eye_dx - 12, eye_y), (cx - eye_dx + 12, eye_y)], fill=(15, 23, 42), width=4)
            draw.line([(cx + eye_dx - 12, eye_y), (cx + eye_dx + 12, eye_y)], fill=(15, 23, 42), width=4)
        else:
            er = max(6, int(11 * scale))
            draw.ellipse([cx - eye_dx - er, eye_y - er, cx - eye_dx + er, eye_y + er], fill=(15, 23, 42))
            draw.ellipse([cx + eye_dx - er, eye_y - er, cx + eye_dx + er, eye_y + er], fill=(15, 23, 42))

        # Lip-sync mouth
        mouth_y = head_cy + int(28 * scale)
        mw = int(28 * scale)
        mh = int((4 + min(0.65, mouth_open) * 14) * scale)
        draw.ellipse([cx - mw // 2, mouth_y - mh // 2, cx + mw // 2, mouth_y + mh // 2], fill=(239, 68, 68))

        # Subtle character badge
        font_badge = _load_font(max(18, int(24 * scale)))
        bbox = draw.textbbox((0, 0), char_name, font=font_badge)
        tw = bbox[2] - bbox[0]
        draw.text((cx - tw // 2, base_y + int(18 * scale)), char_name, font=font_badge, fill=(226, 232, 240))

    def _draw_dynamic_infographic(
        self,
        draw: ImageDraw.ImageDraw,
        title: str,
        points: List[str],
        progress: float,
        cam_x: float,
    ) -> None:
        """Layer 4: responsive infographic panel with animated bullet reveal."""
        shift_x = int(cam_x * 0.15)
        if self.is_vertical:
            x0, y0 = int(self.width * 0.08) + shift_x, int(self.height * 0.08)
            x1, y1 = int(self.width * 0.92) + shift_x, int(self.height * 0.48)
        else:
            x0, y0 = int(self.width * 0.42) + shift_x, int(self.height * 0.14)
            x1, y1 = int(self.width * 0.93) + shift_x, int(self.height * 0.74)

        # Panel shadow + card
        draw.rounded_rectangle([x0 + 10, y0 + 12, x1 + 10, y1 + 12], radius=28, fill=(9, 16, 30))
        draw.rounded_rectangle(
            [x0, y0, x1, y1],
            radius=28,
            fill=(30, 41, 59),
            outline=(56, 189, 248),
            width=4,
        )

        f_title = _load_font(44 if not self.is_vertical else 40, bold=True)
        f_body = _load_font(30 if not self.is_vertical else 28, bold=False)

        pad_x = 44
        cur_y = y0 + 38
        max_tw = (x1 - x0) - pad_x * 2
        title_lines = _wrap_text(draw, title.upper() or "SCIENCE INSIGHT", f_title, max_tw)[:2]
        for line in title_lines:
            draw.text((x0 + pad_x, cur_y), line, font=f_title, fill=(250, 204, 21))
            cur_y += 50

        cur_y += 16
        draw.line([(x0 + pad_x, cur_y), (x1 - pad_x, cur_y)], fill=(71, 85, 105), width=3)
        cur_y += 28

        # Sequentially reveal bullet points across scene duration
        for idx, pt in enumerate(points):
            reveal_threshold = idx * 0.18
            if progress < reveal_threshold:
                continue
            wrapped = _wrap_text(draw, f"• {pt}", f_body, max_tw)[:2]
            for line in wrapped:
                draw.text((x0 + pad_x, cur_y), line, font=f_body, fill=(248, 250, 252))
                cur_y += 40
            cur_y += 18

    def render_frame(
        self,
        scene_dict: Dict[str, object],
        t_seconds: float,
        duration_seconds: float,
        mouth_open: float = 0.0,
    ) -> Image.Image:
        """Render a single 2.5D dynamic RGB frame at timestamp t_seconds."""
        progress = max(0.0, min(1.0, t_seconds / max(0.01, duration_seconds)))
        eased = _ease_in_out_cubic(progress)

        # Dynamic camera offset (subtle parallax motion)
        cam_x = math.sin(eased * math.pi) * 26.0
        cam_y = math.cos(eased * math.pi * 0.5) * 10.0

        frame = self._bg_base.copy()
        draw = ImageDraw.Draw(frame)

        # Layer 2: parallax midground + floor plane
        self._draw_parallax_midground(draw, cam_x, cam_y, t_seconds)

        # Layer 3: character with consistent identity, shadow, and interactive prop
        char_name, primary, accent = self._get_character_palette(scene_dict)
        if self.is_vertical:
            char_x = int(self.width * 0.50 + cam_x * 0.6)
            char_y = int(self.height * 0.85)
            char_scale = 1.15
        else:
            char_x = int(self.width * 0.22 + cam_x * 0.6)
            char_y = int(self.height * 0.79)
            char_scale = 1.18

        self._draw_character_2_5d(
            draw=draw,
            cx=char_x,
            base_y=char_y,
            scale=char_scale,
            primary=primary,
            accent=accent,
            t_sec=t_seconds,
            mouth_open=mouth_open,
            char_name=char_name,
        )

        # Layer 4: dynamic infographic card
        title = str(scene_dict.get("chapter_title") or scene_dict.get("title") or "Science Concept")
        points = self._extract_bullet_points(scene_dict)
        self._draw_dynamic_infographic(draw, title, points, progress, cam_x)

        return frame

    def iter_scene_frames(
        self,
        scene_dict: Dict[str, object],
        duration_seconds: float,
        scene_wav_path: Optional[Path] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> Generator[Image.Image, None, None]:
        """Yield RGB Pillow frames for FFmpeg stdin piping."""
        total_frames = max(1, int(round(duration_seconds * self.fps)))
        envelope = _extract_audio_envelope(scene_wav_path, self.fps, duration_seconds)
        for frame_idx in range(total_frames):
            if cancel_check and not cancel_check():
                raise InterruptedError("Hybrid 2.5D rendering cancelled by user.")
            t_sec = frame_idx / float(self.fps)
            mouth = envelope[frame_idx] if frame_idx < len(envelope) else 0.0
            yield self.render_frame(
                scene_dict=scene_dict,
                t_seconds=t_sec,
                duration_seconds=duration_seconds,
                mouth_open=mouth,
            )
