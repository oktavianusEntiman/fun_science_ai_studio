from __future__ import annotations

import ast
import base64
import json
import re
import subprocess
import urllib.request
from pathlib import Path
from typing import Any, List, Optional

from playwright.sync_api import sync_playwright

from visual.ffmpeg_hwaccel import get_h264_video_args

LAYOUT_SEQUENCE = [
    "hero_visual",
    "split_comparison",
    "process_flow",
    "kinetic_statement",
]

TEMPLATE_PATH = Path(__file__).parent / "templates" / "explainer_scene.html"
CAMEO_TEMPLATE_PATH = Path(__file__).parent / "templates" / "explainer_scene_cameo.html"
BUMPER_TEMPLATE_PATH = Path(__file__).parent / "templates" / "bumper_modern.html"
ICON_CACHE_DIR = Path("assets/icons_cache")

# Pemetaan kata kunci narasi -> ikon Iconify kontekstual (tidak lagi hardcode atom)
KEYWORD_ICON_MAP = [
    (("glove", "hand", "finger", "palm", "thumb"), "mdi:hand-back-right"),
    (("symmetry", "bilateral", "balance", "equal", "symmetric"), "mdi:scale-balance"),
    (("radiation", "thermal", "radiate", "infrared"), "mdi:thermometer"),
    (("mirror", "reflect", "glass", "lens", "light", "photon"), "mdi:mirror"),
    (("coffee", "mug", "cup", "drink", "steam", "tea"), "mdi:coffee"),
    (("microwave", "wave", "radio", "frequency", "spectrum", "signal"), "mdi:wave"),
    (("ice", "freeze", "cold", "snow", "frost", "chill"), "mdi:snowflake"),
    (("heat", "hot", "warm", "boil", "fire", "flame", "thermal"), "lucide:flame"),
    (("water", "drop", "liquid", "surface tension", "fluid"), "mdi:water-outline"),
    (("thermometer", "temperature", "degree", "kelvin", "celsius"), "mdi:thermometer"),
    (("electric", "volt", "current", "charge", "spark", "lightning", "energy"), "lucide:zap"),
    (("magnet", "pole", "compass", "field"), "mdi:magnet"),
    (("gravity", "fall", "weight", "mass", "orbit", "planet"), "mdi:earth"),
    (("sound", "audio", "echo", "vibration", "speaker", "hear"), "lucide:volume-2"),
    (("time", "clock", "second", "speed", "fast"), "lucide:clock"),
    (("brain", "mind", "think", "neuron", "memory"), "mdi:brain"),
    (("molecule", "bond", "hydrogen", "chemical", "particle", "dipole"), "mdi:molecule"),
]


def resolve_contextual_icon(text: str, fallback: str = "lucide:sparkles") -> str:
    """Pick a relevant Iconify icon from narration/title keywords instead of hardcoding atom."""
    low = (text or "").lower()
    for keywords, icon_name in KEYWORD_ICON_MAP:
        if any(k in low for k in keywords):
            return icon_name
    return fallback


def smart_truncate_words(value: Any, max_words: int = 16, max_chars: int = 115) -> str:
    """Truncate strictly at word boundaries — NEVER cuts words in half (no '...are se')."""
    text = sanitize_text(value, max_len=500)
    if not text:
        return ""
    words = text.split()
    if len(words) <= max_words and len(text) <= max_chars:
        return text

    out: List[str] = []
    char_count = 0
    for w in words[:max_words]:
        add = len(w) + (1 if out else 0)
        if char_count + add > max_chars - 3:
            break
        out.append(w)
        char_count += add
    return (" ".join(out) + "...") if out else text[:max_chars]


