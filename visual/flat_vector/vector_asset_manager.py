from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Dict, Optional

from PIL import Image

from visual.flat_vector.svg_renderer import SVGRenderer


class VectorAssetManager:
    """Manages caching and reuse of SVG strings and rendered vector PNG assets."""

    def __init__(
        self,
        cache_dir: Path | str = "cache/flat_vector",
        renderer: Optional[SVGRenderer] = None,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.renderer = renderer or SVGRenderer(supersample=2)
        self._svg_registry: Dict[str, str] = {}

    def register_svg(self, asset_id: str, svg_text: str) -> str:
        """Store an SVG asset in memory for reuse across scenes."""
        clean_id = asset_id.strip()
        if not clean_id:
            raise ValueError("asset_id must not be empty")
        self._svg_registry[clean_id] = svg_text
        return clean_id

    def get_svg(self, asset_id: str) -> Optional[str]:
        return self._svg_registry.get(asset_id)

    def _cache_path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
        return self.cache_dir / f"{digest}.png"

    def render_cached(
        self,
        svg_text: str,
        width: int,
        height: int,
        supersample: int = 2,
        asset_id: Optional[str] = None,
    ) -> Image.Image:
        """Render SVG with disk PNG caching for deterministic fast reuse."""
        if asset_id:
            self._svg_registry[asset_id] = svg_text

        key = f"{self.renderer.backend}:{width}x{height}@{supersample}x:{svg_text}"
        png_path = self._cache_path(key)
        if png_path.exists():
            return Image.open(png_path).convert("RGBA")

        img = self.renderer.render_svg(
            svg_text=svg_text,
            width=width,
            height=height,
            supersample=supersample,
            use_cache=True,
        )
        img.save(png_path, format="PNG")
        return img

    def save_manifest(self, manifest_path: Path | str) -> Path:
        path = Path(manifest_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "backend": self.renderer.backend,
            "registered_assets": sorted(self._svg_registry.keys()),
            "cache_dir": str(self.cache_dir),
        }
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return path
