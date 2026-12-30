from __future__ import annotations

import dataclasses
import json
import logging
import os
import re

from PySide6 import QtCore, QtWidgets

from valis_workstation.constants import CropModes, FeatureDetectors, ImageFormats, NonRigidMethods, TransformerTypes
from valis_workstation.layout_constants import GRID_SPACING
from valis_workstation.models.config import Config
from valis_workstation.ui.icons import load_icon
from valis_workstation.utils.validation import (
    is_reserved_device_name,
    is_valid_project_name,
    sanitize_project_name,
)

logger = logging.getLogger(__name__)

SIMPLE_ELASTIX_BANNER = (
    "SimpleElastix not found. Only Rigid Registration is available. "
    "Please install SimpleElastix for full functionality."
)


def make_combo_readable(combo: QtWidgets.QComboBox) -> None:
    """Keep long combo entries readable in a narrow dock.

    The closed combo may elide a long label (for example "VGG (default - ..."),
    so every item gets its full text as a tooltip and the drop-down list is
    widened to fit its longest entry. The combo may also shrink below its
    longest label instead of forcing the dock wider.
    """
    combo.setSizeAdjustPolicy(
        QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
    )
    combo.setMinimumContentsLength(12)
    metrics = combo.fontMetrics()
    widest = 0
    for i in range(combo.count()):
        text = combo.itemText(i)
        combo.setItemData(i, text, QtCore.Qt.ItemDataRole.ToolTipRole)
        widest = max(widest, metrics.horizontalAdvance(text))
    if widest:
        combo.view().setMinimumWidth(widest + 40)


