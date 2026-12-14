"""Combines scene narrations, SFX, and auto-ducked NCS background music into a master WAV."""

import logging
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np

from ai.storyboard_generator import StoryboardPackage
from audio.sound_manager import SAMPLE_RATE, SoundManager
from audio.tts_engine import SceneAudioResult


@dataclass
class TimelineTimingEntry:
    """Exact synchronized start/end timings for a scene after TTS synthesis."""

    scene_id: str
    scene_number: int
    chapter_title: str
    start_seconds: float
    end_seconds: float
    audio_duration_seconds: float
    narration_text: str


class AudioMixer:
    """Mixes narration, transition SFX, and sidechain-ducked NCS music into master_narration_mix.wav."""

    def __init__(
        self,
        sound_manager: Optional[SoundManager] = None,
        inter_scene_pause_seconds: float = 0.40,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.sound_manager = sound_manager or SoundManager()
        self.pause_sec = max(0.15, inter_scene_pause_seconds)
        self.logger = logger or logging.getLogger("fun_science_studio.audio")

    @staticmethod
    def _read_mono_wav_float(wav_path: Path) -> np.ndarray:
        with wave.open(str(wav_path), "rb") as wf:
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            raw = wf.readframes(wf.getnframes())

        if sampwidth == 2:
            data = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
        elif sampwidth == 1:
            data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float64) - 128.0) / 128.0
        else:
            data = np.frombuffer(raw, dtype=np.int32).astype(np.float64) / 2147483648.0

        if channels > 1:
            data = data.reshape(-1, channels).mean(axis=1)

        if framerate != SAMPLE_RATE and len(data) > 1:
            old_x = np.linspace(0.0, 1.0, len(data))
            new_len = int(round(len(data) * (SAMPLE_RATE / float(framerate))))
            new_x = np.linspace(0.0, 1.0, new_len)
            data = np.interp(new_x, old_x, data)

        return data

    def build_master_mix(
        self,
        storyboard: StoryboardPackage,
        scene_audio_map: Dict[str, SceneAudioResult],
        work_audio_dir: Path,
    ) -> Tuple[Path, List[TimelineTimingEntry]]:
        """Build master WAV track with auto-ducked NCS music and return exact scene timings."""
        work_audio_dir.mkdir(parents=True, exist_ok=True)
        sfx_paths = self.sound_manager.ensure_sfx_library()

        sfx_cache: Dict[str, np.ndarray] = {}
        for key, p in sfx_paths.items():
            if p.exists():
                sfx_cache[key] = self._read_mono_wav_float(p)

        timings: List[TimelineTimingEntry] = []
        cursor = 0.0
        scene_waveforms: List[Tuple[TimelineTimingEntry, np.ndarray]] = []

        for scene in storyboard.scenes:
            # Handle instrumental bumper scenes (e.g., consistent 3.5s channel opening)
            if not scene.narration_segment.strip():
                bumper_dur = max(3.0, round(scene.end_seconds - scene.start_seconds, 3))
                entry = TimelineTimingEntry(
                    scene_id=scene.scene_id,
                    scene_number=scene.scene_number,
                    chapter_title=scene.chapter_title,
                    start_seconds=round(cursor, 3),
                    end_seconds=round(cursor + bumper_dur, 3),
                    audio_duration_seconds=0.0,
                    narration_text="",
                )
                timings.append(entry)
                scene_waveforms.append((entry, np.zeros(0, dtype=np.float64)))
                cursor += bumper_dur
                continue

            audio_res = scene_audio_map.get(scene.scene_id)
            if not audio_res or not audio_res.wav_path.exists():
                continue

            samples = self._read_mono_wav_float(audio_res.wav_path)
            actual_dur = len(samples) / float(SAMPLE_RATE)
            scene_total_dur = actual_dur + self.pause_sec

            entry = TimelineTimingEntry(
                scene_id=scene.scene_id,
                scene_number=scene.scene_number,
                chapter_title=scene.chapter_title,
                start_seconds=round(cursor, 3),
                end_seconds=round(cursor + scene_total_dur, 3),
                audio_duration_seconds=round(actual_dur, 3),
                narration_text=scene.narration_segment,
            )
            timings.append(entry)
            scene_waveforms.append((entry, samples))
            cursor += scene_total_dur

        total_duration = max(1.0, cursor + 0.5)
        total_samples = int(np.ceil(total_duration * SAMPLE_RATE))

        narration_bus = np.zeros(total_samples, dtype=np.float64)
        sfx_bus = np.zeros(total_samples, dtype=np.float64)

        for idx, (entry, samples) in enumerate(scene_waveforms):
            start_idx = int(round(entry.start_seconds * SAMPLE_RATE))
            if len(samples) > 0:
                end_idx = min(total_samples, start_idx + len(samples))
                narration_bus[start_idx:end_idx] += samples[: end_idx - start_idx]

            # Play signature chime on bumper scenes, subtle whoosh on normal transitions
            if entry.audio_duration_seconds == 0.0 and "chime" in sfx_cache:
                chime = sfx_cache["chime"]
                c_end = min(total_samples, start_idx + len(chime))
                sfx_bus[start_idx:c_end] += chime[: c_end - start_idx] * 0.70
            elif idx > 0 and "subtle_whoosh" in sfx_cache:
                whoosh = sfx_cache["subtle_whoosh"]
                w_end = min(total_samples, start_idx + len(whoosh))
                sfx_bus[start_idx:w_end] += whoosh[: w_end - start_idx] * 0.42

        # Generate NCS-style background music and apply Sidechain Auto-Ducking
        bed_path = work_audio_dir / "ncs_background_bed.wav"
        self.sound_manager.generate_ambient_bed(total_duration, bed_path)
        music_data = self._read_mono_wav_float(bed_path)
        music_bus = np.zeros(total_samples, dtype=np.float64)
        m_len = min(total_samples, len(music_data))

        # Smooth speech energy envelope: drops music to 4.5% when narrator speaks, rises to 18% on pauses/bumper
        window = int(SAMPLE_RATE * 0.18)
        kernel = np.ones(window) / float(window)
        speech_env = np.convolve(np.abs(narration_bus), kernel, mode="same")
        duck_gain = np.where(speech_env > 0.018, 0.045, 0.18)
        music_bus[:m_len] = music_data[:m_len] * duck_gain[:m_len]

        # Mix buses with clear narrator priority and soft peak limiter
        mixed = (narration_bus * 0.96) + music_bus + sfx_bus
        peak = float(np.max(np.abs(mixed))) if len(mixed) > 0 else 1.0
        if peak > 0.95:
            mixed = mixed * (0.95 / peak)

        master_wav = work_audio_dir / "master_narration_mix.wav"
        self.sound_manager._write_mono_wav(master_wav, mixed, SAMPLE_RATE)
        self.logger.info(
            "[AudioMixer] Master mix selesai (%.1f detik, %d adegan, auto-ducked NCS bed).",
            total_duration,
            len(timings),
        )
        return master_wav, timings