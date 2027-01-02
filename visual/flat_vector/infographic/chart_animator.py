from __future__ import annotations

from typing import List, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

from visual.flat_vector.animation.easing import apply_easing


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in ("C:/Windows/Fonts/arialbd.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


class ChartAnimator:
    """Renders deterministic animated flat-vector charts and progress indicators."""

    def render_bar_chart(
        self,
        size: Tuple[int, int],
        labels: Sequence[str],
        values: Sequence[float],
        progress: float = 1.0,
        title: str = "",
        bar_color: Tuple[int, int, int, int] = (56, 189, 248, 255),
        bg_color: Tuple[int, int, int, int] = (15, 23, 42, 210),
    ) -> Image.Image:
        w, h = size
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle([0, 0, w - 1, h - 1], radius=24, fill=bg_color)

        font_title = _load_font(max(18, h // 12))
        font_label = _load_font(max(14, h // 18))

        pad_x = 48
        top_y = 64 if title else 36
        bottom_y = h - 56
        if title:
            draw.text((pad_x, 20), title, font=font_title, fill=(248, 250, 252, 255))

        if not values:
            return img

        p = apply_easing(progress, "ease_out_back")
        max_val = max(1e-6, max(values))
        count = len(values)
        avail_w = w - pad_x * 2
        slot_w = avail_w / max(1, count)
        bar_w = max(16, int(slot_w * 0.58))
        chart_h = max(40, bottom_y - top_y)

        for i, val in enumerate(values):
            frac = max(0.0, float(val) / max_val) * max(0.0, p)
            bh = int(chart_h * min(1.05, frac))
            cx = int(pad_x + i * slot_w + slot_w / 2)
            x0 = cx - bar_w // 2
            x1 = cx + bar_w // 2
            y1 = bottom_y
            y0 = max(top_y, y1 - bh)
            draw.rounded_rectangle([x0, y0, x1, y1], radius=10, fill=bar_color)

            label = labels[i] if i < len(labels) else str(i + 1)
            lb = draw.textbbox((0, 0), label, font=font_label)
            draw.text((cx - (lb[2] - lb[0]) // 2, bottom_y + 12), label, font=font_label, fill=(226, 232, 240, 255))

        return img

    def render_progress_ring(
        self,
        size: int,
        value: float,
        max_value: float = 100.0,
        progress: float = 1.0,
        color: Tuple[int, int, int, int] = (250, 204, 21, 255),
        track_color: Tuple[int, int, int, int] = (51, 65, 85, 220),
    ) -> Image.Image:
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        pad = max(12, size // 10)
        width = max(10, size // 11)
        box = [pad, pad, size - pad, size - pad]

        draw.arc(box, start=0, end=360, fill=track_color, width=width)
        target_ratio = max(0.0, min(1.0, float(value) / max(1e-6, float(max_value))))
        sweep = 360.0 * target_ratio * apply_easing(progress, "ease_out")
        if sweep > 1.0:
            draw.arc(box, start=-90, end=-90 + sweep, fill=color, width=width)

        font = _load_font(max(18, size // 5))
        pct_text = f"{int(round(target_ratio * 100 * max(0.0, min(1.0, progress))))}%"
        tb = draw.textbbox((0, 0), pct_text, font=font)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        draw.text(((size - tw) // 2, (size - th) // 2 - 2), pct_text, font=font, fill=(255, 255, 255, 255))
        return img


    def render_data_card_panel(
        self,
        title: str,
        items: list,
        source: str = "",
        size: tuple = (760, 440),
        progress: float = 1.0,
    ) -> Image.Image:
        """Render real-value data_card panel (no dummy percentages)."""
        w, h = size
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img, "RGBA")
        d.rounded_rectangle([0, 0, w - 1, h - 1], radius=24, fill=(15, 23, 42, 232), outline=(56, 189, 248, 120), width=3)
        f_title = _load_font(26)
        f_val = _load_font(38)
        f_lbl = _load_font(19)
        f_src = _load_font(15)
        d.text((28, 22), str(title or "KEY DATA")[:36], fill=(226, 232, 240, 255), font=f_title)
        y = 82
        p_cl = max(0.0, min(1.0, float(progress)))
        for idx, it in enumerate((items or [])[:3]):
            val = str(it.get("value", ""))
            lbl = str(it.get("label", ""))[:40]
            col = ((56, 189, 248, 255), (52, 211, 153, 255), (251, 191, 36, 255))[idx % 3]
            d.rounded_rectangle([26, y, w - 26, y + 92], radius=16, fill=(30, 41, 59, 210), outline=(col[0], col[1], col[2], 140), width=2)
            d.text((46, y + 12), val, fill=col, font=f_val)
            d.text((46, y + 58), lbl, fill=(203, 213, 225, 245), font=f_lbl)
            if str(it.get("card_type", "kpi")) == "bar" and it.get("pct") is not None:
                _pct = max(0.05, min(1.0, float(it.get("pct", 0)) / 100.0))
                bw = int((w - 110) * _pct * max(0.25, p_cl))
                d.rounded_rectangle([46, y + 82, w - 64, y + 89], radius=3, fill=(51, 65, 85, 220))
                d.rounded_rectangle([46, y + 82, 46 + max(18, bw), y + 89], radius=3, fill=col)
            y += 106
        if source:
            d.text((28, h - 32), str(source)[:64], fill=(148, 163, 184, 235), font=f_src)
        return img
