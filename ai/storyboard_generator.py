"""
# Rule: Skip "welcome back" intro line in narration/beats.
Generates validated structured JSON storyboards and recurring character specs."""

from pathlib import Path
from typing import Any, Dict, Optional, List, Literal

from pydantic import BaseModel, Field

from ai.gemini_client import GeminiClient
from ai.script_generator import VideoScript
from core.asset_library import AssetLibraryManager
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


class StagePropSpec(BaseModel):
    asset_id: str = Field(..., description="Asset ID from library catalog, e.g. 'anatomy/human_brain'")
    position: str = Field(
        default="center_right",
        description="left | center_left | center | center_right | right | top_center",
    )
    motion: str = Field(
        default="spring_pop_hover",
        description="spring_pop_hover | slide_in_bounce | orbit_pulse | heartbeat_zoom | float_drift",
    )
    scale: float = Field(default=1.0, ge=0.4, le=2.2)


class SceneChoreography(BaseModel):
    background_asset: str = Field(default="backgrounds/science_cosmos_lab")
    host_character: str = Field(default="nova")
    host_expression: str = Field(default="talk", description="idle | talk | shocked | thinking")
    host_position: str = Field(default="left", description="left | right | hidden")
    host_action: str = Field(
        default="walk_in_bounce",
        description="walk_in_bounce | idle_breathe | excited_hop | lean_explain",
    )
    camera_motion: str = Field(
        default="gentle_push_in",
        description="gentle_push_in | focus_prop_zoom | parallax_pan | steady",
    )
    props: List[StagePropSpec] = Field(default_factory=list)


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
    infographic_template: str  # e.g., "character_story_scene", "anatomy_callout_diagram", "process_flow_arrows", "animated_bar_or_line_chart", "particle_simulation", "myth_vs_fact_split", "step_by_step_timeline"
    character_references: List[str] = Field(default_factory=list)
    background_description: str
    camera_movement: str = "static"
    animation_instructions: str
    on_screen_text: List[str] = Field(default_factory=list)
    sound_effects: List[str] = Field(default_factory=list)
    transition_type: str
    choreography: SceneChoreography = Field(default_factory=SceneChoreography)
    headline: Optional[str] = None
    key_metric: Optional[str] = None
    callouts: List[Dict[str, Any]] = Field(default_factory=list)
    comparison_strip: Optional[Dict[str, Any]] = None
    speech_bubble: Optional[str] = None
    source: Optional[str] = None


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

    def __init__(self, client: GeminiClient, cache: CacheManager, assets_dir: Path = Path("assets")) -> None:
        self.client = client
        self.cache = cache
        self.assets_dir = assets_dir

    def run(self, script: VideoScript, force_refresh: bool = False) -> StoryboardPackage:
        asset_catalog = AssetLibraryManager(self.assets_dir).get_prompt_catalog_summary()

        cache_payload = {
            "topic": script.topic.strip().lower(),
            "title": script.selected_title,
            "wc": script.total_word_count,
            "model": self.client.default_model,
            "catalog_sig": hash(asset_catalog),
            "v": 2,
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

        prompt = f"""You are a 2D motion graphics director and scientific illustrator (Kurzgesagt & Kok Bisa style) designing a storyboard for programmatic 2D puppet & prop compositor rendering.
Video Title: "{script.selected_title}"

First, define 2 original, friendly recurring cartoon host/character profiles (completely original designs, no copyrighted characters) that match our channel mascot.
Second, generate a detailed storyboard entry for EVERY scene listed below, including exact "choreography" instructions selecting assets from our reusable asset library.

AVAILABLE REUSABLE ASSET LIBRARY (Select matching asset_ids for each scene's choreography):
{asset_catalog}

CHOREOGRAPHY DIRECTION RULES:
- Feature our channel mascot ('nova') in host_position='left' (or 'right' for variety) with expressive host_expression ('idle', 'talk', 'shocked', 'thinking') and dynamic host_action ('walk_in_bounce' on new chapters, 'excited_hop' on surprising facts, 'lean_explain' during mechanisms, 'idle_breathe' otherwise).
- Select 1 to 2 relevant props from the catalog (or specify the closest thematic asset_id from anatomy/animals/objects) with non-linear motions ('spring_pop_hover', 'slide_in_bounce', 'orbit_pulse', 'heartbeat_zoom', 'float_drift').
- Use camera_motion='focus_prop_zoom' when explaining key scientific mechanisms, 'gentle_push_in' for storytelling, or 'parallax_pan' for wide transitions.

Allowed "infographic_template" values:
- "character_story_scene"
- "anatomy_callout_diagram"
- "process_flow_arrows"
- "animated_bar_or_line_chart"
- "particle_simulation"
- "myth_vs_fact_split"
- "step_by_step_timeline"
For "myth_vs_fact_split": the first MYTH label must be a short declarative misconception statement (never a question ending with "?").
For flat_vector beats: headline/title MUST be a complete 2-5 word concept phrase (never start with So/Now/Plus/And/But/Because/When; never end with From/Of/The/Your/How/Where/Still/Extremely). Use proper scientific casing (1960s not 1960S, 2.45 GHz not 2.45 Ghz, pH not Ph). Rotate 6 layouts (animated_demo, data_card, myth_vs_fact, prop_spotlight, process_flow, comic_cutaway) with max_consecutive_same_layout=1 and never emit dummy percentages in data_card. Never write dangling headline fragments ('What About', 'For Centuries', 'Is Completely Real', 'Why Doesnt A Microwave Heat') or ellipsis '...'. Always fix apostrophes (Doesn't, Don't, Can't, Water's). Keep brand badge exactly 'FIZZLE THEORY' (with space); put 'STEP BY STEP' only in top-right chapter_label for process_flow. Never repeat identical prop_spotlight or identical animated_demo within the same scene. Use KPI stat cards (no fake progress bars) for single specs; use bar comparisons only for >=2 same-unit values.
Optional scene fields (omit if unneeded): "headline", "key_metric", "callouts" (list of non-empty label/side/anchor objects), "comparison_strip", "speech_bubble" (2-4 words).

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
      "name": "Nova",
      "role": "Curious Science Host",
      "description": "Original stylized 2D scientist mascot in cyan science hoodie and amber boots",
      "color_palette": ["#38BDF8", "#F59E0B", "#1E293B", "#F8FAFC"],
      "proportions": "2.5-head stylized vector proportions",
      "clothing": "Cyan science hoodie over white shirt with amber boots",
      "facial_features": "Expressive eyes, rosy cheeks, warm smile",
      "expression_states": ["idle", "talk", "shocked", "thinking"],
      "animation_states": ["walk_in_bounce", "idle_breathe", "excited_hop", "lean_explain"]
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
      "camera_movement": "gentle_push_in",
      "animation_instructions": "Nova walks in with bounce from left while cold drink and brain prop pop in with spring motion",
      "on_screen_text": ["Short 2-5 word kinetic callout"],
      "sound_effects": ["subtle_whoosh", "soft_pop"],
      "transition_type": "crossfade",
      "choreography": {{
        "background_asset": "backgrounds/science_cosmos_lab",
        "host_character": "nova",
        "host_expression": "shocked",
        "host_position": "left",
        "host_action": "walk_in_bounce",
        "camera_motion": "gentle_push_in",
        "props": [
          {{
            "asset_id": "objects/cold_slushie",
            "position": "center",
            "motion": "spring_pop_hover",
            "scale": 1.0
          }},
          {{
            "asset_id": "anatomy/human_brain",
            "position": "center_right",
            "motion": "heartbeat_zoom",
            "scale": 1.1
          }}
        ]
      }}
    }}
  ]
}}"""

        raw = self.client.generate_json(
            prompt=prompt,
            stage="Generating Storyboard",
            temperature=0.45,
            max_output_tokens=16384,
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
                visual_description="Consistent Fizzle Theory animated title card",
                infographic_template="channel_opening_bumper",
                character_references=[package.characters[0].character_id] if package.characters else [],
                background_description="Signature deep-blue and gold studio bumper",
                camera_movement="zoom_in",
                animation_instructions="Logo pulse and title reveal",
                on_screen_text=["FIZZLE THEORY", "Curiosity, with a twist!"],
                sound_effects=["chime"],
                transition_type="crossfade",
                choreography=SceneChoreography(
                    background_asset="backgrounds/science_cosmos_lab",
                    host_character="nova",
                    host_expression="talk",
                    host_position="hidden",
                    host_action="idle_breathe",
                    camera_motion="gentle_push_in",
                    props=[],
                ),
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

# STRICT FLAT_VECTOR HEADLINE RULE: beat_title must be a complete 3-5 word key phrase (never truncated mid-sentence). process_flow steps must strictly match the beat narration topic.
# NO GENERIC STEP LABELS: process_flow steps must use 1-2 word descriptive labels (never 'Step 1', 'Step 2', 'Step 3'). beat_title must be a complete 3-5 word phrase.


def ensure_dynamic_single_bumper(scenes: list, bumper_duration: float = 2.5) -> list:
    """
    Sisipkan tepat 1 bumper di batas antara akhir segmen intro
    dan awal pembahasan utama (tanpa hardcode detik 38/42).
    """
    bumper_scene = None
    filtered = []
    for s in scenes:
        sid = getattr(s, "scene_id", None) or (s.get("scene_id") if isinstance(s, dict) else "")
        tpl = getattr(s, "infographic_template", None) or (s.get("infographic_template") if isinstance(s, dict) else "")
        if sid == "scene_01b_bumper" or tpl == "channel_opening_bumper":
            if bumper_scene is None:
                bumper_scene = s
            continue
        filtered.append(s)

    if bumper_scene is None or not filtered:
        return scenes

    # Cari akhir segmen intro: default tepat setelah scene pertama (index 0)
    insert_idx = 1
    for i, s in enumerate(filtered):
        sid = str(getattr(s, "scene_id", None) or (s.get("scene_id") if isinstance(s, dict) else "")).lower()
        title = str(getattr(s, "chapter_title", None) or (s.get("chapter_title") if isinstance(s, dict) else "")).lower()
        if "intro" in sid or "hook" in sid or "hidden question" in title:
            insert_idx = i + 1

    # Hitung start/end dinamis berdasarkan scene sebelumnya
    prev = filtered[max(0, insert_idx - 1)]
    prev_end = float(getattr(prev, "end_seconds", None) or (prev.get("end_seconds", 0.0) if isinstance(prev, dict) else 0.0))
    if isinstance(bumper_scene, dict):
        bumper_scene["start_seconds"] = round(prev_end, 2)
        bumper_scene["end_seconds"] = round(prev_end + bumper_duration, 2)
    else:
        bumper_scene.start_seconds = round(prev_end, 2)
        bumper_scene.end_seconds = round(prev_end + bumper_duration, 2)

    filtered.insert(insert_idx, bumper_scene)
    return filtered
