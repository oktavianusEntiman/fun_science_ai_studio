"""Centralized Asset Library with Style-Locked Prompt Builder, Auto-Cutout & Starter Pack."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ASSET_CATEGORIES = ("characters", "anatomy", "animals", "objects", "backgrounds")

# Master Color Bible agar seluruh aset default & hasil AI tetap seragam
STYLE_PALETTE = {
    "bg_dark": "#0F172A",
    "bg_mid": "#1E293B",
    "outline": "#1E293B",
    "cyan": "#38BDF8",
    "amber": "#F59E0B",
    "coral": "#F43F5E",
    "emerald": "#10B981",
    "violet": "#8B5CF6",
    "cream": "#F8FAFC",
}

MASTER_ASSET_STYLE_PROMPT = (
    "2D flat geometric vector edutainment illustration in the exact style of Kurzgesagt and Kok Bisa, "
    "clean uniform dark navy outlines (#1E293B), smooth modern cel-shading with soft inner glow, "
    "vibrant harmonious color palette (cyan #38BDF8, coral #F43F5E, amber #F59E0B, emerald #10B981), "
    "single isolated subject centered in frame on a solid flat pure green (#00FF00) background, "
    "NO ground shadow, NO text, NO watermarks, NO border, crisp studio vector quality."
)

MASTER_BG_STYLE_PROMPT = (
    "2D flat geometric vector edutainment background scene in the exact style of Kurzgesagt and Kok Bisa, "
    "rich deep navy and slate blue atmosphere (#0F172A to #1E293B) with glowing cyan (#38BDF8) and "
    "warm amber (#F59E0B) depth layers, clean minimalist geometric shapes, 16:9 widescreen, "
    "NO characters, NO text, NO watermarks."
)


@dataclass
class LibraryAsset:
    """Metadata describing a reusable visual asset in assets/library/."""

    asset_id: str          # e.g., "anatomy/brain"
    category: str          # e.g., "anatomy"
    name: str              # e.g., "brain"
    path: Path
    pivot: Tuple[float, float] = (0.5, 0.5)  # Normalized anchor (0.5, 1.0 = bottom-center for characters)


class AssetLibraryManager:
    """Manages reusable consistent visual assets, auto-cutout preprocessing, and starter vectors."""

    def __init__(self, assets_dir: Path) -> None:
        self.library_dir = assets_dir / "library"
        self.manifest_path = self.library_dir / "library_manifest.json"
        self._ensure_structure_and_starter_pack()

    def _ensure_structure_and_starter_pack(self) -> None:
        for cat in ASSET_CATEGORIES:
            (self.library_dir / cat).mkdir(parents=True, exist_ok=True)
        self._generate_default_consistent_starter_pack()
        self.scan_and_sync_manifest()

    @staticmethod
    def build_consistent_asset_prompt(category: str, subject_description: str, target_filename: str) -> str:
        """Generate a style-locked AI prompt so new assets match the exact channel art direction."""
        if category == "backgrounds":
            return (
                f"[Save As: assets/library/backgrounds/{target_filename}] "
                f"{MASTER_BG_STYLE_PROMPT} Environment: {subject_description}."
            )
        return (
            f"[Save As: assets/library/{category}/{target_filename}] "
            f"{MASTER_ASSET_STYLE_PROMPT} Subject: {subject_description}."
        )

    @staticmethod
    def process_raw_ai_image_to_clean_rgba(raw_path: Path, out_png_path: Path, is_background: bool = False) -> Path:
        """Remove solid chroma/white backdrop with smooth anti-aliased edges and auto-trim padding."""
        img = Image.open(raw_path).convert("RGBA")
        if is_background:
            img = img.resize((1920, 1080), Image.Resampling.LANCZOS)
            img.save(out_png_path, "PNG")
            return out_png_path

        arr = np.array(img, dtype=np.float32)
        r, g, b, a = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2], arr[:, :, 3]

        # Sample corner pixel to detect solid backdrop color (green screen or white/light studio bg)
        corner_rgb = arr[0, 0, :3]
        dist = np.sqrt(
            (r - corner_rgb[0]) ** 2 + (g - corner_rgb[1]) ** 2 + (b - corner_rgb[2]) ** 2
        )

        # Smooth alpha ramp (feathering 28..58 RGB distance) to avoid jagged PPTX-like edges
        alpha_mask = np.clip((dist - 28.0) / 30.0, 0.0, 1.0) * 255.0
        arr[:, :, 3] = np.minimum(a, alpha_mask)

        cleaned = Image.fromarray(arr.astype(np.uint8), "RGBA")
        # Slight 0.6px Gaussian alpha smoothing for vector-like edge quality
        r_c, g_c, b_c, a_c = cleaned.split()
        a_c = a_c.filter(ImageFilter.GaussianBlur(radius=0.6))
        cleaned = Image.merge("RGBA", (r_c, g_c, b_c, a_c))

        bbox = cleaned.getbbox()
        if bbox:
            pad = 12
            x0 = max(0, bbox[0] - pad)
            y0 = max(0, bbox[1] - pad)
            x1 = min(cleaned.width, bbox[2] + pad)
            y1 = min(cleaned.height, bbox[3] + pad)
            cleaned = cleaned.crop((x0, y0, x1, y1))

        cleaned.save(out_png_path, "PNG")
        return out_png_path

    def scan_and_sync_manifest(self) -> List[LibraryAsset]:
        """Scan all categories in assets/library/ and return available assets."""
        assets: List[LibraryAsset] = []
        valid_exts = {".png", ".webp"}
        for cat in ASSET_CATEGORIES:
            cat_dir = self.library_dir / cat
            if not cat_dir.exists():
                continue
            for file in sorted(cat_dir.iterdir()):
                if file.is_file() and file.suffix.lower() in valid_exts:
                    pivot = (0.5, 0.92) if cat == "characters" else (0.5, 0.5)
                    assets.append(
                        LibraryAsset(
                            asset_id=f"{cat}/{file.stem}",
                            category=cat,
                            name=file.stem,
                            path=file,
                            pivot=pivot,
                        )
                    )

        manifest_data = {
            "style_palette": STYLE_PALETTE,
            "total_assets": len(assets),
            "assets": [
                {
                    "asset_id": a.asset_id,
                    "category": a.category,
                    "name": a.name,
                    "pivot": list(a.pivot),
                }
                for a in assets
            ],
        }
        self.manifest_path.write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")
        return assets

    def get_prompt_catalog_summary(self) -> str:
        """Return compact grouped list of available library assets for Gemini Storyboard Director."""
        assets = self.scan_and_sync_manifest()
        grouped: Dict[str, List[str]] = {c: [] for c in ASSET_CATEGORIES}
        for a in assets:
            grouped[a.category].append(a.asset_id)
        lines = []
        for cat, items in grouped.items():
            if items:
                lines.append(f"- {cat}: {', '.join(items)}")
        return "\n".join(lines)

    def _generate_default_consistent_starter_pack(self) -> None:
        """Create high-craft geometric vector starter assets (channel host, organs, objects, backgrounds)."""
        # 1. Channel Host Character (Chibi Nova - 4 expressions)
        for expr in ("idle", "talk", "shocked", "thinking"):
            target = self.library_dir / "characters" / f"nova_{expr}.png"
            if not target.exists():
                self._draw_chibi_nova_asset(target, expression=expr)

        # 2. Anatomy Starter Assets (Brain & Nerve Signal)
        brain_path = self.library_dir / "anatomy" / "human_brain.png"
        if not brain_path.exists():
            self._draw_stylized_brain(brain_path)

        # 3. Objects Starter Assets (Cold Drink / Thermometer)
        drink_path = self.library_dir / "objects" / "cold_slushie.png"
        if not drink_path.exists():
            self._draw_stylized_slushie(drink_path)

        # 4. Consistent Modern Studio Background
        bg_path = self.library_dir / "backgrounds" / "science_cosmos_lab.png"
        if not bg_path.exists():
            self._draw_kokbisa_style_background(bg_path)

    @staticmethod
    def _draw_chibi_nova_asset(out_path: Path, expression: str = "idle") -> None:
        """Render clean anti-aliased 2x supersampled channel mascot in unified palette."""
        w, h = 640, 800
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)

        outline = "#1E293B"
        suit_blue = "#38BDF8"
        suit_dark = "#0284C7"
        skin = "#FDE68A"
        hair = "#0F172A"
        accent = "#F59E0B"

        # Legs & Boots
        d.rounded_rectangle([245, 580, 305, 720], radius=24, fill=suit_dark, outline=outline, width=8)
        d.rounded_rectangle([335, 580, 395, 720], radius=24, fill=suit_dark, outline=outline, width=8)
        d.rounded_rectangle([230, 695, 315, 745], radius=20, fill=accent, outline=outline, width=8)
        d.rounded_rectangle([325, 695, 410, 745], radius=20, fill=accent, outline=outline, width=8)

        # Torso (Science Hoodie / Lab Coat)
        d.rounded_rectangle([215, 410, 425, 610], radius=55, fill=suit_blue, outline=outline, width=8)
        d.rounded_rectangle([295, 420, 345, 595], radius=16, fill="#F8FAFC", outline=outline, width=6)

        # Arms
        d.rounded_rectangle([155, 430, 220, 565], radius=28, fill=suit_blue, outline=outline, width=8)
        d.rounded_rectangle([420, 430, 485, 565], radius=28, fill=suit_blue, outline=outline, width=8)

        # Oversized Chibi Head
        d.ellipse([160, 120, 480, 430], fill=skin, outline=outline, width=9)
        # Hair / Cap Silhouette
        d.pieslice([152, 105, 488, 360], start=180, end=360, fill=hair, outline=outline, width=9)
        d.ellipse([285, 82, 355, 135], fill=accent, outline=outline, width=7)

        # Expressive Eyes
        if expression == "shocked":
            d.ellipse([225, 250, 285, 310], fill="#FFFFFF", outline=outline, width=7)
            d.ellipse([355, 250, 415, 310], fill="#FFFFFF", outline=outline, width=7)
            d.ellipse([246, 271, 264, 289], fill=hair)
            d.ellipse([376, 271, 394, 289], fill=hair)
        else:
            d.ellipse([232, 258, 278, 304], fill=hair)
            d.ellipse([362, 258, 408, 304], fill=hair)
            d.ellipse([244, 268, 258, 282], fill="#FFFFFF")
            d.ellipse([374, 268, 388, 282], fill="#FFFFFF")

        # Cheek blush
        d.ellipse([205, 308, 242, 330], fill="#FDA4AF")
        d.ellipse([398, 308, 435, 330], fill="#FDA4AF")

        # Mouth per expression
        if expression == "talk":
            d.ellipse([295, 328, 345, 368], fill="#F43F5E", outline=outline, width=6)
        elif expression == "shocked":
            d.ellipse([300, 326, 340, 374], fill="#F43F5E", outline=outline, width=6)
        elif expression == "thinking":
            d.line([295, 348, 345, 342], fill=outline, width=7)
        else:
            d.arc([292, 324, 348, 362], start=15, end=165, fill=outline, width=7)

        img = img.resize((320, 400), Image.Resampling.LANCZOS)
        img.save(out_path, "PNG")

    @staticmethod
    def _draw_stylized_brain(out_path: Path) -> None:
        w, h = 640, 520
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        outline = "#1E293B"
        pink_main = "#FB7185"
        pink_light = "#FDA4AF"

        # Brain stem
        d.rounded_rectangle([285, 340, 355, 460], radius=24, fill="#F59E0B", outline=outline, width=8)
        # Main cerebral lobes
        d.ellipse([110, 100, 370, 360], fill=pink_main, outline=outline, width=9)
        d.ellipse([270, 100, 530, 360], fill=pink_main, outline=outline, width=9)
        d.ellipse([160, 75, 480, 310], fill=pink_light, outline=outline, width=8)
        # Stylized sulci folds
        d.arc([180, 140, 300, 240], start=20, end=210, fill=outline, width=7)
        d.arc([340, 140, 460, 240], start=-30, end=160, fill=outline, width=7)
        d.arc([240, 190, 400, 290], start=10, end=170, fill=outline, width=7)

        img = img.resize((320, 260), Image.Resampling.LANCZOS)
        img.save(out_path, "PNG")

    @staticmethod
    def _draw_stylized_slushie(out_path: Path) -> None:
        w, h = 480, 640
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        outline = "#1E293B"
        # Straw
        d.polygon([(275, 60), (305, 65), (265, 250), (235, 245)], fill="#F43F5E", outline=outline)
        # Dome lid
        d.pieslice([120, 150, 360, 330], start=180, end=360, fill="#E0F2FE", outline=outline, width=8)
        # Cup body
        d.polygon([(130, 240), (350, 240), (315, 560), (165, 560)], fill="#38BDF8", outline=outline)
        d.line([(130, 240), (350, 240), (315, 560), (165, 560), (130, 240)], fill=outline, width=8)

        img = img.resize((240, 320), Image.Resampling.LANCZOS)
        img.save(out_path, "PNG")

    @staticmethod
    def _draw_kokbisa_style_background(out_path: Path) -> None:
        w, h = 1920, 1080
        img = Image.new("RGBA", (w, h), "#0F172A")
        d = ImageDraw.Draw(img)
        # Subtle layered geometric hills & glowing celestial rings
        d.ellipse([1280, -140, 1840, 420], fill="#1E293B")
        d.ellipse([1360, -60, 1760, 340], fill="#0284C7")
        for r in (260, 340, 420):
            d.ellipse([1560 - r, 140 - r, 1560 + r, 140 + r], outline="#38BDF8", width=2)
        # Soft layered horizon waves
        d.pieslice([-200, 740, 1300, 1380], start=180, end=360, fill="#1E293B")
        d.pieslice([650, 790, 2200, 1420], start=180, end=360, fill="#162032")
        # Subtle star/data dots
        for idx in range(28):
            sx = int((idx * 197) % 1860) + 30
            sy = int((idx * 113) % 680) + 40
            rad = 3 if idx % 3 else 5
            d.ellipse([sx - rad, sy - rad, sx + rad, sy + rad], fill="#38BDF8")
        img.save(out_path, "PNG")