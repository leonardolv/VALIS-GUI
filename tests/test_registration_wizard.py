import shutil
from pathlib import Path

import pytest
from PySide6 import QtCore, QtWidgets

from valis_workstation.models.config import Config
from valis_workstation.ui.dialogs.registration_wizard import INCOMPLETE_MARKER, RegistrationWizard


BUTTON = QtWidgets.QWizard.WizardButton


@pytest.fixture
def setup(tmp_path, qtbot, monkeypatch):
    usage = shutil._ntuple_diskusage(100 << 30, 20 << 30, 80 << 30)
    monkeypatch.setattr(shutil, "disk_usage", lambda _: usage)
    sample_dir = tmp_path / "slides"
    sample_dir.mkdir()
    slides = [sample_dir / name for name in ("ihc_1.ome.tiff", "ihc_2.ome.tiff")]
    for path in slides:
        path.write_bytes(b"fixture")
    output = tmp_path / "output"
    config = Config(project_name="Original", use_gpu=True, reference_slide="absent")
    wizard = RegistrationWizard(None, slides=slides, config=config, output_root=output, sample_dir=sample_dir)
    qtbot.addWidget(wizard)
    wizard.show()
    return wizard, output, config, slides


def test_example_review_is_read_only_until_register(setup):
    wizard, output, config, slides = setup
    wizard.sample_button.click()
    wizard.button(BUTTON.NextButton).click()
    assert "CPU rigid" in wizard.summary.toPlainText()
    assert not output.exists()
    wizard.button(BUTTON.FinishButton).click()
    assert wizard.result() == QtWidgets.QDialog.DialogCode.Accepted
    assert wizard.run_context["slides"] == slides
    assert wizard.run_context["output_dir"] == output / "IHC Example"
    assert (output / "IHC Example" / INCOMPLETE_MARKER).is_file()
    assert wizard.run_context["config"].feature_detector == "orb"
    assert not wizard.run_context["config"].non_rigid_registration
    assert not wizard.run_context["config"].use_gpu
    assert config.use_gpu and config.project_name == "Original"


def test_back_and_cancel_leave_files_and_config_alone(setup):
    wizard, output, config, _ = setup
    wizard.project_name.setText("Draft")
    wizard.button(BUTTON.NextButton).click()
    assert "Reference: Automatic" in wizard.summary.toPlainText()
    wizard.button(BUTTON.BackButton).click()
    assert wizard.project_name.text() == "Draft"
    wizard.button(BUTTON.CancelButton).click()
    assert wizard.run_context is None
    assert not output.exists()
    assert config.reference_slide == "absent"


def test_file_removed_between_review_and_start_blocks_run(setup):
    wizard, output, _, slides = setup
    wizard.button(BUTTON.NextButton).click()
    slides[0].unlink()
    wizard.button(BUTTON.FinishButton).click()
    assert "Cannot open slide" in wizard.review_status.text()
    assert wizard.run_context is None and not output.exists()


def test_destination_created_after_review_is_not_overwritten(setup):
    wizard, output, _, _ = setup
    wizard.button(BUTTON.NextButton).click()
    target = output / "Original"
    target.mkdir(parents=True)
    old_file = target / "summary.csv"
    old_file.write_bytes(b"existing")
    wizard.button(BUTTON.FinishButton).click()
    assert "already exists" in wizard.review_status.text()
    assert wizard.run_context is None
    assert old_file.read_bytes() == b"existing"
    assert list(target.iterdir()) == [old_file]


def test_unsafe_project_name_cannot_advance(setup):
    wizard, output, _, _ = setup
    wizard.project_name.setText("../escape")
    wizard.button(BUTTON.NextButton).click()
    assert "valid project name" in wizard.input_status.text()
    assert wizard.run_context is None and not output.exists()


