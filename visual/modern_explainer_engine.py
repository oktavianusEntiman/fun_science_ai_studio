"""Modern Explainer Studio engine for Fun Science AI Studio.

Faithfully recreates the visual language of popular Indonesian science shorts:
1. Kok Bisa Klip (2D stickman, warm peach park sky, sun rays, floating white pills)
2. Kata Kia (2D flat cartoon, village sky, house, toa pole, Pak RT & Kia, speech bubble)
3. Kok Bisa 3D (expressive 3D host in button blue torso + smiling 3D atom/metal spheres)
4. Pak Joko (2D stickman street scene, colorful houses, vendor cart, wok, chalkboard sign)
5. Kok Bisa Suramadu (2D flat cartoon, twin-pylon red-cable bridge, cargo ship, dual hosts,
   bold yellow outlined top headline)

Notes:
- NO spoken-word subtitles are drawn on video frames (subtitles are exported to .srt).
- Intro, channel bumper (Fizzle Theory), and outro CTA remain fully preserved.
- Missing scene props are automatically generated with AI based on script/narration context
  and cached in assets/props/.
"""

from __future__ import annotations

import json
import math
import re
import wave
from pathlib import Path
from typing import Callable, Dict, Generator, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from visual.prop_library_generator import (
    composite_prop_layer,
    resolve_or_generate_scene_prop,
)


INK = (30, 41, 59)        # Crisp dark cartoon outline (#1E293B)
INK_DEEP = (15, 23, 42)   # Deep black-slate stroke for bold titles (#0F172A)


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ("C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "arialbd.ttf")
        if bold
        else ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "arial.ttf")
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=max(10, int(size)))
        except Exception:
            continue
    return ImageFont.load_default()


def _hex_to_rgb(hex_color: str, fallback: Tuple[int, int, int] = (56, 189, 248)) -> Tuple[int, int, int]:
    if not isinstance(hex_color, str):
        return fallback
    raw = hex_color.strip().lstrip("#")
    if len(raw) == 6:
        try:
            return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))
        except ValueError:
            return fallback
    return fallback


def _shade(rgb: Tuple[int, int, int], factor: float) -> Tuple[int, int, int]:
    return (
        max(0, min(255, int(rgb[0] * factor))),
        max(0, min(255, int(rgb[1] * factor))),
        max(0, min(255, int(rgb[2] * factor))),
    )


def _make_vertical_gradient(
    width: int,
    height: int,
    top_rgb: Tuple[int, int, int],
    bot_rgb: Tuple[int, int, int],
) -> Image.Image:
    top = np.array(top_rgb, dtype=np.float32)
    bot = np.array(bot_rgb, dtype=np.float32)
    t = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None, None]
    arr = np.repeat((top * (1.0 - t) + bot * t).astype(np.uint8), width, axis=1)
    return Image.fromarray(arr, mode="RGB")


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


def _extract_smooth_lip_sync(wav_path: Optional[Path], fps: int, duration_seconds: float) -> List[float]:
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
        if sample_width != 2:
            return [0.0] * total_frames
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if n_channels > 1:
            data = data.reshape(-1, n_channels).mean(axis=1)
        spvf = max(1, int(sample_rate / max(1, fps)))
        env: List[float] = []
        for idx in range(total_frames):
            chunk = data[idx * spvf : (idx + 1) * spvf]
            rms = float(np.sqrt(np.mean(chunk * chunk))) if chunk.size else 0.0
            raw_open = min(0.85, rms * 2.8)
            prev = env[-1] if env else 0.0
            env.append(prev * 0.70 + raw_open * 0.30)
        return env
    except Exception:
        return [0.0] * total_frames


def _draw_outlined_text(
    draw: ImageDraw.ImageDraw,
    pos: Tuple[int, int],
    text: str,
    font: ImageFont.ImageFont,
    fill: Tuple[int, int, int],
    stroke_fill: Tuple[int, int, int] = INK_DEEP,
    stroke_width: int = 5,
) -> None:
    draw.text(
        pos,
        text,
        font=font,
        fill=fill,
        stroke_width=stroke_width,
        stroke_fill=stroke_fill,
    )


def _draw_cloud(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    scale: float = 1.0,
    fill: Tuple[int, int, int] = (255, 255, 255),
) -> None:
    puffs = [(-44, 6, 30), (-16, -12, 36), (18, -6, 32), (46, 8, 24)]
    for dx, dy, r in puffs:
        rr = int(r * scale)
        x = cx + int(dx * scale)
        y = cy + int(dy * scale)
        draw.ellipse([x - rr, y - rr, x + rr, y + rr], fill=fill)
    draw.rounded_rectangle(
        [cx - int(56 * scale), cy, cx + int(56 * scale), cy + int(28 * scale)],
        radius=int(14 * scale),
        fill=fill,
    )


def _draw_shaded_sphere(
    base_img: Image.Image,
    cx: int,
    cy: int,
    radius: int,
    base_color: Tuple[int, int, int],
    highlight_shift: Tuple[float, float] = (-0.32, -0.34),
) -> None:
    r = max(4, int(radius))
    size = r * 2
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    nx = (xx - r) / float(r)
    ny = (yy - r) / float(r)
    dist2 = nx * nx + ny * ny
    mask = dist2 <= 1.0
    nz = np.sqrt(np.clip(1.0 - dist2, 0.0, 1.0))

    lx, ly, lz = -0.45, -0.52, 0.72
    diffuse = np.clip(nx * lx + ny * ly + nz * lz, 0.0, 1.0)
    light = 0.38 + diffuse * 0.62
    hx, hy = nx - highlight_shift[0], ny - highlight_shift[1]
    spec = np.exp(-(hx * hx + hy * hy) * 14.0) * 0.48

    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    for c in range(3):
        val = np.clip(base_color[c] * light + 255.0 * spec, 0, 255)
        rgba[..., c] = val.astype(np.uint8)
    rgba[..., 3] = np.where(mask, 255, 0).astype(np.uint8)

    sphere = Image.fromarray(rgba, mode="RGBA")
    base_img.paste(sphere, (cx - r, cy - r), sphere)


