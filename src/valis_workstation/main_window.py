from __future__ import annotations

import importlib
import importlib.util
import json
import logging
import os
import time
import zipfile
from datetime import datetime
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from valis_workstation.constants import ImageFormats
from valis_workstation.layout_constants import (
    CANVAS_MIN_H,
    CANVAS_MIN_W,
    LEFT_SIDEBAR_INIT,
    LEFT_SIDEBAR_MAX,
    LEFT_SIDEBAR_MIN,
    RIGHT_SIDEBAR_INIT,
    RIGHT_SIDEBAR_MAX,
    RIGHT_SIDEBAR_MIN,
    SPLITTER_HANDLE_W,
    TIMELINE_INIT_H,
    TIMELINE_MAX_H,
    TIMELINE_MIN_H,
    WINDOW_MIN_H,
    WINDOW_MIN_W,
)
from valis_workstation.models.config import Config
from valis_workstation.settings_keys import SettingsKeys, SplitterKeys
from valis_workstation.services.slide_scan import (
    scan_slide_folder,
    slide_display_names,
)
from valis_workstation.services.thumbnail_cache import get_thumbnail_cache
from valis_workstation.utils.accessibility import apply_theme, base_stylesheet
from valis_workstation.ui import (
    main_window_actions,
    main_window_documents,
    main_window_workflow,
)
from valis_workstation.ui.dialogs.analysis_plot import AnalysisPlotDialog
from valis_workstation.ui.dialogs.blink_viewer import BlinkViewerDialog
from valis_workstation.ui.dialogs.diagnostics_dialog import DiagnosticsDialog
from valis_workstation.ui.dialogs.merge_slides_dialog import MergeSlidesDialog
from valis_workstation.ui.dialogs.quality_report import QualityReportDialog
from valis_workstation.services.roi_export import export_roi_crops
from valis_workstation.ui.dialogs.roi_export_dialog import ROIExportDialog
from valis_workstation.ui.dialogs.save_options_dialog import SaveOptionsDialog
from valis_workstation.ui.dialogs.warp_annotations import WarpAnnotationsDialog
from valis_workstation.ui.layer_controls_dock import LayerControlsDock
from valis_workstation.ui.project_dock import ProjectDock
from valis_workstation.ui.properties_dock import PropertiesDock
from valis_workstation.ui.slide_preview_dock import SlidePreviewDock
from valis_workstation.ui.splash_screen import LoadingOverlay
from valis_workstation.ui.welcome_panel import WelcomePanel
from valis_workstation.ui.splitter_utils import (
    GripSplitter,
    clear_splitter_state,
    collapse_panel,
    persist_splitter_state,
    restore_splitter_state,
)
from valis_workstation.ui.status_dock import StatusDock
from valis_workstation.utils.qt_logging import QtLogEmitter
from valis_workstation.workers.merge_worker import MergeWorker
from valis_workstation.workers.valis_worker import ValisWorker

logger = logging.getLogger(__name__)

# QSettings keys for splitter persistence
_KEY_TOP_SPLITTER = SplitterKeys.TOP_SPLITTER
_KEY_OUTER_SPLITTER = SplitterKeys.OUTER_SPLITTER


def _is_headless() -> bool:
    """Return True when running under automated/offscreen test environments."""
    return (
        os.environ.get("QT_QPA_PLATFORM") == "offscreen"
        or "PYTEST_CURRENT_TEST" in os.environ
        or os.environ.get("HEADLESS") == "1"
    )


