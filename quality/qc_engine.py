"""Automated Quality Control (QC) validator blocking critical errors before final export."""

from pathlib import Path
from typing import List, Optional, Tuple
from pydantic import BaseModel, Field

from ai.research_engine import ResearchDossier
from ai.script_generator import VideoScript
from ai.seo_generator import SeoMetadataPackage
from ai.storyboard_generator import StoryboardPackage
from editor.ffmpeg_manager import FFmpegManager
from editor.subtitle_engine import SubtitleCue
from visual.infographic_engine import extract_bar_chart_spec


class QualityReport(BaseModel):
    """Comprehensive pre-export verification report."""

    passed: bool
    critical_errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    metrics: dict = Field(default_factory=dict)
    compliance_summary: dict = Field(default_factory=dict)


class QualityControlEngine:
    """Validates video encoding, audio presence, subtitle sync, content integrity, and licenses."""

    _DUMMY_CHART_SEQUENCE = (42.0, 88.0, 65.0)
    _DUMMY_CHART_RATIOS = (0.42, 0.88, 0.65)

    def __init__(self, ffmpeg_manager: Optional[FFmpegManager] = None) -> None:  # type: ignore[name-defined]
        self.ffmpeg = ffmpeg_manager or FFmpegManager()

    def check_storyboard_visual_guardrails(
        self, storyboard: StoryboardPackage, props_dir: Optional[Path] = None
    ) -> Tuple[List[str], dict]:
        """Detect dummy charts, empty labels/callouts, question-form MYTH items, and out-of-bounds prop JSON."""
        import json

        warnings: List[str] = []
        dummy_scenes: List[str] = []
        empty_label_scenes: List[str] = []
        myth_question_scenes: List[str] = []
        empty_callout_scenes: List[str] = []
        pip_overflow_assets: List[str] = []

        for scene in getattr(storyboard, "scenes", []) or []:
            sid = str(getattr(scene, "scene_id", "unknown"))
            raw_labels = list(getattr(scene, "on_screen_text", []) or [])

            if any(not str(lbl).strip() for lbl in raw_labels):
                empty_label_scenes.append(sid)

            callouts = list(getattr(scene, "callouts", None) or [])
            for co in callouts:
                co_lbl = co.get("label", "") if isinstance(co, dict) else str(co)
                if not str(co_lbl).strip():
                    empty_callout_scenes.append(sid)
                    break

            tpl = getattr(scene, "infographic_template", "")
            if tpl == "animated_bar_or_line_chart":
                spec = extract_bar_chart_spec(scene)
                vals = [round(float(b["value"]), 2) for b in spec.get("bars", [])]
                if len(vals) >= 3 and (
                    tuple(vals[:3]) == self._DUMMY_CHART_SEQUENCE
                    or tuple(vals[:3]) == self._DUMMY_CHART_RATIOS
                ):
                    dummy_scenes.append(sid)
            elif tpl == "myth_vs_fact_split":
                for idx, lbl in enumerate(raw_labels):
                    s_lbl = str(lbl).strip()
                    if (idx == 0 or s_lbl.lower().startswith("myth")) and s_lbl.endswith("?"):
                        myth_question_scenes.append(sid)
                        break

        pdir = props_dir or Path("assets/props/chibi")
        if pdir.exists():
            for jf in sorted(pdir.glob("*.json")):
                try:
                    data = json.loads(jf.read_text(encoding="utf-8"))
                except Exception:
                    continue
                for sh in data.get("shapes", []) or []:
                    pts = sh.get("points") or []
                    xs = [p[0] for p in pts] if pts else [sh.get("x0"), sh.get("x1")]
                    ys = [p[1] for p in pts] if pts else [sh.get("y0"), sh.get("y1")]
                    xs = [v for v in xs if isinstance(v, (int, float))]
                    ys = [v for v in ys if isinstance(v, (int, float))]
                    if (xs and (min(xs) < 0 or max(xs) > 640)) or (ys and (min(ys) < 0 or max(ys) > 360)):
                        pip_overflow_assets.append(f"{jf.stem} (x={min(xs)}..{max(xs)}, y={min(ys)}..{max(ys)})")
                        break

        if len(dummy_scenes) > 1:
            warnings.append(f"Pola chart dummy [42, 88, 65] pada {len(dummy_scenes)} scene: {', '.join(dummy_scenes)}.")
        if empty_label_scenes:
            warnings.append(f"Label on_screen_text kosong pada scene: {', '.join(empty_label_scenes)}.")
        if empty_callout_scenes:
            warnings.append(f"Callout label kosong pada scene: {', '.join(empty_callout_scenes)}.")
        if myth_question_scenes:
            warnings.append(f"MYTH berbentuk pertanyaan (?) pada scene: {', '.join(myth_question_scenes)}.")
        if pip_overflow_assets:
            warnings.append(f"Aset prop chibi melebihi kanvas 640x360: {', '.join(pip_overflow_assets)}.")

        return warnings, {
            "visual_qc_dummy_chart_scenes": dummy_scenes,
            "visual_qc_empty_label_scenes": empty_label_scenes,
            "visual_qc_empty_callout_scenes": empty_callout_scenes,
            "visual_qc_myth_question_scenes": myth_question_scenes,
            "visual_qc_pip_overflow_assets": pip_overflow_assets,
        }

    def check_flat_vector_guardrails(
        self,
        beats: list,
        video_path: Optional[Path] = None,
        sample_timestamps: Optional[list] = None,
    ) -> dict:
        """Run Stage 3 flat_vector QC checks (headlines, casing, badges, duplicates, wipes)."""
        from visual.flat_vector.qc_flat_vector import audit_flat_vector_beats, audit_transition_frames
        warnings = audit_flat_vector_beats(beats or [])
        if video_path is not None and sample_timestamps:
            warnings.extend(audit_transition_frames(Path(video_path), sample_timestamps))
        return {"flat_vector_warnings": warnings, "flat_vector_ok": len(warnings) == 0}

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

        # 3b. Visual Guardrails (dummy chart percentages & empty badge labels)
        vg_warnings, vg_metrics = self.check_storyboard_visual_guardrails(storyboard)
        warnings.extend(vg_warnings)
        metrics.update(vg_metrics)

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
