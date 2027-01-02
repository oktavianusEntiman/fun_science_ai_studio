"""Royalty-free NCS-style background music and procedural sound effects manager."""

import math
import subprocess
import wave
from pathlib import Path
from typing import Dict, List, Optional
import numpy as np

from editor.ffmpeg_manager import FFmpegManager

SAMPLE_RATE = 44100


class SoundManager:
    """Loads custom NCS tracks from assets/music/ncs_tracks or synthesizes upbeat NCS-style beds."""

    def __init__(
        self,
        music_dir: Optional[Path] = None,
        sfx_dir: Optional[Path] = None,
    ) -> None:
        self.music_dir = music_dir or Path("assets/music")
        self.ncs_dir = self.music_dir / "ncs_tracks"
        self.sfx_dir = sfx_dir or Path("assets/sound_effects")
        self.music_dir.mkdir(parents=True, exist_ok=True)
        self.ncs_dir.mkdir(parents=True, exist_ok=True)
        self.sfx_dir.mkdir(parents=True, exist_ok=True)
        self._active_music_source = "Procedural Upbeat NCS-Style Synth Bed"

    @staticmethod
    def _write_mono_wav(path: Path, samples: np.ndarray, sample_rate: int = SAMPLE_RATE) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        clipped = np.clip(samples, -1.0, 1.0)
        pcm = (clipped * 32767.0).astype(np.int16)
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm.tobytes())
        return path

    def ensure_sfx_library(self) -> Dict[str, Path]:
        """Create crisp transition SFX (whoosh, pop, signature channel chime)."""
        paths: Dict[str, Path] = {}

        # 1. Subtle Whoosh (0.45s)
        whoosh_path = self.sfx_dir / "subtle_whoosh.wav"
        if not whoosh_path.exists():
            dur = 0.45
            t = np.linspace(0, dur, int(SAMPLE_RATE * dur), endpoint=False)
            rng = np.random.default_rng(42)
            noise = rng.normal(0.0, 1.0, size=t.shape)
            kernel = np.ones(45) / 45.0
            smooth_noise = np.convolve(noise, kernel, mode="same")
            env = np.sin(np.pi * (t / dur)) ** 2
            self._write_mono_wav(whoosh_path, smooth_noise * env * 0.40)
        paths["subtle_whoosh"] = whoosh_path

        # 2. Soft Pop (0.18s)
        pop_path = self.sfx_dir / "soft_pop.wav"
        if not pop_path.exists():
            dur = 0.18
            t = np.linspace(0, dur, int(SAMPLE_RATE * dur), endpoint=False)
            freq = 320.0 + 480.0 * np.exp(-t * 25.0)
            env = np.exp(-t * 28.0)
            sig = np.sin(2.0 * np.pi * freq * t) * env * 0.45
            self._write_mono_wav(pop_path, sig)
        paths["soft_pop"] = pop_path

        # 3. Signature Channel Opening Chime (1.4s bright triad)
        chime_path = self.sfx_dir / "chime.wav"
        if not chime_path.exists():
            dur = 1.4
            t = np.linspace(0, dur, int(SAMPLE_RATE * dur), endpoint=False)
            n1 = np.sin(2.0 * np.pi * 523.25 * t) * np.exp(-t * 2.8)
            n2 = np.where(t >= 0.14, np.sin(2.0 * np.pi * 659.25 * (t - 0.14)) * np.exp(-(t - 0.14) * 2.5), 0.0)
            n3 = np.where(t >= 0.28, np.sin(2.0 * np.pi * 783.99 * (t - 0.28)) * np.exp(-(t - 0.28) * 2.0), 0.0)
            n4 = np.where(t >= 0.42, np.sin(2.0 * np.pi * 1046.50 * (t - 0.42)) * np.exp(-(t - 0.42) * 1.8), 0.0)
            self._write_mono_wav(chime_path, (n1 + n2 + n3 + n4) * 0.28)
        paths["chime"] = chime_path

        return paths

    def _find_custom_ncs_track(self) -> Optional[Path]:
        """Look for user-supplied royalty-free NCS audio files in assets/music/ncs_tracks/."""
        for ext in ("*.wav", "*.mp3", "*.m4a", "*.ogg", "*.flac"):
            found = sorted(self.ncs_dir.glob(ext))
            if found:
                return found[0]
        return None

    def generate_ambient_bed(self, duration_seconds: float, output_wav: Path) -> Path:
        """Use custom NCS track if placed in assets/music/ncs_tracks/, otherwise synthesize upbeat NCS-style bed."""
        dur = max(5.0, duration_seconds)
        custom_track = self._find_custom_ncs_track()

        if custom_track is not None:
            try:
                ff = FFmpegManager()
                ff.run_command(
                    [
                        "-y",
                        "-stream_loop",
                        "-1",
                        "-i",
                        str(custom_track),
                        "-t",
                        f"{dur:.3f}",
                        "-ac",
                        "1",
                        "-ar",
                        str(SAMPLE_RATE),
                        "-c:a",
                        "pcm_s16le",
                        str(output_wav),
                    ],
                    step_name="Prepare NCS Background Music",
                )
                self._active_music_source = f"Custom NCS Track ({custom_track.name})"
                return output_wav
            except Exception:
                pass

        # Fallback: Upbeat melodic electronic pluck + warm bassline inspired by NCS explainers
        self._active_music_source = "Procedural Upbeat NCS-Style Synth Bed"
        total_samples = int(SAMPLE_RATE * dur)
        t = np.linspace(0, dur, total_samples, endpoint=False)

        # 118 BPM four-bar chord progression (Am - F - C - G)
        bpm = 118.0
        beat_dur = 60.0 / bpm
        bar_dur = beat_dur * 4.0
        step_dur = beat_dur / 2.0  # 8th-note pluck pattern

        chord_roots = [220.00, 174.61, 261.63, 196.00]  # A3, F3, C4, G3
        chord_arps = [
            [440.00, 523.25, 659.25, 523.25],  # Am
            [349.23, 440.00, 523.25, 440.00],  # F
            [523.25, 659.25, 783.99, 659.25],  # C
            [392.00, 493.88, 587.33, 493.88],  # G
        ]

        bar_idx = (t // bar_dur).astype(int) % 4
        step_idx = (t // step_dur).astype(int)
        step_pos = np.mod(t, step_dur)
        beat_pos = np.mod(t, beat_dur)

        # Warm sub-bass pulse
        bass_freq = np.choose(bar_idx, [r / 2.0 for r in chord_roots])
        bass_env = np.exp(-beat_pos * 3.5)
        bass = np.sin(2.0 * np.pi * bass_freq * t) * bass_env * 0.24

        # Melodic 8th-note synth pluck
        arp_freqs = np.zeros_like(t)
        for c_i in range(4):
            mask = bar_idx == c_i
            note_sel = step_idx[mask] % 4
            arp_freqs[mask] = np.choose(note_sel, chord_arps[c_i])

        pluck_env = np.exp(-step_pos * 14.0)
        pluck = (
            0.7 * np.sin(2.0 * np.pi * arp_freqs * t)
            + 0.3 * np.sin(2.0 * np.pi * (arp_freqs * 2.0) * t)
        ) * pluck_env * 0.16

        # Soft electronic kick pulse on every beat
        kick_freq = 48.0 + 75.0 * np.exp(-beat_pos * 32.0)
        kick = np.sin(2.0 * np.pi * kick_freq * beat_pos) * np.exp(-beat_pos * 16.0) * 0.18

        bed = bass + pluck + kick

        # Smooth fade in & fade out
        fade_samples = min(int(SAMPLE_RATE * 1.5), total_samples // 4)
        if fade_samples > 0:
            bed[:fade_samples] *= np.linspace(0.0, 1.0, fade_samples)
            bed[-fade_samples:] *= np.linspace(1.0, 0.0, fade_samples)

        return self._write_mono_wav(output_wav, bed)

    def get_license_records(self) -> List[dict]:
        return [
            {
                "asset_category": "background_music",
                "asset_name": self._active_music_source,
                "source": "Local NCS Track / Fun Science & Explainers AI Studio Audio Synthesizer",
                "license": "Royalty-Free / NoCopyrightSounds Commercial Safe",
                "commercial_use_permitted": True,
            },
            {
                "asset_category": "sound_effects",
                "asset_name": "Procedural Transition Whoosh, Pop & Channel Opening Chime",
                "source": "Fun Science & Explainers AI Studio Audio Synthesizer",
                "license": "Original Programmatic Audio (Public Domain / CC0 Equivalent)",
                "commercial_use_permitted": True,
            },
        ]
    def ensure_cutaway_sfx_cue(self) -> Dict[str, Path]:
        """Return pop, whoosh, and combined pop_whoosh WAV paths for comic_cutaway."""
        lib = self.ensure_sfx_library()
        whoosh_p = lib.get("whoosh", self.sfx_dir / "subtle_whoosh.wav")
        pop_p = lib.get("pop", self.sfx_dir / "soft_pop.wav")
        combo_p = self.sfx_dir / "pop_whoosh.wav"
        if not combo_p.exists():
            sr = SAMPLE_RATE
            dur = 0.34
            n = int(sr * dur)
            tt = np.linspace(0.0, dur, n, endpoint=False)
            pop = np.sin(2.0 * np.pi * (420.0 - 240.0 * np.minimum(1.0, tt / 0.12)) * tt) * np.exp(-tt * 28.0) * 0.45
            rng = np.random.default_rng(7)
            env = np.sin(np.pi * np.clip(tt / dur, 0.0, 1.0)) ** 1.5
            wh = rng.normal(0.0, 0.22, n) * env
            self._write_mono_wav(combo_p, np.clip(pop + wh, -0.95, 0.95), sr)
        return {"pop": pop_p, "whoosh": whoosh_p, "pop_whoosh": combo_p}
