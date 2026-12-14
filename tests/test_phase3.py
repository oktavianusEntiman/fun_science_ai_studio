"""Unit tests for Phase 3 Visual Engine: character rendering, infographics, and 1080p frame composition."""

from pathlib import Path
from ai.storyboard_generator import CharacterProfile, StoryboardScene
from visual.animation_engine import AnimationEngine


def test_animation_engine_renders_1080p_frames(tmp_path: Path) -> None:
    char = CharacterProfile(
        character_id="char_nova",
        name="Professor Nova",
        role="Host",
        description="Stylized scientist",
        color_palette=["#2563EB", "#FBBF24", "#1E293B", "#F8FAFC"],
        proportions="2.5 head",
        clothing="Lab coat",
        facial_features="Round glasses",
        expression_states=["curious", "explaining"],
        animation_states=["talking_gestures"],
    )
    scene_cartoon = StoryboardScene(
        scene_id="scene_01",
        scene_number=1,
        chapter_title="Why Brain Freeze Happens",
        visual_style="cartoon_storytelling",
        start_timestamp="00:00",
        end_timestamp="00:20",
        start_seconds=0.0,
        end_seconds=20.0,
        narration_segment="Test narration",
        visual_description="Host explains cold stimulus",
        infographic_template="process_flow_arrows",
        character_references=["char_nova"],
        background_description="Lab",
        camera_movement="slow_zoom_in",
        animation_instructions="Pointing",
        on_screen_text=["Cold Stimulus", "Blood Vessel Shift", "Trigeminal Alert"],
        transition_type="crossfade",
    )
    scene_chart = scene_cartoon.model_copy(
        update={
            "scene_id": "scene_02",
            "visual_style": "science_infographic",
            "infographic_template": "animated_bar_or_line_chart",
        }
    )

    engine = AnimationEngine(width=1920, height=1080, characters_dir=tmp_path / "chars")
    frame1 = engine.render_frame(scene_cartoon, {"char_nova": char}, t_seconds=1.5, duration_seconds=20.0)
    frame2 = engine.render_frame(scene_chart, {"char_nova": char}, t_seconds=10.0, duration_seconds=20.0)

    assert frame1.size == (1920, 1080)
    assert frame2.size == (1920, 1080)