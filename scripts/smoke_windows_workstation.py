"""Exercise the real Workstation launcher and registration worker in isolation."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyside6")
# Windows offscreen Qt does not reliably discover installed fonts on the
# hosted runner. Use the actual runner font directory for evidence capture.
if os.name == "nt" and os.environ.get("VALIS_EVIDENCE_DIR"):
    os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"))

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from PySide6 import QtCore, QtGui, QtWidgets
from run_valis_workstation import main as launch
from valis_workstation import app
from valis_workstation.models.config import Config
from valis_workstation.services.guided_output_validation import verify_guided_outputs
from valis_workstation.ui import main_window_workflow
from valis_workstation.ui.dialogs.registration_wizard import INCOMPLETE_MARKER, RegistrationWizard
from valis_workstation.workers.valis_worker import ValisWorker


def main() -> None:
    samples = ROOT / "examples" / "example_datasets" / "ihc"
    slides = [samples / name for name in ("ihc_1.ome.tiff", "ihc_2.ome.tiff")]
    if not all(path.is_file() for path in slides):
        raise SystemExit("Both bundled IHC sample slides are required.")

    guided = "--guided" in sys.argv
    if guided:
        sys.argv.remove("--guided")
    real_window = app.MainWindow
    errors: list[str] = []
    verified = False
    evidence_setting = os.environ.get("VALIS_EVIDENCE_DIR")
    evidence_dir = Path(evidence_setting).resolve() if evidence_setting else None
    if evidence_dir:
        evidence_dir.mkdir(parents=True, exist_ok=True)

    def capture(widget, name: str) -> None:
        if evidence_dir is None:
            return
        QtWidgets.QApplication.processEvents()
        pixmap = widget.grab()
        target = evidence_dir / f"{name}.png"
        if pixmap.isNull() or not pixmap.save(str(target), "PNG"):
            raise RuntimeError(f"Could not capture UX evidence: {name}")
        image = pixmap.toImage()
        if min(image.width(), image.height()) < 50:
            raise RuntimeError(f"UX evidence is unexpectedly small: {name}")
        # Sample the actual rendered widget; a blank capture is not evidence.
        colors = {image.pixelColor(x, y).rgba()
                  for x in range(0, image.width(), max(1, image.width() // 32))
                  for y in range(0, image.height(), max(1, image.height() // 32))}
        if len(colors) < 3:
            raise RuntimeError(f"UX evidence appears blank: {name}")
        print(f"Captured {name}: {image.width()} x {image.height()}", flush=True)

    with tempfile.TemporaryDirectory(prefix="valis-windows-smoke-") as tmp:
        tmp_path = Path(tmp)
        # Do not read or write the user's real first-run preferences.
        QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
        QtCore.QSettings.setPath(
            QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, tmp
        )
        settings = QtCore.QSettings("VALIS", "Workstation")
        settings.setValue("first_run_completed", True)
        settings.sync()

        def verify_results(result: dict) -> None:
            import pyvips

            destination = tmp_path / ("IHC Example" if guided else "output")
            verify_guided_outputs(result, destination, slides, lambda: False)
            print("Decoded sample pixels from both slides and matched the CSV rows.", flush=True)
            if len(result["slides"]) != 2:
                raise RuntimeError("The worker did not report two registered slides.")
            output = Path(result["registered_dir"])
            images = sorted(output.glob("*.ome.tiff"))
            if {p.name for p in images} != {p.name for p in slides}:
                raise RuntimeError(f"Expected two registered OME-TIFFs in {output}, got {images}")
            for path in images:
                image = pyvips.Image.new_from_file(str(path))
                if not (image.width and image.height and path.stat().st_size):
                    raise RuntimeError(f"Unreadable registered image: {path.name}")
                print(f"Verified {path.name}: {image.width} x {image.height}", flush=True)
            summary = Path(result["summary_csv"])
            if not summary.is_file() or summary.stat().st_size == 0:
                raise RuntimeError("Registration summary is empty.")
            print(f"Verified registration summary: {summary.stat().st_size} bytes", flush=True)
            if evidence_dir is not None and guided:
                for input_path, output_path in zip(slides, images):
                    for kind, path in (("input", input_path), ("registered", output_path)):
                        thumbnail = pyvips.Image.thumbnail(str(path), 480, height=480)
                        thumbnail.write_to_file(str(evidence_dir / f"{kind}-{path.name}.png"))
                print("Saved decoded sample and registered image thumbnails for review.", flush=True)

        def stop_with_error() -> None:
            import traceback

            errors.append(traceback.format_exc())
            QtWidgets.QApplication.quit()

        def smoke_registration() -> None:
            nonlocal verified
            try:
                import pyvips

                windows = [w for w in QtWidgets.QApplication.topLevelWidgets()
                           if w.isVisible() and isinstance(w, real_window)]
                if not windows:
                    raise RuntimeError("The workstation window did not appear.")
                vips_version = ".".join(str(pyvips.version(i)) for i in range(3))
                print(f"Workstation opened. libvips: {vips_version}", flush=True)
                capture(windows[0], "workstation-guided-start" if guided else "workstation-normal-start")
                if guided:
                    run_wizard(windows[0])
                    return
                worker = ValisWorker(
                    Config(
                        project_name="Windows smoke",
                        non_rigid_registration=False,
                        feature_detector="orb",
                        max_image_size=1024,
                        imgs_ordered=True,
                        write_pyramid=False,
                    ),
                    slides,
                    tmp_path / "output",
                )
                results: list[dict] = []
                worker.finished.connect(results.append)
                worker.failed.connect(lambda msg, trace: errors.append(f"{msg}\n{trace}"))
                worker.stage_changed.connect(lambda stage: print(stage, flush=True))
                worker.run()
                if errors:
                    return
                if len(results) != 1:
                    raise RuntimeError("The registration worker did not complete.")
                verify_results(results[0])
                verified = True
            except Exception:
                stop_with_error()
            finally:
                if not guided:
                    QtWidgets.QApplication.quit()

        def run_wizard(window) -> None:
            action = window.findChild(QtGui.QAction, "registerSlideSetAction")
            if action is None or not action.isEnabled():
                raise RuntimeError("The guided registration action is unavailable.")
            action.trigger()
            wizard = window.findChild(RegistrationWizard, "registerSlideSetWizard")
            if wizard is None or not wizard.isVisible():
                raise RuntimeError("The registration wizard did not open.")
            buttons = QtWidgets.QWizard.WizardButton
            wizard.sample_button.click()
            chooser = wizard.findChild(QtWidgets.QPushButton, "guidedRegistrationChooseDestination")
            with patch.object(QtWidgets.QFileDialog, "getExistingDirectory", return_value=tmp):
                chooser.click()
            capture(wizard, "guided-choose-slides")
            wizard.button(buttons.NextButton).click()
            capture(wizard, "guided-review")
            if "Bundled example (CPU rigid)" not in wizard.summary.toPlainText():
                raise RuntimeError("The wizard did not select the CPU rigid example.")
            destination = tmp_path / "IHC Example"
            if destination.exists() or window.project_dock.slides():
                raise RuntimeError("Preview changed project state or wrote to the destination.")
            wizard.button(buttons.FinishButton).click()
            if not (destination / INCOMPLETE_MARKER).is_file() or window._worker_thread is None:
                raise RuntimeError(wizard.review_status.text() or "Wizard did not start registration.")
            print("Registration started from the wizard.", flush=True)

            def verify_loaded_layers(result: dict) -> None:
                import numpy as np
                import tifffile
                from napari.layers import Image

                if window._viewer is None:
                    raise RuntimeError("The Review step has no image viewer.")
                review = window._workflow_labels.get("Review")
                if review is None or review.property("active") is not True:
                    raise RuntimeError("The Review step is not active.")
                if window.project_dock.slides() or "Project slide list is unchanged" not in window._workflow_hint.text():
                    raise RuntimeError("Guided Review did not distinguish project slides from guided inputs.")
                if not window._result_actions or not all(a.isEnabled() for a in window._result_actions):
                    raise RuntimeError("The Review tools are not enabled.")

                registered = [layer for layer in window._viewer.layers
                              if isinstance(layer, Image) and layer.name.startswith("Registered:")]
                if len(registered) != len(slides):
                    raise RuntimeError(
                        f"Expected two registered image layers, got {[layer.name for layer in registered]}."
                    )
                for path in sorted(Path(result["registered_dir"]).glob("*.ome.tiff")):
                    matches = [layer for layer in registered if layer.name.endswith(path.name)]
                    if len(matches) != 1:
                        raise RuntimeError(f"No unique viewer layer for {path.name}.")
                    layer = matches[0]
                    loaded = np.asarray(layer.data[0] if layer.multiscale else layer.data)
                    expected = tifffile.imread(path)
                    if loaded.size == 0 or np.min(loaded) == np.max(loaded):
                        raise RuntimeError(f"Viewer layer is empty or uniform: {path.name}.")
                    np.testing.assert_array_equal(loaded, expected, err_msg=path.name)
                    print(f"Verified Review image layer: {layer.name}, {loaded.shape}, {loaded.dtype}",
                          flush=True)

            def wait_for_result() -> None:
                nonlocal verified
                if window._worker_thread is not None or window._active_layer_progress is not None:
                    QtCore.QTimer.singleShot(100, wait_for_result)
                    return
                try:
                    if errors:
                        raise RuntimeError("The guided worker reported an error.")
                    result = window._last_result
                    if not result or Path(result["output_dir"]) != destination:
                        raise RuntimeError("The guided run did not reach the Review step.")
                    verify_results(result)
                    if (destination / INCOMPLETE_MARKER).exists():
                        raise RuntimeError("The completed output is still marked as incomplete.")
                    verify_loaded_layers(result)
                    capture(window, "guided-registration-result")
                    verified = True
                except Exception:
                    stop_with_error()
                finally:
                    QtWidgets.QApplication.quit()

            QtCore.QTimer.singleShot(100, wait_for_result)


        def configure_evidence_fonts() -> None:
            if evidence_dir is None or os.name != "nt":
                return
            # This is deliberately smoke-only: don't change user fonts or
            # assume the missing-glyph issue exists on interactive Windows.
            directory = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
            loaded = []
            for name in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf",
                         "segoeuii.ttf", "arial.ttf", "consola.ttf", "consolab.ttf"):
                path = directory / name
                if path.is_file():
                    font_id = QtGui.QFontDatabase.addApplicationFont(str(path))
                    if font_id >= 0:
                        loaded.extend(QtGui.QFontDatabase.applicationFontFamilies(font_id))
            app_instance = QtWidgets.QApplication.instance()
            if "Segoe UI" in loaded:
                font = app_instance.font()
                font.setFamily("Segoe UI")
                app_instance.setFont(font)
            raw = QtGui.QRawFont.fromFont(QtGui.QFont("Segoe UI", 12))
            glyphs = raw.glyphIndexesForString("VALIS Workstation 123")
            if not raw.isValid() or not glyphs or any(g == 0 for g in glyphs):
                raise RuntimeError(f"Evidence font is missing Latin glyphs; loaded families: {loaded}")
            print(f"Evidence fonts: {sorted(set(loaded))}; readable Latin glyphs verified.", flush=True)

        def create_window(*args, **kwargs):
            configure_evidence_fonts()
            window = real_window(*args, **kwargs)
            # Let the normal splash transition and top-level show complete first.
            QtCore.QTimer.singleShot(1500, smoke_registration)
            return window

        with (
            patch.object(app, "MainWindow", side_effect=create_window),
            patch.object(QtWidgets.QMessageBox, "information"),
            patch.object(main_window_workflow, "show_error_dialog",
                         side_effect=lambda window, message, **kwargs: errors.append(
                             f"{message}\n{kwargs.get('technical_details', '')}")),
        ):
            status = launch()
        if errors or not verified or status:
            raise SystemExit("\n".join(errors) or f"Smoke test did not finish (exit {status}).")


if __name__ == "__main__":
    main()
