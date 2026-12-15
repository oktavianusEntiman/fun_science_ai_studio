"""Modern 2D Edutainment Puppet & Prop Compositor Engine (Kok Bisa / Kurzgesagt Physics)."""

from __future__ import annotations

import math
import wave
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from core.asset_library import AssetLibraryManager


def ease_out_back(t: float, overshoot: float = 1.70158) -> float:
    """Spring overshoot curve (0 -> 1.09 -> 1.0) for snappy modern pop-ins."""
    t = max(0.0, min(1.0, t))
    t -= 1.0
    return t * t * ((overshoot + 1.0) * t + overshoot) + 1.0


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - pow(1.0 - t, 3)


def ease_in_out_sine(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return -(math.cos(math.pi * t) - 1.0) / 2.0


class AudioEnvelopeAnalyzer:
    """Extracts per-frame speech amplitude from scene WAV audio for real-time lip-sync."""

    @staticmethod
    def extract_frame_amplitudes(wav_path: Optional[Path], fps: int, total_frames: int) -> List[float]:
        if not wav_path or not wav_path.exists():
            # Fallback rhythmic speech cadence if WAV not passed
            return [0.5 + 0.5 * math.sin(i * 0.55) if (i % 18) < 13 else 0.0 for i in range(total_frames)]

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
            amps: List[float] = []
            for f_idx in range(total_frames):
                start = f_idx * samples_per_video_frame
                end = min(len(samples), start + samples_per_video_frame)
                if start >= len(samples):
                    amps.append(0.0)
                else:
                    rms = float(np.sqrt(np.mean(samples[start:end] ** 2)))
                    amps.append(min(1.0, rms / peak))
            return amps
        except Exception:
            return [0.4 if (i % 14) < 9 else 0.0 for i in range(total_frames)]


class KokBisaMotionEngine:
    """Composites multi-layer 2D characters, props, and 2.5D parallax backgrounds with studio physics."""

    POSITION_ANCHORS: Dict[str, Tuple[float, float]] = {
        "left": (0.21, 0.88),
        "center_left": (0.35, 0.56),
        "center": (0.52, 0.52),
        "center_right": (0.68, 0.52),
        "right": (0.80, 0.88),
        "top_center": (0.52, 0.34),
    }

    def __init__(self, assets_dir: Path, width: int = 1920, height: int = 1080, fps: int = 30) -> None:
        self.assets_dir = assets_dir
        self.lib_manager = AssetLibraryManager(assets_dir)
        self.library_dir = self.lib_manager.library_dir
        self.width = width
        self.height = height
        self.fps = fps
        self._image_cache: Dict[str, Image.Image] = {}

    def _load_rgba(self, asset_id: str, fallback_rel: Optional[str] = None) -> Optional[Image.Image]:
        if asset_id in self._image_cache:
            return self._image_cache[asset_id]

        candidates = [
            self.library_dir / f"{asset_id}.png",
            self.library_dir / asset_id,
        ]
        if fallback_rel:
            candidates.append(self.library_dir / fallback_rel)

        for path in candidates:
            if path.exists() and path.is_file():
                img = Image.open(path).convert("RGBA")
                self._image_cache[asset_id] = img
                return img
        return None

    def _get_background(self, bg_asset_id: str) -> Image.Image:
        bg = self._load_rgba(bg_asset_id, fallback_rel="backgrounds/science_cosmos_lab.png")
        if bg is None:
            bg = Image.new("RGBA", (self.width, self.height), "#0F172A")
        # Overscan 10% so 2.5D camera zoom & parallax pan never show black borders
        overscan_w = int(self.width * 1.12)
        overscan_h = int(self.height * 1.12)
        return bg.resize((overscan_w, overscan_h), Image.Resampling.LANCZOS)

    @staticmethod
    def _paste_transformed(
        canvas: Image.Image,
        sprite: Image.Image,
        center_x: float,
        anchor_y: float,
        scale: float = 1.0,
        angle_deg: float = 0.0,
        pivot_y_norm: float = 0.5,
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

        if add_ground_shadow and pivot_y_norm > 0.8:
            shadow_w = int(new_w * 0.65)
            shadow_h = max(12, int(new_h * 0.07))
            shadow = Image.new("RGBA", (shadow_w, shadow_h), (0, 0, 0, 0))
            sd = ImageDraw.Draw(shadow)
            sd.ellipse([0, 0, shadow_w, shadow_h], fill=(8, 12, 24, 115))
            shadow = shadow.filter(ImageFilter.GaussianBlur(radius=6))
            canvas.alpha_composite(
                shadow,
                dest=(
                    max(0, min(canvas.width - shadow_w, int(center_x - shadow_w * 0.5))),
                    max(0, min(canvas.height - shadow_h, int(anchor_y - shadow_h * 0.4))),
                ),
            )

        canvas.alpha_composite(resized, dest=(paste_x, paste_y))

    def render_scene_frames(
        self,
        scene_dict: dict,
        duration_seconds: float,
        scene_wav_path: Optional[Path] = None,
    ) -> List[Image.Image]:
        """Generate smooth 30FPS PIL frames for a single storyboard scene."""
        total_frames = max(1, int(round(duration_seconds * self.fps)))
        choreo = scene_dict.get("choreography") or {}

        bg_id = choreo.get("background_asset", "backgrounds/science_cosmos_lab")
        bg_overscan = self._get_background(bg_id)

        host_char = choreo.get("host_character", "nova")
        host_expr = choreo.get("host_expression", "talk")
        host_pos_key = choreo.get("host_position", "left")
        host_action = choreo.get("host_action", "walk_in_bounce")
        camera_motion = choreo.get("camera_motion", "gentle_push_in")
        props_list = choreo.get("props") or []

        # Preload character expressions for lip-sync switching
        char_idle = self._load_rgba(f"characters/{host_char}_idle", fallback_rel="characters/nova_idle.png")
        char_talk = self._load_rgba(f"characters/{host_char}_talk", fallback_rel="characters/nova_talk.png")
        char_expr = self._load_rgba(
            f"characters/{host_char}_{host_expr}", fallback_rel=f"characters/nova_{host_expr}.png"
        )

        speech_amps = AudioEnvelopeAnalyzer.extract_frame_amplitudes(
            scene_wav_path, fps=self.fps, total_frames=total_frames
        )

        # Preload props
        loaded_props = []
        for idx, p in enumerate(props_list):
            aid = p.get("asset_id", "")
            sprite = self._load_rgba(aid)
            if sprite is not None:
                loaded_props.append((idx, p, sprite))

        frames: List[Image.Image] = []
        for f_idx in range(total_frames):
            t_sec = f_idx / self.fps
            progress = f_idx / max(1, total_frames - 1)

            # 1. Dynamic 2.5D Camera Parallax & Push-In
            cam_zoom = 1.0
            cam_pan_x = 0.0
            cam_pan_y = 0.0
            if camera_motion == "gentle_push_in":
                cam_zoom = 1.0 + 0.06 * ease_in_out_sine(progress)
            elif camera_motion == "focus_prop_zoom":
                focus_t = ease_out_cubic(min(1.0, t_sec / 1.4))
                cam_zoom = 1.0 + 0.08 * focus_t
                cam_pan_x = -45.0 * focus_t
            elif camera_motion == "parallax_pan":
                cam_pan_x = -65.0 * ease_in_out_sine(progress)

            bg_w = int(self.width * 1.06 * cam_zoom)
            bg_h = int(self.height * 1.06 * cam_zoom)
            bg_frame = bg_overscan.resize((bg_w, bg_h), Image.Resampling.BILINEAR)
            crop_x = max(0, min(bg_w - self.width, int((bg_w - self.width) * 0.5 + cam_pan_x * 0.35)))
            crop_y = max(0, min(bg_h - self.height, int((bg_h - self.height) * 0.5 + cam_pan_y * 0.35)))
            frame = bg_frame.crop((crop_x, crop_y, crop_x + self.width, crop_y + self.height)).convert("RGBA")

            # Subtle ambient floating bokeh particles (Midground depth layer)
            overlay = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
            od = ImageDraw.Draw(overlay)
            for p_i in range(10):
                px = int(((p_i * 211 + t_sec * (14 + p_i * 2)) % (self.width + 80)) - 40)
                py = int((p_i * 97 + math.sin(t_sec * 1.2 + p_i) * 28) % self.height)
                pr = 4 + (p_i % 4) * 3
                od.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(56, 189, 248, 34))
            frame.alpha_composite(overlay)

            # 2. Render Choreographed Props with Spring Overshoot & Secondary Motion
            for idx, p_spec, sprite in loaded_props:
                pos_key = p_spec.get("position", "center_right")
                motion = p_spec.get("motion", "spring_pop_hover")
                base_scale = float(p_spec.get("scale", 1.0)) * 1.35

                ax_norm, ay_norm = self.POSITION_ANCHORS.get(pos_key, (0.65, 0.52))
                target_x = ax_norm * self.width + cam_pan_x
                target_y = ay_norm * self.height + cam_pan_y

                # Staggered entrance per prop (0.35s apart)
                enter_start = 0.25 + idx * 0.35
                enter_t = (t_sec - enter_start) / 0.55
                if enter_t < 0.0:
                    continue

                pop_scale = ease_out_back(enter_t)
                hover_y = math.sin(t_sec * 2.6 + idx * 1.3) * 14.0
                tilt = math.sin(t_sec * 1.9 + idx) * 3.2
                cur_scale = base_scale * pop_scale

                if motion == "heartbeat_zoom":
                    pulse = 1.0 + 0.07 * abs(math.sin(t_sec * 3.8))
                    cur_scale *= pulse
                elif motion == "orbit_pulse":
                    target_x += math.cos(t_sec * 1.7 + idx) * 24.0
                    hover_y = math.sin(t_sec * 1.7 + idx) * 18.0
                elif motion == "slide_in_bounce":
                    slide_offset = (1.0 - ease_out_back(enter_t)) * 260.0
                    target_x += slide_offset

                self._paste_transformed(
                    canvas=frame,
                    sprite=sprite,
                    center_x=target_x,
                    anchor_y=target_y + hover_y,
                    scale=cur_scale,
                    angle_deg=tilt,
                    pivot_y_norm=0.5,
                    add_ground_shadow=False,
                )

            # 3. Render Channel Host Character with Walk-In Bounce, Tilt & Real-Time Lip-Sync
            if host_pos_key != "hidden" and (char_idle is not None or char_expr is not None):
                hx_norm, hy_norm = self.POSITION_ANCHORS.get(host_pos_key, (0.21, 0.90))
                final_hx = hx_norm * self.width + cam_pan_x * 1.15
                final_hy = hy_norm * self.height + cam_pan_y * 1.15

                char_x = final_hx
                char_y = final_hy
                char_tilt = math.sin(t_sec * 2.1) * 1.6  # Natural breathing sway
                char_scale = 1.32

                if host_action == "walk_in_bounce" and t_sec < 0.85:
                    walk_p = ease_out_cubic(t_sec / 0.85)
                    start_x = -180.0 if hx_norm < 0.5 else self.width + 180.0
                    char_x = start_x + (final_hx - start_x) * walk_p
                    # 4 bouncy footsteps during walk-in
                    step_bounce = abs(math.sin(walk_p * math.pi * 4.0)) * 26.0 * (1.0 - walk_p * 0.5)
                    char_y = final_hy - step_bounce
                    char_tilt = math.sin(walk_p * math.pi * 4.0) * 5.5
                elif host_action == "excited_hop":
                    hop_cycle = (t_sec % 1.8)
                    if hop_cycle < 0.45:
                        hop_p = hop_cycle / 0.45
                        char_y = final_hy - math.sin(hop_p * math.pi) * 34.0
                        # Squash & stretch
                        char_scale = 1.32 * (1.0 + 0.05 * math.sin(hop_p * math.pi))
                elif host_action == "lean_explain":
                    lean_dir = -1.0 if hx_norm < 0.5 else 1.0
                    char_tilt = lean_dir * (3.5 + math.sin(t_sec * 3.0) * 1.5)

                # Real-time Lip-Sync driven by TTS audio amplitude
                amp = speech_amps[f_idx] if f_idx < len(speech_amps) else 0.0
                if amp > 0.24 and char_talk is not None:
                    active_sprite = char_talk
                elif host_expr in ("shocked", "thinking") and char_expr is not None:
                    active_sprite = char_expr
                else:
                    active_sprite = char_idle or char_expr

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

            frames.append(frame.convert("RGB"))

        return frames