class PropertiesDock(QtWidgets.QDockWidget):
    def __init__(
        self, simple_elastix_available: bool, parent: QtWidgets.QWidget | None = None
    ) -> None:
        super().__init__("Properties", parent)
        self.setObjectName("PropertiesDock")
        self.setAccessibleName("Registration Properties Dock")
        self.setAccessibleDescription(
            "Configure VALIS whole-slide registration parameters, output settings, and saved presets."
        )
        self._simple_elastix_available = simple_elastix_available

        container = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(container)
        layout.setContentsMargins(
            GRID_SPACING, GRID_SPACING, GRID_SPACING, GRID_SPACING
        )
        layout.setSpacing(GRID_SPACING)

        self._banner = QtWidgets.QLabel()
        self._banner.setWordWrap(True)
        self._banner.setStyleSheet("color: #ffcc66; font-weight: bold;")
        layout.addWidget(self._banner)

        # ── Presets ──────────────────────────────────────────────────
        presets_header = QtWidgets.QLabel("Presets (saved settings)")
        presets_header.setProperty("role", "sidebar-header")
        layout.addWidget(presets_header)

        self._preset_combo = QtWidgets.QComboBox()
        self._preset_combo.setObjectName("presetCombo")
        self._preset_combo.setAccessibleName("Registration Preset Selector")
        self._preset_combo.setToolTip("Load a saved registration preset")
        layout.addWidget(self._preset_combo)

        preset_row = QtWidgets.QHBoxLayout()
        preset_row.setSpacing(GRID_SPACING)

        self._save_preset_btn = QtWidgets.QPushButton("Save")
        self._save_preset_btn.setObjectName("savePresetBtn")
        self._save_preset_btn.setAccessibleName("Save Registration Preset")
        self._save_preset_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._save_preset_btn.setIcon(
            load_icon("save", self, QtWidgets.QStyle.StandardPixmap.SP_DialogSaveButton)
        )
        self._save_preset_btn.setProperty("panelAction", True)
        self._save_preset_btn.setToolTip("Save current settings as a named preset for quick reuse")
        self._save_preset_btn.clicked.connect(self._save_current_preset)
        preset_row.addWidget(self._save_preset_btn)

        self._load_preset_btn = QtWidgets.QPushButton("Load")
        self._load_preset_btn.setObjectName("loadPresetBtn")
        self._load_preset_btn.setAccessibleName("Load Registration Preset")
        self._load_preset_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._load_preset_btn.setIcon(
            load_icon("open", self, QtWidgets.QStyle.StandardPixmap.SP_DialogOpenButton)
        )
        self._load_preset_btn.setProperty("panelAction", True)
        self._load_preset_btn.setToolTip("Load selected preset into all settings fields")
        self._load_preset_btn.clicked.connect(self._load_selected_preset)
        preset_row.addWidget(self._load_preset_btn)

        self._delete_preset_btn = QtWidgets.QPushButton("Delete")
        self._delete_preset_btn.setObjectName("deletePresetBtn")
        self._delete_preset_btn.setAccessibleName("Delete Registration Preset")
        self._delete_preset_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._delete_preset_btn.setIcon(
            load_icon("trash", self, QtWidgets.QStyle.StandardPixmap.SP_TrashIcon)
        )
        self._delete_preset_btn.setProperty("panelAction", True)
        self._delete_preset_btn.setToolTip("Permanently remove the selected preset")
        self._delete_preset_btn.clicked.connect(self._delete_selected_preset)
        preset_row.addWidget(self._delete_preset_btn)
        layout.addLayout(preset_row)

        # ── Basic settings ──────────────────────────────────────────
        registration_header = QtWidgets.QLabel("Registration")
        registration_header.setProperty("role", "sidebar-header")
        layout.addWidget(registration_header)
        intro = QtWidgets.QLabel(
            "The defaults work for most slide sets. Hover any setting for a "
            "plain-language explanation."
        )
        intro.setWordWrap(True)
        intro.setProperty("role", "sidebar-subtle")
        intro.setObjectName("SettingsIntro")
        layout.addWidget(intro)

        form = QtWidgets.QFormLayout()
        form.setHorizontalSpacing(GRID_SPACING)
        form.setVerticalSpacing(max(4, GRID_SPACING - 1))
        form.setFieldGrowthPolicy(
            QtWidgets.QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow
        )
        # Label above the field when the panel is narrow, instead of
        # clipping the field off the right edge.
        form.setRowWrapPolicy(QtWidgets.QFormLayout.RowWrapPolicy.WrapLongRows)

        self._project_name = QtWidgets.QLineEdit("New Project")
        self._project_name.setObjectName("projectNameEdit")
        self._project_name.setAccessibleName("Project Name")
        self._project_name.setToolTip(
            "Name for the registration project.\n"
            "Results will be saved in output/<project_name>/"
        )
        self._project_name.textChanged.connect(self._validate_project_name)

        self._rigid = QtWidgets.QCheckBox()
        self._rigid.setObjectName("rigidCheck")
        self._rigid.setAccessibleName("Rigid Registration Toggle")
        self._rigid.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._rigid.setChecked(True)
        self._rigid.setToolTip(
            "Rigid registration: first rotate, shift and scale each slide so the\n"
            "tissue lines up roughly. Recommended for all workflows."
        )

        self._non_rigid = QtWidgets.QCheckBox()
        self._non_rigid.setObjectName("nonRigidCheck")
        self._non_rigid.setAccessibleName("Non-Rigid Registration Toggle")
        self._non_rigid.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._non_rigid.setChecked(True)
        self._non_rigid.setToolTip(
            "Non-rigid registration: after the rough alignment, stretch and bend\n"
            "each slide locally to fix tissue that was deformed during sectioning.\n"
            "More accurate but slower than rigid only."
        )

        self._max_size = QtWidgets.QSpinBox()
        self._max_size.setObjectName("maxSizeSpin")
        self._max_size.setAccessibleName("Working Resolution")
        self._max_size.setRange(64, 32768)
        self._max_size.setValue(2048)
        self._max_size.setSuffix(" px")
        self._max_size.setToolTip(
            "Working resolution: the longest side, in pixels, of the reduced copy\n"
            "of each slide that is used for aligning (the full-size slide is\n"
            "still what gets saved).\n"
            "Higher = better quality but slower and more memory.\n"
            "Default: 2048 (adjust 1024-4096 based on hardware)"
        )

        self._use_gpu = QtWidgets.QCheckBox()
        self._use_gpu.setObjectName("useGpuCheck")
        self._use_gpu.setAccessibleName("Use GPU Acceleration Toggle")
        self._use_gpu.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._use_gpu.setToolTip(
            "Enable GPU acceleration for deep-learning feature detectors\n"
            "(SuperPoint, DISK, DeDoDe).\n"
            "Requires CUDA-compatible GPU and PyTorch with CUDA support."
        )
        if not self._check_gpu_available():
            self._use_gpu.setEnabled(False)
            self._use_gpu.setChecked(False)
            self._use_gpu.setToolTip(
                "GPU acceleration not available.\n"
                "Requires CUDA-compatible GPU and PyTorch with CUDA."
            )
            logger.info("GPU not available - checkbox disabled")

        form.addRow("Project name", self._project_name)
        form.addRow("Align slides (rigid)", self._rigid)
        form.addRow("Fix tissue warping (non-rigid)", self._non_rigid)
        form.addRow("Working resolution", self._max_size)
        form.addRow("Use GPU", self._use_gpu)
        layout.addLayout(form)

        # ── Advanced settings (collapsible) ─────────────────────────
        self._advanced_group = QtWidgets.QGroupBox("Advanced Settings (optional)")
        self._advanced_group.setObjectName("advancedGroup")
        self._advanced_group.setAccessibleName("Advanced Registration Settings Group")
        self._advanced_group.setCheckable(True)
        self._advanced_group.setChecked(False)
        self._advanced_group.setToolTip("Optional. Tick to show expert options; the defaults work for most slide sets.")

        adv = QtWidgets.QFormLayout()
        adv.setHorizontalSpacing(GRID_SPACING)
        adv.setVerticalSpacing(max(4, GRID_SPACING - 1))
        adv.setFieldGrowthPolicy(
            QtWidgets.QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow
        )
        # Label above the field when the panel is narrow, instead of
        # clipping the field off the right edge.
        adv.setRowWrapPolicy(QtWidgets.QFormLayout.RowWrapPolicy.WrapLongRows)

        # Feature detector - show human-readable labels
        self._feature_detector = QtWidgets.QComboBox()
        self._feature_detector.setObjectName("featureDetectorCombo")
        self._feature_detector.setAccessibleName("Feature Detector Algorithm")
        for key in FeatureDetectors.all():
            self._feature_detector.addItem(FeatureDetectors.label_for(key), key)
        self._feature_detector.setCurrentIndex(0)  # VGG
        self._feature_detector.setToolTip(
            "Feature detection algorithm used during rigid registration.\n"
            "VGG is the default and works well for most histology images.\n"
            "Deep-learning detectors (SuperPoint, DISK, DeDoDe) may give\n"
            "better results for challenging cases but require GPU."
        )

        # Rigid transformer - show labels, store keys
        self._transformer_type = QtWidgets.QComboBox()
        self._transformer_type.setObjectName("transformerTypeCombo")
        self._transformer_type.setAccessibleName("Rigid Transformation Model")
        for key in TransformerTypes.all():
            self._transformer_type.addItem(TransformerTypes.label_for(key), key)
        self._transformer_type.setCurrentIndex(0)  # Similarity
        self._transformer_type.setToolTip(
            "Rigid transformation model:\n"
            "• Similarity (default): rotation + uniform scale + translation\n"
            "• Affine: rotation + scale + shear + translation\n"
            "• Rigid / Euclidean: rotation + translation only (no scale)"
        )

        # Reference slide
        self._reference_slide = QtWidgets.QComboBox()
        self._reference_slide.setObjectName("referenceSlideCombo")
        self._reference_slide.setAccessibleName("Reference Slide Selection")
        self._reference_slide.addItem("Auto-detect")
        self._reference_slide.setToolTip(
            "Reference slide for alignment.\n"
            "• Auto-detect: VALIS picks the middle image.\n"
            "• Manual: choose a specific slide after loading."
        )

        # Crop mode
        self._crop_mode = QtWidgets.QComboBox()
        self._crop_mode.setObjectName("cropModeCombo")
        self._crop_mode.setAccessibleName("Output Crop Mode")
        self._crop_mode.addItems(CropModes.all())
        self._crop_mode.setCurrentText(CropModes.REFERENCE)
        self._crop_mode.setToolTip(
            "Output cropping mode:\n"
            "• reference - crop to reference slide bounds\n"
            "• all_overlap - crop to intersection of all slides\n"
            "• all - include all slide areas (union, no cropping)\n"
            "• unchanged - keep original slide dimensions"
        )

        # Tissue masks
        self._use_masks = QtWidgets.QCheckBox()
        self._use_masks.setObjectName("useMasksCheck")
        self._use_masks.setAccessibleName("Use Tissue Masks Toggle")
        self._use_masks.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._use_masks.setToolTip(
            "Generate tissue masks and use them during registration.\n"
            "Improves accuracy by focusing on tissue regions."
        )

        # Denoise
        self._denoise = QtWidgets.QCheckBox()
        self._denoise.setObjectName("denoiseCheck")
        self._denoise.setAccessibleName("Denoise Images Toggle")
        self._denoise.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._denoise.setToolTip(
            "Denoise processed images before rigid registration.\n"
            "Can improve feature detection in noisy images.\n"
            "Non-denoised images are still used for non-rigid registration."
        )

        # Auto-sort vs. ordered
        self._imgs_ordered = QtWidgets.QCheckBox()
        self._imgs_ordered.setObjectName("imgsOrderedCheck")
        self._imgs_ordered.setAccessibleName("Slides Already In Order Toggle")
        self._imgs_ordered.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._imgs_ordered.setToolTip(
            "Check if your slides are already in the correct z-stack order.\n"
            "If unchecked (default), VALIS will optimally sort images\n"
            "based on feature similarity before alignment."
        )

        # Crop before rigid registration (C1)
        self._crop_for_rigid = QtWidgets.QCheckBox()
        self._crop_for_rigid.setObjectName("cropForRigidCheck")
        self._crop_for_rigid.setAccessibleName("Pre-Crop Tissue Toggle")
        self._crop_for_rigid.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._crop_for_rigid.setChecked(True)
        self._crop_for_rigid.setToolTip(
            "Pre-crop tissue regions before rigid alignment.\n"
            "Improves accuracy at higher resolution (VALIS v1.2.0+)."
        )

        # Non-rigid method (C2)
        self._non_rigid_method = QtWidgets.QComboBox()
        self._non_rigid_method.setObjectName("nonRigidMethodCombo")
        self._non_rigid_method.setAccessibleName("Non-Rigid Deformation Method")
        for key in NonRigidMethods.all():
            self._non_rigid_method.addItem(NonRigidMethods.label_for(key), key)
        self._non_rigid_method.setCurrentIndex(0)  # Optical Flow
        self._non_rigid_method.setEnabled(False)
        self._non_rigid_method.setToolTip(
            "Non-rigid deformation method:\n"
            "• Optical Flow (default): fast, works well on most images\n"
            "• RAFT (v1.2.0+): deep learning, better on challenging cases"
        )
        self._non_rigid.toggled.connect(self._non_rigid_method.setEnabled)
        for _combo in (
            self._feature_detector,
            self._transformer_type,
            self._reference_slide,
            self._crop_mode,
            self._non_rigid_method,
        ):
            make_combo_readable(_combo)

        # Use color features / RGB mode (C3)
        self._use_color_features = QtWidgets.QCheckBox()
        self._use_color_features.setObjectName("useColorFeaturesCheck")
        self._use_color_features.setAccessibleName("Use Color Features Toggle")
        self._use_color_features.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._use_color_features.setToolTip(
            "Enable color (RGB) feature detection for DISK/DeDoDe/SuperPoint.\n"
            "Uses RGB instead of grayscale for deep-learning detectors.\n"
            "May improve accuracy on histology images (VALIS v1.2.0+)."
        )

        # Micro-registration
        self._micro_registration = QtWidgets.QCheckBox()
        self._micro_registration.setObjectName("microRegistrationCheck")
        self._micro_registration.setAccessibleName("Micro-Registration Pass Toggle")
        self._micro_registration.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._micro_registration.setToolTip(
            "Perform a high-resolution micro-registration pass.\n"
            "Refines alignment at finer resolution (slower but more precise)."
        )
        self._micro_max_size = QtWidgets.QSpinBox()
        self._micro_max_size.setObjectName("microMaxSizeSpin")
        self._micro_max_size.setAccessibleName("Micro-Registration Max Pixel Dimension")
        self._micro_max_size.setRange(512, 65536)
        self._micro_max_size.setValue(4096)
        self._micro_max_size.setSuffix(" px")
        self._micro_max_size.setEnabled(False)
        self._micro_max_size.setToolTip(
            "Max pixel dimension for micro-registration refinement pass.\n"
            "Higher than main resolution for finer detail.\n"
            "Default: 4096"
        )
        self._micro_registration.toggled.connect(self._micro_max_size.setEnabled)

        adv.addRow("Feature detector", self._feature_detector)
        adv.addRow("Rigid transform", self._transformer_type)
        adv.addRow("Use color features (RGB)", self._use_color_features)
        adv.addRow("Reference slide", self._reference_slide)
        adv.addRow("Crop mode", self._crop_mode)
        adv.addRow("Pre-crop tissue", self._crop_for_rigid)
        adv.addRow("Use tissue masks", self._use_masks)
        adv.addRow("Denoise images", self._denoise)
        adv.addRow("Slides already in order", self._imgs_ordered)
        adv.addRow("Non-rigid method", self._non_rigid_method)
        adv.addRow("Fine-detail pass (micro-reg.)", self._micro_registration)
        adv.addRow("Fine-detail resolution", self._micro_max_size)

        self._advanced_group.setLayout(adv)
        layout.addWidget(self._advanced_group)

        # ── Output / save settings (collapsible) ────────────────────
        self._output_group = QtWidgets.QGroupBox("Output Settings")
        self._output_group.setObjectName("outputGroup")
        self._output_group.setAccessibleName("Output Save Settings Group")
        self._output_group.setCheckable(True)
        self._output_group.setChecked(False)
        self._output_group.setToolTip("Settings for saved registered images")

        out = QtWidgets.QFormLayout()
        out.setHorizontalSpacing(GRID_SPACING)
        out.setVerticalSpacing(max(4, GRID_SPACING - 1))
        out.setFieldGrowthPolicy(
            QtWidgets.QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow
        )
        # Label above the field when the panel is narrow, instead of
        # clipping the field off the right edge.
        out.setRowWrapPolicy(QtWidgets.QFormLayout.RowWrapPolicy.WrapLongRows)

        self._output_profile = QtWidgets.QComboBox()
        self._output_profile.setObjectName("outputProfileCombo")
        self._output_profile.setAccessibleName("Output Profile Template")
        self._output_profile.addItems(
            ["Custom", "WSI Archive", "Fast Review", "Publication"]
        )
        self._output_profile.setToolTip("Apply output templates for common workflows")
        self._output_profile.currentTextChanged.connect(self.apply_output_profile)

        self._format_combo = QtWidgets.QComboBox()
        self._format_combo.setObjectName("formatCombo")
        self._format_combo.setAccessibleName("Output Image Format")
        self._format_combo.addItems(ImageFormats.all())
        self._format_combo.setCurrentText(ImageFormats.OME_TIFF)
        self._format_combo.setToolTip(
            "Output image format:\n"
            "• OME-TIFF: Standard for microscopy, preserves metadata\n"
            "• TIFF: General purpose, good compatibility\n"
            "• JPEG: Lossy compression, smallest files\n"
            "• PNG: Lossless, good for web/preview"
        )

        self._write_pyramid_check = QtWidgets.QCheckBox("Write image pyramid")
        self._write_pyramid_check.setObjectName("writePyramidCheck")
        self._write_pyramid_check.setAccessibleName("Write Multi-Resolution Pyramid Toggle")
        self._write_pyramid_check.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._write_pyramid_check.setChecked(True)
        self._write_pyramid_check.setToolTip(
            "Enable multi-resolution pyramid output for faster viewer performance"
        )

        self._compression_level_spin = QtWidgets.QSpinBox()
        self._compression_level_spin.setObjectName("compressionLevelSpin")
        self._compression_level_spin.setAccessibleName("Compression Level")
        self._compression_level_spin.setRange(0, 9)
        self._compression_level_spin.setValue(1)
        self._compression_level_spin.setToolTip(
            "zlib compression level for TIFF output.\n"
            "0 = no compression (fastest), 9 = maximum compression (slowest).\n"
            "Default: 1"
        )

        self._pyramid_levels_spin = QtWidgets.QSpinBox()
        self._pyramid_levels_spin.setObjectName("pyramidLevelsSpin")
        self._pyramid_levels_spin.setAccessibleName("Output Pyramid Levels")
        self._pyramid_levels_spin.setRange(0, 10)
        self._pyramid_levels_spin.setValue(4)
        self._pyramid_levels_spin.setToolTip(
            "Number of resolution levels in output pyramid.\n"
            "More levels = better viewer performance. 0 = let VALIS choose.\n"
            "Default: 4"
        )
        self._write_pyramid_check.toggled.connect(self._pyramid_levels_spin.setEnabled)

        self._tile_size_spin = QtWidgets.QSpinBox()
        self._tile_size_spin.setObjectName("tileSizeSpin")
        self._tile_size_spin.setAccessibleName("Output Tile Size")
        self._tile_size_spin.setRange(128, 4096)
        self._tile_size_spin.setSingleStep(128)
        self._tile_size_spin.setValue(512)
        self._tile_size_spin.setSuffix(" px")
        self._tile_size_spin.setToolTip(
            "Output tile size in pixels.\n"
            "512 is a good default for most WSI viewers.\n"
            "Larger tiles = faster I/O, smaller tiles = better granularity"
        )

        self._image_quality_spin = QtWidgets.QSpinBox()
        self._image_quality_spin.setObjectName("imageQualitySpin")
        self._image_quality_spin.setAccessibleName("JPEG Image Quality")
        self._image_quality_spin.setRange(1, 100)
        self._image_quality_spin.setValue(95)
        self._image_quality_spin.setSuffix(" %")
        self._image_quality_spin.setToolTip(
            "JPEG quality when saving as JPEG format (1-100).\n"
            "95 = high quality, 75 = smaller files.\n"
            "Only affects JPEG-compressed TIFFs"
        )

        out.addRow("Output profile", self._output_profile)
        out.addRow("Format", self._format_combo)
        out.addRow("", self._write_pyramid_check)
        out.addRow("Compression level", self._compression_level_spin)
        out.addRow("Pyramid levels", self._pyramid_levels_spin)
        out.addRow("Tile size", self._tile_size_spin)
        out.addRow("JPEG quality", self._image_quality_spin)

        self._output_group.setLayout(out)
        layout.addWidget(self._output_group)

        layout.addStretch(1)
        self.setWidget(container)

        self._applying_profile = False
        self._refresh_preset_list()
        self._apply_simple_elastix_state()

    # ── Helpers ─────────────────────────────────────────────────────

    def _apply_simple_elastix_state(self) -> None:
        if not self._simple_elastix_available:
            self._banner.setText(SIMPLE_ELASTIX_BANNER)
            self._non_rigid.setChecked(False)
            self._non_rigid.setEnabled(False)
        else:
            self._banner.setText("")

    def _preset_store_key(self) -> str:
        return "config_presets"

    def _get_presets(self) -> dict[str, dict]:
        settings = QtCore.QSettings("VALIS", "Workstation")
        raw = settings.value(self._preset_store_key(), "{}")
        if isinstance(raw, dict):
            return raw
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}

    def _set_presets(self, presets: dict[str, dict]) -> None:
        settings = QtCore.QSettings("VALIS", "Workstation")
        settings.setValue(self._preset_store_key(), json.dumps(presets))

    def _refresh_preset_list(self) -> None:
        current = self._preset_combo.currentText()
        self._preset_combo.clear()
        self._preset_combo.addItem("(Select preset)")
        for name in sorted(self._get_presets().keys()):
            self._preset_combo.addItem(name)
        idx = self._preset_combo.findText(current)
        self._preset_combo.setCurrentIndex(idx if idx >= 0 else 0)

    def _save_current_preset(self) -> None:
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen" or "PYTEST_CURRENT_TEST" in os.environ:
            name = self._preset_combo.currentText()
            if not name or name == "(Select preset)":
                name = "Default Preset"
            ok = True
        else:
            name, ok = QtWidgets.QInputDialog.getText(self, "Save Preset", "Preset name")
        if not ok or not name.strip():
            return
        name = name.strip()
        cfg = self.config()
        presets = self._get_presets()
        presets[name] = dataclasses.asdict(cfg)
        self._set_presets(presets)
        self._refresh_preset_list()
        self._preset_combo.setCurrentText(name)
        logger.info("Saved preset '%s'", name)
        win = self.window() if hasattr(self, "window") and callable(self.window) else None
        if win is not None and hasattr(win, "statusBar") and callable(win.statusBar):
            sb = win.statusBar()
            if sb is not None:
                sb.showMessage(f"Preset '{name}' saved", 3000)

    def _load_selected_preset(self) -> None:
        name = self._preset_combo.currentText()
        if not name or name == "(Select preset)":
            return
        preset = self._get_presets().get(name)
        if not preset:
            return
        cfg, problems = Config.from_dict(preset)
        self.set_config(cfg)
        logger.info("Loaded preset '%s'", name)
        if problems:
            logger.warning("Preset '%s': %s", name, "; ".join(problems))
        win = self.window() if hasattr(self, "window") and callable(self.window) else None
        if win is not None and hasattr(win, "statusBar") and callable(win.statusBar):
            sb = win.statusBar()
            if sb is not None:
                note = f" ({len(problems)} setting(s) ignored)" if problems else ""
                sb.showMessage(f"Preset '{name}' loaded{note}", 3000)

    def _delete_selected_preset(self) -> None:
        name = self._preset_combo.currentText()
        if not name or name == "(Select preset)":
            return
        presets = self._get_presets()
        if name in presets:
            if not (os.environ.get("QT_QPA_PLATFORM") == "offscreen" or "PYTEST_CURRENT_TEST" in os.environ):
                box = QtWidgets.QMessageBox(self)
                box.setIcon(QtWidgets.QMessageBox.Icon.Question)
                box.setWindowTitle("Delete Preset")
                box.setText(f"Delete preset '{name}'? This cannot be undone.")
                delete_btn = box.addButton("Delete Preset", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
                cancel_btn = box.addButton("Cancel", QtWidgets.QMessageBox.ButtonRole.RejectRole)
                box.setDefaultButton(cancel_btn)
                box.exec()
                if box.clickedButton() != delete_btn:
                    return
            presets.pop(name)
            self._set_presets(presets)
            self._refresh_preset_list()
            logger.info("Deleted preset '%s'", name)
            win = self.window() if hasattr(self, "window") and callable(self.window) else None
            if win is not None and hasattr(win, "statusBar") and callable(win.statusBar):
                sb = win.statusBar()
                if sb is not None:
                    sb.showMessage(f"Preset '{name}' deleted", 3000)

    def apply_output_profile(self, profile_name: str) -> None:
        """Apply output profile template values.

        Selecting `Custom` preserves user-entered values.
        """
        if self._applying_profile:
            return
        self._applying_profile = True
        try:
            templates = {
                "WSI Archive": {
                    "compression": 6,
                    "pyramid": 5,
                    "tile": 512,
                    "quality": 95,
                },
                "Fast Review": {
                    "compression": 2,
                    "pyramid": 3,
                    "tile": 256,
                    "quality": 85,
                },
                "Publication": {
                    "compression": 4,
                    "pyramid": 4,
                    "tile": 512,
                    "quality": 100,
                },
            }
            t = templates.get(profile_name)
            if t is None:
                return
            self._compression_level_spin.setValue(t["compression"])
            self._pyramid_levels_spin.setValue(t["pyramid"])
            self._tile_size_spin.setValue(t["tile"])
            self._image_quality_spin.setValue(t["quality"])
        finally:
            self._applying_profile = False

    def _check_gpu_available(self) -> bool:
        try:
            import torch

            available = torch.cuda.is_available()
            if available:
                logger.info("GPU detected: %s", torch.cuda.get_device_name(0))
            return available
        except ImportError:
            logger.debug("PyTorch not installed - GPU acceleration not available")
            return False
        except Exception as exc:
            logger.warning("Error checking GPU: %s", exc)
            return False

    def _validate_project_name(self, text: str) -> None:
        if not text.strip():
            self._project_name.setStyleSheet("QLineEdit { border: 1px solid orange; }")
            self._project_name.setToolTip("Project name cannot be empty")
        elif re.search(r'[<>:"/\\|?*]', text):
            self._project_name.setStyleSheet("QLineEdit { border: 2px solid red; }")
            self._project_name.setToolTip('Invalid characters: < > : " / \\ | ? *')
        elif is_reserved_device_name(text):
            self._project_name.setStyleSheet("QLineEdit { border: 2px solid red; }")
            self._project_name.setToolTip(f"'{text}' is a reserved system name")
        elif not is_valid_project_name(text):
            self._project_name.setStyleSheet("QLineEdit { border: 2px solid red; }")
            self._project_name.setToolTip(
                "Names cannot end with a dot or space, or be made only of dots"
            )
        else:
            self._project_name.setStyleSheet("")
            self._project_name.setToolTip(
                "Name for the registration project.\nResults → output/<project_name>/"
            )

    # ── Config read / write ─────────────────────────────────────────

    def config(self) -> Config:
        """Build a :class:`Config` from the current widget state."""
        # Sanitize project name
        project_name = sanitize_project_name(self._project_name.text())

        # Reference slide (None ⇒ auto-detect)
        ref_slide = None
        if self._reference_slide.currentText() != "Auto-detect":
            ref_slide = self._reference_slide.currentText()

        return Config(
            # Basic
            project_name=project_name,
            rigid_registration=self._rigid.isChecked(),
            non_rigid_registration=self._non_rigid.isChecked(),
            max_image_size=int(self._max_size.value()),
            use_gpu=self._use_gpu.isChecked(),
            # Advanced
            feature_detector=self._feature_detector.currentData()
            or FeatureDetectors.VGG,
            transformer_type=self._transformer_type.currentData()
            or TransformerTypes.SIMILARITY,
            reference_slide=ref_slide,
            crop_mode=self._crop_mode.currentText(),
            crop_for_rigid_reg=self._crop_for_rigid.isChecked(),
            use_masks=self._use_masks.isChecked(),
            denoise=self._denoise.isChecked(),
            imgs_ordered=self._imgs_ordered.isChecked(),
            use_color_features=self._use_color_features.isChecked(),
            non_rigid_method=self._non_rigid_method.currentData() or NonRigidMethods.OPTICAL_FLOW,
            # Micro-registration
            micro_registration=self._micro_registration.isChecked(),
            micro_max_image_size=int(self._micro_max_size.value()),
            # Output
            compression_level=int(self._compression_level_spin.value()),
            pyramid_levels=int(self._pyramid_levels_spin.value()),
            tile_size=int(self._tile_size_spin.value()),
            image_quality=int(self._image_quality_spin.value()),
            image_format=self._format_combo.currentText(),
            write_pyramid=self._write_pyramid_check.isChecked(),
        )

    def set_config(self, cfg: Config) -> None:
        """Populate all widgets from *cfg*."""
        self._project_name.setText(cfg.project_name)
        self._rigid.setChecked(cfg.rigid_registration)
        self._non_rigid.setChecked(cfg.non_rigid_registration)
        self._max_size.setValue(cfg.max_image_size)
        self._use_gpu.setChecked(cfg.use_gpu)

        # Feature detector - find by data key
        idx = self._feature_detector.findData(cfg.feature_detector)
        if idx >= 0:
            self._feature_detector.setCurrentIndex(idx)

        # Transformer
        idx = self._transformer_type.findData(cfg.transformer_type)
        if idx >= 0:
            self._transformer_type.setCurrentIndex(idx)

        # Reference slide
        if cfg.reference_slide:
            idx = self._reference_slide.findText(cfg.reference_slide)
            if idx >= 0:
                self._reference_slide.setCurrentIndex(idx)
        else:
            self._reference_slide.setCurrentIndex(0)  # Auto-detect

        self._crop_mode.setCurrentText(cfg.crop_mode)
        self._crop_for_rigid.setChecked(cfg.crop_for_rigid_reg)
        self._use_masks.setChecked(cfg.use_masks)
        self._denoise.setChecked(cfg.denoise)
        self._imgs_ordered.setChecked(cfg.imgs_ordered)
        self._use_color_features.setChecked(cfg.use_color_features)

        # Non-rigid method - find by data key
        nr_idx = self._non_rigid_method.findData(cfg.non_rigid_method)
        if nr_idx >= 0:
            self._non_rigid_method.setCurrentIndex(nr_idx)

        self._micro_registration.setChecked(cfg.micro_registration)
        self._micro_max_size.setValue(cfg.micro_max_image_size)

        self._format_combo.setCurrentText(cfg.image_format)
        self._write_pyramid_check.setChecked(cfg.write_pyramid)
        self._compression_level_spin.setValue(cfg.compression_level)
        self._pyramid_levels_spin.setValue(cfg.pyramid_levels)
        self._tile_size_spin.setValue(cfg.tile_size)
        self._image_quality_spin.setValue(cfg.image_quality)
        self._output_profile.setCurrentText("Custom")

    def update_reference_slide_list(self, slide_names: list[str]) -> None:
        """Update the reference-slide dropdown with available slide names."""
        current = self._reference_slide.currentText()
        self._reference_slide.clear()
        self._reference_slide.addItem("Auto-detect")
        self._reference_slide.addItems(slide_names)
        make_combo_readable(self._reference_slide)
        idx = self._reference_slide.findText(current)
        if idx >= 0:
            self._reference_slide.setCurrentIndex(idx)

    # ── Public Widget Properties ─────────────────────────────────────

    @property
    def preset_combo(self) -> QtWidgets.QComboBox:
        return self._preset_combo

    @property
    def save_preset_btn(self) -> QtWidgets.QPushButton:
        return self._save_preset_btn

    @property
    def load_preset_btn(self) -> QtWidgets.QPushButton:
        return self._load_preset_btn

    @property
    def delete_preset_btn(self) -> QtWidgets.QPushButton:
        return self._delete_preset_btn

    @property
    def project_name_edit(self) -> QtWidgets.QLineEdit:
        return self._project_name

    @property
    def rigid_check(self) -> QtWidgets.QCheckBox:
        return self._rigid

    @property
    def non_rigid_check(self) -> QtWidgets.QCheckBox:
        return self._non_rigid

    @property
    def working_resolution_spin(self) -> QtWidgets.QSpinBox:
        return self._max_size

    @property
    def use_gpu_check(self) -> QtWidgets.QCheckBox:
        return self._use_gpu

    @property
    def feature_detector_combo(self) -> QtWidgets.QComboBox:
        return self._feature_detector

    @property
    def transformer_type_combo(self) -> QtWidgets.QComboBox:
        return self._transformer_type

    @property
    def reference_slide_combo(self) -> QtWidgets.QComboBox:
        return self._reference_slide

    @property
    def crop_mode_combo(self) -> QtWidgets.QComboBox:
        return self._crop_mode

    @property
    def use_masks_check(self) -> QtWidgets.QCheckBox:
        return self._use_masks

    @property
    def denoise_check(self) -> QtWidgets.QCheckBox:
        return self._denoise

    @property
    def imgs_ordered_check(self) -> QtWidgets.QCheckBox:
        return self._imgs_ordered

    @property
    def crop_for_rigid_check(self) -> QtWidgets.QCheckBox:
        return self._crop_for_rigid

    @property
    def non_rigid_method_combo(self) -> QtWidgets.QComboBox:
        return self._non_rigid_method

    @property
    def use_color_features_check(self) -> QtWidgets.QCheckBox:
        return self._use_color_features

    @property
    def micro_registration_check(self) -> QtWidgets.QCheckBox:
        return self._micro_registration

    @property
    def micro_max_size_spin(self) -> QtWidgets.QSpinBox:
        return self._micro_max_size

    @property
    def output_profile_combo(self) -> QtWidgets.QComboBox:
        return self._output_profile

    @property
    def format_combo(self) -> QtWidgets.QComboBox:
        return self._format_combo

    @property
    def write_pyramid_check(self) -> QtWidgets.QCheckBox:
        return self._write_pyramid_check

    @property
    def compression_level_spin(self) -> QtWidgets.QSpinBox:
        return self._compression_level_spin

    @property
    def pyramid_levels_spin(self) -> QtWidgets.QSpinBox:
        return self._pyramid_levels_spin

    @property
    def tile_size_spin(self) -> QtWidgets.QSpinBox:
        return self._tile_size_spin

    @property
    def image_quality_spin(self) -> QtWidgets.QSpinBox:
        return self._image_quality_spin

    # ── Ergonomic Queries, Setters, and Action Triggers ─────────────

    def project_name(self) -> str:
        """Return the current project name."""
        return self._project_name.text()

    def set_project_name(self, name: str) -> None:
        """Set the project name."""
        self._project_name.setText(name)

    def is_rigid_enabled(self) -> bool:
        """Return True if rigid registration is enabled."""
        return self._rigid.isChecked()

    def set_rigid_enabled(self, enabled: bool) -> None:
        """Enable or disable rigid registration."""
        self._rigid.setChecked(enabled)

    def is_non_rigid_enabled(self) -> bool:
        """Return True if non-rigid registration is enabled."""
        return self._non_rigid.isChecked()

    def set_non_rigid_enabled(self, enabled: bool) -> None:
        """Enable or disable non-rigid registration."""
        self._non_rigid.setChecked(enabled)

    def working_resolution(self) -> int:
        """Return the working resolution max dimension in pixels."""
        return int(self._max_size.value())

    def set_working_resolution(self, size: int) -> None:
        """Set the working resolution max dimension in pixels."""
        self._max_size.setValue(size)

    def is_gpu_enabled(self) -> bool:
        """Return True if GPU acceleration is enabled."""
        return self._use_gpu.isChecked()

    def set_gpu_enabled(self, enabled: bool) -> None:
        """Enable or disable GPU acceleration."""
        self._use_gpu.setChecked(enabled)

    def feature_detector(self) -> str:
        """Return the current feature detector key."""
        return self._feature_detector.currentData() or FeatureDetectors.VGG

    def set_feature_detector(self, detector: str) -> bool:
        """Set the feature detector by key."""
        idx = self._feature_detector.findData(detector)
        if idx >= 0:
            self._feature_detector.setCurrentIndex(idx)
            return True
        return False

    def transformer_type(self) -> str:
        """Return the current rigid transformer type key."""
        return self._transformer_type.currentData() or TransformerTypes.SIMILARITY

    def set_transformer_type(self, ttype: str) -> bool:
        """Set the rigid transformer type by key."""
        idx = self._transformer_type.findData(ttype)
        if idx >= 0:
            self._transformer_type.setCurrentIndex(idx)
            return True
        return False

    def crop_mode(self) -> str:
        """Return the current crop mode string."""
        return self._crop_mode.currentText()

    def set_crop_mode(self, mode: str) -> bool:
        """Set the crop mode string."""
        idx = self._crop_mode.findText(mode)
        if idx >= 0:
            self._crop_mode.setCurrentIndex(idx)
            return True
        return False

    def reference_slide(self) -> str:
        """Return the selected reference slide name, or 'Auto-detect'."""
        return self._reference_slide.currentText()

    def set_reference_slide(self, slide: str) -> bool:
        """Set the reference slide name."""
        idx = self._reference_slide.findText(slide)
        if idx >= 0:
            self._reference_slide.setCurrentIndex(idx)
            return True
        return False

    def is_use_masks_enabled(self) -> bool:
        """Return True if tissue masks are used during registration."""
        return self._use_masks.isChecked()

    def set_use_masks_enabled(self, enabled: bool) -> None:
        """Enable or disable tissue masks."""
        self._use_masks.setChecked(enabled)

    def is_denoise_enabled(self) -> bool:
        """Return True if image denoising is enabled."""
        return self._denoise.isChecked()

    def set_denoise_enabled(self, enabled: bool) -> None:
        """Enable or disable image denoising."""
        self._denoise.setChecked(enabled)

    def is_imgs_ordered_enabled(self) -> bool:
        """Return True if slides are treated as already in z-stack order."""
        return self._imgs_ordered.isChecked()

    def set_imgs_ordered_enabled(self, enabled: bool) -> None:
        """Enable or disable slides already in order option."""
        self._imgs_ordered.setChecked(enabled)

    def is_crop_for_rigid_enabled(self) -> bool:
        """Return True if tissue pre-cropping before rigid alignment is enabled."""
        return self._crop_for_rigid.isChecked()

    def set_crop_for_rigid_enabled(self, enabled: bool) -> None:
        """Enable or disable pre-cropping tissue before rigid alignment."""
        self._crop_for_rigid.setChecked(enabled)

    def is_color_features_enabled(self) -> bool:
        """Return True if color (RGB) feature detection is enabled."""
        return self._use_color_features.isChecked()

    def set_color_features_enabled(self, enabled: bool) -> None:
        """Enable or disable color feature detection."""
        self._use_color_features.setChecked(enabled)

    def non_rigid_method(self) -> str:
        """Return the non-rigid deformation method key."""
        return self._non_rigid_method.currentData() or NonRigidMethods.OPTICAL_FLOW

    def set_non_rigid_method(self, method: str) -> bool:
        """Set the non-rigid deformation method by key."""
        idx = self._non_rigid_method.findData(method)
        if idx >= 0:
            self._non_rigid_method.setCurrentIndex(idx)
            return True
        return False

    def is_micro_registration_enabled(self) -> bool:
        """Return True if micro-registration refinement is enabled."""
        return self._micro_registration.isChecked()

    def set_micro_registration_enabled(self, enabled: bool) -> None:
        """Enable or disable micro-registration refinement pass."""
        self._micro_registration.setChecked(enabled)

    def micro_resolution(self) -> int:
        """Return micro-registration max image size in pixels."""
        return int(self._micro_max_size.value())

    def set_micro_resolution(self, size: int) -> None:
        """Set micro-registration max image size in pixels."""
        self._micro_max_size.setValue(size)

    def output_format(self) -> str:
        """Return the output image format string."""
        return self._format_combo.currentText()

    def set_output_format(self, fmt: str) -> bool:
        """Set the output image format string."""
        idx = self._format_combo.findText(fmt)
        if idx >= 0:
            self._format_combo.setCurrentIndex(idx)
            return True
        return False

    def output_profile(self) -> str:
        """Return the active output profile name."""
        return self._output_profile.currentText()

    def set_output_profile(self, profile: str) -> bool:
        """Apply an output profile template by name."""
        idx = self._output_profile.findText(profile)
        if idx >= 0:
            self._output_profile.setCurrentIndex(idx)
            return True
        return False

    def is_write_pyramid_enabled(self) -> bool:
        """Return True if multi-resolution pyramid generation is enabled."""
        return self._write_pyramid_check.isChecked()

    def set_write_pyramid_enabled(self, enabled: bool) -> None:
        """Enable or disable multi-resolution pyramid generation."""
        self._write_pyramid_check.setChecked(enabled)

    def compression_level(self) -> int:
        """Return the zlib compression level."""
        return int(self._compression_level_spin.value())

    def set_compression_level(self, level: int) -> None:
        """Set the zlib compression level."""
        self._compression_level_spin.setValue(level)

    def pyramid_levels(self) -> int:
        """Return the number of pyramid resolution levels."""
        return int(self._pyramid_levels_spin.value())

    def set_pyramid_levels(self, levels: int) -> None:
        """Set the number of pyramid resolution levels."""
        self._pyramid_levels_spin.setValue(levels)

    def tile_size(self) -> int:
        """Return output tile size in pixels."""
        return int(self._tile_size_spin.value())

    def set_tile_size(self, size: int) -> None:
        """Set output tile size in pixels."""
        self._tile_size_spin.setValue(size)

    def image_quality(self) -> int:
        """Return output JPEG quality percentage."""
        return int(self._image_quality_spin.value())

    def set_image_quality(self, quality: int) -> None:
        """Set output JPEG quality percentage."""
        self._image_quality_spin.setValue(quality)

    def selected_preset_name(self) -> str:
        """Return the currently selected preset name."""
        return self._preset_combo.currentText()

    def select_preset(self, name: str) -> bool:
        """Select a preset in the dropdown by name."""
        idx = self._preset_combo.findText(name)
        if idx >= 0:
            self._preset_combo.setCurrentIndex(idx)
            return True
        return False

    def preset_names(self) -> list[str]:
        """Return list of available saved preset names."""
        return [
            self._preset_combo.itemText(i)
            for i in range(self._preset_combo.count())
            if self._preset_combo.itemText(i) != "(Select preset)"
        ]

    def save_preset(self, name: str) -> None:
        """Programmatically save current configuration under a given preset name."""
        name = name.strip()
        if not name:
            return
        cfg = self.config()
        presets = self._get_presets()
        presets[name] = dataclasses.asdict(cfg)
        self._set_presets(presets)
        self._refresh_preset_list()
        self._preset_combo.setCurrentText(name)

    def load_preset(self, name: str) -> bool:
        """Programmatically load configuration from a named preset."""
        preset = self._get_presets().get(name)
        if not preset:
            return False
        cfg, _ = Config.from_dict(preset)
        self.set_config(cfg)
        self._preset_combo.setCurrentText(name)
        return True

    def delete_preset(self, name: str) -> bool:
        """Programmatically delete a named preset."""
        presets = self._get_presets()
        if name in presets:
            presets.pop(name)
            self._set_presets(presets)
            self._refresh_preset_list()
            return True
        return False

    def trigger_save_preset(self) -> None:
        """Trigger the save preset action button."""
        self._save_preset_btn.click()

    def trigger_load_preset(self) -> None:
        """Trigger the load preset action button."""
        self._load_preset_btn.click()

    def trigger_delete_preset(self) -> None:
        """Trigger the delete preset action button."""
        self._delete_preset_btn.click()
