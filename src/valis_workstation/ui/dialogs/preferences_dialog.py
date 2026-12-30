"""
User preferences dialog for configuring application settings.

Allows configuration of:
- Cache settings (directory, max size)
- Performance settings (parallel workers, tile size)
- UI preferences

Settings are persisted using QSettings.

Author: VALIS Workstation Team
Date: 2026-01-11
"""

import logging
import os
from pathlib import Path

from PySide6 import QtCore, QtWidgets

from valis_workstation.ui.form_layout_utils import add_form_spacer

logger = logging.getLogger(__name__)


class PreferencesDialog(QtWidgets.QDialog):
    """Dialog for editing application preferences."""

    # Signal emitted when preferences change
    preferences_changed = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("preferencesDialog")
        self.setAccessibleName("Preferences Dialog")
        self.setWindowTitle("Preferences")
        self.resize(500, 400)

        self._settings = QtCore.QSettings("VALIS", "Workstation")

        self._setup_ui()
        self._load_settings()

    def _setup_ui(self):
        """Setup the user interface."""
        layout = QtWidgets.QVBoxLayout(self)

        # Create tab widget for different preference categories
        tabs = QtWidgets.QTabWidget()
        tabs.setObjectName("preferencesTabs")
        tabs.setAccessibleName("Preferences Categories")
        self._tabs = tabs

        # Cache tab
        cache_widget = self._create_cache_tab()
        tabs.addTab(cache_widget, "Cache")

        # Performance tab
        perf_widget = self._create_performance_tab()
        tabs.addTab(perf_widget, "Performance")

        # UI tab
        ui_widget = self._create_ui_tab()
        tabs.addTab(ui_widget, "User Interface")

        layout.addWidget(tabs)

        # Buttons
        button_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok
            | QtWidgets.QDialogButtonBox.StandardButton.Cancel
            | QtWidgets.QDialogButtonBox.StandardButton.RestoreDefaults
        )

        button_box.accepted.connect(self._save_and_accept)
        button_box.rejected.connect(self.reject)
        button_box.button(
            QtWidgets.QDialogButtonBox.StandardButton.RestoreDefaults
        ).clicked.connect(self._restore_defaults)

        layout.addWidget(button_box)
        self._button_box = button_box
        self._apply_accessibility()

    def _apply_accessibility(self):
        """Add accessible names, tooltips and hand cursors to the controls."""
        Std = QtWidgets.QDialogButtonBox.StandardButton
        specs = [
            (self._cache_dir_edit, "Cache directory",
             "Folder where thumbnails are cached. Leave empty to use ~/.valis_cache."),
            (self._browse_cache_btn, "Browse for cache directory",
             "Choose the cache folder in a file browser."),
            (self._max_thumb_cache_spin, "Maximum thumbnail cache size",
             "Upper limit for the on-disk thumbnail cache, in megabytes."),
            (self._persist_cache_check, "Keep cache between sessions",
             "Keep cached thumbnails on disk when the application closes."),
            (self._parallel_workers_spin, "Parallel thumbnail workers",
             "Number of thumbnails generated at once. More is faster but uses more memory."),
            (self._perf_monitoring_check, "Enable performance monitoring",
             "Record load times and cache statistics for the Performance Stats dialog."),
            (self._auto_refresh_spin, "Statistics auto-refresh interval",
             "How often the Performance Stats dialog refreshes, in seconds."),
            (self._show_tooltips_check, "Show tooltips",
             "Show hover help text throughout the application."),
            (self._show_statusbar_check, "Show status bar",
             "Show the status bar at the bottom of the main window."),
            (self._confirm_close_check, "Confirm before closing",
             "Ask for confirmation before the main window closes."),
            (self._recent_files_spin, "Recent files to remember",
             "How many recently opened items are listed in the File menu."),
            (self._default_thumb_size_spin, "Default thumbnail size",
             "Default thumbnail edge length in pixels."),
            (self._high_contrast_check, "High contrast mode", None),
            (self._reduced_motion_check, "Reduce motion", None),
        ]
        # Configure explicit object names across form controls
        self._cache_dir_edit.setObjectName("prefCacheDirEdit")
        self._browse_cache_btn.setObjectName("prefBrowseCacheBtn")
        self._max_thumb_cache_spin.setObjectName("prefMaxThumbCacheSpin")
        self._persist_cache_check.setObjectName("prefPersistCacheCheck")
        self._parallel_workers_spin.setObjectName("prefParallelWorkersSpin")
        self._perf_monitoring_check.setObjectName("prefPerfMonitoringCheck")
        self._auto_refresh_spin.setObjectName("prefAutoRefreshSpin")
        self._show_tooltips_check.setObjectName("prefShowTooltipsCheck")
        self._show_statusbar_check.setObjectName("prefShowStatusbarCheck")
        self._confirm_close_check.setObjectName("prefConfirmCloseCheck")
        self._recent_files_spin.setObjectName("prefRecentFilesSpin")
        self._default_thumb_size_spin.setObjectName("prefDefaultThumbSizeSpin")
        self._high_contrast_check.setObjectName("prefHighContrastCheck")
        self._reduced_motion_check.setObjectName("prefReducedMotionCheck")
        self._button_box.setObjectName("prefButtonBox")
        ok_btn = self._button_box.button(Std.Ok)
        if ok_btn:
            ok_btn.setObjectName("prefOkBtn")
        cancel_btn = self._button_box.button(Std.Cancel)
        if cancel_btn:
            cancel_btn.setObjectName("prefCancelBtn")
        restore_btn = self._button_box.button(Std.RestoreDefaults)
        if restore_btn:
            restore_btn.setObjectName("prefRestoreBtn")

        for widget, name, tip in specs:
            widget.setAccessibleName(name)
            if tip and not widget.toolTip():
                widget.setToolTip(tip)
        interactive = (
            self._browse_cache_btn, self._persist_cache_check,
            self._perf_monitoring_check, self._show_tooltips_check,
            self._show_statusbar_check, self._confirm_close_check,
            self._high_contrast_check, self._reduced_motion_check,
        )
        for widget in interactive:
            widget.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        for std in (Std.Ok, Std.Cancel, Std.RestoreDefaults):
            btn = self._button_box.button(std)
            if btn is not None:
                btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._button_box.button(Std.RestoreDefaults).setToolTip(
            "Reset every preference to its default value (asks for confirmation)."
        )

    def _create_cache_tab(self):
        """Create the cache settings tab."""
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QFormLayout(widget)

        # Thumbnail cache directory
        cache_dir_layout = QtWidgets.QHBoxLayout()
        self._cache_dir_edit = QtWidgets.QLineEdit()
        self._cache_dir_edit.setPlaceholderText("Default: ~/.valis_cache")
        cache_dir_layout.addWidget(self._cache_dir_edit)

        browse_btn = QtWidgets.QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse_cache_dir)
        self._browse_cache_btn = browse_btn
        cache_dir_layout.addWidget(browse_btn)

        layout.addRow("Cache Directory:", cache_dir_layout)

        # Max thumbnail cache size
        self._max_thumb_cache_spin = QtWidgets.QSpinBox()
        self._max_thumb_cache_spin.setRange(10, 10000)
        self._max_thumb_cache_spin.setSuffix(" MB")
        self._max_thumb_cache_spin.setValue(500)
        layout.addRow("Max Thumbnail Cache:", self._max_thumb_cache_spin)

        # Cache persistence
        self._persist_cache_check = QtWidgets.QCheckBox("Keep cache between sessions")
        self._persist_cache_check.setChecked(True)
        layout.addRow("", self._persist_cache_check)

        add_form_spacer(layout)

        # Info label
        info_label = QtWidgets.QLabel(
            "Note: Changes to cache settings require restarting the application."
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: #b4b4b4; font-style: italic;")
        layout.addRow(info_label)

        add_form_spacer(layout)

        return widget

    def _create_performance_tab(self):
        """Create the performance settings tab."""
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QFormLayout(widget)

        # Parallel thumbnail workers
        self._parallel_workers_spin = QtWidgets.QSpinBox()
        self._parallel_workers_spin.setRange(1, 16)
        self._parallel_workers_spin.setValue(4)
        layout.addRow("Parallel Thumbnail Workers:", self._parallel_workers_spin)

        # Enable performance monitoring
        self._perf_monitoring_check = QtWidgets.QCheckBox(
            "Enable performance monitoring"
        )
        self._perf_monitoring_check.setChecked(True)
        layout.addRow("", self._perf_monitoring_check)

        # Auto-refresh interval
        self._auto_refresh_spin = QtWidgets.QSpinBox()
        self._auto_refresh_spin.setRange(1, 60)
        self._auto_refresh_spin.setSuffix(" seconds")
        self._auto_refresh_spin.setValue(2)
        layout.addRow("Stats Auto-Refresh:", self._auto_refresh_spin)

        add_form_spacer(layout)

        # Info label
        info_label = QtWidgets.QLabel(
            "Higher worker counts speed up thumbnail generation but use more memory."
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: #b4b4b4; font-style: italic;")
        layout.addRow(info_label)

        add_form_spacer(layout)

        return widget

    def _create_ui_tab(self):
        """Create the UI preferences tab."""
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QFormLayout(widget)

        # Show tooltips
        self._show_tooltips_check = QtWidgets.QCheckBox("Show tooltips")
        self._show_tooltips_check.setChecked(True)
        layout.addRow("", self._show_tooltips_check)

        # Show status bar
        self._show_statusbar_check = QtWidgets.QCheckBox("Show status bar")
        self._show_statusbar_check.setChecked(True)
        layout.addRow("", self._show_statusbar_check)

        # Confirm before closing
        self._confirm_close_check = QtWidgets.QCheckBox("Confirm before closing")
        self._confirm_close_check.setChecked(False)
        layout.addRow("", self._confirm_close_check)

        # Recent files count
        self._recent_files_spin = QtWidgets.QSpinBox()
        self._recent_files_spin.setRange(5, 20)
        self._recent_files_spin.setValue(10)
        layout.addRow("Recent Files to Remember:", self._recent_files_spin)

        # Default thumbnail size
        self._default_thumb_size_spin = QtWidgets.QSpinBox()
        self._default_thumb_size_spin.setRange(128, 1024)
        self._default_thumb_size_spin.setSingleStep(64)
        self._default_thumb_size_spin.setValue(512)
        layout.addRow("Default Thumbnail Size:", self._default_thumb_size_spin)

        add_form_spacer(layout)

        # Accessibility
        self._high_contrast_check = QtWidgets.QCheckBox("High contrast mode")
        self._high_contrast_check.setChecked(False)
        self._high_contrast_check.setToolTip(
            "Use a higher-contrast colour theme with thicker focus outlines."
            " Applies immediately, no restart needed."
        )
        layout.addRow("", self._high_contrast_check)

        self._reduced_motion_check = QtWidgets.QCheckBox("Reduce motion")
        self._reduced_motion_check.setChecked(False)
        self._reduced_motion_check.setToolTip(
            "Skip or shorten UI fade/slide transitions (e.g. the splash"
            " screen and loading overlay fade-outs)."
        )
        layout.addRow("", self._reduced_motion_check)

        add_form_spacer(layout)

        return widget

    def _browse_cache_dir(self):
        """Browse for cache directory."""
        current_dir = self._cache_dir_edit.text()
        if not current_dir:
            last_dir = self._settings.value("ui/last_cache_dir_browse", str(Path.home()))
            current_dir = last_dir

        directory = QtWidgets.QFileDialog.getExistingDirectory(
            self, "Select Cache Directory", current_dir
        )

        if directory:
            self._settings.setValue("ui/last_cache_dir_browse", directory)
            self._cache_dir_edit.setText(directory)

    def _load_settings(self):
        """Load settings from QSettings."""
        # Cache settings
        cache_dir = self._settings.value("cache/directory", "")
        self._cache_dir_edit.setText(cache_dir)

        max_thumb_cache = self._settings.value("cache/max_thumbnail_mb", 500, type=int)
        self._max_thumb_cache_spin.setValue(max_thumb_cache)

        persist_cache = self._settings.value("cache/persist", True, type=bool)
        self._persist_cache_check.setChecked(persist_cache)

        # Performance settings
        parallel_workers = self._settings.value(
            "performance/parallel_workers", 4, type=int
        )
        self._parallel_workers_spin.setValue(parallel_workers)

        perf_monitoring = self._settings.value(
            "performance/monitoring_enabled", True, type=bool
        )
        self._perf_monitoring_check.setChecked(perf_monitoring)

        auto_refresh = self._settings.value(
            "performance/auto_refresh_seconds", 2, type=int
        )
        self._auto_refresh_spin.setValue(auto_refresh)

        # UI settings
        show_tooltips = self._settings.value("ui/show_tooltips", True, type=bool)
        self._show_tooltips_check.setChecked(show_tooltips)

        show_statusbar = self._settings.value("ui/show_statusbar", True, type=bool)
        self._show_statusbar_check.setChecked(show_statusbar)

        confirm_close = self._settings.value("ui/confirm_close", False, type=bool)
        self._confirm_close_check.setChecked(confirm_close)

        recent_files = self._settings.value("ui/recent_files_count", 10, type=int)
        self._recent_files_spin.setValue(recent_files)

        default_thumb_size = self._settings.value(
            "ui/default_thumbnail_size", 512, type=int
        )
        self._default_thumb_size_spin.setValue(default_thumb_size)

        high_contrast = self._settings.value("ui/high_contrast", False, type=bool)
        self._high_contrast_check.setChecked(high_contrast)

        reduced_motion = self._settings.value("ui/reduced_motion", False, type=bool)
        self._reduced_motion_check.setChecked(reduced_motion)

    def _save_and_accept(self):
        """Save settings and close dialog."""
        # Cache settings
        self._settings.setValue("cache/directory", self._cache_dir_edit.text())
        self._settings.setValue(
            "cache/max_thumbnail_mb", self._max_thumb_cache_spin.value()
        )
        self._settings.setValue("cache/persist", self._persist_cache_check.isChecked())

        # Performance settings
        self._settings.setValue(
            "performance/parallel_workers", self._parallel_workers_spin.value()
        )
        self._settings.setValue(
            "performance/monitoring_enabled", self._perf_monitoring_check.isChecked()
        )
        self._settings.setValue(
            "performance/auto_refresh_seconds", self._auto_refresh_spin.value()
        )

        # UI settings
        self._settings.setValue(
            "ui/show_tooltips", self._show_tooltips_check.isChecked()
        )
        self._settings.setValue(
            "ui/show_statusbar", self._show_statusbar_check.isChecked()
        )
        self._settings.setValue(
            "ui/confirm_close", self._confirm_close_check.isChecked()
        )
        self._settings.setValue(
            "ui/recent_files_count", self._recent_files_spin.value()
        )
        self._settings.setValue(
            "ui/default_thumbnail_size", self._default_thumb_size_spin.value()
        )
        self._settings.setValue(
            "ui/high_contrast", self._high_contrast_check.isChecked()
        )
        self._settings.setValue(
            "ui/reduced_motion", self._reduced_motion_check.isChecked()
        )

        # Sync settings to disk
        self._settings.sync()

        # Emit signal
        self.preferences_changed.emit()

        logger.info("Preferences saved")

        self.accept()

    def _restore_defaults(self):
        """Restore default settings."""
        if not (os.environ.get("QT_QPA_PLATFORM") == "offscreen" or "PYTEST_CURRENT_TEST" in os.environ):
            box = QtWidgets.QMessageBox(self)
            box.setIcon(QtWidgets.QMessageBox.Icon.Question)
            box.setWindowTitle("Restore Defaults")
            box.setText(
                "Restore default settings?\n"
                "This will reset all preferences to their default values."
            )
            restore_btn = box.addButton("Restore Defaults", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
            cancel_btn = box.addButton("Cancel", QtWidgets.QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(cancel_btn)
            box.exec()
            if box.clickedButton() != restore_btn:
                return

        # Restore defaults
        self._cache_dir_edit.setText("")
        self._max_thumb_cache_spin.setValue(500)
        self._persist_cache_check.setChecked(True)

        self._parallel_workers_spin.setValue(4)
        self._perf_monitoring_check.setChecked(True)
        self._auto_refresh_spin.setValue(2)

        self._show_tooltips_check.setChecked(True)
        self._show_statusbar_check.setChecked(True)
        self._confirm_close_check.setChecked(False)
        self._recent_files_spin.setValue(10)
        self._default_thumb_size_spin.setValue(512)
        self._high_contrast_check.setChecked(False)
        self._reduced_motion_check.setChecked(False)

        logger.info("Preferences reset to defaults")

    @property
    def tabs(self) -> QtWidgets.QTabWidget:
        """Return the preference categories tab widget."""
        return self._tabs

    @property
    def button_box(self) -> QtWidgets.QDialogButtonBox:
        """Return the dialog button box."""
        return self._button_box

    @property
    def cache_dir_edit(self) -> QtWidgets.QLineEdit:
        """Return the cache directory line edit."""
        return self._cache_dir_edit

    @property
    def browse_cache_button(self) -> QtWidgets.QPushButton:
        """Return the browse cache directory button."""
        return self._browse_cache_btn

    @property
    def max_thumb_cache_spin(self) -> QtWidgets.QSpinBox:
        """Return the maximum thumbnail cache spin box."""
        return self._max_thumb_cache_spin

    @property
    def persist_cache_check(self) -> QtWidgets.QCheckBox:
        """Return the persist cache check box."""
        return self._persist_cache_check

    @property
    def parallel_workers_spin(self) -> QtWidgets.QSpinBox:
        """Return the parallel workers spin box."""
        return self._parallel_workers_spin

    @property
    def perf_monitoring_check(self) -> QtWidgets.QCheckBox:
        """Return the performance monitoring check box."""
        return self._perf_monitoring_check

    @property
    def auto_refresh_spin(self) -> QtWidgets.QSpinBox:
        """Return the statistics auto-refresh interval spin box."""
        return self._auto_refresh_spin

    @property
    def show_tooltips_check(self) -> QtWidgets.QCheckBox:
        """Return the show tooltips check box."""
        return self._show_tooltips_check

    @property
    def show_statusbar_check(self) -> QtWidgets.QCheckBox:
        """Return the show status bar check box."""
        return self._show_statusbar_check

    @property
    def confirm_close_check(self) -> QtWidgets.QCheckBox:
        """Return the confirm close check box."""
        return self._confirm_close_check

    @property
    def recent_files_spin(self) -> QtWidgets.QSpinBox:
        """Return the recent files count spin box."""
        return self._recent_files_spin

    @property
    def default_thumb_size_spin(self) -> QtWidgets.QSpinBox:
        """Return the default thumbnail size spin box."""
        return self._default_thumb_size_spin

    @property
    def high_contrast_check(self) -> QtWidgets.QCheckBox:
        """Return the high contrast theme check box."""
        return self._high_contrast_check

    @property
    def reduced_motion_check(self) -> QtWidgets.QCheckBox:
        """Return the reduce motion check box."""
        return self._reduced_motion_check

    @property
    def ok_button(self) -> QtWidgets.QPushButton | None:
        """Return the OK button widget."""
        return self._button_box.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)

    @property
    def cancel_button(self) -> QtWidgets.QPushButton | None:
        """Return the Cancel button widget."""
        return self._button_box.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel)

    @property
    def restore_defaults_button(self) -> QtWidgets.QPushButton | None:
        """Return the Restore Defaults button widget."""
        return self._button_box.button(QtWidgets.QDialogButtonBox.StandardButton.RestoreDefaults)

    # ------------------------------------------------------------------ #
    #  Ergonomic State Queries, Setters, and Action Triggers             #
    # ------------------------------------------------------------------ #

    def cache_directory(self) -> str:
        """Return the current thumbnail cache directory path string."""
        return self._cache_dir_edit.text()

    def set_cache_directory(self, path: str) -> None:
        """Set the thumbnail cache directory path string."""
        self._cache_dir_edit.setText(path)

    def max_thumbnail_cache_mb(self) -> int:
        """Return the maximum thumbnail cache size in MB."""
        return self._max_thumb_cache_spin.value()

    def set_max_thumbnail_cache_mb(self, mb: int) -> None:
        """Set the maximum thumbnail cache size in MB."""
        self._max_thumb_cache_spin.setValue(mb)

    def is_cache_persisted(self) -> bool:
        """Return True if cache is kept between sessions."""
        return self._persist_cache_check.isChecked()

    def set_cache_persisted(self, persist: bool) -> None:
        """Set whether cache is kept between sessions."""
        self._persist_cache_check.setChecked(bool(persist))

    def parallel_workers(self) -> int:
        """Return the number of parallel thumbnail worker processes."""
        return self._parallel_workers_spin.value()

    def set_parallel_workers(self, count: int) -> None:
        """Set the number of parallel thumbnail worker processes."""
        self._parallel_workers_spin.setValue(count)

    def is_perf_monitoring_enabled(self) -> bool:
        """Return True if performance monitoring is enabled."""
        return self._perf_monitoring_check.isChecked()

    def set_perf_monitoring_enabled(self, enabled: bool) -> None:
        """Set whether performance monitoring is enabled."""
        self._perf_monitoring_check.setChecked(bool(enabled))

    def auto_refresh_seconds(self) -> int:
        """Return performance stats auto-refresh interval in seconds."""
        return self._auto_refresh_spin.value()

    def set_auto_refresh_seconds(self, seconds: int) -> None:
        """Set performance stats auto-refresh interval in seconds."""
        self._auto_refresh_spin.setValue(seconds)

    def is_show_tooltips_enabled(self) -> bool:
        """Return True if hover tooltips are enabled."""
        return self._show_tooltips_check.isChecked()

    def set_show_tooltips_enabled(self, enabled: bool) -> None:
        """Set whether hover tooltips are enabled."""
        self._show_tooltips_check.setChecked(bool(enabled))

    def is_show_statusbar_enabled(self) -> bool:
        """Return True if the main window status bar is visible."""
        return self._show_statusbar_check.isChecked()

    def set_show_statusbar_enabled(self, enabled: bool) -> None:
        """Set whether the main window status bar is visible."""
        self._show_statusbar_check.setChecked(bool(enabled))

    def is_confirm_close_enabled(self) -> bool:
        """Return True if confirmation is required before closing."""
        return self._confirm_close_check.isChecked()

    def set_confirm_close_enabled(self, enabled: bool) -> None:
        """Set whether confirmation is required before closing."""
        self._confirm_close_check.setChecked(bool(enabled))

    def recent_files_count(self) -> int:
        """Return the number of recent files to remember."""
        return self._recent_files_spin.value()

    def set_recent_files_count(self, count: int) -> None:
        """Set the number of recent files to remember."""
        self._recent_files_spin.setValue(count)

    def default_thumbnail_size(self) -> int:
        """Return the default thumbnail size in pixels."""
        return self._default_thumb_size_spin.value()

    def set_default_thumbnail_size(self, size: int) -> None:
        """Set the default thumbnail size in pixels."""
        self._default_thumb_size_spin.setValue(size)

    def is_high_contrast_enabled(self) -> bool:
        """Return True if high contrast theme is enabled."""
        return self._high_contrast_check.isChecked()

    def set_high_contrast_enabled(self, enabled: bool) -> None:
        """Set whether high contrast theme is enabled."""
        self._high_contrast_check.setChecked(bool(enabled))

    def is_reduced_motion_enabled(self) -> bool:
        """Return True if reduced motion mode is enabled."""
        return self._reduced_motion_check.isChecked()

    def set_reduced_motion_enabled(self, enabled: bool) -> None:
        """Set whether reduced motion mode is enabled."""
        self._reduced_motion_check.setChecked(bool(enabled))

    def current_category(self) -> str:
        """Return the label of the active preferences tab category."""
        return self._tabs.tabText(self._tabs.currentIndex())

    def set_category(self, name: str) -> bool:
        """Switch the active tab by category name ('Cache', 'Performance', 'User Interface')."""
        for i in range(self._tabs.count()):
            if self._tabs.tabText(i).lower() == name.lower():
                self._tabs.setCurrentIndex(i)
                return True
        return False

    def trigger_accept(self) -> None:
        """Save settings and close dialog."""
        self._save_and_accept()

    def trigger_reject(self) -> None:
        """Close dialog without saving changes."""
        self.reject()

    def trigger_restore_defaults(self) -> None:
        """Restore default preferences."""
        self._restore_defaults()
