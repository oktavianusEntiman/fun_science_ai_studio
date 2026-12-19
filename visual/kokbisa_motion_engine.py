"""Hybrid 2D Edutainment Engine: Kok Bisa Mascot (Left) + Contextual Infographic Panel (Right)."""

from __future__ import annotations

import math
import wave
from pathlib import Path
from typing import Callable, Dict, Generator, List, Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from core.asset_library import AssetLibraryManager
from visual.animation_engine import AnimationEngine


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - pow(1.0 - t, 3)


def ease_in_out_sine(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return -(math.cos(math.pi * t) - 1.0) / 2.0


def ease_out_back(t: float, overshoot: float = 1.45) -> float:
    t = max(0.0, min(1.0, t))
    t -= 1.0
    return t * t * ((overshoot + 1.0) * t + overshoot) + 1.0


class AudioEnvelopeAnalyzer:
    """Extracts smoothed per-frame speech amplitude from scene WAV audio for natural lip-sync."""

    @staticmethod
    def extract_frame_amplitudes(wav_path: Optional[Path], fps: int, total_frames: int) -> List[float]:
        if not wav_path or not wav_path.exists():
            return [0.45 if (i % 16) < 10 else 0.0 for i in range(total_frames)]

        try:
            with wave.open(str(wav_path), "rb") as wf:
                n_channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                framerate = wf.getframerate()
                n_frames = wf.getnframes()
                raw = wf.readframes(n_frames)

            dtype = np.int16 if sampwidth == 2 else np.uint8
            samples = np.frombuffer(raw, dtype=dtype).astype(np.float32)
            if sampwidth == 1:
                samples -= 128.0
            if n_channels > 1:
                samples = samples.reshape(-1, n_channels).mean(axis=1)

            samples = np.abs(samples)
            peak = float(np.percentile(samples, 96)) if len(samples) > 0 else 1.0
            peak = max(peak, 1e-4)

            samples_per_video_frame = max(1, int(framerate / fps))
            raw_amps: List[float] = []
            for f_idx in range(total_frames):
                start = f_idx * samples_per_video_frame
                end = min(len(samples), start + samples_per_video_frame)
                if start >= len(samples):
                    raw_amps.append(0.0)
                else:
                    rms = float(np.sqrt(np.mean(samples[start:end] ** 2)))
                    raw_amps.append(min(1.0, rms / peak))

            # Moving-average smoothing so mouth/sprite switching never flickers at scene start
            smoothed: List[float] = []
            window = 4
            for i in range(len(raw_amps)):
                lo = max(0, i - window + 1)
                smoothed.append(sum(raw_amps[lo : i + 1]) / (i - lo + 1))
            return smoothed
        except Exception:
            return [0.35 if (i % 14) < 9 else 0.0 for i in range(total_frames)]


class KokBisaMotionEngine:
    """Hybrid engine: consistent mascot on the left + structured infographic panel on the right."""

    def __init__(self, assets_dir: Path, width: int = 1920, height: int = 1080, fps: int = 30) -> None:
        self.assets_dir = assets_dir
        self.lib_manager = AssetLibraryManager(assets_dir)
        self.library_dir = self.lib_manager.library_dir
        self.width = width
        self.height = height
        self.fps = fps
        self._image_cache: Dict[str, Image.Image] = {}

        # Reuse existing contextual infographic panel renderer from AnimationEngine
        self._info_helper = AnimationEngine(
            width=width,
            height=height,
            characters_dir=assets_dir / "characters",
        )

    def _load_rgba(self, asset_id: str, fallback_rel: Optional[str] = None) -> Optional[Image.Image]:
        cache_key = asset_id or fallback_rel or ""
        if not cache_key:
            return None
        if cache_key in self._image_cache:
            return self._image_cache[cache_key]

        candidates: List[Path] = []
        if asset_id:
            candidates.extend([
                self.library_dir / f"{asset_id}.png",
                self.library_dir / asset_id,
            ])
        if fallback_rel:
            candidates.append(self.library_dir / fallback_rel)

        for path in candidates:
            if path.exists() and path.is_file():
                img = Image.open(path).convert("RGBA")
                self._image_cache[cache_key] = img
                return img
        return None

    def _get_background(self, bg_asset_id: str) -> Image.Image:
        bg = self._load_rgba(bg_asset_id, fallback_rel="backgrounds/science_cosmos_lab.png")
        if bg is None:
            bg = Image.new("RGBA", (self.width, self.height), "#0F172A")
        overscan_w = int(self.width * 1.10)
        overscan_h = int(self.height * 1.10)
        return bg.resize((overscan_w, overscan_h), Image.Resampling.LANCZOS)

    @staticmethod
    def _paste_transformed(
        canvas: Image.Image,
        sprite: Image.Image,
        center_x: float,
        anchor_y: float,
        scale: float = 1.0,
        angle_deg: float = 0.0,
        pivot_y_norm: float = 0.92,
        add_ground_shadow: bool = True,
    ) -> None:
        if scale <= 0.02:
            return
        new_w = max(4, int(sprite.width * scale))
        new_h = max(4, int(sprite.height * scale))
        resized = sprite.resize((new_w, new_h), Image.Resampling.BICUBIC)

        if abs(angle_deg) > 0.15:
            resized = resized.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=True)

        paste_x = int(center_x - resized.width * 0.5)
        paste_y = int(anchor_y - resized.height * pivot_y_norm)

        if add_ground_shadow:
            shadow_w = int(new_w * 0.62)
            shadow_h = max(12, int(new_h * 0.06))
            shadow = Image.new("RGBA", (shadow_w, shadow_h), (0, 0, 0, 0))
            sd = ImageDraw.Draw(shadow)
            sd.ellipse([0, 0, shadow_w, shadow_h], fill=(8, 12, 24, 110))
            shadow = shadow.filter(ImageFilter.GaussianBlur(radius=6))
            canvas.alpha_composite(
                shadow,
                dest=(
                    max(0, min(canvas.width - shadow_w, int(center_x - shadow_w * 0.5))),
                    max(0, min(canvas.height - shadow_h, int(anchor_y - shadow_h * 0.4))),
                ),
            )

        canvas.alpha_composite(resized, dest=(paste_x, paste_y))

    def _build_scene_obj(self, scene_dict: dict):
        """Convert dict back to StoryboardScene if possible for info_engine compatibility."""
        try:
            from ai.storyboard_generator import StoryboardScene

            return StoryboardScene.model_validate(scene_dict)
        except Exception:
            return None

    def iter_scene_frames(
        self,
        scene_dict: dict,
        duration_seconds: float,
        scene_wav_path: Optional[Path] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> Generator[Image.Image, None, None]:
        """Yield clean 30FPS RGB frames: Mascot on left + Contextual Infographic Panel on right."""
        total_frames = max(1, int(round(duration_seconds * self.fps)))
        choreo = scene_dict.get("choreography") or {}

        bg_id = choreo.get("background_asset", "backgrounds/science_cosmos_lab")
        bg_overscan = self._get_background(bg_id)

        host_char = choreo.get("host_character", "nova")
        char_idle = self._load_rgba(f"characters/{host_char}_idle", fallback_rel="characters/nova_idle.png")
        char_talk = self._load_rgba(f"characters/{host_char}_talk", fallback_rel="characters/nova_talk.png")

        speech_amps = AudioEnvelopeAnalyzer.extract_frame_amplitudes(
            scene_wav_path, fps=self.fps, total_frames=total_frames
        )

        # Build StoryboardScene object once for the right-side infographic panel
        scene_obj = self._build_scene_obj(scene_dict)
        panel_size = (1140, 720)

        # Anti-flicker lip-sync state
        is_talking = False
        frames_since_switch = 99
        min_hold_frames = 6

        for f_idx in range(total_frames):
            if cancel_check and not cancel_check():
                raise InterruptedError("Rendering adegan dibatalkan oleh pengguna.")

            t_sec = f_idx / self.fps
            progress = f_idx / max(1, total_frames - 1)

            # 1. Clean Overscanned Background with subtle gentle zoom
            cam_zoom = 1.0 + 0.04 * ease_in_out_sine(progress)
            bg_w = int(self.width * 1.04 * cam_zoom)
            bg_h = int(self.height * 1.04 * cam_zoom)
            bg_frame = bg_overscan.resize((bg_w, bg_h), Image.Resampling.BILINEAR)
            crop_x = max(0, min(bg_w - self.width, int((bg_w - self.width) * 0.5)))
            crop_y = max(0, min(bg_h - self.height, int((bg_h - self.height) * 0.5)))
            frame = bg_frame.crop((crop_x, crop_y, crop_x + self.width, crop_y + self.height)).convert("RGBA")

            # Subtle dark tint for clean readability behind infographic panel
            tint = Image.new("RGBA", (self.width, self.height), (10, 15, 30, 48))
            frame = Image.alpha_composite(frame, tint)

            # 2. Right-side Contextual Infographic / Point-by-Point Panel
            if scene_obj is not None:
                eased_in = ease_out_back(min(1.0, progress * 3.2))
                slide_x = int((1.0 - min(1.0, eased_in)) * 75)
                info_panel = self._info_helper.info_engine.render_infographic_panel(
                    scene=scene_obj,
                    progress=progress,
                    panel_size=panel_size,
                )
                frame.alpha_composite(info_panel, dest=(710 + slide_x, 180))

            # 3. Left-side Mascot Character (No random props, no weird initial blinking)
            if char_idle is not None or char_talk is not None:
                final_hx = 330.0
                final_hy = 1015.0
                char_x = final_hx
                char_y = final_hy
                char_tilt = math.sin(t_sec * 1.8) * 1.4
                char_scale = 1.30

                # Smooth entrance slide-in (no harsh blink/hop at frame 0)
                if t_sec < 0.7:
                    enter_p = ease_out_cubic(t_sec / 0.7)
                    char_x = -120.0 + (final_hx + 120.0) * enter_p

                # Smoothed lip-sync with hysteresis & minimum hold frames
                amp = speech_amps[f_idx] if f_idx < len(speech_amps) else 0.0
                frames_since_switch += 1
                if frames_since_switch >= min_hold_frames and t_sec > 0.35:
                    should_talk = amp > 0.28
                    if should_talk != is_talking:
                        is_talking = should_talk
                        frames_since_switch = 0

                active_sprite = (char_talk if (is_talking and char_talk is not None) else char_idle) or char_talk
                if active_sprite is not None:
                    self._paste_transformed(
                        canvas=frame,
                        sprite=active_sprite,
                        center_x=char_x,
                        anchor_y=char_y,
                        scale=char_scale,
                        angle_deg=char_tilt,
                        pivot_y_norm=0.92,
                        add_ground_shadow=True,
                    )

            yield frame.convert("RGB")

    def render_scene_frames(
        self,
        scene_dict: dict,
        duration_seconds: float,
        scene_wav_path: Optional[Path] = None,
    ) -> List[Image.Image]:
        return list(self.iter_scene_frames(scene_dict, duration_seconds, scene_wav_path))
