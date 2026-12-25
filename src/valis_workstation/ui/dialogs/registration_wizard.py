"""Optional task wizard; the existing worker owns registration and results."""

from dataclasses import replace
from pathlib import Path

from PySide6 import QtCore, QtWidgets

from valis_workstation.models.config import Config
from valis_workstation.services.slide_scan import find_reference_slide, scan_slide_folder
from valis_workstation.utils.validation import (
    is_valid_project_name, validate_guided_output_names, validate_slides,
)

INCOMPLETE_MARKER = "REGISTRATION_INCOMPLETE.txt"


class RegistrationWizard(QtWidgets.QWizard):
    """Review a draft and reserve a fresh destination before handing off."""

    def __init__(
        self, parent, *, slides: list[Path], config: Config,
        output_root: Path, sample_dir: Path,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Register a slide set")
        self.setObjectName("registerSlideSetWizard")
        self.setOption(QtWidgets.QWizard.WizardOption.NoBackButtonOnStartPage)
        self.setButtonText(QtWidgets.QWizard.WizardButton.FinishButton, "&Register")
        # QWizard uses logical pixels; cap the initial size to the current
        # screen so the action row remains reachable on scaled laptops.
        screen = parent.screen() if parent is not None else QtWidgets.QApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            self.resize(min(620, max(320, available.width() - 24)),
                        min(480, max(260, available.height() - 24)))
        else:
            self.resize(620, 480)

        self._slides = list(slides)
        self._window_config = replace(config)
        self._sample = False
        self._samples = [sample_dir / name for name in ("ihc_1.ome.tiff", "ihc_2.ome.tiff")]
        self._output_root = output_root
        self.run_context: dict | None = None

        inputs = QtWidgets.QWizardPage()
        inputs.setTitle("1 of 2: Choose slides")
        inputs.setSubTitle("Use the loaded slides, choose a folder, or try the example.")
        inputs_layout = QtWidgets.QVBoxLayout(inputs)
        inputs_layout.setContentsMargins(0, 0, 0, 0)
        self.input_scroll = QtWidgets.QScrollArea(inputs)
        self.input_scroll.setObjectName("guidedInputsScroll")
        self.input_scroll.setWidgetResizable(True)
        self.input_scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        input_content = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(input_content)
        form.setRowWrapPolicy(QtWidgets.QFormLayout.RowWrapPolicy.WrapLongRows)
        self.input_scroll.setWidget(input_content)
        inputs_layout.addWidget(self.input_scroll)
        sources = QtWidgets.QHBoxLayout()
        folder_button = QtWidgets.QPushButton("Choose slide &folder…")
        self.sample_button = QtWidgets.QPushButton("Use &example slides")
        self.sample_button.setEnabled(all(path.is_file() for path in self._samples))
        if not self.sample_button.isEnabled():
            self.sample_button.setToolTip("The two example slides are not installed.")
        sources.addWidget(folder_button)
        sources.addWidget(self.sample_button)
        form.addRow(sources)
        self.slide_list = QtWidgets.QListWidget()
        self.slide_list.setAccessibleName("Slides selected for registration")
        self.slide_list.setMinimumHeight(72)
        self.slide_list.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        form.addRow(self.slide_list)
        self.project_name = QtWidgets.QLineEdit(config.project_name)
        self.project_name.setObjectName("guidedRegistrationProjectName")
        form.addRow("&Project name:", self.project_name)
        destination = QtWidgets.QHBoxLayout()
        # Long Windows paths must not widen the form past the viewport.
        self.output_label = QtWidgets.QLineEdit()
        self.output_label.setReadOnly(True)
        self.output_label.setAccessibleName("Output folder")
        self.output_label.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        output_button = QtWidgets.QPushButton("Choose &destination…")
        output_button.setObjectName("guidedRegistrationChooseDestination")
        destination.addWidget(self.output_label, 1)
        destination.addWidget(output_button)
        form.addRow("Output folder:", destination)
        self.input_status = self._label()
        form.addRow(self.input_status)
        self._inputs = self.addPage(inputs)

        review = QtWidgets.QWizardPage()
        review.setTitle("2 of 2: Review and run")
        review.setSubTitle("Registration writes only to a new folder. Cancelled or failed runs may leave partial files marked as incomplete.")
        layout = QtWidgets.QVBoxLayout(review)
        self.summary = QtWidgets.QPlainTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setMinimumHeight(80)
        self.summary.setAccessibleName("Registration plan and validation")
        layout.addWidget(self.summary)
        self.accept_warnings = QtWidgets.QCheckBox("&Continue with these warnings")
        layout.addWidget(self.accept_warnings)
        self.review_status = self._label()
        layout.addWidget(self.review_status)
        self._review = self.addPage(review)
        self._review_warnings: tuple[str, ...] = ()

        folder_button.clicked.connect(self._choose_folder)
        self.sample_button.clicked.connect(self._choose_example)
        output_button.clicked.connect(self._choose_destination)
        self.project_name.textChanged.connect(self._refresh_destination)
        self.currentIdChanged.connect(self._page_changed)
        self._refresh_slides()

    @staticmethod
    def _label() -> QtWidgets.QLabel:
        label = QtWidgets.QLabel()
        label.setWordWrap(True)
        label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        return label

    def _choose_folder(self) -> None:
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Select slide folder")
        if folder:
            self._slides = scan_slide_folder(Path(folder))
            self._sample = False
            self._refresh_slides()

    def _choose_example(self) -> None:
        self._slides = list(self._samples)
        self._sample = True
        self.project_name.setText("IHC Example")
        self._refresh_slides()

    def _choose_destination(self) -> None:
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Select output parent folder")
        if folder:
            self._output_root = Path(folder)
            self._refresh_destination()

    def _refresh_destination(self) -> None:
        self.input_status.clear()
        name = self.project_name.text().strip()
        output_text = (str(self._output_root / name) if is_valid_project_name(name)
                       else "Enter a valid project name.")
        self.output_label.setText(output_text)
        self.output_label.setCursorPosition(0)
        self.output_label.setToolTip(output_text)

    def _refresh_slides(self) -> None:
        self.slide_list.clear()
        for path in self._slides:
            item = QtWidgets.QListWidgetItem(path.name)
            item.setToolTip(str(path))
            self.slide_list.addItem(item)
        # A two-slide example should not push the destination below the fold.
        # Let larger collections retain the original expanding, scrollable list.
        count = self.slide_list.count()
        if count <= 3:
            rows = sum(self.slide_list.sizeHintForRow(i) for i in range(count))
            self.slide_list.setMaximumHeight(max(72, rows + 2 * self.slide_list.frameWidth() + 8))
        else:
            self.slide_list.setMaximumHeight(16777215)  # Qt's default widget limit
        self._refresh_destination()
        if len(self._slides) < 2:
            self.input_status.setText("Choose at least two slides to continue.")

    def _configuration(self) -> Config:
        name = self.project_name.text().strip()
        if self._sample:
            return Config(
                project_name=name, non_rigid_registration=False,
                feature_detector="orb", max_image_size=1024, imgs_ordered=True,
                write_pyramid=False,
            )
        config = replace(self._window_config, project_name=name, image_format="OME-TIFF")
        if config.reference_slide and not find_reference_slide(self._slides, config.reference_slide):
            config.reference_slide = None
        return config

    def _check(self) -> tuple[Path, list[str], list[str]]:
        slides = self._slides
        output_dir = self._output_root / self.project_name.text().strip()
        errors = []
        if not is_valid_project_name(self.project_name.text()):
            errors.append("Enter a folder-safe name, without slashes, trailing dots or Windows reserved names.")
        if len(slides) < 2:
            errors.append("Choose at least two slides.")
        for path in slides:
            try:
                if not path.is_file():
                    raise OSError
                with path.open("rb") as source:
                    if not source.read(1):
                        raise OSError
            except OSError:
                errors.append(f"Cannot open slide or file is empty: {path.name}")
        errors.extend(validate_guided_output_names(slides))
        if errors:
            return output_dir, errors, []
        try:
            if output_dir.exists() or output_dir.is_symlink():
                errors.append("Output folder already exists. Go back and choose a new project name or destination.")
        except OSError as exc:
            errors.append(f"Could not check the output folder: {exc}")
        validated = validate_slides(slides, output_dir, probe_output=False)
        warnings = list(validated.warnings)
        # The guided route already normalizes these requests. Make that
        # decision visible before it can affect the registration.
        if not self._sample:
            requested = self._window_config
            reference = requested.reference_slide
            if (reference and reference != "auto-detect"
                    and not find_reference_slide(slides, reference)):
                warnings.append(
                    f"Selected reference '{reference}' is not in this slide set. "
                    "Registration will choose the reference automatically."
                )
            if str(requested.image_format).upper() != "OME-TIFF":
                warnings.append(
                    f"Requested format {requested.image_format} is not available "
                    "for registered slides. VALIS will write OME-TIFF."
                )
        return output_dir, errors + validated.errors, warnings

    def _page_changed(self, page: int) -> None:
        if page == self._review:
            self.review_status.clear()
            self._show_review(*self._check())

    def _show_review(self, output_dir: Path, errors: list[str], warnings: list[str]) -> None:
        config = self._configuration()
        self._review_warnings = tuple(warnings)
        self.accept_warnings.setChecked(False)
        self.accept_warnings.setVisible(bool(warnings))
        self.summary.setPlainText("\n".join([
            f"Slides: {len(self._slides)}",
            *(f"  {slide.name}" for slide in self._slides),
            "",
            f"Output: {output_dir}",
            f"Mode: {'Bundled example (CPU rigid)' if self._sample else 'Current registration settings'}",
            f"Rigid: {'Yes' if config.rigid_registration else 'No'}; "
            f"non-rigid: {'Yes' if config.non_rigid_registration else 'No'}; "
            f"micro: {'Yes' if config.micro_registration else 'No'}; GPU: {'Yes' if config.use_gpu else 'No'}",
            f"Detector: {config.feature_detector}; maximum size: {config.max_image_size} px",
            f"Reference: {config.reference_slide or 'Automatic'}",
            f"Requested transform: {config.transformer_type}; crop: {config.crop_mode}",
            f"Input order: {'Keep slide order' if config.imgs_ordered else 'Automatic sorting'}",
            f"Masks: {'Yes' if config.use_masks else 'No'}; denoise: {'Yes' if config.denoise else 'No'}",
            f"Pre-crop before rigid: {'Yes' if config.crop_for_rigid_reg else 'No'}; "
            f"color features: {'Yes' if config.use_color_features else 'No'}",
            *([f"Requested non-rigid method: {config.non_rigid_method}"] if config.non_rigid_registration else []),
            *([f"Requested micro maximum size: {config.micro_max_image_size} px"] if config.micro_registration else []),
            "Output format: OME-TIFF (the format VALIS writes)",
            f"Output request: {'Pyramid (VALIS chooses depth)' if config.write_pyramid else 'Flat'}; "
            f"tile size: {config.tile_size}; compression level: {config.compression_level}",
            "", *(f"Fix: {error}" for error in errors),
            *(f"Warning: {warning}" for warning in warnings),
        ]))

    def validateCurrentPage(self) -> bool:
        if self.currentId() == self._inputs:
            if len(self._slides) < 2:
                self.input_status.setText("Choose at least two slides.")
                return False
            if not is_valid_project_name(self.project_name.text()):
                self.input_status.setText("Enter a valid project name before continuing.")
                self.project_name.setFocus()
                return False
            return True

        output_dir, errors, warnings = self._check()
        if errors or tuple(warnings) != self._review_warnings:
            self._show_review(output_dir, errors, warnings)
            self.review_status.setText(errors[0] if errors else "The warnings changed. Review them before continuing.")
            return False
        if warnings and not self.accept_warnings.isChecked():
            self.review_status.setText("Confirm the warnings to continue.")
            self.accept_warnings.setFocus()
            return False
        try:
            output_dir.parent.mkdir(parents=True, exist_ok=True)
            output_dir.mkdir(exist_ok=False)
            try:
                with (output_dir / INCOMPLETE_MARKER).open("x", encoding="utf-8") as file:
                    file.write("Registration has not completed. Do not treat these files as final results.\n")
            except OSError:
                # Remove only our empty directory, never existing user files.
                try:
                    output_dir.rmdir()
                except OSError:
                    pass
                raise
        except OSError as exc:
            self.review_status.setText(f"Could not create a new output folder: {exc}")
            return False
        self.run_context = {
            "slides": list(self._slides),
            "config": self._configuration(),
            "output_dir": output_dir,
            "guided": True,
        }
        return True
