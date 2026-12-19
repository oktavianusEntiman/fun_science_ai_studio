"""Model registry and strict free-tier guardrail definitions."""

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class ModelSpec:
    """Metadata and cost-safety classification for a Gemini model."""

    model_id: str
    display_name: str
    free_tier_eligible: bool
    recommended_for: str
    max_output_tokens: int


# Prefix model media/khusus yang berbayar dan harus diblokir saat FREE_ONLY_MODE=true
PAID_ONLY_PREFIXES = (
    "veo-",
    "imagen-",
    "lyria-",
    "gemini-2.5-pro-preview-tts",
    "gemini-2.5-flash-preview-tts",
)

SUPPORTED_MODELS: Dict[str, ModelSpec] = {
    "gemini-4-hydrogen": ModelSpec(
        model_id="gemini-4-hydrogen",
        display_name="Gemini 4 Hydrogen (Fast & Cost-Efficient)",
        free_tier_eligible=True,
        recommended_for="Full script writing, structured research, storyboard JSON, SEO",
        max_output_tokens=8192,
    ),
    "gemini-3.5-flash-lite": ModelSpec(
        model_id="gemini-3.5-flash-lite",
        display_name="Gemini 3.5 Flash-Lite (Fast & Free-Tier Eligible)",
        free_tier_eligible=True,
        recommended_for="Script writing, structured research, storyboard JSON, SEO",
        max_output_tokens=8192,
    ),
    "gemini-2.5-flash-lite": ModelSpec(
        model_id="gemini-2.5-flash-lite",
        display_name="Gemini 2.5 Flash-Lite (Fast & High Free-Tier Quota)",
        free_tier_eligible=True,
        recommended_for="Title ideation, metadata, fast validation checks",
        max_output_tokens=8192,
    ),
    "gemini-3.8-flash": ModelSpec(
        model_id="gemini-3.8-flash",
        display_name="Gemini 3.8 Flash (Complex Reasoning - Tighter Free Quota)",
        free_tier_eligible=True,
        recommended_for="Deep scientific fact-checking and complex script structuring",
        max_output_tokens=8192,
    ),
}


def get_allowed_models(free_only_mode: bool = True) -> List[ModelSpec]:
    """Return models permitted under the active cost-protection mode."""
    if free_only_mode:
        return [spec for spec in SUPPORTED_MODELS.values() if spec.free_tier_eligible]
    return list(SUPPORTED_MODELS.values())


def is_model_allowed(model_id: str, free_only_mode: bool = True) -> bool:
    """Check whether a model ID is allowed under current cost settings."""
    clean_id = model_id.strip().removeprefix("models/")
    if not clean_id:
        return False

    if free_only_mode:
        # Blokir eksplisit model video/gambar/audio berbayar
        if any(clean_id.startswith(prefix) for prefix in PAID_ONLY_PREFIXES):
            return False

    spec = SUPPORTED_MODELS.get(clean_id)
    if spec is not None:
        return spec.free_tier_eligible if free_only_mode else True

    # Izinkan model teks Gemini standar lainnya yang ada di akun AI Studio user
    # (validasi ketersediaan & kuota tetap ditangani oleh API Gemini)
    return clean_id.startswith("gemini-")

