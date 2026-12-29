"""Main desktop window for Fun Science & Explainers AI Studio."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThreadPool, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QFont, QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog, QInputDialog,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ai.gemini_client import GeminiClient, UsageStats
from config.model_config import get_allowed_models
from config.settings import AppSettings, save_env_settings
from core.logger import setup_logger
from core.project_manager import PRODUCTION_STAGES, ProjectManager
from integrations.handoff_loader import load_studio_handoff
from gui.workers import ConnectionTestWorker, FullProductionWorker
from thumbnail.thumbnail_generator import ThumbnailGenerator


class MainWindow(QMainWindow):
    """Primary desktop GUI keeping technical complexity hidden behind a clean workflow."""

    log_signal = Signal(str)
    connection_test_signal = Signal(bool, str)

    def __init__(self, settings: AppSettings) -> None:
        super().__init__()
        self.settings = settings
        self.thread_pool = QThreadPool.globalInstance()
        self.active_worker: Optional[FullProductionWorker] = None
        self.is_paused = False
        self.thumb_seed: int = 0
        self.latest_output_dir: Path = self.settings.output_dir

        self.setWindowTitle("Fun Science & Explainers AI Studio")
        self.resize(1180, 780)

        self.log_signal.connect(self._append_log_line)
        self.connection_test_signal.connect(self._on_connection_test_result)
        self.logger = setup_logger(
            logs_dir=self.settings.logs_dir,
            gui_callback=self.log_signal.emit,
        )

        self.project_manager = ProjectManager(
            projects_dir=self.settings.projects_dir,
            output_dir=self.settings.output_dir,
        )
        self.gemini_client = GeminiClient(
            api_key=self.settings.gemini_api_key,
            default_model=self.settings.gemini_model,
            free_only_mode=self.settings.free_only_mode,
            thinking_level=self.settings.thinking_level,
            logger=self.logger,
            usage_callback=self._on_usage_updated,
        )

        self._build_ui()
        self._refresh_settings_ui()
        self.logger.info(
            "Application initialized. Free-Only Cost Guardrail: %s",
            self.settings.free_only_mode,
        )

    @Slot()
    def _on_topic_text_changed(self, text: str) -> None:
        if self.active_handoff_path is not None:
            try:
                brief = load_studio_handoff(self.active_handoff_path)
                if text.strip() != brief.selected_title.strip():
                    self.active_handoff_path = None
            except Exception:
                self.active_handoff_path = None
        self._refresh_flow_bridge_table()

    @Slot()
    def _on_import_handoff_clicked(self) -> None:
        default_dir = str(Path(r"D:\Kaisar\Project\fizzletheory-intelligence\reports\studio_handoff"))
        if not Path(default_dir).exists():
            default_dir = str(Path.home() / "Downloads")
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Pilih File Paket Produksi JSON (FizzleTheory Intelligence)",
            default_dir,
            "Intelligence Handoff JSON (*.json)",
        )
        if not file_path:
            return
        try:
            brief = load_studio_handoff(file_path)
            self.topic_input.blockSignals(True)
            self.topic_input.setText(brief.selected_title)
            self.topic_input.blockSignals(False)
            self.active_handoff_path = Path(file_path)
            self._refresh_flow_bridge_table()
            self.logger.info(
                "Loaded FizzleTheory Intelligence JSON: '%s' (Score: %s, Tags: %d) -> Stage 3 & Stage 10 SEO akan otomatis memakai paket riset ini!",
                brief.selected_title,
                brief.opportunity_score,
                len(brief.tags),
            )
            QMessageBox.information(
                self,
                "Intelligence Brief Dimuat",
                f"Judul: {brief.selected_title}\n"
                f"Skor Peluang: {brief.opportunity_score}/100 ({brief.confidence_level})\n"
                f"Tags SEO: {len(brief.tags)} tags siap pakai\n\n"
                "Klik 'Generate Video' untuk memulai produksi (Tahap Title & SEO akan otomatis memakai data JSON ini).",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Gagal Memuat Handoff JSON", str(exc))

    def _to_project_slug(self, text: str) -> str:
        if hasattr(self, "project_manager") and hasattr(self.project_manager, "slugify"):
            return self.project_manager.slugify(text)
        return re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")

    def _get_active_flow_dir(self) -> Path:
        """Resolve project-specific import directory: assets/flow_imports/<project_slug>/."""
        slug = ""
        # 1. Prioritas pertama: kotak input topik yang sedang diketik / aktif di tab Studio
        if hasattr(self, "topic_input") and self.topic_input.text().strip():
            slug = self._to_project_slug(self.topic_input.text())

        # 2. Prioritas kedua: ambil dari storyboard JSON yang sedang tampil di preview
        if not slug and hasattr(self, "storyboard_preview") and self.storyboard_preview.toPlainText().strip():
            try:
                sb_data = json.loads(self.storyboard_preview.toPlainText().strip())
                sb_title = sb_data.get("topic") or sb_data.get("selected_title") or ""
                if sb_title:
                    slug = self._to_project_slug(sb_title)
            except Exception:
                pass

        # 3. Prioritas ketiga: ambil dari folder output terakhir jika bukan folder root output
        if (
            not slug
            and self.latest_output_dir
            and self.latest_output_dir.resolve() != self.settings.output_dir.resolve()
        ):
            slug = self.latest_output_dir.name

        base = self.settings.assets_dir / "flow_imports"
        target = (base / slug) if slug else base
        target.mkdir(parents=True, exist_ok=True)
        return target

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(14, 14, 14, 14)
        root_layout.setSpacing(10)

        # Top Header Banner
        header_row = QHBoxLayout()
        title_label = QLabel("Fun Science & Explainers AI Studio")
        title_font = QFont()
        title_font.setPointSize(15)
        title_font.setBold(True)
        title_label.setFont(title_font)

        self.cost_badge = QLabel("FREE-TIER GUARD: ACTIVE ($0.00)")
        self.cost_badge.setStyleSheet(
            "background-color: #1b4332; color: #d8f3dc; padding: 5px 10px; "
            "border-radius: 4px; font-weight: bold;"
        )
        header_row.addWidget(title_label)
        header_row.addStretch()
        header_row.addWidget(self.cost_badge)
        root_layout.addLayout(header_row)

        # Main Tabs
        self.tabs = QTabWidget()
        root_layout.addWidget(self.tabs)

        self.studio_tab = QWidget()
        self.flow_tab = QWidget()
        self.settings_tab = QWidget()
        self.tabs.addTab(self.studio_tab, "Video Production Studio")
        self.tabs.addTab(self.flow_tab, "AI Plus / Flow Bridge")
        self.tabs.addTab(self.settings_tab, "API & Engine Settings")

        self._build_studio_tab()
        self._build_flow_bridge_tab()
        self._build_settings_tab()

    def _build_studio_tab(self) -> None:
        layout = QVBoxLayout(self.studio_tab)
        layout.setSpacing(10)

        # 1. Topic Input, Workflow Mode & Action Controls
        input_group = QGroupBox("1. Video Topic & Production Mode (US Long-Form Science Explainer)")
        input_vbox = QVBoxLayout(input_group)

        top_row = QHBoxLayout()
        self.topic_input = QLineEdit()
        self.topic_input.setPlaceholderText("e.g., Why Do We Get Brain Freeze?")
        self.topic_input.setMinimumHeight(36)
        self.topic_input.textChanged.connect(self._on_topic_text_changed)

        self.generate_btn = QPushButton("Generate Video")
        self.generate_btn.setMinimumHeight(36)
        self.generate_btn.setStyleSheet(
            "background-color: #2563eb; color: white; font-weight: bold; padding: 0 18px;"
        )
        self.generate_btn.clicked.connect(self._on_generate_clicked)

        self.pause_btn = QPushButton("Pause")
        self.pause_btn.setMinimumHeight(36)
        self.pause_btn.setEnabled(False)
        self.pause_btn.clicked.connect(self._on_pause_resume_clicked)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setMinimumHeight(36)
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._on_cancel_clicked)

        self.import_handoff_btn = QPushButton("Import Intelligence JSON")
        self.import_handoff_btn.setMinimumHeight(36)
        self.import_handoff_btn.setStyleSheet(
            "background-color: #0f766e; color: white; font-weight: bold; padding: 0 12px;"
        )
        self.import_handoff_btn.clicked.connect(self._on_import_handoff_clicked)

        top_row.addWidget(self.topic_input, stretch=4)
        top_row.addWidget(self.import_handoff_btn)
        top_row.addWidget(self.generate_btn)
        top_row.addWidget(self.pause_btn)
        top_row.addWidget(self.cancel_btn)
        input_vbox.addLayout(top_row)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Alur Eksekusi:"))
        self.workflow_mode_combo = QComboBox()
        self.workflow_mode_combo.setMinimumHeight(30)
        self.workflow_mode_combo.addItem(
            "âš¡ Auto-Render Lengkap (Langsung Jadi â€” Default Chibi / Aset Flow yang Ada)",
            "auto_full",
        )
        self.workflow_mode_combo.addItem(
            "â¸ï¸ Auto-Pause Setelah Storyboard & Audio (Siapkan Video/Gambar Google Flow Dulu)",
            "pause_for_flow",
        )
        mode_row.addWidget(self.workflow_mode_combo, stretch=1)
        input_vbox.addLayout(mode_row)

        layout.addWidget(input_group)

        # 2. Progress & Usage Telemetry
        status_group = QGroupBox("2. Production Progress & Zero-Cost API Telemetry")
        status_layout = QVBoxLayout(status_group)

        stage_row = QHBoxLayout()
        self.stage_label = QLabel("Current Stage: Idle (Ready)")
        self.stage_label.setStyleSheet("font-weight: bold;")
        self.usage_label = QLabel(
            "API Requests: 0 | Tokens: 0 (In: 0 / Out: 0) | Est. Cost: $0.00"
        )
        stage_row.addWidget(self.stage_label)
        stage_row.addStretch()
        stage_row.addWidget(self.usage_label)
        status_layout.addLayout(stage_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, len(PRODUCTION_STAGES))
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("%v / %m stages completed")
        status_layout.addWidget(self.progress_bar)
        layout.addWidget(status_group)

        # 3. Splitter: Live Logs (Left) & Production Previews (Right)
        splitter = QSplitter(Qt.Orientation.Horizontal)

        log_group = QGroupBox("3. Live Application Logs")
        log_layout = QVBoxLayout(log_group)
        self.log_console = QPlainTextEdit()
        self.log_console.setReadOnly(True)
        self.log_console.setMaximumBlockCount(2000)
        log_layout.addWidget(self.log_console)
        splitter.addWidget(log_group)

        preview_group = QGroupBox("4. Production Package Preview")
        preview_layout = QVBoxLayout(preview_group)
        self.preview_tabs = QTabWidget()

        title_tab_widget = QWidget()
        title_tab_layout = QVBoxLayout(title_tab_widget)
        title_selector_row = QHBoxLayout()
        title_selector_row.addWidget(QLabel("Active Video Title:"))
        self.active_title_combo = QComboBox()
        self.active_title_combo.currentTextChanged.connect(self._on_selected_title_changed)
        title_selector_row.addWidget(self.active_title_combo, stretch=1)
        title_tab_layout.addLayout(title_selector_row)

        self.title_preview = QPlainTextEdit()
        self.title_preview.setReadOnly(True)
        self.title_preview.setPlaceholderText(
            "Generated title candidates and SEO metadata will appear here..."
        )
        title_tab_layout.addWidget(self.title_preview)

        self.script_preview = QPlainTextEdit()
        self.script_preview.setReadOnly(True)
        self.script_preview.setPlaceholderText("Topic scope and narration script will appear here...")

        self.storyboard_preview = QPlainTextEdit()
        self.storyboard_preview.setReadOnly(True)
        self.storyboard_preview.setPlaceholderText("Structured scene storyboard JSON will appear here...")

        thumb_tab_widget = QWidget()
        thumb_tab_layout = QVBoxLayout(thumb_tab_widget)
        thumb_toolbar = QHBoxLayout()
        self.regen_thumb_btn = QPushButton("Regenerate Thumbnail Style")
        self.regen_thumb_btn.clicked.connect(self._on_regenerate_thumbnail)
        thumb_toolbar.addStretch()
        thumb_toolbar.addWidget(self.regen_thumb_btn)
        thumb_tab_layout.addLayout(thumb_toolbar)

        self.thumbnail_preview = QLabel(
            "Thumbnail preview (1280x720) akan muncul setelah render selesai."
        )
        self.thumbnail_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumbnail_preview.setMinimumHeight(260)
        thumb_tab_layout.addWidget(self.thumbnail_preview, stretch=1)

        self.preview_tabs.addTab(title_tab_widget, "Titles & SEO")
        self.preview_tabs.addTab(self.script_preview, "Script & Scope")
        self.preview_tabs.addTab(self.storyboard_preview, "Storyboard")
        self.preview_tabs.addTab(thumb_tab_widget, "Thumbnail")
        preview_layout.addWidget(self.preview_tabs)
        splitter.addWidget(preview_group)

        splitter.setSizes([520, 620])
        layout.addWidget(splitter, stretch=1)

        # 4. Bottom Export & Output Bar
        footer_row = QHBoxLayout()
        self.output_path_label = QLabel(f"Output Folder: {self.latest_output_dir}")
        self.open_folder_btn = QPushButton("Open Output Folder")
        self.open_folder_btn.clicked.connect(self._on_open_output_folder)

        self.export_btn = QPushButton("Export YouTube Package")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self._on_open_output_folder)

        footer_row.addWidget(self.output_path_label)
        footer_row.addStretch()
        footer_row.addWidget(self.open_folder_btn)
        footer_row.addWidget(self.export_btn)
        layout.addLayout(footer_row)

    def _build_flow_bridge_tab(self) -> None:
        """Tab 1-Click Copy Prompt, Standar Naming Space, Auto-Rename & Folder per Proyek."""
        layout = QVBoxLayout(self.flow_tab)
        layout.setSpacing(10)

        top_bar = QHBoxLayout()
        self.flow_folder_label = QLabel("Folder Proyek Aktif: assets/flow_imports/")
        self.flow_folder_label.setStyleSheet("font-weight: bold; color: #38bdf8;")

        open_flow_btn = QPushButton("Buka Google Flow (Browser)")
        open_flow_btn.setStyleSheet(
            "background-color: #0284c7; color: white; font-weight: bold; padding: 6px 12px;"
        )
        open_flow_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://labs.google/fx/tools/flow"))
        )

        open_imports_btn = QPushButton("Buka Folder Proyek Ini")
        open_imports_btn.clicked.connect(self._on_open_flow_imports_folder)

        auto_rename_btn = QPushButton("Auto-Rapikan Nama File Unduhan")
        auto_rename_btn.setToolTip(
            "Otomatis mengganti nama file .mp4/.png yang baru didownload di folder proyek "
            "agar sesuai urutan scene kosong (01_scene_01, 02_scene_02, dst.)"
        )
        auto_rename_btn.setStyleSheet(
            "background-color: #059669; color: white; font-weight: bold; padding: 6px 12px;"
        )
        auto_rename_btn.clicked.connect(self._on_auto_rename_flow_downloads)

        top_bar.addWidget(self.flow_folder_label, stretch=1)
        top_bar.addWidget(open_flow_btn)
        top_bar.addWidget(open_imports_btn)
        top_bar.addWidget(auto_rename_btn)
        layout.addLayout(top_bar)

        self.flow_table = QTableWidget(0, 6)
        self.flow_table.setHorizontalHeaderLabels(
            [
                "Alur / Naming Space",
                "Bab / Konteks Adegan",
                "Status Aset",
                "Copy Nama File",
                "Video Prompt (Flow)",
                "Image Prompt (Gemini)",
            ]
        )
        self.flow_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.flow_table.setColumnWidth(0, 155)
        self.flow_table.setColumnWidth(2, 175)
        self.flow_table.setColumnWidth(3, 155)
        self.flow_table.setColumnWidth(4, 165)
        self.flow_table.setColumnWidth(5, 165)
        layout.addWidget(self.flow_table)

        self._flow_watch_timer = QTimer(self)
        self._flow_watch_timer.timeout.connect(self._refresh_flow_bridge_table)
        self._flow_watch_timer.start(2000)

    def _on_open_flow_imports_folder(self) -> None:
        target = self._get_active_flow_dir()
        if sys.platform.startswith("win"):
            os.startfile(str(target))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.run(["open", str(target)], check=False)
        else:
            subprocess.run(["xdg-open", str(target)], check=False)

    def _on_auto_rename_flow_downloads(self) -> None:
        """Rename raw downloaded Flow/Gemini files in project folder to match missing scene naming spaces."""
        flow_dir = self._get_active_flow_dir()
        raw_sb = self.storyboard_preview.toPlainText().strip()
        if not raw_sb:
            QMessageBox.information(
                self, "Storyboard Kosong", "Jalankan produksi hingga Storyboard selesai dulu."
            )
            return

        try:
            sb_data = json.loads(raw_sb)
        except Exception:
            return

        scenes = [
            sc
            for sc in sb_data.get("scenes", [])
            if sc.get("infographic_template") != "channel_opening_bumper"
        ]

        missing_slots: list[str] = []
        valid_exts = {".mp4", ".webm", ".mov", ".png", ".jpg", ".jpeg", ".webp"}
        for idx, sc in enumerate(scenes):
            sid = sc.get("scene_id", f"scene_{idx + 1:02d}")
            snum = int(sc.get("scene_number", idx + 1))
            naming_id = f"{snum:02d}_{sid}"
            already_has = any(
                list(flow_dir.glob(f"{pat}{ext}"))
                for pat in (naming_id, sid, f"{snum:02d}_*")
                for ext in valid_exts
            )
            if not already_has:
                missing_slots.append(naming_id)

        raw_files = sorted(
            [
                f
                for f in flow_dir.iterdir()
                if f.is_file()
                and f.suffix.lower() in valid_exts
                and not re.match(r"^(\d{2}_)?scene_\d+", f.stem.lower())
            ],
            key=lambda p: p.stat().st_mtime,
        )

        if not raw_files:
            QMessageBox.information(
                self,
                "Tidak Ada File Mentah",
                f"Semua file di {flow_dir.name} sudah sesuai format naming space atau belum ada file baru.",
            )
            return

        renamed_count = 0
        for raw_file, target_id in zip(raw_files, missing_slots):
            new_path = flow_dir / f"{target_id}{raw_file.suffix.lower()}"
            raw_file.rename(new_path)
            self.logger.info("Auto-Rename: '%s' -> '%s'", raw_file.name, new_path.name)
            renamed_count += 1

        self._refresh_flow_bridge_table()
        QMessageBox.information(
            self,
            "Auto-Rename Selesai",
            f"Berhasil merapikan {renamed_count} file sesuai urutan scene di folder '{flow_dir.name}'.",
        )

    def _refresh_flow_bridge_table(self) -> None:
        flow_dir = self._get_active_flow_dir()
        self.flow_folder_label.setText(f"Folder Proyek Aktif: {flow_dir}")

        raw_sb = self.storyboard_preview.toPlainText().strip()
        if not raw_sb:
            return
        try:
            sb_data = json.loads(raw_sb)
        except Exception:
            return

        scenes = [
            sc
            for sc in sb_data.get("scenes", [])
            if sc.get("infographic_template") != "channel_opening_bumper"
        ]

        if self.flow_table.rowCount() != len(scenes):
            self.flow_table.setRowCount(len(scenes))

        for row, sc in enumerate(scenes):
            sid = sc.get("scene_id", f"scene_{row + 1:02d}")
            snum = int(sc.get("scene_number", row + 1))
            naming_id = f"{snum:02d}_{sid}"
            title = sc.get("chapter_title", "")
            vis_desc = sc.get("visual_description", "")
            narr = sc.get("narration_segment", "")[:220]

            has_vid = any(
                list(flow_dir.glob(f"{pat}{ext}"))
                for pat in (naming_id, sid, f"{snum:02d}_*")
                for ext in (".mp4", ".webm", ".mov")
            )
            has_img = any(
                list(flow_dir.glob(f"{pat}{ext}"))
                for pat in (naming_id, sid, f"{snum:02d}_*")
                for ext in (".png", ".jpg", ".jpeg")
            )
            if has_vid:
                status = "ðŸŽ¬ Video MP4 Siap"
            elif has_img:
                status = "ðŸ–¼ï¸ Gambar PNG Siap"
            else:
                status = "â¬œ Belum Ada (Auto)"

            self.flow_table.setItem(row, 0, QTableWidgetItem(naming_id))
            self.flow_table.setItem(row, 1, QTableWidgetItem(f"{title} â€” {vis_desc[:75]}"))
            self.flow_table.setItem(row, 2, QTableWidgetItem(status))

            if self.flow_table.cellWidget(row, 3) is None:
                btn_name = QPushButton(f"Copy '{naming_id}'")
                btn_name.clicked.connect(
                    lambda _=False, n=naming_id: (
                        QGuiApplication.clipboard().setText(n),
                        self.logger.info("Nama file '%s' disalin ke clipboard!", n),
                    )
                )
                self.flow_table.setCellWidget(row, 3, btn_name)

            if self.flow_table.cellWidget(row, 4) is None:
                vid_prompt = (
                    f"[Target Asset Filename: {naming_id}.mp4] "
                    f"2D flat vector edutainment animation in the style of Kok Bisa and Kurzgesagt, "
                    f"smooth expressive character and object motion, vibrant colors, clean geometric shapes, "
                    f"16:9 widescreen, NO text, NO subtitles, NO watermarks. "
                    f"Animated scene: {vis_desc}. Context: {narr}"
                )
                btn_vid = QPushButton("Copy Video Prompt")
                btn_vid.clicked.connect(
                    lambda _=False, p=vid_prompt, n=naming_id: (
                        QGuiApplication.clipboard().setText(p),
                        self.logger.info("Video prompt untuk %s disalin ke clipboard!", n),
                    )
                )
                self.flow_table.setCellWidget(row, 4, btn_vid)

            if self.flow_table.cellWidget(row, 5) is None:
                img_prompt = (
                    f"[Target Asset Filename: {naming_id}.png] "
                    f"Modern 2D flat vector edutainment illustration in the style of Kok Bisa and Kurzgesagt, "
                    f"clean geometric shapes, vibrant rich colors, 16:9 widescreen, NO text, NO watermarks. "
                    f"Scene: {vis_desc}. Context: {narr}"
                )
                btn_img = QPushButton("Copy Image Prompt")
                btn_img.clicked.connect(
                    lambda _=False, p=img_prompt, n=naming_id: (
                        QGuiApplication.clipboard().setText(p),
                        self.logger.info("Image prompt untuk %s disalin ke clipboard!", n),
                    )
                )
                self.flow_table.setCellWidget(row, 5, btn_img)

    def _build_settings_tab(self) -> None:
        layout = QVBoxLayout(self.settings_tab)

        api_group = QGroupBox("Gemini API Configuration (Stored Locally in .env)")
        form = QFormLayout(api_group)

        self.thinking_combo = QComboBox()
        self.thinking_combo.addItem("LOW (Hemat Token & Cepat - Direkomendasikan)", "LOW")
        self.thinking_combo.addItem("MEDIUM (Seimbang untuk Riset & Naskah)", "MEDIUM")
        self.thinking_combo.addItem("HIGH (Penalaran Mendalam - Boros Token)", "HIGH")

        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_input.setPlaceholderText("Paste your Google AI Studio Gemini API Key...")

        self.show_key_cb = QCheckBox("Show API Key")
        self.show_key_cb.toggled.connect(
            lambda checked: self.api_key_input.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )

        self.model_combo = QComboBox()

        self.anim_engine_combo = QComboBox()
        self.anim_engine_combo.addItem(
            "Procedural Chibi Studio (Default)",
            "procedural_chibi",
        )
        self.anim_engine_combo.addItem(
            "Modern Explainer Studio (2D Flat Vector & Stylized 3D)",
            "modern_explainer_studio",
        )


        self.free_mode_cb = QCheckBox(
            "Enforce Strict Free-Tier Only Mode (Blocks paid-only models & paid tools)"
        )
        self.free_mode_cb.toggled.connect(self._populate_model_dropdown)

        btn_row = QHBoxLayout()
        self.save_settings_btn = QPushButton("Save Settings to .env")
        self.save_settings_btn.clicked.connect(self._on_save_settings)

        self.test_conn_btn = QPushButton("Validate Gemini API Connection")
        self.test_conn_btn.clicked.connect(self._on_test_connection)
        btn_row.addWidget(self.save_settings_btn)
        btn_row.addWidget(self.test_conn_btn)
        btn_row.addStretch()

        form.addRow("AI Thinking Level (Token Saver):", self.thinking_combo)
        form.addRow("Gemini API Key:", self.api_key_input)
        form.addRow("", self.show_key_cb)
        form.addRow("Selected Gemini Model:", self.model_combo)
        self.anim_engine_combo.addItem(
            "Flat Vector Motion Engine (SVG Rig, Local)",
            "flat_vector",
        )
        form.addRow("Animation Engine Mode:", self.anim_engine_combo)
        form.addRow("Cost Protection:", self.free_mode_cb)
        form.addRow("", btn_row)

        prop_btn_row = QHBoxLayout()
        self.gen_builtin_props_btn = QPushButton("Generate All Built-In Props (Local, $0)")
        self.gen_builtin_props_btn.clicked.connect(self._on_generate_builtin_props)
        self.gen_ai_prop_btn = QPushButton("Generate Custom Object with AI (Cache)")
        self.gen_ai_prop_btn.clicked.connect(self._on_generate_ai_prop)
        prop_btn_row.addWidget(self.gen_builtin_props_btn)
        prop_btn_row.addWidget(self.gen_ai_prop_btn)
        prop_btn_row.addStretch()
        form.addRow("Asset Prop Library:", prop_btn_row)
        self.auto_gen_props_cb = QCheckBox(
            "Auto-Generate Missing Props from Script (AI, skips cached assets)"
        )
        self.auto_gen_props_cb.setChecked(False)
        form.addRow("", self.auto_gen_props_cb)
        layout.addWidget(api_group)

        info_box = QGroupBox("Zero-Cost & Google AI Plus Notes")
        info_layout = QVBoxLayout(info_box)
        notes = QLabel(
            "â€¢ Gemini API keys come from Google AI Studio (aistudio.google.com) and use its Free Tier.\n"
            "â€¢ A consumer Google AI Plus subscription does not automatically grant Gemini Developer API billing credits.\n"
            "â€¢ All visual animation, local TTS narration, subtitle timing, and FFmpeg MP4 rendering run 100% locally at $0 cost.\n"
            "â€¢ Use the 'AI Plus / Flow Bridge' tab to copy prompts with 1 click and drop Flow MP4/PNG files into assets/flow_imports/<project>/."
        )
        notes.setWordWrap(True)
        info_layout.addWidget(notes)
        layout.addWidget(info_box)
        layout.addStretch()

    def _populate_model_dropdown(self, free_only: bool) -> None:
        current = self.settings.gemini_model
        self.model_combo.clear()
        for spec in get_allowed_models(free_only_mode=free_only):
            self.model_combo.addItem(spec.display_name, spec.model_id)
        if current and self.model_combo.findData(current) < 0:
            self.model_combo.addItem(f"{current} (Custom from .env)", current)
        idx = self.model_combo.findData(current)
        if idx >= 0:
            self.model_combo.setCurrentIndex(idx)

    def _refresh_settings_ui(self) -> None:
        self.api_key_input.setText(self.settings.gemini_api_key)
        self.free_mode_cb.setChecked(self.settings.free_only_mode)
        self._populate_model_dropdown(self.settings.free_only_mode)
        self._update_cost_badge()
        t_idx = self.thinking_combo.findData(self.settings.thinking_level)
        if t_idx >= 0:
            self.thinking_combo.setCurrentIndex(t_idx)
        a_idx = self.anim_engine_combo.findData(self.settings.animation_engine_mode)
        if a_idx >= 0:
            self.anim_engine_combo.setCurrentIndex(a_idx)

    def _update_cost_badge(self) -> None:
        if self.settings.free_only_mode:
            self.cost_badge.setText("FREE-TIER GUARD: ACTIVE ($0.00)")
            self.cost_badge.setStyleSheet(
                "background-color: #1b4332; color: #d8f3dc; padding: 5px 10px; "
                "border-radius: 4px; font-weight: bold;"
            )
        else:
            self.cost_badge.setText("FREE-TIER GUARD: RELAXED (USER OVERRIDE)")
            self.cost_badge.setStyleSheet(
                "background-color: #7f1d1d; color: #fee2e2; padding: 5px 10px; "
                "border-radius: 4px; font-weight: bold;"
            )

    @Slot(str)
    def _append_log_line(self, line: str) -> None:
        self.log_console.appendPlainText(line)

    def _on_usage_updated(self, stats: UsageStats) -> None:
        self.usage_label.setText(
            f"API Requests: {stats.total_requests} | "
            f"Tokens: {stats.total_tokens} (In: {stats.prompt_tokens} / Out: {stats.candidate_tokens}) | "
            f"Est. Cost: ${stats.estimated_cost_usd:.2f}"
        )

    @Slot()
    def _on_save_settings(self) -> None:
        api_key = self.api_key_input.text().strip()
        model_id = self.model_combo.currentData() or "gemini-4-hydrogen"
        free_only = self.free_mode_cb.isChecked()
        thinking_level = self.thinking_combo.currentData() or "LOW"
        anim_mode = self.anim_engine_combo.currentData() or "procedural_chibi"

        if not free_only:
            reply = QMessageBox.warning(
                self,
                "Confirm Disabling Free-Only Guard",
                "Disabling Free-Tier Only Mode allows models or features that may incur charges "
                "if your Google Cloud project has billing enabled.\n\nAre you sure?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                self.free_mode_cb.setChecked(True)
                return

        self.settings = save_env_settings(
            api_key=api_key,
            model=model_id,
            free_only_mode=free_only,
            thinking_level=thinking_level,
            animation_engine_mode=anim_mode,
        )
        self.gemini_client.update_credentials(
            api_key=self.settings.gemini_api_key,
            default_model=self.settings.gemini_model,
            free_only_mode=self.settings.free_only_mode,
            thinking_level=self.settings.thinking_level,
        )
        self._update_cost_badge()
        self.logger.info(
            "Saved settings to .env (Model: %s, Engine: %s, Free-Only: %s, Thinking: %s)",
            model_id,
            anim_mode,
            free_only,
            thinking_level,
        )
        QMessageBox.information(self, "Settings Saved", "Configuration saved locally to .env.")

    @Slot()
    def _on_test_connection(self) -> None:
        api_key = self.api_key_input.text().strip()
        model_id = self.model_combo.currentData() or "gemini-4-hydrogen"
        free_only = self.free_mode_cb.isChecked()
        thinking_level = self.thinking_combo.currentData() or "LOW"

        if not api_key:
            QMessageBox.warning(self, "Missing API Key", "Please enter your Gemini API key first.")
            return

        self.test_conn_btn.setEnabled(False)
        self.test_conn_btn.setText("Testing...")
        self.gemini_client.update_credentials(api_key, model_id, free_only, thinking_level)

        worker = ConnectionTestWorker(
            client=self.gemini_client,
            model=model_id,
            callback=self.connection_test_signal.emit,
        )
        self.thread_pool.start(worker)

    @Slot(bool, str)
    def _on_connection_test_result(self, success: bool, message: str) -> None:
        self.test_conn_btn.setEnabled(True)
        self.test_conn_btn.setText("Validate Gemini API Connection")
        if success:
            self.logger.info("Gemini API test succeeded: %s", message)
            QMessageBox.information(self, "Connection Verified", message)
        else:
            self.logger.error("Gemini API test failed: %s", message)
            QMessageBox.critical(self, "Connection Failed", message)

    @Slot()
    def _on_generate_clicked(self) -> None:
        topic = self.topic_input.text().strip()
        if not self._confirm_existing_project_assets(topic):
            return
        if not topic:
            QMessageBox.warning(self, "Topic Required", "Please enter a science explainer topic first.")
            return

        if not self.settings.gemini_api_key:
            QMessageBox.warning(
                self,
                "API Key Required",
                "Configure your Gemini API key in the 'API & Engine Settings' tab first.",
            )
            self.tabs.setCurrentWidget(self.settings_tab)
            return

        pause_before_render = self.workflow_mode_combo.currentData() == "pause_for_flow"
        self.latest_output_dir = self.settings.output_dir / self._get_active_flow_dir().name
        self._refresh_flow_bridge_table()

        self.generate_btn.setEnabled(False)
        self.export_btn.setEnabled(False)
        self.pause_btn.setEnabled(True)
        self.cancel_btn.setEnabled(True)
        self.is_paused = False
        self.pause_btn.setText("Pause")

        worker = FullProductionWorker(
            topic=topic,
            settings=self.settings,
            client=self.gemini_client,
            project_manager=self.project_manager,
            pause_before_render=pause_before_render,
            handoff_path=self.active_handoff_path,
        )
        worker.signals.progress.connect(self._on_worker_progress)
        worker.signals.stage_preview.connect(self._on_worker_preview)
        worker.signals.titles_ready.connect(self._on_titles_ready)
        worker.signals.finished.connect(self._on_worker_finished)
        worker.signals.error.connect(self._on_worker_error)
        worker.signals.paused.connect(self._on_worker_paused)

        self.active_worker = worker
        self.logger.info(
            "Starting 12-stage production pipeline for topic: '%s' (Mode: %s)",
            topic,
            "Auto-Pause Before Render" if pause_before_render else "Auto-Render Full",
        )
        self.thread_pool.start(worker)

    @Slot(list, int)
    def _on_titles_ready(self, titles: list, selected_idx: int) -> None:
        self.active_title_combo.blockSignals(True)
        self.active_title_combo.clear()
        for t in titles:
            self.active_title_combo.addItem(t)
        if 0 <= selected_idx < len(titles):
            self.active_title_combo.setCurrentIndex(selected_idx)
        self.active_title_combo.blockSignals(False)

    @Slot(str)
    def _on_selected_title_changed(self, new_title: str) -> None:
        if not new_title.strip():
            return
        titles_file = self.latest_output_dir / "titles.json"
        if titles_file.exists():
            try:
                data = json.loads(titles_file.read_text(encoding="utf-8"))
                data["selected_title"] = new_title.strip()
                titles_file.write_text(
                    json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
                )
                self.logger.info("Updated selected video title to: %s", new_title.strip())
            except Exception as exc:
                self.logger.warning("Could not update titles.json: %s", exc)

    @Slot()
    def _on_pause_resume_clicked(self) -> None:
        if not self.active_worker:
            return
        if not self.is_paused:
            self.active_worker.request_pause()
            self.is_paused = True
            self.pause_btn.setText("Resume")
            self.stage_label.setText("Current Stage: Paused by User")
            self.logger.warning("Production paused by user.")
        else:
            self.active_worker.request_resume()
            self.is_paused = False
            self.pause_btn.setText("Pause")
            self.stage_label.setText("Current Stage: Resuming Visual Render...")
            self.logger.info("Production resumed by user.")

    @Slot()
    def _on_cancel_clicked(self) -> None:
        if self.active_worker:
            self.active_worker.request_cancel()
            self.logger.warning("Cancellation requested by user...")

    @Slot(int, int, str)
    def _on_worker_progress(self, completed: int, total: int, stage_name: str) -> None:
        self.progress_bar.setMaximum(total)
        self.progress_bar.setValue(completed)
        self.stage_label.setText(f"Current Stage: {stage_name}")

    def _display_thumbnail(self, image_path: Path) -> None:
        if image_path.exists():
            pix = QPixmap(str(image_path))
            if not pix.isNull():
                scaled = pix.scaled(
                    640,
                    360,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self.thumbnail_preview.setPixmap(scaled)

    @Slot()
    def _on_regenerate_thumbnail(self) -> None:
        title = self.active_title_combo.currentText().strip() or self.topic_input.text().strip()
        if not title:
            QMessageBox.information(
                self, "Judul Belum Ada", "Buat atau pilih judul video terlebih dahulu."
            )
            return
        self.thumb_seed += 1
        out_png = self.latest_output_dir / "thumbnail.png"
        ThumbnailGenerator(characters_dir=self.settings.assets_dir / "characters").generate(
            selected_title=title,
            output_png=out_png,
            accent_seed=self.thumb_seed,
        )
        self._display_thumbnail(out_png)
        self.logger.info("Thumbnail diperbarui dengan variasi warna #%d", self.thumb_seed)

    @Slot(str, str)
    def _on_worker_preview(self, key: str, content: str) -> None:
        if key == "title_preview":
            self.title_preview.setPlainText(content)
        elif key == "script_preview":
            self.script_preview.setPlainText(content)
            self.preview_tabs.setCurrentWidget(self.script_preview)
        elif key == "storyboard_preview":
            self.storyboard_preview.setPlainText(content)
            self._refresh_flow_bridge_table()
        elif key == "thumbnail_preview":
            self._display_thumbnail(Path(content))

    @Slot(bool, str, str)
    def _on_worker_finished(self, success: bool, message: str, output_dir: str) -> None:
        self.generate_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        self.is_paused = False
        self.pause_btn.setText("Pause")
        self.active_worker = None
        self.latest_output_dir = Path(output_dir)
        self.output_path_label.setText(f"Output Folder: {self.latest_output_dir}")

        if success:
            self.export_btn.setEnabled(True)
            self.stage_label.setText("Current Stage: Production Complete (Ready to Upload)")
            self.logger.info(message)
            QMessageBox.information(self, "Production Complete", message)
        else:
            self.stage_label.setText("Current Stage: Stopped")
            self.logger.warning(message)

    @Slot(str)
    def _on_worker_error(self, err_msg: str) -> None:
        self.generate_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        self.is_paused = False
        self.pause_btn.setText("Pause")
        self.active_worker = None
        self.stage_label.setText("Current Stage: Error")
        self.logger.error("Pipeline error: %s", err_msg)
        QMessageBox.critical(self, "Production Error", err_msg)

    @Slot(str)
    def _on_worker_paused(self, msg: str) -> None:
        if "Auto-Pause" in msg and self.active_worker is not None:
            self.is_paused = True
            self.pause_btn.setEnabled(True)
            self.pause_btn.setText("Resume")
            self.stage_label.setText("Current Stage: Paused (Siapkan Aset Flow, lalu klik Resume)")
            self.logger.info(msg)
            self.tabs.setCurrentWidget(self.flow_tab)
            QMessageBox.information(self, "Siap Mengisi Aset Google Flow", msg)
        else:
            self.generate_btn.setEnabled(True)
            self.pause_btn.setEnabled(False)
            self.cancel_btn.setEnabled(False)
            self.active_worker = None
            self.stage_label.setText("Current Stage: Paused (Free-Tier Quota Reached)")
            self.logger.warning(msg)
            QMessageBox.warning(self, "Free-Tier Quota Reached", msg)

    @Slot()
    def _on_open_output_folder(self) -> None:
        target = self.latest_output_dir
        target.mkdir(parents=True, exist_ok=True)
        if sys.platform.startswith("win"):
            os.startfile(str(target))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.run(["open", str(target)], check=False)
        else:
            subprocess.run(["xdg-open", str(target)], check=False)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        """Ensure paused or running worker threads unblock cleanly when window closes."""
        if self.active_worker is not None:
            self.active_worker.request_cancel()
            self.active_worker.request_resume()
        if hasattr(self, "_flow_watch_timer"):
            self._flow_watch_timer.stop()
        event.accept()

    def _on_generate_builtin_props(self) -> None:
        try:
            from visual.prop_library_generator import (
                generate_builtin_chibi_prop_pack,
                generate_builtin_prop_pack,
            )
            files = generate_builtin_prop_pack()
            chibi_files = generate_builtin_chibi_prop_pack()
            QMessageBox.information(
                self,
                "Prop Library Updated",
                f"Berhasil membuat {len(files)} aset objek lokal ($0) di assets/props/ "
                f"dan {len(chibi_files)} aset bergaya chibi di assets/props/chibi/.",
            )
            self.logger.info(
                f"[Props] Generated {len(files)} built-in props in assets/props/ "
                f"and {len(chibi_files)} chibi props in assets/props/chibi/"
            )
        except Exception as exc:
            QMessageBox.critical(self, "Prop Library Error", str(exc))

    def _on_generate_ai_prop(self) -> None:
        obj_name, ok = QInputDialog.getText(
            self,
            "Generate Custom Object with AI",
            "Nama objek (contoh: suspension bridge, submarine, black hole):",
        )
        if not ok or not obj_name.strip():
            return
        from PySide6.QtCore import QThread, Signal
        target_name = obj_name.strip()
        anim_mode = self.anim_engine_combo.currentData() or "procedural_chibi"
        is_chibi = anim_mode in ("procedural_chibi", "classic")
        self.gen_ai_prop_btn.setEnabled(False)
        self.gen_ai_prop_btn.setText("Generating... (Check Log)")

        class _AiPropWorker(QThread):
            done = Signal(str)
            fail = Signal(str)

            def __init__(self, settings, client_ref, name, use_chibi):
                super().__init__()
                self._settings = settings
                self._client = client_ref
                self._name = name
                self._use_chibi = use_chibi

            def run(self):
                try:
                    from visual.prop_library_generator import (
                        CHIBI_PROPS_DIR,
                        PROPS_DIR,
                        generate_ai_prop,
                    )
                    c = self._client
                    if c is None:
                        from ai.gemini_client import GeminiClient
                        c = GeminiClient(self._settings)
                    out_p = generate_ai_prop(
                        self._name,
                        c,
                        props_dir=CHIBI_PROPS_DIR if self._use_chibi else PROPS_DIR,
                        style="chibi" if self._use_chibi else "flat",
                    )
                    self.done.emit(str(out_p))
                except Exception as e:
                    self.fail.emit(str(e))

        def _on_done(out_path: str):
            self.gen_ai_prop_btn.setEnabled(True)
            self.gen_ai_prop_btn.setText("Generate Custom Object with AI (Cache)")
            self.logger.info(f"[Props] AI generated prop cached: {out_path}")
            QMessageBox.information(
                self,
                "AI Prop Generated",
                f"Objek '{target_name}' berhasil dibuat & di-cache di:\n{out_path}",
            )

        def _on_fail(err: str):
            self.gen_ai_prop_btn.setEnabled(True)
            self.gen_ai_prop_btn.setText("Generate Custom Object with AI (Cache)")
            QMessageBox.critical(self, "AI Prop Error", err)

        self._ai_prop_worker = _AiPropWorker(self.settings, getattr(self, "gemini_client", None), target_name, is_chibi)
        self._ai_prop_worker.done.connect(_on_done)
        self._ai_prop_worker.fail.connect(_on_fail)
        self._ai_prop_worker.start()

    def _confirm_existing_project_assets(self, topic: str) -> bool:
        """Detect existing project artifacts (script/audio/scenes) and ask user what to reuse."""
        slug = re.sub(r"[^a-z0-9]+", "_", topic.strip().lower()).strip("_")
        if not slug:
            return True
        proj_dir = Path("projects") / slug
        if not proj_dir.exists():
            return True

        has_script = any((proj_dir / name).exists() for name in ("storyboard.json", "script.json", "script.txt"))
        has_audio = (proj_dir / "audio").exists() and any((proj_dir / "audio").iterdir())
        has_scenes = (proj_dir / "scenes").exists() and any((proj_dir / "scenes").iterdir())
        has_ckpt = (proj_dir / "checkpoint.json").exists()

        if not (has_script or has_audio or has_scenes or has_ckpt):
            return True

        found = []
        if has_script:
            found.append("Script / Storyboard")
        if has_audio:
            found.append("Audio (TTS)")
        if has_scenes or has_ckpt:
            found.append("Scene / Checkpoint Visual")

        msg = QMessageBox(self)
        msg.setWindowTitle("Bahan Proyek Sebelumnya Terdeteksi")
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setText(
            f"Ditemukan bahan sebelumnya untuk topik:\n'{topic}'\n\n"
            f"Bahan yang ada: {', '.join(found)}\n\n"
            "Pilih tindakan yang diinginkan:"
        )

        btn_reuse_all = msg.addButton("Pakai Semua (Resume)", QMessageBox.ButtonRole.AcceptRole)
        btn_rerender = msg.addButton("Pakai Script & Audio (Render Ulang Visual)", QMessageBox.ButtonRole.ActionRole)
        btn_fresh = msg.addButton("Mulai dari Nol (Hapus Semua)", QMessageBox.ButtonRole.DestructiveRole)
        btn_cancel = msg.addButton("Batal", QMessageBox.ButtonRole.RejectRole)
        msg.exec()

        clicked = msg.clickedButton()
        if clicked == btn_cancel:
            return False
        if clicked == btn_rerender:
            import shutil, json
            shutil.rmtree(proj_dir / "scenes", ignore_errors=True)
            out_dir = Path("output") / slug
            for sb in (out_dir.glob("*storyboard*") if out_dir.exists() else []):
                dst = proj_dir / sb.name
                if not dst.exists():
                    proj_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(sb, dst)
            ckpt = proj_dir / "checkpoint.json"
            if ckpt.exists():
                try:
                    data = json.loads(ckpt.read_text(encoding="utf-8"))
                    if isinstance(data.get("completed_stages"), list):
                        data["completed_stages"] = [
                            s for s in data["completed_stages"]
                            if not any(w in str(s).lower() for w in ("visual", "scene", "render", "mux", "stitch", "short"))
                        ]
                    if isinstance(data.get("artifacts"), dict):
                        for k in list(data["artifacts"].keys()):
                            if any(w in k.lower() for w in ("scene", "visual", "render", "video", "short")):
                                data["artifacts"].pop(k, None)
                    ckpt.write_text(json.dumps(data, indent=2), encoding="utf-8")
                except Exception:
                    pass
            self.logger.info(f"[GUI] Re-render visual dipilih: scenes & checkpoint lama dihapus untuk '{slug}'.")
        elif clicked == btn_fresh:
            import shutil
            shutil.rmtree(proj_dir, ignore_errors=True)
            self.logger.info(f"[GUI] Mulai dari nol dipilih: seluruh bahan '{slug}' dihapus.")
        else:
            self.logger.info(f"[GUI] Resume dipilih: menggunakan seluruh bahan lama untuk '{slug}'.")
        return True
