"""Exercise the real Workstation launcher and registration worker in isolation."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyside6")

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from PySide6 import QtCore, QtWidgets
from run_valis_workstation import main as launch
from valis_workstation import app
from valis_workstation.models.config import Config
from valis_workstation.workers.valis_worker import ValisWorker


def main() -> None:
    samples = ROOT / "examples" / "example_datasets" / "ihc"
    slides = [samples / name for name in ("ihc_1.ome.tiff", "ihc_2.ome.tiff")]
    if not all(path.is_file() for path in slides):
        raise SystemExit("Both bundled IHC sample slides are required.")

    real_window = app.MainWindow
    errors: list[str] = []
    verified = False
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

        def smoke_registration() -> None:
            nonlocal verified
            try:
                import pyvips

                if not any(w.isVisible() and isinstance(w, real_window)
                           for w in QtWidgets.QApplication.topLevelWidgets()):
                    raise RuntimeError("The workstation window did not appear.")
                vips_version = ".".join(str(pyvips.version(i)) for i in range(3))
                print(f"Workstation opened. libvips: {vips_version}", flush=True)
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
                if len(results) != 1 or len(results[0]["slides"]) != 2:
                    raise RuntimeError("The worker did not report two registered slides.")
                output = Path(results[0]["registered_dir"])
                images = sorted(output.glob("*.ome.tiff"))
                if {p.name for p in images} != {p.name for p in slides}:
                    raise RuntimeError(f"Expected two registered OME-TIFFs in {output}, got {images}")
                for path in images:
                    image = pyvips.Image.new_from_file(str(path))
                    if not (image.width and image.height and path.stat().st_size):
                        raise RuntimeError(f"Unreadable registered image: {path.name}")
                    print(f"Verified {path.name}: {image.width} x {image.height}", flush=True)
                summary = Path(results[0]["summary_csv"])
                if not summary.is_file() or summary.stat().st_size == 0:
                    raise RuntimeError("Registration summary is empty.")
                print(f"Verified registration summary: {summary.stat().st_size} bytes", flush=True)
                verified = True
            except Exception:
                import traceback

                errors.append(traceback.format_exc())
            finally:
                QtWidgets.QApplication.quit()

        def create_window(*args, **kwargs):
            window = real_window(*args, **kwargs)
            # Let the normal splash transition and top-level show complete first.
            QtCore.QTimer.singleShot(1500, smoke_registration)
            return window

        with patch.object(app, "MainWindow", side_effect=create_window):
            status = launch()
        if errors or not verified or status:
            raise SystemExit("\n".join(errors) or f"Smoke test did not finish (exit {status}).")


if __name__ == "__main__":
    main()