def test_collision_warning_requires_explicit_acknowledgment(setup, tmp_path, monkeypatch):
    wizard, output, _, slides = setup
    duplicate = slides[0].with_name("ihc_1.tif")
    duplicate.write_bytes(b"fixture")
    monkeypatch.setattr(QtWidgets.QFileDialog, "getExistingDirectory", lambda *a: str(duplicate.parent))
    next(b for b in wizard.findChildren(QtWidgets.QPushButton) if "Choose slide" in b.text()).click()
    wizard.button(BUTTON.NextButton).click()
    assert "numeric suffix" in wizard.summary.toPlainText()
    wizard.button(BUTTON.FinishButton).click()
    assert "Confirm the warnings" in wizard.review_status.text()
    assert not output.exists()
    wizard.accept_warnings.setChecked(True)
    wizard.button(BUTTON.FinishButton).click()
    assert wizard.run_context and len(wizard.run_context["slides"]) == 3


@pytest.mark.parametrize("names", [
    ("A.tif", "a.svs"),
    ("HE.tif", "HE.ome.tiff", "HE_0.svs"),
])
def test_known_output_collision_cannot_start_even_if_warnings_accepted(setup, names):
    wizard, output, _, slides = setup
    candidates = [slides[0].parent / name for name in names]
    for path in candidates:
        path.write_bytes(b"fixture")
    wizard._slides = candidates
    wizard._refresh_slides()
    wizard.button(BUTTON.NextButton).click()
    assert "Output filename collision" in wizard.summary.toPlainText()
    wizard.accept_warnings.setChecked(True)
    wizard.button(BUTTON.FinishButton).click()
    assert "Output filename collision" in wizard.review_status.text()
    assert wizard.run_context is None
    assert not output.exists()


def test_duplicate_path_cannot_start_a_guided_run(setup):
    wizard, output, _, slides = setup
    wizard._slides = [slides[0], slides[0]]
    wizard._refresh_slides()
    wizard.button(BUTTON.NextButton).click()
    assert "listed more than once" in wizard.summary.toPlainText()
    wizard.button(BUTTON.FinishButton).click()
    assert wizard.run_context is None and not output.exists()


def test_directory_named_like_a_slide_is_rejected(setup):
    wizard, output, _, slides = setup
    folder = slides[0].parent / "scan.tif"
    folder.mkdir()
    wizard._slides = [slides[0], folder]
    wizard._refresh_slides()
    wizard.button(BUTTON.NextButton).click()
    wizard.button(BUTTON.FinishButton).click()
    assert "Cannot open slide" in wizard.review_status.text()
    assert wizard.run_context is None and not output.exists()


def test_example_destination_visible_in_compact_wizard(setup, qtbot):
    wizard, _, _, _ = setup
    wizard.resize(620, 480)
    wizard.sample_button.click()
    chooser = wizard.findChild(QtWidgets.QPushButton, "guidedRegistrationChooseDestination")
    viewport = wizard.input_scroll.viewport()

    def destination_is_visible():
        assert wizard.input_scroll.verticalScrollBar().value() == 0
        for widget in (wizard.output_label, chooser):
            geometry = QtCore.QRect(widget.mapTo(viewport, QtCore.QPoint()), widget.size())
            assert viewport.rect().contains(geometry)

    qtbot.waitUntil(destination_is_visible)


def test_larger_slide_sets_keep_scrollable_list(setup, qtbot):
    wizard, _, _, slides = setup
    wizard.resize(620, 480)
    wizard._slides = slides + [slides[0].with_name(f"slide_{i}.ome.tiff") for i in range(24)]
    wizard._refresh_slides()
    qtbot.waitUntil(lambda: wizard.slide_list.verticalScrollBar().maximum() > 0)
    assert wizard.slide_list.count() == 26
    wizard.slide_list.scrollToBottom()
    assert wizard.slide_list.verticalScrollBar().value() == wizard.slide_list.verticalScrollBar().maximum()


