from __future__ import annotations

import json
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional

from visual.flat_vector.engine import FlatVectorMotionEngine
from visual.flat_vector.scene_composer import SceneSpec


@dataclass
class RenderValidationResult:
    path: str
    exists: bool
    size_bytes: int
    duration_sec: float
    width: int
    height: int
    video_codec: str
    pix_fmt: str
    has_audio: bool


def validate_video_with_ffprobe(video_path: Path | str) -> RenderValidationResult:
    """Validate an MP4 output using ffprobe."""
    p = Path(video_path)
    if not p.exists():
        return RenderValidationResult(
            path=str(p),
            exists=False,
            size_bytes=0,
            duration_sec=0.0,
            width=0,
            height=0,
            video_codec="",
            pix_fmt="",
            has_audio=False,
        )

    probe = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,pix_fmt",
            "-of", "json",
            str(p),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(probe.stdout)
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    duration = float(data.get("format", {}).get("duration", 0.0) or 0.0)

    return RenderValidationResult(
        path=str(p),
        exists=True,
        size_bytes=p.stat().st_size,
        duration_sec=round(duration, 3),
        width=int(v_stream.get("width", 0) or 0),
        height=int(v_stream.get("height", 0) or 0),
        video_codec=str(v_stream.get("codec_name", "")),
        pix_fmt=str(v_stream.get("pix_fmt", "")),
        has_audio=has_audio,
    )


class FlatVectorProductionPipeline:
    """Produces long-form (16:9) and promotional Shorts (9:16) deliverables with metadata & reports."""

    def __init__(self, fps: int = 30, crf: int = 19) -> None:
        self.engine = FlatVectorMotionEngine(fps=fps, crf=crf)

    def build_deliverables(
        self,
        project_dir: Path | str,
        topic: str,
        longform_duration_sec: float = 4.0,
        short_duration_sec: float = 3.0,
        longform_resolution: tuple[int, int] = (1920, 1080),
        short_resolution: tuple[int, int] = (1080, 1920),
        audio_path: Optional[Path | str] = None,
    ) -> Dict[str, object]:
        root = Path(project_dir)
        final_dir = root / "final"
        shorts_dir = final_dir / "shorts"
        meta_dir = final_dir / "metadata"
        reports_dir = root / "reports"
        for d in (final_dir, shorts_dir, meta_dir, reports_dir):
            d.mkdir(parents=True, exist_ok=True)

        # 1. Long-form 16:9
        lf_spec = SceneSpec(
            width=longform_resolution[0],
            height=longform_resolution[1],
            title_text=f"FizzleTheory: {topic}",
            highlight_words=["FizzleTheory:", "Twist"],
            character_pose="pointing",
            character_expression="curious",
            character_talking=True,
            chart_title="Key Breakdown",
            chart_labels=["Hook", "Science", "Twist"],
            chart_values=[25, 65, 95],
        )
        lf_mp4 = final_dir / "fizzle_theory_longform.mp4"
        self.engine.render_scene_mp4(lf_mp4, lf_spec, duration_sec=longform_duration_sec, audio_path=audio_path)

        # 2. Promotional Short 9:16
        sh_spec = SceneSpec(
            width=short_resolution[0],
            height=short_resolution[1],
            title_text="Wait for the Twist!",
            highlight_words=["Twist!"],
            character_pose="shocked",
            character_expression="shocked",
            character_talking=True,
            chart_title="Quick Fact",
            chart_labels=["Start", "Twist"],
            chart_values=[30, 100],
        )
        sh_mp4 = shorts_dir / "fizzle_theory_short_01.mp4"
        self.engine.render_scene_mp4(sh_mp4, sh_spec, duration_sec=short_duration_sec, audio_path=audio_path)

        # 3. Thumbnail preview PNG
        thumb_png = final_dir / "fizzle_theory_thumbnail.png"
        self.engine.render_scene_preview(thumb_png, lf_spec, t=min(1.0, longform_duration_sec * 0.5), duration_sec=longform_duration_sec)

        # 4. Metadata JSON
        lf_meta = {
            "channel": "FizzleTheory",
            "tagline": "Curiosity, with a Twist!",
            "title": f"{topic} — Explained with a Twist!",
            "description": f"Discover the surprising science behind {topic}. Subscribe to FizzleTheory!",
            "tags": ["science", "explainer", "fizzletheory", "curiosity"],
            "hashtags": ["#FizzleTheory", "#Science", "#FunScience"],
        }
        sh_meta = {
            "channel": "FizzleTheory",
            "title": f"The Surprising Twist About {topic} #Shorts",
            "description": "Watch the full explainer on FizzleTheory!",
            "hashtags": ["#Shorts", "#FizzleTheory", "#ScienceFacts"],
            "cta": "Watch the full video on FizzleTheory!",
        }
        (meta_dir / "youtube_longform.json").write_text(json.dumps(lf_meta, indent=2), encoding="utf-8")
        (meta_dir / "youtube_shorts.json").write_text(json.dumps(sh_meta, indent=2), encoding="utf-8")

        # 5. FFprobe validation & report
        lf_val = validate_video_with_ffprobe(lf_mp4)
        sh_val = validate_video_with_ffprobe(sh_mp4)
        report = {
            "topic": topic,
            "engine": self.engine.ENGINE_ID,
            "longform": asdict(lf_val),
            "short_01": asdict(sh_val),
            "thumbnail": str(thumb_png),
        }
        report_path = reports_dir / "render_report.json"
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report
