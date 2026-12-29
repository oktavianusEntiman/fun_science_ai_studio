"""Background QRunnable workers executing the complete 12-stage YouTube production pipeline."""

import json
import re
import threading
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, Signal

from ai.gemini_client import GeminiClient, QuotaExhaustedError
from ai.research_engine import ResearchEngine
from ai.script_generator import ScriptGenerator
from ai.seo_generator import SeoGenerator, SeoMetadataPackage, ThumbnailConcept, YoutubePolicyNotes
from ai.storyboard_generator import StoryboardGenerator
from ai.title_generator import TitleCandidate, TitleGenerator, TitlePackage, TitleScores
from integrations.handoff_loader import StudioProductionBrief, load_studio_handoff
from audio.audio_mixer import AudioMixer
from audio.sound_manager import SoundManager
from audio.tts_engine import LocalTTSEngine
from config.settings import AppSettings
from core.cache_manager import CacheManager
from core.packager import OutputPackager
from core.project_manager import PRODUCTION_STAGES, ProjectManager
from editor.ffmpeg_manager import FFmpegManager
from editor.shorts_builder import ShortsBuilder
from editor.subtitle_engine import SubtitleEngine
from editor.video_builder import VideoBuilder
from quality.qc_engine import QualityControlEngine
from thumbnail.thumbnail_generator import ThumbnailGenerator
from visual.scene_renderer import SceneRenderer

class WorkerSignals(QObject):
    """Qt signals emitted by background pipeline tasks."""

    progress = Signal(int, int, str)  # completed_steps, total_steps, stage_name
    stage_preview = Signal(str, str)  # section_key, content_or_path
    titles_ready = Signal(list, int)  # list of title strings, selected_index
    finished = Signal(bool, str, str)  # success, message, output_dir
    error = Signal(str)
    paused = Signal(str)


class ConnectionTestWorker(QRunnable):
    """Tests Gemini API connectivity off the main UI thread."""

    def __init__(self, client: GeminiClient, model: str, callback: Callable[[bool, str], None]) -> None:
        super().__init__()
        self.client = client
        self.model = model
        self.callback = callback

    def run(self) -> None:
        ok, msg = self.client.test_connection(model=self.model)
        self.callback(ok, msg)


