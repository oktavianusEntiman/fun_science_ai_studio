from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple

from visual.flat_vector.web_renderer import (
    render_bumper_web_mp4,
    render_scene_web_mp4,
    resolve_contextual_icon,
    smart_truncate_words,
)

MOOD_ROTATION = ["excited", "curious", "skeptical", "neutral"]


def resolve_natural_headline(text: str, explicit_title: str = "", scene_title: str = "") -> str:
    """Use natural LLM beat_title/scene_title or a clean short clause — NO naive stopword stripping."""
    for candidate in (explicit_title, scene_title):
        clean = re.sub(r"[.,;:!?…]+$", "", (candidate or "").strip())
        if clean:
            return smart_truncate_words(clean, max_words=6, max_chars=48).rstrip(".")

    first_clause = re.split(r"[.!?,;:]", (text or "").strip(), maxsplit=1)[0].strip()
    return smart_truncate_words(first_clause or "Everyday Physics", max_words=6, max_chars=46).rstrip(".,")


def _split_text_for_hard_cap(text: str, max_chunks: int) -> List[str]:
    """Split a long sentence into natural sub-clauses (comma/conjunction/word boundary)."""
    clean = " ".join((text or "").split())
    if not clean:
        return ["Hidden physics shapes everyday objects."]

    # 1. Coba pecah berdasarkan koma / titik koma / kata hubung
    parts = [p.strip(" ,;") for p in re.split(r"[,;]\s+|\s+(?:but|yet|while|whereas|because|and|or)\s+", clean) if p.strip(" ,;")]
    if len(parts) >= max_chunks:
        return parts[:max_chunks] if len(parts) == max_chunks else parts

    # 2. Jika masih kurang, pecah per ~10-14 kata di batas kata utuh
    words = clean.split()
    chunk_size = max(4, (len(words) + max_chunks - 1) // max_chunks)
    return [" ".join(words[i : i + chunk_size]) for i in range(0, len(words), chunk_size)]



def extract_strict_chart_data(beat_dict: dict, text: str) -> Optional[dict]:
    """Trigger data_chart ONLY if >= 2 real numbers/percentages exist (NO invented values)."""
    explicit = beat_dict.get("data") or beat_dict.get("chart_data")
    if isinstance(explicit, list) and len(explicit) >= 2:
        return {
            "chart_type": str(beat_dict.get("chart_type") or "bar").lower(),
            "unit": str(beat_dict.get("unit") or ""),
            "data": explicit[:4],
        }

    # Auto-detect pola persentase eksplisit di teks narasi, mis. "60% evaporation, 25% convection, 15% radiation"
    matches = re.findall(r"(\d+(?:\.\d+)?)\s*%\s+([a-zA-Z][a-zA-Z\s]{2,22}?)(?=[,;.]|and|$)", text or "")
    if len(matches) >= 2:
        data = [{"label": lbl.strip().title(), "value": float(val)} for val, lbl in matches[:4]]
        return {"chart_type": "donut", "unit": "%", "data": data}
    return None


def try_build_split_comparison(beat_dict: dict) -> Optional[Tuple[str, str, str, str, str, str]]:
    """STRICT: Render split_comparison ONLY when explicit unique left/right card data exists."""
    left_card = beat_dict.get("left_card") or {}
    right_card = beat_dict.get("right_card") or {}

    lt = str(left_card.get("title") or beat_dict.get("left_title") or "").strip()
    lb = str(left_card.get("body") or beat_dict.get("left_body") or "").strip()
    li = str(left_card.get("icon") or beat_dict.get("left_icon") or "").strip()

    rt = str(right_card.get("title") or beat_dict.get("right_title") or "").strip()
    rb = str(right_card.get("body") or beat_dict.get("right_body") or "").strip()
    ri = str(right_card.get("icon") or beat_dict.get("right_icon") or "").strip()

    if lt and rt and lb and rb and lt.lower() != rt.lower() and lb.lower() != rb.lower():
        return (
            lt, lb, li or resolve_contextual_icon(f"{lt} {lb}", "mdi:help-circle-outline"),
            rt, rb, ri or resolve_contextual_icon(f"{rt} {rb}", "mdi:lightbulb-on-outline"),
        )
    return None


def try_build_process_flow_steps(beat_dict: dict, text: str) -> Optional[List[dict]]:
    """Return 3 topic-specific steps ONLY when explicitly provided or clearly matched."""
    explicit_steps = beat_dict.get("steps")
    if isinstance(explicit_steps, list) and len(explicit_steps) == 3:
        return explicit_steps

    low = (text or "").lower()
    if "coffee" in low or ("evaporation" in low and "convection" in low):
        return [
            {"title": "Conduction", "desc": "Heat moves into the ceramic mug", "icon": "mdi:coffee"},
            {"title": "Convection", "desc": "Warm air rises from the surface", "icon": "mdi:weather-windy"},
            {"title": "Evaporation", "desc": "Fast molecules escape as steam", "icon": "mdi:cloud-outline"},
        ]
    if "microwave" in low or "dipole" in low:
        return [
            {"title": "Waves Emit", "desc": "2.45 GHz field fills the cavity", "icon": "mdi:wave"},
            {"title": "Dipoles Spin", "desc": "Water molecules twist rapidly", "icon": "mdi:molecule"},
            {"title": "Heat Builds", "desc": "Molecular friction warms food", "icon": "lucide:flame"},
        ]
    return None


def _merge_short_chunks(chunks: List[str], min_words: int = 3) -> List[str]:
    """Merge any 1-2 word orphan chunks into neighboring beat so no single word hangs alone."""
    cleaned = [c.strip() for c in chunks if c and c.strip()]
    if len(cleaned) <= 1:
        return cleaned
    merged: List[str] = []
    for c in cleaned:
        if merged and len(c.split()) < min_words:
            merged[-1] = f"{merged[-1]} {c}".strip()
        else:
            merged.append(c)
    if len(merged) > 1 and len(merged[0].split()) < min_words:
        merged[1] = f"{merged[0]} {merged[1]}".strip()
        merged.pop(0)
    return merged


def split_into_beats(
    narration: str,
    total_duration: float,
    scene_title: str = "",
    target_beat_sec: float = 5.5,
    hard_cap_sec: float = 8.0,
    min_beat_sec: float = 4.0,
    max_beat_sec: float = 7.0,
    chapter_dict: Optional[dict] = None,
) -> List[dict]:
    """Hard-cap every beat <= 8s (target 4-7s) with rotating layouts, icons, and chibi moods."""
    ch = chapter_dict or {}
    raw_sentences = [
        s.strip() for s in re.split(r"(?<=[.!?])\s+", (narration or "").strip())
        if s.strip() and "welcome back" not in s.lower()
    ]
    if not raw_sentences:
        raw_sentences = ["Hidden physics shapes the everyday objects around you."]

    # Hitung jumlah minimal beat agar tidak ada 1 beat pun > hard_cap_sec (8 detik)
    min_required_beats = max(1, int((total_duration + hard_cap_sec - 0.001) // hard_cap_sec))
    target_beats = max(min_required_beats, int(round(total_duration / target_beat_sec)))

    # Pecah kalimat jika jumlah kalimat masih kurang dari min_required_beats / target_beats
    chunks: List[str] = list(raw_sentences)
    while len(chunks) < min_required_beats:
        # Cari chunk terpanjang berdasarkan jumlah kata untuk dipecah lagi
        longest_idx = max(range(len(chunks)), key=lambda i: len(chunks[i].split()))
        sub_parts = _split_text_for_hard_cap(chunks[longest_idx], max_chunks=2)
        if len(sub_parts) <= 1:
            break
        chunks = chunks[:longest_idx] + sub_parts + chunks[longest_idx + 1 :]

    # Jika kalimat terlalu banyak dibanding target_beats, kelompokkan dengan rapi
    if len(chunks) > target_beats and total_duration / len(chunks) < min_beat_sec:
        grouped: List[str] = []
        group_size = max(1, len(chunks) // target_beats)
        for i in range(0, len(chunks), group_size):
            grouped.append(" ".join(chunks[i : i + group_size]))
        chunks = grouped

    word_counts = [max(1, len(c.split())) for c in chunks]
    total_words = sum(word_counts)

    beats: List[dict] = []
    last_layout = ""
    cursor_time = 0.0

    for idx, text in enumerate(chunks):
        raw_dur = total_duration * (word_counts[idx] / total_words)
        dur = min(hard_cap_sec, max(min_beat_sec, min(max_beat_sec, raw_dur))) if len(chunks) > 1 else min(hard_cap_sec, total_duration)

        # Cek data spesifik untuk split_comparison & process_flow
        split_data = try_build_split_comparison(ch) if idx == 0 else None
        flow_steps = try_build_process_flow_steps(ch, text)

        chart_info = extract_strict_chart_data(ch, text) if idx == 0 else extract_strict_chart_data({}, text)
        if chart_info and last_layout != "data_chart":
            layout = "data_chart"
        elif split_data and last_layout != "split_comparison":
            layout = "split_comparison"
        elif flow_steps and last_layout != "process_flow":
            layout = "process_flow"
        else:
            # Rotasi ketat antara hero_visual dan kinetic_statement
            layout = "hero_visual" if last_layout != "hero_visual" else "kinetic_statement"

        last_layout = layout
        mood = MOOD_ROTATION[idx % len(MOOD_ROTATION)]

        beat: dict = {
            "layout": layout,
            "narration": smart_truncate_words(text, max_words=16, max_chars=118),
            "title": resolve_natural_headline(text, scene_title="" if idx > 0 else scene_title),
            "icon": resolve_contextual_icon(text, "lucide:sparkles"),
            "start_time": round(cursor_time, 3),
            "end_time": round(cursor_time + dur, 3),
            "duration": round(dur, 3),
            "host_mood": mood,
            "voice_gender": str(ch.get("voice_gender") or "female"),
        }
        if layout == "data_chart" and chart_info:
            beat.update({
                "chapter_label": "DATA BREAKDOWN",
                "chart_type": chart_info["chart_type"],
                "unit": chart_info["unit"],
                "data": chart_info["data"],
            })
        elif layout == "hero_visual":
            beat["chapter_label"] = ""
        elif layout == "kinetic_statement":
            beat["chapter_label"] = ""
        elif layout == "split_comparison" and split_data:
            lt, lb, li, rt, rb, ri = split_data
            beat.update({
                "chapter_label": "COMPARISON",
                "left_title": lt, "left_body": lb, "left_icon": li,
                "right_title": rt, "right_body": rb, "right_icon": ri,
            })
        elif layout == "process_flow" and flow_steps:
            beat["chapter_label"] = "STEP BY STEP"
            beat["steps"] = flow_steps

        beats.append(beat)
        cursor_time += dur

    # Normalisasi start_time / end_time / duration agar persis sama dengan durasi audio TTS bab
    sum_dur = sum(b["duration"] for b in beats)
    if sum_dur > 0:
        scale = total_duration / sum_dur
        t = 0.0
        for b in beats:
            b["duration"] = round(b["duration"] * scale, 3)
            b["start_time"] = round(t, 3)
            b["end_time"] = round(t + b["duration"], 3)
            t += b["duration"]

    return beats


def render_chapter_beats_mp4(
    chapter_dict: dict,
    output_mp4: str | Path,
    audio_path: Optional[str | Path] = None,
    duration: Optional[float] = None,
    include_bumper: bool = False,
    cameo_mode: bool = True,
    fps: int = 30,
) -> Path:
    out_path = Path(output_mp4)
    tmp_dir = out_path.parent / f"_beats_{out_path.stem}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    narration = chapter_dict.get("narration_segment") or chapter_dict.get("narration") or ""
    scene_title = str(chapter_dict.get("chapter_title") or chapter_dict.get("beat_title") or chapter_dict.get("scene_title") or chapter_dict.get("title") or "")
    total_dur = float(duration or chapter_dict.get("duration") or 36.0)
    beats = split_into_beats(narration, total_duration=total_dur, scene_title=scene_title, chapter_dict=chapter_dict)

    clips: List[Path] = []
    if include_bumper:
        # [DISABLED] Bumper 00:00 dipindahkan ke slot scene_01b_bumper (00:42)
        # [DISABLED] Bumper 00:00 dipindahkan ke slot scene_01b_bumper (00:42)
        # [DISABLED] Bumper 00:00 dipindahkan ke slot scene_01b_bumper (00:42)
        pass  # [DISABLED] Bumper 00:00 dipindahkan ke scene_01b_bumper (00:42)

    # [FILTER] Drop "welcome back" kinetic_statement beats
    beats = [
        b for b in beats
        if "welcome back" not in str(b.get("title", "")).lower()
        and "welcome back" not in str(b.get("text", "")).lower()
        and "welcome back" not in str(b.get("narration", "")).lower()
    ]
    beats = _apply_anti_duplicate_guards(beats)
    from visual.flat_vector.local_storyboard_enricher import enrich_runner_beats as _fv_enrich
    _s3_title = str(locals().get('chapter_title') or locals().get('scene_title') or locals().get('title') or '')
    _s3_narr = str(locals().get('narration') or locals().get('narration_text') or '')
    beats = _fv_enrich(beats, scene_title=_s3_title, scene_narration=_s3_narr, scene_id=str(chapter_dict.get('scene_id') or out_path.stem))
    for _b in beats:
        _b['badge'] = 'FIZZLE THEORY'
        if _b.get('layout') != 'process_flow':
            _b['chapter_label'] = ''
        else:
            _b['chapter_label'] = 'STEP BY STEP'
    from playwright.sync_api import sync_playwright as _sync_pw
    from visual.flat_vector.web_renderer import _launch_playwright_browser as _launch_fv_browser

    with _sync_pw() as _pw:
        _shared_browser = _launch_fv_browser(_pw)
        try:
            for idx, beat in enumerate(beats):
                clip = tmp_dir / f"beat_{idx+1:02d}_{beat['layout']}.mp4"
                print(
                    f"[Beat {idx+1}/{len(beats)}] {beat['start_time']:.1f}s-{beat['end_time']:.1f}s "
                    f"({beat['duration']:.1f}s) | {beat['layout']}({beat.get('demo_variant') or '-'}) | mood={beat['host_mood']} | title='{beat['title']}'"
                )
                for _attempt in range(2):
                    try:
                        render_scene_web_mp4(
                            scene_dict=beat,
                            output_mp4=clip,
                            duration=beat["duration"],
                            fps=fps,
                            scene_index=idx,
                            cameo_mode=cameo_mode,
                            browser=_shared_browser,
                        )
                        break
                    except Exception as _exc:
                        if _attempt == 1:
                            raise
                        print(f"[WARN] Beat {idx+1} Playwright retry ({type(_exc).__name__}); relaunching browser...")
                        try:
                            _shared_browser.close()
                        except Exception:
                            pass
                        _shared_browser = _launch_fv_browser(_pw)
                clips.append(clip)
        finally:
            try:
                _shared_browser.close()
            except Exception:
                pass

    concat_txt = tmp_dir / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{c.resolve().as_posix()}'" for c in clips), encoding="utf-8")

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt)]
    if audio_path and Path(audio_path).exists():
        cmd += ["-i", str(audio_path), "-c:v", "copy", "-c:a", "aac", "-shortest", str(out_path)]
    else:
        cmd += ["-c", "copy", str(out_path)]
    subprocess.run(cmd, check=True)
    print(f"SELESAI Chapter Video: {out_path.resolve()}")
    return out_path

# === [PATCH] Headline Normalization, Process Flow Alignment & Anti-Duplicate Guards ===
_HEADLINE_REWRITES = [
    ("why does microwave soup heat up", "Uneven Microwave Heating"),
    ("let's break down what's actually going", "The Physics Breakdown"),
    ("but have you ever stopped to", "The Hidden Question"),
    ("let's talk about the absolute classic", "The Classic Mirror Myth"),
    ("it feels completely obvious when you", "The Intuition Trap"),
    ("what a mirror actually does is", "How Mirrors Flip Depth"),
    ("think about your very first", "Your Morning Routine"),
    ("here is the wild part", "The Mirror Twist"),
    ("they don't even know", "Left vs. Right Mystery"),
]

_DANGLING_TAIL = {
    "to", "of", "in", "on", "at", "for", "with", "that", "and", "or",
    "when", "you", "is", "are", "was", "going", "actually", "what", "the", "a", "an",
}

def _smart_title_case(text: str) -> str:
    """Title-case text without capitalizing letters after apostrophes in contractions."""
    from visual.flat_vector.headline_sanitizer import fix_apostrophes as _fxa
    s = _fxa(" ".join(str(text or "").strip().split())).title()
    return re.sub(r"([A-Za-z])'([STDM]|Re|Ve|Ll)\b", lambda m: f"{m.group(1)}'{m.group(2).lower()}", s)


def _smart_headline(raw_title: str, narration: str = "") -> str:
    low = " ".join(str(raw_title or narration).lower().split())
    for pat, replacement in _HEADLINE_REWRITES:
        if pat in low:
            return replacement
    # Jika raw_title pendek & utuh (3-5 kata) tanpa kata menggantung di akhir, pakai langsung
    words = " ".join(str(raw_title or "").strip().split()).split()
    if 2 <= len(words) <= 5 and words[-1].lower().strip(",.;:") not in _DANGLING_TAIL:
        return _smart_title_case(" ".join(words).strip(",.;:"))
    # Fallback bersih dari kata kunci narasi (hindari potongan mentah di tengah frasa)
    cand = words[:5] if words else " ".join(str(narration).split()[:5]).split()
    while len(cand) > 2 and cand[-1].lower().strip(",.;:") in _DANGLING_TAIL:
        cand.pop()
    return _smart_title_case(" ".join(cand).strip(",.;:")) if cand else "Key Physics Concept"


def _enforce_process_flow_alignment(beat: dict) -> dict:
    if beat.get("layout") != "process_flow":
        return beat
    text_low = " ".join([
        str(beat.get("title", "")),
        str(beat.get("subtitle", "")),
        str(beat.get("text", "")),
        str(beat.get("narration", "")),
    ]).lower()
    steps = beat.get("steps") or beat.get("process_steps") or []
    steps_low = " ".join(str(s).lower() for s in steps)

    # Topik kopi tumpah vs kopi dingin
    if "coffee" in text_low or "spill" in text_low:
        if any(k in text_low for k in ("spill", "walk", "slosh", "splash")):
            beat["title"] = "Why Coffee Spills Walking"
            beat["steps"] = [
                {"label": "Walking", "title": "Walking", "text": "Walking", "icon": "mdi:walk"},
                {"label": "Resonance", "title": "Resonance", "text": "Resonance", "icon": "mdi:sine-wave"},
                {"label": "Splash Out", "title": "Splash Out", "text": "Splash Out", "icon": "mdi:water-alert"},
            ]
            return beat
        if any(k in text_low for k in ("cool", "cold", "heat", "evaporat", "conduction")):
            beat["title"] = "How Hot Coffee Cools Down"
            beat["steps"] = [
                {"label": "Conduction", "title": "Conduction", "text": "Conduction", "icon": "mdi:thermometer-chevron-down"},
                {"label": "Convection", "title": "Convection", "text": "Convection", "icon": "mdi:weather-windy"},
                {"label": "Evaporation", "title": "Evaporation", "text": "Evaporation", "icon": "mdi:water-opacity"},
            ]
            return beat

    # Jika tidak cocok (misal steppendinginan kopi dipakai di topik lain), downgrade ke hero_visual
    if "conduction" in steps_low and "evaporation" in steps_low and "cool" not in text_low:
        beat["layout"] = "hero_visual"
        beat["chapter_label"] = ""
        beat["badge"] = "FIZZLE THEORY"
        beat["show_step_badge"] = False
        beat.pop("steps", None)
    return beat


def _apply_anti_duplicate_guards(beats: list[dict]) -> list[dict]:
    mirror_icons = ["mdi:mirror", "mdi:flip-horizontal", "mdi:eye-outline", "mdi:brain"]
    general_icons = ["mdi:atom", "mdi:lightning-bolt", "mdi:waves", "mdi:compass-outline", "mdi:lightbulb-on-outline"]
    prev_layout = None
    prev_icon = None
    m_idx = 0
    g_idx = 0

    for b in beats:
        # 1. Rapikan judul beat
        b["title"] = _smart_headline(b.get("title", ""), b.get("narration") or b.get("text") or "")
        # 2. Sinkronkan kartu process_flow
        b = _enforce_process_flow_alignment(b)

        text_low = " ".join([str(b.get("title", "")), str(b.get("text", "")), str(b.get("narration", ""))]).lower()
        is_mirror = any(k in text_low for k in ("mirror", "reflect", "flip", "inversion", "left-right", "front-back"))

        # 3. Anti-duplicate layout (terutama segmen cermin 00:34-00:58)
        cur_layout = b.get("layout", "hero_visual")
        if cur_layout == prev_layout:
            if is_mirror:
                if prev_layout == "hero_visual":
                    cur_layout = "split_comparison"
                    b["left_label"] = "Left-Right Illusion"
                    b["right_label"] = "Front-Back Inversion"
                    b["title"] = "How Mirrors Flip Depth"
                else:
                    cur_layout = "process_flow"
                    b["title"] = "How Mirror Reflection Works"
                    b["steps"] = [
                        {"label": "Light Hits", "title": "Light Hits", "text": "Light Hits", "icon": "mdi:white-balance-sunny"},
                        {"label": "Depth Flip", "title": "Depth Flip", "text": "Depth Flip", "icon": "mdi:flip-horizontal"},
                        {"label": "Brain Maps", "title": "Brain Maps", "text": "Brain Maps", "icon": "mdi:brain"},
                    ]
            else:
                cur_layout = "kinetic_statement" if prev_layout == "hero_visual" else "hero_visual"
            b["layout"] = cur_layout

        # 4. Anti-duplicate icon rotation
        cur_icon = b.get("icon") or b.get("hero_icon") or ""
        if is_mirror:
            cand = mirror_icons[m_idx % len(mirror_icons)]
            if cand == prev_icon:
                m_idx += 1
                cand = mirror_icons[m_idx % len(mirror_icons)]
            b["icon"] = cand
            b["hero_icon"] = cand
            m_idx += 1
        elif not cur_icon or cur_icon == prev_icon:
            cand = general_icons[g_idx % len(general_icons)]
            if cand == prev_icon:
                g_idx += 1
                cand = general_icons[g_idx % len(general_icons)]
            b["icon"] = cand
            b["hero_icon"] = cand
            g_idx += 1

        prev_layout = b.get("layout")
        prev_icon = b.get("icon")
    return beats

