from __future__ import annotations

import logging
import threading
import time
import traceback
from pathlib import Path

from PySide6 import QtCore

from valis_workstation.models.config import Config
from valis_workstation.services.guided_output_validation import verify_guided_outputs
from valis_workstation.services.valis_pipeline import run_valis_pipeline
from valis_workstation.utils.exceptions import UserVisibleError
from valis_workstation.utils.performance import get_performance_monitor

logger = logging.getLogger(__name__)


class ValisWorker(QtCore.QObject):
    started = QtCore.Signal()
    progress = QtCore.Signal(int)
    stage_changed = QtCore.Signal(str)
    finished = QtCore.Signal(dict)
    failed = QtCore.Signal(str, str)
    cancelled = QtCore.Signal()

    def __init__(
        self, config: Config, slides: list[Path], output_dir: Path, *, guided: bool = False,
    ) -> None:
        super().__init__()
        self._config = config
        self._slides = slides
        self._output_dir = output_dir
        self._guided = guided
        self._cancel_event = threading.Event()

    @property
    def _cancel_requested(self) -> bool:
        return self._cancel_event.is_set()

    @_cancel_requested.setter
    def _cancel_requested(self, value: bool) -> None:
        if value:
            self._cancel_event.set()
        else:
            self._cancel_event.clear()

    @property
    def cancellation_requested(self) -> bool:
        return self._cancel_event.is_set()

    def cancel(self) -> None:
        """Request cancellation of the registration (thread-safe)."""
        logger.info("Cancellation requested")
        self._cancel_event.set()

    @QtCore.Slot()
    def run(self) -> None:
        self.started.emit()
        self.stage_changed.emit("Starting")
        started_at = time.time()
        try:
            kwargs = {
                "progress_callback": self.progress.emit,
                "stage_callback": self.stage_changed.emit,
                "cancel_check": self._cancel_event.is_set,
            }
            # run_valis_pipeline always accepts stage_callback; do not retry on
            # TypeError (it could rerun an expensive registration).
            result = run_valis_pipeline(
                self._config,
                self._slides,
                self._output_dir,
                **kwargs,
            )

            if self._guided and not self.cancellation_requested:
                self.stage_changed.emit("Verifying registered slides and summary")
                try:
                    verify_guided_outputs(
                        result, self._output_dir, self._slides, self._cancel_event.is_set,
                    )
                except Exception as exc:
                    raise UserVisibleError(
                        f"Could not verify the guided registration outputs: {exc}"
                    ) from exc

            if self._cancel_event.is_set():
                logger.info("Registration cancelled")
                self.stage_changed.emit("Cancelled")
                self.cancelled.emit()
                return

        except UserVisibleError as exc:
            if self._cancel_event.is_set():
                # The pipeline reports a user cancel by raising; that is a
                # cancellation, not a failure (no error dialog).
                logger.info("Registration cancelled (%s)", exc)
                self.stage_changed.emit("Cancelled")
                self.cancelled.emit()
                return
            logger.exception("VALIS pipeline failed")
            self.stage_changed.emit("Failed")
            self.failed.emit(str(exc), traceback.format_exc())
            return
        except Exception as exc:
            logger.exception("VALIS pipeline failed")
            self.stage_changed.emit("Failed")
            self.failed.emit(str(exc), traceback.format_exc())
            return
        self.stage_changed.emit("Complete")
        get_performance_monitor().track_registration(time.time() - started_at)
        self.finished.emit(result)
