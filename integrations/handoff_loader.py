"""Loader paket produksi JSON dari fizzletheory-intelligence untuk fun_science_studio."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class StudioProductionBrief:
    """Representasi paket produksi siap pakai dari FizzleTheory Intelligence."""

    topic_id: int
    topic_slug: str
    niche_category: str
    selected_title: str
    alternative_titles: list[str]
    primary_keyword: str
    secondary_keywords: list[str]
    seo_description: str
    tags: list[str]
    video_chapters: list[dict[str, str]]
    opening_hook_15s: str
    content_brief_summary: str
    storytelling_structure: dict[str, Any]
    visual_metaphors: list[str]
    differentiation_strategy: str
    target_duration_minutes: float = 9.5
    opportunity_score: float | None = None
    confidence_level: str = "medium"
    raw_payload: dict[str, Any] = field(default_factory=dict)

    def to_script_prompt_context(self) -> str:
        """Menyusun konteks terstruktur untuk memandu generator naskah & storyboard."""
        structure = self.storytelling_structure
        act_2 = "\n".join(f"- {q}" for q in structure.get("act_2_core_mechanism", []))
        act_3 = "\n".join(f"- {q}" for q in structure.get("act_3_gap_deep_dive", []))
        metaphors = "\n".join(f"- {m}" for m in self.visual_metaphors)

        return (
            f"TOPIC TITLE: {self.selected_title}\n"
            f"NICHE: {self.niche_category}\n"
            f"TARGET DURATION: {self.target_duration_minutes} minutes\n"
            f"OPENING 15s HOOK (USE THIS TO START):\n{self.opening_hook_15s}\n\n"
            f"ACT 1 (MYSTERY SETUP):\n{structure.get('act_1_mystery_setup', '')}\n\n"
            f"ACT 2 (CORE MECHANISM QUESTIONS TO ANSWER):\n{act_2}\n\n"
            f"ACT 3 (COMPETITOR GAPS TO COVER):\n{act_3}\n\n"
            f"ACT 4 (TAKEAWAY & CTA):\n{structure.get('act_4_takeaway_and_cta', '')}\n\n"
            f"RECOMMENDED 2D FLAT-VECTOR VISUAL METAPHORS:\n{metaphors}\n\n"
            f"DIFFERENTIATION STRATEGY:\n{self.differentiation_strategy}"
        )

    def to_seo_metadata_dict(self) -> dict[str, Any]:
        """Mengembalikan metadata SEO matang sehingga tahap SEO AI bisa dilewati (0 token)."""
        return {
            "title": self.selected_title,
            "alternative_titles": self.alternative_titles,
            "description": self.seo_description,
            "tags": self.tags,
            "primary_keyword": self.primary_keyword,
            "secondary_keywords": self.secondary_keywords,
            "chapters": self.video_chapters,
            "source": "fizzletheory_intelligence_handoff",
        }


def load_studio_handoff(json_path: str | Path) -> StudioProductionBrief:
    """Membaca dan memvalidasi file JSON dari reports/studio_handoff/<slug>.json."""
    path = Path(json_path)
    if not path.exists():
        raise FileNotFoundError(f"File studio handoff tidak ditemukan: {path}")

    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("target_pipeline") != "fun_science_studio":
        raise ValueError(
            f"Target pipeline tidak cocok: {data.get('target_pipeline')!r} (harus 'fun_science_studio')"
        )

    meta = data["production_metadata"]
    blueprint = data["script_blueprint"]
    evidence = data.get("intelligence_evidence", {})
    structure = blueprint.get("storytelling_structure", {})

    alt_titles = [
        item["title"]
        for item in meta.get("alternative_titles", [])
        if isinstance(item, dict) and "title" in item
    ]

    return StudioProductionBrief(
        topic_id=int(meta["topic_id"]),
        topic_slug=str(meta["topic_slug"]),
        niche_category=str(meta.get("niche_category", "Fun Science")),
        selected_title=str(meta["selected_title"]),
        alternative_titles=alt_titles,
        primary_keyword=str(meta.get("primary_keyword", "")),
        secondary_keywords=list(meta.get("secondary_keywords", [])),
        seo_description=str(meta.get("seo_description", "")),
        tags=list(meta.get("tags", [])),
        video_chapters=list(meta.get("video_chapters", [])),
        opening_hook_15s=str(blueprint.get("opening_hook_15s", "")),
        content_brief_summary=str(blueprint.get("content_brief_summary", "")),
        storytelling_structure=structure,
        visual_metaphors=list(structure.get("visual_metaphors", [])),
        differentiation_strategy=str(blueprint.get("differentiation_strategy", "")),
        target_duration_minutes=float(structure.get("target_duration_minutes", 9.5)),
        opportunity_score=evidence.get("opportunity_score"),
        confidence_level=str(evidence.get("confidence_level", "medium")),
        raw_payload=data,
    )