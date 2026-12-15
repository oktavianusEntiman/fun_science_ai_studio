"""Separate AI-powered flat-vector scene illustrator with quota circuit-breaker & Flow prompt export."""

import io
import logging
import math
from pathlib import Path
from typing import Dict, List, Optional, Union
from PIL import Image

from ai.gemini_client import GeminiClient
from ai.storyboard_generator import CharacterProfile, StoryboardScene
from visual.animation_engine import AnimationEngine, ease_out_back


KOK_BISA_STYLE_PROMPT = (
    "Modern 2D flat vector edutainment illustration in the style of Kok Bisa and Kurzgesagt, "
    "clean geometric shapes, vibrant rich colors, soft subtle shading, expressive storytelling composition, "
    "educational YouTube animation frame, 16:9 widescreen, NO text, NO words, NO letters, NO watermarks."
)


class AiIllustratorEngine:
    """Generates unique per-scene AI illustrations with circuit-breaker & Google Flow import support."""

    def __init__(
        self,
        gemini_client: Optional[GeminiClient] = None,
        width: int = 1920,
        height: int = 1080,
        characters_dir: Optional[Path] = None,
        flow_imports_dir: Optional[Path] = None,
        art_cache_dir: Optional[Path] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.client = gemini_client
        self.width = width
        self.height = height
        self.logger = logger or logging.getLogger("fun_science_studio.ai_art")
        self.art_cache_dir = art_cache_dir or Path("cache/ai_illustrations")
        self.art_cache_dir.mkdir(parents=True, exist_ok=True)

        self.fallback_engine = AnimationEngine(
            width=width,
            height=height,
            characters_dir=characters_dir,
            flow_imports_dir=flow_imports_dir,
        )
        self.char_engine = self.fallback_engine.char_engine
        self._scene_art_cache: Dict[str, Optional[Image.Image]] = {}
        self._api_image_disabled: bool = False  # Circuit breaker on 429 / limit: 0
        self._exported_prompts: set[str] = set()

    def _append_flow_prompt_sheet(self, scene: StoryboardScene, prompt: str) -> None:
        """Save ready-to-copy prompts for Google Flow / Gemini AI Plus web app."""
        if scene.scene_id in self._exported_prompts:
            return
        self._exported_prompts.add(scene.scene_id)
        sheet_path = self.art_cache_dir.parent / "flow_image_prompts.txt"
        entry = (
            f"=== {scene.scene_id}.png ({scene.chapter_title}) ===\n"
            f"{prompt}\n\n"
        )
        with sheet_path.open("a", encoding="utf-8") as f:
            f.write(entry)

    def _get_or_generate_scene_artwork(self, scene: StoryboardScene) -> Optional[Image.Image]:
        """Load Flow/cached artwork or call Gemini Image API once until quota circuit-breaker trips."""
        if scene.scene_id in self._scene_art_cache:
            return self._scene_art_cache[scene.scene_id]

        # 1. Check manual Google Flow / AI Plus import first (assets/flow_imports/<scene_id>.png)
        flow_path = self.fallback_engine._find_optional_flow_asset(scene.scene_id)
        if flow_path and flow_path.exists():
            try:
                img = Image.open(flow_path).convert("RGBA").resize((2112, 1188), Image.Resampling.LANCZOS)
                self._scene_art_cache[scene.scene_id] = img
                return img
            except Exception:
                pass

        # 2. Check local disk cache
        cached_png = self.art_cache_dir / f"{scene.scene_id}_art.png"
        if cached_png.exists() and cached_png.stat().st_size > 5000:
            try:
                img = Image.open(cached_png).convert("RGBA").resize((2112, 1188), Image.Resampling.LANCZOS)
                self._scene_art_cache[scene.scene_id] = img
                return img
            except Exception:
                pass

        prompt = (
            f"{KOK_BISA_STYLE_PROMPT}\n"
            f"Scene action to illustrate: {scene.visual_description}\n"
            f"Narration context: {scene.narration_segment[:260]}"
        )
        self._append_flow_prompt_sheet(scene, prompt)

        # 3. Skip API call immediately if circuit breaker tripped or client unavailable
        if self._api_image_disabled or self.client is None or getattr(self.client, "_client", None) is None:
            self._scene_art_cache[scene.scene_id] = None
            return None

        try:
            self.logger.info("[AI-Art] Melukis ilustrasi unik untuk %s...", scene.scene_id)
            from google.genai import types

            resp = self.client._client.models.generate_content(
                model="gemini-2.5-flash-image",
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                ),
            )
            for cand in getattr(resp, "candidates", []) or []:
                content = getattr(cand, "content", None)
                for part in getattr(content, "parts", []) or []:
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        raw_bytes = inline.data
                        pil_img = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
                        pil_img.save(cached_png, format="PNG")
                        resized = pil_img.resize((2112, 1188), Image.Resampling.LANCZOS)
                        self._scene_art_cache[scene.scene_id] = resized
                        return resized
        except Exception as exc:
            err_str = str(exc)
            if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str or "limit: 0" in err_str:
                self._api_image_disabled = True
                self.logger.warning(
                    "[AI-Art] Kuota API gambar gratis tidak tersedia (limit: 0 / 429). "
                    "Mengaktifkan mode cepat Procedural Chibi untuk seluruh adegan tersisa. "
                    "(Prompt siap pakai diekspor ke flow_image_prompts.txt untuk Google Flow/AI Plus)."
                )
            else:
                self.logger.warning(
                    "[AI-Art] Gagal membuat ilustrasi AI untuk %s (%s), beralih ke procedural Chibi.",
                    scene.scene_id,
                    exc,
                )

        self._scene_art_cache[scene.scene_id] = None
        return None

    def render_frame(
        self,
        scene: StoryboardScene,
        characters: Union[Dict[str, CharacterProfile], List[CharacterProfile]],
        t_seconds: float,
        duration_seconds: float,
        is_final_scene: bool = False,
    ) -> Image.Image:
        """Composite unique AI/Flow illustration with Ken Burns motion, data overlay, and Chibi host."""
        if scene.infographic_template == "channel_opening_bumper":
            return self.fallback_engine.render_frame(
                scene, characters, t_seconds, duration_seconds, is_final_scene
            )

        base_art = self._get_or_generate_scene_artwork(scene)
        if base_art is None:
            return self.fallback_engine.render_frame(
                scene, characters, t_seconds, duration_seconds, is_final_scene
            )

        progress = min(1.0, max(0.0, t_seconds / max(0.1, duration_seconds)))
        eased_in = ease_out_back(min(1.0, progress * 3.0))

        direction = 1 if (scene.scene_number % 2 == 0) else -1
        zoom = 1.0 + 0.08 * progress
        crop_w = int(self.width / zoom)
        crop_h = int(self.height / zoom)
        max_dx = max(0, base_art.width - crop_w)
        max_dy = max(0, base_art.height - crop_h)

        pan_ratio = progress if direction > 0 else (1.0 - progress)
        left = int(max_dx * pan_ratio)
        top = int(max_dy * (0.35 + 0.30 * math.sin(progress * math.pi)))
        cropped = base_art.crop((left, top, left + crop_w, top + crop_h)).resize(
            (self.width, self.height), Image.Resampling.BILINEAR
        )
        canvas = cropped.copy()

        vignette = Image.new("RGBA", (self.width, self.height), (10, 15, 30, 55))
        canvas = Image.alpha_composite(canvas, vignette)

        if scene.visual_style != "cartoon_storytelling":
            panel_size = (1140, 680)
            slide_x = int((1.0 - min(1.0, eased_in)) * 80)
            info_panel = self.fallback_engine.info_engine.render_infographic_panel(
                scene=scene,
                progress=progress,
                panel_size=panel_size,
            )
            canvas.alpha_composite(info_panel, dest=(710 + slide_x, 165))

        primary_char = self.fallback_engine._select_primary_character(scene, characters)
        if primary_char is not None:
            char_x = 240 if scene.visual_style == "cartoon_storytelling" else 270
            char_scale = 0.96 if scene.visual_style == "cartoon_storytelling" else 1.04
            self.fallback_engine.char_engine.draw_character(
                canvas=canvas,
                profile=primary_char,
                center_x=char_x,
                bottom_y=1045,
                scale=char_scale,
                t_seconds=t_seconds,
                expression="surprised" if "!" in scene.narration_segment else "curious",
                is_speaking=True,
                pointing=(scene.visual_style != "cartoon_storytelling"),
            )

        if is_final_scene or "outro" in scene.chapter_title.lower():
            self.fallback_engine._draw_outro_cta_overlay(canvas, progress, t_seconds)

        return canvas.convert("RGB")