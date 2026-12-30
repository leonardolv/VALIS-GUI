"""
Performance statistics dialog for viewing cache hit rates, memory usage, and metrics.

This dialog provides a comprehensive view of application performance including:
- Thumbnail cache statistics
- Memory usage tracking
- Load time metrics
- Cache management controls

Author: VALIS Workstation Team
Date: 2026-01-11
"""

import logging
import os

from PySide6 import QtCore, QtGui, QtWidgets

from valis_workstation.services.thumbnail_cache import get_thumbnail_cache
from valis_workstation.ui.form_layout_utils import add_form_spacer
from valis_workstation.utils.performance import get_performance_monitor

logger = logging.getLogger(__name__)


class PerformanceStatsDialog(QtWidgets.QDialog):
    """Dialog for displaying performance statistics and cache management."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("performanceStatsDialog")
        self.setAccessibleName("Performance Statistics Dialog")
        self.setWindowTitle("Performance Statistics")
        self.resize(600, 500)

        self._setup_ui()
        self._update_timer = QtCore.QTimer(self)
        self._update_timer.timeout.connect(self._update_stats)
        self._update_stats()  # Initial update

        # Auto-refresh at the configured interval (default 2 seconds)
        settings = QtCore.QSettings("VALIS", "Workstation")
        refresh_seconds = settings.value(
            "performance/auto_refresh_seconds", 2, type=int
        )
        self._update_timer.start(refresh_seconds * 1000)
        # accept()/reject() (Close button, Escape) never call closeEvent, so
        # stop the timer on `finished` too.
        self.finished.connect(lambda *_: self._update_timer.stop())

    def _setup_ui(self):
        """Setup the user interface."""
        layout = QtWidgets.QVBoxLayout(self)

        # Create tab widget for different stat categories
        tabs = QtWidgets.QTabWidget()
        tabs.setObjectName("performanceTabs")
        tabs.setAccessibleName("Performance Statistics Categories")
        self._tabs = tabs

        # Overview tab
        overview_widget = self._create_overview_tab()
        tabs.addTab(overview_widget, "Overview")

        # Thumbnail cache tab
        thumb_widget = self._create_thumbnail_tab()
        tabs.addTab(thumb_widget, "Thumbnail Cache")

        # Memory tab
        memory_widget = self._create_memory_tab()
        tabs.addTab(memory_widget, "Memory")

        layout.addWidget(tabs)

        # Buttons
        button_layout = QtWidgets.QHBoxLayout()

        self._refresh_btn = QtWidgets.QPushButton("Refresh Now")
        self._refresh_btn.setObjectName("perfRefreshBtn")
        self._refresh_btn.setAccessibleName("Refresh Performance Statistics")
        self._refresh_btn.setToolTip("Immediately refresh all performance and memory metrics")
        self._refresh_btn.setCursor(QtGui.QCursor(QtCore.Qt.PointingHandCursor))
        self._refresh_btn.clicked.connect(self._update_stats)
        button_layout.addWidget(self._refresh_btn)

        self._clear_thumb_cache_btn = QtWidgets.QPushButton("Clear Thumbnail Cache")
        self._clear_thumb_cache_btn.setObjectName("perfClearCacheBtn")
        self._clear_thumb_cache_btn.setAccessibleName("Clear Thumbnail Cache")
        self._clear_thumb_cache_btn.setToolTip("Purge all cached slide thumbnails from disk and memory")
        self._clear_thumb_cache_btn.setCursor(QtGui.QCursor(QtCore.Qt.PointingHandCursor))
        self._clear_thumb_cache_btn.clicked.connect(self._clear_thumbnail_cache)
        button_layout.addWidget(self._clear_thumb_cache_btn)

        button_layout.addStretch()

        self._close_btn = QtWidgets.QPushButton("Close")
        self._close_btn.setObjectName("perfCloseBtn")
        self._close_btn.setAccessibleName("Close Dialog")
        self._close_btn.setToolTip("Close the performance statistics dialog")
        self._close_btn.setCursor(QtGui.QCursor(QtCore.Qt.PointingHandCursor))
        self._close_btn.clicked.connect(self.accept)
        button_layout.addWidget(self._close_btn)

        layout.addLayout(button_layout)

    def _create_overview_tab(self):
        """Create the overview tab showing all key metrics."""
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QFormLayout(widget)

        # Uptime
        self._uptime_label = QtWidgets.QLabel("0s")
        layout.addRow("Uptime:", self._uptime_label)

        # Current memory
        self._current_mem_label = QtWidgets.QLabel("0 MB")
        layout.addRow("Current Memory:", self._current_mem_label)

        # Peak memory
        self._peak_mem_label = QtWidgets.QLabel("0 MB")
        layout.addRow("Peak Memory:", self._peak_mem_label)

        # Thumbnail cache hit rate
        self._thumb_hit_rate_label = QtWidgets.QLabel("0%")
        layout.addRow("Thumbnail Cache Hit Rate:", self._thumb_hit_rate_label)

        # Average thumbnail load time
        self._thumb_load_time_label = QtWidgets.QLabel("0 ms")
        layout.addRow("Avg Thumbnail Load:", self._thumb_load_time_label)

        # Slides loaded
        self._slides_count_label = QtWidgets.QLabel("0")
        layout.addRow("Slides Loaded:", self._slides_count_label)

        # Registration runs
        self._reg_count_label = QtWidgets.QLabel("0")
        layout.addRow("Registration Runs:", self._reg_count_label)

        add_form_spacer(layout)

        # Progress bars for cache usage
        self._thumb_cache_bar = QtWidgets.QProgressBar()
        self._thumb_cache_bar.setObjectName("perfThumbCacheBar")
        self._thumb_cache_bar.setAccessibleName("Thumbnail Cache Usage")
        layout.addRow("Thumbnail Cache:", self._thumb_cache_bar)

        add_form_spacer(layout)

        return widget

    def _create_thumbnail_tab(self):
        """Create the thumbnail cache statistics tab."""
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QFormLayout(widget)

        self._thumb_total_label = QtWidgets.QLabel("0")
        layout.addRow("Total Cached:", self._thumb_total_label)

        self._thumb_size_label = QtWidgets.QLabel("0 MB")
        layout.addRow("Cache Size:", self._thumb_size_label)

        self._thumb_max_size_label = QtWidgets.QLabel("0 MB")
        layout.addRow("Max Size:", self._thumb_max_size_label)

        self._thumb_dir_label = QtWidgets.QLabel("")
        self._thumb_dir_label.setWordWrap(True)
        layout.addRow("Cache Directory:", self._thumb_dir_label)

        self._thumb_hits_label = QtWidgets.QLabel("0")
        layout.addRow("Cache Hits:", self._thumb_hits_label)

        self._thumb_misses_label = QtWidgets.QLabel("0")
        layout.addRow("Cache Misses:", self._thumb_misses_label)

        self._thumb_generated_label = QtWidgets.QLabel("0")
        layout.addRow("Total Generated:", self._thumb_generated_label)

        self._thumb_avg_time_label = QtWidgets.QLabel("0 ms")
        layout.addRow("Avg Load Time:", self._thumb_avg_time_label)

        add_form_spacer(layout)

        return widget

    def _create_memory_tab(self):
        """Create the memory usage tab."""
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QFormLayout(widget)

        self._mem_current_label = QtWidgets.QLabel("0 MB")
        layout.addRow("Current:", self._mem_current_label)

        self._mem_peak_label = QtWidgets.QLabel("0 MB")
        layout.addRow("Peak:", self._mem_peak_label)

        self._mem_avg_label = QtWidgets.QLabel("0 MB")
        layout.addRow("Average:", self._mem_avg_label)

        self._mem_samples_label = QtWidgets.QLabel("0")
        layout.addRow("Samples Taken:", self._mem_samples_label)

        add_form_spacer(layout)

        return widget

    def _update_stats(self):
        """Update all statistics displays."""
        try:
            # Get performance monitor
            monitor = get_performance_monitor()
            summary = monitor.get_summary()

            # Overview tab
            uptime = summary.get("uptime_s", 0)
            self._uptime_label.setText(self._format_duration(uptime))

            mem_ok = monitor.memory_tracking_available
            na_text = "Unavailable (install psutil)"

            def _mb(value: float) -> str:
                return f"{value:.1f} MB" if mem_ok else na_text

            current_mem = summary.get("current_memory_mb", 0)
            self._current_mem_label.setText(_mb(current_mem))

            peak_mem = summary["memory"]["peak_mb"]
            self._peak_mem_label.setText(_mb(peak_mem))

            thumb_hit_rate = summary["thumbnails"]["cache_hit_rate"]
            self._thumb_hit_rate_label.setText(f"{thumb_hit_rate * 100:.1f}%")

            thumb_load_time = summary["thumbnails"]["avg_load_time_ms"]
            self._thumb_load_time_label.setText(f"{thumb_load_time:.1f} ms")

            slides_count = summary["slides"]["count"]
            self._slides_count_label.setText(str(slides_count))

            reg_count = summary["registration"]["total_runs"]
            self._reg_count_label.setText(str(reg_count))

            # Thumbnail cache tab
            thumb_cache = get_thumbnail_cache()
            thumb_stats = thumb_cache.get_stats()

            self._thumb_total_label.setText(str(thumb_stats["count"]))
            self._thumb_size_label.setText(f"{thumb_stats['size_mb']:.1f} MB")
            self._thumb_max_size_label.setText(f"{thumb_stats['max_size_mb']:.1f} MB")
            self._thumb_dir_label.setText(thumb_stats["cache_dir"])

            self._thumb_hits_label.setText(str(monitor.metrics.thumbnail_cache_hits))
            self._thumb_misses_label.setText(
                str(monitor.metrics.thumbnail_cache_misses)
            )
            self._thumb_generated_label.setText(
                str(monitor.metrics.total_thumbnails_tracked)
            )
            self._thumb_avg_time_label.setText(f"{thumb_load_time:.1f} ms")

            # Thumbnail cache progress bar
            if thumb_stats["max_size_mb"] > 0:
                thumb_pct = int(
                    (thumb_stats["size_mb"] / thumb_stats["max_size_mb"]) * 100
                )
                self._thumb_cache_bar.setValue(thumb_pct)
                self._thumb_cache_bar.setFormat(
                    f"{thumb_stats['size_mb']:.1f} / {thumb_stats['max_size_mb']:.1f} MB ({thumb_pct}%)"
                )

            # Memory tab
            self._mem_current_label.setText(_mb(current_mem))
            self._mem_peak_label.setText(_mb(peak_mem))

            avg_mem = summary["memory"]["avg_mb"]
            self._mem_avg_label.setText(_mb(avg_mem))

            samples = monitor.metrics.total_memory_samples
            self._mem_samples_label.setText(str(samples))

        except Exception as e:
            logger.error(f"Failed to update performance stats: {e}")

    def _format_duration(self, seconds: float) -> str:
        """Format duration in human-readable format."""
        if seconds < 60:
            return f"{seconds:.0f}s"
        elif seconds < 3600:
            minutes = seconds / 60
            return f"{minutes:.1f}m"
        else:
            hours = seconds / 3600
            return f"{hours:.1f}h"

    def _clear_thumbnail_cache(self):
        """Clear the thumbnail cache."""
        is_headless = os.environ.get("QT_QPA_PLATFORM") == "offscreen" or bool(
            os.environ.get("PYTEST_CURRENT_TEST")
        )

        if not is_headless:
            box = QtWidgets.QMessageBox(self)
            box.setIcon(QtWidgets.QMessageBox.Icon.Question)
            box.setWindowTitle("Clear Thumbnail Cache")
            box.setText(
                "Clear the thumbnail cache?\n"
                "Thumbnails will need to be regenerated on next load."
            )
            clear_btn = box.addButton("Clear Cache", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
            cancel_btn = box.addButton("Cancel", QtWidgets.QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(cancel_btn)
            box.exec()
            if box.clickedButton() != clear_btn:
                return

        try:
            cache = get_thumbnail_cache()
            cache.clear()
            self._update_stats()

            if not is_headless:
                QtWidgets.QMessageBox.information(
                    self,
                    "Cache Cleared",
                    "Thumbnail cache has been cleared successfully.",
                )

            logger.info("Thumbnail cache cleared by user")

        except Exception as e:
            logger.error(f"Failed to clear thumbnail cache: {e}")
            if not is_headless:
                QtWidgets.QMessageBox.critical(
                    self, "Error", f"Failed to clear thumbnail cache:\n{str(e)}"
                )

    def closeEvent(self, event):
        """Stop timer when dialog is closed."""
        self._update_timer.stop()
        super().closeEvent(event)

    # ------------------------------------------------------------------
    # Public properties and query helpers
    # ------------------------------------------------------------------

    @property
    def tabs(self) -> QtWidgets.QTabWidget:
        """The category tabs widget."""
        return self._tabs

    @property
    def refresh_button(self) -> QtWidgets.QPushButton:
        """The manual refresh statistics button."""
        return self._refresh_btn

    @property
    def clear_cache_button(self) -> QtWidgets.QPushButton:
        """The clear thumbnail cache button."""
        return self._clear_thumb_cache_btn

    @property
    def close_button(self) -> QtWidgets.QPushButton:
        """The dialog close button."""
        return self._close_btn

    @property
    def thumb_cache_bar(self) -> QtWidgets.QProgressBar:
        """The thumbnail cache usage progress bar."""
        return self._thumb_cache_bar

    def uptime_text(self) -> str:
        """Return the formatted application uptime text."""
        return self._uptime_label.text()

    def current_memory_text(self) -> str:
        """Return the current memory consumption text."""
        return self._current_mem_label.text()

    def peak_memory_text(self) -> str:
        """Return the peak memory consumption text."""
        return self._peak_mem_label.text()

    def thumb_hit_rate_text(self) -> str:
        """Return the thumbnail cache hit rate percentage text."""
        return self._thumb_hit_rate_label.text()

    def slides_loaded_count(self) -> int:
        """Return the number of slides loaded."""
        try:
            return int(self._slides_count_label.text())
        except (ValueError, TypeError):
            return 0

    def registration_runs_count(self) -> int:
        """Return the number of registration runs completed."""
        try:
            return int(self._reg_count_label.text())
        except (ValueError, TypeError):
            return 0

    def cached_thumbnails_count(self) -> int:
        """Return the number of cached thumbnails."""
        try:
            return int(self._thumb_total_label.text())
        except (ValueError, TypeError):
            return 0

    def is_auto_refresh_active(self) -> bool:
        """Check whether the background refresh timer is active."""
        return bool(self._update_timer.isActive())

    def tab_count(self) -> int:
        """Return the number of metric tabs available."""
        return self._tabs.count()

    def current_tab_title(self) -> str:
        """Return the title of the currently selected tab."""
        return self._tabs.tabText(self._tabs.currentIndex())

