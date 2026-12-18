import shutil
from pathlib import Path

import pytest
from PySide6 import QtWidgets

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


def test_guided_result_keeps_marker_until_outputs_are_complete(tmp_path):
    from valis_workstation.ui.main_window_workflow import _publish_guided_result

    marker = tmp_path / INCOMPLETE_MARKER
    marker.touch()
    summary = tmp_path / "summary.csv"
    images = tmp_path / "registered"
    images.mkdir()
    result = {
        "output_dir": tmp_path, "summary_csv": summary,
        "registered_dir": images, "format": "OME-TIFF",
        "slides": [{}, {}],
    }
    with pytest.raises(ValueError, match="summary is missing"):
        _publish_guided_result(result, marker, 2)
    assert marker.is_file()
    summary.write_text("slide\nA\nB\n")
    (images / "a.ome.tiff").write_bytes(b"fixture")
    (images / "b.ome.tiff").touch()
    with pytest.raises(ValueError, match="found 1"):
        _publish_guided_result(result, marker, 2)
    assert marker.is_file()
    (images / "b.ome.tiff").write_bytes(b"fixture")
    _publish_guided_result(result, marker, 2)
    assert not marker.exists()
