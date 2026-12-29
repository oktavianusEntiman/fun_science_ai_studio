"""Centralized registry and resolver for animation engines in Fun Science AI Studio.

Supports backward-compatible engine selection (classic / procedural_chibi,
kokbisa_studio, ai_scene_illustrator) alongside the new hybrid_2_5d_dynamic
engine and deterministic `auto` selection without paid-service fallbacks.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


LEGACY_ENGINE_ID = "classic"
LEGACY_ALIASES: Dict[str, str] = {
    "procedural_chibi": "classic",
    "classic": "classic",
}


class EngineRegistryError(ValueError):
    """Base error raised for invalid or unavailable engine configurations."""


class UnknownEngineError(EngineRegistryError):
    """Raised when a requested engine ID is not registered."""


class EngineUnavailableError(EngineRegistryError):
    """Raised when a registered engine cannot be used in the current environment."""


class UnsupportedAspectRatioError(EngineRegistryError):
    """Raised when an engine does not support the requested aspect ratio."""


@dataclass(frozen=True)
class EngineSpec:
    """Metadata describing a registered animation engine."""

    engine_id: str
    display_name: str
    description: str
    module_path: str
    class_name: str
    supported_aspect_ratios: Tuple[str, ...] = ("16:9", "9:16")
    features: Tuple[str, ...] = ()
    is_legacy: bool = False
    requires_external_api: bool = False
    cost_tier: str = "free_local"
    aliases: Tuple[str, ...] = ()
    extra_metadata: Dict[str, object] = field(default_factory=dict)

    def is_available(self) -> Tuple[bool, str]:
        """Check whether the engine module and class can be imported locally."""
        try:
            module = importlib.import_module(self.module_path)
            if not hasattr(module, self.class_name):
                return False, f"Class '{self.class_name}' not found in '{self.module_path}'."
            return True, "Available"
        except Exception as exc:
            return False, f"Import failed for '{self.module_path}.{self.class_name}': {exc}"


class AnimationEngineManager:
    """Registry and deterministic resolver for all local and optional animation engines."""

    def __init__(self, register_defaults: bool = True) -> None:
        self._engines: Dict[str, EngineSpec] = {}
        self._aliases: Dict[str, str] = {}
        if register_defaults:
            self._register_default_engines()

    def _register_default_engines(self) -> None:
        """Register existing repository engines plus the new hybrid_2_5d_dynamic mode."""
        self.register_engine(
            EngineSpec(
                engine_id="classic",
                display_name="Classic Procedural Chibi (Legacy)",
                description=(
                    "Existing AnimationEngine + CharacterEngine + InfographicEngine workflow. "
                    "Preserves full compatibility with older projects."
                ),
                module_path="visual.animation_engine",
                class_name="AnimationEngine",
                supported_aspect_ratios=("16:9", "9:16"),
                features=(
                    "procedural_chibi",
                    "character_engine",
                    "infographic_panel",
                    "legacy_compatible",
                ),
                is_legacy=True,
                requires_external_api=False,
                cost_tier="free_local",
                aliases=("procedural_chibi",),
            )
        )

        self.register_engine(
            EngineSpec(
                engine_id="kokbisa_studio",
                display_name="Kok Bisa? Hybrid Mascot Studio",
                description=(
                    "Consistent mascot character on the left with smoothed audio lip-sync "
                    "and contextual infographic panel on the right."
                ),
                module_path="visual.kokbisa_motion_engine",
                class_name="KokBisaMotionEngine",
                supported_aspect_ratios=("16:9",),
                features=(
                    "mascot_left",
                    "audio_lip_sync",
                    "infographic_panel",
                    "clean_no_subtitles",
                ),
                is_legacy=False,
                requires_external_api=False,
                cost_tier="free_local",
            )
        )

        self.register_engine(
            EngineSpec(
                engine_id="ai_scene_illustrator",
                display_name="AI Scene Illustrator (Optional)",
                description=(
                    "Uses cached/imported illustrations with local fallback. "
                    "Does not silently switch to paid APIs."
                ),
                module_path="visual.ai_illustrator_engine",
                class_name="AiIllustratorEngine",
                supported_aspect_ratios=("16:9",),
                features=(
                    "illustration_cache",
                    "flow_media_compatible",
                    "local_fallback",
                ),
                is_legacy=False,
                requires_external_api=True,
                cost_tier="free_tier_optional",
            )
        )

        self.register_engine(
            EngineSpec(
                engine_id="modern_explainer_studio",
                display_name="Modern Explainer Studio (2D Flat Vector & Stylized 3D)",
                description="Clean 2D flat-vector/cutout and low-poly stylized 3D explainer engine.",
                module_path="visual.modern_explainer_engine",
                class_name="ModernExplainerEngine",
                supported_aspect_ratios=("16:9", "9:16"),
                features=("flat_vector_2d", "stylized_3d", "smooth_lip_sync", "shorts_9_16_native"),
                is_legacy=False,
                requires_external_api=False,
                cost_tier="free_local",
            )
        )

        self.register_engine(
            EngineSpec(
                engine_id="hybrid_2_5d_dynamic",
                display_name="Hybrid 2.5D Dynamic Engine",
                description=(
                    "Layered 2.5D scene composition with parallax depth, dynamic camera motion, "
                    "ground shadows, character-object anchors, and dynamic infographics."
                ),
                module_path="visual.hybrid_2_5d_engine",
                class_name="Hybrid25DDynamicEngine",
                supported_aspect_ratios=("16:9", "9:16"),
                features=(
                    "layered_2_5d_depth",
                    "parallax_camera",
                    "ground_shadows",
                    "character_object_interaction",
                    "dynamic_infographics",
                    "shorts_9_16_native",
                ),
                is_legacy=False,
                requires_external_api=False,
                cost_tier="free_local",
            )
        )

        self.register_engine(
            EngineSpec(
                engine_id="flat_vector",
                display_name="Flat Vector Motion Engine",
                description=(
                    "Lineless flat vector 2D character rigging, kinetic typography, "
                    "animated infographics, particles, and deterministic FFmpeg streaming."
                ),
                module_path="visual.flat_vector.engine",
                class_name="FlatVectorMotionEngine",
                supported_aspect_ratios=("16:9", "9:16"),
                features=(
                    "svg_character_rigging",
                    "lineless_flat_vector",
                    "kinetic_typography",
                    "animated_infographics",
                    "particles_overlay",
                    "shorts_9_16_native",
                ),
                is_legacy=False,
                requires_external_api=False,
                cost_tier="free_local",
                aliases=("kokbisa_flat_vector_free",),
            )
        )

    def register_engine(self, spec: EngineSpec, overwrite: bool = False) -> None:
        """Register an EngineSpec and its aliases."""
        if not spec.engine_id or not spec.engine_id.strip():
            raise EngineRegistryError("engine_id cannot be empty.")
        normalized_id = spec.engine_id.strip().lower()
        if normalized_id in self._engines and not overwrite:
            raise EngineRegistryError(f"Engine '{normalized_id}' is already registered.")
        self._engines[normalized_id] = spec
        self._aliases[normalized_id] = normalized_id
        for alias in spec.aliases:
            self._aliases[alias.strip().lower()] = normalized_id

    def normalize_engine_id(self, engine_id: str) -> str:
        """Resolve an alias to its canonical engine ID."""
        key = (engine_id or "").strip().lower()
        if key in self._aliases:
            return self._aliases[key]
        if key in LEGACY_ALIASES:
            return LEGACY_ALIASES[key]
        return key

    def get_engine(self, engine_id: str) -> EngineSpec:
        """Return the EngineSpec for the given ID or alias."""
        canonical = self.normalize_engine_id(engine_id)
        if canonical not in self._engines:
            available = ", ".join(sorted(self._engines.keys()))
            raise UnknownEngineError(
                f"Unknown animation engine '{engine_id}'. Registered engines: {available}"
            )
        return self._engines[canonical]

    def get_available_engines(self, include_unavailable: bool = True) -> List[Dict[str, object]]:
        """List registered engines with availability status for GUI display."""
        results: List[Dict[str, object]] = []
        for spec in self._engines.values():
            available, reason = spec.is_available()
            if not include_unavailable and not available:
                continue
            results.append(
                {
                    "engine_id": spec.engine_id,
                    "display_name": spec.display_name,
                    "description": spec.description,
                    "available": available,
                    "status_message": reason,
                    "supported_aspect_ratios": list(spec.supported_aspect_ratios),
                    "features": list(spec.features),
                    "is_legacy": spec.is_legacy,
                    "requires_external_api": spec.requires_external_api,
                    "cost_tier": spec.cost_tier,
                }
            )
        return results

    def validate_engine_config(
        self,
        engine_id: str,
        aspect_ratio: str = "16:9",
        require_available: bool = True,
    ) -> EngineSpec:
        """Validate that the engine exists, is available, and supports the aspect ratio."""
        spec = self.get_engine(engine_id)
        if require_available:
            available, reason = spec.is_available()
            if not available:
                raise EngineUnavailableError(
                    f"Engine '{spec.engine_id}' is currently unavailable: {reason}"
                )
        if aspect_ratio not in spec.supported_aspect_ratios:
            supported = ", ".join(spec.supported_aspect_ratios)
            raise UnsupportedAspectRatioError(
                f"Engine '{spec.engine_id}' does not support aspect ratio '{aspect_ratio}'. "
                f"Supported: {supported}"
            )
        return spec

    def resolve_engine(
        self,
        requested_mode: Optional[str] = None,
        project_config: Optional[Dict[str, object]] = None,
        aspect_ratio: str = "16:9",
    ) -> EngineSpec:
        """Deterministically resolve the engine for a project.

        Rules:
        - If neither requested_mode nor project_config specifies an engine,
          default to `classic` so old projects preserve their original look.
        - If mode is `auto`, select the best *local free* available engine that
          supports the requested aspect ratio:
          hybrid_2_5d_dynamic -> kokbisa_studio -> classic.
        - Never silently fall back to an external or paid API engine.
        """
        raw_mode = requested_mode
        if not raw_mode and project_config:
            cfg_mode = project_config.get("animation_engine_mode")
            if isinstance(cfg_mode, str) and cfg_mode.strip():
                raw_mode = cfg_mode

        if not raw_mode or not raw_mode.strip():
            return self.validate_engine_config(LEGACY_ENGINE_ID, aspect_ratio=aspect_ratio)

        normalized = raw_mode.strip().lower()
        if normalized == "auto":
            preference_order = ("hybrid_2_5d_dynamic", "kokbisa_studio", "classic")
            for candidate_id in preference_order:
                if candidate_id not in self._engines:
                    continue
                spec = self._engines[candidate_id]
                if spec.requires_external_api:
                    continue
                available, _ = spec.is_available()
                if available and aspect_ratio in spec.supported_aspect_ratios:
                    return spec
            raise EngineUnavailableError(
                f"No free local animation engine is available for aspect ratio '{aspect_ratio}'."
            )

        return self.validate_engine_config(normalized, aspect_ratio=aspect_ratio)

# ============================================================
# Added Mode: KokBisa Flat Vector Motion (Free Procedural)
# 100% Free & Open Source (Pillow / SVG + FFmpeg)
# ============================================================
KOKBISA_FLAT_VECTOR_ID = "kokbisa_flat_vector_free"
KOKBISA_FLAT_VECTOR_LABEL = "KokBisa Flat Vector Motion (Free Procedural)"

def get_kokbisa_flat_vector_spec():
    return {
        "id": KOKBISA_FLAT_VECTOR_ID,
        "label": KOKBISA_FLAT_VECTOR_LABEL,
        "module": "visual.flat_vector.motion_director",
        "paid_api_required": False,
        "features": [
            "varied_scene_types",
            "multi_layer_compositing",
            "easing_curves",
            "camera_drift",
            "transitions_slide_wipe_cross_zoom",
        ],
    }