class FullProductionWorker(QRunnable):
    """Executes all 12 production stages from Topic Input to Final MP4 & YouTube Package."""

    def __init__(
        self,
        topic: str,
        settings: AppSettings,
        client: GeminiClient,
        project_manager: ProjectManager,
        pause_before_render: bool = False,
        handoff_path: str | Path | None = None,
    ) -> None:
        super().__init__()
        self.topic = topic
        self.settings = settings
        self.client = client
        self.project_manager = project_manager
        self.cache = CacheManager(settings.cache_dir)
        self.pause_before_render = pause_before_render
        self.handoff_brief: StudioProductionBrief | None = (
            load_studio_handoff(handoff_path) if handoff_path else None
        )
        if self.handoff_brief and not self.topic.strip():
            self.topic = self.handoff_brief.topic_name or self.handoff_brief.selected_title
        self.content_brief: StudioProductionBrief = (
            self.handoff_brief
            if self.handoff_brief is not None
            else __import__("integrations.handoff_loader", fromlist=["create_manual_content_brief"]).create_manual_content_brief(self.topic)
        )
        self.signals = WorkerSignals()
        self._pause_event = threading.Event()
        self._pause_event.set()
        self._cancel_requested = False

    def request_pause(self) -> None:
        self._pause_event.clear()

    def request_resume(self) -> None:
        self._pause_event.set()

    def request_cancel(self) -> None:
        self._cancel_requested = True
        self._pause_event.set()

    def _check_control_flags(self) -> bool:
        self._pause_event.wait()
        return not self._cancel_requested

    def run(self) -> None:
        total_stages = len(PRODUCTION_STAGES)
        output_path = self.settings.output_dir
        try:
            checkpoint, project_path, output_path = self.project_manager.create_or_load_project(
                self.topic
            )
            checkpoint.status = "running"
            self.project_manager.save_checkpoint(checkpoint, project_path)

            def mark_stage_done(idx: int) -> None:
                stage_name = PRODUCTION_STAGES[idx]
                if stage_name not in checkpoint.completed_stages:
                    checkpoint.completed_stages.append(stage_name)
                checkpoint.current_stage_index = min(idx + 1, total_stages - 1)
                checkpoint.current_stage_name = PRODUCTION_STAGES[checkpoint.current_stage_index]
                self.project_manager.save_checkpoint(checkpoint, project_path)

            # 1. Initializing
            self.signals.progress.emit(0, total_stages, PRODUCTION_STAGES[0])
            if not self._check_control_flags():
                raise InterruptedError("Produksi dibatalkan oleh pengguna.")
            mark_stage_done(0)

            # 2. Researching Topic
            self.signals.progress.emit(1, total_stages, PRODUCTION_STAGES[1])
            if not self._check_control_flags():
                raise InterruptedError("Produksi dibatalkan oleh pengguna.")
            upstream_research_ctx = ""
            if self.handoff_brief:
                from ai.research_engine import ResearchDossier
                notes = []
                if self.handoff_brief.scientific_verification_notes:
                    notes.append(json.dumps(self.handoff_brief.scientific_verification_notes, ensure_ascii=False))
                if self.handoff_brief.data_limitations:
                    notes.extend([str(x) for x in self.handoff_brief.data_limitations])
                dossier = ResearchDossier(
                    topic=self.topic,
                    core_scientific_question=getattr(self.handoff_brief, "core_question", None) or self.topic,
                    discipline=getattr(self.handoff_brief, "category", None) or "General Science",
                    verified_key_facts=notes,
                    established_consensus=notes,
                )
                self.client.logger.info(
                    "[AI] Melewati Stage Researching Topic: menggunakan dossier dari JSON FizzleTheory (0 API call)."
                )
            else:
                dossier = ResearchEngine(self.client, self.cache).run(
                    self.topic, upstream_context=upstream_research_ctx
                )
            mark_stage_done(1)

            # 3. Generating Titles
            self.signals.progress.emit(2, total_stages, PRODUCTION_STAGES[2])
            if not self._check_control_flags():
                raise InterruptedError("Produksi dibatalkan oleh pengguna.")

            if self.handoff_brief:
                from ai.title_generator import TitleCandidate, TitlePackage  # sesuaikan nama model jika berbeda

                all_titles = [self.handoff_brief.selected_title] + [
                    t for t in self.handoff_brief.alternative_titles
                    if t != self.handoff_brief.selected_title
                ]
                default_scores = TitleScores(
                    curiosity=9,
                    search_relevance=9,
                    clarity=9,
                    audience_appeal=9,
                    accuracy=10,
                    click_potential=9,
                )
                candidates = [
                    TitleCandidate(
                        title=t,
                        scores=default_scores,
                        total_score=55 - idx,
                        rationale="Imported from FizzleTheory Intelligence market & SEO brief.",
                    )
                    for idx, t in enumerate(all_titles[:5])
                ]
                title_pkg = TitlePackage(
                    topic=self.topic,
                    selected_title=self.handoff_brief.selected_title,
                    selected_index=0,
                    selection_explanation="Selected by FizzleTheory Intelligence SEO & Opportunity Engine.",
                    candidates=candidates,
                )
            else:
                title_pkg = TitleGenerator(self.client, self.cache).run(self.topic, dossier)

            # Hormati titles.json lama hanya pada mode manual (jangan timpa handoff Intelligence baru)
            existing_titles_file = output_path / "titles.json"
            if not self.handoff_brief and existing_titles_file.exists():
                try:
                    saved_t = json.loads(existing_titles_file.read_text(encoding="utf-8"))
                    if saved_t.get("selected_title"):
                        title_pkg.selected_title = saved_t["selected_title"]
                except Exception:
                    pass

            title_lines = [
                f"SELECTED: {title_pkg.selected_title}\nWhy: {title_pkg.selection_explanation}\n",
                "--- ALL 5 CANDIDATES ---",
            ]
            for idx, c in enumerate(title_pkg.candidates, 1):
                title_lines.append(f"{idx}. [{c.total_score}/60] {c.title}\n   {c.rationale}")
            self.signals.stage_preview.emit("title_preview", "\n".join(title_lines))
            self.signals.titles_ready.emit(
                [c.title for c in title_pkg.candidates], title_pkg.selected_index
            )
            mark_stage_done(2)

            # 4. Writing Script
            self.signals.progress.emit(3, total_stages, PRODUCTION_STAGES[3])
            if not self._check_control_flags():
                raise InterruptedError("Produksi dibatalkan oleh pengguna.")

            script = ScriptGenerator(self.client, self.cache).run(
                topic=self.topic,
                selected_title=title_pkg.selected_title,
                dossier=dossier,
                target_wpm=self.settings.target_wpm,
                min_duration_seconds=self.settings.min_duration_seconds,
                brief_context=self.handoff_brief.to_script_prompt_context() if self.handoff_brief else "",
            )
            est_mins = script.estimated_duration_seconds / 60.0
            script_header = (
                f"# {script.selected_title}\n"
                f"Words: {script.total_word_count} | Est. Duration: {est_mins:.1f} min @ {script.target_wpm} WPM | "
                f"Scenes: {len(script.sections)}\n\n"
            )
            self.signals.stage_preview.emit("script_preview", script_header + script.full_markdown)
            mark_stage_done(3)

            # 5. Generating Storyboard
            self.signals.progress.emit(4, total_stages, PRODUCTION_STAGES[4])
            if not self._check_control_flags():
                raise InterruptedError("Produksi dibatalkan oleh pengguna.")
            from ai.storyboard_generator import StoryboardPackage
            _sb_candidates = [
                project_path / "storyboard.json",
                output_path / "storyboard.json",
            ]
            _sb_file = next((f for f in _sb_candidates if f.exists() and f.stat().st_size > 100), None)
            if _sb_file is not None:
                storyboard = StoryboardPackage.model_validate_json(_sb_file.read_text(encoding="utf-8"))
                self.client.logger.info(f"[Cache] Loaded existing storyboard.json from {_sb_file} (0 AI tokens used!)")
            else:
                storyboard = StoryboardGenerator(self.client, self.cache).run(script)
                (project_path / "storyboard.json").write_text(storyboard.model_dump_json(indent=2), encoding="utf-8")
            self.signals.stage_preview.emit(
                "storyboard_preview", storyboard.model_dump_json(indent=2)
            )
            mark_stage_done(4)

            # 6. Generating Narration (Audio terlebih dahulu agar durasi visual presisi 100% dengan suara!)
            self.signals.progress.emit(5, total_stages, "Generating Narration (Local TTS)")
            if not self._check_control_flags():
                raise InterruptedError("Produksi dibatalkan oleh pengguna.")
            tts_engine = LocalTTSEngine(models_dir=self.settings.assets_dir / "tts_models")
            scene_audio_map = tts_engine.synthesize_storyboard(
                storyboard=storyboard,
                audio_dir=project_path / "audio",
                cancel_check=self._check_control_flags,
            )
            sound_mgr = SoundManager(
                music_dir=self.settings.assets_dir / "music",
                sfx_dir=self.settings.assets_dir / "sound_effects",
            )
            mixer = AudioMixer(sound_manager=sound_mgr)
            master_wav, timings = mixer.build_master_mix(
                storyboard=storyboard,
                scene_audio_map=scene_audio_map,
                work_audio_dir=project_path / "audio_mix",
            )
            # Perbarui durasi aktual di objek storyboard agar chapter & SEO akurat
            scene_durations = {}
            timing_lookup = {t.scene_id: t for t in timings}
            for sc in storyboard.scenes:
                if sc.scene_id in timing_lookup:
                    t_entry = timing_lookup[sc.scene_id]
                    sc.start_seconds = t_entry.start_seconds
                    sc.end_seconds = t_entry.end_seconds
                    scene_durations[sc.scene_id] = round(
                        t_entry.end_seconds - t_entry.start_seconds, 3
                    )
            if timings:
                storyboard.total_duration_seconds = timings[-1].end_seconds
            mark_stage_done(6)

            # 7. Creating Visual Assets (1080p 30FPS per scene)
            self.signals.progress.emit(6, total_stages, PRODUCTION_STAGES[5])
            if not self._check_control_flags():
                raise InterruptedError("Produksi dibatalkan oleh pengguna.")

            if self.pause_before_render:
                self.pause_before_render = False  # Hanya pause satu kali sebelum render visual
                self.request_pause()
                self.signals.paused.emit(
                    "Auto-Pause aktif: Storyboard & Audio selesai! "
                    "Silakan isi aset video/gambar di tab 'AI Plus / Flow Bridge', "
                    "lalu klik tombol 'Resume' untuk merender video final."
                )
                self._pause_event.wait()
                if self._cancel_requested:
                    raise InterruptedError("Produksi dibatalkan oleh pengguna.")

            project_slug = project_path.name
            project_flow_dir = self.settings.assets_dir / "flow_imports" / project_slug
            project_flow_dir.mkdir(parents=True, exist_ok=True)

            renderer = SceneRenderer(
                width=1920,
                height=1080,
                fps=30,
                characters_dir=self.settings.assets_dir / "characters",
                flow_imports_dir=project_flow_dir,
                engine_mode=self.settings.animation_engine_mode,
                gemini_client=self.client,
                art_cache_dir=project_path / "ai_art",
                logger=self.client.logger,
            )
            scene_clips = renderer.render_all_scenes(
                storyboard=storyboard,
                scenes_dir=project_path / "scenes",
                scene_durations=scene_durations,
                cancel_check=self._check_control_flags,
            )
            mark_stage_done(5)

            # 8. Creating Subtitles (.srt)
            self.signals.progress.emit(7, total_stages, PRODUCTION_STAGES[7])
            if not self._check_control_flags():
                raise InterruptedError("Produksi dibatalkan oleh pengguna.")
            srt_path = output_path / "subtitles.srt"
            cues = SubtitleEngine().write_srt(timings, srt_path)
            mark_stage_done(7)

            # 9. Rendering Final MP4 Video
            self.signals.progress.emit(8, total_stages, PRODUCTION_STAGES[8])
            if not self._check_control_flags():
                raise InterruptedError("Produksi dibatalkan oleh pengguna.")
            ffmpeg_mgr = FFmpegManager()
            final_mp4 = output_path / "final_video.mp4"
            VideoBuilder(ffmpeg_manager=ffmpeg_mgr).build_final_video(
                scene_clips=scene_clips,
                master_audio_wav=master_wav,
                output_mp4=final_mp4,
                work_dir=project_path / "video_work",
                srt_path=srt_path,
                burn_subtitles=False,
            )
            promo_short_mp4 = output_path / "promo_short.mp4"
            shorts_caption_txt = output_path / "shorts_caption.txt"
            ShortsBuilder(ffmpeg_manager=ffmpeg_mgr).build_promo_short(
                storyboard=storyboard,
                scene_clips=scene_clips,
                timings=timings,
                output_short_mp4=promo_short_mp4,
                caption_txt_path=shorts_caption_txt,
                work_dir=project_path / "shorts_work",
            )
            mark_stage_done(8)

            # 10. Generating Thumbnail & SEO Metadata
            self.signals.progress.emit(9, total_stages, PRODUCTION_STAGES[9])
            if not self._check_control_flags():
                raise InterruptedError("Produksi dibatalkan oleh pengguna.")

            seo = SeoGenerator(self.client, self.cache).run(
                title_pkg.selected_title, dossier, storyboard
            )
            if self.handoff_brief:
                seo_meta = self.handoff_brief.to_seo_metadata_dict()
                seo.description = seo_meta["description"]
                seo.tags = seo_meta["tags"]
            seo_summary = (
                "\n\n--- YOUTUBE DESCRIPTION ---\n"
                + seo.description
                + "\n\n--- CHAPTERS ---\n"
                + "\n".join(f"{c.timestamp} {c.title}" for c in seo.chapters)
                + "\n\n--- MID-ROLL NOTES ---\n"
                + "\n".join(seo.midroll_suggestions)
                + "\n\n--- TAGS ---\n"
                + ", ".join(seo.tags)
            )
            self.signals.stage_preview.emit("title_preview", "\n".join(title_lines) + seo_summary)

            thumb_path = output_path / "thumbnail.png"
            primary_char = storyboard.characters[0] if storyboard.characters else None
            concept_head = seo.thumbnail_concept.headline_text if seo.thumbnail_concept else None
            ThumbnailGenerator(
                characters_dir=self.settings.assets_dir / "characters"
            ).generate(
                selected_title=title_pkg.selected_title,
                output_png=thumb_path,
                character=primary_char,
                concept_headline=concept_head,
            )
            self.signals.stage_preview.emit("thumbnail_preview", str(thumb_path))
            mark_stage_done(9)

            # 11. Running Quality Checks
            self.signals.progress.emit(10, total_stages, PRODUCTION_STAGES[10])
            license_manifest = OutputPackager.build_license_manifest(
                storyboard=storyboard,
                tts_backend=tts_engine.active_backend,
                tts_voice=tts_engine.voice_name,
                audio_license_records=sound_mgr.get_license_records(),
            )
            qc_report = QualityControlEngine(ffmpeg_manager=ffmpeg_mgr).run_all_checks(
                video_path=final_mp4,
                thumbnail_path=thumb_path,
                srt_path=srt_path,
                cues=cues,
                script=script,
                dossier=dossier,
                storyboard=storyboard,
                seo=seo,
                license_manifest=license_manifest,
                min_duration_seconds=self.settings.min_duration_seconds,
            )
            mark_stage_done(10)

            # 12. Packaging Final Output
            self.signals.progress.emit(11, total_stages, PRODUCTION_STAGES[11])
            missing_files = OutputPackager.write_all_package_files(
                output_dir=output_path,
                dossier=dossier,
                title_pkg=title_pkg,
                script=script,
                storyboard=storyboard,
                seo=seo,
                license_manifest=license_manifest,
                qc_report=qc_report,
            )
            try:
                prov = self.content_brief.to_provenance_dict(
                    studio_model=getattr(self.client, "default_model", "")
                )
                prov["production_status"] = "completed" if (qc_report.passed and not missing_files) else "qc_failed"
                (output_path / "provenance.json").write_text(
                    json.dumps(prov, indent=2, ensure_ascii=False), encoding="utf-8"
                )
            except Exception:
                pass
            mark_stage_done(11)

            if not qc_report.passed or missing_files:
                checkpoint.status = "qc_failed"
                self.project_manager.save_checkpoint(checkpoint, project_path)
                err_details = "\n".join(qc_report.critical_errors + [f"Missing: {m}" for m in missing_files])
                self.signals.error.emit(f"Quality Control menahan ekspor akhir:\n{err_details}")
                return

            checkpoint.status = "completed"
            self.project_manager.save_checkpoint(checkpoint, project_path)
            self.signals.progress.emit(total_stages, total_stages, "Completed")

            warn_note = (
                f"\nPeringatan QC ({len(qc_report.warnings)}): " + "; ".join(qc_report.warnings)
                if qc_report.warnings
                else "\nSemua pemeriksaan QC lolos tanpa peringatan."
            )
            self.signals.finished.emit(
                True,
                f"Produksi Video Selesai! Paket lengkap siap di:\n{output_path}{warn_note}",
                str(output_path),
            )

        except InterruptedError as cancel_err:
            self.signals.finished.emit(False, str(cancel_err), str(output_path))
        except QuotaExhaustedError as q_err:
            self.signals.paused.emit(str(q_err))
        except Exception as exc:
            self.signals.error.emit(str(exc))
