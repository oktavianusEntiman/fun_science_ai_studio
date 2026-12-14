"""Main desktop window for Fun Science & Explainers AI Studio."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThreadPool, Signal, Slot
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ai.gemini_client import GeminiClient, UsageStats
from config.model_config import get_allowed_models
from config.settings import AppSettings, save_env_settings
from core.logger import setup_logger
from core.project_manager import PRODUCTION_STAGES, ProjectManager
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

        # Initialize logger connected to GUI log panel
        self.log_signal.connect(self._append_log_line)
        self.connection_test_signal.connect(self._on_connection_test_result)
        self.logger = setup_logger(
            logs_dir=self.settings.logs_dir,
            gui_callback=self.log_signal.emit,
        )

        # Initialize core services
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

        # Main Tabs: Studio Workspace vs. Settings
        self.tabs = QTabWidget()
        root_layout.addWidget(self.tabs)

        self.studio_tab = QWidget()
        self.settings_tab = QWidget()
        self.tabs.addTab(self.studio_tab, "Video Production Studio")
        self.tabs.addTab(self.settings_tab, "API & Engine Settings")

        self._build_studio_tab()
        self._build_settings_tab()

    def _build_studio_tab(self) -> None:
        layout = QVBoxLayout(self.studio_tab)
        layout.setSpacing(10)

        # 1. Topic Input & Action Controls
        input_group = QGroupBox("1. Video Topic (US Long-Form Science Explainer)")
        input_layout = QHBoxLayout(input_group)

        self.topic_input = QLineEdit()
        self.topic_input.setPlaceholderText("e.g., Why Do We Get Brain Freeze?")
        self.topic_input.setMinimumHeight(36)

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

        input_layout.addWidget(self.topic_input, stretch=4)
        input_layout.addWidget(self.generate_btn)
        input_layout.addWidget(self.pause_btn)
        input_layout.addWidget(self.cancel_btn)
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

        # Tab 1: Titles & SEO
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

        # Tab 2: Script & Scope
        self.script_preview = QPlainTextEdit()
        self.script_preview.setReadOnly(True)
        self.script_preview.setPlaceholderText("Topic scope and narration script will appear here...")

        # Tab 3: Storyboard
        self.storyboard_preview = QPlainTextEdit()
        self.storyboard_preview.setReadOnly(True)
        self.storyboard_preview.setPlaceholderText("Structured scene storyboard JSON will appear here...")

        # Tab 4: Thumbnail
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
        form.addRow("Cost Protection:", self.free_mode_cb)
        form.addRow("", btn_row)
        layout.addWidget(api_group)

        info_box = QGroupBox("Zero-Cost & Google AI Plus Notes")
        info_layout = QVBoxLayout(info_box)
        notes = QLabel(
            "• Gemini API keys come from Google AI Studio (aistudio.google.com) and use its Free Tier.\n"
            "• A consumer Google AI Plus subscription does not automatically grant Gemini Developer API billing credits.\n"
            "• All visual animation, local TTS narration, subtitle timing, and FFmpeg MP4 rendering run 100% locally at $0 cost.\n"
            "• Optional custom assets created with your Google AI Plus / Flow credits can be placed in assets/flow_imports/."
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
        )
        self.gemini_client.update_credentials(
            api_key=self.settings.gemini_api_key,
            default_model=self.settings.gemini_model,
            free_only_mode=self.settings.free_only_mode,
            thinking_level=self.settings.thinking_level,
        )
        self._update_cost_badge()
        self.logger.info(
            "Saved settings to .env (Model: %s, Free-Only: %s, Thinking: %s)",
            model_id,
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
        )
        worker.signals.progress.connect(self._on_worker_progress)
        worker.signals.stage_preview.connect(self._on_worker_preview)
        worker.signals.titles_ready.connect(self._on_titles_ready)
        worker.signals.finished.connect(self._on_worker_finished)
        worker.signals.error.connect(self._on_worker_error)
        worker.signals.paused.connect(self._on_worker_quota_paused)

        self.active_worker = worker
        self.logger.info("Starting 12-stage production pipeline for topic: '%s'", topic)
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
        elif key == "thumbnail_preview":
            self._display_thumbnail(Path(content))

    @Slot(bool, str, str)
    def _on_worker_finished(self, success: bool, message: str, output_dir: str) -> None:
        self.generate_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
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
        self.active_worker = None
        self.stage_label.setText("Current Stage: Error")
        self.logger.error("Pipeline error: %s", err_msg)
        QMessageBox.critical(self, "Production Error", err_msg)

    @Slot(str)
    def _on_worker_quota_paused(self, msg: str) -> None:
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