def test_compact_wizard_keeps_navigation_available(setup, qtbot):
    wizard, output, _, _ = setup
    wizard.resize(600, 350)
    qtbot.wait(50)
    assert wizard.height() <= 380 and wizard.width() <= 650
    assert wizard.input_scroll.isVisible()
    next_button = wizard.button(BUTTON.NextButton)
    assert next_button.isVisible() and next_button.isEnabled()
    assert wizard.rect().contains(next_button.mapTo(wizard, next_button.rect().center()))
    next_button.click()
    qtbot.wait(50)
    finish = wizard.button(BUTTON.FinishButton)
    assert finish.isVisible() and finish.isEnabled()
    assert wizard.rect().contains(finish.mapTo(wizard, finish.rect().center()))
    assert not output.exists()
    wizard.button(BUTTON.CancelButton).click()
    assert wizard.run_context is None and not output.exists()



@pytest.fixture
def guided_result(tmp_path):
    import csv

    inputs = [tmp_path / "input_a.tif", tmp_path / "input_b.tif"]
    registered = tmp_path / "registered"
    registered.mkdir()
    summary = tmp_path / "summary.csv"
    slides = [{"name": name, "src": str(path)} for name, path in zip(("A", "B"), inputs)]
    with summary.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["from", "filename", "to"])
        writer.writerows((slide["name"], slide["src"], "") for slide in slides)
    return {
        "output_dir": tmp_path, "summary_csv": summary,
        "registered_dir": registered, "slides": slides,
    }, inputs


def test_output_verification_requires_real_tiff_pixels(guided_result):
    import pyvips

    from valis_workstation.services.guided_output_validation import verify_guided_outputs
    from valis_workstation.utils.exceptions import UserVisibleError

    result, inputs = guided_result
    a = result["registered_dir"] / "A.ome.tiff"
    b = result["registered_dir"] / "B.ome.tiff"
    pyvips.Image.black(16, 16).tiffsave(str(a))
    b.write_bytes(b"fixture")
    with pytest.raises(UserVisibleError, match="Could not decode registered image: B"):
        verify_guided_outputs(result, result["output_dir"], inputs, lambda: False)
    pyvips.Image.black(16, 16).tiffsave(str(b))
    verify_guided_outputs(result, result["output_dir"], inputs, lambda: False)


def test_wrong_tiff_name_is_not_accepted(guided_result):
    from valis_workstation.services.guided_output_validation import verify_guided_outputs
    from valis_workstation.utils.exceptions import UserVisibleError

    result, inputs = guided_result
    for name in ("A", "C"):
        (result["registered_dir"] / f"{name}.ome.tiff").write_bytes(b"fixture")
    with pytest.raises(UserVisibleError, match="filenames do not match"):
        verify_guided_outputs(result, result["output_dir"], inputs, lambda: False)


def test_nonempty_wrong_summary_is_not_accepted(guided_result):
    from valis_workstation.services.guided_output_validation import verify_guided_outputs
    from valis_workstation.utils.exceptions import UserVisibleError

    result, inputs = guided_result
    with result["summary_csv"].open("a", encoding="utf-8") as stream:
        stream.write(f'A,"{inputs[0]}",\n')
    with pytest.raises(UserVisibleError, match="duplicate slide row"):
        verify_guided_outputs(result, result["output_dir"], inputs, lambda: False)


