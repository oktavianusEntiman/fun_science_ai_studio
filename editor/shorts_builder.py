"""Automated 9:16 (1080x1920) YouTube Shorts trailer generator with WAV-synced captions."""

import logging
import re
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any, List, Optional, Sequence, Tuple

from ai.storyboard_generator import StoryboardPackage
from editor.ffmpeg_manager import FFmpegManager


class ShortsBuilder:
    """Creates a vertical 1080x1920 teaser Short with ambient blurred backdrop and sentence-clean ending."""

    def __init__(
        self,
        ffmpeg_manager: Optional[FFmpegManager] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.ffmpeg = ffmpeg_manager or FFmpegManager()
        self.logger = logger or logging.getLogger("fun_science_studio.shorts")

    def _get_ffmpeg_exe(self) -> str:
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
        return "%d:%02d:%02d.%02d" % (hrs, mins, secs, centis)

    @staticmethod
    def _split_sentences(text: str) -> List[str]:
        cleaned = re.sub(r"\s+", " ", (text or "").strip())
        if not cleaned:
            return []
        parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", cleaned) if p.strip()]
        # Skip cold greeting lines unsuitable for fresh Shorts viewers
        return [p for p in parts if not p.lower().startswith("welcome back")]

    @staticmethod
    def _split_caption_phrases(text: str, max_words: int = 4) -> List[str]:
        cleaned = re.sub(r"\s+", " ", (text or "").strip())
        if not cleaned:
            return []
        sentences = re.split(r"(?<=[.!?,;:])\s+", cleaned)
        phrases: List[str] = []
        for sentence in sentences:
            words = sentence.split()
            for idx in range(0, len(words), max_words):
                phrases.append(" ".join(words[idx : idx + max_words]))
        return phrases

    @classmethod
    def _fit_sentence_window(
        cls,
        text: str,
        full_wav_dur: float,
        max_dur: float,
    ) -> Tuple[str, float, float]:
        """Return (trimmed_text, take_dur, ratio) cutting strictly on a complete sentence boundary."""
        sents = cls._split_sentences(text)
        if not sents:
            return text.strip(), min(full_wav_dur, max_dur), min(1.0, max_dur / max(0.1, full_wav_dur))
        total_chars = max(1, sum(len(s) for s in sents))
        if full_wav_dur <= max_dur + 0.5:
            joined = " ".join(sents)
            return joined, full_wav_dur, 1.0
        kept: List[str] = []
        acc_chars = 0
        for s in sents:
            cand_chars = acc_chars + len(s)
            est_dur = full_wav_dur * (cand_chars / float(total_chars))
            if kept and est_dur > max_dur:
                break
            kept.append(s)
            acc_chars = cand_chars
        ratio = min(1.0, acc_chars / float(total_chars))
        return " ".join(kept), max(3.5, full_wav_dur * ratio), ratio

    def _write_vertical_ass_subtitles(
        self,
        selected_texts: List[str],
        spoken_durations: List[float],
        clip_durations: List[float],
        ass_path: Path,
        cta_duration: float = 2.2,
    ) -> None:
        header = (
            "[Script Info]\n"
            "ScriptType: v4.00+\n"
            "PlayResX: 1080\n"
            "PlayResY: 1920\n"
            "WrapStyle: 1\n\n"
            "[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: HookBanner,Arial,46,&H0015CCFA,&H000000FF,&H001A120B,&HC0000000,-1,0,0,0,100,100,1,0,3,14,0,8,56,56,195,1\n"
            "Style: CenterCaption,Arial,66,&H00FFFFFF,&H000000FF,&H00141008,&HB0000000,-1,0,0,0,100,100,0,0,1,6,3,2,72,72,535,1\n"
            "Style: CtaBanner,Arial,46,&H0015CCFA,&H000000FF,&H00141008,&HE6000000,-1,0,0,0,100,100,1,0,3,16,0,2,60,60,210,1\n\n"
            "[Events]\n"
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        )
        total_body = sum(clip_durations)
        total_all = total_body + cta_duration
        banner_txt = "FIZZLE THEORY \u2022 EVERYDAY PHYSICS"
        cta_txt = "WATCH FULL VIDEO BELOW \u2193"
        events = [
            "Dialogue: 1,0:00:00.00,%s,HookBanner,,0,0,0,,%s"
            % (self._format_ass_time(total_all), banner_txt)
        ]

        cursor = 0.0
        for txt, spoken_dur, clip_dur in zip(selected_texts, spoken_durations, clip_durations):
            chunks = self._split_caption_phrases(txt, max_words=4)
            if not chunks:
                cursor += clip_dur
                continue
            weights = [
                max(1.0, float(len(ch)) + (4.0 if ch.endswith((".", "!", "?")) else (2.0 if ch.endswith(",") else 0.0)))
                for ch in chunks
            ]
            total_w = sum(weights)
            local_t = cursor
            span = min(spoken_dur, clip_dur)
            for ch, w in zip(chunks, weights):
                seg_d = span * (w / total_w)
                t0 = local_t
                t1 = min(cursor + span, local_t + seg_d)
                safe = ch.replace("{", "(").replace("}", ")")
                events.append(
                    "Dialogue: 2,%s,%s,CenterCaption,,0,0,0,,%s"
                    % (self._format_ass_time(t0), self._format_ass_time(t1), safe)
                )
                local_t = t1
            cursor += clip_dur

        cta_start = self._format_ass_time(max(0.0, total_body - 0.15))
        cta_end = self._format_ass_time(total_all)
        events.append("Dialogue: 3,%s,%s,CtaBanner,,0,0,0,,%s" % (cta_start, cta_end, cta_txt))
        ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")

    def _find_scene_audio(self, project_dir: Path, scene_id: str) -> Optional[Path]:
        audio_dir = project_dir / "audio"
        if not audio_dir.exists():
            return None
        for ext in ("wav", "mp3", "ogg"):
            candidate = audio_dir / ("%s.%s" % (scene_id, ext))
            if candidate.exists() and candidate.stat().st_size > 1000:
                return candidate
        matches = sorted(audio_dir.glob("%s*.*" % scene_id))
        return matches[0] if matches else None

    def build_promo_short(
        self,
        storyboard: StoryboardPackage,
        scene_clips: List[Path],
        timings: Sequence[Any],
        output_short_mp4: Path,
        caption_txt_path: Path,
        work_dir: Path,
        max_body_seconds: float = 40.0,
    ) -> Optional[Path]:
        """Build 1080x1920 vertical promo Short with blurred ambient backdrop, zoomed hero window, and clean sentence ending."""
        work_dir.mkdir(parents=True, exist_ok=True)
        output_short_mp4.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg_exe = self._get_ffmpeg_exe()
        project_dir = work_dir.parent

        clip_lookup = {p.stem: p for p in scene_clips}
        timing_lookup = {t.scene_id: t for t in timings}

        candidate_scenes = [
            sc for sc in storyboard.scenes
            if sc.infographic_template != "channel_opening_bumper"
            and sc.scene_id in clip_lookup
            and sc.scene_id in timing_lookup
        ]
        if not candidate_scenes:
            self.logger.warning("[Shorts] Tidak ada klip adegan yang tersedia untuk promo Short.")
            return None

        selected_texts: List[str] = []
        selected_clips: List[Path] = []
        selected_audios: List[Path] = []
        selected_clip_durs: List[float] = []
        selected_spoken_durs: List[float] = []
        accum = 0.0

        # Prioritize the Cold Open Hook cleanly so the Short ends on its natural open-loop cliffhanger
        for sc in candidate_scenes[:2]:
            t_info = timing_lookup[sc.scene_id]
            src_audio = self._find_scene_audio(project_dir, sc.scene_id)
            exact_wav_dur = self._get_wav_duration_seconds(src_audio) if src_audio else None
            timeline_dur = max(1.0, t_info.end_seconds - t_info.start_seconds)
            base_speech = exact_wav_dur if exact_wav_dur else timeline_dur
            remaining = max_body_seconds - accum
            if accum >= 24.0 or remaining < 8.0:
                break

            fit_txt, spoken_in_clip, _ratio = self._fit_sentence_window(
                sc.narration_segment, base_speech, remaining
            )
            take_dur = min(remaining, spoken_in_clip + 0.18)

            trimmed_clip = work_dir / ("trim_%s.mp4" % sc.scene_id)
            subprocess.run(
                [
                    ffmpeg_exe, "-y", "-i", str(clip_lookup[sc.scene_id]),
                    "-t", "%.3f" % take_dur,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                    "-pix_fmt", "yuv420p", "-an", str(trimmed_clip),
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )

            trimmed_wav = work_dir / ("trim_%s.wav" % sc.scene_id)
            if src_audio is not None:
                subprocess.run(
                    [
                        ffmpeg_exe, "-y", "-i", str(src_audio),
                        "-af", "apad=whole_dur=%.3f,atrim=0:%.3f,aresample=48000" % (take_dur, take_dur),
                        "-ac", "2", str(trimmed_wav),
                    ],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            else:
                subprocess.run(
                    [
                        ffmpeg_exe, "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                        "-t", "%.3f" % take_dur, str(trimmed_wav),
                    ],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )

            selected_texts.append(fit_txt)
            selected_clips.append(trimmed_clip)
            selected_audios.append(trimmed_wav)
            selected_clip_durs.append(take_dur)
            selected_spoken_durs.append(min(spoken_in_clip, take_dur))
            accum += take_dur

        if not selected_clips:
            return None

        concat_vid = work_dir / "shorts_vid_concat.txt"
        concat_vid.write_text("\n".join("file '%s'" % p.resolve().as_posix() for p in selected_clips), encoding="utf-8")
        raw_tease_mp4 = work_dir / "tease_16x9.mp4"
        subprocess.run(
            [ffmpeg_exe, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_vid), "-c", "copy", str(raw_tease_mp4)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        concat_aud = work_dir / "shorts_aud_concat.txt"
        concat_aud.write_text("\n".join("file '%s'" % p.resolve().as_posix() for p in selected_audios), encoding="utf-8")
        raw_tease_wav = work_dir / "tease_audio.wav"
        subprocess.run(
            [ffmpeg_exe, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_aud), "-c", "copy", str(raw_tease_wav)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        cta_hold = 2.2
        total_short_dur = accum + cta_hold

        ass_path = work_dir / "shorts_captions.ass"
        self._write_vertical_ass_subtitles(
            selected_texts=selected_texts,
            spoken_durations=selected_spoken_durs,
            clip_durations=selected_clip_durs,
            ass_path=ass_path,
            cta_duration=cta_hold,
        )
        escaped_ass = ass_path.resolve().as_posix().replace(":", "\\:")

        # Ambient blurred full-height backdrop + zoomed 1080x652 framed hero (trims only outer dark margin)
        vf_chain = (
            "[0:v]tpad=stop_mode=clone:stop_duration=%.2f,split=2[bgsrc][fgsrc];"
            "[bgsrc]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,gblur=sigma=28,eq=brightness=-0.26:saturation=1.25[bg];"
            "[fgsrc]scale=1156:650:force_original_aspect_ratio=increase,crop=1080:650,pad=1084:654:2:2:color=#38bdf8@0.55[fg];"
            "[bg][fg]overlay=(W-w)/2:430,ass='%s'[vout]"
        ) % (cta_hold, escaped_ass)

        bed_wav = project_dir / "audio_mix" / "ncs_background_bed.wav"
        af_chain = "[1:a]apad=pad_dur=%.2f,afade=t=out:st=%.2f:d=0.9[voice];" % (
            cta_hold, max(0.5, total_short_dur - 0.9)
        )
        cmd = [ffmpeg_exe, "-y", "-i", str(raw_tease_mp4), "-i", str(raw_tease_wav)]
        if bed_wav.exists():
            cmd.extend(["-i", str(bed_wav)])
            af_chain += (
                "[2:a]atrim=0:%.3f,volume=0.18,afade=t=out:st=%.2f:d=1.0[bgm];"
                "[voice][bgm]amix=inputs=2:duration=first:dropout_transition=0[aout]"
            ) % (total_short_dur, max(0.5, total_short_dur - 1.0))
        else:
            af_chain += "[voice]anull[aout]"

        cmd.extend([
            "-filter_complex", "%s;%s" % (vf_chain, af_chain),
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
            str(output_short_mp4),
        ])

        self.logger.info(
            "[Shorts] Merender video promosi vertikal 9:16 sinkron (%.1f detik) -> %s",
            total_short_dur, output_short_mp4.name,
        )
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        hook_line = (self._split_sentences(selected_texts[0]) or [selected_texts[0]])[0]
        caption_body = (
            "%s \U0001f92f\U0001f9e0\n\n"
            "Tap the Related Video below to watch the full breakdown on Fizzle Theory!\n\n"
            "#shorts #science #physics #fizzletheory #curiosity #didyouknow"
        ) % hook_line
        caption_txt_path.write_text(caption_body, encoding="utf-8")
        return output_short_mp4
