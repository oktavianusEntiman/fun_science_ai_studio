"""Automated Quality Control (QC) validator blocking critical errors before final export."""

from pathlib import Path
from typing import List, Optional
from pydantic import BaseModel, Field

from ai.research_engine import ResearchDossier
from ai.script_generator import VideoScript
from ai.seo_generator import SeoMetadataPackage
from ai.storyboard_generator import StoryboardPackage
from editor.ffmpeg_manager import FFmpegManager
from editor.subtitle_engine import SubtitleCue


class QualityReport(BaseModel):
    """Comprehensive pre-export verification report."""

    passed: bool
    critical_errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    metrics: dict = Field(default_factory=dict)
    compliance_summary: dict = Field(default_factory=dict)


class QualityControlEngine:
    """Validates video encoding, audio presence, subtitle sync, content integrity, and licenses."""

    def __init__(self, ffmpeg_manager: Optional[FFmpegManager] = None) -> None:  # type: ignore[name-defined]
        self.ffmpeg = ffmpeg_manager or FFmpegManager()

    def run_all_checks(
        self,
        video_path: Path,
        thumbnail_path: Path,
        srt_path: Path,
        cues: List[SubtitleCue],
        script: VideoScript,
        dossier: ResearchDossier,
        storyboard: StoryboardPackage,
        seo: SeoMetadataPackage,
        license_manifest: dict,
        min_duration_seconds: int = 510,
    ) -> QualityReport:
        critical: List[str] = []
        warnings: List[str] = []
        metrics: dict = {}

        # 1. Video & Audio Stream Checks via FFprobe
        if not video_path.exists() or video_path.stat().st_size < 50_000:
            critical.append("File final_video.mp4 hilang atau ukurannya tidak valid.")
        else:
            probe = self.ffmpeg.probe_media(video_path)
            streams = probe.get("streams", [])
            fmt = probe.get("format", {})
            v_streams = [s for s in streams if s.get("codec_type") == "video"]
            a_streams = [s for s in streams if s.get("codec_type") == "audio"]

            if streams:
                if not v_streams:
                    critical.append("Stream video H.264 tidak ditemukan di final_video.mp4.")
                else:
                    vs = v_streams[0]
                    w = int(vs.get("width", 0))
                    h = int(vs.get("height", 0))
                    metrics["resolution"] = f"{w}x{h}"
                    if (w, h) != (1920, 1080):
                        critical.append(f"Resolusi video {w}x{h} tidak sesuai standar 1920x1080.")

                if not a_streams:
                    critical.append("Stream audio AAC tidak ditemukan di final_video.mp4.")
                else:
                    metrics["audio_codec"] = a_streams[0].get("codec_name", "unknown")

                dur = float(fmt.get("duration", 0.0) or 0.0)
                metrics["actual_video_duration_seconds"] = round(dur, 2)
                if dur < min_duration_seconds:
                    warnings.append(
                        f"Durasi aktual video ({dur/60:.1f} menit) di bawah target 8m30s ({min_duration_seconds}s)."
                    )

        # 2. Subtitle Checks
        if not srt_path.exists() or not cues:
            critical.append("File subtitles.srt kosong atau gagal dibuat.")
        else:
            metrics["subtitle_cue_count"] = len(cues)
            for i in range(1, len(cues)):
                if cues[i].start_seconds < cues[i - 1].end_seconds:
                    critical.append(f"Subtitle tumpang tindih pada indeks {cues[i].index}.")
                    break

        # 3. Content & Research Reference Checks
        if script.total_word_count < 900:
            warnings.append(f"Jumlah kata naskah ({script.total_word_count}) relatif pendek untuk long-form.")
        unverified_refs = [r.title for r in dossier.references if r.needs_manual_verification]
        if unverified_refs:
            warnings.append(
                f"{len(unverified_refs)} referensi/klaim ditandai untuk tinjauan tautan manual di sources.json."
            )

        # 4. Metadata & Thumbnail Checks
        if not thumbnail_path.exists():
            critical.append("File thumbnail.png (1280x720) tidak ditemukan.")
        if not seo.chapters or seo.chapters[0].timestamp != "00:00":
            critical.append("Daftar chapter YouTube wajib dimulai dari 00:00.")
        if not seo.selected_title.strip():
            critical.append("Judul video terpilih kosong.")

        # 5. Copyright & License Manifest Checks
        assets = license_manifest.get("assets", [])
        if not assets or not all(a.get("commercial_use_permitted") for a in assets):
            critical.append("Terdapat aset tanpa verifikasi izin penggunaan komersial di asset_license_manifest.json.")

        passed = len(critical) == 0
        return QualityReport(
            passed=passed,
            critical_errors=critical,
            warnings=warnings,
            metrics=metrics,
            compliance_summary={
                "technical_export_ready": passed,
                "copyright_and_license_verified": len(critical) == 0,
                "youtube_policy_notes": seo.youtube_policy_notes,
                "monetization_eligibility_note": (
                    "Aplikasi memverifikasi orisinalitas dan lisensi teknis, namun keputusan kelayakan "
                    "monetisasi YouTube Partner Program sepenuhnya ditentukan oleh YouTube."
                ),
            },
        )