@pytest.mark.parametrize("cancel", [True, False], ids=["live_cancel", "invalid_results"])
def test_wizard_worker_never_promotes_partial_outputs(tmp_path, qtbot, monkeypatch, cancel):
    from threading import Event

    from valis_workstation.main_window import MainWindow
    from valis_workstation.ui import main_window_workflow as workflow
    from valis_workstation.utils.qt_logging import QtLogEmitter
    from valis_workstation.utils.validation import ValidationResult
    from valis_workstation.workers import valis_worker

    sample_dir = tmp_path / "examples" / "example_datasets" / "ihc"
    sample_dir.mkdir(parents=True)
    for name in ("ihc_1.ome.tiff", "ihc_2.ome.tiff"):
        (sample_dir / name).write_bytes(b"test slide")

    worker_started = Event()
    release_worker = Event()
    errors = []
    notices = []

    def fake_pipeline(config, slides, dest, **kwargs):
        (dest / "partial.dat").touch()
        worker_started.set()
        if not release_worker.wait(5):
            raise RuntimeError("The test did not release the worker")
        return {
            "output_dir": dest, "summary_csv": dest / "summary.csv",
            "registered_dir": dest / "registered", "slides": [],
        }

    monkeypatch.setattr(MainWindow, "_build_central_widget", lambda self: QtWidgets.QWidget(self))
    monkeypatch.setattr(
        "valis_workstation.ui.dialogs.registration_wizard.validate_slides", lambda *a, **k: ValidationResult(True),
    )
    monkeypatch.setattr(valis_worker, "run_valis_pipeline", fake_pipeline)
    monkeypatch.setattr(workflow, "show_error_dialog", lambda window, msg, **k: errors.append(msg))
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda window, title, msg: notices.append(msg))
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a: QtWidgets.QMessageBox.StandardButton.Yes)

    window = MainWindow(tmp_path, QtLogEmitter(), False)
    qtbot.addWidget(window)
    window.show()
    try:
        window.project_dock.registration_wizard_button.click()
        wizard = window.findChild(RegistrationWizard, "registerSlideSetWizard")
        wizard.sample_button.click()
        wizard.button(BUTTON.NextButton).click()
        wizard.button(BUTTON.FinishButton).click()
        qtbot.waitUntil(worker_started.is_set)
        assert not window.project_dock.registration_wizard_button.isEnabled()
        if cancel:
            window._status_dock._cancel_button.click()
            assert window._worker.cancellation_requested
    finally:
        release_worker.set()
        qtbot.waitUntil(lambda: window._worker_thread is None, timeout=6000)

    destination = tmp_path / "output" / "IHC Example"
    assert (destination / INCOMPLETE_MARKER).is_file()
    assert window._last_result is None
    assert window.project_dock.registration_wizard_button.isEnabled()
    if cancel:
        assert not errors
        assert notices and str(destination) in notices[-1] and "incomplete" in notices[-1]
    else:
        assert not notices
        assert errors and "Could not verify the guided registration outputs" in errors[-1]

    window.project_dock.registration_wizard_button.click()
    again = window.findChild(RegistrationWizard, "registerSlideSetWizard")
    again.sample_button.click()
    again.button(BUTTON.NextButton).click()
    again.button(BUTTON.FinishButton).click()
    assert "already exists" in again.review_status.text()
    assert again.run_context is None


def test_missing_reference_and_format_fallback_require_review(setup):
    wizard, output, config, slides = setup
    wizard._window_config.image_format = "PNG"
    wizard.button(BUTTON.NextButton).click()
    summary = wizard.summary.toPlainText()
    assert "Selected reference 'absent' is not in this slide set" in summary
    assert "Requested format PNG is not available" in summary
    assert "Reference: Automatic" in summary
    assert "Output format: OME-TIFF" in summary
    assert "Requested transform: similarity; crop: reference" in summary
    assert "Requested non-rigid method: optical_flow" in summary
    wizard.button(BUTTON.FinishButton).click()
    assert "Confirm the warnings" in wizard.review_status.text()
    assert not output.exists()
    wizard.accept_warnings.setChecked(True)
    wizard.button(BUTTON.FinishButton).click()
    assert wizard.run_context["config"].reference_slide is None
    assert wizard.run_context["config"].image_format == "OME-TIFF"
    assert wizard.run_context["slides"] == slides
    assert config.reference_slide == "absent"


def test_matching_reference_and_sample_have_no_fallback_warning(setup):
    wizard, _, _, slides = setup
    wizard._window_config.reference_slide = slides[0].name
    wizard.button(BUTTON.NextButton).click()
    assert "Selected reference" not in wizard.summary.toPlainText()
    assert not wizard.accept_warnings.isVisible()
    wizard.button(BUTTON.BackButton).click()
    wizard._window_config.reference_slide = "absent"
    wizard._window_config.image_format = "PNG"
    wizard.sample_button.click()
    wizard.button(BUTTON.NextButton).click()
    summary = wizard.summary.toPlainText()
    assert "CPU rigid" in summary
    assert "Requested format PNG" not in summary
    assert "Selected reference" not in summary
    assert "Output request: Flat" in summary
    assert not wizard.accept_warnings.isVisible()
