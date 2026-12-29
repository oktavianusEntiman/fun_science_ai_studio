"""Generates a 10-12 minute (1,400-1,700 word) American English narration script with scene markers."""

import re
from typing import List
from pydantic import BaseModel, Field

from ai.gemini_client import GeminiClient
from ai.research_engine import ResearchDossier
from core.cache_manager import CacheManager


class ScriptSection(BaseModel):
    scene_number: int
    section_title: str
    visual_mode: str  # "cartoon_storytelling" | "science_infographic"
    narration: str
    word_count: int
    estimated_seconds: float


class VideoScript(BaseModel):
    topic: str
    selected_title: str
    target_wpm: int
    total_word_count: int
    estimated_duration_seconds: float
    full_markdown: str
    sections: List[ScriptSection] = Field(default_factory=list)


SCRIPT_SYSTEM_PROMPT = """You are a charismatic, witty, down-to-earth American science storyteller—like a curious best friend explaining wild science over coffee (inspired by the warm, fast-paced, curiosity-first storytelling of 'Kok Bisa?' adapted into natural US English).

TONE & VOICE RULES:
1. NEVER sound like a stiff university professor or textbook. Use warm, conversational American English ("Here's the wild part...", "Wait—seriously?", "Think about it like this...").
2. Use relatable everyday US scenarios, playful humor, and vivid comparisons so anyone can picture the science instantly.
3. Structure the script into 14 to 16 scenes marked clearly as:
   [SCENE 1 | CARTOON | Cold Open Hook]
   [SCENE 2 | INFOGRAPHIC | What Is Really Going On]
   (Alternate naturally between CARTOON and INFOGRAPHIC).
4. MANDATORY STORY ARC:
   - SCENE 1 (Cold Open Hook, ~15-20 seconds): Drop the viewer right into a relatable everyday moment or surprising question, ending with a punchy bridge into the topic (e.g., "Welcome back to FizzleTheory—curiosity, with a twist! Let's break down what's actually going on here.").
   - SCENES 2 to 13 (Core Story & Experiments): Walk through real studies, everyday analogies, step-by-step mechanisms, surprising discoveries, and common myths debunked—using curiosity transitions between sections ("Okay, so that explains X... but wait, why does Y still happen?").
   - FINAL SCENE (Friendly Outro & CTA): Wrap up the big takeaway in one memorable line, ask viewers an engaging question for the comments, and invite them to hit Like and Subscribe to FizzleTheory if they love curious science stories.
5. Write ONLY spoken narration under each scene marker. Target 1,450 to 1,650 words so the final video lands comfortably at 9 to 10.5 minutes (above YouTube's 8-minute mid-roll threshold) with zero fluff."""