def _draw_smiling_atom_sphere(
    base_img: Image.Image,
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    radius: int,
    color: Tuple[int, int, int],
    label: str = "",
) -> None:
    _draw_shaded_sphere(base_img, cx, cy, radius, color)
    er = max(2, radius // 8)
    dx = max(5, int(radius * 0.32))
    ey = cy - int(radius * 0.08)
    draw.ellipse([cx - dx - er, ey - er, cx - dx + er, ey + er], fill=INK_DEEP)
    draw.ellipse([cx + dx - er, ey - er, cx + dx + er, ey + er], fill=INK_DEEP)
    # Catchlights
    cr = max(1, er // 2)
    draw.ellipse([cx - dx - cr, ey - er, cx - dx + cr, ey - er + cr * 2], fill=(255, 255, 255))
    draw.ellipse([cx + dx - cr, ey - er, cx + dx + cr, ey - er + cr * 2], fill=(255, 255, 255))
    # Friendly smile arc
    mw = int(radius * 0.42)
    mh = int(radius * 0.30)
    draw.arc([cx - mw, cy - mh // 3, cx + mw, cy + mh + 2], start=15, end=165, fill=INK_DEEP, width=max(2, radius // 11))
    if label:
        f_lbl = _load_font(max(14, int(radius * 0.44)), bold=True)
        lb = draw.textbbox((0, 0), label, font=f_lbl)
        lw = lb[2] - lb[0]
        _draw_outlined_text(draw, (cx - lw // 2, cy + radius + 4), label, f_lbl, (248, 250, 252), INK_DEEP, stroke_width=3)


def _draw_capsule_limb(
    draw: ImageDraw.ImageDraw,
    p0: Tuple[float, float],
    p1: Tuple[float, float],
    thickness: int,
    fill: Tuple[int, int, int],
    outline: Optional[Tuple[int, int, int]] = None,
    outline_width: int = 0,
) -> None:
    r = max(1, thickness // 2)
    if outline and outline_width > 0:
        ow = thickness + outline_width * 2
        orr = ow // 2
        draw.line([p0, p1], fill=outline, width=ow)
        draw.ellipse([p0[0] - orr, p0[1] - orr, p0[0] + orr, p0[1] + orr], fill=outline)
        draw.ellipse([p1[0] - orr, p1[1] - orr, p1[0] + orr, p1[1] + orr], fill=outline)
    draw.line([p0, p1], fill=fill, width=thickness)
    draw.ellipse([p0[0] - r, p0[1] - r, p0[0] + r, p0[1] + r], fill=fill)
    draw.ellipse([p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r], fill=fill)


def _clean_display_title(raw_title: str) -> str:
    t = str(raw_title or "").strip()
    t = re.sub(
        r"^(?:cold\s*open\s*hook|cold\s*open|opening\s*hook|hook|intro(?:duction)?|outro|cta|act\s*\d+|scene\s*\d+[a-z]?)\s*[:\-–—|]*\s*",
        "",
        t,
        flags=re.IGNORECASE,
    )
    if re.fullmatch(
        r"(?:cold\s*open\s*hook|cold\s*open|opening\s*hook|hook|intro(?:duction)?|outro|cta|act\s*\d+|scene\s*\d+[a-z]?)",
        t.strip(),
        flags=re.IGNORECASE,
    ):
        return ""
    return t.strip()


def _clean_char_name(name: str) -> str:
    if str(name or "").strip().lower() in ("nova", "host", "narrator", "dr. nova"):
        return ""
    return str(name or "").strip()


def _extract_data_badges(scene_dict: Dict[str, object]) -> List[str]:
    combined = " ".join(
        [
            str(scene_dict.get("chapter_title", "")),
            str(scene_dict.get("narration_segment", "")),
            " ".join(str(x) for x in (scene_dict.get("on_screen_text") or [])),
            " ".join(str(x) for x in (scene_dict.get("key_points") or [])),
        ]
    )
    pattern = r"\b\d+(?:[.,]\d+)?\s*(?:km|m|cm|mm|menit|min|detik|sec|s|jam|hr|%|°C|°F|Hz|kHz|kg|g|tahun|years|Rp|USD|\$|biji|kali|x|×)\b"
    matches = re.findall(pattern, combined, flags=re.IGNORECASE)
    unique: List[str] = []
    for m in matches:
        clean = re.sub(r"\s+", " ", m).strip()
        if clean.lower() not in [u.lower() for u in unique]:
            unique.append(clean)
    return unique[:3]


def _extract_short_labels(scene_dict: Dict[str, object]) -> List[str]:
    """Return 1-2 short floating pill labels (Ref 1 style: 'Keringat', 'Minyak kulit')."""
    raw = scene_dict.get("on_screen_text") or scene_dict.get("key_points") or []
    labels: List[str] = []
    if isinstance(raw, list):
        for item in raw:
            txt = re.sub(r"\s+", " ", str(item)).strip(" •-–—:.,")
            if 2 <= len(txt) <= 28:
                labels.append(txt)
    if not labels:
        labels.extend(_extract_data_badges(scene_dict))
    return labels[:2]


def _extract_speech_callout(scene_dict: Dict[str, object]) -> str:
    """Optional short exclamation/word for speech bubble (Ref 2 style: 'PENGUMUMAN!')."""
    narration = str(scene_dict.get("narration_segment", "")).strip()
    excls = re.findall(r"([A-Za-z][A-Za-z0-9\s]{1,18}!)", narration)
    if excls:
        return excls[0].strip().upper()
    return ""


def _detect_scene_world(scene_dict: Dict[str, object]) -> str:
    blob = " ".join(
        [
            str(scene_dict.get("chapter_title", "")),
            str(scene_dict.get("title", "")),
            str(scene_dict.get("narration_segment", "")),
            str(scene_dict.get("visual_description", "")),
        ]
    ).lower()

    if any(k in blob for k in ("jembatan", "bridge", "suramadu", "selat", "kabel", "pilon", "pylon", "ship", "kapal")):
        return "bridge"
    if any(k in blob for k in ("kembang api", "firework", "natrium", "stronsium", "tembaga", "atom", "electron", "elektron", "orbit", "planet", "space", "bintang", "quantum", "light", "cahaya", "warna")):
        return "fireworks_3d"
    if any(k in blob for k in ("gorengan", "bakwan", "warung", "gerobak", "jual", "pedagang", "pasar", "toko", "bisnis", "harga", "street", "road", "jalan", "coffee", "kopi", "makan", "food", "panas", "dingin", "suhu")):
        return "street"
    if any(k in blob for k in ("suara", "sound", "voice", "rekam", "rekaman", "mic", "toa", "pengumuman", "speaker", "desa", "kampung", "rumah", "village", "wave", "gelombang", "hz")):
        return "village"
    if any(k in blob for k in ("mandi", "keringat", "minyak", "kulit", "bau", "sabun", "tubuh", "body", "sweat", "skin", "taman", "park", "otak", "brain", "freeze")):
        return "park"
    return "village"


# ---------------------------------------------------------------------------
# Reference-Accurate Full-Screen Backgrounds
# ---------------------------------------------------------------------------

def _draw_world_park(draw: ImageDraw.ImageDraw, width: int, height: int, t_sec: float) -> int:
    """Ref 1 (Kok Bisa Klip): Warm peach sky, radiant sun, rounded hills, dirt path, bench."""
    horizon_y = int(height * 0.72)

    # Radiant sun on the left
    sun_x, sun_y = int(width * 0.14), int(height * 0.56)
    sun_r = int(min(width, height) * 0.085)
    for i in range(12):
        ang = (i / 12.0) * math.tau + t_sec * 0.12
        x0 = sun_x + int(math.cos(ang) * (sun_r + 12))
        y0 = sun_y + int(math.sin(ang) * (sun_r + 12))
        x1 = sun_x + int(math.cos(ang) * (sun_r + 42))
        y1 = sun_y + int(math.sin(ang) * (sun_r + 42))
        draw.line([(x0, y0), (x1, y1)], fill=(234, 88, 12), width=3)
    draw.ellipse([sun_x - sun_r, sun_y - sun_r, sun_x + sun_r, sun_y + sun_r], fill=(249, 115, 22), outline=(251, 191, 36), width=5)

    # Soft peach clouds
    drift = int(math.sin(t_sec * 0.25) * 18)
    _draw_cloud(draw, int(width * 0.80) + drift, int(height * 0.14), scale=1.25, fill=(254, 215, 170))
    _draw_cloud(draw, int(width * 0.18) - drift, int(height * 0.11), scale=0.95, fill=(254, 215, 170))

    # Rounded distant hills
    draw.ellipse([-int(width * 0.12), horizon_y - int(height * 0.22), int(width * 0.28), horizon_y + int(height * 0.18)], fill=(183, 189, 148))
    draw.ellipse([int(width * 0.30), horizon_y - int(height * 0.30), int(width * 0.78), horizon_y + int(height * 0.22)], fill=(166, 179, 134))

    # Park bench on right
    bx = int(width * 0.82)
    by = horizon_y - 68
    draw.rounded_rectangle([bx, by, bx + int(width * 0.16), by + 34], radius=6, fill=(217, 155, 102), outline=INK, width=3)
    draw.rectangle([bx, by + 38, bx + int(width * 0.16), by + 54], fill=(180, 120, 74), outline=INK, width=3)
    draw.rectangle([bx + 18, by + 54, bx + 32, horizon_y + 10], fill=(120, 90, 70), outline=INK, width=3)

    # Green tree on left & bush on right
    draw.ellipse([-int(width * 0.08), horizon_y - int(height * 0.42), int(width * 0.10), horizon_y - int(height * 0.18)], fill=(104, 159, 86), outline=INK, width=3)
    draw.ellipse([int(width * 0.78), horizon_y - 44, int(width * 1.06), horizon_y + 56], fill=(104, 159, 86), outline=INK, width=3)

    # Green lawn
    draw.rectangle([0, horizon_y, width, height], fill=(140, 179, 98))
    draw.line([(0, horizon_y), (width, horizon_y)], fill=INK, width=3)

    # Perspective cream dirt path
    draw.polygon(
        [
            (int(width * 0.36), horizon_y),
            (int(width * 0.64), horizon_y),
            (int(width * 0.94), height),
            (int(width * 0.06), height),
        ],
        fill=(246, 206, 162),
        outline=INK,
        width=3,
    )

    # Tiny cute flowers along the lawn
    for fx_r, fy_r, col in [(0.16, 0.80, (250, 204, 21)), (0.23, 0.84, (244, 114, 182)), (0.84, 0.82, (250, 204, 21))]:
        fx, fy = int(width * fx_r), int(height * fy_r)
        draw.line([(fx, fy), (fx, fy + 38)], fill=(71, 114, 58), width=3)
        draw.ellipse([fx - 12, fy - 12, fx + 12, fy + 12], fill=col, outline=INK, width=2)

    return int(height * 0.83)


def _draw_world_village(draw: ImageDraw.ImageDraw, width: int, height: int, t_sec: float) -> int:
    """Ref 2 (Kata Kia): Bright sky blue, clouds, green grass, house, red-white toa pole, wood ledge."""
    horizon_y = int(height * 0.66)

    drift = int(math.sin(t_sec * 0.22) * 20)
    _draw_cloud(draw, int(width * 0.24) + drift, int(height * 0.16), scale=1.35)
    _draw_cloud(draw, int(width * 0.68) - drift, int(height * 0.20), scale=1.15)
    _draw_cloud(draw, int(width * 0.86) + drift // 2, int(height * 0.12), scale=0.85)

    # Green grassy lawn
    draw.rectangle([0, horizon_y, width, height], fill=(156, 204, 101))
    draw.line([(0, horizon_y), (width, horizon_y)], fill=INK, width=3)

    # Cozy village house on the left
    hx0 = int(width * 0.04)
    hw = int(width * 0.30 if width > height else width * 0.46)
    hy_top = horizon_y - int(height * 0.20)
    roof_peak = hy_top - int(height * 0.14)
    draw.rectangle([hx0, hy_top, hx0 + hw, horizon_y + 16], fill=(246, 214, 129), outline=INK, width=4)
    draw.polygon(
        [(hx0 - 22, hy_top + 4), (hx0 + hw // 2, roof_peak), (hx0 + hw + 22, hy_top + 4)],
        fill=(194, 78, 38),
        outline=INK,
        width=4,
    )
    # Sky-blue window
    win_w = int(hw * 0.26)
    win_h = int(height * 0.075)
    wx = hx0 + int(hw * 0.22)
    wy = hy_top + int(height * 0.045)
    draw.rectangle([wx, wy, wx + win_w, wy + win_h], fill=(147, 212, 252), outline=INK, width=4)

    # Toa loudspeaker pole on the right
    pole_x = int(width * 0.80)
    pole_top = int(height * 0.22)
    draw.rectangle([pole_x - 8, pole_top, pole_x + 8, horizon_y + 40], fill=(156, 163, 175), outline=INK, width=3)
    # Left & right horn cones
    draw.polygon(
        [(pole_x - 8, pole_top + 28), (pole_x - 92, pole_top - 12), (pole_x - 74, pole_top + 66)],
        fill=(248, 250, 252),
        outline=INK,
        width=3,
    )
    draw.polygon(
        [(pole_x + 8, pole_top + 28), (pole_x + 92, pole_top - 12), (pole_x + 74, pole_top + 66)],
        fill=(248, 250, 252),
        outline=INK,
        width=3,
    )
    draw.rectangle([pole_x - 16, pole_top + 12, pole_x + 16, pole_top + 48], fill=(239, 68, 68), outline=INK, width=3)

    # Subtle animated sound rings from toa
    ring = int((t_sec * 38.0) % 40)
    if ring > 4:
        draw.arc([pole_x - 110 - ring, pole_top - 10 - ring // 2, pole_x - 60, pole_top + 65 + ring // 2], start=130, end=230, fill=(255, 255, 255), width=3)
        draw.arc([pole_x + 60, pole_top - 10 - ring // 2, pole_x + 110 + ring, pole_top + 65 + ring // 2], start=-50, end=50, fill=(255, 255, 255), width=3)

    # Warm brown wooden foreground ledge
    ledge_y = int(height * 0.84)
    draw.rectangle([0, ledge_y, width, height], fill=(116, 78, 44))
    draw.line([(0, ledge_y), (width, ledge_y)], fill=INK, width=4)
    draw.rectangle([0, ledge_y, width, ledge_y + 18], fill=(148, 104, 62))

    return ledge_y


def _draw_world_street(draw: ImageDraw.ImageDraw, width: int, height: int, t_sec: float) -> int:
    """Ref 4 (Pak Joko): Colorful neighborhood houses, utility poles, sidewalk, asphalt road."""
    sidewalk_y = int(height * 0.62)
    road_y = int(height * 0.77)

    drift = int(math.sin(t_sec * 0.20) * 16)
    _draw_cloud(draw, int(width * 0.16) + drift, int(height * 0.10), scale=1.15)
    _draw_cloud(draw, int(width * 0.82) - drift, int(height * 0.12), scale=1.05)

    # Utility poles & sagging power wire
    for px_r in (0.14, 0.88):
        px = int(width * px_r)
        draw.rectangle([px - 6, int(height * 0.16), px + 6, sidewalk_y], fill=(100, 116, 139))
        draw.rectangle([px - 44, int(height * 0.21), px + 44, int(height * 0.225)], fill=(100, 116, 139))
    wire_pts = []
    for i in range(21):
        u = i / 20.0
        wx = int(width * 0.04 + u * width * 0.92)
        wy = int(height * 0.22 + math.sin(u * math.pi) * 28)
        wire_pts.append((wx, wy))
    draw.line(wire_pts, fill=INK, width=3)

    # Colorful neighborhood houses
    houses = [
        (0.02, 0.24, (251, 146, 60)),
        (0.24, 0.28, (125, 211, 252)),
        (0.50, 0.24, (252, 211, 77)),
        (0.72, 0.26, (253, 186, 116)),
    ]
    for x0_r, w_r, body_col in houses:
        hx0 = int(width * x0_r)
        hw = int(width * w_r)
        hy_top = sidewalk_y - int(height * 0.22)
        draw.rectangle([hx0, hy_top, hx0 + hw, sidewalk_y], fill=body_col, outline=INK, width=3)
        draw.polygon(
            [(hx0 - 10, hy_top + 2), (hx0 + hw // 2, hy_top - int(height * 0.11)), (hx0 + hw + 10, hy_top + 2)],
            fill=(220, 68, 55),
            outline=INK,
            width=3,
        )
        ww = max(32, int(hw * 0.24))
        wh = max(32, int(height * 0.065))
        draw.rectangle([hx0 + 26, hy_top + 28, hx0 + 26 + ww, hy_top + 28 + wh], fill=(224, 242, 254), outline=INK, width=3)
        draw.line([(hx0 + 26 + ww // 2, hy_top + 28), (hx0 + 26 + ww // 2, hy_top + 28 + wh)], fill=INK, width=2)

    # Sidewalk & asphalt road
    draw.rectangle([0, sidewalk_y, width, road_y], fill=(226, 222, 210))
    draw.line([(0, sidewalk_y), (width, sidewalk_y)], fill=INK, width=3)
    draw.rectangle([0, road_y, width, height], fill=(75, 85, 99))
    draw.line([(0, road_y), (width, road_y)], fill=INK, width=4)

    # Dashed white road stripes
    dash_y = road_y + int((height - road_y) * 0.56)
    dash_w = max(56, int(width * 0.08))
    gap_w = max(46, int(width * 0.07))
    x = 24
    while x < width:
        draw.rounded_rectangle([x, dash_y, x + dash_w, dash_y + 12], radius=6, fill=(248, 250, 252))
        x += dash_w + gap_w

    return road_y - 6


def _draw_world_bridge(draw: ImageDraw.ImageDraw, width: int, height: int, t_sec: float) -> int:
    """Ref 5 (Kok Bisa Suramadu): Twin tan pylons, red cable fans, orange sun, cargo ship, sea, shore."""
    water_y = int(height * 0.54)
    shore_y = int(height * 0.83)
    deck_y = int(height * 0.52)

    # Soft clouds
    drift = int(math.sin(t_sec * 0.2) * 14)
    _draw_cloud(draw, int(width * 0.14) + drift, int(height * 0.16), scale=1.2, fill=(254, 243, 199))
    _draw_cloud(draw, int(width * 0.86) - drift, int(height * 0.16), scale=1.2, fill=(254, 243, 199))

    # Big warm orange sun behind left pylon
    sun_r = int(min(width, height) * 0.11)
    sx, sy = int(width * 0.28), int(height * 0.34)
    draw.ellipse([sx - sun_r, sy - sun_r, sx + sun_r, sy + sun_r], fill=(249, 115, 22))

    # Blue sea water
    draw.rectangle([0, water_y, width, shore_y], fill=(24, 154, 180))
    for i in range(4):
        wy = water_y + 24 + i * int((shore_y - water_y) * 0.22)
        wx0 = int(math.sin(t_sec * 1.4 + i) * 28) + 80
        draw.line([(wx0, wy), (wx0 + int(width * 0.22), wy)], fill=(103, 232, 249), width=3)

    # Cargo ship gliding under the bridge
    ship_w = int(width * 0.28 if width > height else width * 0.44)
    ship_x = int(width * 0.36) + int(math.sin(t_sec * 0.45) * 16)
    ship_y = deck_y + 78
    draw.rectangle([ship_x, ship_y, ship_x + ship_w, ship_y + 36], fill=(153, 27, 27), outline=INK, width=2)
    # Bridge cabin + colorful containers
    cw = ship_w // 4
    draw.rectangle([ship_x + 8, ship_y - 54, ship_x + cw, ship_y], fill=(254, 243, 199), outline=INK, width=2)
    for idx, col in enumerate(((59, 130, 246), (250, 204, 21), (34, 197, 94))):
        cx0 = ship_x + cw + 12 + idx * (cw - 6)
        draw.rectangle([cx0, ship_y - 28, cx0 + cw - 12, ship_y], fill=col, outline=INK, width=2)

    # Twin tan suspension pylons
    t1_x = int(width * 0.24)
    t2_x = int(width * 0.76)
    tower_top = int(height * 0.26)
    leg_w = max(14, int(width * 0.016))
    gap = max(24, int(width * 0.024))
    for tx in (t1_x, t2_x):
        # Piers
        draw.rectangle([tx - gap - leg_w, deck_y + 14, tx + gap + leg_w, water_y + 120], fill=(196, 168, 128), outline=INK, width=2)
        # Twin upper towers
        draw.rectangle([tx - gap, tower_top, tx - gap + leg_w, deck_y + 14], fill=(228, 212, 185), outline=INK, width=2)
        draw.rectangle([tx + gap - leg_w, tower_top, tx + gap, deck_y + 14], fill=(228, 212, 185), outline=INK, width=2)
        # Cross beams
        for frac in (0.28, 0.56, 0.80):
            cy = int(tower_top + (deck_y - tower_top) * frac)
            draw.rectangle([tx - gap, cy, tx + gap, cy + 12], fill=(214, 195, 165), outline=INK, width=2)

        # Vibrant red cable fans
        for step in range(1, 6):
            off = step * int(width * 0.042)
            cy_a = tower_top + (step - 1) * 14
            draw.line([(tx, cy_a), (max(0, tx - off), deck_y)], fill=(239, 68, 68), width=5)
            draw.line([(tx, cy_a), (min(width, tx + off), deck_y)], fill=(239, 68, 68), width=5)

    # Roadway deck
    draw.rectangle([0, deck_y, width, deck_y + 18], fill=(180, 150, 110), outline=INK, width=3)
    draw.line([(0, deck_y + 9), (width, deck_y + 9)], fill=(51, 65, 85), width=6)

    # Moving car & motorcyclist on bridge
    car_x = int((t_sec * 85.0) % (width + 120)) - 60
    draw.rounded_rectangle([car_x, deck_y - 18, car_x + 56, deck_y], radius=6, fill=(220, 38, 38), outline=INK, width=2)
    draw.rectangle([car_x + 12, deck_y - 30, car_x + 42, deck_y - 16], fill=(248, 250, 252), outline=INK, width=2)
    draw.ellipse([car_x + 8, deck_y - 8, car_x + 22, deck_y + 6], fill=INK_DEEP)
    draw.ellipse([car_x + 34, deck_y - 8, car_x + 48, deck_y + 6], fill=INK_DEEP)

    # Warm sandy foreground shore
    draw.rectangle([0, shore_y, width, height], fill=(242, 210, 146))
    draw.line([(0, shore_y), (width, shore_y)], fill=INK, width=3)

    return shore_y - 12


def _draw_world_fireworks_3d(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    width: int,
    height: int,
    t_sec: float,
) -> int:
    """Ref 3 (Kok Bisa 3D): Night sky, twinkling stars, colorful firework bursts, curved stage floor."""
    floor_y = int(height * 0.80)

    # Stars
    for i in range(28):
        sx = int(((math.sin(i * 12.7) * 0.5) + 0.5) * width)
        sy = int(((math.cos(i * 9.3) * 0.5) + 0.5) * (floor_y - 80))
        sr = 2 + (1 if (i + int(t_sec * 2)) % 5 == 0 else 0)
        draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(241, 245, 249))

    # Animated colorful firework bursts in the sky
    bursts = [
        (0.22, 0.28, (239, 68, 68), 0.0),
        (0.76, 0.24, (250, 204, 21), 1.4),
        (0.56, 0.34, (56, 189, 248), 2.7),
    ]
    for bx_r, by_r, col, phase in bursts:
        bx, by = int(width * bx_r), int(height * by_r)
        prog = ((t_sec * 0.55) + phase) % 1.0
        radius = int(prog * min(width, height) * 0.14)
        for k in range(12):
            ang = (k / 12.0) * math.tau
            x0 = bx + int(math.cos(ang) * max(4, radius - 26))
            y0 = by + int(math.sin(ang) * max(4, radius - 26))
            x1 = bx + int(math.cos(ang) * radius)
            y1 = by + int(math.sin(ang) * radius)
            draw.line([(x0, y0), (x1, y1)], fill=col, width=4)
            draw.ellipse([x1 - 4, y1 - 4, x1 + 4, y1 + 4], fill=(255, 255, 255))

    # Clean 3D stage floor
    draw.rectangle([0, floor_y, width, height], fill=(15, 23, 42))
    draw.line([(0, floor_y), (width, floor_y)], fill=(56, 189, 248), width=3)

    # Smiling 3D Atom & Metal Spheres (Ref 3: Atom, Na yellow, Cu blue, Sr red)
    is_vert = height > width
    sphere_specs = [
        (0.60 if not is_vert else 0.22, 0.52, (148, 163, 184), "Atom"),
        (0.71 if not is_vert else 0.44, 0.45, (250, 204, 21), "Na"),
        (0.82 if not is_vert else 0.66, 0.54, (56, 189, 248), "Cu"),
        (0.91 if not is_vert else 0.84, 0.46, (239, 68, 68), "Sr"),
    ]
    sr = 42 if not is_vert else 36
    for idx, (sx_r, sy_r, col, lbl) in enumerate(sphere_specs):
        sx = int(width * sx_r)
        sy = int(height * sy_r + math.sin(t_sec * 2.2 + idx * 1.1) * 14)
        _draw_smiling_atom_sphere(img, draw, sx, sy, sr, col, label=lbl)

    return floor_y + 12


# ---------------------------------------------------------------------------
# Reference-Accurate Character Renderers
# ---------------------------------------------------------------------------

def _draw_stickman_spiky(
    draw: ImageDraw.ImageDraw,
    cx: int,
    base_y: int,
    scale: float,
    t_sec: float,
    mouth_open: float,
) -> None:
    """Ref 1 (Kok Bisa Klip): Round white head, spiky hair, white shirt + blue tie, stick arms."""
    bob = math.sin(t_sec * 1.8) * 3.0 * scale
    ow = max(3, int(4 * scale))

    # Shadow
    draw.ellipse([cx - int(58 * scale), base_y - 8, cx + int(58 * scale), base_y + 12], fill=(80, 95, 70))

    # Dark straight legs
    hip_y = base_y - int(116 * scale) + bob
    leg_w = max(8, int(18 * scale))
    for lx in (cx - int(20 * scale), cx + int(20 * scale)):
        draw.rectangle([lx - leg_w // 2, hip_y, lx + leg_w // 2, base_y - 12], fill=INK)
        draw.ellipse([lx - int(22 * scale), base_y - 20, lx + int(22 * scale), base_y + 4], fill=INK)

    # White shirt torso
    tw, th = int(86 * scale), int(94 * scale)
    ty0 = hip_y - th + 8
    draw.rounded_rectangle([cx - tw // 2, ty0, cx + tw // 2, ty0 + th], radius=int(20 * scale), fill=(255, 255, 255), outline=INK, width=ow)
    # Blue tie
    draw.polygon(
        [
            (cx - int(8 * scale), ty0 + 4),
            (cx + int(8 * scale), ty0 + 4),
            (cx + int(14 * scale), ty0 + int(58 * scale)),
            (cx, ty0 + int(76 * scale)),
            (cx - int(14 * scale), ty0 + int(58 * scale)),
        ],
        fill=(37, 99, 235),
        outline=INK,
        width=max(2, ow - 1),
    )

    # Stick arms ending in round white hands
    hand_r = int(16 * scale)
    l_sh = (cx - tw // 2 + 2, ty0 + int(22 * scale))
    l_ha = (l_sh[0] - int(36 * scale), l_sh[1] + int(88 * scale) + math.sin(t_sec * 1.6) * 6 * scale)
    draw.line([l_sh, l_ha], fill=INK, width=max(3, int(6 * scale)))
    draw.ellipse([l_ha[0] - hand_r, l_ha[1] - hand_r, l_ha[0] + hand_r, l_ha[1] + hand_r], fill=(255, 255, 255), outline=INK, width=ow)

    r_sh = (cx + tw // 2 - 2, ty0 + int(22 * scale))
    r_ha = (r_sh[0] + int(36 * scale), r_sh[1] + int(88 * scale) - math.sin(t_sec * 1.6) * 6 * scale)
    draw.line([r_sh, r_ha], fill=INK, width=max(3, int(6 * scale)))
    draw.ellipse([r_ha[0] - hand_r, r_ha[1] - hand_r, r_ha[0] + hand_r, r_ha[1] + hand_r], fill=(255, 255, 255), outline=INK, width=ow)

    # Big round white head
    hr = int(78 * scale)
    hcy = int(ty0 - hr + 6)
    draw.ellipse([cx - hr, hcy - hr, cx + hr, hcy + hr], fill=(255, 255, 255), outline=INK, width=ow)

    # Spiky black hair crown
    spikes = [
        (cx - int(74 * scale), hcy - int(22 * scale)),
        (cx - int(84 * scale), hcy - int(66 * scale)),
        (cx - int(48 * scale), hcy - int(58 * scale)),
        (cx - int(38 * scale), hcy - int(102 * scale)),
        (cx - int(10 * scale), hcy - int(72 * scale)),
        (cx + int(8 * scale), hcy - int(108 * scale)),
        (cx + int(26 * scale), hcy - int(72 * scale)),
        (cx + int(56 * scale), hcy - int(96 * scale)),
        (cx + int(56 * scale), hcy - int(54 * scale)),
        (cx + int(86 * scale), hcy - int(56 * scale)),
        (cx + int(68 * scale), hcy - int(18 * scale)),
        (cx + int(26 * scale), hcy - int(38 * scale)),
        (cx, hcy - int(22 * scale)),
        (cx - int(28 * scale), hcy - int(40 * scale)),
    ]
    draw.polygon(spikes, fill=INK, outline=INK)

    # Sweat drop
    sx, sy = cx + int(44 * scale), hcy - int(28 * scale)
    draw.polygon([(sx, sy - 16), (sx - 10, sy + 6), (sx + 10, sy + 6)], fill=(125, 211, 252), outline=INK, width=2)
    draw.ellipse([sx - 10, sy - 2, sx + 10, sy + 14], fill=(125, 211, 252), outline=INK, width=2)

    # Expressive eyes
    ey = hcy + int(4 * scale)
    dx = int(28 * scale)
    er = max(5, int(10 * scale))
    draw.ellipse([cx - dx - er, ey - er, cx - dx + er, ey + er], fill=INK)
    draw.ellipse([cx + dx - er, ey - er, cx + dx + er, ey + er], fill=INK)
    draw.ellipse([cx - dx - er // 2, ey - er // 2, cx - dx, ey], fill=(255, 255, 255))
    draw.ellipse([cx + dx - er // 2, ey - er // 2, cx + dx, ey], fill=(255, 255, 255))

    # Mouth (animated lip sync or expressive wavy line)
    my = hcy + int(36 * scale)
    if mouth_open > 0.16:
        mh = int(8 + mouth_open * 18)
        draw.ellipse([cx - int(16 * scale), my - mh // 2, cx + int(16 * scale), my + mh // 2], fill=(225, 29, 72), outline=INK, width=3)
    else:
        pts = [(cx - 20, my), (cx - 10, my - 5), (cx, my + 4), (cx + 10, my - 5), (cx + 20, my)]
        draw.line(pts, fill=INK, width=4)


def _draw_flat_cartoon_person(
    draw: ImageDraw.ImageDraw,
    cx: int,
    base_y: int,
    scale: float,
    t_sec: float,
    mouth_open: float,
    shirt_color: Tuple[int, int, int],
    skin_color: Tuple[int, int, int] = (244, 206, 178),
    has_peci: bool = False,
    has_mustache: bool = False,
    has_long_hair: bool = False,
    hair_star: bool = False,
    dotted_shirt: bool = False,
    red_pattern: bool = False,
    full_body: bool = True,
) -> None:
    """Ref 2 (Kata Kia) & Ref 5 (Suramadu): Clean 2D flat-vector Indonesian cartoon character."""
    bob = math.sin(t_sec * 1.6) * 2.5 * scale
    ow = max(3, int(3.5 * scale))

    if full_body:
        draw.ellipse([cx - int(48 * scale), base_y - 8, cx + int(48 * scale), base_y + 10], fill=(90, 95, 100))
        hip_y = base_y - int(84 * scale) + bob
        leg_w = max(8, int(18 * scale))
        for lx in (cx - int(16 * scale), cx + int(16 * scale)):
            draw.rectangle([lx - leg_w // 2, hip_y, lx + leg_w // 2, base_y - 8], fill=(51, 65, 85), outline=INK, width=2)
            draw.ellipse([lx - int(18 * scale), base_y - 14, lx + int(18 * scale), base_y + 4], fill=(71, 85, 105), outline=INK, width=2)
    else:
        hip_y = base_y + bob

    # Torso
    tw, th = int(96 * scale), int(104 * scale)
    ty0 = hip_y - th + 8
    draw.rounded_rectangle([cx - tw // 2, ty0, cx + tw // 2, ty0 + th], radius=int(24 * scale), fill=shirt_color, outline=INK, width=ow)
    if dotted_shirt:
        for dx, dy in [(-24, 28), (0, 24), (24, 30), (-14, 54), (16, 56), (0, 78)]:
            px, py = cx + int(dx * scale), ty0 + int(dy * scale)
            draw.ellipse([px - 4, py - 4, px + 4, py + 4], fill=(250, 204, 21))
    if red_pattern:
        for dx, dy in [(-22, 32), (20, 32), (0, 56), (-22, 76), (20, 76)]:
            px, py = cx + int(dx * scale), ty0 + int(dy * scale)
            draw.rectangle([px - 5, py - 5, px + 5, py + 5], outline=(254, 240, 138), width=2)

    # Arms (left relaxed, right gently gesturing)
    l_sh = (cx - tw // 2 + 4, ty0 + int(22 * scale))
    l_ha = (l_sh[0] - int(22 * scale), l_sh[1] + int(62 * scale))
    _draw_capsule_limb(draw, l_sh, l_ha, int(20 * scale), shirt_color, INK, 2)
    r_sh = (cx + tw // 2 - 4, ty0 + int(22 * scale))
    r_ha = (r_sh[0] + int(28 * scale), r_sh[1] + int(22 * scale) + math.sin(t_sec * 2.1) * 10 * scale)
    _draw_capsule_limb(draw, r_sh, r_ha, int(20 * scale), shirt_color, INK, 2)
    draw.ellipse([r_ha[0] - int(11 * scale), r_ha[1] - int(11 * scale), r_ha[0] + int(11 * scale), r_ha[1] + int(11 * scale)], fill=skin_color, outline=INK, width=2)

    # Long hair behind head (Kia)
    hr = int(58 * scale)
    hcy = int(ty0 - hr + 2)
    if has_long_hair:
        draw.polygon(
            [
                (cx - hr - 8, hcy - 10),
                (cx - hr - 18, ty0 + 28),
                (cx + hr + 18, ty0 + 28),
                (cx + hr + 8, hcy - 10),
            ],
            fill=(82, 52, 34),
            outline=INK,
            width=ow,
        )

    # Neck & head
    draw.rectangle([cx - int(12 * scale), ty0 - 12, cx + int(12 * scale), ty0 + 10], fill=_shade(skin_color, 0.92), outline=INK, width=2)
    draw.ellipse([cx - hr, hcy - hr, cx + hr, hcy + hr], fill=skin_color, outline=INK, width=ow)

    # Hair / Peci
    if has_peci:
        draw.rounded_rectangle([cx - int(52 * scale), hcy - hr - int(28 * scale), cx + int(52 * scale), hcy - int(26 * scale)], radius=8, fill=INK_DEEP, outline=INK, width=2)
    elif has_long_hair:
        draw.pieslice([cx - hr - 2, hcy - hr - 2, cx + hr + 2, hcy + 14], start=180, end=360, fill=(82, 52, 34), outline=INK, width=ow)
        if hair_star:
            sx, sy = cx + int(32 * scale), hcy - int(32 * scale)
            draw.ellipse([sx - 9, sy - 9, sx + 9, sy + 9], fill=(250, 204, 21), outline=INK, width=2)
    else:
        draw.pieslice([cx - hr, hcy - hr - 2, cx + hr, hcy + 4], start=180, end=360, fill=INK, outline=INK, width=2)

    # Eyes
    ey = hcy + int(4 * scale)
    dx = int(20 * scale)
    er = max(4, int(9 * scale))
    draw.ellipse([cx - dx - er, ey - er, cx - dx + er, ey + er], fill=INK_DEEP)
    draw.ellipse([cx + dx - er, ey - er, cx + dx + er, ey + er], fill=INK_DEEP)
    draw.ellipse([cx - dx - er // 2, ey - er // 2, cx - dx, ey], fill=(255, 255, 255))
    draw.ellipse([cx + dx - er // 2, ey - er // 2, cx + dx, ey], fill=(255, 255, 255))

    # Mustache (Pak RT)
    if has_mustache:
        my_m = hcy + int(19 * scale)
        draw.arc([cx - int(26 * scale), my_m - 8, cx, my_m + 10], start=180, end=360, fill=INK_DEEP, width=max(3, int(6 * scale)))
        draw.arc([cx, my_m - 8, cx + int(26 * scale), my_m + 10], start=180, end=360, fill=INK_DEEP, width=max(3, int(6 * scale)))

    # Mouth
    my = hcy + int(30 * scale)
    mh = int(4 + mouth_open * 16)
    mw = int(20 * scale)
    if mouth_open > 0.12:
        draw.ellipse([cx - mw // 2, my - mh // 2, cx + mw // 2, my + mh // 2], fill=(225, 29, 72), outline=INK, width=2)
    else:
        draw.arc([cx - mw // 2, my - 8, cx + mw // 2, my + 8], start=15, end=165, fill=INK, width=3)


def _draw_stickman_vendor(
    draw: ImageDraw.ImageDraw,
    cx: int,
    base_y: int,
    scale: float,
    t_sec: float,
    mouth_open: float,
) -> None:
    """Ref 4 (Pak Joko): Happy stickman with black peci, curved mustache, blue torso, frying wok."""
    bob = math.sin(t_sec * 1.8) * 2.0 * scale
    ow = max(3, int(4 * scale))

    hip_y = base_y - int(84 * scale) + bob
    for lx in (cx - int(20 * scale), cx + int(20 * scale)):
        draw.line([(lx, hip_y), (lx, base_y - 6)], fill=INK, width=max(4, int(7 * scale)))
        draw.ellipse([lx - int(16 * scale), base_y - 12, lx + int(16 * scale), base_y + 4], fill=INK)

    tw, th = int(96 * scale), int(98 * scale)
    ty0 = hip_y - th + 6
    draw.rounded_rectangle([cx - tw // 2, ty0, cx + tw // 2, ty0 + th], radius=int(26 * scale), fill=(29, 78, 216), outline=INK, width=ow)

    # Wok & gorengan in front-right
    wok_x = cx + int(116 * scale)
    wok_y = hip_y - int(10 * scale)
    draw.line([(wok_x - 36, wok_y + 24), (wok_x - 42, base_y)], fill=INK, width=4)
    draw.line([(wok_x + 36, wok_y + 24), (wok_x + 42, base_y)], fill=INK, width=4)
    draw.ellipse([wok_x - int(68 * scale), wok_y - int(26 * scale), wok_x + int(68 * scale), wok_y + int(28 * scale)], fill=INK, outline=INK, width=3)
    draw.ellipse([wok_x - int(58 * scale), wok_y - int(20 * scale), wok_x + int(58 * scale), wok_y + int(20 * scale)], fill=(250, 204, 21))
    for fx, fy in [(-28, -4), (-4, 4), (24, -4), (6, -12), (-22, 8)]:
        draw.ellipse([wok_x + fx - 12, wok_y + fy - 8, wok_x + fx + 12, wok_y + fy + 8], fill=(217, 119, 6), outline=INK, width=2)
    # Rising steam wisps
    for s_i in range(2):
        sx = wok_x - 16 + s_i * 34
        sy = wok_y - 34 - int((t_sec * 18 + s_i * 12) % 24)
        draw.line([(sx, sy + 20), (sx + 6, sy + 8), (sx - 4, sy - 6)], fill=(255, 255, 255), width=3)

    # Stick arms holding spatula
    r_sh = (cx + tw // 2 - 4, ty0 + int(28 * scale))
    r_ha = (wok_x - 10, wok_y - int(36 * scale) + int(math.sin(t_sec * 3.0) * 6))
    draw.line([r_sh, r_ha], fill=INK, width=max(4, int(6 * scale)))
    draw.line([r_ha, (wok_x, wok_y)], fill=(148, 163, 184), width=5)
    draw.ellipse([r_ha[0] - 10, r_ha[1] - 10, r_ha[0] + 10, r_ha[1] + 10], fill=(255, 255, 255), outline=INK, width=3)

    l_sh = (cx - tw // 2 + 4, ty0 + int(28 * scale))
    l_ha = (l_sh[0] - int(30 * scale), l_sh[1] + int(68 * scale))
    draw.line([l_sh, l_ha], fill=INK, width=max(4, int(6 * scale)))
    draw.ellipse([l_ha[0] - 10, l_ha[1] - 10, l_ha[0] + 10, l_ha[1] + 10], fill=(255, 255, 255), outline=INK, width=3)

    # Round white head + black peci + mustache
    hr = int(58 * scale)
    hcy = int(ty0 - hr + 2)
    draw.ellipse([cx - hr, hcy - hr, cx + hr, hcy + hr], fill=(255, 255, 255), outline=INK, width=ow)
    draw.rounded_rectangle([cx - int(48 * scale), hcy - hr - int(22 * scale), cx + int(48 * scale), hcy - int(26 * scale)], radius=6, fill=INK_DEEP)

    # Happy curved eyes
    ey = hcy - int(2 * scale)
    dx = int(20 * scale)
    draw.arc([cx - dx - 14, ey - 10, cx - dx + 14, ey + 10], start=180, end=360, fill=INK, width=4)
    draw.arc([cx + dx - 14, ey - 10, cx + dx + 14, ey + 10], start=180, end=360, fill=INK, width=4)

    # Curved mustache
    draw.arc([cx - 22, hcy + 10, cx, hcy + 24], start=180, end=360, fill=INK_DEEP, width=4)
    draw.arc([cx, hcy + 10, cx + 22, hcy + 24], start=180, end=360, fill=INK_DEEP, width=4)

    # Smile
    my = hcy + int(30 * scale)
    if mouth_open > 0.14:
        mh = int(6 + mouth_open * 14)
        draw.ellipse([cx - 14, my - mh // 2, cx + 14, my + mh // 2], fill=(225, 29, 72), outline=INK, width=2)
    else:
        draw.arc([cx - 18, my - 8, cx + 18, my + 8], start=15, end=165, fill=INK, width=4)


def _draw_host_3d(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    cx: int,
    base_y: int,
    scale: float,
    t_sec: float,
    mouth_open: float,
) -> None:
    """Ref 3 (Kok Bisa 3D): Expressive 3D host with oval blue button torso, thin limbs, shaded head."""
    bob = math.sin(t_sec * 1.5) * 3.0 * scale
    skin = (244, 210, 179)
    blue = (37, 99, 235)

    draw.ellipse([cx - int(58 * scale), base_y - 10, cx + int(58 * scale), base_y + 12], fill=(8, 12, 24))
    hip_y = base_y - int(112 * scale) + bob
    for lx in (cx - int(22 * scale), cx + int(22 * scale)):
        _draw_capsule_limb(draw, (lx, hip_y), (lx, base_y - 12), int(22 * scale), (51, 65, 85))
        draw.ellipse([lx - int(22 * scale), base_y - 20, lx + int(22 * scale), base_y + 4], fill=(15, 23, 42))

    # Oval blue torso with two buttons (Ref 3)
    tw, th = int(108 * scale), int(146 * scale)
    ty0 = hip_y - th + 16
    draw.ellipse([cx - tw // 2, ty0, cx + tw // 2, ty0 + th], fill=blue)
    draw.ellipse([cx - tw // 2 + 8, ty0 + 8, cx + tw // 2 - 22, ty0 + th - 18], fill=_shade(blue, 1.18))
    for by_off in (48, 86):
        draw.ellipse([cx - 7, ty0 + int(by_off * scale) - 7, cx + 7, ty0 + int(by_off * scale) + 7], fill=(248, 250, 252), outline=INK_DEEP, width=2)

    # Arms
    l_sh = (cx - tw // 2 + 8, ty0 + int(34 * scale))
    l_ha = (l_sh[0] - int(26 * scale), l_sh[1] + int(82 * scale))
    _draw_capsule_limb(draw, l_sh, l_ha, int(18 * scale), _shade(blue, 0.90))
    _draw_shaded_sphere(img, int(l_ha[0]), int(l_ha[1]), int(14 * scale), skin)

    r_sh = (cx + tw // 2 - 8, ty0 + int(34 * scale))
    r_ha = (r_sh[0] + int(42 * scale), r_sh[1] + int(18 * scale) + math.sin(t_sec * 2.0) * 10 * scale)
    _draw_capsule_limb(draw, r_sh, r_ha, int(18 * scale), blue)
    _draw_shaded_sphere(img, int(r_ha[0]), int(r_ha[1]), int(14 * scale), skin)

    # Round 3D head & neat short black hair
    head_r = int(66 * scale)
    head_cy = int(ty0 - head_r + 10)
    _draw_shaded_sphere(img, cx, head_cy, head_r, skin)
    draw.pieslice([cx - head_r - 2, head_cy - head_r - 4, cx + head_r + 2, head_cy + int(head_r * 0.25)], start=180, end=360, fill=INK_DEEP)

    ey = head_cy + int(4 * scale)
    dx = int(22 * scale)
    draw.ellipse([cx - dx - 9, ey - 9, cx - dx + 9, ey + 9], fill=INK_DEEP)
    draw.ellipse([cx + dx - 9, ey - 9, cx + dx + 9, ey + 9], fill=INK_DEEP)
    draw.ellipse([cx - dx - 4, ey - 5, cx - dx, ey - 1], fill=(255, 255, 255))
    draw.ellipse([cx + dx - 4, ey - 5, cx + dx, ey - 1], fill=(255, 255, 255))

    my = head_cy + int(28 * scale)
    mh = int(4 + mouth_open * 16)
    draw.rounded_rectangle([cx - 16, my - mh // 2, cx + 16, my + mh // 2], radius=8, fill=(244, 63, 94))


# ---------------------------------------------------------------------------
# Floating Headlines, Pills & Speech Bubble (NO Bottom Narration Subtitles)
# ---------------------------------------------------------------------------

def _draw_top_headline(
    draw: ImageDraw.ImageDraw,
    width: int,
    title: str,
    is_vertical: bool,
    dark_bg: bool = False,
) -> int:
    """Ref 5 style: Bold yellow uppercase headline with crisp dark stroke, floating directly on sky."""
    clean = _clean_display_title(title)
    if not clean:
        return 48
    f_head = _load_font(44 if is_vertical else 52, bold=True)
    max_w = int(width * 0.86)
    lines = _wrap_text(draw, clean.upper(), f_head, max_w)[:2]
    y = 44 if not is_vertical else 68
    fill_col = (250, 204, 21) if not dark_bg else (254, 240, 138)
    for line in lines:
        bb = draw.textbbox((0, 0), line, font=f_head)
        lw = bb[2] - bb[0]
        _draw_outlined_text(draw, ((width - lw) // 2, y), line, f_head, fill_col, INK_DEEP, stroke_width=6)
        y += int((bb[3] - bb[1]) + 14)
    return y + 12


def _draw_floating_pills(
    draw: ImageDraw.ImageDraw,
    width: int,
    start_y: int,
    labels: List[str],
    is_vertical: bool,
    headline: str = "",
) -> None:
    """Ref 1 style: Clean rounded white pill labels with dark outline, arranged cleanly."""
    if not labels:
        return
    clean_head = headline.lower()
    filtered = [lbl for lbl in labels if lbl.strip().lower() not in clean_head][:2]
    if not filtered:
        return
    f_pill = _load_font(24 if is_vertical else 25, bold=True)
    measured = []
    for lbl in filtered:
        bb = draw.textbbox((0, 0), lbl, font=f_pill)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        measured.append((lbl, bb, tw + 40, th + 18))

    if not is_vertical and len(measured) == 2:
        # Side-by-side horizontally on widescreen so pills never overlap character hair
        gap = 18
        total_w = measured[0][2] + gap + measured[1][2]
        x = (width - total_w) // 2
        for lbl, bb, pw, ph in measured:
            draw.rounded_rectangle([x, start_y, x + pw, start_y + ph], radius=ph // 2, fill=(255, 255, 255), outline=INK_DEEP, width=3)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            draw.text((x + (pw - tw) // 2 - bb[0], start_y + (ph - th) // 2 - bb[1]), lbl, font=f_pill, fill=INK_DEEP)
            x += pw + gap
        return

    y = start_y
    for lbl, bb, pw, ph in measured:
        px = (width - pw) // 2
        draw.rounded_rectangle([px, y, px + pw, y + ph], radius=ph // 2, fill=(255, 255, 255), outline=INK_DEEP, width=3)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        draw.text((px + (pw - tw) // 2 - bb[0], y + (ph - th) // 2 - bb[1]), lbl, font=f_pill, fill=INK_DEEP)
        y += ph + 10


def _draw_speech_bubble(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    text: str,
) -> None:
    """Ref 2 style: Floating white speech bubble with pointer tail ('PENGUMUMAN!')."""
    if not text:
        return
    f_bub = _load_font(26, bold=True)
    bb = draw.textbbox((0, 0), text, font=f_bub)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    bw = tw + 46
    bh = th + 28
    x0, y0 = cx - bw // 2, cy - bh // 2
    draw.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=bh // 2, fill=(255, 255, 255), outline=INK_DEEP, width=3)
    draw.polygon([(cx + 12, y0 + bh - 3), (cx + 28, y0 + bh + 18), (cx + 32, y0 + bh - 3)], fill=(255, 255, 255))
    draw.line([(cx + 12, y0 + bh - 1), (cx + 28, y0 + bh + 18), (cx + 32, y0 + bh - 1)], fill=INK_DEEP, width=3)
    draw.text((x0 + (bw - tw) // 2 - bb[0], y0 + (bh - th) // 2 - bb[1]), text, font=f_bub, fill=INK_DEEP)


# ---------------------------------------------------------------------------
# Unified Scene Renderers (2D Flat Vector & Stylized 3D)
# ---------------------------------------------------------------------------

class FlatVector2DRenderer:
    """Full-screen 2D flat-vector & stickman motion graphics renderer matching Refs 1, 2, 4, 5."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.is_vertical = height > width
        self._sky_blue = _make_vertical_gradient(width, height, (135, 198, 240), (224, 242, 254))
        self._sky_peach = _make_vertical_gradient(width, height, (245, 152, 82), (255, 214, 153))

    def render(
        self,
        title: str,
        labels: List[str],
        callout: str,
        world: str,
        t_sec: float,
        progress: float,
        mouth_open: float,
        prop_info: Optional[Dict[str, object]] = None,
    ) -> Image.Image:
        if "bumper" in str(title).lower() or "fizzletheory" in str(title).lower() or "fizzle theory" in str(title).lower():
            img = self._sky_blue.copy()
            _render_channel_bumper(img, self.width, self.height, progress, channel_name="Fizzle Theory", tagline="Curiosity, with a twist!")
            return img

        img = self._sky_peach.copy() if world == "park" else self._sky_blue.copy()
        draw = ImageDraw.Draw(img)

        # Draw full-screen world backdrop
        if world == "park":
            floor_y = _draw_world_park(draw, self.width, self.height, t_sec)
        elif world == "street":
            floor_y = _draw_world_street(draw, self.width, self.height, t_sec)
        elif world == "bridge":
            floor_y = _draw_world_bridge(draw, self.width, self.height, t_sec)
        else:
            floor_y = _draw_world_village(draw, self.width, self.height, t_sec)

        # Composite contextual AI prop cleanly on the open stage (never boxed!)
        if prop_info is not None:
            if world == "park":
                pbox = (int(self.width * 0.62), int(self.height * 0.34), int(self.width * 0.92), floor_y - 30)
            elif world == "street":
                pbox = (int(self.width * 0.56), int(self.height * 0.28), int(self.width * 0.92), floor_y - 24)
            elif world == "bridge":
                pbox = (int(self.width * 0.58), int(self.height * 0.24), int(self.width * 0.90), int(self.height * 0.54))
            else:
                pbox = (int(self.width * 0.50), int(self.height * 0.30), int(self.width * 0.84), floor_y - 36)
            role = str(prop_info.get("role", "stage_prop"))
            composite_prop_layer(img, prop_info, pbox, role, opacity=0.96)

        # Draw reference-accurate characters for each world
        sc = 1.0 if not self.is_vertical else 0.92
        if world == "park":
            _draw_stickman_spiky(draw, int(self.width * 0.44 if prop_info else self.width * 0.50), floor_y, sc * 1.15, t_sec, mouth_open)
        elif world == "street":
            _draw_stickman_vendor(draw, int(self.width * 0.28), floor_y, sc * 1.05, t_sec, mouth_open)
            # Red chalkboard sign matching Ref 4 ("BARU DIANGKAT")
            if labels:
                sx0 = int(self.width * 0.56)
                sy0 = int(self.height * 0.30)
                if not prop_info:
                    draw.rectangle([sx0 + 142, sy0 + 112, sx0 + 158, floor_y + 4], fill=(120, 78, 42), outline=INK, width=2)
                    draw.rounded_rectangle([sx0, sy0, sx0 + 300, sy0 + 112], radius=14, fill=(30, 58, 72), outline=(146, 102, 62), width=6)
                    from visual.infographic_engine import draw_left_wrapped
                    draw_left_wrapped(draw, sx0 + 20, sy0 + 16, labels[0].upper(), 260, fill=(248, 250, 252), max_lines=2, start_size=22, min_size=14, bold=True, line_gap=2)
                    if len(labels) > 1:
                        draw_left_wrapped(draw, sx0 + 20, sy0 + 60, labels[1], 260, fill=(250, 204, 21), max_lines=2, start_size=20, min_size=13, bold=True, line_gap=2)
        elif world == "bridge":
            _draw_flat_cartoon_person(
                draw,
                int(self.width * 0.20),
                floor_y,
                sc * 1.02,
                t_sec,
                mouth_open,
                shirt_color=(194, 174, 134),
                has_peci=True,
                full_body=True,
            )
            _draw_flat_cartoon_person(
                draw,
                int(self.width * 0.80),
                floor_y,
                sc * 0.90,
                t_sec,
                mouth_open * 0.4,
                shirt_color=(220, 38, 38),
                red_pattern=True,
                full_body=True,
            )
        else:
            # Village (Kata Kia style): Kia left + Pak RT right
            _draw_flat_cartoon_person(
                draw,
                int(self.width * 0.24),
                floor_y,
                sc * 1.08,
                t_sec,
                mouth_open * 0.4,
                shirt_color=(249, 168, 212),
                has_long_hair=True,
                hair_star=True,
                full_body=False,
            )
            _draw_flat_cartoon_person(
                draw,
                int(self.width * 0.62 if not self.is_vertical else self.width * 0.68),
                floor_y,
                sc * 1.08,
                t_sec,
                mouth_open,
                shirt_color=(52, 134, 96),
                skin_color=(198, 148, 114),
                has_peci=True,
                has_mustache=True,
                dotted_shirt=True,
                full_body=False,
            )
            if callout:
                _draw_speech_bubble(draw, int(self.width * 0.62), int(self.height * 0.34), callout)

        # Clean floating top headline & optional white pills (NO narration subtitles!)
        next_y = _draw_top_headline(draw, self.width, title, self.is_vertical, dark_bg=False)
        if world != "street":
            _draw_floating_pills(draw, self.width, next_y, labels, self.is_vertical, headline=title)

        return img


class Stylized3DRenderer:
    """Expressive 3D explainer renderer matching Ref 3 (Kok Bisa Kembang Api 3D)."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.is_vertical = height > width
        self._bg = _make_vertical_gradient(width, height, (12, 18, 38), (30, 41, 82))

    def render(
        self,
        title: str,
        labels: List[str],
        callout: str,
        world: str,
        t_sec: float,
        progress: float,
        mouth_open: float,
        prop_info: Optional[Dict[str, object]] = None,
    ) -> Image.Image:
        img = self._bg.copy()
        if "bumper" in str(title).lower() or "fizzletheory" in str(title).lower() or "fizzle theory" in str(title).lower():
            _render_channel_bumper(img, self.width, self.height, progress, channel_name="Fizzle Theory", tagline="Curiosity, with a twist!")
            return img

        draw = ImageDraw.Draw(img)
        floor_y = _draw_world_fireworks_3d(img, draw, self.width, self.height, t_sec)

        # Composite contextual AI prop on open 3D stage if available
        if prop_info is not None:
            pbox = (
                int(self.width * 0.42),
                int(self.height * 0.24),
                int(self.width * 0.88),
                floor_y - 24,
            )
            role = str(prop_info.get("role", "stage_prop"))
            composite_prop_layer(img, prop_info, pbox, role, opacity=0.96)

        cx = int(self.width * (0.22 if not self.is_vertical else 0.50))
        scale = 1.08 if not self.is_vertical else 0.98
        _draw_host_3d(img, draw, cx, floor_y, scale, t_sec, mouth_open)

        next_y = _draw_top_headline(draw, self.width, title, self.is_vertical, dark_bg=True)
        _draw_floating_pills(draw, self.width, next_y, labels, self.is_vertical, headline=title)
        return img


class ModernExplainerEngine:
    """Unified engine switching smoothly between 2D Flat Vector and Stylized 3D."""

    def __init__(
        self,
        assets_dir: Optional[Path] = None,
        width: int = 1920,
        height: int = 1080,
        fps: int = 30,
        default_style: str = "auto",
        gemini_client: Optional[object] = None,
        auto_generate_props: bool = True,
        logger: Optional[object] = None,
    ) -> None:
        self.assets_dir = Path(assets_dir) if assets_dir else Path("assets")
        self.width = int(width)
        self.height = int(height)
        self.fps = int(fps)
        self.default_style = default_style
        self.gemini_client = gemini_client
        self.auto_generate_props = auto_generate_props
        self.logger = logger
        self._characters_cache: Dict[str, Dict[str, object]] = {}
        self._load_character_profiles()
        self.flat_2d = FlatVector2DRenderer(self.width, self.height)
        self.stylized_3d = Stylized3DRenderer(self.width, self.height)

    def _load_character_profiles(self) -> None:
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

    def _pick_style(self, scene_dict: Dict[str, object], world: Optional[str] = None) -> str:
        if self.default_style in ("flat_vector_2d", "stylized_3d"):
            return self.default_style
        if world == "fireworks_3d":
            return "stylized_3d"
        if world in ("park", "village", "street", "bridge"):
            return "flat_vector_2d"
        num = int(scene_dict.get("scene_number", 1) or 1)
        return "flat_vector_2d" if num % 2 == 0 else "stylized_3d"

    def iter_scene_frames(
        self,
        scene_dict: Dict[str, object],
        duration_seconds: float,
        scene_wav_path: Optional[Path] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> Generator[Image.Image, None, None]:
        total_frames = max(1, int(round(duration_seconds * self.fps)))
        env = _extract_smooth_lip_sync(scene_wav_path, self.fps, duration_seconds)
        title = str(scene_dict.get("chapter_title") or scene_dict.get("title") or "Science Concept")
        labels = _extract_short_labels(scene_dict)
        callout = _extract_speech_callout(scene_dict)
        world = _detect_scene_world(scene_dict)
        prop_info = resolve_or_generate_scene_prop(
            scene_dict,
            props_dir=self.assets_dir / "props",
            gemini_client=self.gemini_client,
            auto_generate=self.auto_generate_props,
            logger=self.logger,
        )
        style = self._pick_style(scene_dict, world=world)
        renderer = self.stylized_3d if style == "stylized_3d" else self.flat_2d

        for idx in range(total_frames):
            if cancel_check and not cancel_check():
                raise InterruptedError("Modern Explainer rendering cancelled by user.")
            t_sec = idx / float(self.fps)
            progress = idx / float(max(1, total_frames - 1))
            mouth = env[idx] if idx < len(env) else 0.0
            yield renderer.render(
                title=title,
                labels=labels,
                callout=callout,
                world=world,
                t_sec=t_sec,
                progress=progress,
                mouth_open=mouth,
                prop_info=prop_info,
            )


# ---------------------------------------------------------------------------
# Preserved Channel Bumper (Fizzle Theory)
# ---------------------------------------------------------------------------

def _draw_dynamic_pill(
    draw,
    width: int,
    center_x: int,
    y: int,
    text: str,
    font,
    fill=(15, 23, 42, 230),
    outline=(56, 189, 248, 220),
    text_fill=(248, 250, 252, 255),
    pad_x: int = 44,
    pad_y: int = 16,
) -> None:
    tb = draw.textbbox((0, 0), str(text), font=font)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    pw = min(int(width * 0.90), tw + pad_x * 2)
    ph = th + pad_y * 2
    x0 = max(20, min(width - pw - 20, center_x - pw // 2))
    draw.rounded_rectangle([x0, y, x0 + pw, y + ph], radius=ph // 2, fill=fill, outline=outline, width=3)
    draw.text((x0 + (pw - tw) // 2 - tb[0], y + (ph - th) // 2 - tb[1]), str(text), fill=text_fill, font=font)


def _render_channel_bumper(
    canvas,
    width: int,
    height: int,
    progress: float,
    channel_name: str = "Fizzle Theory",
    tagline: str = "Curiosity, with a twist!",
) -> None:
    draw = ImageDraw.Draw(canvas, "RGBA")
    cx, cy = width // 2, height // 2
    ease = 1.0 - (1.0 - min(1.0, progress * 2.2)) ** 3

    r_outer = int(260 + 25 * ease)
    r_inner = int(190 + 18 * ease)
    draw.ellipse([cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer], fill=(30, 41, 59, 140), outline=(56, 189, 248, 120), width=4)
    draw.ellipse([cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner], fill=(15, 23, 42, 210), outline=(250, 204, 21, 180), width=5)

    try:
        from visual.animation_engine import load_ui_font
        f_title = load_ui_font(int(height * 0.085), bold=True)
        f_tag = load_ui_font(int(height * 0.036), bold=False)
    except Exception:
        f_title = ImageFont.load_default()
        f_tag = ImageFont.load_default()

    tb_t = draw.textbbox((0, 0), channel_name, font=f_title)
    tw_t, th_t = tb_t[2] - tb_t[0], tb_t[3] - tb_t[1]
    draw.text((cx - tw_t // 2 - tb_t[0], cy - th_t - 10 - tb_t[1]), channel_name, fill=(248, 250, 252, 255), font=f_title)

    line_w = int(min(tw_t + 60, width * 0.5) * ease)
    draw.rounded_rectangle([cx - line_w // 2, cy + 6, cx + line_w // 2, cy + 14], radius=4, fill=(250, 204, 21, 255))

    _draw_dynamic_pill(
        draw,
        width=width,
        center_x=cx,
        y=cy + 34,
        text=tagline,
        font=f_tag,
        fill=(15, 23, 42, 235),
        outline=(56, 189, 248, 230),
        text_fill=(226, 232, 240, 255),
        pad_x=40,
        pad_y=14,
    )