def sanitize_text(value: Any, max_len: int = 300) -> str:
    """Prevent Python list/dict repr leaks like \"['A', 'B']\" from ever appearing on screen."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple, set)):
        cleaned = [sanitize_text(x, max_len) for x in value]
        return " | ".join([c for c in cleaned if c])[:max_len]
    if isinstance(value, dict):
        parts = [f"{k}: {sanitize_text(v, 60)}" for k, v in value.items() if v]
        return " | ".join(parts)[:max_len]

    text = str(value).strip()
    if (text.startswith("[") and text.endswith("]")) or (text.startswith("(") and text.endswith(")")):
        try:
            parsed = ast.literal_eval(text)
            if isinstance(parsed, (list, tuple, set)):
                return sanitize_text(list(parsed), max_len)
        except Exception:
            text = text.strip("[]()").replace("'", "").replace('"', "")
    text = " ".join(text.split()).replace("•", "|")
    return text[:max_len]


def _inline_fallback_svg(color: str = "#38bdf8", hero: bool = False) -> str:
    if hero:
        return (
            '<svg viewBox="0 0 240 240" width="240" height="240" fill="none" xmlns="http://www.w3.org/2000/svg">'
            '<circle cx="120" cy="120" r="86" stroke="#38bdf8" stroke-width="5" stroke-dasharray="14 10" opacity="0.7"/>'
            '<polygon points="120,42 184,120 120,198 56,120" stroke="#a855f7" stroke-width="6" fill="rgba(56,189,248,0.14)"/>'
            '<circle cx="120" cy="120" r="22" fill="#38bdf8"/></svg>'
        )
    return (
        f'<svg viewBox="0 0 24 24" width="44" height="44" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>'
    )


def fetch_iconify_svg(icon_name: str, color: str = "#38bdf8", size: int = 240, hero: bool = False, timeout: float = 3.5) -> str:
    if not icon_name:
        return _inline_fallback_svg(color, hero=hero)
    if ":" not in icon_name:
        icon_name = f"lucide:{icon_name}"
    prefix, name = icon_name.split(":", 1)
    safe_color = re.sub(r"[^0-9a-fA-F]", "", color) or "38bdf8"

    ICON_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = ICON_CACHE_DIR / f"{prefix}_{name}_{safe_color}_{size}.svg"
    if cache_file.exists():
        cached = cache_file.read_text(encoding="utf-8", errors="ignore")
        if "<svg" in cached:
            return cached

    url = f"https://api.iconify.design/{prefix}/{name}.svg?color=%23{safe_color}&width={size}&height={size}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "FunScienceAIStudio/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            svg = resp.read().decode("utf-8", errors="ignore")
            if "<svg" in svg:
                cache_file.write_text(svg, encoding="utf-8")
                return svg
    except Exception:
        pass
    return _inline_fallback_svg(f"#{safe_color}", hero=hero)



def sanitize_chart_data(raw_data: Any) -> List[dict]:
    """Validate chart items; return clean list ONLY when >= 2 numeric entries exist."""
    if not isinstance(raw_data, list):
        return []
    cleaned: List[dict] = []
    for item in raw_data:
        if not isinstance(item, dict):
            continue
        label = sanitize_text(item.get("label") or "", max_len=28)
        try:
            val = float(item.get("value"))
        except (TypeError, ValueError):
            continue
        if label:
            cleaned.append({"label": label, "value": round(val, 2) if val % 1 else int(val)})
    return cleaned[:4] if len(cleaned) >= 2 else []


def resolve_cameo_asset(gender: str, mood: str) -> tuple[str, str]:
    folder = Path("assets/characters") / f"cameo_{gender}"
    for name in (f"{mood}.png", "neutral.png", "default.png"):
        candidate = folder / name
        if candidate.exists():
            b64 = base64.b64encode(candidate.read_bytes()).decode("ascii")
            return f"data:image/png;base64,{b64}", ""
    from visual.flat_vector.assets.chibi_host_svg import build_chibi_host_svg
    return "", build_chibi_host_svg(gender=gender, mood=mood)


def generate_sfx_events(layout: str, duration: float) -> List[dict]:
    events = [{"time": 0.0, "type": "whoosh", "volume": 0.20}]
    if layout == "data_chart":
        events += [{"time": 0.25, "type": "pop", "volume": 0.20}, {"time": 0.45, "type": "pop", "volume": 0.20}, {"time": 0.65, "type": "pop", "volume": 0.20}]
    elif layout == "split_comparison":
        events += [{"time": 0.05, "type": "pop", "volume": 0.22}, {"time": 0.50, "type": "pop", "volume": 0.22}]
    elif layout == "process_flow":
        events += [{"time": 0.18, "type": "pop", "volume": 0.20}, {"time": 0.48, "type": "pop", "volume": 0.20}, {"time": 0.78, "type": "pop", "volume": 0.20}]
    else:
        events += [{"time": 0.16, "type": "pop", "volume": 0.20}]
    if duration > 0.6:
        events.append({"time": round(duration - 0.28, 3), "type": "whoosh", "volume": 0.16})
    return events


def build_scene_payload(scene_dict: dict, scene_index: int = 0, cameo_mode: bool = True) -> dict:
    raw_title = scene_dict.get("title") or scene_dict.get("on_screen_text") or ""
    raw_narr = scene_dict.get("narration_segment") or scene_dict.get("narration") or ""

    headline = smart_truncate_words(raw_title, max_words=9, max_chars=70)
    subtitle = smart_truncate_words(raw_narr, max_words=17, max_chars=125)
    if not headline:
        headline = smart_truncate_words(raw_narr, max_words=6, max_chars=48).upper() or "HIDDEN SCIENCE"

    def _norm_cmp(s: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()

    if subtitle and _norm_cmp(subtitle) == _norm_cmp(headline):
        subtitle = ""

    layout = scene_dict.get("scene_type") or scene_dict.get("layout") or LAYOUT_SEQUENCE[scene_index % len(LAYOUT_SEQUENCE)]
    chart_data = sanitize_chart_data(scene_dict.get("data") or scene_dict.get("chart_data"))
    chart_type = str(scene_dict.get("chart_type") or "bar").lower()
    chart_unit = sanitize_text(scene_dict.get("unit") or scene_dict.get("chart_unit") or "", max_len=8)
    # STRICT RULE: Downgrade data_chart if < 2 valid numbers
    if layout == "data_chart" and len(chart_data) < 2:
        layout = "kinetic_statement"
    chapter_label = sanitize_text(scene_dict.get("chapter_label") or "", max_len=36)

    combined_ctx = f"{headline} {subtitle}"
    main_icon_name = scene_dict.get("icon") or resolve_contextual_icon(combined_ctx, "lucide:sparkles")
    left_icon_name = scene_dict.get("left_icon") or resolve_contextual_icon(scene_dict.get("left_title") or subtitle, "mdi:help-circle-outline")
    right_icon_name = scene_dict.get("right_icon") or resolve_contextual_icon(scene_dict.get("right_title") or headline, "mdi:lightbulb-on-outline")

    svg_icon = fetch_iconify_svg(main_icon_name, color="#38bdf8", size=240, hero=True)
    left_svg = fetch_iconify_svg(left_icon_name, color="#fb7185", size=48)
    right_svg = fetch_iconify_svg(right_icon_name, color="#34d399", size=48)

    raw_steps = scene_dict.get("steps")
    steps = None
    if isinstance(raw_steps, list) and len(raw_steps) == 3:
        colors = ["#38bdf8", "#a855f7", "#f59e0b"]
        steps = [
            {
                "title": smart_truncate_words(s.get("title", str(s.get("label") or s.get("title") or s.get("text") or f"Phase {idx+1}")), max_words=4, max_chars=26),
                "desc": smart_truncate_words(s.get("desc", ""), max_words=8, max_chars=52),
                "svg_icon": fetch_iconify_svg(
                    s.get("icon") or resolve_contextual_icon(f"{s.get('title','')} {s.get('desc','')}", "lucide:zap"),
                    color=colors[idx],
                    size=48,
                ),
            }
            for idx, s in enumerate(raw_steps)
        ]

    cameo_img_src = ""
    cameo_svg = ""
    host_mood = "neutral"
    if cameo_mode and layout in ("hero_visual", "kinetic_statement"):
        from visual.flat_vector.assets.chibi_host_svg import detect_host_mood, detect_voice_gender
        host_mood = detect_host_mood(combined_ctx, str(scene_dict.get("host_mood") or ""))
        voice_gender = detect_voice_gender(
            str(scene_dict.get("voice_name") or ""),
            str(scene_dict.get("voice_gender") or "female"),
        )
        cameo_img_src, cameo_svg = resolve_cameo_asset(voice_gender, host_mood)

    return {
        "cameo_img_src": cameo_img_src,
        "cameo_svg": cameo_svg,
        "host_mood": host_mood,
        "layout": layout,
        "badge": sanitize_text(scene_dict.get("badge") or "FIZZLE THEORY", 28),
        "chapter_label": chapter_label,
        "headline": headline,
        "subtitle": subtitle,
        "svg_icon": svg_icon,
        "left_svg_icon": left_svg,
        "right_svg_icon": right_svg,
        "left_tag": sanitize_text(scene_dict.get("left_tag") or "COMMON MYTH", 24),
        "right_tag": sanitize_text(scene_dict.get("right_tag") or "REAL PHYSICS", 24),
        "left_title": smart_truncate_words(scene_dict.get("left_title") or "What It Looks Like", max_words=5, max_chars=36),
        "right_title": smart_truncate_words(scene_dict.get("right_title") or "What Actually Happens", max_words=5, max_chars=36),
        "left_body": smart_truncate_words(scene_dict.get("left_body") or subtitle, max_words=12, max_chars=82),
        "right_body": smart_truncate_words(scene_dict.get("right_body") or headline, max_words=12, max_chars=82),
        "steps": steps,
        "chart_type": chart_type,
        "chart_unit": chart_unit,
        "chart_data": chart_data,
    }


def render_bumper_web_mp4(
    output_mp4: str | Path,
    duration: float = 2.5,
    fps: int = 24,
    width: int = 1920,
    height: int = 1080,
) -> Path:
    """Render modern FIZZLE THEORY bumper intro matching explainer_scene_cameo.html."""
    out_path = Path(output_mp4)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    total_frames = max(1, int(round(duration * fps)))
    cmd: List[str] = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "image2pipe", "-vcodec", "mjpeg", "-r", str(fps), "-i", "-",
        "-an", *get_h264_video_args(crf=19, preset="veryfast"), str(out_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--enable-webgl", "--ignore-gpu-blocklist", "--use-gl=angle", "--use-angle=d3d11"],
            )
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            page.goto(BUMPER_TEMPLATE_PATH.resolve().as_uri(), wait_until="load")
            for i in range(total_frames):
                page.evaluate("([t, dur]) => window.setBumperTime(t, dur)", [i / fps, duration])
                proc.stdin.write(page.screenshot(type="jpeg", quality=88))
            browser.close()
    finally:
        proc.stdin.close()
        proc.wait()
    return out_path


def render_scene_web_mp4(
    scene_dict: dict,
    output_mp4: str | Path,
    duration: float = 5.0,
    fps: int = 24,
    width: int = 1920,
    height: int = 1080,
    scene_index: int = 0,
    audio_path: Optional[str | Path] = None,
    cameo_mode: bool = True,
) -> Path:
    out_path = Path(output_mp4)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = build_scene_payload(scene_dict, scene_index=scene_index, cameo_mode=cameo_mode)
    total_frames = max(1, int(round(duration * fps)))

    sfx_events = scene_dict.get("sfx_events") or generate_sfx_events(payload["layout"], duration)
    out_path.with_suffix(".sfx_events.json").write_text(json.dumps(sfx_events, indent=2), encoding="utf-8")

    cmd: List[str] = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "image2pipe", "-vcodec", "mjpeg", "-r", str(fps), "-i", "-",
    ]
    if audio_path and Path(audio_path).exists():
        cmd += ["-i", str(audio_path), "-shortest", "-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-an"]
    cmd += [*get_h264_video_args(crf=19, preset="veryfast"), str(out_path)]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--enable-webgl", "--ignore-gpu-blocklist", "--use-gl=angle", "--use-angle=d3d11"],
            )
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            tpl = CAMEO_TEMPLATE_PATH if cameo_mode else TEMPLATE_PATH
            page.goto(tpl.resolve().as_uri(), wait_until="load")
            page.evaluate("(d) => window.loadSceneData(d)", payload)

            for i in range(total_frames):
                page.evaluate("([t, dur]) => window.setFrameTime(t, dur)", [i / fps, duration])
                proc.stdin.write(page.screenshot(type="jpeg", quality=88))
            browser.close()
    finally:
        proc.stdin.close()
        proc.wait()

    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg exited with code {proc.returncode} for {out_path}")
    return out_path
