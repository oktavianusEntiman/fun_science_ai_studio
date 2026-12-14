"""Programmatic animated science diagrams, charts, particle flows, and split comparisons."""

import io
import math
from typing import List, Tuple
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ai.storyboard_generator import StoryboardScene


def load_ui_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load clean system sans-serif font on Windows/Linux/macOS with safe fallback."""
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


class InfographicEngine:
    """Generates animated scientific visuals matched to storyboard template types."""

    def render_infographic_panel(
        self,
        scene: StoryboardScene,
        progress: float,
        panel_size: Tuple[int, int] = (1080, 680),
    ) -> Image.Image:
        """Render an RGBA infographic card at normalized progress in [0.0, 1.0]."""
        w, h = panel_size
        panel = Image.new("RGBA", (w, h), (15, 23, 42, 225))
        draw = ImageDraw.Draw(panel)

        # Card border & subtle header bar
        draw.rounded_rectangle(
            [4, 4, w - 4, h - 4],
            radius=28,
            fill=(15, 23, 42, 230),
            outline=(56, 189, 248, 180),
            width=3,
        )
        title_font = load_ui_font(32, bold=True)
        draw.text((38, 26), scene.chapter_title.upper(), fill=(56, 189, 248, 255), font=title_font)
        draw.line([(38, 74), (w - 38, 74)], fill=(51, 65, 85, 255), width=2)

        tpl = scene.infographic_template
        if tpl == "animated_bar_or_line_chart":
            chart_img = self._render_matplotlib_chart(scene, progress, (w - 76, h - 110))
            panel.alpha_composite(chart_img, (38, 90))
        elif tpl == "myth_vs_fact_split":
            self._draw_myth_vs_fact(draw, scene, progress, w, h)
        elif tpl == "particle_simulation":
            self._draw_particle_simulation(draw, scene, progress, w, h)
        elif tpl == "anatomy_callout_diagram":
            self._draw_anatomy_callout(draw, scene, progress, w, h)
        else:
            # Default: process_flow_arrows / step_by_step_timeline
            self._draw_process_steps(draw, scene, progress, w, h)

        return panel

    def _render_matplotlib_chart(
        self, scene: StoryboardScene, progress: float, size: Tuple[int, int]
    ) -> Image.Image:
        """Render a high-DPI dark-mode scientific curve/bar animation via Matplotlib."""
        w, h = size
        dpi = 100
        fig, ax = plt.subplots(figsize=(w / dpi, h / dpi), dpi=dpi)
        fig.patch.set_facecolor("#0F172A")
        ax.set_facecolor("#1E293B")

        x = np.linspace(0, 10, 120)
        # Smooth scientific response curve (e.g., vasoconstriction -> rapid vasodilation spike)
        y = 35 + 55 * np.exp(-((x - 4.2) ** 2) / 1.8) - 20 * np.exp(-((x - 1.8) ** 2) / 0.9)

        visible_count = max(2, int(len(x) * min(1.0, progress * 1.15)))
        ax.plot(x[:visible_count], y[:visible_count], color="#38BDF8", linewidth=4.0, label="Physiological Response")
        ax.fill_between(x[:visible_count], 0, y[:visible_count], color="#38BDF8", alpha=0.18)

        if visible_count > 10:
            ax.scatter(
                [x[visible_count - 1]],
                [y[visible_count - 1]],
                color="#FBBF24",
                s=110,
                zorder=5,
            )

        labels = scene.on_screen_text or ["Baseline", "Trigger Stimulus", "Peak Nerve Signal", "Recovery"]
        ax.set_title(labels[0], color="#F8FAFC", fontsize=15, fontweight="bold", pad=12)
        ax.set_xlabel("Time Progression (Seconds)", color="#94A3B8", fontsize=12)
        ax.set_ylabel("Relative Intensity (%)", color="#94A3B8", fontsize=12)
        ax.set_xlim(0, 10)
        ax.set_ylim(0, 105)
        ax.grid(True, linestyle="--", alpha=0.25, color="#94A3B8")
        ax.tick_params(colors="#CBD5E1")
        for spine in ax.spines.values():
            spine.set_color("#475569")

        buf = io.BytesIO()
        plt.tight_layout()
        fig.savefig(buf, format="png", dpi=dpi, facecolor=fig.get_facecolor())
        plt.close(fig)
        buf.seek(0)
        return Image.open(buf).convert("RGBA").resize((w, h), Image.Resampling.LANCZOS)

    def _draw_myth_vs_fact(
        self, draw: ImageDraw.ImageDraw, scene: StoryboardScene, progress: float, w: int, h: int
    ) -> None:
        header_f = load_ui_font(30, bold=True)
        body_f = load_ui_font(24, bold=False)
        mid_x = w // 2

        # Left panel: MYTH
        draw.rounded_rectangle([38, 105, mid_x - 18, h - 42], radius=20, fill=(127, 29, 29, 170), outline=(248, 113, 113, 255), width=3)
        draw.text((64, 128), "COMMON MYTH", fill=(254, 202, 202, 255), font=header_f)

        # Right panel: SCIENCE FACT (reveals progressively)
        fact_alpha = int(min(220, progress * 350))
        draw.rounded_rectangle([mid_x + 18, 105, w - 38, h - 42], radius=20, fill=(20, 83, 45, fact_alpha), outline=(74, 222, 128, 255), width=3)
        draw.text((mid_x + 44, 128), "SCIENTIFIC REALITY", fill=(187, 247, 208, 255), font=header_f)

        items = scene.on_screen_text or ["Popular assumption", "Verified mechanism"]
        myth_text = items[0]
        fact_text = items[1] if len(items) > 1 else scene.visual_description[:90]

        draw.text((64, 200), self._wrap_text(myth_text, 28), fill=(255, 255, 255, 255), font=body_f)
        if progress > 0.25:
            draw.text((mid_x + 44, 200), self._wrap_text(fact_text, 28), fill=(255, 255, 255, 255), font=body_f)

    def _draw_particle_simulation(
        self, draw: ImageDraw.ImageDraw, scene: StoryboardScene, progress: float, w: int, h: int
    ) -> None:
        """Draw animated signal/molecular particles flowing through a biological/physical conduit."""
        body_f = load_ui_font(24, bold=True)
        cy = h // 2 + 20
        # Conduit walls
        draw.rounded_rectangle([60, cy - 110, w - 60, cy + 110], radius=55, fill=(30, 41, 59, 220), outline=(56, 189, 248, 220), width=4)

        num_particles = 28
        for i in range(num_particles):
            phase = (progress * 2.2 + i / num_particles) % 1.0
            px = int(90 + phase * (w - 180))
            py = int(cy + math.sin(phase * 10.0 + i) * 62)
            radius = 10 + (i % 3) * 4
            color = (251, 191, 36, 235) if i % 2 == 0 else (56, 189, 248, 235)
            draw.ellipse([px - radius, py - radius, px + radius, py + radius], fill=color)

        caption = (scene.on_screen_text[0] if scene.on_screen_text else "Active Signal & Energy Transfer")
        draw.text((70, 105), caption, fill=(248, 250, 252, 255), font=body_f)

    def _draw_anatomy_callout(
        self, draw: ImageDraw.ImageDraw, scene: StoryboardScene, progress: float, w: int, h: int
    ) -> None:
        """Draw concentric schematic cross-section with animated callout pins."""
        label_f = load_ui_font(24, bold=True)
        cx, cy = int(w * 0.36), int(h * 0.54)
        pulse = int(math.sin(progress * math.pi * 6) * 8)

        # Stylized multi-layer anatomical / structural rings
        radii_colors = [
            (175 + pulse, (30, 58, 138, 220)),
            (125, (37, 99, 235, 235)),
            (72, (245, 158, 11, 240)),
        ]
        for r, col in radii_colors:
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col, outline=(224, 242, 254, 255), width=3)

        callouts = scene.on_screen_text or ["Primary Receptor", "Signal Pathway", "Central Response"]
        for idx, text in enumerate(callouts[:3]):
            threshold = idx * 0.25
            if progress < threshold:
                continue
            target_y = 160 + idx * 155
            pin_x = cx + 60 - idx * 25
            pin_y = cy - 70 + idx * 70
            line_end_x = int(w * 0.62)
            draw.line([(pin_x, pin_y), (line_end_x, target_y)], fill=(251, 191, 36, 255), width=4)
            draw.ellipse([pin_x - 8, pin_y - 8, pin_x + 8, pin_y + 8], fill=(251, 191, 36, 255))
            draw.rounded_rectangle([line_end_x, target_y - 28, w - 45, target_y + 32], radius=12, fill=(30, 41, 59, 245), outline=(56, 189, 248, 220), width=2)
            draw.text((line_end_x + 18, target_y - 14), text[:34], fill=(248, 250, 252, 255), font=label_f)

    def _draw_process_steps(
        self, draw: ImageDraw.ImageDraw, scene: StoryboardScene, progress: float, w: int, h: int
    ) -> None:
        """Draw 3-stage sequential cause-and-effect cards with animated connecting arrows."""
        step_f = load_ui_font(24, bold=True)
        num_f = load_ui_font(28, bold=True)
        steps = scene.on_screen_text or [
            "1. Initial Stimulus",
            "2. Rapid Biological Reaction",
            "3. Observable Result",
        ]
        display_steps = (steps + ["Key Mechanism", "Final Outcome"])[:3]
        box_w = (w - 160) // 3
        top_y = 185
        box_h = 330

        for idx, label in enumerate(display_steps):
            if progress < idx * 0.25:
                continue
            bx = 50 + idx * (box_w + 30)
            active = int(progress * 3) == idx
            border = (251, 191, 36, 255) if active else (56, 189, 248, 220)
            draw.rounded_rectangle(
                [bx, top_y, bx + box_w, top_y + box_h],
                radius=22,
                fill=(30, 41, 59, 240),
                outline=border,
                width=4 if active else 2,
            )
            draw.ellipse([bx + 24, top_y + 24, bx + 76, top_y + 76], fill=(37, 99, 235, 255))
            draw.text((bx + 41, top_y + 33), str(idx + 1), fill=(255, 255, 255, 255), font=num_f)
            draw.text((bx + 24, top_y + 105), self._wrap_text(label, 20), fill=(248, 250, 252, 255), font=step_f)

            if idx < 2:
                ax = bx + box_w + 5
                ay = top_y + box_h // 2
                draw.polygon([(ax, ay - 14), (ax + 20, ay), (ax, ay + 14)], fill=(251, 191, 36, 255))

    @staticmethod
    def _wrap_text(text: str, max_chars: int) -> str:
        words = text.split()
        lines: List[str] = []
        current: List[str] = []
        for word in words:
            if sum(len(w) for w in current) + len(current) + len(word) <= max_chars:
                current.append(word)
            else:
                lines.append(" ".join(current))
                current = [word]
        if current:
            lines.append(" ".join(current))
        return "\n".join(lines[:4])