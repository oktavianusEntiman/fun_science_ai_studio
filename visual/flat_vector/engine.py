from __future__ import annotations
from visual.ffmpeg_hwaccel import get_h264_video_args

import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from visual.flat_vector.character.character_rig import CharacterRig, CharacterSpec
from visual.flat_vector.scene_composer import SceneComposer, SceneSpec


class FlatVectorMotionEngine:
    """High-quality local Flat Vector Motion Animation Engine for FizzleTheory.

    Streams RGBA frames directly to FFmpeg to keep memory usage bounded.
    """

    ENGINE_ID = "flat_vector"

    def __init__(
        self,
        fps: int = 30,
        crf: int = 19,
        ffmpeg_exe: str = "ffmpeg",
        character_spec: Optional[CharacterSpec] = None,
    ) -> None:
        self.fps = max(1, int(fps))
        self.crf = int(crf)
        self.ffmpeg_exe = ffmpeg_exe
        self.composer = SceneComposer(rig=CharacterRig(spec=character_spec))

    def render_scene_mp4(
        self,
        output_path: Path | str,
        spec: SceneSpec,
        duration_sec: float = 4.0,
        audio_path: Optional[Path | str] = None,
    ) -> Path:
        """Render a single flat-vector scene directly to an H.264 yuv420p MP4."""
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        total_frames = max(1, int(round(duration_sec * self.fps)))

        cmd: List[str] = [
            self.ffmpeg_exe,
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-s", f"{spec.width}x{spec.height}",
            "-pix_fmt", "rgba",
            "-r", str(self.fps),
            "-i", "-",
        ]
        if audio_path and Path(audio_path).exists():
            cmd.extend(["-i", str(audio_path), "-shortest", "-c:a", "aac", "-ar", "48000"])
        cmd.extend([
            *get_h264_video_args(crf=self.crf, preset="veryfast"),
            "-movflags", "+faststart",
            str(out),
        ])

        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        assert proc.stdin is not None
        try:
            for frame_idx in range(total_frames):
                t = frame_idx / self.fps
                frame = self.composer.compose_frame(spec, t=t, duration=duration_sec)
                proc.stdin.write(frame.tobytes())
            proc.stdin.close()
            stderr_out = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
            rc = proc.wait()
            if rc != 0:
                raise RuntimeError(f"FFmpeg failed (code {rc}): {stderr_out[-400:]}")
        finally:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()

        if not out.exists() or out.stat().st_size == 0:
            raise RuntimeError(f"Rendered output missing or empty: {out}")
        return out

    def render_scene_preview(
        self,
        output_png: Path | str,
        spec: SceneSpec,
        t: float = 1.0,
        duration_sec: float = 4.0,
    ) -> Path:
        out = Path(output_png)
        out.parent.mkdir(parents=True, exist_ok=True)
        frame = self.composer.compose_frame(spec, t=t, duration=duration_sec)
        frame.save(out, format="PNG")
        return out
