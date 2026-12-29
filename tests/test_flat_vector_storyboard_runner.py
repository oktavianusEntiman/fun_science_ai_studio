import json
from pathlib import Path

from visual.flat_vector.storyboard_runner import render_storyboard_longform


def test_storyboard_runner_and_resume(tmp_path: Path):
    sb = {
        "title": "Demo Storyboard",
        "scenes": [
            {"scene_id": "s01", "title": "Intro Hook", "narration": "Why does this happen?", "duration": 1.0},
            {"scene_id": "s02", "title": "The Twist", "narration": "Wait for the shocking twist!", "duration": 1.0},
        ],
    }
    sb_path = tmp_path / "storyboard.json"
    sb_path.write_text(json.dumps(sb), encoding="utf-8")

    # First run renders both scenes
    r1 = render_storyboard_longform(
        storyboard_path=sb_path,
        project_dir=tmp_path,
        fps=12,
        crf=24,
        width=640,
        height=360,
        resume=True,
    )
    assert r1["rendered_scenes"] == 2
    assert r1["skipped_cached_scenes"] == 0
    assert r1["validation"]["exists"] is True
    assert r1["validation"]["video_codec"] == "h264"

    # Second run resumes and skips both cached scenes
    r2 = render_storyboard_longform(
        storyboard_path=sb_path,
        project_dir=tmp_path,
        fps=12,
        crf=24,
        width=640,
        height=360,
        resume=True,
    )
    assert r2["rendered_scenes"] == 0
    assert r2["skipped_cached_scenes"] == 2
