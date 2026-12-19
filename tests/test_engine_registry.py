"""Acceptance tests for AnimationEngineManager and engine registry behavior."""

import pytest

from visual.engine_registry import (
    AnimationEngineManager,
    EngineRegistryError,
    EngineSpec,
    EngineUnavailableError,
    UnknownEngineError,
    UnsupportedAspectRatioError,
)


def test_default_engines_registered():
    manager = AnimationEngineManager()
    ids = {item["engine_id"] for item in manager.get_available_engines()}
    assert {"classic", "kokbisa_studio", "ai_scene_illustrator", "hybrid_2_5d_dynamic"}.issubset(ids)


def test_legacy_alias_resolves_to_classic():
    manager = AnimationEngineManager()
    spec = manager.get_engine("procedural_chibi")
    assert spec.engine_id == "classic"
    assert spec.is_legacy is True


def test_old_project_without_engine_defaults_to_classic():
    manager = AnimationEngineManager()
    spec = manager.resolve_engine(requested_mode=None, project_config={}, aspect_ratio="16:9")
    assert spec.engine_id == "classic"


def test_unknown_engine_rejected():
    manager = AnimationEngineManager()
    with pytest.raises(UnknownEngineError):
        manager.get_engine("non_existent_engine_xyz")


def test_unsupported_aspect_ratio_rejected():
    manager = AnimationEngineManager()
    # kokbisa_studio declares 16:9 only
    with pytest.raises(UnsupportedAspectRatioError):
        manager.validate_engine_config(
            "kokbisa_studio",
            aspect_ratio="9:16",
            require_available=False,
        )


def test_auto_mode_never_selects_external_api_engine():
    manager = AnimationEngineManager()
    spec = manager.resolve_engine(requested_mode="auto", aspect_ratio="16:9")
    assert spec.requires_external_api is False
    assert spec.cost_tier == "free_local"


def test_missing_engine_module_reports_unavailable():
    manager = AnimationEngineManager(register_defaults=False)
    manager.register_engine(
        EngineSpec(
            engine_id="broken_engine",
            display_name="Broken Engine",
            description="Points to missing module",
            module_path="visual.does_not_exist_module",
            class_name="MissingClass",
        )
    )
    with pytest.raises(EngineUnavailableError):
        manager.validate_engine_config("broken_engine", aspect_ratio="16:9", require_available=True)


def test_duplicate_registration_rejected():
    manager = AnimationEngineManager()
    spec = manager.get_engine("classic")
    with pytest.raises(EngineRegistryError):
        manager.register_engine(spec, overwrite=False)
