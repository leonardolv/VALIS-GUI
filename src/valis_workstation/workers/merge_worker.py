"""Background worker for Tools -> Merge Slides."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from PySide6 import QtCore

from valis_workstation.services import merge_slides

logger = logging.getLogger(__name__)


class MergeWorker(QtCore.QObject):
    """Run one merge in a worker thread and report through signals only.

    Connect these signals to QObject methods, not to plain functions: a plain
    function runs in the worker thread, where creating a dialog is unsafe.
    """

    progress = QtCore.Signal(int)
    finished = QtCore.Signal(str)
    failed = QtCore.Signal(str)
    cancelled = QtCore.Signal()

    def __init__(
        self, registrar, merge_config: dict, output_dir: Path, save_config: dict
    ) -> None:
        super().__init__()
        self._registrar = registrar
        self._merge_config = merge_config
        self._output_dir = output_dir
        self._save_config = save_config
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        """Ask the merge to stop at its next checkpoint (thread-safe)."""
        self._cancel_event.set()

    @QtCore.Slot()
    def run(self) -> None:
        try:
            result_path = merge_slides.merge_registered_slides(
                registrar=self._registrar,
                merge_config=self._merge_config,
                output_path=self._output_dir,
                save_config=self._save_config,
                progress_callback=self.progress.emit,
                cancel_check=self._cancel_event.is_set,
            )
        except Exception as exc:  # noqa: BLE001 - reported to the user
            if self._cancel_event.is_set():
                logger.info("Merge stopped after a cancel request: %s", exc)
                self.cancelled.emit()
            else:
                self.failed.emit(str(exc))
        else:
            self.finished.emit(str(result_path))
