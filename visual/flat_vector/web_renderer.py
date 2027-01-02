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
    "animated_demo",
    "data_card",
    "myth_vs_fact",
    "prop_spotlight",
    "process_flow",
    "comic_cutaway",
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
    if layout == "comic_cutaway":
        return [{"time": 0.04, "sfx": "pop", "volume": 0.55}, {"time": 0.08, "sfx": "whoosh", "volume": 0.45}]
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



def _png_to_data_uri(path_str: Any, trim_alpha: bool = False) -> str:
    s = str(path_str or "").strip()
    if not s:
        return ""
    if s.startswith("data:image/"):
        return s
    fp = Path(s)
    if not fp.exists():
        return ""
    import base64 as _b64, io as _io
    if trim_alpha:
        try:
            from PIL import Image as _Img
            im = _Img.open(fp).convert("RGBA")
            bbox = im.getbbox()
            if bbox:
                x0, y0, x1, y1 = bbox
                pad = max(4, int(max(x1 - x0, y1 - y0) * 0.04))
                im = im.crop((max(0, x0 - pad), max(0, y0 - pad), min(im.width, x1 + pad), min(im.height, y1 + pad)))
            buf = _io.BytesIO()
            im.save(buf, format="PNG")
            return "data:image/png;base64," + _b64.b64encode(buf.getvalue()).decode("ascii")
        except Exception:
            pass
    return "data:image/png;base64," + _b64.b64encode(fp.read_bytes()).decode("ascii")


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

    # Stage 3 payload enrichment (SVG demo, prop data URI, ChartAnimator panel, strict badge)
    from visual.flat_vector.svg_demo_library import render_svg_demo_markup as _render_demo
    _fv_did = str(scene_dict.get("demo_id") or "")
    _fv_demo_var = str(scene_dict.get("demo_variant") or "primary")
    _fv_demo_svg = _render_demo(_fv_did, variant=_fv_demo_var) if (layout == "animated_demo" and _fv_did) else ""
    _fv_prop_uri = _png_to_data_uri(scene_dict.get("prop_png"), trim_alpha=True)
    _fv_chart_panel_uri = ""
    if layout == "data_card" and scene_dict.get("data_card_items"):
        try:
            import io as _io, base64 as _b64
            from visual.flat_vector.infographic.chart_animator import ChartAnimator as _CA
            _panel = _CA().render_data_card_panel(
                title=str(scene_dict.get("title") or "KEY DATA"),
                items=list(scene_dict.get("data_card_items") or []),
                source=str(scene_dict.get("source") or ""),
            )
            _buf = _io.BytesIO()
            _panel.save(_buf, format="PNG")
            _fv_chart_panel_uri = "data:image/png;base64," + _b64.b64encode(_buf.getvalue()).decode("ascii")
        except Exception:
            _fv_chart_panel_uri = ""
    _raw_badge = sanitize_text(scene_dict.get("badge") or "FIZZLE THEORY", 28)
    scene_dict = dict(scene_dict, badge="FIZZLE THEORY")
    _cam_spec = scene_dict.get("cameo") or {}
    cameo_img_src = _png_to_data_uri(_cam_spec.get("png")) if _cam_spec.get("png") else ""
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

    # [STAGE 3 POLISH] Authoritative mood -> cameo_female PNG, consistent badge & clean payload
    _s3_mood = str(scene_dict.get("host_mood") or scene_dict.get("mood") or (_cam_spec.get("expression") if isinstance(_cam_spec, dict) else "") or "curious").strip().lower()
    _s3_mood = {"surprised": "excited", "doubtful": "skeptical", "thinking": "skeptical", "confused": "skeptical", "wondering": "curious", "calm": "neutral"}.get(_s3_mood, _s3_mood)
    if _s3_mood not in ("neutral", "curious", "excited", "skeptical"):
        _s3_mood = "curious"
    _s3_cameo_p = Path("assets/characters/cameo_female") / f"{_s3_mood}.png"
    if not _s3_cameo_p.exists() and isinstance(_cam_spec, dict) and _cam_spec.get("png"):
        _s3_cameo_p = Path(str(_cam_spec["png"]))
    _s3_cameo_uri = _png_to_data_uri(_s3_cameo_p, trim_alpha=False) if _s3_cameo_p.exists() else ""
    if "demo_svg_markup" in locals():
        pass
    return {
        "cameo_img_src": _s3_cameo_uri or cameo_img_src,
        "cameo_svg": cameo_svg,
        "layout": layout,
        "badge": "FIZZLE THEORY",
        "title": headline,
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
        "demo_id": str(scene_dict.get("demo_id") or ""),
        "demo_svg_markup": _fv_demo_svg,
        "prop_img_src": _fv_prop_uri,
        "prop_svg_markup": str(scene_dict.get("prop_svg_markup") or ""),
        "chart_panel_img_src": _fv_chart_panel_uri,
        "data_card_items": list(scene_dict.get("data_card_items") or []),
        "source": sanitize_text(scene_dict.get("source") or "", 120),
        "myth_vs_fact": scene_dict.get("myth_vs_fact"),
        "process_steps": list(scene_dict.get("process_steps") or scene_dict.get("steps") or []) if layout == "process_flow" else [],
        "callouts": list(scene_dict.get("callouts") or []),
        "punch_text": sanitize_text(scene_dict.get("punch_text") or "", 48),
        "speech_bubble": sanitize_text(scene_dict.get("speech_bubble") or "", 48),
        "cameo_position": str((scene_dict.get("cameo") or {}).get("position") or "bottom-right"),
        "cameo_scale": float((scene_dict.get("cameo") or {}).get("scale") or 0.78),
        "duration": float(scene_dict.get("duration") or 6.0),
        "demo_variant": str(scene_dict.get("demo_variant") or "primary"),
        "prop_subtitle": sanitize_text(scene_dict.get("prop_subtitle") or "", 140),
        "data_card_mode": str(scene_dict.get("data_card_mode") or "kpi"),
        "host_mood": _s3_mood,
        "cameo_file": _s3_cameo_p.name if _s3_cameo_p.exists() else "",
        "chapter_label": "STEP BY STEP" if layout == "process_flow" else "",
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


def _launch_playwright_browser(playwright_obj: Any) -> Any:
    """Launch headless Chromium with crash-safe flags for Windows Intel Iris Xe (avoids D3D11 0xC0000005)."""
    import time as _time
    arg_sets = [
        ["--disable-gpu", "--disable-gpu-sandbox", "--disable-dev-shm-usage", "--no-sandbox"],
        ["--use-gl=angle", "--use-angle=swiftshader-webgl", "--enable-unsafe-swiftshader", "--disable-dev-shm-usage", "--no-sandbox"],
        ["--disable-dev-shm-usage", "--no-sandbox"],
    ]
    last_exc: Optional[Exception] = None
    for attempt in range(3):
        args = arg_sets[min(attempt, len(arg_sets) - 1)]
        try:
            return playwright_obj.chromium.launch(headless=True, args=args)
        except Exception as exc:
            last_exc = exc
            print(f"[WARN] Chromium launch attempt {attempt+1}/3 failed ({type(exc).__name__}); retrying...")
            _time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"Failed to launch Chromium after 3 attempts: {last_exc}")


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
    browser: Any = None,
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

    def _run_with_browser(active_browser: Any) -> int:
        page = active_browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
        proc: Optional[subprocess.Popen] = None
        wrote_frames = 0
        try:
            tpl = CAMEO_TEMPLATE_PATH if cameo_mode else TEMPLATE_PATH
            page.goto(tpl.resolve().as_uri(), wait_until="load")
            page.evaluate("(d) => window.loadSceneData(d)", payload)

            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
            assert proc.stdin is not None
            for i in range(total_frames):
                page.evaluate(
                    "([t, dur]) => { window.setFrameTime && window.setFrameTime(t, dur); window.fvStage3Update && window.fvStage3Update(t, dur); }",
                    [i / fps, duration],
                )
                proc.stdin.write(page.screenshot(type="jpeg", quality=88))
                wrote_frames += 1
        except Exception:
            if proc is not None and proc.stdin is not None:
                try:
                    proc.stdin.close()
                except Exception:
                    pass
                try:
                    proc.kill()
                    proc.wait(timeout=5)
                except Exception:
                    pass
            if wrote_frames == 0 and out_path.exists():
                try:
                    out_path.unlink()
                except Exception:
                    pass
            raise
        finally:
            try:
                page.close()
            except Exception:
                pass
            if proc is not None:
                try:
                    if proc.stdin and not proc.stdin.closed:
                        proc.stdin.close()
                except Exception:
                    pass
                proc.wait()
        return proc.returncode if proc is not None else -1

    if browser is not None:
        rc = _run_with_browser(browser)
    else:
        with sync_playwright() as p:
            own_browser = _launch_playwright_browser(p)
            try:
                rc = _run_with_browser(own_browser)
            finally:
                try:
                    own_browser.close()
                except Exception:
                    pass

    if rc != 0:
        raise RuntimeError(f"FFmpeg exited with code {rc} for {out_path}")
    return out_path


def render_outro_cta_web_mp4(
    output_mp4: str | Path,
    duration: float = 6.0,
    fps: int = 24,
    width: int = 1920,
    height: int = 1080,
) -> Path:
    """Render modern dark-glassmorphism Outro CTA matching flat_vector aesthetic."""
    from visual.flat_vector.flat_prop_icons import get_flat_prop_svg
    scene_dict = {
        "layout": "outro_cta",
        "scene_type": "outro_cta",
        "title": "Thanks for Watching!",
        "subtitle": "Like, subscribe, and share your favorite everyday physics mystery.",
        "prop_subtitle": "Like, subscribe, and share your favorite everyday physics mystery.",
        "prop_svg_markup": get_flat_prop_svg("outro"),
        "badge": "FIZZLE THEORY",
        "chapter_label": "",
        "host_mood": "neutral",
        "duration": float(duration),
    }
    return render_scene_web_mp4(
        scene_dict=scene_dict,
        output_mp4=output_mp4,
        duration=duration,
        fps=fps,
        width=width,
        height=height,
        scene_index=99,
        cameo_mode=True,
    )
