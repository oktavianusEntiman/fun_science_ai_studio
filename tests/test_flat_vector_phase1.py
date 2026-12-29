from pathlib import Path
from PIL import Image

from visual.flat_vector.svg_renderer import SVGRenderer
from visual.flat_vector.vector_asset_manager import VectorAssetManager


SAMPLE_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">
  <circle cx="100" cy="100" r="80" fill="#22C55E" />
  <rect x="70" y="70" width="60" height="60" rx="12" fill="#3B82F6" />
</svg>
""".strip()


def test_svg_renderer_transparency_and_size():
    renderer = SVGRenderer(supersample=2)
    img = renderer.render_svg(SAMPLE_SVG, width=160, height=160)
    assert isinstance(img, Image.Image)
    assert img.mode == "RGBA"
    assert img.size == (160, 160)
    # Corner pixel should be transparent
    assert img.getpixel((0, 0))[3] == 0
    # Center pixel should be opaque (blue square)
    assert img.getpixel((80, 80))[3] > 200


def test_vector_asset_manager_disk_cache(tmp_path: Path):
    manager = VectorAssetManager(cache_dir=tmp_path / "fv_cache")
    img1 = manager.render_cached(SAMPLE_SVG, width=128, height=128, asset_id="badge")
    assert manager.get_svg("badge") == SAMPLE_SVG

    cached_files = list((tmp_path / "fv_cache").glob("*.png"))
    assert len(cached_files) == 1

    img2 = manager.render_cached(SAMPLE_SVG, width=128, height=128, asset_id="badge")
    assert img1.size == img2.size == (128, 128)

    manifest = manager.save_manifest(tmp_path / "manifest.json")
    assert manifest.exists()
