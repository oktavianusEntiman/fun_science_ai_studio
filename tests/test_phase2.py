"""Unit tests for Phase 2 Content Engine: script parsing, word count timing, and chapters."""

from ai.script_generator import ScriptGenerator
from ai.seo_generator import SeoGenerator
from ai.storyboard_generator import StoryboardPackage, StoryboardScene, format_timestamp


def test_script_section_parsing_and_duration() -> None:
    sample_script = """
[SCENE 1 | CARTOON | The Ice Cream Headache]
Have you ever taken a huge bite of ice cream on a hot summer day and suddenly felt a sharp pain right behind your forehead? That sensation has a name.

[SCENE 2 | INFOGRAPHIC | Inside the Trigeminal Nerve]
When something freezing hits the roof of your mouth, blood vessels rapidly constrict and then dilate, triggering pain receptors along the trigeminal nerve.
"""
    wc = ScriptGenerator._count_spoken_words(sample_script)
    assert wc == 53
    sections = ScriptGenerator.parse_sections(sample_script, target_wpm=150)
    assert len(sections) == 2
    assert sections[0].visual_mode == "cartoon_storytelling"
    assert sections[1].visual_mode == "science_infographic"
    assert sections[0].estimated_seconds > 0


def test_chapters_start_at_zero() -> None:
    scenes = [
        StoryboardScene(
            scene_id="scene_01",
            scene_number=1,
            chapter_title="What Is Brain Freeze?",
            visual_style="cartoon_storytelling",
            start_timestamp="00:00",
            end_timestamp="01:10",
            start_seconds=0.0,
            end_seconds=70.0,
            narration_segment="Test 1",
            visual_description="Host eats ice cream",
            infographic_template="character_story_scene",
            background_description="Park",
            camera_movement="static",
            animation_instructions="Wave",
            transition_type="crossfade",
        ),
        StoryboardScene(
            scene_id="scene_02",
            scene_number=2,
            chapter_title="The Trigeminal Nerve Explained",
            visual_style="science_infographic",
            start_timestamp="01:10",
            end_timestamp="02:30",
            start_seconds=70.0,
            end_seconds=150.0,
            narration_segment="Test 2",
            visual_description="Nerve diagram",
            infographic_template="anatomy_callout_diagram",
            background_description="Dark blue grid",
            camera_movement="zoom_in",
            animation_instructions="Highlight nerve",
            transition_type="crossfade",
        ),
    ]
    sb = StoryboardPackage(
        topic="Brain Freeze",
        selected_title="Why Do We Get Brain Freeze?",
        total_duration_seconds=150.0,
        scenes=scenes,
    )
    chapters = SeoGenerator.build_chapters_from_storyboard(sb)
    assert chapters[0].timestamp == "00:00"
    assert len(chapters) == 2
    assert format_timestamp(515) == "08:35"