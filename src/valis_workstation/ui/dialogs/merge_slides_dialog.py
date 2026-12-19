"""Dialog for merging multiple slides into a single multi-channel image."""

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING, Callable

from PySide6 import QtCore, QtWidgets

if TYPE_CHECKING:
    pass


class MergeSlidesDialog(QtWidgets.QDialog):
    """Dialog for configuring slide merge options.

    Allows users to merge multiple registered slides into a single multi-channel
    image, commonly used for multiplexed imaging workflows (CyCIF, CODEX, etc.).
    """

    def __init__(
        self,
        slide_names: list[str],
        parent: QtWidgets.QWidget | None = None,
        output_dir: str | os.PathLike | None = None,
        confirm_overwrite: Callable[[str], str] | None = None,
    ) -> None:
        """Initialize the merge slides dialog.

        Parameters
        ----------
        slide_names : list[str]
            List of available slide names to merge
        parent : QtWidgets.QWidget | None
            Parent widget
        output_dir : path-like | None
            Folder the merged image is written to. When given, OK checks
            whether the chosen name already exists there.
        confirm_overwrite : callable | None
            ``f(file_name) -> "overwrite" | "rename" | "cancel"``. Defaults
            to a message box; tests inject their own so nothing blocks.
        """
        super().__init__(parent)
        self._output_dir = output_dir
        self._confirm_overwrite = confirm_overwrite or self._ask_overwrite
        self.setObjectName("mergeSlidesDialog")
        self.setAccessibleName("Merge Slides Dialog")
        self.setAccessibleDescription("Configure channel mapping and options for merging registered slides")
        self.setWindowTitle("Merge Slides")
        self.setModal(True)
        self.setMinimumWidth(600)
        self.setMinimumHeight(400)

        self._slide_names = slide_names

        layout = QtWidgets.QVBoxLayout(self)

        # Info banner
        info = QtWidgets.QLabel(
            "Merge registered slides into a single multi-channel image.\n"
            "Each slide becomes a channel. Useful for CyCIF, CODEX, and other multiplexed imaging."
        )
        info.setObjectName("mergeInfoBanner")
        info.setAccessibleName("Merge Information Banner")
        info.setWordWrap(True)
        info.setStyleSheet("background: #1f3a4d; color: #d6ecf7; padding: 8px; border-radius: 4px;")
        layout.addWidget(info)

        # Channel mapping table
        group = QtWidgets.QGroupBox("Channel Mapping")
        group.setObjectName("channelMappingGroup")
        group.setAccessibleName("Channel Mapping Group")
        group_layout = QtWidgets.QVBoxLayout(group)

        self._table = QtWidgets.QTableWidget()
        self._table.setObjectName("channel_mapping_table")
        self._table.setAccessibleName("Channel Mapping Table")
        self._table.setAccessibleDescription(
            "Table configuring slide inclusion, channel naming, and color assignment for merge"
        )
        self._table.setColumnCount(4)
        self._table.setHorizontalHeaderLabels(
            ["Include", "Slide Name", "Channel Name", "Color"]
        )
        self._table.setRowCount(len(slide_names))
        # Let the name columns take the free width (long slide file names were
        # cut off while an empty strip sat to the right of the Color column).
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)

        # Populate table
        for i, name in enumerate(slide_names):
            # Include checkbox
            include_cb = QtWidgets.QCheckBox()
            include_cb.setObjectName(f"include_checkbox_{i}")
            include_cb.setAccessibleName(f"Include {name} in merged image")
            include_cb.setToolTip(f"Include {name} as a channel in merged image")
            include_cb.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            include_cb.setChecked(True)
            self._table.setCellWidget(i, 0, include_cb)

            # Slide name (read-only)
            slide_item = QtWidgets.QTableWidgetItem(name)
            slide_item.setFlags(slide_item.flags() & ~QtCore.Qt.ItemIsEditable)
            self._table.setItem(i, 1, slide_item)

            # Channel name (editable)
            channel_item = QtWidgets.QTableWidgetItem(f"Channel_{i + 1}")
            self._table.setItem(i, 2, channel_item)

            # Color selection
            color_combo = QtWidgets.QComboBox()
            color_combo.setObjectName(f"color_combo_{i}")
            color_combo.setAccessibleName(f"Channel color for {name}")
            color_combo.setToolTip(f"Select pseudo-color for {name} channel")
            color_combo.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            color_combo.addItems(
                [
                    "Auto",
                    "Red",
                    "Green",
                    "Blue",
                    "Cyan",
                    "Magenta",
                    "Yellow",
                    "Gray",
                    "White",
                ]
            )
            self._table.setCellWidget(i, 3, color_combo)

        self._table.resizeColumnsToContents()
        group_layout.addWidget(self._table)
        layout.addWidget(group)

        # Options
        options_group = QtWidgets.QGroupBox("Merge Options")
        options_group.setObjectName("mergeOptionsGroup")
        options_group.setAccessibleName("Merge Options Group")
        options_layout = QtWidgets.QFormLayout(options_group)

        # Duplicate handling
        self._duplicate_handling = QtWidgets.QComboBox()
        self._duplicate_handling.setObjectName("duplicate_handling_combo")
        self._duplicate_handling.setAccessibleName("Overlap handling method")
        self._duplicate_handling.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._duplicate_handling.addItems(
            ["Average", "Maximum", "Minimum", "First", "Last"]
        )
        self._duplicate_handling.setCurrentText("Average")
        self._duplicate_handling.setToolTip(
            "How to handle overlapping pixels:\n"
            "- Average: Average overlapping values\n"
            "- Maximum: Take brightest value\n"
            "- Minimum: Take darkest value\n"
            "- First: Use first slide's value\n"
            "- Last: Use last slide's value"
        )
        options_layout.addRow("Overlap handling:", self._duplicate_handling)

        # Output name
        self._output_name = QtWidgets.QLineEdit("merged_image")
        self._output_name.setObjectName("output_name_edit")
        self._output_name.setAccessibleName("Merged output image name")
        self._output_name.setToolTip("Name for the merged output image")
        options_layout.addRow("Output name:", self._output_name)

        # Normalize intensities
        self._normalize = QtWidgets.QCheckBox()
        self._normalize.setObjectName("normalize_checkbox")
        self._normalize.setAccessibleName("Normalize intensities across channels")
        self._normalize.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._normalize.setChecked(True)
        self._normalize.setToolTip(
            "Normalize intensity ranges across channels.\n"
            "Recommended for better visualization."
        )
        options_layout.addRow("Normalize intensities:", self._normalize)

        layout.addWidget(options_group)

        # Dialog buttons
        self._button_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        self._button_box.accepted.connect(self.accept)
        self._button_box.rejected.connect(self.reject)

        # Add utility buttons
        self._select_all_btn = QtWidgets.QPushButton("Select All")
        self._select_all_btn.setObjectName("select_all_btn")
        self._select_all_btn.setAccessibleName("Select all slides")
        self._select_all_btn.setToolTip("Select all slides to be included in merge")
        self._select_all_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._select_all_btn.clicked.connect(self._select_all)
        self._button_box.addButton(self._select_all_btn, QtWidgets.QDialogButtonBox.ActionRole)

        self._select_none_btn = QtWidgets.QPushButton("Select None")
        self._select_none_btn.setObjectName("select_none_btn")
        self._select_none_btn.setAccessibleName("Deselect all slides")
        self._select_none_btn.setToolTip("Deselect all slides")
        self._select_none_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._select_none_btn.clicked.connect(self._select_none)
        self._button_box.addButton(self._select_none_btn, QtWidgets.QDialogButtonBox.ActionRole)

        self._export_config_btn = QtWidgets.QPushButton("Export config...")
        self._export_config_btn.setObjectName("export_config_btn")
        self._export_config_btn.setAccessibleName("Export channel configuration to JSON")
        self._export_config_btn.setToolTip("Export current channel configuration as a JSON file")
        self._export_config_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._export_config_btn.clicked.connect(self._export_config)
        self._button_box.addButton(self._export_config_btn, QtWidgets.QDialogButtonBox.ActionRole)

        self._ok_btn = self._button_box.button(QtWidgets.QDialogButtonBox.Ok)
        if self._ok_btn is not None:
            self._ok_btn.setObjectName("ok_btn")
            self._ok_btn.setAccessibleName("Merge slides and accept configuration")
            self._ok_btn.setToolTip("Confirm and proceed with slide merge")
            self._ok_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

        self._cancel_btn = self._button_box.button(QtWidgets.QDialogButtonBox.Cancel)
        if self._cancel_btn is not None:
            self._cancel_btn.setObjectName("cancel_btn")
            self._cancel_btn.setAccessibleName("Cancel slide merge")
            self._cancel_btn.setToolTip("Cancel slide merge and close dialog")
            self._cancel_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

        layout.addWidget(self._button_box)

    def _ask_overwrite(self, file_name: str) -> str:
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle("Merge Slides")
        box.setIcon(QtWidgets.QMessageBox.Warning)
        box.setText(f"{file_name} already exists in the output folder.")
        box.setInformativeText("Overwrite it, or use a different name?")
        overwrite = box.addButton("Overwrite", QtWidgets.QMessageBox.DestructiveRole)
        rename = box.addButton("Use a new name", QtWidgets.QMessageBox.AcceptRole)
        box.addButton(QtWidgets.QMessageBox.Cancel)
        box.setDefaultButton(rename)
        box.exec()
        clicked = box.clickedButton()
        if clicked is overwrite:
            return "overwrite"
        if clicked is rename:
            return "rename"
        return "cancel"

    def accept(self) -> None:
        """Accept, first confirming before an existing output file is replaced."""
        if self._output_dir is not None:
            from valis_workstation.services.merge_slides import (
                merged_output_exists,
                merged_output_file_name,
                unique_merged_output_name,
            )

            text = self._output_name.text()
            if merged_output_exists(self._output_dir, text):
                choice = self._confirm_overwrite(merged_output_file_name(text))
                if choice == "rename":
                    self._output_name.setText(
                        unique_merged_output_name(self._output_dir, text)
                    )
                    return  # let the user see the new name, then press OK
                if choice != "overwrite":
                    return
        super().accept()

    def _select_all(self) -> None:
        """Select all slides for merging."""
        for i in range(self._table.rowCount()):
            cb = self._table.cellWidget(i, 0)
            if isinstance(cb, QtWidgets.QCheckBox):
                cb.setChecked(True)

    def _select_none(self) -> None:
        """Deselect all slides."""
        for i in range(self._table.rowCount()):
            cb = self._table.cellWidget(i, 0)
            if isinstance(cb, QtWidgets.QCheckBox):
                cb.setChecked(False)

    def _export_config(self) -> None:
        """Export channel config as JSON file."""
        config = self.get_merge_config()
        out_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Export Merge Config",
            "merge_config.json",
            "JSON Files (*.json)",
        )
        if not out_path:
            return
        try:
            with open(out_path, "w") as f:
                json.dump(config, f, indent=2)
            if not (os.environ.get("QT_QPA_PLATFORM") == "offscreen" or os.environ.get("PYTEST_CURRENT_TEST")):
                QtWidgets.QMessageBox.information(
                    self, "Exported", f"Config exported to {out_path}"
                )
        except Exception as exc:
            if not (os.environ.get("QT_QPA_PLATFORM") == "offscreen" or os.environ.get("PYTEST_CURRENT_TEST")):
                QtWidgets.QMessageBox.critical(
                    self, "Export Error", f"Failed to export config: {exc}"
                )

    def get_merge_config(self) -> dict:
        """Get the merge configuration.

        Returns
        -------
        dict
            Configuration with channel mappings and merge options
        """
        channels = []
        for i in range(self._table.rowCount()):
            include_cb = self._table.cellWidget(i, 0)
            if (
                not isinstance(include_cb, QtWidgets.QCheckBox)
                or not include_cb.isChecked()
            ):
                continue

            slide_name = self._table.item(i, 1).text()
            channel_name = self._table.item(i, 2).text()
            color_combo = self._table.cellWidget(i, 3)
            color = (
                color_combo.currentText()
                if isinstance(color_combo, QtWidgets.QComboBox)
                else "Auto"
            )

            channels.append(
                {
                    "slide_name": slide_name,
                    "channel_name": channel_name,
                    "color": color,
                }
            )

        return {
            "channels": channels,
            "duplicate_handling": self._duplicate_handling.currentText().lower(),
            "output_name": self._output_name.text(),
            "normalize": self._normalize.isChecked(),
        }

    # -- Public properties & helpers ---------------------------------------

    @property
    def table(self) -> QtWidgets.QTableWidget:
        return self._table

    @property
    def button_box(self) -> QtWidgets.QDialogButtonBox:
        return self._button_box

    @property
    def select_all_button(self) -> QtWidgets.QPushButton:
        return self._select_all_btn

    @property
    def select_none_button(self) -> QtWidgets.QPushButton:
        return self._select_none_btn

    @property
    def export_config_button(self) -> QtWidgets.QPushButton:
        return self._export_config_btn

    @property
    def ok_button(self) -> QtWidgets.QPushButton | None:
        return self._ok_btn

    @property
    def cancel_button(self) -> QtWidgets.QPushButton | None:
        return self._cancel_btn

    @property
    def duplicate_handling_combo(self) -> QtWidgets.QComboBox:
        return self._duplicate_handling

    @property
    def output_name_edit(self) -> QtWidgets.QLineEdit:
        return self._output_name

    @property
    def normalize_checkbox(self) -> QtWidgets.QCheckBox:
        return self._normalize

    def included_slide_count(self) -> int:
        """Return the count of slides currently marked for inclusion."""
        count = 0
        for i in range(self._table.rowCount()):
            cb = self._table.cellWidget(i, 0)
            if isinstance(cb, QtWidgets.QCheckBox) and cb.isChecked():
                count += 1
        return count

    def is_all_selected(self) -> bool:
        """Return True if all slide rows are currently selected."""
        total = self._table.rowCount()
        return total > 0 and self.included_slide_count() == total

    def is_none_selected(self) -> bool:
        """Return True if no slide rows are currently selected."""
        return self.included_slide_count() == 0

    def selected_slide_names(self) -> list[str]:
        """Return list of slide names currently marked for inclusion."""
        names = []
        for i in range(self._table.rowCount()):
            cb = self._table.cellWidget(i, 0)
            if isinstance(cb, QtWidgets.QCheckBox) and cb.isChecked():
                item = self._table.item(i, 1)
                if item:
                    names.append(item.text())
        return names

    def output_image_name(self) -> str:
        """Return the merged output image base name."""
        return self._output_name.text()

    def set_output_image_name(self, name: str) -> None:
        """Set the merged output image base name."""
        self._output_name.setText(name)

    def duplicate_handling(self) -> str:
        """Return the active overlap handling method."""
        return self._duplicate_handling.currentText()

    def set_duplicate_handling(self, method: str) -> bool:
        """Set the overlap handling method (e.g. 'Average', 'Maximum', 'Minimum', 'First', 'Last')."""
        idx = self._duplicate_handling.findText(method, QtCore.Qt.MatchFlag.MatchFixedString)
        if idx >= 0:
            self._duplicate_handling.setCurrentIndex(idx)
            return True
        return False

    def is_normalize_enabled(self) -> bool:
        """Return True if channel intensity normalization is enabled."""
        return bool(self._normalize.isChecked())

    def set_normalize(self, enabled: bool) -> None:
        """Set channel intensity normalization toggle."""
        self._normalize.setChecked(bool(enabled))

    def slide_row_index(self, slide_name: str) -> int:
        """Return table row index for a given slide name, or -1 if not found."""
        for i in range(self._table.rowCount()):
            item = self._table.item(i, 1)
            if item and item.text() == slide_name:
                return i
        return -1

    def is_slide_included(self, slide_name: str) -> bool:
        """Return True if the specified slide is marked for inclusion."""
        row = self.slide_row_index(slide_name)
        if row >= 0:
            cb = self._table.cellWidget(row, 0)
            if isinstance(cb, QtWidgets.QCheckBox):
                return cb.isChecked()
        return False

    def set_slide_included(self, slide_name: str, included: bool) -> bool:
        """Set slide inclusion checkbox state for a given slide name. Returns True if found."""
        row = self.slide_row_index(slide_name)
        if row >= 0:
            cb = self._table.cellWidget(row, 0)
            if isinstance(cb, QtWidgets.QCheckBox):
                cb.setChecked(bool(included))
                return True
        return False

    def channel_name(self, slide_name: str) -> str | None:
        """Return the configured channel name for a given slide name, or None."""
        row = self.slide_row_index(slide_name)
        if row >= 0:
            item = self._table.item(row, 2)
            if item:
                return item.text()
        return None

    def set_channel_name(self, slide_name: str, channel_name: str) -> bool:
        """Set the channel name text for a given slide. Returns True if found."""
        row = self.slide_row_index(slide_name)
        if row >= 0:
            item = self._table.item(row, 2)
            if item:
                item.setText(channel_name)
                return True
        return False

    def channel_color(self, slide_name: str) -> str | None:
        """Return the selected channel pseudo-color for a given slide, or None."""
        row = self.slide_row_index(slide_name)
        if row >= 0:
            combo = self._table.cellWidget(row, 3)
            if isinstance(combo, QtWidgets.QComboBox):
                return combo.currentText()
        return None

    def set_channel_color(self, slide_name: str, color: str) -> bool:
        """Set the channel pseudo-color for a given slide. Returns True if found."""
        row = self.slide_row_index(slide_name)
        if row >= 0:
            combo = self._table.cellWidget(row, 3)
            if isinstance(combo, QtWidgets.QComboBox):
                idx = combo.findText(color, QtCore.Qt.MatchFlag.MatchFixedString)
                if idx >= 0:
                    combo.setCurrentIndex(idx)
                    return True
        return False

    def trigger_select_all(self) -> None:
        """Programmatically trigger selecting all slides for merge."""
        self._select_all()

    def trigger_select_none(self) -> None:
        """Programmatically trigger deselecting all slides."""
        self._select_none()

    def trigger_export_config(self) -> None:
        """Programmatically trigger export configuration file dialog."""
        self._export_config()

    def trigger_accept(self) -> None:
        """Programmatically accept and close dialog with current configuration."""
        self.accept()

    def trigger_reject(self) -> None:
        """Programmatically reject and close dialog without merging."""
        self.reject()