class ScriptGenerator:
    """Generates and validates long-form educational narration scripts."""

    def __init__(self, client: GeminiClient, cache: CacheManager) -> None:
        self.client = client
        self.cache = cache

    @staticmethod
    def _count_spoken_words(text: str) -> int:
        # Exclude [SCENE ...] headers from spoken word count
        spoken_only = re.sub(r"\[SCENE\s+\d+[^\]]*\]", "", text)
        words = re.findall(r"\b[\w'-]+\b", spoken_only)
        return len(words)

    @classmethod
    def parse_sections(cls, markdown_script: str, target_wpm: int) -> List[ScriptSection]:
        pattern = re.compile(
            r"\[SCENE\s+(\d+)\s*\|\s*(CARTOON|INFOGRAPHIC)\s*\|\s*([^\]]+)\]",
            re.IGNORECASE,
        )
        matches = list(pattern.finditer(markdown_script))
        sections: List[ScriptSection] = []

        if not matches:
            wc = cls._count_spoken_words(markdown_script)
            dur = round((wc / max(target_wpm, 100)) * 60.0, 2)
            return [
                ScriptSection(
                    scene_number=1,
                    section_title="Full Narration",
                    visual_mode="science_infographic",
                    narration=markdown_script.strip(),
                    word_count=wc,
                    estimated_seconds=dur,
                )
            ]

        for idx, match in enumerate(matches):
            start = match.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(markdown_script)
            scene_num = int(match.group(1))
            mode_raw = match.group(2).strip().upper()
            title = match.group(3).strip()
            narration = markdown_script[start:end].strip()
            wc = cls._count_spoken_words(narration)
            dur = round((wc / max(target_wpm, 100)) * 60.0, 2)

            sections.append(
                ScriptSection(
                    scene_number=scene_num,
                    section_title=title,
                    visual_mode="cartoon_storytelling" if mode_raw == "CARTOON" else "science_infographic",
                    narration=narration,
                    word_count=wc,
                    estimated_seconds=dur,
                )
            )
        return sections

    def run(
        self,
        topic: str,
        selected_title: str,
        dossier: ResearchDossier,
        target_wpm: int = 148,
        min_duration_seconds: int = 510,
        force_refresh: bool = False,
        brief_context: str = "",
    ) -> VideoScript:
        cache_payload = {
            "topic": topic.strip().lower(),
            "title": selected_title.strip(),
            "wpm": target_wpm,
            "model": self.client.default_model,
            "has_brief": bool(brief_context.strip()),
            "v": 4,
        }
        if not force_refresh:
            cached = self.cache.get("script", cache_payload)
            if cached:
                return VideoScript(**cached)

        research_summary = dossier.model_dump_json(indent=2)
        brief_block = f"UPSTREAM CONTENT BRIEF & STORYTELLING BLUEPRINT:\n{brief_context.strip()}\n\n" if brief_context.strip() else ""
        prompt = f"""Write a complete, deeply engaging 10-to-12-minute YouTube narration script (1,550 to 1,750 words).
            Video Title: "{selected_title}"
            Topic: "{topic}"
            Target Speaking Rate: {target_wpm} words per minute.

            {brief_block}Use this verified research dossier:
            {research_summary}

            Remember:
            - Use 14 to 16 scene markers formatted exactly as:
            [SCENE 1 | CARTOON | The Hook]
            [SCENE 2 | INFOGRAPHIC | What Happens Inside]
            - Every scene should have 95 to 130 words of rich, clear, conversational American English narration.
            - Do NOT use filler phrases or repeat earlier points. Deepen the science with concrete mechanisms, historical context, and everyday comparisons."""

        raw_script = self.client.generate_text(
            prompt=prompt,
            stage="Writing Script",
            system_instruction=SCRIPT_SYSTEM_PROMPT,
            temperature=0.65,
            max_output_tokens=8192,
        )

        word_count = self._count_spoken_words(raw_script)
        est_seconds = round((word_count / max(target_wpm, 100)) * 60.0, 2)

        # If script is shorter than 8m30s (510s), expand educational depth—never pad with filler
        if est_seconds < min_duration_seconds:
            needed_words = int((min_duration_seconds / 60.0) * target_wpm) - word_count + 180
            expand_prompt = f"""The draft script below has {word_count} spoken words (~{est_seconds/60:.1f} minutes at {target_wpm} WPM), which is below our 8 minute 30 second educational depth target.
Expand the script by adding approximately {needed_words} words of genuine educational substance:
- Add deeper step-by-step explanation of the underlying biological/physical/chemical mechanism.
- Add one additional concrete historical discovery or real-world comparative example from the research dossier.
- Keep all existing [SCENE X | CARTOON/INFOGRAPHIC | Title] markers and add 2-3 new scenes where appropriate.
- Do NOT repeat sentences or add empty fluff.

Research Dossier:
{research_summary}

Current Draft Script:
{raw_script}"""

            raw_script = self.client.generate_text(
                prompt=expand_prompt,
                stage="Writing Script (Deepening Educational Substance)",
                system_instruction=SCRIPT_SYSTEM_PROMPT,
                temperature=0.55,
                max_output_tokens=8192,
            )
            word_count = self._count_spoken_words(raw_script)
            est_seconds = round((word_count / max(target_wpm, 100)) * 60.0, 2)

        sections = self.parse_sections(raw_script, target_wpm=target_wpm)
        script_obj = VideoScript(
            topic=topic,
            selected_title=selected_title,
            target_wpm=target_wpm,
            total_word_count=word_count,
            estimated_duration_seconds=est_seconds,
            full_markdown=raw_script.strip(),
            sections=sections,
        )
        self.cache.set("script", cache_payload, script_obj.model_dump())
        return script_obj