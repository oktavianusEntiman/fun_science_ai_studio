"""Unit tests for chibi-style contextual props in Procedural Chibi Studio."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List

from ai.storyboard_generator import CharacterProfile, StoryboardScene
from visual.animation_engine import AnimationEngine
from visual.prop_library_generator import (
    CHIBI_PROPS_DIR,
    generate_builtin_chibi_prop_pack,
    resolve_or_generate_scene_prop,
)
from visual.scene_renderer import SceneRenderer


class _FakeGeminiClient:
    def __init__(self, object_name: str = "ice cream") -> None:
        self.object_name = object_name
        self.prompts: List[str] = []

    def generate_text(self, prompt: str, stage: str = "") -> str:
        self.prompts.append(prompt)
        if "SINGLE best concrete physical object" in prompt:
            return json.dumps({"object_name": self.object_name, "placement": "stage_prop"})
        return json.dumps(
            {
                "placement": "stage_prop",
                "style": "chibi",
                "shapes": [
                    {"type": "ellipse", "x0": 260, "y0": 100, "x1": 380, "y1": 220, "fill": "#F9A8D4", "outline": "#1A1E30", "width": 6},
                    {"type": "polygon", "points": [[275, 205], [365, 205], [320, 315]], "fill": "#F59E0B", "outline": "#1A1E30", "width": 6},
                    {"type": "ellipse", "x0": 292, "y0": 148, "x1": 308, "y1": 166, "fill": "#1A1E30"},
                    {"type": "ellipse", "x0": 332, "y0": 148, "x1": 348, "y1": 166, "fill": "#1A1E30"},
                ],
            }
        )


def _sample_scene(
    scene_id: str = "scene_01",
    chapter_title: str = "Rocket Launch",
    narration: str = "A tiny rocket shoots into space!",
    visual_style: str = "cartoon_storytelling",
) -> StoryboardScene:
    return StoryboardScene(
        scene_id=scene_id,
        scene_number=1,
        chapter_title=chapter_title,
        narration_segment=narration,
        visual_description=narration,
        visual_style=visual_style,
        infographic_template="default",
        start_timestamp="00:00",
        end_timestamp="00:05",
        start_seconds=0.0,
        end_seconds=5.0,
        background_description="Modern studio",
        animation_instructions="Character talks with prop",
        transition_type="fade",
        character_references=["char_nova"],
        on_screen_text=["Launch!"],
    )


def _sample_char() -> CharacterProfile:
    return CharacterProfile(
        character_id="char_nova",
        name="Nova",
        role="Host",
        description="Cute chibi scientist mascot",
        proportions="2-head chibi",
        clothing="White lab coat",
        facial_features="Large expressive eyes",
        expression_states=["curious", "happy"],
        animation_states=["idle", "talking"],
        color_palette=["#3B82F6", "#FACC15"],
    )


def test_builtin_chibi_pack_generates_png_and_json(tmp_path: Path) -> None:
    files = generate_builtin_chibi_prop_pack(props_dir=tmp_path)
    assert len(files) >= 5
    for png in files:
        assert png.exists()
        meta = json.loads(png.with_suffix(".json").read_text(encoding="utf-8"))
        assert meta.get("style") == "chibi"
        assert isinstance(meta.get("shapes"), list) and len(meta["shapes"]) > 0


def test_resolve_or_generate_uses_cache_then_ai_chibi_prompt(tmp_path: Path) -> None:
    fake_ai = _FakeGeminiClient(object_name="ice cream")

    # 1. Generate missing prop using AI with chibi style
    scene = {
        "scene_id": "scene_02",
        "chapter_title": "Sweet Treat",
        "narration_segment": "Eating yummy gelato on a sunny day.",
        "visual_description": "A delicious frozen dessert.",
    }
    prop = resolve_or_generate_scene_prop(
        scene_dict=scene,
        props_dir=tmp_path,
        gemini_client=fake_ai,
        auto_generate=True,
        style="chibi",
    )
    assert prop is not None
    assert (tmp_path / "ice_cream.png").exists()
    assert any("CHIBI" in p.upper() for p in fake_ai.prompts)

    # 2. Second lookup should hit cache without new AI calls
    prev_calls = len(fake_ai.prompts)
    cached_prop = resolve_or_generate_scene_prop(
        scene_dict={"chapter_title": "Ice Cream Fact", "narration_segment": "Ice cream cools the mouth."},
        props_dir=tmp_path,
        gemini_client=fake_ai,
        auto_generate=True,
        style="chibi",
    )
    assert cached_prop is not None
    assert cached_prop["path"] == tmp_path / "ice_cream.png"
    assert len(fake_ai.prompts) == prev_calls


def test_animation_engine_renders_and_caches_chibi_props(tmp_path: Path) -> None:
    generate_builtin_chibi_prop_pack(props_dir=tmp_path)
    fake_ai = _FakeGeminiClient(object_name="quantum toaster")
    engine = AnimationEngine(
        width=1920,
        height=1080,
        props_dir=tmp_path,
        gemini_client=fake_ai,
        auto_generate_props=True,
    )
    scene_cached = _sample_scene(scene_id="scene_rocket", chapter_title="Rocket Physics")
    char = _sample_char()
    frame1 = engine.render_frame(scene_cached, [char], t_seconds=0.5, duration_seconds=5.0)
    frame2 = engine.render_frame(scene_cached, [char], t_seconds=1.5, duration_seconds=5.0)
    assert frame1.size == (1920, 1080)
    assert frame2.size == (1920, 1080)
    # Cached builtin rocket prop should not trigger AI calls
    assert len(fake_ai.prompts) == 0

    # Infographic mode with missing prop triggers AI once per scene
    scene_new = _sample_scene(
        scene_id="scene_new",
        chapter_title="Toaster Science",
        narration="Why does toast turn golden brown?",
        visual_style="science_infographic",
    )
    engine.render_frame(scene_new, [char], t_seconds=0.5, duration_seconds=5.0)
    calls_after_first_frame = len(fake_ai.prompts)
    engine.render_frame(scene_new, [char], t_seconds=1.5, duration_seconds=5.0)
    assert calls_after_first_frame > 0
    assert len(fake_ai.prompts) == calls_after_first_frame
    assert (tmp_path / "quantum_toaster.png").exists()


def test_scene_renderer_wires_chibi_props_dir(tmp_path: Path) -> None:
    chars_dir = tmp_path / "assets" / "characters"
    chars_dir.mkdir(parents=True)
    fake_ai = _FakeGeminiClient()
    renderer = SceneRenderer(
        engine_mode="procedural_chibi",
        characters_dir=chars_dir,
        gemini_client=fake_ai,
    )
    assert isinstance(renderer.anim_engine, AnimationEngine)
    assert renderer.anim_engine.props_dir == tmp_path / "assets" / "props" / "chibi"
    assert renderer.anim_engine.gemini_client is fake_ai
    assert renderer.anim_engine.auto_generate_props is True
    assert CHIBI_PROPS_DIR == Path("assets/props/chibi")
