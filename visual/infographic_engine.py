"""Modern flat-vector infographic and data visualization engine without school-slide chapter headers."""

import math
from typing import List, Optional
from PIL import Image, ImageDraw, ImageFont

from ai.storyboard_generator import StoryboardScene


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

        # Soft drop shadow + clean rounded glass card
        draw.rounded_rectangle(
            [18, 22, w - 6, h - 6],
            radius=32,
            fill=(8, 12, 24, 120),
        )
        draw.rounded_rectangle(
            [8, 10, w - 18, h - 18],
            radius=32,
            fill=(248, 250, 252, 244),
            outline=(203, 213, 225, 255),
            width=3,
        )

        # Top decorative color bar (without school-presentation chapter title text)
        draw.rounded_rectangle(
            [44, 34, 220, 46],
            radius=6,
            fill=(59, 130, 246, 255),
        )
        draw.rounded_rectangle(
            [232, 34, 310, 46],
            radius=6,
            fill=(250, 204, 21, 255),
        )

        labels = [lbl.strip() for lbl in scene.on_screen_text if lbl.strip()]
        if not labels:
            labels = ["Stimulus", "Signal", "Response"]

        tpl = scene.infographic_template
        if tpl == "animated_bar_or_line_chart":
            self._draw_animated_chart(draw, w, h, labels, progress)
        elif tpl == "myth_vs_fact_split":
            self._draw_myth_vs_fact(draw, w, h, labels, progress)
        elif tpl in ("process_flow_arrows", "step_by_step_timeline"):
            self._draw_process_flow(draw, w, h, labels, progress)
        else:
            self._draw_story_concept_cards(draw, w, h, labels, progress)

        return panel

    def _draw_animated_chart(
        self, draw: ImageDraw.ImageDraw, w: int, h: int, labels: List[str], progress: float
    ) -> None:
        anim = min(1.0, progress * 1.8)
        items = labels[:4]
        while len(items) < 3:
            items.append(f"Factor {len(items) + 1}")

        palette = [(59, 130, 246, 255), (16, 185, 129, 255), (245, 158, 11, 255), (239, 68, 68, 255)]
        ratios = [0.42, 0.88, 0.65, 0.94]

        chart_left = 90
        chart_bottom = h - 115
        max_bar_h = h - 240
        slot_w = (w - 180) // len(items)
        bar_w = min(140, int(slot_w * 0.56))

        # Horizontal grid lines
        for g in range(1, 5):
            gy = int(chart_bottom - (max_bar_h * (g / 4.0)))
            draw.line([(chart_left, gy), (w - 90, gy)], fill=(226, 232, 240, 255), width=2)

        draw.line([(chart_left, chart_bottom), (w - 90, chart_bottom)], fill=(100, 116, 139, 255), width=4)

        lbl_font = load_ui_font(26, bold=True)
        val_font = load_ui_font(28, bold=True)

        for idx, text in enumerate(items):
            bx_center = chart_left + slot_w * idx + slot_w // 2
            target_h = int(max_bar_h * ratios[idx % len(ratios)] * anim)
            top_y = chart_bottom - target_h
            col = palette[idx % len(palette)]

            draw.rounded_rectangle(
                [bx_center - bar_w // 2, top_y, bx_center + bar_w // 2, chart_bottom],
                radius=18,
                fill=col,
            )
            pct_text = f"{int(ratios[idx % len(ratios)] * 100 * anim)}%"
            draw.text((bx_center - 32, top_y - 42), pct_text, fill=(30, 41, 59, 255), font=val_font)

            short_lbl = text[:18]
            draw.text(
                (bx_center - len(short_lbl) * 7, chart_bottom + 20),
                short_lbl,
                fill=(51, 65, 85, 255),
                font=lbl_font,
            )

    def _draw_myth_vs_fact(
        self, draw: ImageDraw.ImageDraw, w: int, h: int, labels: List[str], progress: float
    ) -> None:
        mid_x = w // 2
        head_font = load_ui_font(34, bold=True)
        body_font = load_ui_font(28, bold=True)

        # Left Card: MYTH
        draw.rounded_rectangle([54, 85, mid_x - 24, h - 65], radius=24, fill=(254, 226, 226, 255))
        draw.text((88, 112), "COMMON MYTH", fill=(185, 28, 28, 255), font=head_font)
        myth_txt = labels[0][:34] if len(labels) > 0 else "Brain actually freezes"
        draw.text((88, 185), myth_txt, fill=(127, 29, 29, 255), font=body_font)

        # Right Card: SCIENCE FACT
        if progress > 0.18:
            draw.rounded_rectangle([mid_x + 24, 85, w - 54, h - 65], radius=24, fill=(209, 250, 229, 255))
            draw.text((mid_x + 58, 112), "WHAT REALLY HAPPENS", fill=(4, 120, 87, 255), font=head_font)
            fact_txt = labels[1][:34] if len(labels) > 1 else "Trigeminal nerve reflex"
            draw.text((mid_x + 58, 185), fact_txt, fill=(6, 95, 70, 255), font=body_font)

    def _draw_process_flow(
        self, draw: ImageDraw.ImageDraw, w: int, h: int, labels: List[str], progress: float
    ) -> None:
        steps = labels[:3]
        while len(steps) < 3:
            steps.append(f"Step {len(steps) + 1}")

        node_colors = [(59, 130, 246, 255), (139, 92, 246, 255), (16, 185, 129, 255)]
        step_w = (w - 180) // 3
        cy = h // 2 + 10
        num_font = load_ui_font(36, bold=True)
        txt_font = load_ui_font(26, bold=True)

        for idx, label in enumerate(steps):
            if progress < idx * 0.22:
                continue
            cx = 90 + step_w * idx + step_w // 2
            col = node_colors[idx % len(node_colors)]

            # Connector arrow to next node
            if idx < len(steps) - 1:
                next_cx = 90 + step_w * (idx + 1) + step_w // 2
                draw.line([(cx + 68, cy), (next_cx - 68, cy)], fill=(148, 163, 184, 255), width=8)
                draw.polygon(
                    [(next_cx - 68, cy), (next_cx - 92, cy - 16), (next_cx - 92, cy + 16)],
                    fill=(148, 163, 184, 255),
                )

            draw.ellipse([cx - 62, cy - 62, cx + 62, cy + 62], fill=col)
            draw.text((cx - 12, cy - 22), str(idx + 1), fill=(255, 255, 255, 255), font=num_font)

            clean_lbl = label[:22]
            draw.text(
                (cx - len(clean_lbl) * 7, cy + 88),
                clean_lbl,
                fill=(30, 41, 59, 255),
                font=txt_font,
            )

    def _draw_story_concept_cards(
        self, draw: ImageDraw.ImageDraw, w: int, h: int, labels: List[str], progress: float
    ) -> None:
        items = labels[:3]
        card_colors = [
            ((239, 246, 255, 255), (59, 130, 246, 255)),
            ((254, 249, 195, 255), (234, 179, 8, 255)),
            ((236, 253, 245, 255), (16, 185, 129, 255)),
        ]
        txt_font = load_ui_font(32, bold=True)
        y_pos = 110
        for idx, text in enumerate(items):
            if progress < idx * 0.18:
                continue
            bg_c, badge_c = card_colors[idx % len(card_colors)]
            draw.rounded_rectangle([58, y_pos, w - 68, y_pos + 135], radius=24, fill=bg_c)
            draw.ellipse([86, y_pos + 42, 136, y_pos + 92], fill=badge_c)
            draw.text((164, y_pos + 46), text[:38], fill=(15, 23, 42, 255), font=txt_font)
            y_pos += 165