class MainWindow(QtWidgets.QMainWindow):
    def __init__(
        self,
        repo_root: Path,
        log_emitter: QtLogEmitter,
        simple_elastix_available: bool,
        gpu_available: bool = False,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._repo_root = repo_root
        self._log_emitter = log_emitter
        self._gpu_available = gpu_available
        self._worker_thread: QtCore.QThread | None = None
        self._worker: ValisWorker | None = None
        self._merge_thread: QtCore.QThread | None = None
        self._merge_worker: MergeWorker | None = None
        self._merge_progress: QtWidgets.QProgressDialog | None = None
        self._merge_channel_count = 0
        self._viewer = None
        self._napari_available = False
        self._last_result: dict | None = None
        self._last_run_context: dict | None = None
        self._current_slide_folder: Path | None = None
        self._last_loaded_config_path: Path | None = None
        self._focus_mode_active = False
        self._focus_mode_restore_sizes: list[int] | None = None
        self._drag_active = False
        self._closing = False
        self._layer_load_generation = 0
        self._active_layer_progress: QtWidgets.QProgressDialog | None = None
        self._layer_load_timer = QtCore.QTimer(self)
        self._layer_load_timer.setSingleShot(True)
        self._layer_load_handler = None
        self._layer_progress_close_timer = QtCore.QTimer(self)
        self._layer_progress_close_timer.setSingleShot(True)
        self._layer_progress_handler = None
        self._toolbar_adapt_timer = QtCore.QTimer(self)
        self._toolbar_adapt_timer.setSingleShot(True)
        self._toolbar_adapt_timer.setInterval(0)
        self._toolbar_adapt_timer.timeout.connect(self._adapt_toolbars_to_width)
        self._quick_tutorial_timer = QtCore.QTimer(self)
        self._quick_tutorial_timer.setSingleShot(True)
        self._quick_tutorial_timer.setInterval(100)
        self._quick_tutorial_timer.timeout.connect(self._show_quick_tutorial)

        self.setWindowTitle("VALIS Workstation")
        self.resize(1400, 900)
        self.setMinimumSize(WINDOW_MIN_W, WINDOW_MIN_H)

        # ── Create panel content holders (docks kept for API compat) ──
        self._project_dock = ProjectDock(self)
        self._properties_dock = PropertiesDock(
            simple_elastix_available,
            parent=self,
        )
        self._status_dock = StatusDock(log_emitter, self)
        self._layer_controls_dock: LayerControlsDock | None = None
        self._slide_preview_dock = SlidePreviewDock(self)

        # ── Build splitter-based layout ──────────────────────────────
        self._build_splitter_layout()
        if hasattr(self._project_dock, "count_changed"):
            self._project_dock.count_changed.connect(lambda *_: self._update_left_tab_titles())
            self._project_dock.count_changed.connect(lambda *_: self._update_run_availability())
            self._project_dock.count_changed.connect(self._update_welcome_status)
            self._project_dock.open_folder_requested.connect(self._open_slide_folder)
        if hasattr(self._slide_preview_dock, "count_changed"):
            self._slide_preview_dock.count_changed.connect(lambda *_: self._update_left_tab_titles())
        self._update_left_tab_titles()

        self._build_actions()
        self._update_run_availability()
        self._setup_keyboard_shortcuts()
        self._setup_status_bar()
        self._restore_window_state()
        self._restore_splitter_state()
        self._sync_sidebar_toggle_actions()

        # Enable drag and drop
        self.setAcceptDrops(True)
        self._create_drop_overlay()

    # ── Splitter layout construction ─────────────────────────────

    def _build_splitter_layout(self) -> None:
        """Replace dock-widget layout with nested ``QSplitter`` widgets."""

        # -- left panel: tabbed Project + Slide Preview ---------------
        self._left_tabs = QtWidgets.QTabWidget()
        self._left_tabs.setObjectName("LeftPanelTabs")

        left_project_scroll = self._wrap_in_scroll_area(
            self._dock_widget_or_error(self._project_dock, "ProjectDock")
        )
        left_preview_scroll = self._wrap_in_scroll_area(
            self._dock_widget_or_error(self._slide_preview_dock, "SlidePreviewDock")
        )
        self._left_tabs.addTab(left_project_scroll, "Project")
        self._left_tabs.addTab(left_preview_scroll, "Slide Preview")

        left_panel = QtWidgets.QFrame()
        left_panel.setObjectName("LeftPanel")
        left_panel.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        left_layout = QtWidgets.QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)
        left_layout.addWidget(self._left_tabs)
        left_panel.setMinimumWidth(LEFT_SIDEBAR_MIN)
        left_panel.setMaximumWidth(LEFT_SIDEBAR_MAX)
        left_panel.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )
        # Prepare right tabs early so central widget can add layer controls
        # when Napari initializes.
        self._right_tabs = QtWidgets.QTabWidget()
        self._right_tabs.setObjectName("RightPanelTabs")

        # -- canvas (centre) ------------------------------------------
        canvas_widget = self._build_central_widget()
        canvas_panel = QtWidgets.QFrame()
        canvas_panel.setObjectName("CanvasPanel")
        canvas_panel.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        canvas_layout = QtWidgets.QVBoxLayout(canvas_panel)
        canvas_layout.setContentsMargins(0, 0, 0, 0)
        canvas_layout.setSpacing(0)
        self._workflow_strip = self._build_workflow_strip()
        canvas_layout.addWidget(self._workflow_strip)
        canvas_layout.addWidget(canvas_widget)
        canvas_panel.setMinimumSize(CANVAS_MIN_W, CANVAS_MIN_H)
        canvas_panel.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )

        # -- right panel: tabbed Properties + Layers ------------------
        right_props_scroll = self._wrap_in_scroll_area(
            self._dock_widget_or_error(self._properties_dock, "PropertiesDock")
        )
        self._right_tabs.addTab(right_props_scroll, "Properties")
        # Layer controls tab is added when napari is ready (see
        # _build_central_widget).  A placeholder is stored so it can be
        # inserted after initialisation.

        right_panel = QtWidgets.QFrame()
        right_panel.setObjectName("RightPanel")
        right_panel.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        right_layout = QtWidgets.QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        right_layout.addWidget(self._right_tabs)
        right_panel.setMinimumWidth(RIGHT_SIDEBAR_MIN)
        right_panel.setMaximumWidth(RIGHT_SIDEBAR_MAX)
        right_panel.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )

        # -- horizontal top splitter: left | canvas | right -----------
        self._top_splitter = GripSplitter(QtCore.Qt.Orientation.Horizontal)
        self._top_splitter.setObjectName("TopSplitter")
        self._top_splitter.setHandleWidth(SPLITTER_HANDLE_W)
        self._top_splitter.setChildrenCollapsible(False)

        self._top_splitter.addWidget(left_panel)
        self._top_splitter.addWidget(canvas_panel)
        self._top_splitter.addWidget(right_panel)

        # Only the canvas absorbs extra space
        self._top_splitter.setStretchFactor(0, 0)
        self._top_splitter.setStretchFactor(1, 1)
        self._top_splitter.setStretchFactor(2, 0)

        for idx in range(self._top_splitter.count()):
            self._top_splitter.setCollapsible(idx, False)

        # -- bottom status panel --------------------------------------
        status_content = self._dock_widget_or_error(self._status_dock, "StatusDock")
        status_panel = QtWidgets.QFrame()
        status_panel.setObjectName("StatusPanel")
        status_panel.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        status_layout = QtWidgets.QVBoxLayout(status_panel)
        status_layout.setContentsMargins(0, 0, 0, 0)
        status_layout.setSpacing(0)
        status_layout.addWidget(status_content)
        status_panel.setMinimumHeight(TIMELINE_MIN_H)
        status_panel.setMaximumHeight(TIMELINE_MAX_H)

        # -- outer vertical splitter: top | status --------------------
        self._outer_splitter = GripSplitter(QtCore.Qt.Orientation.Vertical)
        self._outer_splitter.setObjectName("OuterSplitter")
        self._outer_splitter.setHandleWidth(SPLITTER_HANDLE_W)
        self._outer_splitter.setChildrenCollapsible(False)

        self._outer_splitter.addWidget(self._top_splitter)
        self._outer_splitter.addWidget(status_panel)

        # Top area absorbs extra vertical space
        self._outer_splitter.setStretchFactor(0, 1)
        self._outer_splitter.setStretchFactor(1, 0)

        for idx in range(self._outer_splitter.count()):
            self._outer_splitter.setCollapsible(idx, False)

        # -- initial sizes --------------------------------------------
        self._top_splitter.setSizes(self._default_top_splitter_sizes())
        self._outer_splitter.setSizes(self._default_outer_splitter_sizes())

        # -- connect splitter-moved to auto-persist -------------------
        self._top_splitter.splitterMoved.connect(
            lambda: persist_splitter_state(self._top_splitter, _KEY_TOP_SPLITTER)
        )
        self._outer_splitter.splitterMoved.connect(
            lambda: persist_splitter_state(self._outer_splitter, _KEY_OUTER_SPLITTER)
        )

        # -- set as central widget ------------------------------------
        self.setCentralWidget(self._outer_splitter)

        # Keep panel references for programmatic helpers
        self._left_panel = left_panel
        self._canvas_panel = canvas_panel
        self._right_panel = right_panel
        self._status_panel = status_panel
        self._set_workflow_step("Load")

    # ── Scroll-area wrapper ──────────────────────────────────────

    @staticmethod
    def _dock_widget_or_error(
        dock: QtWidgets.QDockWidget,
        dock_name: str,
    ) -> QtWidgets.QWidget:
        widget = dock.widget()
        if widget is None:
            raise RuntimeError(f"{dock_name}.widget() returned None")
        return widget

    @staticmethod
    def _wrap_in_scroll_area(widget: QtWidgets.QWidget) -> QtWidgets.QScrollArea:
        """Wrap *widget* in a ``QScrollArea`` with ``widgetResizable``."""
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setWidget(widget)
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        return scroll

    _WORKFLOW_TIPS = {
        "Load": "Step 1: open a folder with your slide images (File > Open Slide Folder).",
        "Configure": "Step 2: review the settings in the Properties panel (defaults suit most slide sets).",
        "Register": "Step 3: registration is running; progress is shown at the bottom.",
        "Review": "Step 4: inspect the result with Blink, Quality Report and the other Tools.",
    }
    _WORKFLOW_HINTS = {
        "Load": "Next: open a folder of slides (Ctrl+O) or drag one into the window. You need at least 2.",
        "Configure": "Next: check the settings on the right, then press Run Registration (Ctrl+R).",
        "Register": "Registration is running. You can follow progress below or cancel with Esc.",
        "Review": "Done. Use Tools > Blink or Quality Report to check the alignment.",
    }

    def _build_workflow_strip(self) -> QtWidgets.QWidget:
        strip = QtWidgets.QFrame()
        strip.setObjectName("WorkflowStrip")
        strip.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        outer = QtWidgets.QVBoxLayout(strip)
        outer.setContentsMargins(8, 6, 8, 6)
        outer.setSpacing(2)
        layout = QtWidgets.QHBoxLayout()
        layout.setSpacing(8)
        outer.addLayout(layout)

        self._workflow_steps = ["Load", "Configure", "Register", "Review"]
        self._workflow_labels: dict[str, QtWidgets.QLabel] = {}

        for idx, name in enumerate(self._workflow_steps):
            label = QtWidgets.QLabel(f"{idx + 1}. {name}")
            label.setProperty("workflowStep", True)
            label.setProperty("active", False)
            label.setToolTip(self._WORKFLOW_TIPS[name])
            self._workflow_labels[name] = label
            layout.addWidget(label)
            if idx < len(self._workflow_steps) - 1:
                arrow = QtWidgets.QLabel("→")
                arrow.setProperty("role", "sidebar-subtle")
                layout.addWidget(arrow)

        layout.addStretch(1)

        self._workflow_hint = QtWidgets.QLabel("")
        self._workflow_hint.setObjectName("WorkflowHint")
        self._workflow_hint.setProperty("role", "sidebar-subtle")
        self._workflow_hint.setWordWrap(True)
        outer.addWidget(self._workflow_hint)
        return strip

    def _set_workflow_step(self, step: str) -> None:
        if not hasattr(self, "_workflow_labels"):
            return
        for name, label in self._workflow_labels.items():
            label.setProperty("active", name == step)
            label.style().unpolish(label)
            label.style().polish(label)
            label.update()
        hint = getattr(self, "_workflow_hint", None)
        if hint is not None:
            hint.setText(self._WORKFLOW_HINTS.get(step, ""))

    def _create_drop_overlay(self) -> None:
        self._drop_overlay = QtWidgets.QLabel("Drop a slide folder here", self)
        self._drop_overlay.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self._drop_overlay.setStyleSheet(
            "background: rgba(45, 122, 237, 0.18);"
            "border: 2px dashed #2d7aed;"
            "color: #dfe9ff;"
            "font-size: 16px;"
            "font-weight: 600;"
        )
        self._drop_overlay.setVisible(False)
        self._drop_overlay.setAttribute(
            QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        self._drop_overlay.raise_()

    def _set_drop_overlay_visible(self, visible: bool) -> None:
        self._drag_active = visible
        if not hasattr(self, "_drop_overlay"):
            return
        self._drop_overlay.setGeometry(self.rect())
        self._drop_overlay.setVisible(visible)
        if visible:
            self._drop_overlay.raise_()

    def _build_central_widget(self) -> QtWidgets.QWidget:
        napari_spec = importlib.util.find_spec("napari")
        if napari_spec is None:
            return self._napari_unavailable_widget()

        napari_module = importlib.import_module("napari")
        try:
            self._viewer = napari_module.Viewer(show=False)
            self._napari_available = True
            logger.info("Napari viewer initialized successfully")

            # Add layer controls as a tab in the right panel
            self._layer_controls_dock = LayerControlsDock(self._viewer, self)
            layer_widget = self._layer_controls_dock.widget()
            if layer_widget is None:
                raise RuntimeError("LayerControlsDock.widget() returned None")
            layer_scroll = self._wrap_in_scroll_area(layer_widget)
            self._right_tabs.addTab(layer_scroll, "Layers")
        except Exception:
            logger.exception("Failed to start napari viewer")
            return self._napari_unavailable_widget()

        return self._viewer.window._qt_window

    def _napari_unavailable_widget(self) -> QtWidgets.QWidget:
        """Centre page used when the napari viewer is not available.

        It doubles as the getting-started page: the optional-viewer notice is
        only a footnote, so a first-time user sees what to do next rather than
        an error-looking message.
        """
        panel = WelcomePanel(
            viewer_note=(
                "Image viewer (napari) is not installed, so registered images "
                "cannot be previewed inside this window. Registration itself "
                "still works. To enable previews: pip install napari[all], "
                "then restart."
            )
        )
        panel.open_folder_requested.connect(self._open_slide_folder)
        panel.guided_registration_requested.connect(self._open_registration_wizard)
        self._welcome_panel = panel
        return panel

    def _build_actions(self) -> None:
        main_window_actions.build_actions(self)

    def _setup_keyboard_shortcuts(self) -> None:
        """Setup keyboard shortcuts for common operations."""
        main_window_actions.setup_keyboard_shortcuts(self)

        logger.debug("Keyboard shortcuts configured")

    def _setup_status_bar(self) -> None:
        """Setup status bar at the bottom of the window."""
        self._status_bar = self.statusBar()
        self._status_bar.showMessage("Ready")
        self._open_output_folder_link = QtWidgets.QPushButton("Open output folder")
        self._open_output_folder_link.setVisible(False)
        self._open_output_folder_link.setProperty("panelAction", True)
        self._open_output_folder_link.clicked.connect(self._open_last_output_folder)
        self._status_bar.addPermanentWidget(self._open_output_folder_link)

        settings = QtCore.QSettings("VALIS", "Workstation")
        show_statusbar = settings.value("ui/show_statusbar", True, type=bool)
        self._status_bar.setVisible(show_statusbar)
        logger.debug("Status bar configured")

    def _update_left_tab_titles(self) -> None:
        project_count = (
            len(self._project_dock.slides())
            if hasattr(self, "_project_dock") and hasattr(self._project_dock, "slides")
            else 0
        )
        preview_count = (
            self._slide_preview_dock.slide_count()
            if hasattr(self, "_slide_preview_dock")
            and hasattr(self._slide_preview_dock, "slide_count")
            else 0
        )
        if hasattr(self, "_left_tabs") and self._left_tabs is not None:
            if self._left_tabs.count() > 0:
                self._left_tabs.setTabText(0, f"Project ({project_count})")
            if self._left_tabs.count() > 1:
                self._left_tabs.setTabText(1, f"Slide Preview ({preview_count})")

    def _open_last_output_folder(self) -> None:
        if not self._last_result:
            return
        output_dir = Path(self._last_result.get("output_dir", ""))
        if output_dir.exists():
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(output_dir)))

    def _open_slide_folder(self) -> None:
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Select Slide Folder")
        if not folder:
            return
        self._load_slides_from_folder(Path(folder))

    def _open_registration_wizard(self) -> None:
        main_window_workflow.open_registration_wizard(self)

    def _start_registration(self) -> None:
        main_window_workflow.start_registration(self)

    def _start_registration_from_context(self, context: dict) -> None:
        """Start worker from a stored run context (new run or resume)."""
        main_window_workflow.start_registration_from_context(self, context)

    def _resume_last_registration(self) -> None:
        """Resume/re-run the last registration context after cancel/failure."""
        main_window_workflow.resume_last_registration(self)

    def _cleanup_worker(self) -> None:
        main_window_workflow.cleanup_worker(self)

    def _request_cancellation(self) -> None:
        """Handle user request to cancel registration."""
        main_window_workflow.request_cancellation(self)

    def _on_worker_started(self) -> None:
        main_window_workflow.on_worker_started(self)

    def _on_worker_progress(self, value: int) -> None:
        main_window_workflow.on_worker_progress(self, value)

    def _on_worker_stage(self, stage: str) -> None:
        main_window_workflow.on_worker_stage(self, stage)

    def _on_worker_cancelled(self) -> None:
        """Handle worker cancellation."""
        main_window_workflow.on_worker_cancelled(self)

    def _confirm_registration(self, slides: list[Path], output_dir: Path) -> bool:
        """Show one confirmation dialog with estimates and settings."""
        return main_window_workflow.confirm_registration(self, slides, output_dir)

    @staticmethod
    def _safe_total_size_bytes(slides: list[Path]) -> tuple[int, bool]:
        return main_window_workflow.safe_total_size_bytes(slides)

    def _on_worker_finished(self, result: dict) -> None:
        main_window_workflow.on_worker_finished(self, result)

    def _on_worker_failed(self, message: str, technical_details: str = "") -> None:
        main_window_workflow.on_worker_failed(self, message, technical_details)

    def _blink(self) -> None:
        if not self._napari_available or self._viewer is None:
            QtWidgets.QMessageBox.warning(self, "Blink", "Napari not available.")
            return
        if not self._last_result or not self._last_result.get("registered_dir"):
            QtWidgets.QMessageBox.warning(
                self, "Blink", "No registered slides available."
            )
            return
        registered_dir = Path(self._last_result["registered_dir"])
        slide_paths = sorted(registered_dir.glob("*.ome.tiff"))
        dialog = BlinkViewerDialog(self._viewer, slide_paths, self)
        dialog.exec()

    def _show_analysis_plot(self) -> None:
        if not self._last_result or "summary_df" not in self._last_result:
            QtWidgets.QMessageBox.warning(self, "Analysis", "No results available.")
            return
        logger.info("Opening analysis plot dialog")
        summary_df = self._last_result["summary_df"]
        dialog = AnalysisPlotDialog(summary_df, self)
        dialog.exec()

    def _show_quality_report(self) -> None:
        if not self._last_result or "summary_df" not in self._last_result:
            QtWidgets.QMessageBox.warning(
                self, "Quality Report", "No results available."
            )
            return
        logger.info("Opening quality report dialog")
        summary_df = self._last_result["summary_df"]
        dialog = QualityReportDialog(summary_df, self)
        dialog.exec()

    def _warp_annotations(self) -> None:
        if not self._last_result or "registrar" not in self._last_result:
            QtWidgets.QMessageBox.warning(
                self, "Warp", "No registration results available."
            )
            return
        output_dir = Path(self._last_result["output_dir"])
        dialog = WarpAnnotationsDialog(self._last_result["registrar"], output_dir, self)
        dialog.exec()

    def _cancel_layer_loading(self) -> None:
        """Stop pending registered-layer loading timers and close any open progress dialog."""
        self._layer_load_generation += 1
        for timer, handler_attr in (
            (self._layer_load_timer, "_layer_load_handler"),
            (self._layer_progress_close_timer, "_layer_progress_handler"),
        ):
            if timer.isActive():
                timer.stop()
            handler = getattr(self, handler_attr, None)
            if handler is not None:
                setattr(self, handler_attr, None)
                try:
                    timer.timeout.disconnect(handler)
                except (RuntimeError, TypeError):
                    pass
        progress = self._active_layer_progress
        self._active_layer_progress = None
        if progress is not None:
            try:
                progress.close()
            except RuntimeError:
                pass

    def _stop_window_timers(self) -> None:
        """Stop active window and dock timers before closing."""
        self._cancel_layer_loading()
        if self._toolbar_adapt_timer.isActive():
            self._toolbar_adapt_timer.stop()
        if self._quick_tutorial_timer.isActive():
            self._quick_tutorial_timer.stop()
        status_dock = getattr(self, "_status_dock", None)
        if status_dock is not None:
            timing_timer = getattr(status_dock, "_timing_timer", None)
            if timing_timer is not None and timing_timer.isActive():
                timing_timer.stop()

    def _load_registered_layers(self, result: dict) -> None:
        if self._closing or not self._napari_available or self._viewer is None:
            return

        self._cancel_layer_loading()
        generation = self._layer_load_generation

        progress = QtWidgets.QProgressDialog(
            "Loading registered output into viewer...", "Abort", 0, 0, self
        )
        progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        self._active_layer_progress = progress
        progress.show()

        registered_dir = Path(result["registered_dir"])
        for layer in list(self._viewer.layers):
            if layer.name.startswith("Registered:"):
                self._viewer.layers.remove(layer)

        output_format = str(result.get("format", ImageFormats.OME_TIFF))
        patterns_map = {
            str(ImageFormats.OME_TIFF): ["*.ome.tiff"],
            str(ImageFormats.TIFF): ["*.tif", "*.tiff"],
            str(ImageFormats.PNG): ["*.png"],
            str(ImageFormats.JPEG): ["*.jpg", "*.jpeg"],
        }
        patterns = patterns_map.get(output_format, ["*.ome.tiff"])

        slides: list[Path] = []
        for pattern in patterns:
            slides.extend(sorted(registered_dir.glob(pattern)))

        if not slides:
            fallback_patterns = ["*.ome.tiff", "*.tif", "*.tiff", "*.png", "*.jpg", "*.jpeg"]
            for pattern in fallback_patterns:
                slides.extend(sorted(registered_dir.glob(pattern)))

        # Preserve sort order while deduplicating possible multi-pattern overlaps.
        unique_slides: list[Path] = []
        seen: set[Path] = set()
        for slide in sorted(slides):
            if slide not in seen:
                seen.add(slide)
                unique_slides.append(slide)
        slides = unique_slides

        progress.setMaximum(max(1, len(slides)))
        if not slides:
            progress.setLabelText("No registered image files found to load.")
            progress.setValue(1)

            def _close_empty_progress() -> None:
                if self._closing or generation != self._layer_load_generation:
                    return
                if self._active_layer_progress is progress:
                    self._active_layer_progress = None
                try:
                    progress.close()
                except RuntimeError:
                    pass

            self._layer_progress_handler = _close_empty_progress
            self._layer_progress_close_timer.timeout.connect(_close_empty_progress)
            self._layer_progress_close_timer.start(800)
            return

        load_index = 0

        def _load_next() -> None:
            nonlocal load_index
            if (
                self._closing
                or generation != self._layer_load_generation
                or self._viewer is None
            ):
                if self._active_layer_progress is progress:
                    self._active_layer_progress = None
                try:
                    progress.close()
                except RuntimeError:
                    pass
                return
            if progress.wasCanceled() or load_index >= len(slides):
                try:
                    progress.setValue(len(slides))
                    progress.close()
                except RuntimeError:
                    pass
                if self._active_layer_progress is progress:
                    self._active_layer_progress = None
                return

            slide_path = slides[load_index]
            progress.setValue(load_index)
            progress.setLabelText(f"Loading: {slide_path.name}...")

            try:
                layer_result = self._viewer.open(
                    str(slide_path), name=f"Registered: {slide_path.name}"
                )
                if isinstance(layer_result, list):
                    for layer in layer_result:
                        if not layer.name.startswith("Registered:"):
                            layer.name = f"Registered: {layer.name}"
            except Exception:
                logger.exception("Failed to load registered slide %s", slide_path)

            load_index += 1
            if not self._closing and generation == self._layer_load_generation:
                self._layer_load_timer.start(0)

        self._layer_load_handler = _load_next
        self._layer_load_timer.timeout.connect(_load_next)
        _load_next()

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        super().resizeEvent(event)
        if hasattr(self, "_drop_overlay"):
            self._drop_overlay.setGeometry(self.rect())
        self._adapt_toolbars_to_width()

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        self._closing = False
        super().showEvent(event)
        # Toolbar buttons have their real size only once shown and polished.
        self._toolbar_adapt_timer.start()

    def _adapt_toolbars_to_width(self) -> None:
        """Icon-only toolbar buttons when the labelled ones would not fit.

        Otherwise Qt elides every label to "Open...lder" and pushes the
        right-hand buttons into the overflow chevron. Tooltips already name
        each action, so nothing becomes unreachable.
        """
        text_beside = QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        icon_only = QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly
        for tb in self.findChildren(QtWidgets.QToolBar):
            if not tb.isVisible():
                continue
            full = tb.property("_full_text_width")
            if full is None:
                # First visible pass: buttons are still labelled, so their
                # size hints are the full-width requirement.
                full = sum(
                    (tb.widgetForAction(a).sizeHint().width() + 4)
                    if tb.widgetForAction(a) is not None
                    else 0
                    for a in tb.actions()
                ) + 24
                tb.setProperty("_full_text_width", full)
            compact = full > self.width()
            if bool(tb.property("iconOnly")) != compact:
                tb.setProperty("iconOnly", compact)
                tb.setToolButtonStyle(icon_only if compact else text_beside)
                tb.style().unpolish(tb)
                tb.style().polish(tb)
                for btn in tb.findChildren(QtWidgets.QToolButton):
                    btn.style().unpolish(btn)
                    btn.style().polish(btn)
                    btn.updateGeometry()

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        """Handle window close event with proper resource cleanup."""
        settings = QtCore.QSettings("VALIS", "Workstation")
        confirm_close = settings.value("ui/confirm_close", False, type=bool)
        if confirm_close and not _is_headless():
            reply = QtWidgets.QMessageBox.question(
                self,
                "Confirm Close",
                "Are you sure you want to close VALIS Workstation?",
                QtWidgets.QMessageBox.StandardButton.Yes
                | QtWidgets.QMessageBox.StandardButton.No,
                QtWidgets.QMessageBox.StandardButton.No,
            )
            if reply != QtWidgets.QMessageBox.StandardButton.Yes:
                event.ignore()
                return

        self._closing = True
        self._stop_window_timers()
        logger.info("Closing main window - initiating cleanup")

        # Save window state and splitter layout
        self._save_window_state()
        self._save_splitter_state()

        # Stop and cleanup worker thread if running
        if self._worker_thread and self._worker_thread.isRunning():
            logger.warning("Worker thread still running - requesting termination")

            # Try to cancel the worker first
            if self._worker:
                self._worker.cancel()

            # Give it time to finish gracefully
            self._worker_thread.quit()
            if not self._worker_thread.wait(2000):  # Wait max 2 seconds
                logger.error(
                    "Worker thread did not terminate gracefully, forcing termination"
                )
                self._worker_thread.terminate()
                self._worker_thread.wait(500)

        # Stop and cleanup merge thread if running
        if self._merge_thread and self._merge_thread.isRunning():
            logger.warning("Merge thread still running - requesting termination")

            cancel_fn = None
            if self._merge_worker is not None:
                cancel_fn = getattr(self._merge_worker, "cancel", None)
            if callable(cancel_fn):
                cancel_fn()

            self._merge_thread.quit()
            if not self._merge_thread.wait(2000):
                logger.error(
                    "Merge thread did not terminate gracefully, forcing termination"
                )
                self._merge_thread.terminate()
                self._merge_thread.wait(500)

        self._close_merge_progress()

        # Cleanup napari viewer
        if self._viewer is not None:
            try:
                logger.info("Closing napari viewer")
                self._viewer.close()
                self._viewer = None
            except (RuntimeError, AttributeError) as exc:
                logger.warning(
                    "Suppressed known napari close exception (%s): %s",
                    type(exc).__name__,
                    exc,
                )
            except Exception as exc:
                logger.exception("Unexpected viewer close failure: %s", exc)
                raise

        # Clear references to help garbage collection
        self._worker = None
        self._worker_thread = None
        self._merge_worker = None
        self._merge_thread = None
        self._last_result = None

        # "Keep cache between sessions" unchecked means exactly that: the
        # on-disk thumbnail cache is wiped now so the next launch starts
        # from a clean cache rather than silently reusing this session's
        # thumbnails. Checked (the default) leaves the cache untouched.
        if not settings.value("cache/persist", True, type=bool):
            try:
                get_thumbnail_cache().clear()
                logger.info("cache/persist is off - cleared thumbnail cache on exit")
            except Exception as e:
                logger.exception(f"Failed to clear thumbnail cache on exit: {e}")

        logger.info("Cleanup complete, closing application")
        super().closeEvent(event)

    def _save_window_state(self) -> None:
        """Save window geometry and dock states to QSettings."""
        settings = QtCore.QSettings("VALIS", "Workstation")
        settings.setValue(SettingsKeys.GEOMETRY, self.saveGeometry())
        settings.setValue(SettingsKeys.WINDOW_STATE, self.saveState())
        settings.setValue(SettingsKeys.LEFT_TAB_INDEX, self._left_tabs.currentIndex())
        settings.setValue(
            SettingsKeys.RIGHT_TAB_INDEX,
            self._right_tabs.currentIndex(),
        )
        logger.debug("Window state saved")

    def _restore_window_state(self) -> None:
        """Restore window geometry and dock states from QSettings."""
        settings = QtCore.QSettings("VALIS", "Workstation")
        geometry = settings.value(SettingsKeys.GEOMETRY)
        if geometry:
            self.restoreGeometry(geometry)
            logger.debug("Window geometry restored")
        window_state = settings.value(SettingsKeys.WINDOW_STATE)
        if window_state:
            self.restoreState(window_state)
            logger.debug("Window state restored")
        left_idx = settings.value(SettingsKeys.LEFT_TAB_INDEX, 0, type=int)
        right_idx = settings.value(SettingsKeys.RIGHT_TAB_INDEX, 0, type=int)
        if 0 <= left_idx < self._left_tabs.count():
            self._left_tabs.setCurrentIndex(left_idx)
        if 0 <= right_idx < self._right_tabs.count():
            self._right_tabs.setCurrentIndex(right_idx)

    # ── Splitter persistence ─────────────────────────────────────

    def _normalize_top_splitter_sizes(self, sizes: list[int]) -> list[int]:
        """Clamp left/right sidebars and preserve minimum canvas width."""
        min_total = LEFT_SIDEBAR_MIN + CANVAS_MIN_W + RIGHT_SIDEBAR_MIN
        total = max(sum(sizes), min_total)

        left = max(LEFT_SIDEBAR_MIN, min(LEFT_SIDEBAR_MAX, int(sizes[0])))
        right = max(RIGHT_SIDEBAR_MIN, min(RIGHT_SIDEBAR_MAX, int(sizes[2])))
        center = total - left - right

        if center < CANVAS_MIN_W:
            deficit = CANVAS_MIN_W - center
            shrink_left = min(deficit // 2 + deficit % 2, left - LEFT_SIDEBAR_MIN)
            left -= shrink_left
            deficit -= shrink_left

            shrink_right = min(deficit, right - RIGHT_SIDEBAR_MIN)
            right -= shrink_right
            center = total - left - right

        if center < CANVAS_MIN_W:
            left = LEFT_SIDEBAR_MIN
            right = RIGHT_SIDEBAR_MIN
            center = max(CANVAS_MIN_W, total - left - right)

        return [left, center, right]

    def _normalize_outer_splitter_sizes(self, sizes: list[int]) -> list[int]:
        """Clamp timeline size while preserving minimum canvas height."""
        min_total = CANVAS_MIN_H + TIMELINE_MIN_H
        total = max(sum(sizes), min_total)

        timeline = max(TIMELINE_MIN_H, min(TIMELINE_MAX_H, int(sizes[1])))
        main_area = total - timeline

        if main_area < CANVAS_MIN_H:
            timeline = max(TIMELINE_MIN_H, total - CANVAS_MIN_H)
            main_area = total - timeline

        if main_area < CANVAS_MIN_H:
            main_area = CANVAS_MIN_H
            timeline = TIMELINE_MIN_H

        return [main_area, timeline]

    def _default_top_splitter_sizes(self) -> list[int]:
        """Return default top-splitter sizes for the current window width."""
        total = max(
            WINDOW_MIN_W - 2 * SPLITTER_HANDLE_W,
            self.width() - 2 * SPLITTER_HANDLE_W,
        )
        return self._normalize_top_splitter_sizes(
            [LEFT_SIDEBAR_INIT, total - LEFT_SIDEBAR_INIT - RIGHT_SIDEBAR_INIT, RIGHT_SIDEBAR_INIT]
        )

    def _default_outer_splitter_sizes(self) -> list[int]:
        """Return default outer-splitter sizes for the current window height."""
        total = max(
            WINDOW_MIN_H - SPLITTER_HANDLE_W,
            self.height() - SPLITTER_HANDLE_W,
        )
        return self._normalize_outer_splitter_sizes([total - TIMELINE_INIT_H, TIMELINE_INIT_H])

    def _save_splitter_state(self) -> None:
        """Persist both splitter size lists to QSettings."""
        persist_splitter_state(self._top_splitter, _KEY_TOP_SPLITTER)
        persist_splitter_state(self._outer_splitter, _KEY_OUTER_SPLITTER)
        logger.debug("Splitter state saved")

    def _restore_splitter_state(self) -> None:
        """Restore splitter sizes from QSettings, falling back to defaults."""
        restored_top = restore_splitter_state(
            self._top_splitter,
            _KEY_TOP_SPLITTER,
            default_sizes=self._default_top_splitter_sizes(),
        )
        top_sizes = self._top_splitter.sizes()
        normalized_top = self._normalize_top_splitter_sizes(top_sizes)
        if normalized_top != top_sizes:
            self._top_splitter.setSizes(normalized_top)
            if restored_top:
                logger.info(
                    "Normalized restored top splitter sizes from %s to %s",
                    top_sizes,
                    normalized_top,
                )

        restored_outer = restore_splitter_state(
            self._outer_splitter,
            _KEY_OUTER_SPLITTER,
            default_sizes=self._default_outer_splitter_sizes(),
        )
        outer_sizes = self._outer_splitter.sizes()
        normalized_outer = self._normalize_outer_splitter_sizes(outer_sizes)
        if normalized_outer != outer_sizes:
            self._outer_splitter.setSizes(normalized_outer)
            if restored_outer:
                logger.info(
                    "Normalized restored outer splitter sizes from %s to %s",
                    outer_sizes,
                    normalized_outer,
                )

    # ── Programmatic layout helpers ──────────────────────────────

    def _update_tools_enabled(self) -> None:
        """Enable/disable Tools menu actions based on whether results exist."""
        has_result = self._last_result is not None
        for action in getattr(self, "_result_actions", []):
            action.setEnabled(has_result)
        results_toolbar = getattr(self, "_results_toolbar", None)
        if results_toolbar is not None:
            results_toolbar.setVisible(has_result)

    def _update_welcome_status(self, count: int = 0) -> None:
        panel = getattr(self, "_welcome_panel", None)
        if panel is not None:
            panel.set_slide_count(count)

    def _update_run_availability(self) -> None:
        """Enable Run Registration only when it can succeed, and say why not."""
        run_action = getattr(self, "_run_registration_action", None)
        if run_action is None:
            return
        running = getattr(self, "_registration_running", False)
        count = len(self._project_dock.slides())
        ready = count >= 2
        run_action.setEnabled(ready and not running)
        if not ready:
            reason = (
                "Load a slide folder first (Ctrl+O): registration needs at least 2 slides."
                if count == 0
                else "Registration needs at least 2 slides; only 1 is loaded."
            )
            run_action.setToolTip(reason)
            run_action.setStatusTip(reason)
        else:
            run_action.setToolTip("Start registration (Ctrl+R, F5)")
            run_action.setStatusTip("Start registration (Ctrl+R, F5)")

    def _set_registration_running(self, running: bool) -> None:
        self._registration_running = running
        for action in getattr(self, "_registration_run_actions", []):
            action.setEnabled(not running)
        panel = getattr(self, "_welcome_panel", None)
        if panel is not None:
            panel.guided_button.setEnabled(not running)
        self._update_run_availability()
        cancel_action = getattr(self, "_cancel_registration_action", None)
        if cancel_action is not None:
            cancel_action.setEnabled(running)

    def reset_layout(self) -> None:
        """Reset splitters to default sizes."""
        self._top_splitter.setSizes(self._default_top_splitter_sizes())
        self._outer_splitter.setSizes(self._default_outer_splitter_sizes())

        # Clear persisted state so next launch also uses defaults
        clear_splitter_state(_KEY_TOP_SPLITTER)
        clear_splitter_state(_KEY_OUTER_SPLITTER)
        logger.info("Layout reset to defaults")
        self._status_bar.showMessage("Layout reset to defaults", 3000)

    def toggle_left_sidebar(self) -> None:
        """Collapse or restore the left sidebar."""
        sizes = self._top_splitter.sizes()
        if sizes[0] > LEFT_SIDEBAR_MIN:
            collapse_panel(self._top_splitter, 0, LEFT_SIDEBAR_MIN)
        else:
            old_size = sizes[0]
            sizes[0] = LEFT_SIDEBAR_INIT
            sizes[1] = max(CANVAS_MIN_W, sizes[1] - (LEFT_SIDEBAR_INIT - old_size))
            self._top_splitter.setSizes(self._normalize_top_splitter_sizes(sizes))
        self._sync_sidebar_toggle_actions()

    def toggle_right_sidebar(self) -> None:
        """Collapse or restore the right sidebar."""
        sizes = self._top_splitter.sizes()
        if sizes[2] > RIGHT_SIDEBAR_MIN:
            collapse_panel(self._top_splitter, 2, RIGHT_SIDEBAR_MIN)
        else:
            old_size = sizes[2]
            sizes[2] = RIGHT_SIDEBAR_INIT
            sizes[1] = max(CANVAS_MIN_W, sizes[1] - (RIGHT_SIDEBAR_INIT - old_size))
            self._top_splitter.setSizes(self._normalize_top_splitter_sizes(sizes))
        self._sync_sidebar_toggle_actions()

    def _sync_sidebar_toggle_actions(self) -> None:
        sizes = self._top_splitter.sizes()
        left_visible = sizes[0] > LEFT_SIDEBAR_MIN
        right_visible = sizes[2] > RIGHT_SIDEBAR_MIN
        left_action = getattr(self, "_toggle_left_action", None)
        if left_action is not None:
            left_action.setChecked(left_visible)
        right_action = getattr(self, "_toggle_right_action", None)
        if right_action is not None:
            right_action.setChecked(right_visible)
        focus_action = getattr(self, "_focus_mode_action", None)
        if focus_action is not None:
            old_state = focus_action.blockSignals(True)
            focus_action.setChecked(self._focus_mode_active)
            focus_action.blockSignals(old_state)

    def expand_center(self) -> None:
        """Backward-compatible alias for enabling focus mode."""
        self.toggle_focus_mode(True)

    def toggle_focus_mode(self, enabled: bool) -> None:
        """Toggle focus mode by collapsing/restoring sidebars."""
        if enabled and not self._focus_mode_active:
            self._focus_mode_restore_sizes = self._top_splitter.sizes()
            total = sum(self._focus_mode_restore_sizes)
            center = total - LEFT_SIDEBAR_MIN - RIGHT_SIDEBAR_MIN
            self._top_splitter.setSizes(
                self._normalize_top_splitter_sizes(
                    [LEFT_SIDEBAR_MIN, center, RIGHT_SIDEBAR_MIN]
                )
            )
            self._focus_mode_active = True
            logger.debug("Focus mode enabled")
        elif not enabled and self._focus_mode_active:
            restore = self._focus_mode_restore_sizes
            if restore and len(restore) == 3:
                self._top_splitter.setSizes(self._normalize_top_splitter_sizes(restore))
            self._focus_mode_active = False
            logger.debug("Focus mode disabled")
        self._sync_sidebar_toggle_actions()

    def fit_to_content(self) -> None:
        """Resize timeline and reset the viewer to fit loaded layers."""
        self._outer_splitter.setSizes(self._default_outer_splitter_sizes())
        if self._viewer is not None:
            reset_fn = getattr(self._viewer, "reset_view", None)
            if callable(reset_fn):
                reset_fn()

    def _open_repo_document(
        self, relative_name: str, title: str, log_label: str
    ) -> None:
        """Open a repository document in the default browser with a unified fallback."""
        main_window_documents.open_repo_document(self, relative_name, title, log_label)

    def _open_user_manual(self) -> None:
        """Open the HTML manual in the default browser."""
        main_window_documents.open_user_manual(self)

    def _open_tutorial(self) -> None:
        """Open the HTML tutorial in the default browser."""
        main_window_documents.open_tutorial(self)

    def _open_quick_start(self) -> None:
        """Open the quick start guide in default browser."""
        main_window_documents.open_quick_start(self)

    def _report_issue(self) -> None:
        """Open GitHub issue page."""
        main_window_documents.report_issue(self)

    def _show_about(self) -> None:
        """Show About dialog."""
        main_window_documents.show_about(self)

    def dragEnterEvent(self, event: QtGui.QDragEnterEvent) -> None:
        """Accept drag events containing file URLs."""
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self._set_drop_overlay_visible(True)
            logger.debug("Drag enter accepted")

    def dragLeaveEvent(self, event: QtGui.QDragLeaveEvent) -> None:
        self._set_drop_overlay_visible(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QtGui.QDropEvent) -> None:
        """Handle dropped files/folders."""
        self._set_drop_overlay_visible(False)
        for url in event.mimeData().urls():
            path = Path(url.toLocalFile())
            if path.is_dir():
                logger.info("Dropped folder: %s", path)
                self._load_slides_from_folder(path)
                break  # Only process first folder
            elif path.is_file():
                # Check if it's a config file
                if path.suffix.lower() == ".json":
                    logger.info("Dropped config file: %s", path)
                    self._load_config_from_path(path)
                    break
        event.acceptProposedAction()

    def _load_slides_from_folder(self, folder: Path) -> None:
        """Load slides from a folder path."""
        self._set_workflow_step("Load")
        overlay = LoadingOverlay(self, f"Scanning {folder.name}…")
        overlay.set_stage("Scan")
        overlay.set_progress(5)
        overlay.show()
        QtWidgets.QApplication.processEvents()
        try:
            slides = scan_slide_folder(folder)
            overlay.set_progress(30)
            if slides:
                self._current_slide_folder = folder
                self._project_dock.set_slides(slides)
                self._add_to_recent_folders(str(folder))
                self._set_workflow_step("Configure")

                # Update reference slide list in properties dock
                display_names = slide_display_names(slides)
                slide_names = [display_names[s] for s in slides]
                self._properties_dock.update_reference_slide_list(slide_names)

                # Update slide preview dock with real thumbnails (parallel loading)
                overlay.set_stage("Thumbnail")
                overlay.set_message(f"Generating thumbnails for {len(slides)} slides…")
                QtWidgets.QApplication.processEvents()
                self._slide_preview_dock.clear()
                self._load_thumbnails_parallel(slides, overlay)
                overlay.set_progress(100)

                # Auto-load associated config if one was linked to this folder.
                linked_cfg = self._get_recent_folder_config(folder)
                if linked_cfg and linked_cfg.exists():
                    self._load_config_from_path(linked_cfg)

                logger.info("Loaded %d slides from %s", len(slides), folder.name)
                self._status_bar.showMessage(
                    f"Loaded {len(slides)} slides from {folder.name}"
                )
                self._update_left_tab_titles()
            else:
                QtWidgets.QMessageBox.warning(
                    self,
                    "No Slides Found",
                    f"No supported slide images found in {folder.name}",
                )
        except Exception as e:
            logger.exception("Failed to load slides from %s", folder)
            QtWidgets.QMessageBox.critical(
                self, "Error", f"Failed to load slides from {folder.name}:\n{str(e)}"
            )
        finally:
            overlay.dismiss()

    def _load_thumbnails_parallel(
        self, slides: list[Path], overlay: LoadingOverlay | None = None
    ) -> None:
        """Load thumbnails in parallel using thread pool.

        Parameters
        ----------
        slides : list[Path]
            List of slide file paths to generate thumbnails for
        overlay : LoadingOverlay | None
            Optional overlay to update with progress messages
        """
        import concurrent.futures

        from valis_workstation.services.thumbnail_generator import generate_thumbnail

        total_slides = len(slides)
        completed = 0
        started_at = time.time()

        # Update status bar
        self._status_bar.showMessage(f"Generating thumbnails: 0/{total_slides}")

        thumbnail_size = QtCore.QSettings("VALIS", "Workstation").value(
            "ui/default_thumbnail_size", 512, type=int
        )

        display_names = slide_display_names(slides)

        def generate_and_update(
            slide_path: Path,
        ) -> tuple[str, QtGui.QPixmap | None, dict]:
            """Generate thumbnail and return results."""
            try:
                thumbnail, metadata = generate_thumbnail(
                    slide_path, max_size=thumbnail_size
                )
                return display_names[slide_path], thumbnail, metadata
            except Exception as e:
                logger.warning(
                    "Failed to generate thumbnail for %s: %s", slide_path.name, e
                )
                return display_names[slide_path], None, {"file_path": str(slide_path)}

        # Use ThreadPoolExecutor with limited workers to avoid overwhelming disk I/O
        settings = QtCore.QSettings("VALIS", "Workstation")
        configured_workers = settings.value(
            "performance/parallel_workers", 4, type=int
        )
        max_workers = min(configured_workers, total_slides)

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all tasks
            future_to_slide = {
                executor.submit(generate_and_update, slide): slide for slide in slides
            }

            # Process results as they complete
            for future in concurrent.futures.as_completed(future_to_slide):
                slide_name, thumbnail, metadata = future.result()

                # Add to preview dock
                self._slide_preview_dock.add_slide(slide_name, thumbnail, metadata)

                # Update progress
                completed += 1
                msg = f"Generating thumbnails: {completed}/{total_slides}"
                self._status_bar.showMessage(msg)
                if overlay is not None:
                    overlay.set_stage("Thumbnail")
                    overlay.set_message(msg)
                    overlay.set_progress(completed, total_slides)
                    elapsed = max(0.001, time.time() - started_at)
                    rate = completed / elapsed
                    remaining = (total_slides - completed) / rate if rate > 0 else None
                    overlay.set_eta_seconds(remaining)

                # Process events to keep UI responsive
                QtWidgets.QApplication.processEvents()

        from valis_workstation.utils.performance import get_performance_monitor

        get_performance_monitor().track_slides_loaded(
            completed, time.time() - started_at
        )

        logger.info("Generated %d/%d thumbnails", completed, total_slides)

    def _add_to_recent_folders(self, folder_path: str) -> None:
        """Add folder to recent folders list."""
        settings = QtCore.QSettings("VALIS", "Workstation")
        recent = settings.value(SettingsKeys.RECENT_FOLDERS, [])

        if not isinstance(recent, list):
            recent = []

        # Remove if already exists
        if folder_path in recent:
            recent.remove(folder_path)

        # Add to front
        recent.insert(0, folder_path)

        max_recent = settings.value(SettingsKeys.UI_RECENT_FILES_COUNT, 10, type=int)
        max_recent = max(5, min(20, max_recent))
        recent = recent[:max_recent]

        settings.setValue(SettingsKeys.RECENT_FOLDERS, recent)
        self._update_recent_folders_menu()
        logger.debug("Added %s to recent folders", folder_path)

    def _save_recent_folder_config(self, folder: Path, config_path: Path) -> None:
        settings = QtCore.QSettings("VALIS", "Workstation")
        raw = settings.value(SettingsKeys.RECENT_FOLDER_CONFIGS, "{}")
        try:
            mapping = json.loads(raw) if isinstance(raw, str) else dict(raw)
        except Exception:
            mapping = {}
        mapping[str(folder)] = str(config_path)
        settings.setValue(SettingsKeys.RECENT_FOLDER_CONFIGS, json.dumps(mapping))

    def _get_recent_folder_config(self, folder: Path) -> Path | None:
        settings = QtCore.QSettings("VALIS", "Workstation")
        raw = settings.value(SettingsKeys.RECENT_FOLDER_CONFIGS, "{}")
        try:
            mapping = json.loads(raw) if isinstance(raw, str) else dict(raw)
        except Exception:
            mapping = {}
        path = mapping.get(str(folder))
        return Path(path) if path else None

    def _open_most_recent_folder(self) -> None:
        settings = QtCore.QSettings("VALIS", "Workstation")
        recent = settings.value(SettingsKeys.RECENT_FOLDERS, [])
        if not isinstance(recent, list) or not recent:
            QtWidgets.QMessageBox.information(
                self,
                "Open Recent",
                "No recent folders available.",
            )
            return
        path = Path(recent[0])
        if not path.exists():
            QtWidgets.QMessageBox.warning(
                self,
                "Open Recent",
                f"Most recent folder no longer exists:\n{path}",
            )
            return
        self._load_slides_from_folder(path)

    def _open_recent_with_config(self, folder: Path) -> None:
        # `_load_slides_from_folder` already auto-loads linked configs.
        self._load_slides_from_folder(folder)

    def _update_recent_folders_menu(self) -> None:
        """Update the recent folders menu."""
        self._recent_menu.clear()
        settings = QtCore.QSettings("VALIS", "Workstation")
        recent = settings.value(SettingsKeys.RECENT_FOLDERS, [])

        if not isinstance(recent, list):
            recent = []

        max_recent = settings.value(SettingsKeys.UI_RECENT_FILES_COUNT, 10, type=int)
        max_recent = max(5, min(20, max_recent))
        recent = recent[:max_recent]
        settings.setValue(SettingsKeys.RECENT_FOLDERS, recent)

        if not recent:
            action = self._recent_menu.addAction("(No recent folders)")
            action.setEnabled(False)
        else:
            for idx, folder_path in enumerate(recent):
                path = Path(folder_path)
                exists = path.exists()
                label = path.name if exists else f"[missing] {path.name}"
                action = self._recent_menu.addAction(label)
                action.setToolTip(folder_path)
                action.setEnabled(exists)
                if idx < 9:
                    action.setShortcut(QtGui.QKeySequence(f"Ctrl+{idx + 1}"))
                action.triggered.connect(
                    lambda checked=False, p=path: self._load_slides_from_folder(p)
                )
                cfg = self._get_recent_folder_config(path)
                if cfg is not None:
                    cfg_action = self._recent_menu.addAction(
                        f"  -> Open with config ({cfg.name})"
                    )
                    cfg_action.setEnabled(exists and cfg.exists())
                    cfg_action.setToolTip(f"Folder: {folder_path}\nConfig: {cfg}")
                    cfg_action.triggered.connect(
                        lambda checked=False, p=path: self._open_recent_with_config(p)
                    )

    def _save_configuration(self) -> None:
        """Save current configuration to JSON file."""
        file_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Save Configuration",
            str(self._repo_root / "configs"),
            "JSON Files (*.json)",
        )

        if not file_path:
            return

        try:
            import dataclasses
            import json

            config = self._properties_dock.config()
            config_dict = dataclasses.asdict(config)

            with open(file_path, "w") as f:
                json.dump(config_dict, f, indent=2)

            self._last_loaded_config_path = Path(file_path)
            if self._current_slide_folder is not None:
                self._save_recent_folder_config(
                    self._current_slide_folder, Path(file_path)
                )

            logger.info("Saved configuration to %s", file_path)
            self._status_bar.showMessage(
                f"Configuration saved to {Path(file_path).name}", 3000
            )
        except Exception as e:
            logger.exception("Failed to save configuration")
            QtWidgets.QMessageBox.critical(
                self, "Save Error", f"Failed to save configuration:\n{e}"
            )

    def _load_configuration(self) -> None:
        """Load configuration from JSON file."""
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            "Load Configuration",
            str(self._repo_root / "configs"),
            "JSON Files (*.json)",
        )

        if not file_path:
            return

        self._load_config_from_path(Path(file_path))

    def _load_config_from_path(self, file_path: Path) -> None:
        """Load configuration from a JSON file and populate the dock."""
        try:
            import json

            with open(file_path, "r") as f:
                config_dict = json.load(f)

            # Build a Config from the dict, falling back to defaults for
            # any keys that are missing (e.g. older config files).
            cfg, problems = Config.from_dict(config_dict)
            if problems:
                logger.warning("Config %s: %s", file_path, "; ".join(problems))

            self._properties_dock.set_config(cfg)
            self._last_loaded_config_path = file_path
            if self._current_slide_folder is not None:
                self._save_recent_folder_config(self._current_slide_folder, file_path)

            logger.info("Loaded configuration from %s", file_path)
            note = f" ({len(problems)} setting(s) ignored)" if problems else ""
            self._status_bar.showMessage(
                f"Configuration loaded from {file_path.name}{note}", 5000
            )
        except Exception as e:
            logger.exception("Failed to load configuration")
            QtWidgets.QMessageBox.critical(
                self, "Load Error", f"Failed to load configuration:\n{e}"
            )

    def _show_save_options(self) -> None:
        """Show save-options dialog and copy results into the Properties dock."""
        dock = self._properties_dock
        current_options = {
            "pyramid_levels": dock._pyramid_levels_spin.value() if hasattr(dock, "_pyramid_levels_spin") else 4,
            "compression": dock._compression_level_spin.value() if hasattr(dock, "_compression_level_spin") else 1,
            "tile_size": dock._tile_size_spin.value() if hasattr(dock, "_tile_size_spin") else 512,
            "quality": dock._image_quality_spin.value() if hasattr(dock, "_image_quality_spin") else 95,
            "format": dock._format_combo.currentText() if hasattr(dock, "_format_combo") else "OME-TIFF",
            "write_pyramid": dock._write_pyramid_check.isChecked() if hasattr(dock, "_write_pyramid_check") else True,
        }
        dialog = SaveOptionsDialog(self, initial_options=current_options)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            options = dialog.get_options()
            logger.info("Save options configured: %s", options)

            # Push values into the Properties dock so they flow into Config
            dock = self._properties_dock
            if "pyramid_levels" in options:
                dock._pyramid_levels_spin.setValue(int(options["pyramid_levels"]))
            if "compression" in options:
                dock._compression_level_spin.setValue(int(options["compression"]))
            if "tile_size" in options:
                dock._tile_size_spin.setValue(int(options["tile_size"]))
            if "quality" in options:
                dock._image_quality_spin.setValue(int(options["quality"]))
            if "format" in options:
                dock._format_combo.setCurrentText(str(options["format"]))
            if "write_pyramid" in options:
                dock._write_pyramid_check.setChecked(bool(options["write_pyramid"]))

            # Ensure the Output Settings group is visible
            dock._output_group.setChecked(True)

            self._status_bar.showMessage("Output settings updated", 5000)

    def _merge_slides(self) -> None:
        """Show merge slides dialog for creating multi-channel images."""
        if not self._last_result or "registrar" not in self._last_result:
            QtWidgets.QMessageBox.warning(
                self,
                "Merge Slides",
                "No registered slides available. Please run registration first.",
            )
            return

        if self._merge_thread is not None:
            QtWidgets.QMessageBox.information(
                self,
                "Merge Slides",
                "A merge is already running. Please wait for it to finish.",
            )
            return

        # Get list of slide names from the registrar
        registrar = self._last_result["registrar"]
        slide_names = [slide.name for slide in registrar.slide_dict.values()]

        if len(slide_names) < 2:
            QtWidgets.QMessageBox.warning(
                self, "Merge Slides", "Need at least 2 registered slides to merge."
            )
            return

        dialog = MergeSlidesDialog(
            slide_names,
            self,
            output_dir=self._last_result.get("output_dir"),
        )
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            merge_config = dialog.get_merge_config()
            logger.info("Merge configuration: %s", merge_config)

            if not merge_config["channels"]:
                QtWidgets.QMessageBox.warning(
                    self, "Merge Slides", "No channels selected for merging."
                )
                return

            # Get output directory and save config
            output_dir = Path(self._last_result["output_dir"])
            config = self._properties_dock.config()
            save_config = {
                "pyramid_levels": config.pyramid_levels,
                "compression_level": config.compression_level,
                "tile_size": config.tile_size,
                "image_quality": config.image_quality,
            }

            self._start_merge(registrar, merge_config, output_dir, save_config)

    def _start_merge(
        self, registrar, merge_config: dict, output_dir: Path, save_config: dict
    ) -> None:
        """Run the merge in a background thread with a cancellable progress box."""
        count = len(merge_config["channels"])
        self._merge_channel_count = count
        self._status_bar.showMessage(f"Merging {count} channels...", 0)

        progress = QtWidgets.QProgressDialog(
            f"Merging {count} channels...", "Cancel", 0, 100, self
        )
        progress.setObjectName("mergeProgressDialog")
        progress.setAccessibleName("Merge progress")
        progress.setWindowTitle("Merge Slides")
        progress.setMinimumDuration(0)
        progress.setMinimumWidth(360)
        # Reaching 100% must not hide the box before the result is reported.
        progress.setAutoClose(False)
        progress.setAutoReset(False)
        progress.setValue(0)
        progress.canceled.connect(self._cancel_merge)
        self._merge_progress = progress

        thread = QtCore.QThread(self)
        worker = MergeWorker(registrar, merge_config, output_dir, save_config)
        worker.moveToThread(thread)
        self._merge_thread = thread
        self._merge_worker = worker

        # Bound methods of this window, so Qt delivers them in the GUI thread.
        worker.progress.connect(self._on_merge_progress)
        for signal in (worker.finished, worker.failed, worker.cancelled):
            signal.connect(thread.quit)
        worker.finished.connect(self._on_merge_finished)
        worker.failed.connect(self._on_merge_failed)
        worker.cancelled.connect(self._on_merge_cancelled)
        thread.finished.connect(self._cleanup_merge)
        thread.started.connect(worker.run)
        thread.start()

    @QtCore.Slot()
    def _cancel_merge(self) -> None:
        if self._merge_worker is None:
            return
        logger.info("User requested merge cancellation")
        self._merge_worker.cancel()
        self._status_bar.showMessage(
            "Cancelling merge - waiting for the current step to finish...", 0
        )

    @QtCore.Slot(int)
    def _on_merge_progress(self, value: int) -> None:
        progress = self._merge_progress
        if progress is not None and not progress.wasCanceled():
            progress.setValue(value)

    def _close_merge_progress(self) -> None:
        progress, self._merge_progress = self._merge_progress, None
        if progress is not None:
            progress.blockSignals(True)  # closing the box is not a cancel request
            progress.close()
            progress.deleteLater()

    @QtCore.Slot(str)
    def _on_merge_finished(self, result_path: str) -> None:
        logger.info("Merge completed: %s", result_path)
        self._close_merge_progress()
        if self._closing:
            return
        self._status_bar.showMessage("Slides merged successfully", 5000)
        QtWidgets.QMessageBox.information(
            self,
            "Merge Complete",
            f"Successfully merged {self._merge_channel_count} channels.\n\n"
            f"Output: {result_path}",
        )

    @QtCore.Slot(str)
    def _on_merge_failed(self, message: str) -> None:
        logger.error("Merge failed: %s", message)
        self._close_merge_progress()
        if self._closing:
            return
        self._status_bar.showMessage("Merge failed", 5000)
        QtWidgets.QMessageBox.critical(
            self, "Merge Failed", f"Failed to merge slides:\n{message}"
        )

    @QtCore.Slot()
    def _on_merge_cancelled(self) -> None:
        self._close_merge_progress()
        if self._closing:
            return
        self._status_bar.showMessage("Merge cancelled", 5000)

    @QtCore.Slot()
    def _cleanup_merge(self) -> None:
        thread, self._merge_thread = self._merge_thread, None
        if thread is not None:
            thread.wait()
            thread.deleteLater()
        # Python owns the worker: dropping it here, once its thread has ended,
        # is the only delete. A deleteLater() as well would free it twice.
        self._merge_worker = None

    def _export_roi_crop(self) -> None:
        """Show ROI export dialog and process the crop across all registered slides."""
        if not self._last_result or "registrar" not in self._last_result:
            QtWidgets.QMessageBox.warning(
                self, "Export ROI", "No registered slides available."
            )
            return

        dialog = ROIExportDialog(self)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            options = dialog.get_options()
            bbox = options["bbox"]  # (x, y, w, h)
            fmt = options["format"]
            reopen = options["reopen"]

            # Request directory to save crops to
            out_dir = QtWidgets.QFileDialog.getExistingDirectory(
                self, "Select Directory for ROI Crops", str(Path.home())
            )
            if not out_dir:
                return

            out_path = Path(out_dir)

            registrar = self._last_result["registrar"]
            from valis import warp_tools

            self._status_bar.showMessage("Extracting ROIs...")
            QtWidgets.QApplication.processEvents()
            try:
                # Provide a visible progress
                progress = QtWidgets.QProgressDialog(
                    "Exporting ROIs...", "Cancel", 0, len(registrar.slide_dict), self
                )
                progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)

                # Map standard formats
                ext = ".tiff"
                if fmt == ImageFormats.OME_TIFF:
                    ext = ".ome.tiff"
                elif fmt == ImageFormats.PNG:
                    ext = ".png"

                def _on_progress(idx: int, slide_name: str) -> None:
                    progress.setValue(idx)
                    progress.setLabelText(f"Exporting ROI for {slide_name}...")

                roi_result = export_roi_crops(
                    registrar.slide_dict,
                    bbox,
                    out_path,
                    ext,
                    warp_tools.save_img,
                    on_progress=_on_progress,
                    is_cancelled=progress.wasCanceled,
                )
                new_slide_files = roi_result.files
                progress.setValue(len(registrar.slide_dict))

                msg = roi_result.summary() + f"\n\nFolder: {out_path}"
                if roi_result.failed or roi_result.cancelled or not new_slide_files:
                    QtWidgets.QMessageBox.warning(self, "ROI Export", msg)
                else:
                    QtWidgets.QMessageBox.information(self, "ROI Export", msg)

                if (
                    reopen
                    and new_slide_files
                    and self._napari_available
                    and self._viewer
                ):
                    for sf in new_slide_files:
                        self._viewer.open(sf)

            except Exception as e:
                logger.exception("Failed to export ROI")
                QtWidgets.QMessageBox.critical(self, "Export Failed", str(e))

            self._status_bar.showMessage("ROI Export finished", 5000)

    def _export_session_bundle(self) -> None:
        """Export config + logs + diagnostics summary into a zip bundle."""
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = str(self._repo_root / "logs" / f"session_bundle_{ts}.zip")
        out_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Export Session Bundle",
            default_name,
            "ZIP Files (*.zip)",
        )
        if not out_path:
            return

        try:
            cfg = self._properties_dock.config()
            payload = {
                "timestamp": ts,
                "config": cfg.__dict__,
                "current_slide_folder": str(self._current_slide_folder)
                if self._current_slide_folder
                else None,
                "last_result": self._last_result,
            }
            with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr(
                    "session_summary.json", json.dumps(payload, indent=2, default=str)
                )
                log_file = self._repo_root / "logs" / "valis_workstation.log"
                if log_file.exists():
                    zf.write(log_file, arcname="valis_workstation.log")
            QtWidgets.QMessageBox.information(
                self, "Export", f"Session bundle exported to:\n{out_path}"
            )
        except Exception as exc:
            logger.exception("Failed to export session bundle")
            QtWidgets.QMessageBox.critical(self, "Export Failed", str(exc))

    def _show_diagnostics(self) -> None:
        dialog = DiagnosticsDialog(self._repo_root, self._last_result, self)
        dialog.exec()

    def _show_performance_stats(self) -> None:
        """Show the performance statistics dialog."""
        from valis_workstation.ui.dialogs.performance_stats_dialog import (
            PerformanceStatsDialog,
        )

        dialog = PerformanceStatsDialog(self)
        dialog.exec()

        logger.info("Performance statistics dialog opened")

    def _show_preferences(self) -> None:
        """Show the preferences dialog."""
        from valis_workstation.ui.dialogs.preferences_dialog import PreferencesDialog

        dialog = PreferencesDialog(self)
        dialog.preferences_changed.connect(self._on_preferences_changed)
        dialog.exec()

        logger.info("Preferences dialog opened")

    def _on_preferences_changed(self) -> None:
        """Handle preferences changes."""
        logger.info("Preferences changed - some settings require application restart")

        # "High contrast mode" is one of the few Preferences fields that
        # doesn't need a restart: re-apply the stylesheet right away, the
        # same way ui/show_tooltips and performance/monitoring_enabled
        # already take effect on their very next use rather than at
        # relaunch. A no-op (byte-identical stylesheet) when the setting
        # didn't change, so this is safe to call unconditionally.
        apply_theme(base_stylesheet(self._repo_root))

        QtWidgets.QMessageBox.information(
            self,
            "Preferences Saved",
            "Some preference changes require restarting the application to take effect.",
        )

    def schedule_quick_tutorial(self, delay_ms: int = 100) -> None:
        """Schedule opening the non-modal quick tutorial after startup."""
        if self._closing:
            return
        self._quick_tutorial_timer.start(delay_ms)

    def _show_quick_tutorial(self) -> None:
        """Show the in-app quick tutorial wizard (non-modal)."""
        if self._closing:
            return
        from valis_workstation.ui.dialogs.quick_tutorial_dialog import (
            QuickTutorialDialog,
        )

        if not hasattr(self, "_quick_tutorial_dialog") or self._quick_tutorial_dialog is None:
            self._quick_tutorial_dialog = QuickTutorialDialog(self)

        self._quick_tutorial_dialog.show()
        self._quick_tutorial_dialog.raise_()
        self._quick_tutorial_dialog.activateWindow()
        logger.info("Quick tutorial dialog opened (non-modal)")

    # ── Public dock properties ────────────────────────────────────────

    @property
    def slide_preview_dock(self) -> SlidePreviewDock:
        """Public access to the slide preview dock widget."""
        return self._slide_preview_dock

    @property
    def project_dock(self) -> ProjectDock:
        """Public access to the project dock widget."""
        return self._project_dock

    @property
    def properties_dock(self) -> PropertiesDock:
        """Public access to the properties dock widget."""
        return self._properties_dock

    @property
    def status_dock(self) -> StatusDock:
        """Public access to the pipeline status dock widget."""
        return self._status_dock

    @property
    def layer_controls_dock(self) -> LayerControlsDock | None:
        """Public access to the layer controls dock widget, or None."""
        return self._layer_controls_dock

    @property
    def welcome_panel(self) -> WelcomePanel | None:
        """Public access to the central welcome panel widget, or None."""
        return getattr(self, "_welcome_panel", None)


