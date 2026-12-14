"""Generates validated structured JSON storyboards and recurring character specs."""

from typing import List, Literal
from pydantic import BaseModel, Field

from ai.gemini_client import GeminiClient
from ai.script_generator import VideoScript
from core.cache_manager import CacheManager


class CharacterProfile(BaseModel):
    character_id: str
    name: str
    role: str
    description: str
    color_palette: List[str]
    proportions: str
    clothing: str
    facial_features: str
    expression_states: List[str]
    animation_states: List[str]


class StoryboardScene(BaseModel):
    scene_id: str
    scene_number: int
    chapter_title: str
    visual_style: Literal["cartoon_storytelling", "science_infographic"]
    start_timestamp: str
    end_timestamp: str
    start_seconds: float
    end_seconds: float
    narration_segment: str
    visual_description: str
    infographic_template: str  # e.g., "character_dialogue", "anatomy_diagram", "bar_comparison", "particle_flow", "timeline_steps"
    character_references: List[str] = Field(default_factory=list)
    background_description: str
    camera_movement: str
    animation_instructions: str
    on_screen_text: List[str] = Field(default_factory=list)
    sound_effects: List[str] = Field(default_factory=list)
    transition_type: str


class StoryboardPackage(BaseModel):
    topic: str
    selected_title: str
    total_duration_seconds: float
    characters: List[CharacterProfile] = Field(default_factory=list)
    scenes: List[StoryboardScene] = Field(default_factory=list)


