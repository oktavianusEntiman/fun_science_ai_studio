"""Generates YouTube SEO metadata, timestamps/chapters, mid-roll placement notes, and policy flags."""

from typing import List
from pydantic import BaseModel, Field

from ai.gemini_client import GeminiClient
from ai.research_engine import ResearchDossier
from ai.storyboard_generator import StoryboardPackage, format_timestamp
from core.cache_manager import CacheManager


class ChapterEntry(BaseModel):
    timestamp: str
    seconds: float
    title: str


class ThumbnailConcept(BaseModel):
    headline_text: str = Field(default="BRAIN FREEZE EXPLAINED")
    facial_expression: str = Field(default="surprised")
    focal_visual: str = Field(default="Stylized host with brain cold-stimulus diagram")


class YoutubePolicyNotes(BaseModel):
    altered_or_synthetic_disclosure_required: bool = Field(default=False)
    policy_rationale: str = Field(
        default="Original 2D educational diagrams and non-deceptive science narration."
    )


class SeoMetadataPackage(BaseModel):
    """Complete YouTube upload metadata package."""

    selected_title: str
    description: str
    tags: List[str] = Field(default_factory=list)
    chapters: List[ChapterEntry] = Field(default_factory=list)
    midroll_suggestions: List[str] = Field(default_factory=list)
    thumbnail_concept: ThumbnailConcept = Field(default_factory=ThumbnailConcept)
    youtube_policy_notes: YoutubePolicyNotes = Field(default_factory=YoutubePolicyNotes)


SEO_SYSTEM_PROMPT = """You are a senior YouTube growth & compliance strategist for the US English science explainer channel 'FizzleTheory' (tagline: 'Curiosity, with a Twist!').
Generate complete, policy-compliant YouTube upload metadata in American English:
- Engaging, keyword-rich YouTube description (with a strong 2-sentence hook above the fold, bulleted takeaways, scientific source credits, and closing with: "Welcome to FizzleTheory — Curiosity, with a Twist! Subscribe for weekly fun science explainers.").
- 18 to 25 high-intent YouTube search tags.
- High-contrast 1280x720 thumbnail concept (3-4 word text overlay, facial expression, focal visual).
- Honest YouTube policy compliance assessment (specifically whether synthetic/altered media disclosure is needed; standard 2D educational diagrams and non-deceptive narration do NOT require realistic synthetic manipulation labels)."""


class SeoGenerator:
    """Produces description, tags, chapters, mid-roll notes, and policy compliance metadata."""

    def __init__(self, client: GeminiClient, cache: CacheManager) -> None:
        self.client = client
        self.cache = cache

    @staticmethod
    def build_chapters_from_storyboard(storyboard: StoryboardPackage) -> List[ChapterEntry]:
        """Ensure YouTube chapter list always starts at 00:00 and maps cleanly to scenes."""
        chapters: List[ChapterEntry] = []
        seen_titles = set()
        for idx, scene in enumerate(storyboard.scenes):
            sec = 0.0 if idx == 0 else scene.start_seconds
            ts = format_timestamp(sec)
            clean_title = scene.chapter_title.strip() or f"Part {idx + 1}"
            if clean_title.lower() in seen_titles and idx > 0:
                clean_title = f"{clean_title} ({idx + 1})"
            seen_titles.add(clean_title.lower())
            chapters.append(ChapterEntry(timestamp=ts, seconds=sec, title=clean_title))
        return chapters

    @staticmethod
    def build_midroll_notes(total_seconds: float) -> List[str]:
        """Suggest natural narrative pause points for mid-roll ads if video >= 8 minutes."""
        if total_seconds < 480:
            return ["Video is under 8 minutes; YouTube mid-roll ads are not applicable."]
        first_break = format_timestamp(total_seconds * 0.34)
        second_break = format_timestamp(total_seconds * 0.68)
        return [
            f"Suggested Natural Break 1: {first_break} (at chapter transition after initial explanation)",
            f"Suggested Natural Break 2: {second_break} (before final synthesis/conclusion)",
            "Note: Final ad placement and monetization eligibility are controlled by YouTube.",
        ]

    def run(
        self,
        selected_title: str,
        dossier: ResearchDossier,
        storyboard: StoryboardPackage,
    ) -> SeoMetadataPackage:
        chapters = self.build_chapters_from_storyboard(storyboard)
        midrolls = self.build_midroll_notes(storyboard.total_duration_seconds)

        cache_payload = {
            "channel": "FizzleTheory",
            "title": selected_title,
            "topic": dossier.topic,
            "chapter_count": len(chapters),
        }
        cached = self.cache.get("seo_metadata", cache_payload)
        if cached:
            pkg = SeoMetadataPackage(**cached)
            pkg.chapters = chapters
            pkg.midroll_suggestions = midrolls
            return pkg

        chapter_block = "\n".join(f"{c.timestamp} {c.title}" for c in chapters)
        refs_block = "\n".join(
            f"- {r.title} ({getattr(r, 'source_name', None) or getattr(r, 'source', None) or getattr(r, 'publisher', 'Scientific Source')}, {getattr(r, 'year', 'n.d.')})"
            for r in dossier.references[:6]
        )

        prompt = (
            f"Channel: FizzleTheory | Tagline: Curiosity, with a Twist!\n"
            f"Selected Video Title: {selected_title}\n"
            f"Topic: {dossier.topic}\n"
            f"Core Question: {dossier.core_scientific_question}\n\n"
            f"Chapters to embed in description:\n{chapter_block}\n\n"
            f"Scientific References:\n{refs_block}\n\n"
            "Return JSON matching SeoMetadataPackage. Include the chapters block and scientific "
            "references inside the YouTube description, and end the description with:\n"
            "Welcome to FizzleTheory — Curiosity, with a Twist! Subscribe for weekly fun science explainers."
        )

        raw = self.client.generate_structured_json(
            prompt=prompt,
            system_instruction=SEO_SYSTEM_PROMPT,
            response_schema=SeoMetadataPackage,
            stage_name="SEO & Metadata Generation",
        )
        pkg = SeoMetadataPackage(**raw)
        pkg.selected_title = selected_title
        pkg.chapters = chapters
        pkg.midroll_suggestions = midrolls

        # Pastikan sign-off FizzleTheory selalu ada di akhir deskripsi
        sign_off = "Welcome to FizzleTheory — Curiosity, with a Twist! Subscribe for weekly fun science explainers."
        if "FizzleTheory" not in pkg.description:
            pkg.description = f"{pkg.description.strip()}\n\n{sign_off}"

        self.cache.set("seo_metadata", cache_payload, pkg.model_dump())
        return pkg