"""Unit tests for Phase 1 foundation: settings, cost guardrails, and checkpoints."""

from pathlib import Path
import pytest

from ai.gemini_client import CostGuardError, GeminiClient
from config.model_config import is_model_allowed
from core.project_manager import ProjectManager, slugify_topic


def test_slugify_topic() -> None:
    assert slugify_topic("Why Do We Get Brain Freeze?") == "why_do_we_get_brain_freeze"
    assert slugify_topic("   ") == "untitled_science_video"


def test_model_allowlist_and_cost_guard() -> None:
    assert is_model_allowed("gemini-2.5-flash", free_only_mode=True) is True
    assert is_model_allowed("gemini-2.5-flash-lite", free_only_mode=True) is True
    assert is_model_allowed("veo-3.0-generate-preview", free_only_mode=True) is False

    client = GeminiClient(api_key="dummy_key_for_unit_test", free_only_mode=True)
    with pytest.raises(CostGuardError):
        client._validate_request_safety("veo-3.0-generate-preview", use_paid_tools=False)

    with pytest.raises(CostGuardError):
        client._validate_request_safety("gemini-2.5-flash", use_paid_tools=True)


def test_project_checkpoint_persistence(tmp_path: Path) -> None:
    pm = ProjectManager(projects_dir=tmp_path / "projects", output_dir=tmp_path / "output")
    cp, proj_dir, out_dir = pm.create_or_load_project("How Do Black Holes Evaporate?")
    assert cp.slug == "how_do_black_holes_evaporate"
    assert (proj_dir / "checkpoint.json").exists()
    assert out_dir.exists()

    cp.completed_stages.append("Initializing")
    pm.save_checkpoint(cp, proj_dir)

    reloaded, _, _ = pm.create_or_load_project("How Do Black Holes Evaporate?")
    assert "Initializing" in reloaded.completed_stages