"""Modern flat-vector infographic and data visualization engine without school-slide chapter headers."""

import re
from typing import List, Optional, Tuple
from PIL import Image, ImageDraw, ImageFont

from pathlib import Path
from ai.storyboard_generator import StoryboardScene

_EN_DASH = chr(0x2013)
_EM_DASH = chr(0x2014)
_BULLET = chr(0x2022)
_DEG = chr(0x00B0)


def load_ui_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        ["segoeuib.ttf", "arialbd.ttf", "calibrib.ttf", "DejaVuSans-Bold.ttf"]
        if bold
        else ["segoeui.ttf", "arial.ttf", "calibri.ttf", "DejaVuSans.ttf"]
    )
    for name in candidates:
        try:
            return ImageFont.truetype(name, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def wrap_text_lines(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
    max_lines: int = 2,
) -> List[str]:
    """Word-wrap text into at most max_lines without slicing mid-word."""
    words = (text or "").split()
    if not words:
        return []
    lines: List[str] = []
    cur = words[0]
    for word in words[1:]:
        cand = f"{cur} {word}"
        bb = draw.textbbox((0, 0), cand, font=font)
        if (bb[2] - bb[0]) <= max_width:
            cur = cand
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    if len(lines) <= max_lines:
        return lines
    merged = lines[: max_lines - 1]
    merged.append(" ".join(lines[max_lines - 1 :]))
    return merged


def fit_wrapped_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: int,
    max_lines: int = 2,
    start_size: int = 26,
    min_size: int = 14,
    bold: bool = True,
) -> Tuple[ImageFont.ImageFont, List[str]]:
    """Auto-shrink font until text wraps cleanly inside max_width and max_lines."""
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return load_ui_font(min_size, bold=bold), []
    for sz in range(start_size, min_size - 1, -1):
        font = load_ui_font(sz, bold=bold)
        lines = wrap_text_lines(draw, cleaned, font, max_width, max_lines=max_lines)
        widths = [
            draw.textbbox((0, 0), ln, font=font)[2] - draw.textbbox((0, 0), ln, font=font)[0]
            for ln in lines
        ]
        if len(lines) <= max_lines and widths and max(widths) <= max_width:
            return font, lines
    font = load_ui_font(min_size, bold=bold)
    lines = wrap_text_lines(draw, cleaned, font, max_width, max_lines=max_lines + 1)
    return font, lines


