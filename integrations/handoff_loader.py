"""Loader & adapter paket produksi terstandar (Intelligence v1.0/v2.0 + Manual Topic)."""

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class StudioProductionBrief:
    """Representasi paket produksi terstandar untuk mode Intelligence maupun Manual."""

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
    source_type: str = "intelligence"  # "intelligence" | "manual"
    schema_version: str = "1.0"
    handoff_id: str = ""
    topic_name: str = ""
    thumbnail_concepts: list[dict[str, Any]] = field(default_factory=list)
    recommended_thumbnail_concept: dict[str, Any] | None = None
    scientific_verification_notes: list[dict[str, Any]] = field(default_factory=list)
    data_limitations: list[str] = field(default_factory=list)
    model_metadata: dict[str, Any] = field(default_factory=dict)
    raw_payload: dict[str, Any] = field(default_factory=dict)

    def to_script_prompt_context(self) -> str:
        """Menyusun konteks terstruktur untuk memandu generator naskah & storyboard."""
        structure = self.storytelling_structure
        act_2 = "\n".join(f"- {q}" for q in structure.get("act_2_core_mechanism", []))
        act_3 = "\n".join(f"- {q}" for q in structure.get("act_3_gap_deep_dive", []))
        metaphors = "\n".join(f"- {m}" for m in self.visual_metaphors)
        notes = "\n".join(
            f"- {n.get('note', str(n)) if isinstance(n, dict) else str(n)}"
            for n in self.scientific_verification_notes
        )

        return (
            f"TOPIC NAME: {self.topic_name or self.selected_title}\n"
            f"SELECTED TITLE: {self.selected_title}\n"
            f"NICHE: {self.niche_category}\n"
            f"TARGET DURATION: {self.target_duration_minutes} minutes\n"
            f"OPENING 15s HOOK (USE THIS TO START):\n{self.opening_hook_15s}\n\n"
            f"ACT 1 (MYSTERY SETUP):\n{structure.get('act_1_mystery_setup', '')}\n\n"
            f"ACT 2 (CORE MECHANISM QUESTIONS TO ANSWER):\n{act_2}\n\n"
            f"ACT 3 (COMPETITOR GAPS TO COVER):\n{act_3}\n\n"
            f"ACT 4 (TAKEAWAY & CTA):\n{structure.get('act_4_takeaway_and_cta', '')}\n\n"
            f"RECOMMENDED 2D FLAT-VECTOR VISUAL METAPHORS:\n{metaphors}\n\n"
            f"DIFFERENTIATION STRATEGY:\n{self.differentiation_strategy}\n\n"
            f"SCIENTIFIC VERIFICATION NOTES:\n{notes}"
        )

    def to_seo_metadata_dict(self) -> dict[str, Any]:
        """Mengembalikan metadata SEO awal dari handoff Intelligence."""
        return {
            "title": self.selected_title,
            "alternative_titles": self.alternative_titles,
            "description": self.seo_description,
            "tags": self.tags,
            "primary_keyword": self.primary_keyword,
            "secondary_keywords": self.secondary_keywords,
            "chapters": self.video_chapters,
            "thumbnail_concept": self.recommended_thumbnail_concept,
            "source": "fizzletheory_intelligence_handoff" if self.source_type == "intelligence" else "manual",
        }

    def to_provenance_dict(self, studio_model: str = "") -> dict[str, Any]:
        """Mencatat jejak asal produksi untuk laporan kualitas."""
        base: dict[str, Any] = {
            "source_type": self.source_type,
            "topic": self.topic_name or self.selected_title,
            "selected_title": self.selected_title,
            "studio_model": studio_model,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        if self.source_type == "intelligence":
            base["handoff_id"] = self.handoff_id
            base["schema_version"] = self.schema_version
            base["intelligence_model"] = self.model_metadata.get("model", "unknown")
        return base


def create_manual_content_brief(topic: str, niche_category: str = "Fun Science") -> StudioProductionBrief:
    """Adapter Mode B: membuat ContentBrief standar dari topik manual tanpa file JSON."""
    clean_topic = topic.strip()
    if not clean_topic:
        raise ValueError("Topik manual tidak boleh kosong.")
    slug = "".join(c if c.isalnum() or c == "-" else "-" for c in clean_topic.lower()).strip("-")
    return StudioProductionBrief(
        topic_id=0,
        topic_slug=slug or "manual-topic",
        niche_category=niche_category,
        selected_title=clean_topic,
        alternative_titles=[],
        primary_keyword=clean_topic.lower(),
        secondary_keywords=[],
        seo_description="",
        tags=[],
        video_chapters=[],
        opening_hook_15s="",
        content_brief_summary="",
        storytelling_structure={},
        visual_metaphors=[],
        differentiation_strategy="",
        source_type="manual",
        schema_version="2.0",
        topic_name=clean_topic,
    )


def load_studio_handoff(json_path: str | Path) -> StudioProductionBrief:
    """Membaca & menormalisasi JSON handoff Intelligence (mendukung v1.0 dan v2.0)."""
    path = Path(json_path)
    if not path.exists():
        raise FileNotFoundError(f"File studio handoff tidak ditemukan: {path}")

    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("target_pipeline") != "fun_science_studio":
        raise ValueError(
            f"Target pipeline tidak cocok: {data.get('target_pipeline')!r} (harus 'fun_science_studio')"
        )

    schema_version = str(data.get("schema_version", "1.0"))
    topic_v2 = data.get("topic", {})
    opp_v2 = data.get("opportunity", {})
    strat_v2 = data.get("content_strategy", {})
    research_v2 = data.get("research", {})
    seo_v2 = data.get("seo", {})
    thumb_v2 = data.get("thumbnail", {})

    meta = data.get("production_metadata", {})
    blueprint = data.get("script_blueprint", {})
    evidence = data.get("intelligence_evidence", {})
    structure = strat_v2.get("storytelling_structure") or blueprint.get("storytelling_structure", {})

    raw_alts = topic_v2.get("alternative_titles") or meta.get("alternative_titles", [])
    alt_titles = [
        item["title"] if isinstance(item, dict) and "title" in item else str(item)
        for item in raw_alts
    ]

    thumb_concepts = thumb_v2.get("concepts") or blueprint.get("thumbnail_concepts", [])
    rec_thumb = thumb_v2.get("recommended_concept") or (thumb_concepts[0] if thumb_concepts else None)

    raw_limits = research_v2.get("data_limitations")
    if isinstance(raw_limits, list):
        data_limits = [str(x) for x in raw_limits]
    else:
        lim = evidence.get("data_limitations", "")
        data_limits = [str(lim)] if lim else []

    verif_notes = research_v2.get("scientific_verification_notes") or blueprint.get("scientific_verification_notes", [])
    visual_metaphors = strat_v2.get("visual_metaphors") or list(structure.get("visual_metaphors", []))

    return StudioProductionBrief(
        topic_id=int(topic_v2.get("topic_id", meta.get("topic_id", 0))),
        topic_slug=str(topic_v2.get("topic_slug", meta.get("topic_slug", ""))),
        topic_name=str(topic_v2.get("topic_name", meta.get("selected_title", ""))),
        niche_category=str(topic_v2.get("niche_category", meta.get("niche_category", "Fun Science"))),
        selected_title=str(topic_v2.get("selected_title", meta.get("selected_title", ""))),
        alternative_titles=alt_titles,
        primary_keyword=str(seo_v2.get("primary_keyword", meta.get("primary_keyword", ""))),
        secondary_keywords=list(seo_v2.get("secondary_keywords", meta.get("secondary_keywords", []))),
        seo_description=str(seo_v2.get("description", meta.get("seo_description", ""))),
        tags=list(seo_v2.get("tags", meta.get("tags", []))),
        video_chapters=list(seo_v2.get("chapters", meta.get("video_chapters", []))),
        opening_hook_15s=str(strat_v2.get("opening_hook", blueprint.get("opening_hook_15s", ""))),
        content_brief_summary=str(strat_v2.get("content_brief_summary", blueprint.get("content_brief_summary", ""))),
        storytelling_structure=structure,
        visual_metaphors=list(visual_metaphors),
        differentiation_strategy=str(strat_v2.get("differentiation_strategy", blueprint.get("differentiation_strategy", ""))),
        target_duration_minutes=float(strat_v2.get("target_duration_minutes", structure.get("target_duration_minutes", 9.5))),
        opportunity_score=opp_v2.get("opportunity_score", evidence.get("opportunity_score")),
        confidence_level=str(opp_v2.get("confidence_level", evidence.get("confidence_level", "medium"))),
        source_type="intelligence",
        schema_version=schema_version,
        handoff_id=str(data.get("handoff_id", "")),
        thumbnail_concepts=list(thumb_concepts),
        recommended_thumbnail_concept=rec_thumb,
        scientific_verification_notes=list(verif_notes),
        data_limitations=data_limits,
        model_metadata=dict(data.get("model_metadata", {})),
        raw_payload=data,
    )
