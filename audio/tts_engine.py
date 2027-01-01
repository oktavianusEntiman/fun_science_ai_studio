"""Local American English Neural TTS engine (Kokoro-82M ONNX) with automatic model setup."""

import base64
import logging
import re
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Optional

from ai.storyboard_generator import StoryboardPackage

KOKORO_MODEL_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx"
)
KOKORO_VOICES_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"
)


@dataclass
class SceneAudioResult:
    """Metadata for a single rendered scene narration WAV file."""

    scene_id: str
    wav_path: Path
    duration_seconds: float
    backend_used: str
    voice_name: str


class LocalTTSEngine:
    """Generates natural, human-like American English WAV narration locally at $0 cost."""

    def __init__(
        self,
        voice_name: str = "af_heart",
        speaking_rate: float = 1.04,
        models_dir: Optional[Path] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.voice_name = voice_name
        self.speaking_rate = max(0.80, min(1.30, speaking_rate))
        self.models_dir = models_dir or Path("assets/tts_models")
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.logger = logger or logging.getLogger("fun_science_studio.audio")
        self._kokoro = None
        self._active_backend = self._init_kokoro_or_fallback()

    def _download_if_missing(self, url: str, target: Path) -> bool:
        if target.exists() and target.stat().st_size > 1_000_000:
            return True
        try:
            import requests

            self.logger.info("[TTS] Mengunduh model suara neural natural (%s)...", target.name)
            temp_file = target.with_suffix(".downloading")
            session = requests.Session()
            session.trust_env = False
            with session.get(url, stream=True, timeout=120) as resp:
                resp.raise_for_status()
                with open(temp_file, "wb") as fh:
                    for chunk in resp.iter_content(chunk_size=1024 * 256):
                        if chunk:
                            fh.write(chunk)
            temp_file.replace(target)
            self.logger.info("[TTS] Model suara %s siap digunakan.", target.name)
            return True
        except Exception as exc:
            self.logger.warning("[TTS] Gagal mengunduh %s: %s", target.name, exc)
            return False

    def _init_kokoro_or_fallback(self) -> str:
        """Load Kokoro-82M neural voice (natural human cadence), falling back to SAPI5 only if offline."""
        model_onnx = self.models_dir / "kokoro-v1.0.onnx"
        voices_bin = self.models_dir / "voices-v1.0.bin"

        try:
            from kokoro_onnx import Kokoro

            if self._download_if_missing(KOKORO_MODEL_URL, model_onnx) and self._download_if_missing(
                KOKORO_VOICES_URL, voices_bin
            ):
                self._kokoro = Kokoro(str(model_onnx), str(voices_bin))
                return "kokoro_onnx_neural"
        except Exception as exc:
            self.logger.warning("[TTS] kokoro-onnx belum siap, beralih ke SAPI5: %s", exc)

        return "windows_sapi5"

    @property
    def active_backend(self) -> str:
        return self._active_backend

    @staticmethod
    def clean_narration_for_speech(text: str) -> str:
        """Prepare clean conversational text with natural pause punctuation for neural TTS."""
        cleaned = re.sub(r"\[SCENE[^\]]*\]", "", text)
        cleaned = re.sub(r"[*_#`>]", "", cleaned)
        # Convert em-dashes and ellipses into natural breath pauses
        cleaned = cleaned.replace("—", ", ").replace("–", ", ").replace("...", ",")
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned

    @staticmethod
    def get_wav_duration(wav_path: Path) -> float:
        with wave.open(str(wav_path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return round(frames / float(rate), 3) if rate > 0 else 0.0

    def synthesize_text(self, text: str, output_wav: Path) -> SceneAudioResult:
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        clean_text = self.clean_narration_for_speech(text)
        if not clean_text:
            clean_text = "Let's dive right in and see what is actually going on."

        if self._active_backend == "kokoro_onnx_neural" and self._kokoro is not None:
            import soundfile as sf

            samples, sample_rate = self._kokoro.create(
                clean_text,
                voice=self.voice_name,
                speed=self.speaking_rate,
                lang="en-us",
            )
            sf.write(str(output_wav), samples, sample_rate, subtype="PCM_16")
            dur = self.get_wav_duration(output_wav)
            return SceneAudioResult(
                scene_id=output_wav.stem,
                wav_path=output_wav,
                duration_seconds=dur,
                backend_used="kokoro_onnx_neural (Apache-2.0)",
                voice_name=self.voice_name,
            )

        self._synthesize_windows_sapi5(clean_text, output_wav)
        dur = self.get_wav_duration(output_wav)
        return SceneAudioResult(
            scene_id=output_wav.stem,
            wav_path=output_wav,
            duration_seconds=dur,
            backend_used="windows_sapi5_en_us",
            voice_name="en-US System Narrator",
        )

    def _synthesize_windows_sapi5(self, text: str, output_wav: Path) -> None:
        sapi_rate = max(-4, min(4, int(round((self.speaking_rate - 1.0) * 10))))
        text_b64 = base64.b64encode(text.encode("utf-8")).decode("ascii")
        path_b64 = base64.b64encode(str(output_wav.resolve()).encode("utf-8")).decode("ascii")

        ps_script = (
            "Add-Type -AssemblyName System.Speech; "
            f"$text = [System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('{text_b64}')); "
            f"$outPath = [System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('{path_b64}')); "
            "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$voices = $synth.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'en-US*' }; "
            "if ($voices.Count -gt 0) { $synth.SelectVoice($voices[0].VoiceInfo.Name) }; "
            f"$synth.Rate = {sapi_rate}; "
            "$synth.Volume = 100; "
            "$synth.SetOutputToWaveFile($outPath); "
            "$synth.Speak($text); "
            "$synth.Dispose();"
        )

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            creationflags=creationflags,
            check=False,
        )
        if res.returncode != 0 or not output_wav.exists():
            raise RuntimeError(f"Windows SAPI5 TTS gagal menghasilkan WAV: {res.stderr.strip()}")

    def synthesize_storyboard(
        self,
        storyboard: StoryboardPackage,
        audio_dir: Path,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> Dict[str, SceneAudioResult]:
        audio_dir.mkdir(parents=True, exist_ok=True)
        results: Dict[str, SceneAudioResult] = {}
        total = len(storyboard.scenes)

        for idx, scene in enumerate(storyboard.scenes, 1):
            if cancel_check and not cancel_check():
                raise InterruptedError("Pembuatan narasi TTS dibatalkan oleh pengguna.")

            wav_path = audio_dir / f"{scene.scene_id}.wav"
            if wav_path.exists() and wav_path.stat().st_size > 2048:
                dur = self.get_wav_duration(wav_path)
                results[scene.scene_id] = SceneAudioResult(
                    scene_id=scene.scene_id,
                    wav_path=wav_path,
                    duration_seconds=dur,
                    backend_used=self._active_backend,
                    voice_name=self.voice_name,
                )
            else:
                self.logger.info(
                    "[TTS] Mensintesis narasi %s (%d/%d) via %s",
                    scene.scene_id,
                    idx,
                    total,
                    self._active_backend,
                )
                if not (scene.narration_segment or "").strip() or scene.scene_id == "scene_01b_bumper":
                    continue
                results[scene.scene_id] = self.synthesize_text(scene.narration_segment, wav_path)

            if progress_callback:
                progress_callback(idx, total, scene.scene_id)

        return results
