"""Renders individual storyboard scenes to H.264 MP4 clips via FFmpeg stdin piping or Flow video."""

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from visual.kokbisa_motion_engine import KokBisaMotionEngine
from ai.storyboard_generator import CharacterProfile, StoryboardPackage, StoryboardScene
from editor.ffmpeg_manager import FFmpegManager
from visual.animation_engine import AnimationEngine
from visual.character_engine import CharacterEngine


class SceneRenderer:
    """Renders each storyboard scene into an intermediate 1080p 30fps MP4 with per-scene checkpointing."""

    def __init__(
        self,
        width: int = 1920,
        height: int = 1080,
        fps: int = 30,
        characters_dir: Optional[Path] = None,
        flow_imports_dir: Optional[Path] = None,
        engine_mode: str = "procedural_chibi",
        gemini_client: Optional[Any] = None,
        art_cache_dir: Optional[Path] = None,
        ffmpeg_manager: Optional[FFmpegManager] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.width = width
        self.height = height
        self.fps = fps
        self.ffmpeg = ffmpeg_manager or FFmpegManager()
        self.logger = logger or logging.getLogger("fun_science_studio.visual")
        self.char_engine = CharacterEngine(characters_dir or Path("assets/characters"))

        if engine_mode == "ai_scene_illustrator":
            from visual.ai_illustrator_engine import AiIllustratorEngine

            self.anim_engine = AiIllustratorEngine(
                gemini_client=gemini_client,
                width=width,
                height=height,
                characters_dir=characters_dir,
                flow_imports_dir=flow_imports_dir,
                art_cache_dir=art_cache_dir,
                logger=self.logger,
            )
        else:
            self.anim_engine = AnimationEngine(
                width=width,
                height=height,
                characters_dir=characters_dir,
                flow_imports_dir=flow_imports_dir,
            )

    def _find_flow_video(self, scene_id: str, scene_number: Optional[int] = None) -> Optional[Path]:
        """Locate project-scoped Flow video clip matching ordered naming space (e.g., 01_scene_01.mp4)."""
        flow_dir = getattr(self.anim_engine, "flow_imports_dir", None) or getattr(
            getattr(self.anim_engine, "fallback_engine", None), "flow_imports_dir", None
        )
        if not flow_dir or not Path(flow_dir).exists():
            return None

        if scene_number is None:
            digits = "".join(ch for ch in scene_id if ch.isdigit())
            scene_number = int(digits) if digits else 0

        ordered_prefix = f"{scene_number:02d}_{scene_id}" if scene_number > 0 else scene_id
        patterns = [
            f"{ordered_prefix}.*",
            f"{scene_id}.*",
            f"{scene_number:02d}_*.*" if scene_number > 0 else f"{scene_id}*.*",
            f"{scene_id}*.*",
        ]
        valid_exts = {".mp4", ".webm", ".mov"}
        for pat in patterns:
            for match in sorted(Path(flow_dir).glob(pat)):
                if match.suffix.lower() in valid_exts:
                    return match
        return None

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
        """Use imported Google Flow video clip if present, otherwise stream RGB frames to FFmpeg."""
        if not self.check_ffmpeg_available():
            raise RuntimeError(
                "FFmpeg tidak ditemukan di PATH Windows. Instal FFmpeg terlebih dahulu "
                "(misalnya: winget install Gyan.FFmpeg) lalu restart terminal."
            )

        duration = max(2.0, duration_override or (scene.end_seconds - scene.start_seconds))
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        temp_mp4 = output_mp4.with_suffix(".tmp.mp4")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        # Prioritas 1: Jika ada klip video dari Google Flow (scene_XX.mp4), sesuaikan durasi & resolusinya
        flow_video = self._find_flow_video(scene.scene_id)
        if flow_video is not None and flow_video.exists():
            self.logger.info(
                "[Visual] Menggunakan klip video Google Flow untuk %s -> %s",
                scene.scene_id,
                flow_video.name,
            )
            flow_cmd = [
                "ffmpeg",
                "-y",
                "-stream_loop",
                "-1",
                "-i",
                str(flow_video),
                "-t",
                f"{duration:.3f}",
                "-vf",
                f"scale={self.width}:{self.height}:force_original_aspect_ratio=increase,"
                f"crop={self.width}:{self.height},fps={self.fps},format=yuv420p",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-an",
                str(temp_mp4),
            ]
            subprocess.run(
                flow_cmd,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
            temp_mp4.replace(output_mp4)
            return output_mp4

        # Prioritas 2: Render frame-by-frame dari engine (AI Illustration + Chibi atau Procedural Chibi)
        total_frames = max(1, int(round(duration * self.fps)))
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

        stderr_log = output_mp4.with_suffix(".ffmpeg.log")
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