def draw_centered_wrapped(
    draw: ImageDraw.ImageDraw,
    center_x: int,
    top_y: int,
    text: str,
    max_width: int,
    fill: Tuple[int, int, int, int],
    max_lines: int = 2,
    start_size: int = 26,
    min_size: int = 14,
    bold: bool = True,
    line_gap: int = 4,
) -> int:
    font, lines = fit_wrapped_text(
        draw, text, max_width, max_lines=max_lines, start_size=start_size, min_size=min_size, bold=bold
    )
    y = top_y
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=font)
        tw = bb[2] - bb[0]
        th = bb[3] - bb[1]
        draw.text((center_x - tw // 2 - bb[0], y - bb[1]), ln, fill=fill, font=font)
        y += th + line_gap
    return y


def draw_left_wrapped(
    draw: ImageDraw.ImageDraw,
    left_x: int,
    top_y: int,
    text: str,
    max_width: int,
    fill: Tuple[int, int, int, int],
    max_lines: int = 3,
    start_size: int = 22,
    min_size: int = 13,
    bold: bool = False,
    line_gap: int = 5,
) -> int:
    font, lines = fit_wrapped_text(
        draw, text, max_width, max_lines=max_lines, start_size=start_size, min_size=min_size, bold=bold
    )
    y = top_y
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=font)
        th = bb[3] - bb[1]
        draw.text((left_x - bb[0], y - bb[1]), ln, fill=fill, font=font)
        y += th + line_gap
    return y


_SCALE_MULT = {
    "k": 1e3,
    "thousand": 1e3,
    "m": 1e6,
    "million": 1e6,
    "b": 1e9,
    "billion": 1e9,
    "t": 1e12,
    "trillion": 1e12,
}

_UNIT_GROUP = {
    "": "count",
    "k": "count",
    "thousand": "count",
    "m": "count",
    "million": "count",
    "b": "count",
    "billion": "count",
    "t": "count",
    "trillion": "count",
    "%": "percent",
    "w": "power",
    "watt": "power",
    "watts": "power",
    "kilowatt": "power",
    "kilowatts": "power",
    "kw": "power",
    "mw": "power",
    "gw": "power",
    f"{_DEG.lower()}c": "temp_c",
    f"{_DEG.lower()}f": "temp_f",
    "km": "dist",
    "cm": "dist",
    "mm": "dist",
    "mile": "dist_mi",
    "miles": "dist_mi",
    "ms": "time",
    "sec": "time",
    "min": "time",
    "hr": "time",
    "yr": "time_yr",
    "yrs": "time_yr",
    "year": "time_yr",
    "years": "time_yr",
    "mg": "mass",
    "g": "mass",
    "kg": "mass",
    "ml": "vol",
    "l": "vol",
    "cal": "energy",
    "kcal": "energy",
    "hz": "freq",
    "khz": "freq",
    "mhz": "freq",
    "ghz": "freq",
    "db": "sound",
    "mph": "speed_mph",
    "km/h": "speed_kmh",
}

_UNIT_SCALE = {
    "kw": 1e3,
    "kilowatt": 1e3,
    "kilowatts": 1e3,
    "mw": 1e6,
    "gw": 1e9,
    "km": 1e3,
    "cm": 1e-2,
    "mm": 1e-3,
    "mg": 1e-3,
    "kg": 1e3,
    "ml": 1e-3,
    "kcal": 1e3,
    "khz": 1e3,
    "mhz": 1e6,
    "ghz": 1e9,
    "sec": 1.0,
    "ms": 1e-3,
    "min": 60.0,
    "hr": 3600.0,
}

_RATIO_RE = re.compile(r"^\s*\d+\s*/\s*\d+\b")
_UNIT_PAT = (
    r"(?:trillion|billion|million|thousand|km/h|miles|mile|years|year|yrs|yr|"
    rf"kcal|cal|kHz|MHz|GHz|Hz|kW|MW|GW|{_DEG}C|{_DEG}F|mph|sec|min|hr|ms|cm|mm|km|"
    r"kilowatts|kilowatt|watts|watt|mg|kg|mL|dB|K|M|B|T|W|%|g|L)"
)
_NUM_PAT = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_RANGE_RE = re.compile(
    rf"(?<![\w/])({_NUM_PAT})\s*(?:{_EN_DASH}|{_EM_DASH}|-|to)\s*({_NUM_PAT})\s*({_UNIT_PAT})?(?![A-Za-z])",
    re.IGNORECASE,
)
_SINGLE_RE = re.compile(
    rf"(?<![\w/])({_NUM_PAT})(?!\s*-\s*[A-Za-z])\s*({_UNIT_PAT})?(?![A-Za-z])",
    re.IGNORECASE,
)
_EDGE_SEP_RE = re.compile(rf"^[\s:\-{_EN_DASH}{_EM_DASH}]+|[\s:\-{_EN_DASH}{_EM_DASH}]+$")


def _to_float(num_str: str) -> float:
    return float(num_str.replace(",", ""))


def parse_numeric_metric(raw_text: str) -> Optional[dict]:
    """Parse real numeric value + original unit display from an on_screen_text label."""
    text = " ".join((raw_text or "").split())
    if not text or _RATIO_RE.match(text):
        return None

    m_range = _RANGE_RE.search(text)
    if m_range:
        lo_s, hi_s, unit_raw = m_range.group(1), m_range.group(2), (m_range.group(3) or "")
        lo, hi = _to_float(lo_s), _to_float(hi_s)
        u_key = unit_raw.lower()
        mult = _SCALE_MULT.get(u_key, _UNIT_SCALE.get(u_key, 1.0))
        norm_val = ((lo + hi) / 2.0) * mult
        display_unit = f" {unit_raw}" if unit_raw and unit_raw not in ("%", "K", "M", "B", "T", "k", "m", "b", "t") else unit_raw
        display = f"{lo_s}{_EN_DASH}{hi_s}{display_unit}"
        rem = (text[: m_range.start()] + " " + text[m_range.end() :]).strip()
        rem = _EDGE_SEP_RE.sub("", rem)
        rem = re.sub(r"^OF\s+", "", rem, flags=re.IGNORECASE).strip()
        return {
            "value": norm_val,
            "display": display,
            "unit_group": _UNIT_GROUP.get(u_key, u_key or "count"),
            "label": rem or text,
        }

    m_single = _SINGLE_RE.search(text)
    if m_single:
        num_s, unit_raw = m_single.group(1), (m_single.group(2) or "")
        val = _to_float(num_s)
        u_key = unit_raw.lower()
        mult = _SCALE_MULT.get(u_key, _UNIT_SCALE.get(u_key, 1.0))
        display_unit = f" {unit_raw}" if unit_raw and unit_raw not in ("%", "K", "M", "B", "T", "k", "m", "b", "t") else unit_raw
        display = f"{num_s}{display_unit}"
        rem = (text[: m_single.start()] + " " + text[m_single.end() :]).strip()
        rem = _EDGE_SEP_RE.sub("", rem)
        rem = re.sub(r"^OF\s+", "", rem, flags=re.IGNORECASE).strip()
        return {
            "value": val * mult,
            "display": display,
            "unit_group": _UNIT_GROUP.get(u_key, u_key or "count"),
            "label": rem or text,
        }

    return None


def extract_bar_chart_spec(scene: StoryboardScene) -> dict:
    """Inspect a scene and split labels into comparable numeric bars vs highlight notes."""
    labels = [lbl.strip() for lbl in getattr(scene, "on_screen_text", []) if str(lbl).strip()]
    numeric_bars: List[dict] = []
    notes: List[str] = []
    for lbl in labels:
        parsed = parse_numeric_metric(lbl)
        if parsed is not None and parsed["value"] > 0:
            numeric_bars.append(parsed)
        else:
            notes.append(lbl)

    groups = {b["unit_group"] for b in numeric_bars}
    comparable = len(numeric_bars) >= 2 and len(groups) == 1
    return {
        "comparable": comparable,
        "bars": numeric_bars[:4] if comparable else [],
        "notes": notes if comparable else labels[:4],
        "raw_labels": labels,
        "source": extract_source_label(scene),
    }


def extract_source_label(scene: Optional[StoryboardScene]) -> str:
    """Extract a concise scientific source caption if present in metadata or narration."""
    if scene is None:
        return ""
    for attr in ("source", "source_label", "citation"):
        val = getattr(scene, attr, None)
        if isinstance(val, str) and val.strip():
            s = val.strip()
            return s if s.lower().startswith("source") else f"Source: {s}"

    narration = " ".join(str(getattr(scene, "narration_segment", "") or "").split())
    if not narration:
        return ""

    m1 = re.search(
        r"\bin\s+(\d{4}),?\s+(?:researchers?|scientists?|experts?)\s+at\s+(?:the\s+)?"
        r"([A-Z][A-Za-z0-9&\-\s]{2,42}?)\s+"
        r"(?:recalculated|found|discovered|published|reported|showed|measured|"
        r"estimated|analyzed|calculated|studied|confirmed|revealed|mapped|counted)\b",
        narration,
    )
    if m1:
        year, org = m1.group(1), m1.group(2).strip(" ,.;:")
        return f"Source: {org}, {year}"

    m2 = re.search(
        r"\b([A-Z][A-Za-z0-9&\-\s]{2,36}?(?:Institute|University|College|Hospital|Laboratory|Academy))"
        r"\s*(?:,\s*|\s*\()(\d{4})\)?",
        narration,
    )
    if m2:
        org, year = m2.group(1).strip(" ,.;:"), m2.group(2)
        return f"Source: {org}, {year}"

    m3 = re.search(
        r"\b(?:according to|researchers? at|scientists? at|study (?:by|from))\s+(?:the\s+)?"
        r"([A-Z][A-Za-z0-9&\-\s]{2,36}?(?:Institute|University|College|Hospital|Laboratory|Academy|NASA|NIH|CDC|WHO|MIT|CERN))\b",
        narration,
    )
    if m3:
        return f"Source: {m3.group(1).strip(' ,.;:')}"

    return ""


def _split_sentences(text: str) -> List[str]:
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return []
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]


def _strip_prefix(text: str, pattern: str) -> str:
    return re.sub(pattern, "", (text or "").strip(), flags=re.IGNORECASE).strip()


def _extract_myth_fact_content(labels: List[str], scene: Optional[StoryboardScene]) -> dict:
    myth_title = _strip_prefix(labels[0], r"^myth\s*:\s*") if len(labels) >= 1 else ""
    fact_title = _strip_prefix(labels[1], r"^fact\s*:\s*") if len(labels) >= 2 else ""
    mech_tag = labels[2].strip() if len(labels) >= 3 else ""

    narration = str(getattr(scene, "narration_segment", "") or "") if scene is not None else ""
    sents = _split_sentences(narration)

    myth_bullets: List[str] = []
    fact_bullets: List[str] = []
    mech_note = ""
    used_idx = set()

    rebuttal_re = re.compile(
        r"^(?:that(?:'s| is)\s+(?:completely|totally|actually)?\s*(?:untrue|false|wrong|a myth)|not true|wrong)[.!]*$",
        re.I,
    )
    myth_cue_re = re.compile(
        r"\b(?:myth|idea that|popular belief|people think|middle school|claimed|assumed|supposed|ancient)\b",
        re.I,
    )
    mech_cue_re = re.compile(
        r"\b(?:scatter|penetrates|absorbed|optical|wavelength|physics|because|mechanism|reflex|brainstem|circuit|loop|remodeling)\b",
        re.I,
    )

    for idx in range(len(sents) - 1, -1, -1):
        s = sents[idx]
        if len(s) >= 28 and not s.endswith("?") and not rebuttal_re.match(s) and mech_cue_re.search(s):
            mech_note = s
            used_idx.add(idx)
            break

    for idx, s in enumerate(sents):
        if idx in used_idx or rebuttal_re.match(s):
            continue
        if myth_cue_re.search(s) and len(myth_bullets) < 2:
            cleaned = s
            if ":" in cleaned:
                after_colon = cleaned.split(":", 1)[1].strip()
                if len(after_colon) >= 18:
                    cleaned = after_colon
            cleaned = _strip_prefix(cleaned, r"^(?:the\s+)?(?:idea|belief|claim|myth)\s+that\s+")
            if cleaned:
                cleaned = cleaned[0].upper() + cleaned[1:]
                myth_bullets.append(cleaned)
                used_idx.add(idx)


    for idx, s in enumerate(sents):
        if idx in used_idx or rebuttal_re.match(s) or s.endswith("?"):
            continue
        if len(s) < 20:
            continue
        if len(fact_bullets) < 3:
            fact_bullets.append(s)
            used_idx.add(idx)

    if not mech_note and len(sents) >= 1:
        for idx in range(len(sents) - 1, -1, -1):
            if idx not in used_idx and not sents[idx].endswith("?") and len(sents[idx]) >= 22:
                mech_note = sents[idx]
                break

    if not myth_bullets and not myth_title and scene is not None:
        myth_title = str(getattr(scene, "chapter_title", "") or "").strip()
    if not fact_bullets and fact_title:
        fact_bullets = [fact_title]
        fact_title = ""

    myth_bullets = [b for b in myth_bullets if b.strip() and not b.strip().endswith("?")]
    if myth_title.strip().endswith("?"):
        myth_title = ""
    return {
        "myth_title": myth_title,
        "fact_title": fact_title,
        "myth_bullets": myth_bullets[:3],
        "fact_bullets": fact_bullets[:3],
        "mech_tag": mech_tag,
        "mech_note": mech_note,
    }


