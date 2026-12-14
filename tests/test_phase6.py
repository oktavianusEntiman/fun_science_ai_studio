"""Unit tests for Phase 6 Finalization: Thumbnail 1280x720, QC checks, and 12-file Output Packaging."""

from pathlib import Path
from ai.research_engine import ResearchDossier
from ai.script_generator import VideoScript
from ai.seo_generator import ChapterEntry, SeoMetadataPackage
from ai.storyboard_generator import StoryboardPackage
from ai.title_generator import TitleCandidate, TitlePackage, TitleScores
from core.packager import OutputPackager
from editor.subtitle_engine import SubtitleCue
from quality.qc_engine import QualityControlEngine
from thumbnail.thumbnail_generator import ThumbnailGenerator


def test_thumbnail_and_output_packaging(tmp_path: Path) -> None:
    out_dir = tmp_path / "output" / "brain_freeze"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Generate 1280x720 Thumbnail
    thumb_path = out_dir / "thumbnail.png"
    ThumbnailGenerator(characters_dir=tmp_path / "chars").generate(
        selected_title="Why Do We Get Brain Freeze?",
        output_png=thumb_path,
    )
    assert thumb_path.exists()

    # 2. Simulate required media artifacts
    video_path = out_dir / "final_video.mp4"
    video_path.write_bytes(b"\x00" * 60_000)
    srt_path = out_dir / "subtitles.srt"
    srt_path.write_text("1\n00:00:00,000 --> 00:00:02,000\nHello science.\n", encoding="utf-8")

    cues = [SubtitleCue(index=1, start_seconds=0.0, end_seconds=2.0, text="Hello science.")]
    dossier = ResearchDossier(topic="Brain Freeze", core_scientific_question="Why?", discipline="Neuroscience")
    scores = TitleScores(
        curiosity=9, search_relevance=9, clarity=9, audience_appeal=9, accuracy=9, click_potential=9
    )
    title_pkg = TitlePackage(
        topic="Brain Freeze",
        candidates=[TitleCandidate(title="Why Do We Get Brain Freeze?", scores=scores, total_score=54, rationale="Clear")],
        selected_index=0,
        selected_title="Why Do We Get Brain Freeze?",
        selection_explanation="Strongest clarity.",
    )
    script = VideoScript(
        topic="Brain Freeze",
        selected_title="Why Do We Get Brain Freeze?",
        target_wpm=148,
        total_word_count=1500,
        estimated_duration_seconds=608.0,
        full_markdown="Full script text",
    )
    storyboard = StoryboardPackage(
        topic="Brain Freeze",
        selected_title="Why Do We Get Brain Freeze?",
        total_duration_seconds=608.0,
    )
    seo = SeoMetadataPackage(
        selected_title="Why Do We Get Brain Freeze?",
        description="Educational science breakdown.",
        tags=["brain freeze", "science"],
        chapters=[ChapterEntry(timestamp="00:00", seconds=0.0, title="Introduction")],
        youtube_policy_notes={"altered_or_synthetic_disclosure_required": False},
    )

    manifest = OutputPackager.build_license_manifest(
        storyboard=storyboard,
        tts_backend="windows_sapi5_en_us",
        tts_voice="en-US System Narrator",
        audio_license_records=[],
    )
    qc = QualityControlEngine().run_all_checks(
        video_path=video_path,
        thumbnail_path=thumb_path,
        srt_path=srt_path,
        cues=cues,
        script=script,
        dossier=dossier,
        storyboard=storyboard,
        seo=seo,
        license_manifest=manifest,
    )
    assert qc.passed is True

    missing = OutputPackager.write_all_package_files(
        output_dir=out_dir,
        dossier=dossier,
        title_pkg=title_pkg,
        script=script,
        storyboard=storyboard,
        seo=seo,
        license_manifest=manifest,
        qc_report=qc,
    )
    assert missing == []