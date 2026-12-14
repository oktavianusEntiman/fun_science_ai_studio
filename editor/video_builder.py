"""Assembles rendered scene MP4 clips, master audio WAV, and SRT subtitles into final_video.mp4."""

import logging
from pathlib import Path
from typing import List, Optional

from editor.ffmpeg_manager import FFmpegManager


class VideoBuilder:
    """Combines scene clips and master audio into a YouTube-ready 1920x1080 30fps H.264/AAC MP4."""

    def __init__(
        self,
        ffmpeg_manager: Optional[FFmpegManager] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.logger = logger or logging.getLogger("fun_science_studio.builder")
        self.ffmpeg = ffmpeg_manager or FFmpegManager(logger=self.logger)

    def build_final_video(
        self,
        scene_clips: List[Path],
        master_audio_wav: Path,
        output_mp4: Path,
        work_dir: Path,
        srt_path: Optional[Path] = None,
        burn_subtitles: bool = False,
    ) -> Path:
        """Concatenate scene clips, mux master audio, and optionally burn/attach subtitles."""
        if not scene_clips:
            raise ValueError("Daftar klip adegan kosong; tidak ada video untuk digabungkan.")
        if not master_audio_wav.exists():
            raise FileNotFoundError(f"Master audio tidak ditemukan: {master_audio_wav}")

        work_dir.mkdir(parents=True, exist_ok=True)
        output_mp4.parent.mkdir(parents=True, exist_ok=True)

        # 1. Write FFmpeg concat list file with forward slashes for Windows compatibility
        concat_txt = work_dir / "concat_scenes.txt"
        concat_lines = [
            f"file '{clip.resolve().as_posix()}'" for clip in scene_clips if clip.exists()
        ]
        if len(concat_lines) != len(scene_clips):
            raise FileNotFoundError("Sebagian file klip adegan hilang sebelum penggabungan.")
        concat_txt.write_text("\n".join(concat_lines), encoding="utf-8")

        stitched_video = work_dir / "stitched_video_only.mp4"
        self.ffmpeg.run_command(
            [
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_txt),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-r",
                "30",
                "-s",
                "1920x1080",
                "-pix_fmt",
                "yuv420p",
                str(stitched_video),
            ],
            step_name="Stitch Scene Clips",
        )

        # 2. Mux video + master AAC audio (and optional burned-in subtitles)
        temp_final = output_mp4.with_suffix(".rendering.mp4")
        if burn_subtitles and srt_path and srt_path.exists():
            # Escape Windows path colon/backslashes for FFmpeg subtitles filter
            escaped_srt = srt_path.resolve().as_posix().replace(":", "\\:")
            vf_filter = (
                f"subtitles='{escaped_srt}':force_style="
                "'FontName=Arial,FontSize=22,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
                "BorderStyle=1,Outline=2,Shadow=1,MarginV=36'"
            )
            self.ffmpeg.run_command(
                [
                    "-y",
                    "-i",
                    str(stitched_video),
                    "-i",
                    str(master_audio_wav),
                    "-vf",
                    vf_filter,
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
                    "-ar",
                    "44100",
                    "-shortest",
                    "-movflags",
                    "+faststart",
                    str(temp_final),
                ],
                step_name="Mux Final MP4 with Burned Subtitles",
            )
        else:
            self.ffmpeg.run_command(
                [
                    "-y",
                    "-i",
                    str(stitched_video),
                    "-i",
                    str(master_audio_wav),
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-ar",
                    "44100",
                    "-shortest",
                    "-movflags",
                    "+faststart",
                    str(temp_final),
                ],
                step_name="Mux Final MP4 (H.264 + AAC)",
            )

        temp_final.replace(output_mp4)
        self.logger.info("[VideoBuilder] Final MP4 berhasil diekspor: %s", output_mp4)
        return output_mp4