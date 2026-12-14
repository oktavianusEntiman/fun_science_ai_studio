"""Generates and evaluates 5 American English YouTube title candidates."""

from typing import List
from pydantic import BaseModel, Field

from ai.gemini_client import GeminiClient
from ai.research_engine import ResearchDossier
from core.cache_manager import CacheManager


class TitleScores(BaseModel):
    curiosity: int = Field(ge=1, le=10)
    search_relevance: int = Field(ge=1, le=10)
    clarity: int = Field(ge=1, le=10)
    audience_appeal: int = Field(ge=1, le=10)
    accuracy: int = Field(ge=1, le=10)
    click_potential: int = Field(ge=1, le=10)


class TitleCandidate(BaseModel):
    title: str
    scores: TitleScores
    total_score: int
    rationale: str


class TitlePackage(BaseModel):
    topic: str
    candidates: List[TitleCandidate]
    selected_index: int = 0
    selected_title: str
    selection_explanation: str


class TitleGenerator:
    """Generates 5 curiosity-driven, non-clickbait US YouTube titles and selects the best."""

    def __init__(self, client: GeminiClient, cache: CacheManager) -> None:
        self.client = client
        self.cache = cache

    def run(self, topic: str, dossier: ResearchDossier, force_refresh: bool = False) -> TitlePackage:
        cache_payload = {"topic": topic.strip().lower(), "model": self.client.default_model, "v": 1}
        if not force_refresh:
            cached = self.cache.get("titles", cache_payload)
            if cached:
                return TitlePackage(**cached)

        prompt = f"""You are a YouTube packaging strategist for a US science explainer channel (similar in tone to Kurzgesagt, Vox, or TED-Ed, but completely original).
Topic: "{topic}"
Core Question: "{dossier.core_scientific_question}"
Key Mechanism: "{dossier.verified_key_facts[0] if dossier.verified_key_facts else topic}"

Generate 5 distinct YouTube video title candidates in natural American English.
Rules:
- Create genuine intellectual curiosity without misleading clickbait or exaggerated claims.
- Keep titles concise (ideally 45-65 characters) and natural for US viewers.
- Integrate realistic search terms naturally.
- Score each candidate from 1 to 10 on: curiosity, search_relevance, clarity, audience_appeal, accuracy, click_potential.

Return strictly valid JSON:
{{
  "topic": "{topic}",
  "candidates": [
    {{
      "title": "Candidate title here",
      "scores": {{
        "curiosity": 9,
        "search_relevance": 8,
        "clarity": 9,
        "audience_appeal": 9,
        "accuracy": 10,
        "click_potential": 8
      }},
      "total_score": 53,
      "rationale": "Brief 1-sentence evaluation"
    }}
  ],
  "selected_index": 0,
  "selected_title": "Best candidate title",
  "selection_explanation": "Brief 2-sentence explanation of why this title won."
}}"""

        raw = self.client.generate_json(
            prompt=prompt,
            stage="Generating Titles",
            temperature=0.6,
            max_output_tokens=3072,
        )
        package = TitlePackage(**raw)
        if package.candidates:
            # Ensure total_score matches sum and selected_index is valid
            for cand in package.candidates:
                s = cand.scores
                cand.total_score = (
                    s.curiosity
                    + s.search_relevance
                    + s.clarity
                    + s.audience_appeal
                    + s.accuracy
                    + s.click_potential
                )
            best_idx = max(range(len(package.candidates)), key=lambda i: package.candidates[i].total_score)
            package.selected_index = best_idx
            package.selected_title = package.candidates[best_idx].title

        self.cache.set("titles", cache_payload, package.model_dump())
        return package