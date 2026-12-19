"""Unit tests for Phase 5 Video Engine: SRT timing, non-overlapping cues, and FFmpeg assembly."""

from pathlib import Path
from ai.storyboard_generator import CharacterProfile, StoryboardPackage, StoryboardScene
from audio.audio_mixer import TimelineTimingEntry
from editor.subtitle_engine import SubtitleEngine
from editor.video_builder import VideoBuilder
from visual.scene_renderer import SceneRenderer


def test_subtitle_engine_timing_and_no_overlap(tmp_path: Path) -> None:
    timings = [
        TimelineTimingEntry(
            scene_id="scene_01",
            scene_number=1,
            chapter_title="Hook",
            start_seconds=0.0,
            end_seconds=6.5,
            audio_duration_seconds=6.0,
            narration_text="Have you ever eaten ice cream too fast? Your brain suddenly feels a sharp ache.",
        ),
        TimelineTimingEntry(
            scene_id="scene_02",
            scene_number=2,
            chapter_title="Nerve Signal",
            start_seconds=6.5,
            end_seconds=12.0,
            audio_duration_seconds=5.5,
            narration_text="Scientists call this sphenopalatine ganglioneuralgia, triggered by rapid blood vessel changes.",
        ),
    ]

    srt_path = tmp_path / "subtitles.srt"
    sub_engine = SubtitleEngine()
    cues = sub_engine.write_srt(timings, srt_path)

    assert srt_path.exists()
    assert len(cues) >= 3
    for i in range(1, len(cues)):
        assert cues[i].start_seconds >= cues[i - 1].end_seconds


def test_end_to_end_short_scene_render_and_mux(tmp_path: Path) -> None:
    if not SceneRenderer.check_ffmpeg_available():
        return

    from audio.sound_manager import SoundManager

    char = CharacterProfile(
        character_id="char_nova",
        name="Professor Nova",
        role="Host",
        description="Host",
        color_palette=["#2563EB", "#FBBF24", "#1E293B", "#F8FAFC"],
        proportions="2.5 head",
        clothing="Lab coat",
        facial_features="Glasses",
        expression_states=["happy"],
        animation_states=["idle_blink"],
    )
    scene = StoryboardScene(
        scene_id="scene_01",
        scene_number=1,
        chapter_title="Test Clip",
        visual_style="cartoon_storytelling",
        start_timestamp="00:00",
        end_timestamp="00:02",
        start_seconds=0.0,
        end_seconds=2.0,
        narration_segment="Quick test clip.",
        visual_description="Host",
        infographic_template="character_story_scene",
        character_references=["char_nova"],
        background_description="Studio",
        camera_movement="static",
        animation_instructions="Wave",
        on_screen_text=["TEST CLIP"],
        transition_type="crossfade",
    )
    sb = StoryboardPackage(
        topic="Test",
        selected_title="Test",
        total_duration_seconds=2.0,
        characters=[char],
        scenes=[scene],
    )

    renderer = SceneRenderer(width=1920, height=1080, fps=30, characters_dir=tmp_path / "chars")
    clips = renderer.render_all_scenes(sb, tmp_path / "scenes", scene_durations={"scene_01": 2.0})
    assert len(clips) == 2 and all(c.exists() for c in clips) and clips[-1].name == "scene_99_outro_cta.mp4"

    sm = SoundManager(music_dir=tmp_path / "music", sfx_dir=tmp_path / "sfx")
    wav_path = sm.generate_ambient_bed(5.0, tmp_path / "master.wav")

    builder = VideoBuilder()
    final_mp4 = builder.build_final_video(
        scene_clips=clips,
        master_audio_wav=wav_path,
        output_mp4=tmp_path / "final_video.mp4",
        work_dir=tmp_path / "work",
    )
    assert final_mp4.exists()
    assert final_mp4.stat().st_size > 20_000
