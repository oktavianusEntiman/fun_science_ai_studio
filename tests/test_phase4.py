"""Unit tests for Phase 4 Audio Engine: synthetic SFX/music, WAV duration, and audio mixing."""

from pathlib import Path
from ai.storyboard_generator import StoryboardPackage, StoryboardScene
from audio.audio_mixer import AudioMixer
from audio.sound_manager import SoundManager
from audio.tts_engine import LocalTTSEngine, SceneAudioResult


def test_sound_manager_and_audio_mixer(tmp_path: Path) -> None:
    sm = SoundManager(music_dir=tmp_path / "music", sfx_dir=tmp_path / "sfx")
    sfx = sm.ensure_sfx_library()
    assert sfx["subtle_whoosh"].exists()
    assert sfx["soft_pop"].exists()
    assert sfx["chime"].exists()

    # Create two synthetic WAVs acting as scene narrations
    wav1 = tmp_path / "audio" / "scene_01.wav"
    wav2 = tmp_path / "audio" / "scene_02.wav"
    sm.generate_ambient_bed(6.0, wav1)
    sm.generate_ambient_bed(7.5, wav2)

    dur1 = LocalTTSEngine.get_wav_duration(wav1)
    assert 5.9 <= dur1 <= 6.1

    sb = StoryboardPackage(
        topic="Test Topic",
        selected_title="Test Title",
        total_duration_seconds=4.5,
        scenes=[
            StoryboardScene(
                scene_id="scene_01",
                scene_number=1,
                chapter_title="Intro",
                visual_style="cartoon_storytelling",
                start_timestamp="00:00",
                end_timestamp="00:02",
                start_seconds=0.0,
                end_seconds=2.0,
                narration_segment="Hello world.",
                visual_description="Host waves",
                infographic_template="character_story_scene",
                background_description="Studio",
                camera_movement="static",
                animation_instructions="Wave",
                transition_type="crossfade",
            ),
            StoryboardScene(
                scene_id="scene_02",
                scene_number=2,
                chapter_title="Mechanism",
                visual_style="science_infographic",
                start_timestamp="00:02",
                end_timestamp="00:04",
                start_seconds=2.0,
                end_seconds=4.5,
                narration_segment="Here is how it works.",
                visual_description="Diagram",
                infographic_template="process_flow_arrows",
                background_description="Grid",
                camera_movement="zoom_in",
                animation_instructions="Show steps",
                transition_type="crossfade",
            ),
        ],
    )

    audio_map = {
        "scene_01": SceneAudioResult("scene_01", wav1, dur1, "test", "test"),
        "scene_02": SceneAudioResult("scene_02", wav2, LocalTTSEngine.get_wav_duration(wav2), "test", "test"),
    }

    mixer = AudioMixer(sound_manager=sm)
    master_wav, timings = mixer.build_master_mix(sb, audio_map, tmp_path / "mix")
    assert master_wav.exists()
    assert len(timings) == 2
    assert timings[0].start_seconds == 0.0
    assert timings[1].start_seconds == timings[0].end_seconds