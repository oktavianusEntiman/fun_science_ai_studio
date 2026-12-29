import json
import subprocess
from pathlib import Path

from visual.engine_registry import AnimationEngineManager
from visual.flat_vector.engine import FlatVectorMotionEngine
from visual.flat_vector.scene_composer import SceneSpec


def test_flat_vector_registered_in_engine_registry():
    manager = AnimationEngineManager()
    spec = manager.get_engine("flat_vector")
    assert spec.engine_id == "flat_vector"
    assert spec.requires_external_api is False
    assert spec.cost_tier == "free_local"
    assert "16:9" in spec.supported_aspect_ratios
    assert "9:16" in spec.supported_aspect_ratios
    ok, msg = spec.is_available()
    assert ok, f"Engine unavailable: {msg}"


def test_flat_vector_render_mp4_and_ffprobe(tmp_path: Path):
    engine = FlatVectorMotionEngine(fps=15, crf=22)
    out_mp4 = tmp_path / "sample_fv.mp4"
    spec = SceneSpec(
        width=640,
        height=360,
        title_text="Curiosity with a Twist",
        highlight_words=["Twist"],
        character_pose="waving",
        character_expression="happy",
        character_talking=True,
        chart_title="Demo",
        chart_labels=["A", "B", "C"],
        chart_values=[10, 25, 18],
    )
    rendered = engine.render_scene_mp4(out_mp4, spec, duration_sec=1.0)
    assert rendered.exists() and rendered.stat().st_size > 0

    probe = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=codec_name,width,height,pix_fmt",
            "-of", "json",
            str(rendered),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(probe.stdout)
    stream = data["streams"][0]
    assert stream["codec_name"] == "h264"
    assert stream["width"] == 640
    assert stream["height"] == 360
    assert stream["pix_fmt"] == "yuv420p"
