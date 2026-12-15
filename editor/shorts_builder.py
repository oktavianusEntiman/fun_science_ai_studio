"""Automated 9:16 (1080x1920) YouTube Shorts trailer generator with WAV-synced captions."""

import logging
import re
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any, List, Optional, Sequence

from ai.storyboard_generator import StoryboardPackage
from editor.ffmpeg_manager import FFmpegManager


class ShortsBuilder:
    """Creates a vertical 1080x1920 teaser Short (~30-36s) with strictly synced captions."""

    def __init__(
        self,
        ffmpeg_manager: Optional[FFmpegManager] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.ffmpeg = ffmpeg_manager or FFmpegManager()
        self.logger = logger or logging.getLogger("fun_science_studio.shorts")

    def _get_ffmpeg_exe(self) -> str:
        """Resolve FFmpeg binary path across FFmpegManager implementations and imageio-ffmpeg."""
        for attr in ("ffmpeg_path", "ffmpeg_bin", "executable", "bin_path", "ffmpeg"):
            val = getattr(self.ffmpeg, attr, None)
            if isinstance(val, (str, Path)) and str(val):
                return str(val)
        sys_ffmpeg = shutil.which("ffmpeg")
        if sys_ffmpeg:
            return sys_ffmpeg
        try:
            import imageio_ffmpeg

            return imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            return "ffmpeg"

    @staticmethod
    def _get_wav_duration_seconds(wav_path: Path) -> Optional[float]:
        """Read exact spoken audio duration directly from WAV header."""
        try:
            with wave.open(str(wav_path), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                if rate > 0:
                    return frames / float(rate)
        except Exception:
            pass
        return None

    @staticmethod
    def _format_ass_time(seconds: float) -> str:
        cs = max(0, int(round(seconds * 100)))
        hrs = cs // 360000
        rem = cs % 360000
        mins = rem // 6000
        rem = rem % 6000
        secs = rem // 100
        centis = rem % 100
        return f"{hrs}:{mins:02d}:{secs:02d}.{centis:02d}"

    @staticmethod
    def _split_caption_phrases(text: str, max_words: int = 5) -> List[str]:
        """Split narration into natural spoken phrases respecting punctuation boundaries."""
        cleaned = re.sub(r"\s+", " ", text.strip())
        if not cleaned:
            return []
        sentences = re.split(r"(?<=[.!?,;:])\s+", cleaned)
        phrases: List[str] = []
        for sentence in sentences:
            words = sentence.split()
            if not words:
                continue
            for idx in range(0, len(words), max_words):
                phrases.append(" ".join(words[idx : idx + max_words]))
        return phrases

    def _write_vertical_ass_subtitles(
        self,
        selected_scenes: list,
        spoken_durations: List[float],
        clip_durations: List[float],
        spoken_ratios: List[float],
        ass_path: Path,
        cta_duration: float = 3.5,
    ) -> None:
        """Generate character-weighted ASS captions matched to exact spoken WAV durations."""
        header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 1

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: HookBanner,Arial,52,&H0015CCFA,&H000000FF,&H001A120B,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,8,70,70,210,1
Style: CenterCaption,Arial,62,&H00FFFFFF,&H000000FF,&H0018120B,&H96000000,-1,0,0,0,100,100,0,0,1,5,3,2,80,80,520,1
Style: CtaBanner,Arial,58,&H0015CCFA,&H000000FF,&H0018120B,&HC8000000,-1,0,0,0,100,100,0,0,1,5,3,5,80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        total_body = sum(clip_durations)
        total_all = total_body + cta_duration
        events = [
            f"Dialogue: 1,0:00:00.00,{self._format_ass_time(total_all)},HookBanner,,0,0,0,,FIZZLETHEORY • QUICK MYSTERY"
        ]

        cursor = 0.0
        for sc, spoken_dur, clip_dur, ratio in zip(
            selected_scenes, spoken_durations, clip_durations, spoken_ratios
        ):
            full_words = sc.narration_segment.strip().split()
            if not full_words:
                cursor += clip_dur
                continue

            # Trim words proportionally if the scene was cut mid-way so captions never rush ahead
            if ratio < 0.99:
                keep_count = max(1, int(round(len(full_words) * ratio)))
                trimmed_text = " ".join(full_words[:keep_count])
            else:
                trimmed_text = " ".join(full_words)

            chunks = self._split_caption_phrases(trimmed_text, max_words=5)
            if not chunks:
                cursor += clip_dur
                continue

            # Weight each phrase by character length + punctuation pause weight
            weights = []
            for ch in chunks:
                pause_bonus = 4.0 if ch.endswith((".", "!", "?")) else (2.0 if ch.endswith(",") else 0.0)
                weights.append(max(1.0, float(len(ch)) + pause_bonus))
            total_weight = sum(weights)

            local_t = cursor
            active_speech_span = min(spoken_dur, clip_dur)
            for idx, (chunk, w) in enumerate(zip(chunks, weights)):
                seg_dur = active_speech_span * (w / total_weight)
                t0 = local_t
                t1 = min(cursor + active_speech_span, local_t + seg_dur)
                safe_txt = chunk.replace("{", "(").replace("}", ")")
                events.append(
                    f"Dialogue: 2,{self._format_ass_time(t0)},{self._format_ass_time(t1)},CenterCaption,,0,0,0,,{safe_txt}"
                )
                local_t = t1

            cursor += clip_dur

        cta_start = self._format_ass_time(max(0.0, total_body - 0.25))
        cta_end = self._format_ass_time(total_all)
        events.append(
            f"Dialogue: 3,{cta_start},{cta_end},CtaBanner,,0,0,0,,FULL EXPLANATION IN RELATED VIDEO ↓"
        )

        ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")

    def _find_scene_audio(self, project_dir: Path, scene_id: str) -> Optional[Path]:
        """Locate synthesized TTS narration file for a given scene_id."""
        audio_dir = project_dir / "audio"
        if not audio_dir.exists():
            return None
        for ext in ("wav", "mp3", "ogg"):
            candidate = audio_dir / f"{scene_id}.{ext}"
            if candidate.exists() and candidate.stat().st_size > 1000:
                return candidate
        matches = sorted(audio_dir.glob(f"{scene_id}*.*"))
        return matches[0] if matches else None

    def build_promo_short(
        self,
        storyboard: StoryboardPackage,
        scene_clips: List[Path],
        timings: Sequence[Any],
        output_short_mp4: Path,
        caption_txt_path: Path,
        work_dir: Path,
        max_body_seconds: float = 34.0,
    ) -> Optional[Path]:
        """Extract hook + setup scenes with exact WAV-duration synced captions and NCS music bed."""
        work_dir.mkdir(parents=True, exist_ok=True)
        output_short_mp4.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg_exe = self._get_ffmpeg_exe()
        project_dir = work_dir.parent

        clip_lookup = {p.stem: p for p in scene_clips}
        timing_lookup = {t.scene_id: t for t in timings}

        candidate_scenes = [
            sc
            for sc in storyboard.scenes
            if sc.infographic_template != "channel_opening_bumper"
            and sc.scene_id in clip_lookup
            and sc.scene_id in timing_lookup
        ]
        if not candidate_scenes:
            self.logger.warning("[Shorts] Tidak ada klip adegan yang tersedia untuk promo Short.")
            return None

        selected_scenes = []
        selected_clips: List[Path] = []
        selected_audios: List[Path] = []
        selected_clip_durations: List[float] = []
        selected_spoken_durations: List[float] = []
        selected_ratios: List[float] = []
        accum = 0.0

        for sc in candidate_scenes[:3]:
            t_info = timing_lookup[sc.scene_id]
            src_audio = self._find_scene_audio(project_dir, sc.scene_id)
            exact_wav_dur = self._get_wav_duration_seconds(src_audio) if src_audio else None
            timeline_dur = max(1.0, t_info.end_seconds - t_info.start_seconds)

            # Use exact spoken WAV duration + tiny 0.20s breath pause instead of bloated timeline padding
            natural_scene_dur = (exact_wav_dur + 0.20) if exact_wav_dur else timeline_dur
            remaining = max_body_seconds - accum
            if remaining < 4.5:
                break

            take_dur = min(natural_scene_dur, remaining)
            base_speech = exact_wav_dur if exact_wav_dur else timeline_dur
            spoken_in_clip = min(base_speech, take_dur)
            ratio = min(1.0, spoken_in_clip / max(0.1, base_speech))

            trimmed_clip = work_dir / f"trim_{sc.scene_id}.mp4"
            subprocess.run(
                [
                    ffmpeg_exe,
                    "-y",
                    "-i",
                    str(clip_lookup[sc.scene_id]),
                    "-t",
                    f"{take_dur:.3f}",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "20",
                    "-pix_fmt",
                    "yuv420p",
                    "-an",
                    str(trimmed_clip),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

            trimmed_wav = work_dir / f"trim_{sc.scene_id}.wav"
            if src_audio is not None:
                subprocess.run(
                    [
                        ffmpeg_exe,
                        "-y",
                        "-i",
                        str(src_audio),
                        "-af",
                        f"apad=whole_dur={take_dur:.3f},atrim=0:{take_dur:.3f},aresample=48000",
                        "-ac",
                        "2",
                        str(trimmed_wav),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            else:
                subprocess.run(
                    [
                        ffmpeg_exe,
                        "-y",
                        "-f",
                        "lavfi",
                        "-i",
                        "anullsrc=r=48000:cl=stereo",
                        "-t",
                        f"{take_dur:.3f}",
                        str(trimmed_wav),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )

            selected_scenes.append(sc)
            selected_clips.append(trimmed_clip)
            selected_audios.append(trimmed_wav)
            selected_clip_durations.append(take_dur)
            selected_spoken_durations.append(spoken_in_clip)
            selected_ratios.append(ratio)
            accum += take_dur

        if not selected_clips:
            return None

        concat_vid_list = work_dir / "shorts_vid_concat.txt"
        concat_vid_list.write_text(
            "\n".join(f"file '{p.resolve().as_posix()}'" for p in selected_clips),
            encoding="utf-8",
        )
        raw_tease_mp4 = work_dir / "tease_16x9.mp4"
        subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_vid_list),
                "-c",
                "copy",
                str(raw_tease_mp4),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        concat_aud_list = work_dir / "shorts_aud_concat.txt"
        concat_aud_list.write_text(
            "\n".join(f"file '{p.resolve().as_posix()}'" for p in selected_audios),
            encoding="utf-8",
        )
        raw_tease_wav = work_dir / "tease_audio.wav"
        subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_aud_list),
                "-c",
                "copy",
                str(raw_tease_wav),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        cta_hold = 3.5
        total_short_dur = accum + cta_hold

        ass_path = work_dir / "shorts_captions.ass"
        self._write_vertical_ass_subtitles(
            selected_scenes=selected_scenes,
            spoken_durations=selected_spoken_durations,
            clip_durations=selected_clip_durations,
            spoken_ratios=selected_ratios,
            ass_path=ass_path,
            cta_duration=cta_hold,
        )
        escaped_ass = ass_path.resolve().as_posix().replace(":", "\\:")

        vf_chain = (
            f"[0:v]tpad=stop_mode=clone:stop_duration={cta_hold:.2f},split=2[bg][fg];"
            "[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=28:4,eq=brightness=-0.18[bg_blur];"
            "[fg]scale=1080:-2[fg_scaled];"
            f"[bg_blur][fg_scaled]overlay=(W-w)/2:(H-h)/2-70,ass='{escaped_ass}'[vout]"
        )

        bed_wav = project_dir / "audio_mix" / "ncs_background_bed.wav"
        af_chain = (
            f"[1:a]apad=pad_dur={cta_hold:.2f},"
            f"afade=t=out:st={max(0.5, total_short_dur - 1.2):.2f}:d=1.2[voice];"
        )

        cmd_render = [
            ffmpeg_exe,
            "-y",
            "-i",
            str(raw_tease_mp4),
            "-i",
            str(raw_tease_wav),
        ]

        if bed_wav.exists():
            cmd_render.extend(["-i", str(bed_wav)])
            af_chain += (
                f"[2:a]atrim=0:{total_short_dur:.3f},volume=0.16,"
                f"afade=t=out:st={max(0.5, total_short_dur - 1.2):.2f}:d=1.2[bgm];"
                "[voice][bgm]amix=inputs=2:duration=first:dropout_transition=0[aout]"
            )
        else:
            af_chain += "[voice]anull[aout]"

        cmd_render.extend(
            [
                "-filter_complex",
                f"{vf_chain};{af_chain}",
                "-map",
                "[vout]",
                "-map",
                "[aout]",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                "-movflags",
                "+faststart",
                str(output_short_mp4),
            ]
        )

        self.logger.info(
            "[Shorts] Merender video promosi vertikal 9:16 sinkron (%.1f detik) -> %s",
            total_short_dur,
            output_short_mp4.name,
        )
        subprocess.run(cmd_render, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        hook_line = selected_scenes[0].narration_segment.strip().split(".")[0]
        caption_body = (
            f"{hook_line} 🤯🧠\n\n"
            f"Tap the Related Video below to watch the full breakdown on FizzleTheory!\n\n"
            f"#shorts #science #funfacts #fizzletheory #curiosity #didyouknow"
        )
        caption_txt_path.write_text(caption_body, encoding="utf-8")
        return output_short_mp4