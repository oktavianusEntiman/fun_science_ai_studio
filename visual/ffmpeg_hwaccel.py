from __future__ import annotations

import functools
import subprocess
from typing import List


@functools.lru_cache(maxsize=1)
def detect_best_h264_encoder() -> str:
    """Detect the fastest working H.264 encoder (prefers Intel QSV on Iris Xe, falls back to libx264)."""
    tests = [
        ("h264_qsv", ["-pix_fmt", "nv12"]),
        ("h264_amf", ["-pix_fmt", "yuv420p"]),
        ("h264_nvenc", ["-pix_fmt", "yuv420p"]),
    ]
    for candidate, extra_args in tests:
        try:
            proc = subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.1",
                    "-c:v", candidate,
                    *extra_args,
                    "-f", "null", "-",
                ],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if proc.returncode == 0:
                return candidate
        except Exception:
            continue
    return "libx264"


def get_h264_video_args(crf: int = 19, preset: str = "veryfast") -> List[str]:
    """Return FFmpeg video codec flags tuned for the detected hardware or CPU encoder."""
    encoder = detect_best_h264_encoder()
    if encoder == "h264_qsv":
        # Intel Iris Xe Quick Sync Video (fast, low CPU usage)
        qsv_q = max(16, min(30, int(crf) + 2))
        return [
            "-c:v", "h264_qsv",
            "-global_quality", str(qsv_q),
            "-preset", "veryfast",
            "-pix_fmt", "nv12",
        ]
    if encoder == "h264_amf":
        return [
            "-c:v", "h264_amf",
            "-quality", "speed",
            "-pix_fmt", "yuv420p",
        ]
    if encoder == "h264_nvenc":
        return [
            "-c:v", "h264_nvenc",
            "-preset", "p4",
            "-cq", str(crf),
            "-pix_fmt", "yuv420p",
        ]
    return [
        "-c:v", "libx264",
        "-preset", preset,
        "-crf", str(crf),
        "-pix_fmt", "yuv420p",
    ]
