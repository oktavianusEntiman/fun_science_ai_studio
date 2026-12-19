"""Application settings, directory layout, and environment persistence."""

import os
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv, set_key
from pydantic import BaseModel, Field


BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"


def _clean_env_val(raw: Optional[str], default: str = "") -> str:
    """Strip whitespace and surrounding single/double quotes from .env values."""
    if raw is None:
        return default
    cleaned = raw.strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ("'", '"'):
        cleaned = cleaned[1:-1].strip()
    return cleaned or default


class AppSettings(BaseModel):
    """Validated runtime configuration for the studio."""

    thinking_level: str = Field(default="LOW")  # LOW | MEDIUM | HIGH
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-4-hydrogen")
    free_only_mode: bool = Field(default=True)
    target_wpm: int = Field(default=148, ge=120, le=180)
    target_resolution: str = Field(default="1920x1080")
    animation_engine_mode: str = "procedural_chibi"  # Pilihan: "procedural_chibi" | "ai_scene_illustrator"
    target_fps: int = Field(default=30)
    min_duration_seconds: int = Field(default=510)  # 8 minutes 30 seconds
    target_duration_seconds: int = Field(default=660)  # 11 minutes

    # Local workspace directories
    projects_dir: Path = Field(default=BASE_DIR / "projects")
    output_dir: Path = Field(default=BASE_DIR / "output")
    cache_dir: Path = Field(default=BASE_DIR / "cache")
    logs_dir: Path = Field(default=BASE_DIR / "logs")
    assets_dir: Path = Field(default=BASE_DIR / "assets")

    def ensure_directories(self) -> None:
        """Create required local workspace directories if missing."""
        for directory in (
            self.projects_dir,
            self.output_dir,
            self.cache_dir,
            self.logs_dir,
            self.assets_dir,
            self.assets_dir / "characters",
            self.assets_dir / "backgrounds",
            self.assets_dir / "music",
            self.assets_dir / "sound_effects",
            self.assets_dir / "fonts",
            self.assets_dir / "flow_imports",
        ):
            directory.mkdir(parents=True, exist_ok=True)


def load_settings() -> AppSettings:
    """Load configuration from .env and environment variables."""
    if ENV_PATH.exists():
        load_dotenv(dotenv_path=ENV_PATH, override=True)

    thinking_level = _clean_env_val(os.getenv("THINKING_LEVEL"), "LOW").upper()
    if thinking_level not in ("LOW", "MEDIUM", "HIGH"):
        thinking_level = "LOW"

    anim_mode = _clean_env_val(os.getenv("ANIMATION_ENGINE_MODE"), "procedural_chibi").lower()
    if anim_mode not in ("kokbisa_studio", "procedural_chibi", "ai_scene_illustrator", "classic", "hybrid_2_5d_dynamic", "auto"):
        anim_mode = "procedural_chibi"

    raw_free_mode = _clean_env_val(os.getenv("FREE_ONLY_MODE"), "true").lower()
    free_only_mode = raw_free_mode not in ("false", "0", "no", "off")

    try:
        target_wpm = int(_clean_env_val(os.getenv("TARGET_WPM"), "148"))
    except ValueError:
        target_wpm = 148

    settings = AppSettings(
        thinking_level=thinking_level,
        gemini_api_key=_clean_env_val(os.getenv("GEMINI_API_KEY"), ""),
        gemini_model=_clean_env_val(os.getenv("GEMINI_MODEL"), "gemini-4-hydrogen"),
        free_only_mode=free_only_mode,
        target_wpm=target_wpm,
        animation_engine_mode=anim_mode,
    )
    settings.ensure_directories()
    return settings


def save_env_settings(
    api_key: Optional[str] = None,
    model: Optional[str] = None,
    free_only_mode: Optional[bool] = None,
    thinking_level: Optional[str] = None,
    animation_engine_mode: Optional[str] = None,
) -> AppSettings:
    """Persist updated configuration safely to the local .env file."""
    if not ENV_PATH.exists():
        ENV_PATH.touch()

    if api_key is not None:
        set_key(str(ENV_PATH), "GEMINI_API_KEY", _clean_env_val(api_key), quote_mode="never")
    if model is not None:
        set_key(str(ENV_PATH), "GEMINI_MODEL", _clean_env_val(model), quote_mode="never")
    if free_only_mode is not None:
        set_key(
            str(ENV_PATH),
            "FREE_ONLY_MODE",
            "true" if free_only_mode else "false",
            quote_mode="never",
        )
    if thinking_level is not None:
        set_key(
            str(ENV_PATH),
            "THINKING_LEVEL",
            _clean_env_val(thinking_level).upper(),
            quote_mode="never",
        )
    if animation_engine_mode is not None:
        set_key(
            str(ENV_PATH),
            "ANIMATION_ENGINE_MODE",
            _clean_env_val(animation_engine_mode).lower(),
            quote_mode="never",
        )

    return load_settings()

