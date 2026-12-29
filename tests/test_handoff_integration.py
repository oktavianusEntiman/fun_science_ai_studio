"""Integration regression tests untuk dual-mode handoff (Intelligence v1/v2 & Manual)."""

import json
from pathlib import Path
import pytest

from integrations.handoff_loader import (
    StudioProductionBrief,
    create_manual_content_brief,
    load_studio_handoff,
)


def _sample_v2_payload() -> dict:
    return {
        "schema_version": "2.0",
        "handoff_id": "brain-freeze-20261229010000",
        "source": "intelligence",
        "source_platform": "fizzletheory-intelligence",
        "target_pipeline": "fun_science_studio",
        "model_metadata": {
            "provider": "google",
            "model": "gemini-3.5-flash",
            "model_version": "gemini-3.5-flash",
            "generated_at": "2026-12-29T01:00:00+00:00",
        },
        "topic": {
            "topic_id": 1,
            "topic_slug": "why-do-we-get-brain-freeze",
            "topic_name": "Why Do We Get Brain Freeze?",
            "niche_category": "Fun Science",
            "selected_title": "Why Do We Get Brain Freeze? The Surprising Science Explained",
            "alternative_titles": [
                {"rank": 1, "title": "Why Do We Get Brain Freeze? The Surprising Science Explained"},
                {"rank": 2, "title": "The Hidden Biology Behind Brain Freeze"},
            ],
        },
        "opportunity": {
            "opportunity_score": 67.19,
            "confidence_level": "high",
            "scoring_method": "weighted_demand_momentum_relevance_competition",
            "score_explanation": "COLD_START mode.",
        },
        "content_strategy": {
            "content_brief_summary": "Explain sphenopalatine ganglioneuralgia simply.",
            "opening_hook": "Ever taken a sip of an ice-cold slushie and regretted it immediately?",
            "storytelling_structure": {
                "target_duration_minutes": 9.5,
                "act_1_mystery_setup": "Relatable slushie moment.",
                "act_2_core_mechanism": ["What happens to blood vessels on the roof of your mouth?"],
                "act_3_gap_deep_dive": ["Why does the pain feel like it is in your forehead?"],
                "act_4_takeaway_and_cta": "Press your tongue to the roof of your mouth.",
            },
            "differentiation_strategy": "Use crisp 2D cutaway animations.",
            "visual_metaphors": ["Cutaway diagram of the palate with thermal arrows."],
            "target_duration_minutes": 9.5,
        },
        "research": {
            "scientific_verification_notes": [
                {"source_type": "peer_reviewed_verification_required", "note": "Verify exact nerve pathway."}
            ],
            "data_limitations": ["COLD_START MODE"],
        },
        "seo": {
            "primary_keyword": "why do we get brain freeze",
            "secondary_keywords": ["brain freeze science"],
            "description": "Discover the science behind brain freeze.",
            "tags": ["brain freeze", "fun science"],
            "chapters": [{"timestamp": "00:00", "title": "The Cold Open"}],
        },
        "thumbnail": {
            "concepts": [{"concept_id": "primary", "description": "Split head thermal visual", "headline": "WAIT... HOW?"}],
            "recommended_concept": {"concept_id": "primary", "description": "Split head thermal visual", "headline": "WAIT... HOW?"},
        },
    }


def test_load_v2_handoff_and_provenance(tmp_path: Path) -> None:
    fpath = tmp_path / "brain_freeze_v2.json"
    fpath.write_text(json.dumps(_sample_v2_payload()), encoding="utf-8")

    brief = load_studio_handoff(fpath)
    assert isinstance(brief, StudioProductionBrief)
    assert brief.source_type == "intelligence"
    assert brief.schema_version == "2.0"
    assert brief.handoff_id == "brain-freeze-20261229010000"
    assert brief.opportunity_score == 67.19
    assert brief.recommended_thumbnail_concept is not None
    assert "Cutaway diagram" in brief.to_script_prompt_context()
    assert "Verify exact nerve pathway" in brief.to_script_prompt_context()

    prov = brief.to_provenance_dict(studio_model="gemini-3.5-flash")
    assert prov["source_type"] == "intelligence"
    assert prov["intelligence_model"] == "gemini-3.5-flash"
    assert prov["handoff_id"] == "brain-freeze-20261229010000"


def test_load_legacy_v1_handoff(tmp_path: Path) -> None:
    legacy = {
        "schema_version": "1.0",
        "source_platform": "fizzletheory-intelligence",
        "target_pipeline": "fun_science_studio",
        "production_metadata": {
            "topic_id": 2,
            "topic_slug": "everyday-physics",
            "niche_category": "Physics",
            "selected_title": "Everyday Physics Explained",
            "alternative_titles": [{"rank": 1, "title": "Everyday Physics Explained"}],
            "primary_keyword": "everyday physics",
            "secondary_keywords": [],
            "seo_description": "Physics around us.",
            "tags": ["physics"],
            "video_chapters": [],
        },
        "script_blueprint": {
            "opening_hook_15s": "Physics is everywhere.",
            "content_brief_summary": "Summary.",
            "storytelling_structure": {"visual_metaphors": ["Arrow diagram"]},
            "differentiation_strategy": "Clear visuals.",
            "thumbnail_concepts": [],
            "scientific_verification_notes": [],
        },
        "intelligence_evidence": {
            "opportunity_score": 55.0,
            "confidence_level": "medium",
            "data_limitations": "Cold start.",
        },
    }
    fpath = tmp_path / "legacy_v1.json"
    fpath.write_text(json.dumps(legacy), encoding="utf-8")

    brief = load_studio_handoff(fpath)
    assert brief.source_type == "intelligence"
    assert brief.schema_version == "1.0"
    assert brief.selected_title == "Everyday Physics Explained"
    assert brief.visual_metaphors == ["Arrow diagram"]
    assert brief.data_limitations == ["Cold start."]


def test_manual_topic_adapter_independent() -> None:
    brief = create_manual_content_brief("How Do Magnets Work?")
    assert brief.source_type == "manual"
    assert brief.topic_name == "How Do Magnets Work?"
    assert brief.selected_title == "How Do Magnets Work?"
    assert brief.handoff_id == ""

    prov = brief.to_provenance_dict(studio_model="gemini-3.5-flash")
    assert prov["source_type"] == "manual"
    assert "handoff_id" not in prov


def test_invalid_manual_topic_rejected() -> None:
    with pytest.raises(ValueError):
        create_manual_content_brief("   ")


def test_wrong_target_pipeline_rejected(tmp_path: Path) -> None:
    fpath = tmp_path / "bad.json"
    fpath.write_text(json.dumps({"target_pipeline": "other_app"}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_studio_handoff(fpath)
