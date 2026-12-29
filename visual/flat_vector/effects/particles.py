from __future__ import annotations

import math
from typing import Tuple

from PIL import Image, ImageDraw


class ParticleLayer:
    """Deterministic evenly-scattered floating flat-vector particle overlay."""

    def __init__(self, count: int = 22, color: Tuple[int, int, int, int] = (255, 255, 255, 38)) -> None:
        self.count = max(0, int(count))
        self.color = color

    def render(self, size: Tuple[int, int], t: float) -> Image.Image:
        w, h = size
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        for i in range(self.count):
            # Pseudo-random hash per particle so dots never form a diagonal line
            hx = ((i * 2654435761) % 10000) / 10000.0
            hy = (((i + 7) * 2246822519) % 10000) / 10000.0
            px = (hx * w + t * (10.0 + (i % 5) * 4.0)) % w
            py = (hy * h + math.sin(t * 0.9 + i * 1.7) * 22.0) % h
            r = 3 + (i % 4) * 3
            draw.ellipse([px - r, py - r, px + r, py + r], fill=self.color)
        return layer
