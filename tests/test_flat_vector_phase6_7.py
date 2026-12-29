from pathlib import Path

from visual.flat_vector.pipeline import FlatVectorProductionPipeline


def test_end_to_end_flat_vector_pipeline(tmp_path: Path):
    pipeline = FlatVectorProductionPipeline(fps=12, crf=24)
    report = pipeline.build_deliverables(
        project_dir=tmp_path / "demo_project",
        topic="Why Do We Get Brain Freeze",
        longform_duration_sec=1.0,
        short_duration_sec=1.0,
        longform_resolution=(640, 360),
        short_resolution=(360, 640),
    )
    assert report["engine"] == "flat_vector"
    assert report["longform"]["exists"] is True
    assert report["longform"]["video_codec"] == "h264"
    assert report["longform"]["width"] == 640
    assert report["longform"]["height"] == 360

    assert report["short_01"]["exists"] is True
    assert report["short_01"]["video_codec"] == "h264"
    assert report["short_01"]["width"] == 360
    assert report["short_01"]["height"] == 640

    proj = tmp_path / "demo_project"
    assert (proj / "final" / "fizzle_theory_thumbnail.png").exists()
    assert (proj / "final" / "metadata" / "youtube_longform.json").exists()
    assert (proj / "final" / "metadata" / "youtube_shorts.json").exists()
    assert (proj / "reports" / "render_report.json").exists()
