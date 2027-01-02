from visual.ffmpeg_hwaccel import get_h264_video_args
"""Renders individual storyboard scenes to H.264 MP4 clips via FFmpeg stdin piping, Flow MP4, or Flow PNG."""

import logging
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from PIL import Image, ImageDraw, ImageFont

from ai.storyboard_generator import CharacterProfile, StoryboardPackage, StoryboardScene
from editor.ffmpeg_manager import FFmpegManager
from visual.animation_engine import AnimationEngine
from visual.character_engine import CharacterEngine
from visual.kokbisa_motion_engine import KokBisaMotionEngine
from visual.engine_registry import AnimationEngineManager
from visual.hybrid_2_5d_engine import Hybrid25DDynamicEngine
from visual.modern_explainer_engine import ModernExplainerEngine
from visual.prop_library_generator import CHIBI_PROPS_DIR


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in ("C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/seguisb.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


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
        self.engine_mode = engine_mode
        self.flow_imports_dir = flow_imports_dir
        self.ffmpeg = ffmpeg_manager or FFmpegManager()
        self.logger = logger or logging.getLogger("fun_science_studio.visual")
        self.char_engine = CharacterEngine(characters_dir or Path("assets/characters"))
        self.engine_manager = AnimationEngineManager()
        aspect = '9:16' if height > width else '16:9'
        resolved = self.engine_manager.resolve_engine(requested_mode=engine_mode, aspect_ratio=aspect)
        self.engine_mode = resolved.engine_id
        self.kokbisa_engine: Optional[KokBisaMotionEngine] = None
        self.hybrid_2_5d_engine: Optional[Hybrid25DDynamicEngine] = None
        self.modern_explainer_engine: Optional[ModernExplainerEngine] = None
        self.flat_vector_engine: Optional[Any] = None
        self.anim_engine: Optional[Any] = None

        if self.engine_mode == "flat_vector":
            from visual.flat_vector.engine import FlatVectorMotionEngine
            self.flat_vector_engine = FlatVectorMotionEngine(fps=fps)
            self.logger.info("[Visual] Engine aktif: FlatVectorMotionEngine (KokBisa Free Procedural)")
        elif self.engine_mode == "modern_explainer_studio":
            assets_root = characters_dir.parent if characters_dir else Path("assets")
            self.modern_explainer_engine = ModernExplainerEngine(
                assets_dir=assets_root,
                width=width,
                height=height,
                fps=fps,
                gemini_client=gemini_client,
                auto_generate_props=True,
                logger=self.logger,
            )
            self.logger.info("[Visual] Engine aktif: ModernExplainerEngine (2D Flat Vector & Stylized 3D)")
        elif self.engine_mode == "hybrid_2_5d_dynamic":
            assets_root = characters_dir.parent if characters_dir else Path("assets")
            self.hybrid_2_5d_engine = Hybrid25DDynamicEngine(
                assets_dir=assets_root,
                width=width,
                height=height,
                fps=fps,
            )
            self.logger.info("[Visual] Engine aktif: Hybrid25DDynamicEngine (hybrid_2_5d_dynamic)")
        elif self.engine_mode == "kokbisa_studio":
            assets_root = characters_dir.parent if characters_dir else Path("assets")
            self.kokbisa_engine = KokBisaMotionEngine(
                assets_dir=assets_root,
                width=width,
                height=height,
                fps=fps,
            )
            self.logger.info("[Visual] Engine aktif: KokBisaMotionEngine (kokbisa_studio)")
        elif engine_mode == "ai_scene_illustrator":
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
            chibi_props_dir = (
                characters_dir.parent / "props" / "chibi"
                if characters_dir
                else CHIBI_PROPS_DIR
            )
            self.anim_engine = AnimationEngine(
                width=width,
                height=height,
                characters_dir=characters_dir,
                flow_imports_dir=flow_imports_dir,
                props_dir=chibi_props_dir,
                gemini_client=gemini_client,
                auto_generate_props=True,
                logger=self.logger,
            )
            self.logger.info(
                "[Visual] Engine aktif: AnimationEngine (procedural_chibi + chibi props: %s)",
                chibi_props_dir,
            )

    def _find_flow_media(
        self, scene_id: str, exts: set[str], scene_number: Optional[int] = None
    ) -> Optional[Path]:
        """Locate project-scoped Flow video/image clip matching ordered naming space (e.g., 03_scene_02.png)."""
        flow_dir = (
            self.flow_imports_dir
            or getattr(self.anim_engine, "flow_imports_dir", None)
            or getattr(getattr(self.anim_engine, "fallback_engine", None), "flow_imports_dir", None)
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
        for pat in patterns:
            for match in sorted(Path(flow_dir).glob(pat)):
                if match.suffix.lower() in exts:
                    return match
        return None

    @staticmethod
    def check_ffmpeg_available() -> bool:
        return shutil.which("ffmpeg") is not None

    def _render_bumper_frame(self, title: str, subtitle: str, t_sec: float, duration: float) -> Image.Image:
        """Clean full-screen Intro / Outro card (always rendered in every engine mode)."""
        img = Image.new("RGB", (self.width, self.height), "#0F172A")
        draw = ImageDraw.Draw(img)

        # Animated subtle background circles
        shift = math.sin(t_sec * 1.2) * 30.0
        draw.ellipse([-160 + shift, -180, 680 + shift, 660], fill="#1E3A8A")
        draw.ellipse([self.width - 640 - shift, self.height - 520, self.width + 240 - shift, self.height + 340], fill="#0F766E")

        # Center card
        cw, ch = 1280, 480
        cx0 = (self.width - cw) // 2
        cy0 = (self.height - ch) // 2
        draw.rounded_rectangle(
            [cx0, cy0, cx0 + cw, cy0 + ch],
            radius=36,
            fill="#1E293B",
            outline="#38BDF8",
            width=6,
        )

        f_title = _load_font(68)
        f_sub = _load_font(40)
        tb = draw.textbbox((0, 0), title, font=f_title)
        tw = tb[2] - tb[0]
        draw.text(((self.width - tw) // 2, cy0 + 130), title, font=f_title, fill="#F8FAFC")

        sb = draw.textbbox((0, 0), subtitle, font=f_sub)
        sw = sb[2] - sb[0]
        draw.text(((self.width - sw) // 2, cy0 + 250), subtitle, font=f_sub, fill="#FACC15")

        return img

    def _render_outro_cta_clip(self, output_mp4: Path, duration: float = 6.0) -> Path:
        """Always generate a clean Outro CTA clip (modern dark glass for flat_vector, untouched legacy for chibi)."""
        if getattr(self, "engine_mode", "") == "flat_vector":
            try:
                from visual.flat_vector.web_renderer import render_outro_cta_web_mp4
                return render_outro_cta_web_mp4(
                    output_mp4=output_mp4,
                    duration=duration,
                    fps=self.fps,
                    width=self.width,
                    height=self.height,
                )
            except Exception as exc:
                self.logger.warning("[Visual] flat_vector Outro CTA fallback to legacy: %s", exc)
        total_frames = max(1, int(round(duration * self.fps)))
        temp_mp4 = output_mp4.with_suffix(".tmp.mp4")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        cmd = [
            "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
            "-s", f"{self.width}x{self.height}", "-pix_fmt", "rgb24",
            "-r", str(self.fps), "-i", "-", "-an", *get_h264_video_args(crf=20, preset="veryfast"), str(temp_mp4),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=creationflags)
        assert proc.stdin is not None
        for i in range(total_frames):
            t = i / float(self.fps)
            frame = self._render_bumper_frame(
                title="THANKS FOR WATCHING!",
                subtitle="LIKE  •  SUBSCRIBE  •  COMMENT YOUR QUESTION",
                t_sec=t,
                duration=duration,
            )
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        proc.wait()
        temp_mp4.replace(output_mp4)
        return output_mp4

    def render_single_scene(
        self,
        scene: StoryboardScene,
        characters: Dict[str, CharacterProfile],
        output_mp4: Path,
        duration_override: Optional[float] = None,
        scene_wav_path: Optional[Path] = None,
        scene_number: Optional[int] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> Path:
        if not self.check_ffmpeg_available():
            raise RuntimeError(
                "FFmpeg tidak ditemukan di PATH Windows. Instal FFmpeg terlebih dahulu "
                "(misalnya: winget install Gyan.FFmpeg) lalu restart terminal."
            )

        duration = max(2.0, duration_override or (scene.end_seconds - scene.start_seconds))
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        temp_mp4 = output_mp4.with_suffix(".tmp.mp4")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        # Prioritas 1: Klip Video Google Flow (.mp4 / .webm / .mov)
        flow_video = self._find_flow_media(scene.scene_id, {".mp4", ".webm", ".mov"}, scene_number)
        if flow_video is not None and flow_video.exists():
            self.logger.info("[Visual] Menggunakan VIDEO Flow untuk %s -> %s", scene.scene_id, flow_video.name)
            flow_cmd = [
                "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(flow_video), "-t", f"{duration:.3f}",
                "-vf", f"scale={self.width}:{self.height}:force_original_aspect_ratio=increase,crop={self.width}:{self.height},fps={self.fps},format=yuv420p",
                *get_h264_video_args(crf=20, preset="veryfast"), "-an", str(temp_mp4),
            ]
            subprocess.run(flow_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=creationflags)
            temp_mp4.replace(output_mp4)
            return output_mp4

        # Prioritas 2: Gambar Google Flow (.png / .jpg / .jpeg) dengan efek zoom halus (Ken Burns)
        flow_img = self._find_flow_media(scene.scene_id, {".png", ".jpg", ".jpeg", ".webp"}, scene_number)
        if flow_img is not None and flow_img.exists():
            self.logger.info("[Visual] Menggunakan GAMBAR Flow untuk %s -> %s", scene.scene_id, flow_img.name)
            total_frames = max(1, int(round(duration * self.fps)))
            base = Image.open(flow_img).convert("RGB")
            # Cover-resize ke sedikit lebih besar untuk zoom halus
            overscan_w = int(self.width * 1.12)
            overscan_h = int(self.height * 1.12)
            scale = max(overscan_w / base.width, overscan_h / base.height)
            resized = base.resize((int(base.width * scale), int(base.height * scale)), Image.Resampling.LANCZOS)
            ox = (resized.width - overscan_w) // 2
            oy = (resized.height - overscan_h) // 2
            cropped = resized.crop((ox, oy, ox + overscan_w, oy + overscan_h))

            cmd = [
                "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
                "-s", f"{self.width}x{self.height}", "-pix_fmt", "rgb24",
                "-r", str(self.fps), "-i", "-", "-an", "-c:v", "libx264",
                "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(temp_mp4),
            ]
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=creationflags)
            assert proc.stdin is not None
            try:
                for f_idx in range(total_frames):
                    if cancel_check and not cancel_check():
                        proc.kill()
                        raise InterruptedError("Rendering adegan dibatalkan oleh pengguna.")
                    prog = f_idx / max(1, total_frames - 1)
                    z = 1.0 + 0.08 * prog
                    cw = int(self.width / z)
                    ch = int(self.height / z)
                    x0 = (cropped.width - cw) // 2
                    y0 = (cropped.height - ch) // 2
                    frame = cropped.crop((x0, y0, x0 + cw, y0 + ch)).resize((self.width, self.height), Image.Resampling.BILINEAR)
                    proc.stdin.write(frame.tobytes())
                proc.stdin.close()
                proc.wait()
                temp_mp4.replace(output_mp4)
                return output_mp4
            finally:
                if proc.poll() is None:
                    proc.kill()

        # Prioritas 3: Scene Intro Bumper khusus
        total_frames = max(1, int(round(duration * self.fps)))
        cmd = [
            "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
            "-s", f"{self.width}x{self.height}", "-pix_fmt", "rgb24",
            "-r", str(self.fps), "-i", "-", "-an", *get_h264_video_args(crf=20, preset="veryfast"), str(temp_mp4),
        ]
        stderr_log = output_mp4.with_suffix(".ffmpeg.log")
        with open(stderr_log, "w", encoding="utf-8") as err_fh:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err_fh, creationflags=creationflags)
            try:
                assert proc.stdin is not None
                if self.flat_vector_engine is not None and (scene.infographic_template == "channel_opening_bumper" or "bumper" in scene.scene_id.lower()):
                    from visual.flat_vector.web_renderer import render_bumper_web_mp4
                    if proc and proc.stdin:
                        try:
                            proc.stdin.close()
                        except Exception:
                            pass
                        proc.wait()
                    render_bumper_web_mp4(
                        output_mp4=output_mp4,
                        duration=2.5,
                        fps=self.fps,
                        width=1920,
                        height=1080,
                    )
                    return output_mp4
                elif scene.infographic_template == "channel_opening_bumper" or "bumper" in scene.scene_id:
                    for f_idx in range(total_frames):
                        if cancel_check and not cancel_check():
                            proc.kill()
                            raise InterruptedError("Rendering adegan dibatalkan oleh pengguna.")
                        t_sec = f_idx / float(self.fps)
                        frame = self._render_bumper_frame(
                            title="FIZZLE THEORY",
                            subtitle="CURIOSITY, WITH A TWIST!",
                            t_sec=t_sec,
                            duration=duration,
                        )
                        proc.stdin.write(frame.tobytes())
                elif self.flat_vector_engine is not None:
                    from visual.flat_vector.storyboard_runner import render_chapter_beats_mp4
                    if cancel_check:
                        cancel_check()
                    scene_dict = scene.model_dump() if hasattr(scene, 'model_dump') else dict(scene.__dict__)
                    scene_id = str(getattr(scene, 'scene_id', '') or scene_dict.get('scene_id', '') or '')
                    scene_idx = int(getattr(scene, 'index', 0) or scene_dict.get('index', 0) or 0)
                    is_intro = (scene_id == 'scene_01' or scene_id == 'scene_01a') and ('bumper' not in scene_id.lower())
                    if proc and proc.stdin:
                        try:
                            proc.stdin.close()
                        except Exception:
                            pass
                        proc.wait()
                    if 'bumper' in scene_id.lower():
                        # Bypass total bumper desain lama di tengah video
                        return None
                    render_chapter_beats_mp4(
                        chapter_dict=scene_dict,
                        output_mp4=output_mp4,
                        audio_path=audio_path if 'audio_path' in locals() else None,
                        duration=duration,
                        include_bumper=False,
                        cameo_mode=True,
                        fps=self.fps,
                    )
                    return output_mp4
                elif self.modern_explainer_engine is not None:
                    scene_dict = scene.model_dump() if hasattr(scene, 'model_dump') else dict(scene.__dict__)
                    for rgb_frame in self.modern_explainer_engine.iter_scene_frames(
                        scene_dict=scene_dict,
                        duration_seconds=duration,
                        scene_wav_path=scene_wav_path,
                        cancel_check=cancel_check,
                    ):
                        proc.stdin.write(rgb_frame.tobytes())
                elif self.hybrid_2_5d_engine is not None:
                    scene_dict = scene.model_dump() if hasattr(scene, 'model_dump') else dict(scene.__dict__)
                    for rgb_frame in self.hybrid_2_5d_engine.iter_scene_frames(
                        scene_dict=scene_dict,
                        duration_seconds=duration,
                        scene_wav_path=scene_wav_path,
                        cancel_check=cancel_check,
                    ):
                        proc.stdin.write(rgb_frame.tobytes())
                elif self.kokbisa_engine is not None:
                    scene_dict = scene.model_dump() if hasattr(scene, "model_dump") else dict(scene.__dict__)
                    for rgb_frame in self.kokbisa_engine.iter_scene_frames(
                        scene_dict=scene_dict,
                        duration_seconds=duration,
                        scene_wav_path=scene_wav_path,
                        cancel_check=cancel_check,
                    ):
                        proc.stdin.write(rgb_frame.tobytes())
                else:
                    assert self.anim_engine is not None
                    for frame_idx in range(total_frames):
                        if cancel_check and not cancel_check():
                            proc.kill()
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
        """Render all scenes in storyboard order + mandatory Outro CTA clip."""
        scenes_dir.mkdir(parents=True, exist_ok=True)
        if self.anim_engine is not None and hasattr(self.anim_engine, "char_engine"):
            self.anim_engine.char_engine.register_characters(storyboard.characters)
        char_map = {c.character_id: c for c in storyboard.characters}

        audio_dir = scenes_dir.parent / "audio"
        rendered_paths: list[Path] = []
        total = len(storyboard.scenes)
        for idx, scene in enumerate(storyboard.scenes, 1):
            if cancel_check and not cancel_check():
                raise InterruptedError("Rendering visual dibatalkan oleh pengguna.")

            clip_path = scenes_dir / f"{scene.scene_id}.mp4"
            dur_override = scene_durations.get(scene.scene_id) if scene_durations else None
            wav_candidate = audio_dir / f"{scene.scene_id}.wav"
            scene_wav = wav_candidate if wav_candidate.exists() else None
            snum = int(getattr(scene, "scene_number", idx))

            if clip_path.exists() and clip_path.stat().st_size > 10_000:
                self.logger.info("[Visual] Melewati %s (sudah ter-render di checkpoint)", scene.scene_id)
            else:
                self.logger.info("[Visual] Merender %s (%d/%d) — engine: %s", scene.scene_id, idx, total, self.engine_mode)
                self.render_single_scene(
                    scene=scene,
                    characters=char_map,
                    output_mp4=clip_path,
                    duration_override=dur_override,
                    scene_wav_path=scene_wav,
                    scene_number=snum,
                    cancel_check=cancel_check,
                )

            rendered_paths.append(clip_path)
            if progress_callback:
                progress_callback(idx, total, scene.scene_id)

        # Pastikan selalu ada Outro CTA (Like, Subscribe & Comment)
        outro_path = scenes_dir / "scene_99_outro_cta.mp4"
        if not outro_path.exists() or outro_path.stat().st_size <= 10_000:
            self.logger.info("[Visual] Merender Outro CTA (Like, Subscribe & Comment)")
            self._render_outro_cta_clip(outro_path, duration=6.0)
        rendered_paths.append(outro_path)

        return rendered_paths
