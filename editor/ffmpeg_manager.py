"""Centralized FFmpeg and FFprobe execution wrapper for Windows/macOS/Linux."""

import json
import logging
import shutil
import subprocess
from pathlib import Path
from typing import List, Optional


class FFmpegManager:
    """Locates FFmpeg/FFprobe binaries and runs encoding or media inspection commands safely."""

    def __init__(self, logger: Optional[logging.Logger] = None) -> None:
        self.logger = logger or logging.getLogger("fun_science_studio.ffmpeg")
        self.ffmpeg_exe = self._find_binary("ffmpeg")
        self.ffprobe_exe = self._find_binary("ffprobe")

    @staticmethod
    def _find_binary(name: str) -> Optional[str]:
        found = shutil.which(name)
        if found:
            return found
        if name == "ffmpeg":
            try:
                import imageio_ffmpeg
                return imageio_ffmpeg.get_ffmpeg_exe()
            except Exception:
                return None
        return None

    def ensure_available(self) -> str:
        if not self.ffmpeg_exe:
            raise RuntimeError(
                "FFmpeg tidak ditemukan di sistem. Instal via 'winget install Gyan.FFmpeg' "
                "lalu buka ulang VS Code."
            )
        return self.ffmpeg_exe

    def run_command(self, args: List[str], step_name: str = "ffmpeg") -> subprocess.CompletedProcess:
        exe = self.ensure_available()
        cmd = [exe] + args
        self.logger.info("[FFmpeg] Menjalankan tahap: %s", step_name)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            creationflags=creationflags,
            check=False,
        )
        if result.returncode != 0:
            err_tail = (result.stderr or "").strip()[-600:]
            raise RuntimeError(f"FFmpeg gagal pada '{step_name}':\n{err_tail}")
        return result

    def probe_media(self, media_path: Path) -> dict:
        """Inspect video/audio streams, resolution, FPS, and duration using ffprobe."""
        if not media_path.exists():
            raise FileNotFoundError(f"File media tidak ditemukan: {media_path}")

        if not self.ffprobe_exe:
            # Fallback minimal metadata if ffprobe is absent
            return {"path": str(media_path), "size_bytes": media_path.stat().st_size}

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        cmd = [
            self.ffprobe_exe,
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(media_path),
        ]
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            creationflags=creationflags,
            check=False,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return {"path": str(media_path), "size_bytes": media_path.stat().st_size}
        return json.loads(res.stdout)