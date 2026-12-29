"""Automated scientific research structuring with strict anti-fabrication safeguards."""

from typing import List, Optional
from pydantic import BaseModel, Field

from ai.gemini_client import GeminiClient
from core.cache_manager import CacheManager


class SourceReference(BaseModel):
    """Represents a scientific reference or flagged claim requiring verification."""

    title: str
    institution_or_journal: str
    url: Optional[str] = None
    verified_url: bool = False
    needs_manual_verification: bool = True
    verification_note: str = ""


class ResearchDossier(BaseModel):
    """Structured scientific dossier guiding script accuracy."""

    topic: str
    core_scientific_question: str
    discipline: str
    established_consensus: List[str] = Field(default_factory=list)
    active_hypotheses_or_debates: List[str] = Field(default_factory=list)
    verified_key_facts: List[str] = Field(default_factory=list)
    numerical_claims: List[dict] = Field(default_factory=list)
    interesting_discoveries: List[str] = Field(default_factory=list)
    surprising_facts: List[str] = Field(default_factory=list)
    common_misconceptions: List[dict] = Field(default_factory=list)
    references: List[SourceReference] = Field(default_factory=list)


RESEARCH_SYSTEM_PROMPT = """You are a senior science researcher and fact-checker writing for an educational American YouTube channel.
CRITICAL INTEGRITY RULES:
1. Never invent, guess, or fabricate URLs, DOI numbers, study titles, or quotes.
2. Only include a URL if it is a real, canonical top-level educational or government resource page you are certain exists (e.g., https://www.nih.gov, https://www.nasa.gov, https://www.noaa.gov, https://www.si.edu). Otherwise set "url" to null, "verified_url" to false, and "needs_manual_verification" to true.
3. Clearly separate established scientific consensus from ongoing hypotheses.
4. For every numerical claim (temperatures, speeds, percentages, timelines), include the context and mark "needs_manual_verification": true if exact precision depends on a specific study.
5. Output strictly valid JSON matching the requested schema."""


class ResearchEngine:
    """Produces a fact-checked research dossier before script writing begins."""

    def __init__(self, client: GeminiClient, cache: CacheManager) -> None:
        self.client = client
        self.cache = cache

    def run(self, topic: str, force_refresh: bool = False, upstream_context: str = "") -> ResearchDossier:
        cache_payload = {"topic": topic.strip().lower(), "model": self.client.default_model, "has_upstream": bool(upstream_context.strip()), "v": 2}
        if not force_refresh:
            cached = self.cache.get("research", cache_payload)
            if cached:
                return ResearchDossier(**cached)

        upstream_block = ""
        if upstream_context.strip():
            upstream_block = f"""

UPSTREAM INTELLIGENCE EVIDENCE & VERIFICATION NOTES (PRESERVE & VERIFY, DO NOT DISCARD):
{upstream_context.strip()}
"""

        prompt = f"""Conduct structured scientific research for a 10-12 minute educational YouTube video aimed at a general US audience.
Topic: "{topic}"{upstream_block}

Return a JSON object with this exact structure:
{{
  "topic": "{topic}",
  "core_scientific_question": "Clear 1-sentence question",
  "discipline": "Primary scientific field(s)",
  "established_consensus": ["Well-established scientific facts agreed upon by experts"],
  "active_hypotheses_or_debates": ["Areas still being studied or debated"],
  "verified_key_facts": ["6-10 clear, accurate scientific explanations"],
  "numerical_claims": [
    {{"claim": "Specific number/measurement", "context": "Why it matters", "needs_manual_verification": true}}
  ],
  "interesting_discoveries": ["Historical or modern scientific discoveries behind this topic"],
  "surprising_facts": ["Counterintuitive but scientifically accurate facts"],
  "common_misconceptions": [
    {{"myth": "What people wrongly believe", "reality": "What science actually shows"}}
  ],
  "references": [
    {{
      "title": "Topic overview or canonical resource name",
      "institution_or_journal": "e.g., NIH / NINDS, NASA, NOAA, Smithsonian, Nature",
      "url": null,
      "verified_url": false,
      "needs_manual_verification": true,
      "verification_note": "Verify exact article link before publishing"
    }}
  ]
}}"""

        raw_dict = self.client.generate_json(
            prompt=prompt,
            stage="Researching Topic",
            system_instruction=RESEARCH_SYSTEM_PROMPT,
            temperature=0.3,
            max_output_tokens=6144,
        )
        dossier = ResearchDossier(**raw_dict)
        self.cache.set("research", cache_payload, dossier.model_dump())
        return dossier