"""Renders individual storyboard scenes to H.264 MP4 clips via FFmpeg stdin piping."""

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Callable, Dict, Optional

from ai.storyboard_generator import CharacterProfile, StoryboardPackage, StoryboardScene
from visual.animation_engine import AnimationEngine


class SceneRenderer:
    """Renders each storyboard scene into an intermediate 1080p 30fps MP4 with per-scene checkpointing."""

    def __init__(
        self,
        width: int = 1920,
        height: int = 1080,
        fps: int = 30,
        characters_dir: Optional[Path] = None,
        flow_imports_dir: Optional[Path] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.width = width
        self.height = height
        self.fps = fps
        self.logger = logger or logging.getLogger("fun_science_studio.visual")
        self.anim_engine = AnimationEngine(
            width=width,
            height=height,
            characters_dir=characters_dir,
            flow_imports_dir=flow_imports_dir,
        )

    @staticmethod
    def check_ffmpeg_available() -> bool:
        return shutil.which("ffmpeg") is not None

    def render_single_scene(
        self,
        scene: StoryboardScene,
        characters: Dict[str, CharacterProfile],
        output_mp4: Path,
        duration_override: Optional[float] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> Path:
        """Stream raw RGB frames directly into FFmpeg to generate a crisp 1080p30 scene clip."""
        if not self.check_ffmpeg_available():
            raise RuntimeError(
                "FFmpeg tidak ditemukan di PATH Windows. Instal FFmpeg terlebih dahulu "
                "(misalnya: winget install Gyan.FFmpeg) lalu restart terminal."
            )

        duration = max(2.0, duration_override or (scene.end_seconds - scene.start_seconds))
        total_frames = max(1, int(round(duration * self.fps)))
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        temp_mp4 = output_mp4.with_suffix(".tmp.mp4")

        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-s",
            f"{self.width}x{self.height}",
            "-pix_fmt",
            "rgb24",
            "-r",
            str(self.fps),
            "-i",
            "-",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            str(temp_mp4),
        ]

        # Sembunyikan jendela konsol hitam FFmpeg di Windows
        # Arahkan stderr ke file log sementara agar buffer PIPE Windows tidak pernah deadlock
        stderr_log = output_mp4.with_suffix(".ffmpeg.log")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        with open(stderr_log, "w", encoding="utf-8") as err_fh:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=err_fh,
                creationflags=creationflags,
            )

            try:
                assert proc.stdin is not None
                for frame_idx in range(total_frames):
                    if cancel_check and not cancel_check():
                        proc.kill()
                        if temp_mp4.exists():
                            temp_mp4.unlink()
                        raise InterruptedError("Rendering adegan dibatalkan oleh pengguna.")

                    t_sec = frame_idx / float(self.fps)
                    rgb_frame = self.anim_engine.render_frame(
                        scene=scene,
                        characters=characters,
                        t_seconds=t_sec,
                        duration_seconds=duration,
                    )
                    proc.stdin.write(rgb_frame.tobytes())

                proc.stdin.close()
                ret_code = proc.wait()
                if ret_code != 0:
                    err_txt = stderr_log.read_text(encoding="utf-8", errors="replace")[-500:]
                    raise RuntimeError(f"FFmpeg gagal merender {scene.scene_id}: {err_txt}")

                temp_mp4.replace(output_mp4)
                return output_mp4
            finally:
                if proc.poll() is None:
                    proc.kill()
                if stderr_log.exists():
                    try:
                        stderr_log.unlink()
                    except Exception:
                        pass

        try:
            assert proc.stdin is not None
            for frame_idx in range(total_frames):
                if cancel_check and not cancel_check():
                    proc.kill()
                    if temp_mp4.exists():
                        temp_mp4.unlink()
                    raise InterruptedError("Rendering adegan dibatalkan oleh pengguna.")

                t_sec = frame_idx / float(self.fps)
                rgb_frame = self.anim_engine.render_frame(
                    scene=scene,
                    characters=characters,
                    t_seconds=t_sec,
                    duration_seconds=duration,
                )
                proc.stdin.write(rgb_frame.tobytes())

            proc.stdin.close()
            ret_code = proc.wait()
            if ret_code != 0:
                stderr_out = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
                raise RuntimeError(f"FFmpeg gagal merender {scene.scene_id}: {stderr_out[-400:]}")

            temp_mp4.replace(output_mp4)
            return output_mp4
        finally:
            if proc.poll() is None:
                proc.kill()

    def render_all_scenes(
        self,
        storyboard: StoryboardPackage,
        scenes_dir: Path,
        scene_durations: Optional[Dict[str, float]] = None,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> list[Path]:
        """Render all scenes in storyboard order, skipping scenes already rendered on disk."""
        scenes_dir.mkdir(parents=True, exist_ok=True)
        self.anim_engine.char_engine.register_characters(storyboard.characters)
        char_map = {c.character_id: c for c in storyboard.characters}

        rendered_paths: list[Path] = []
        total = len(storyboard.scenes)
        for idx, scene in enumerate(storyboard.scenes, 1):
            if cancel_check and not cancel_check():
                raise InterruptedError("Rendering visual dibatalkan oleh pengguna.")

            clip_path = scenes_dir / f"{scene.scene_id}.mp4"
            dur_override = scene_durations.get(scene.scene_id) if scene_durations else None

            if clip_path.exists() and clip_path.stat().st_size > 10_000:
                self.logger.info("[Visual] Melewati %s (sudah ter-render di checkpoint)", scene.scene_id)
            else:
                self.logger.info(
                    "[Visual] Merender %s (%d/%d) — template: %s",
                    scene.scene_id,
                    idx,
                    total,
                    scene.infographic_template,
                )
                self.render_single_scene(
                    scene=scene,
                    characters=char_map,
                    output_mp4=clip_path,
                    duration_override=dur_override,
                    cancel_check=cancel_check,
                )

            rendered_paths.append(clip_path)
            if progress_callback:
                progress_callback(idx, total, scene.scene_id)

        return rendered_paths