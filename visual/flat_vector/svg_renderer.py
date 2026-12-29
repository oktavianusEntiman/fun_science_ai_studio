from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Dict, Optional, Tuple

from PIL import Image, ImageDraw

try:
    import cairosvg  # type: ignore

    _HAS_CAIROSVG = True
except Exception:
    cairosvg = None
    _HAS_CAIROSVG = False

try:
    from PySide6.QtCore import QByteArray, Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    _HAS_QT_SVG = True
except Exception:
    _HAS_QT_SVG = False


class SVGRenderer:
    """Deterministic local SVG-to-RGBA renderer with optional 2x supersampling.

    Uses CairoSVG when available, falls back to PySide6 QtSvg (already in
    requirements.txt), and finally a safe placeholder renderer if neither
    backend can parse the SVG.
    """

    def __init__(self, supersample: int = 1, max_cache_items: int = 128) -> None:
        self.supersample = max(1, int(supersample))
        self.max_cache_items = max(16, int(max_cache_items))
        self._memory_cache: Dict[str, Image.Image] = {}

    @property
    def backend(self) -> str:
        if _HAS_CAIROSVG:
            return "cairosvg"
        if _HAS_QT_SVG:
            return "qtsvg"
        return "fallback"

    def _make_cache_key(self, svg_text: str, width: int, height: int, scale: int) -> str:
        digest = hashlib.sha256(svg_text.encode("utf-8")).hexdigest()[:24]
        return f"{self.backend}:{width}x{height}@{scale}x:{digest}"

    def render_svg(
        self,
        svg_text: str,
        width: int,
        height: int,
        supersample: Optional[int] = None,
        use_cache: bool = True,
    ) -> Image.Image:
        """Render an SVG string into an RGBA Pillow Image at (width, height)."""
        if width <= 0 or height <= 0:
            raise ValueError(f"Invalid render dimensions: {width}x{height}")

        scale = max(1, int(supersample if supersample is not None else self.supersample))
        key = self._make_cache_key(svg_text, width, height, scale)
        if use_cache and key in self._memory_cache:
            return self._memory_cache[key].copy()

        render_w = width * scale
        render_h = height * scale

        img: Optional[Image.Image] = None
        if _HAS_CAIROSVG:
            png_bytes = cairosvg.svg2png(
                bytestring=svg_text.encode("utf-8"),
                output_width=render_w,
                output_height=render_h,
            )
            img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
        elif _HAS_QT_SVG:
            img = self._render_with_qt(svg_text, render_w, render_h)

        if img is None:
            img = self._render_fallback(render_w, render_h)

        if scale > 1:
            img = img.resize((width, height), Image.Resampling.LANCZOS)

        if use_cache:
            if len(self._memory_cache) >= self.max_cache_items:
                oldest_key = next(iter(self._memory_cache))
                self._memory_cache.pop(oldest_key, None)
            self._memory_cache[key] = img.copy()

        return img

    def render_svg_file(
        self,
        svg_path: Path | str,
        width: int,
        height: int,
        supersample: Optional[int] = None,
        use_cache: bool = True,
    ) -> Image.Image:
        path = Path(svg_path)
        svg_text = path.read_text(encoding="utf-8")
        return self.render_svg(
            svg_text=svg_text,
            width=width,
            height=height,
            supersample=supersample,
            use_cache=use_cache,
        )

    def _render_with_qt(self, svg_text: str, width: int, height: int) -> Optional[Image.Image]:
        data = QByteArray(svg_text.encode("utf-8"))
        renderer = QSvgRenderer(data)
        if not renderer.isValid():
            return None

        qimg = QImage(width, height, QImage.Format.Format_RGBA8888)
        qimg.fill(Qt.GlobalColor.transparent)

        painter = QPainter(qimg)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        renderer.render(painter)
        painter.end()

        ptr = qimg.bits()
        raw = bytes(ptr)
        return Image.frombytes("RGBA", (width, height), raw, "raw", "RGBA")

    def _render_fallback(self, width: int, height: int) -> Image.Image:
        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        margin = max(2, min(width, height) // 12)
        draw.rounded_rectangle(
            [margin, margin, width - margin, height - margin],
            radius=max(4, margin),
            fill=(79, 70, 229, 180),
        )
        return img

    def clear_cache(self) -> None:
        self._memory_cache.clear()