class InfographicEngine:
    """Renders clean, floating flat-vector data cards, comparisons, and flow diagrams."""

    def render_infographic_panel(
        self,
        scene: StoryboardScene,
        progress: float,
        panel_size: tuple[int, int] = (1220, 720),
    ) -> Image.Image:
        w, h = panel_size
        panel = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(panel, "RGBA")

        draw.rounded_rectangle([18, 22, w - 6, h - 6], radius=32, fill=(8, 12, 24, 120))
        draw.rounded_rectangle(
            [8, 10, w - 18, h - 18],
            radius=32,
            fill=(248, 250, 252, 244),
            outline=(203, 213, 225, 255),
            width=3,
        )
        draw.rounded_rectangle([44, 34, 220, 46], radius=6, fill=(59, 130, 246, 255))
        draw.rounded_rectangle([232, 34, 310, 46], radius=6, fill=(250, 204, 21, 255))

        labels = [str(lbl).strip() for lbl in scene.on_screen_text if str(lbl).strip()]

        tpl = scene.infographic_template
        if tpl == "animated_bar_or_line_chart":
            self._draw_animated_chart(draw, w, h, labels, progress, scene=scene)
        elif tpl == "myth_vs_fact_split":
            self._draw_myth_vs_fact(draw, w, h, labels, progress, scene=scene)
        elif tpl in ("process_flow_arrows", "step_by_step_timeline"):
            self._draw_process_flow(draw, w, h, labels, progress)
        else:
            self._draw_story_concept_cards(draw, w, h, labels, progress, scene=scene)

        return panel

    def _draw_animated_chart(
        self,
        draw: ImageDraw.ImageDraw,
        w: int,
        h: int,
        labels: List[str],
        progress: float,
        scene: Optional[StoryboardScene] = None,
    ) -> None:
        anim = min(1.0, max(0.05, progress * 1.8))

        if scene is not None:
            spec = extract_bar_chart_spec(scene)
        else:
            parsed_list = [p for p in (parse_numeric_metric(lbl) for lbl in labels) if p is not None and p["value"] > 0]
            groups = {p["unit_group"] for p in parsed_list}
            comparable = len(parsed_list) >= 2 and len(groups) == 1
            spec = {
                "comparable": comparable,
                "bars": parsed_list[:4] if comparable else [],
                "notes": [lbl for lbl in labels if parse_numeric_metric(lbl) is None] if comparable else labels[:4],
                "source": "",
            }

        source_label = spec.get("source", "")
        footer_reserve = 56 if source_label else 24

        if not spec["comparable"]:
            fallback_items = [lbl for lbl in labels if lbl.strip()]
            if not fallback_items and scene is not None and scene.chapter_title.strip():
                fallback_items = [scene.chapter_title.strip()]
            self._draw_story_concept_cards(draw, w, h - (28 if source_label else 0), fallback_items, progress, scene=scene)
            if source_label:
                draw_centered_wrapped(
                    draw, w // 2, h - 50, source_label, w - 120,
                    fill=(100, 116, 139, 255), max_lines=1, start_size=19, min_size=14, bold=False,
                )
            return

        bars = spec["bars"]
        notes = [n for n in spec["notes"] if n.strip()]
        if len(bars) == 2:
            _lo = min(b["value"] for b in bars)
            _hi = max(b["value"] for b in bars)
            if _lo > 0:
                _rtag = f"~1 : {_hi / _lo:.1f} Ratio"
                if _rtag not in notes:
                    notes.append(_rtag)
        palette = [(59, 130, 246, 255), (16, 185, 129, 255), (245, 158, 11, 255), (239, 68, 68, 255)]

        chart_top = 112
        if notes:
            pill_txt = f"  {_BULLET}  ".join(notes[:2])
            pill_font, pill_lines = fit_wrapped_text(draw, pill_txt, w - 180, max_lines=1, start_size=22, min_size=14, bold=True)
            if pill_lines:
                bb = draw.textbbox((0, 0), pill_lines[0], font=pill_font)
                pw = min(w - 110, (bb[2] - bb[0]) + 48)
                px0 = (w - pw) // 2
                draw.rounded_rectangle([px0, 66, px0 + pw, 108], radius=21, fill=(254, 243, 199, 255), outline=(245, 158, 11, 220), width=2)
                draw.text(
                    (w // 2 - (bb[2] - bb[0]) // 2 - bb[0], 87 - (bb[3] - bb[1]) // 2 - bb[1]),
                    pill_lines[0],
                    fill=(146, 64, 14, 255),
                    font=pill_font,
                )
            chart_top = 166

        chart_left = 72
        chart_right = w - 72
        chart_bottom = h - 102 - footer_reserve
        max_bar_h = max(140, chart_bottom - chart_top - 42)
        slot_w = (chart_right - chart_left) // len(bars)
        bar_w = min(170, max(88, int(slot_w * 0.56)))

        for g in range(1, 5):
            gy = int(chart_bottom - (max_bar_h * (g / 4.0)))
            draw.line([(chart_left, gy), (chart_right, gy)], fill=(226, 232, 240, 255), width=2)
        draw.line([(chart_left, chart_bottom), (chart_right, chart_bottom)], fill=(100, 116, 139, 255), width=4)

        max_val = max(b["value"] for b in bars)
        active_idx = -1
        if len(bars) >= 2 and progress >= 0.08:
            active_idx = min(len(bars) - 1, int(max(0.0, (progress - 0.08) / 0.92) * len(bars)))

        for idx, b in enumerate(bars):
            bx_center = chart_left + slot_w * idx + slot_w // 2
            ratio = max(0.06, min(1.0, b["value"] / max_val))
            is_act = (active_idx == idx)
            pop_h = 8 if (is_act and anim > 0.4) else 0
            target_h = int(max_bar_h * ratio * anim) + pop_h
            top_y = chart_bottom - target_h
            base_c = palette[idx % len(palette)]
            fill_c = base_c if (active_idx < 0 or is_act) else (base_c[0], base_c[1], base_c[2], 148)
            bx0, bx1 = bx_center - bar_w // 2, bx_center + bar_w // 2
            if is_act and target_h >= 24:
                draw.rounded_rectangle(
                    [bx0 - 5, top_y - 5, bx1 + 5, chart_bottom + 2],
                    radius=21, fill=(250, 204, 21, 55), outline=(250, 204, 21, 255), width=5,
                )
            draw.rounded_rectangle([bx0, top_y, bx1, chart_bottom], radius=18, fill=fill_c)

            val_text = b["display"]
            val_font, _ = fit_wrapped_text(draw, val_text, max(110, slot_w - 20), max_lines=1, start_size=36 if is_act else 32, min_size=18, bold=True)
            vbb = draw.textbbox((0, 0), val_text, font=val_font)
            vw = vbb[2] - vbb[0]
            vh = vbb[3] - vbb[1]
            vy = max(chart_top - 42, top_y - vh - 16)
            if is_act:
                draw.rounded_rectangle(
                    [bx_center - vw // 2 - 14, vy - 6, bx_center + vw // 2 + 14, vy + vh + 6],
                    radius=14, fill=(15, 23, 42, 240), outline=(250, 204, 21, 255), width=2,
                )
            draw.text(
                (bx_center - vw // 2 - vbb[0], vy - vbb[1]),
                val_text,
                fill=(250, 204, 21, 255) if is_act else (51, 65, 85, 215),
                font=val_font,
            )

            draw_centered_wrapped(
                draw,
                bx_center,
                chart_bottom + 16,
                b["label"],
                max(100, slot_w - 24),
                fill=(51, 65, 85, 255),
                max_lines=2,
                start_size=24,
                min_size=14,
                bold=True,
                line_gap=3,
            )

        if source_label:
            draw_centered_wrapped(
                draw, w // 2, h - 52, source_label, w - 110,
                fill=(100, 116, 139, 255), max_lines=1, start_size=19, min_size=13, bold=False,
            )

    def _draw_myth_vs_fact(
        self,
        draw: ImageDraw.ImageDraw,
        w: int,
        h: int,
        labels: List[str],
        progress: float,
        scene: Optional[StoryboardScene] = None,
    ) -> None:
        info = _extract_myth_fact_content(labels, scene)
        pad_x = 38
        gap = 26
        mid_x = w // 2
        card_top = 74
        has_mech = bool(info["mech_note"] or info["mech_tag"])
        card_bottom = h - 156 if has_mech else h - 52

        left_box = [pad_x, card_top, mid_x - gap // 2, card_bottom]
        right_box = [mid_x + gap // 2, card_top, w - pad_x, card_bottom]
        col_inner_w = (left_box[2] - left_box[0]) - 52

        draw.rounded_rectangle(left_box, radius=24, fill=(254, 226, 226, 255), outline=(248, 113, 113, 180), width=2)
        y_l = draw_left_wrapped(
            draw, left_box[0] + 26, card_top + 22, "COMMON MYTH", col_inner_w,
            fill=(185, 28, 28, 255), max_lines=1, start_size=30, min_size=20, bold=True,
        )
        if info["myth_title"]:
            y_l = draw_left_wrapped(
                draw, left_box[0] + 26, y_l + 8, info["myth_title"], col_inner_w,
                fill=(127, 29, 29, 255), max_lines=2, start_size=26, min_size=18, bold=True,
            )
        y_l += 10
        draw.line([(left_box[0] + 26, y_l), (left_box[2] - 26, y_l)], fill=(239, 68, 68, 110), width=2)
        y_l += 16

        if info["myth_bullets"]:
            avail_h = max(80, card_bottom - y_l - 18)
            per_slot = avail_h // max(1, len(info["myth_bullets"]))
            for idx, bt in enumerate(info["myth_bullets"]):
                if progress < idx * 0.08:
                    continue
                draw.ellipse([left_box[0] + 28, y_l + 8, left_box[0] + 38, y_l + 18], fill=(185, 28, 28, 255))
                next_y = draw_left_wrapped(
                    draw, left_box[0] + 50, y_l, bt, col_inner_w - 24,
                    fill=(127, 29, 29, 255), max_lines=4, start_size=21, min_size=14, bold=False, line_gap=4,
                )
                y_l = max(next_y + 12, y_l + min(per_slot, 96))

        if progress > 0.14:
            draw.rounded_rectangle(right_box, radius=24, fill=(209, 250, 229, 255), outline=(52, 211, 153, 180), width=2)
            y_r = draw_left_wrapped(
                draw, right_box[0] + 26, card_top + 22, "WHAT REALLY HAPPENS", col_inner_w,
                fill=(4, 120, 87, 255), max_lines=1, start_size=30, min_size=18, bold=True,
            )
            if info["fact_title"]:
                y_r = draw_left_wrapped(
                    draw, right_box[0] + 26, y_r + 8, info["fact_title"], col_inner_w,
                    fill=(6, 95, 70, 255), max_lines=2, start_size=26, min_size=18, bold=True,
                )
            y_r += 10
            draw.line([(right_box[0] + 26, y_r), (right_box[2] - 26, y_r)], fill=(16, 185, 129, 120), width=2)
            y_r += 16

            if info["fact_bullets"]:
                avail_h = max(80, card_bottom - y_r - 18)
                per_slot = avail_h // max(1, len(info["fact_bullets"]))
                for idx, bt in enumerate(info["fact_bullets"]):
                    if progress < 0.16 + idx * 0.08:
                        continue
                    draw.ellipse([right_box[0] + 28, y_r + 8, right_box[0] + 38, y_r + 18], fill=(4, 120, 87, 255))
                    next_y = draw_left_wrapped(
                        draw, right_box[0] + 50, y_r, bt, col_inner_w - 24,
                        fill=(6, 95, 70, 255), max_lines=4, start_size=21, min_size=14, bold=False, line_gap=4,
                    )
                    y_r = max(next_y + 12, y_r + min(per_slot, 86))

        if has_mech and progress > 0.25:
            mech_top = h - 138
            mech_bottom = h - 38
            draw.rounded_rectangle(
                [pad_x, mech_top, w - pad_x, mech_bottom],
                radius=20,
                fill=(239, 246, 255, 255),
                outline=(59, 130, 246, 160),
                width=2,
            )
            tag = f"MECHANISM  {_BULLET}  {info['mech_tag'].upper()}" if info["mech_tag"] else "MECHANISM"
            y_m = draw_left_wrapped(
                draw, pad_x + 24, mech_top + 12, tag, w - pad_x * 2 - 48,
                fill=(29, 78, 216, 255), max_lines=1, start_size=18, min_size=14, bold=True,
            )
            if info["mech_note"]:
                draw_left_wrapped(
                    draw, pad_x + 24, y_m + 6, info["mech_note"], w - pad_x * 2 - 48,
                    fill=(30, 41, 59, 255), max_lines=2, start_size=19, min_size=13, bold=False, line_gap=3,
                )

    def _draw_process_flow(
        self, draw: ImageDraw.ImageDraw, w: int, h: int, labels: List[str], progress: float
    ) -> None:
        steps = [lbl.strip() for lbl in labels if lbl.strip()][:3]
        if not steps:
            return

        node_colors = [(59, 130, 246, 255), (139, 92, 246, 255), (16, 185, 129, 255)]
        margin_x = 46
        step_w = (w - margin_x * 2) // len(steps)
        node_r = 58 if len(steps) >= 3 else 64
        cy = h // 2 - 12
        num_font = load_ui_font(38, bold=True)

        for idx, label in enumerate(steps):
            if progress < idx * 0.22:
                continue
            cx = margin_x + step_w * idx + step_w // 2
            col = node_colors[idx % len(node_colors)]

            if idx < len(steps) - 1:
                next_cx = margin_x + step_w * (idx + 1) + step_w // 2
                draw.line([(cx + node_r + 8, cy), (next_cx - node_r - 12, cy)], fill=(148, 163, 184, 255), width=8)
                draw.polygon(
                    [(next_cx - node_r - 8, cy), (next_cx - node_r - 32, cy - 16), (next_cx - node_r - 32, cy + 16)],
                    fill=(148, 163, 184, 255),
                )

            draw.ellipse([cx - node_r, cy - node_r, cx + node_r, cy + node_r], fill=col)
            num_txt = str(idx + 1)
            nbb = draw.textbbox((0, 0), num_txt, font=num_font)
            draw.text(
                (cx - (nbb[2] - nbb[0]) // 2 - nbb[0], cy - (nbb[3] - nbb[1]) // 2 - nbb[1]),
                num_txt,
                fill=(255, 255, 255, 255),
                font=num_font,
            )

            draw_centered_wrapped(
                draw,
                cx,
                cy + node_r + 24,
                label,
                max(110, step_w - 22),
                fill=(30, 41, 59, 255),
                max_lines=2,
                start_size=24,
                min_size=14,
                bold=True,
                line_gap=4,
            )

    def _draw_led_bulb_icon(self, draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float = 1.0) -> None:
        r = int(28 * scale)
        draw.ellipse([cx - int(r * 1.65), cy - int(r * 1.65), cx + int(r * 1.65), cy + int(r * 1.65)], fill=(254, 240, 138, 120))
        for ang_deg in (-140, -90, -40, 0, 180):
            import math
            ang = math.radians(ang_deg)
            x0, y0 = cx + int(math.cos(ang) * (r + 8)), cy - 6 + int(math.sin(ang) * (r + 8))
            x1, y1 = cx + int(math.cos(ang) * (r + 20)), cy - 6 + int(math.sin(ang) * (r + 20))
            draw.line([(x0, y0), (x1, y1)], fill=(245, 158, 11, 235), width=4)
        draw.ellipse([cx - r, cy - r - 6, cx + r, cy + r - 6], fill=(254, 249, 195, 255), outline=(217, 119, 6, 255), width=3)
        draw.rounded_rectangle([cx - int(15 * scale), cy + r - 12, cx + int(15 * scale), cy + r + 8], radius=5, fill=(148, 163, 184, 255), outline=(51, 65, 85, 255), width=2)
        draw.rounded_rectangle([cx - int(11 * scale), cy + r + 8, cx + int(11 * scale), cy + r + 18], radius=4, fill=(100, 116, 139, 255))
        draw.line([(cx - 8, cy - 2), (cx - 4, cy + 10), (cx + 4, cy + 10), (cx + 8, cy - 2)], fill=(217, 119, 6, 255), width=3)

    def _draw_comparison_strip(
        self, draw: ImageDraw.ImageDraw, w: int, y_top: int, y_bot: int, cfg: dict
    ) -> None:
        pad = 46
        x0, x1 = pad, w - pad
        mid = (x0 + x1) // 2
        draw.rounded_rectangle([x0, y_top, x1, y_bot], radius=22, fill=(239, 246, 255, 255), outline=(59, 130, 246, 180), width=2)

        left_x0, left_x1 = x0 + 22, mid - 40
        right_x0, right_x1 = mid + 40, x1 - 22
        cy = (y_top + y_bot) // 2
        strip_h = y_bot - y_top

        # Left side: 12-25 W meter + ~3 lb Brain badge
        left_title = str(cfg.get("left_title") or "BRAIN POWER DEMAND")
        range_label = str(cfg.get("range_label") or f"12{_EN_DASH}25 W")
        badge_text = str(cfg.get("badge") or "~3 lb Brain")
        lo_w = float(cfg.get("range_lo", 12.0))
        hi_w = float(cfg.get("range_hi", 25.0))
        max_w = float(cfg.get("scale_max", 40.0))

        draw_left_wrapped(draw, left_x0, y_top + 18, left_title, left_x1 - left_x0, fill=(29, 78, 216, 255), max_lines=1, start_size=18, min_size=13, bold=True)
        bar_y0 = y_top + max(56, int(strip_h * 0.34))
        bar_y1 = bar_y0 + 28
        draw.rounded_rectangle([left_x0, bar_y0, left_x1, bar_y1], radius=14, fill=(203, 213, 225, 255))
        bw = left_x1 - left_x0
        sx0 = left_x0 + int(bw * max(0.0, min(1.0, lo_w / max_w)))
        sx1 = left_x0 + int(bw * max(0.0, min(1.0, hi_w / max_w)))
        draw.rounded_rectangle([sx0, bar_y0, max(sx0 + 18, sx1), bar_y1], radius=14, fill=(16, 185, 129, 255))
        mid_mx = (sx0 + sx1) // 2
        draw.line([(mid_mx, bar_y0 - 6), (mid_mx, bar_y1 + 6)], fill=(15, 23, 42, 255), width=4)

        lbl_y = bar_y1 + 12
        draw_left_wrapped(draw, left_x0, lbl_y, "0 W", 60, fill=(100, 116, 139, 255), max_lines=1, start_size=14, min_size=12, bold=True)
        draw_centered_wrapped(draw, mid_mx, lbl_y, range_label, 140, fill=(4, 120, 87, 255), max_lines=1, start_size=22, min_size=14, bold=True)
        draw_centered_wrapped(draw, left_x1 - 24, lbl_y, f"{int(max_w)} W", 64, fill=(100, 116, 139, 255), max_lines=1, start_size=14, min_size=12, bold=True)

        # Brain weight pill badge
        bp_y0 = min(y_bot - 56, lbl_y + 38)
        bp_w = min(210, left_x1 - left_x0)
        draw.rounded_rectangle([left_x0, bp_y0, left_x0 + bp_w, bp_y0 + 38], radius=19, fill=(15, 23, 42, 240))
        draw_centered_wrapped(draw, left_x0 + bp_w // 2, bp_y0 + 9, badge_text, bp_w - 20, fill=(250, 204, 21, 255), max_lines=1, start_size=18, min_size=13, bold=True)

        # Center VS badge
        draw.ellipse([mid - 26, cy - 26, mid + 26, cy + 26], fill=(30, 41, 59, 255), outline=(255, 255, 255, 255), width=3)
        draw_centered_wrapped(draw, mid, cy - 11, "VS", 44, fill=(250, 204, 21, 255), max_lines=1, start_size=19, min_size=14, bold=True)

        # Right side: low-power LED bulb icon + caption
        right_cx = (right_x0 + right_x1) // 2
        right_title = str(cfg.get("right_title") or "LOW-POWER LED BULB")
        right_sub = str(cfg.get("right_sub") or f"Roughly 12{_EN_DASH}25 W continuous")
        draw_centered_wrapped(draw, right_cx, y_top + 18, right_title, right_x1 - right_x0, fill=(146, 64, 14, 255), max_lines=1, start_size=18, min_size=13, bold=True)
        self._draw_led_bulb_icon(draw, right_cx, y_top + int(strip_h * 0.48), scale=1.0)
        draw_centered_wrapped(draw, right_cx, y_bot - 48, right_sub, right_x1 - right_x0 - 12, fill=(51, 65, 85, 255), max_lines=2, start_size=18, min_size=13, bold=True)

    def _build_card_chip_subtext(self, label: str, narration: str, is_brain_power: bool) -> Tuple[str, str]:
        low = label.lower()
        if ":" in label:
            left, right = label.split(":", 1)
            return left.strip(), right.strip()
        if is_brain_power:
            if "watt" in low or "power" in low:
                return f"12{_EN_DASH}25 W", "Peak & resting brain demand (avg ~20 W)"
            if "neuron" in low:
                chip = "86B NEURONS" if "86" in narration else "BILLIONS"
                return chip, "Massive parallel signaling on a tiny energy budget"
            if "efficien" in low or "compute" in low:
                return "ULTRA-LOW", "Far higher efficiency per operation than silicon"
        return "", label

    def _draw_story_concept_cards(
        self,
        draw: ImageDraw.ImageDraw,
        w: int,
        h: int,
        labels: List[str],
        progress: float,
        scene: Optional[StoryboardScene] = None,
    ) -> None:
        items = [lbl.strip() for lbl in labels if lbl.strip()][:4]
        if not items:
            return
        narration = str(getattr(scene, "narration_segment", "") or "") if scene is not None else ""
        comp_cfg = getattr(scene, "comparison_strip", None) if scene is not None else None
        headline = str(getattr(scene, "headline", "") or "").strip() if scene is not None else ""
        key_metric = str(getattr(scene, "key_metric", "") or "").strip() if scene is not None else ""

        blob = " ".join(items).lower()
        is_brain_power = ("watt" in blob) and any(k in blob for k in ("neuron", "compute", "efficien", "brain"))
        show_strip = isinstance(comp_cfg, dict) or is_brain_power
        if show_strip and not isinstance(comp_cfg, dict):
            comp_cfg = {
                "left_title": "BRAIN POWER DEMAND",
                "range_label": f"12{_EN_DASH}25 W",
                "badge": "~3 lb Brain",
                "right_title": "LOW-POWER LED BULB",
                "right_sub": f"Comparable to 12{_EN_DASH}25 W continuous",
                "range_lo": 12.0,
                "range_hi": 25.0,
                "scale_max": 40.0,
            }

        y_pos = 70
        if headline or key_metric:
            hdr_txt = f"{headline}  {_BULLET}  {key_metric}" if (headline and key_metric) else (headline or key_metric)
            y_pos = draw_left_wrapped(draw, 54, y_pos, hdr_txt, w - 110, fill=(15, 23, 42, 255), max_lines=1, start_size=24, min_size=15, bold=True) + 12

        strip_reserve = 286 if show_strip else 36
        avail_h = max(210, (h - strip_reserve) - y_pos)
        gap = 16 if show_strip else 22
        card_h = min(124 if show_strip else 135, (avail_h - gap * (len(items) - 1)) // len(items))

        card_colors = [
            ((239, 246, 255, 255), (59, 130, 246, 255)),
            ((254, 249, 195, 255), (217, 119, 6, 255)),
            ((236, 253, 245, 255), (16, 185, 129, 255)),
            ((254, 226, 226, 255), (239, 68, 68, 255)),
        ]

        for idx, raw_text in enumerate(items):
            if progress < idx * 0.14:
                continue
            bg_c, badge_c = card_colors[idx % len(card_colors)]
            draw.rounded_rectangle([46, y_pos, w - 46, y_pos + card_h], radius=22, fill=bg_c, outline=(badge_c[0], badge_c[1], badge_c[2], 120), width=2)
            chip, sub = self._build_card_chip_subtext(raw_text, narration, is_brain_power)

            if chip:
                chip_w = min(230, max(140, (w - 140) // 3))
                cy0, cy1 = y_pos + 16, y_pos + card_h - 16
                draw.rounded_rectangle([66, cy0, 66 + chip_w, cy1], radius=16, fill=badge_c)
                draw_centered_wrapped(draw, 66 + chip_w // 2, (cy0 + cy1) // 2 - 12, chip, chip_w - 18, fill=(255, 255, 255, 255), max_lines=1, start_size=24, min_size=14, bold=True)
                tx = 66 + chip_w + 24
                tw_max = (w - 72) - tx
                title_y = y_pos + max(12, (card_h - 54) // 2)
                ny = draw_left_wrapped(draw, tx, title_y, raw_text, tw_max, fill=(15, 23, 42, 255), max_lines=1, start_size=24, min_size=15, bold=True)
                draw_left_wrapped(draw, tx, ny + 4, sub, tw_max, fill=(71, 85, 105, 255), max_lines=2, start_size=18, min_size=13, bold=False)
            else:
                badge_r = min(22, max(15, card_h // 5))
                b_cy = y_pos + card_h // 2
                draw.ellipse([78, b_cy - badge_r, 78 + badge_r * 2, b_cy + badge_r], fill=badge_c)
                font, lines = fit_wrapped_text(draw, raw_text, w - 220, max_lines=2, start_size=28, min_size=15, bold=True)
                lhs = [draw.textbbox((0, 0), ln, font=font)[3] - draw.textbbox((0, 0), ln, font=font)[1] for ln in lines]
                tot_h = sum(lhs) + max(0, len(lines) - 1) * 4
                ty = b_cy - tot_h // 2
                for ln, lh in zip(lines, lhs):
                    bb = draw.textbbox((0, 0), ln, font=font)
                    draw.text((146 - bb[0], ty - bb[1]), ln, fill=(15, 23, 42, 255), font=font)
                    ty += lh + 4

            y_pos += card_h + gap

        if show_strip and progress > 0.2:
            strip_y0 = max(y_pos + 10, h - 270)
            strip_y1 = h - 38
            if strip_y1 - strip_y0 >= 150:
                self._draw_comparison_strip(draw, w, strip_y0, strip_y1, comp_cfg)


_TIMES = chr(0x00D7)


def _normalize_mult_sign(text: str) -> str:
    return re.sub(r'\b([1-9][\d,\.]*)[xX]\b', lambda m: f'{m.group(1)}{_TIMES}', text)


def _infer_stage_source(scene: StoryboardScene) -> str:
    src = str(getattr(scene, 'source', '') or '').strip()
    if src:
        return src if src.lower().startswith('source:') else f'Source: {src}'
    narr = str(getattr(scene, 'narration_segment', '') or '').lower()
    if '2009' in narr and any(k in narr for k in ('japan', 'kyoto', 'tohoku')):
        return 'Source: 2009 Japan Study'
    return ''


def _infer_stage_metric_and_callouts(scene: StoryboardScene, prop_name: str) -> Tuple[str, List[dict]]:
    """Resolve non-empty metric pill & 2-3 staggered callout items from optional fields or storyboard text."""
    key_metric = str(getattr(scene, "key_metric", "") or "").strip()
    labels = [str(x).strip() for x in (getattr(scene, "on_screen_text", None) or []) if str(x).strip()]
    low_prop = (prop_name or "").lower()
    low_blob = " ".join([low_prop, str(getattr(scene, "chapter_title", "") or "").lower(), " ".join(labels).lower()])

    if not key_metric:
        if "stomach" in low_prop or "ph " in low_blob:
            key_metric = f"pH 1.5{_EN_DASH}3.5"
        elif "tadpole" in low_prop or "370m" in low_blob or "300" in low_blob:
            key_metric = "300M+ YEARS AGO"
        elif "nociceptor" in low_blob:
            key_metric = "0 NOCICEPTORS"
        elif "spine" in low_prop or "vertebra" in low_blob or "spinal" in low_blob:
            key_metric = "24 VERTEBRAE"
        elif "1,000" in low_blob or "glow" in low_blob or "bioluminesc" in low_blob:
            key_metric = f"1,000{_TIMES} DIMMER"
        elif "airway" in low_prop or "nasal" in low_blob:
            key_metric = "AUTONOMIC SHIFT"
        elif labels:
            key_metric = labels[0]

    raw_callouts = list(getattr(scene, "callouts", None) or [])
    items: List[dict] = []
    anchors_seq = [("left", "top"), ("right", "mid"), ("left", "bottom")]
    narr_low = str(getattr(scene, "narration_segment", "") or "").lower()
    key_metric = _normalize_mult_sign(key_metric)
    norm_labels = []
    for _l in labels:
        _l = _normalize_mult_sign(_l)
        if ("300" in narr_low or "three hundred" in narr_low) and "370" not in narr_low:
            _l = re.sub(r"\b370\s*M\+?\s*YEARS?\s*OLD\b", "300M+ YEARS AGO", _l, flags=re.IGNORECASE)
        norm_labels.append(_l)
    labels = norm_labels
    for idx, co in enumerate(raw_callouts):
        lbl = _normalize_mult_sign(str(co.get("label", "") if isinstance(co, dict) else co).strip())
        if ("300" in narr_low or "three hundred" in narr_low) and "370" not in narr_low:
            lbl = re.sub(r"\b370\s*M\+?\s*YEARS?\s*OLD\b", "300M+ YEARS AGO", lbl, flags=re.IGNORECASE)
        if not lbl:
            continue
        d_side, d_anc = anchors_seq[len(items) % len(anchors_seq)]
        side = str(co.get("side", d_side)).lower() if isinstance(co, dict) else d_side
        anc = str(co.get("anchor", d_anc)).lower() if isinstance(co, dict) else d_anc
        if side not in ("left", "right"):
            side = d_side
        if anc not in ("top", "mid", "bottom"):
            anc = d_anc
        items.append({"label": lbl, "side": side, "anchor": anc})
        if len(items) >= 3:
            break

    if not items:
        for lbl in labels:
            if len(items) >= 3:
                break
            if lbl.lower() == key_metric.lower() and len(labels) > 1:
                continue
            d_side, d_anc = anchors_seq[len(items) % len(anchors_seq)]
            items.append({"label": lbl, "side": d_side, "anchor": d_anc})

    return key_metric, items


def _draw_ph_mini_scale(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, progress: float) -> None:
    """Mini pH 0-14 bar highlighting stomach acid zone (1.5-3.5)."""
    draw.rounded_rectangle([x0, y0, x1, y1], radius=16, fill=(15, 23, 42, 228), outline=(148, 163, 184, 150), width=2)
    pad = 22
    bar_x0, bar_x1 = x0 + pad, x1 - pad
    bar_y0, bar_y1 = y0 + 40, y0 + 62
    bw = max(80, bar_x1 - bar_x0)

    stops = [
        (0.00, (239, 68, 68)),
        (0.22, (249, 115, 22)),
        (0.38, (250, 204, 21)),
        (0.50, (34, 197, 94)),
        (0.75, (59, 130, 246)),
        (1.00, (139, 92, 246)),
    ]
    segs = 28
    seg_w = bw / segs
    for i in range(segs):
        frac = (i + 0.5) / segs
        col = stops[-1][1]
        for j in range(len(stops) - 1):
            f0, c0 = stops[j]
            f1, c1 = stops[j + 1]
            if f0 <= frac <= f1:
                t = (frac - f0) / max(1e-6, f1 - f0)
                col = tuple(int(c0[k] + (c1[k] - c0[k]) * t) for k in range(3))
                break
        sx0 = int(bar_x0 + i * seg_w)
        sx1 = int(bar_x0 + (i + 1) * seg_w) + 1
        draw.rectangle([sx0, bar_y0, min(bar_x1, sx1), bar_y1], fill=col + (255,))

    # Highlight stomach acid zone pH 1.5 - 3.5
    hx0 = bar_x0 + int(bw * (1.5 / 14.0))
    hx1 = bar_x0 + int(bw * (3.5 / 14.0))
    pulse = 0.6 + 0.4 * abs(float(__import__("math").sin(progress * 6.28)))
    draw.rounded_rectangle([hx0 - 2, bar_y0 - 5, hx1 + 2, bar_y1 + 5], radius=6, outline=(254, 240, 138, int(200 + 55 * pulse)), width=4)

    draw_left_wrapped(draw, bar_x0, y0 + 12, f"STOMACH ACID SCALE  {_BULLET}  pH 0{_EN_DASH}14", bw, fill=(226, 232, 240, 255), max_lines=1, start_size=16, min_size=12, bold=True)
    draw_centered_wrapped(draw, (hx0 + hx1) // 2, bar_y1 + 9, f"pH 1.5{_EN_DASH}3.5", 130, fill=(254, 240, 138, 255), max_lines=1, start_size=17, min_size=12, bold=True)
    draw_left_wrapped(draw, bar_x0, bar_y1 + 10, "0 (Acid)", 90, fill=(248, 113, 113, 255), max_lines=1, start_size=13, min_size=11, bold=True)
    draw_centered_wrapped(draw, bar_x0 + bw // 2, bar_y1 + 10, "7 (Neutral)", 100, fill=(134, 239, 172, 255), max_lines=1, start_size=13, min_size=11, bold=True)
    draw_centered_wrapped(draw, bar_x1 - 44, bar_y1 + 10, "14 (Base)", 92, fill=(196, 181, 253, 255), max_lines=1, start_size=13, min_size=11, bold=True)


def render_annotated_prop_stage(
    canvas: Image.Image,
    scene: StoryboardScene,
    prop_path: Optional[Path],
    progress: float,
    t_seconds: float,
    stage_box: Tuple[int, int, int, int] = (540, 120, 1840, 910),
) -> None:
    """Render scaled center-right annotated prop stage with header, metric pill, staggered callouts, and domain widgets."""
    import math

    sx0, sy0, sx1, sy1 = stage_box
    sw, sh = max(320, sx1 - sx0), max(280, sy1 - sy0)
    overlay = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")

    prop_name = prop_path.stem.lower() if prop_path is not None else ""
    headline = str(getattr(scene, "headline", "") or getattr(scene, "chapter_title", "") or "").strip()
    key_metric, callouts = _infer_stage_metric_and_callouts(scene, prop_name)

    # 1. Header: chapter title + key metric pill badge
    header_h = 84
    if headline:
        title_max_w = int(sw * 0.64) if key_metric else sw - 40
        draw_left_wrapped(draw, 22, 16, headline, title_max_w, fill=(248, 250, 252, 255), max_lines=1, start_size=34, min_size=18, bold=True)
    if key_metric:
        pf, plines = fit_wrapped_text(draw, key_metric, int(sw * 0.34), max_lines=1, start_size=22, min_size=14, bold=True)
        if plines:
            pbb = draw.textbbox((0, 0), plines[0], font=pf)
            pw = min(int(sw * 0.36), (pbb[2] - pbb[0]) + 42)
            px1 = sw - 18
            px0 = px1 - pw
            draw.rounded_rectangle([px0, 12, px1, 58], radius=23, fill=(250, 204, 21, 255), outline=(15, 23, 42, 220), width=3)
            draw.text((px0 + (pw - (pbb[2] - pbb[0])) // 2 - pbb[0], 35 - (pbb[3] - pbb[1]) // 2 - pbb[1]), plines[0], fill=(15, 23, 42, 255), font=pf)
    draw.line([(22, header_h - 10), (sw - 22, header_h - 10)], fill=(148, 163, 184, 95), width=2)

    # 2. Prop center-right stage box (leaves left space for leader callouts)
    is_stomach = "stomach" in prop_name
    is_airway = "airway" in prop_name
    source_line = _infer_stage_source(scene)
    bottom_reserve = 122 if is_stomach else (96 if is_airway else 36)
    body_top = header_h + (28 if source_line else 10)
    body_bot = sh - bottom_reserve
    body_h = max(180, body_bot - body_top)

    prop_cx = int(sw * 0.56)
    prop_cy = body_top + body_h // 2 + int(math.sin(t_seconds * 2.2) * 5.0)
    prop_target_w = int(sw * 0.44)
    prop_target_h = int(body_h * 0.88)

    # Subtle spotlight glow + proportional floor shadow
    glow_r = min(prop_target_w, prop_target_h) // 2 + 26
    draw.ellipse([prop_cx - glow_r, prop_cy - glow_r, prop_cx + glow_r, prop_cy + glow_r], fill=(56, 189, 248, 30))
    sh_rx = int(prop_target_w * 0.34)
    sh_y = min(body_bot - 14, prop_cy + int(prop_target_h * 0.46))
    draw.ellipse([prop_cx - sh_rx, sh_y - 12, prop_cx + sh_rx, sh_y + 12], fill=(8, 12, 24, 90))

    actual_bbox = (prop_cx - 120, prop_cy - 100, prop_cx + 120, prop_cy + 100)
    if prop_path is not None and prop_path.exists():
        raw_prop = Image.open(prop_path).convert("RGBA")
        bb = raw_prop.getbbox()
        if bb:
            pad_c = 8
            crop_box = (max(0, bb[0] - pad_c), max(0, bb[1] - pad_c), min(raw_prop.width, bb[2] + pad_c), min(raw_prop.height, bb[3] + pad_c))
            raw_prop = raw_prop.crop(crop_box)
        sr = min(prop_target_w / max(1, raw_prop.width), prop_target_h / max(1, raw_prop.height))
        # Clamp upscale so crisp diagrams scale cleanly ~1.25-1.5x without excessive blur
        nw = max(24, int(round(raw_prop.width * min(sr, 2.2))))
        nh = max(24, int(round(raw_prop.height * min(sr, 2.2))))
        scaled = raw_prop.resize((nw, nh), Image.Resampling.LANCZOS)
        px0, py0 = prop_cx - nw // 2, prop_cy - nh // 2
        overlay.alpha_composite(scaled, dest=(max(0, px0), max(0, py0)))
        actual_bbox = (px0, py0, px0 + nw, py0 + nh)

    # 3. Staggered callout leader lines (never draw empty labels)
    anchor_y_map = {"top": 0.22, "mid": 0.50, "bottom": 0.78}
    pw_act = max(80, actual_bbox[2] - actual_bbox[0])
    ph_act = max(80, actual_bbox[3] - actual_bbox[1])
    for idx, co in enumerate(callouts):
        lbl = str(co.get("label", "")).strip()
        if not lbl or progress < idx * 0.22:
            continue
        side = co.get("side", "left")
        ay_frac = anchor_y_map.get(co.get("anchor", "mid"), 0.50)
        ay = int(actual_bbox[1] + ph_act * ay_frac)
        ax = (actual_bbox[0] + int(pw_act * 0.14)) if side == "left" else (actual_bbox[2] - int(pw_act * 0.14))

        box_w = min(295, max(195, int(sw * 0.25)))
        box_h = 66
        if side == "left":
            bx0 = 18
            bx1 = bx0 + box_w
            elbow_x = bx1 + 26
        else:
            bx1 = sw - 18
            bx0 = bx1 - box_w
            elbow_x = bx0 - 26
        by0 = max(body_top + 6, min(body_bot - box_h - 6, ay - box_h // 2))
        by1 = by0 + box_h
        bcy = (by0 + by1) // 2

        line_col = (250, 204, 21, 235) if idx == 0 else ((56, 189, 248, 235) if idx == 1 else (52, 211, 153, 235))
        start_x = bx1 if side == "left" else bx0
        draw.line([(start_x, bcy), (elbow_x, bcy), (ax, ay)], fill=line_col, width=4)
        draw.ellipse([ax - 8, ay - 8, ax + 8, ay + 8], fill=line_col, outline=(15, 23, 42, 255), width=3)

        draw.rounded_rectangle([bx0, by0, bx1, by1], radius=16, fill=(15, 23, 42, 236), outline=line_col, width=3)
        draw_left_wrapped(draw, bx0 + 16, by0 + 12, lbl, box_w - 32, fill=(248, 250, 252, 255), max_lines=2, start_size=19, min_size=13, bold=True, line_gap=2)

    # 4. Special domain widgets
    if is_stomach:
        _draw_ph_mini_scale(draw, 48, sh - 110, sw - 48, sh - 16, progress)
    elif is_airway:
        left_active = (progress < 0.50)
        mid = sw // 2
        gap = 20
        pill_y0, pill_y1 = sh - 80, sh - 22
        l_col = (239, 68, 68, 245) if left_active else (30, 41, 59, 175)
        r_col = (16, 185, 129, 245) if not left_active else (30, 41, 59, 175)
        l_out = (254, 202, 202, 255) if left_active else (100, 116, 139, 160)
        r_out = (167, 243, 208, 255) if not left_active else (100, 116, 139, 160)
        draw.rounded_rectangle([48, pill_y0, mid - gap // 2, pill_y1], radius=22, fill=l_col, outline=l_out, width=3)
        draw.rounded_rectangle([mid + gap // 2, pill_y0, sw - 48, pill_y1], radius=22, fill=r_col, outline=r_out, width=3)
        draw_centered_wrapped(draw, (48 + mid - gap // 2) // 2, pill_y0 + 16, "LEFT NOSTRIL: RESTING / SWOLLEN", mid - gap // 2 - 72, fill=(255, 255, 255, 255), max_lines=1, start_size=18, min_size=12, bold=True)
        draw_centered_wrapped(draw, (mid + gap // 2 + sw - 48) // 2, pill_y0 + 16, "RIGHT NOSTRIL: OPEN / AIRFLOW", sw - 48 - (mid + gap // 2) - 24, fill=(255, 255, 255, 255), max_lines=1, start_size=18, min_size=12, bold=True)

    if source_line:
        sy_txt = header_h - 2
        draw_left_wrapped(
            draw, 24, sy_txt, source_line, sw - 48,
            fill=(226, 232, 240, 245), max_lines=1, start_size=16, min_size=12, bold=False,
        )

    if canvas.mode == "RGBA":
        canvas.alpha_composite(overlay, dest=(sx0, sy0))
    else:
        canvas.paste(overlay, (sx0, sy0), overlay)