def format_timestamp(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hrs = total // 3600
    mins = (total % 3600) // 60
    secs = total % 60
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


class StoryboardGenerator:
    """Builds a deterministic, machine-renderable storyboard from the script."""

    def __init__(self, client: GeminiClient, cache: CacheManager) -> None:
        self.client = client
        self.cache = cache

    def run(self, script: VideoScript, force_refresh: bool = False) -> StoryboardPackage:
        cache_payload = {
            "topic": script.topic.strip().lower(),
            "title": script.selected_title,
            "wc": script.total_word_count,
            "model": self.client.default_model,
            "v": 1,
        }
        if not force_refresh:
            cached = self.cache.get("storyboard", cache_payload)
            if cached:
                return StoryboardPackage(**cached)

        # Build timeline anchors directly from script section durations
        timeline_outline = []
        cursor = 0.0
        for sec in script.sections:
            start_s = round(cursor, 2)
            end_s = round(cursor + max(sec.estimated_seconds, 12.0), 2)
            timeline_outline.append(
                {
                    "scene_number": sec.scene_number,
                    "chapter_title": sec.section_title,
                    "visual_style": sec.visual_mode,
                    "start_seconds": start_s,
                    "end_seconds": end_s,
                    "start_timestamp": format_timestamp(start_s),
                    "end_timestamp": format_timestamp(end_s),
                    "narration_segment": sec.narration,
                }
            )
            cursor = end_s

        prompt = f"""You are a 2D motion graphics director and scientific illustrator designing a storyboard for programmatic Python/SVG/Matplotlib/FFmpeg rendering.
Video Title: "{script.selected_title}"

First, define 2 original, friendly recurring cartoon host/character profiles (completely original designs, no copyrighted characters) that can be drawn with clean 2D vector SVG shapes.
Second, generate a detailed storyboard entry for EVERY scene listed below.

Allowed "infographic_template" values:
- "character_story_scene"
- "anatomy_callout_diagram"
- "process_flow_arrows"
- "animated_bar_or_line_chart"
- "particle_simulation"
- "myth_vs_fact_split"
- "step_by_step_timeline"

Scenes to storyboard:
{timeline_outline}

Return strictly valid JSON:
{{
  "topic": "{script.topic}",
  "selected_title": "{script.selected_title}",
  "total_duration_seconds": {round(cursor, 2)},
  "characters": [
    {{
      "character_id": "char_nova",
      "name": "Professor Nova",
      "role": "Curious Science Host",
      "description": "Original stylized 2D scientist character with round glasses and lab coat",
      "color_palette": ["#2563EB", "#FBBF24", "#1E293B", "#F8FAFC"],
      "proportions": "2.5-head stylized vector proportions",
      "clothing": "White lab coat over cobalt blue sweater",
      "facial_features": "Expressive eyebrows, round glasses, warm smile",
      "expression_states": ["curious", "surprised", "explaining", "skeptical", "happy"],
      "animation_states": ["idle_blink", "talking_gestures", "pointing_diagram", "head_scratch"]
    }}
  ],
  "scenes": [
    {{
      "scene_id": "scene_01",
      "scene_number": 1,
      "chapter_title": "Scene title",
      "visual_style": "cartoon_storytelling",
      "start_timestamp": "00:00",
      "end_timestamp": "00:45",
      "start_seconds": 0.0,
      "end_seconds": 45.0,
      "narration_segment": "Exact narration text for this scene",
      "visual_description": "Concrete visual composition",
      "infographic_template": "character_story_scene",
      "character_references": ["char_nova"],
      "background_description": "Clean gradient laboratory or atmospheric backdrop",
      "camera_movement": "slow_zoom_in",
      "animation_instructions": "Character enters from left, waves, points to floating question mark icon",
      "on_screen_text": ["Short 2-5 word kinetic callout"],
      "sound_effects": ["subtle_whoosh", "soft_pop"],
      "transition_type": "crossfade"
    }}
  ]
}}"""

        raw = self.client.generate_json(
            prompt=prompt,
            stage="Generating Storyboard",
            temperature=0.45,
            max_output_tokens=8192,
        )

        # Enforce exact timing & narration alignment from the parsed script sections
        scene_map = {item["scene_number"]: item for item in timeline_outline}
        for scene in raw.get("scenes", []):
            s_num = scene.get("scene_number")
            if s_num in scene_map:
                anchor = scene_map[s_num]
                scene["start_seconds"] = anchor["start_seconds"]
                scene["end_seconds"] = anchor["end_seconds"]
                scene["start_timestamp"] = anchor["start_timestamp"]
                scene["end_timestamp"] = anchor["end_timestamp"]
                scene["narration_segment"] = anchor["narration_segment"]
                scene["scene_id"] = f"scene_{s_num:02d}"

        raw["total_duration_seconds"] = round(cursor, 2)
        package = StoryboardPackage(**raw)
        # Sisipkan Consistent Opening Bumper (3.5 detik) setelah Scene 1 (Cold Open Hook)
        if len(package.scenes) >= 2:
            hook_scene = package.scenes[0]
            bumper_start = hook_scene.end_seconds
            bumper_end = round(bumper_start + 3.5, 2)
            bumper_scene = StoryboardScene(
                scene_id="scene_01b_bumper",
                scene_number=2,
                chapter_title="Channel Opening",
                visual_style="science_infographic",
                start_timestamp=format_timestamp(bumper_start),
                end_timestamp=format_timestamp(bumper_end),
                start_seconds=bumper_start,
                end_seconds=bumper_end,
                narration_segment="",  # Instrumental chime bumper (konsisten di semua video)
                visual_description="Consistent Fun Science & Explainers animated title card",
                infographic_template="channel_opening_bumper",
                character_references=[package.characters[0].character_id] if package.characters else [],
                background_description="Signature deep-blue and gold studio bumper",
                camera_movement="zoom_in",
                animation_instructions="Logo pulse and title reveal",
                on_screen_text=["FUN SCIENCE & EXPLAINERS", script.selected_title[:42]],
                sound_effects=["chime"],
                transition_type="crossfade",
            )
            shifted_scenes = [hook_scene, bumper_scene]
            for idx, sc in enumerate(package.scenes[1:], start=3):
                sc.scene_number = idx
                sc.start_seconds = round(sc.start_seconds + 3.5, 2)
                sc.end_seconds = round(sc.end_seconds + 3.5, 2)
                sc.start_timestamp = format_timestamp(sc.start_seconds)
                sc.end_timestamp = format_timestamp(sc.end_seconds)
                shifted_scenes.append(sc)
            package.scenes = shifted_scenes
            package.total_duration_seconds = round(package.total_duration_seconds + 3.5, 2)
        self.cache.set("storyboard", cache_payload, package.model_dump())
        return package