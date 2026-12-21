"""Tools -> Merge Slides end to end: menu action, worker thread, result dialogs."""

from __future__ import annotations

import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6 import QtGui, QtWidgets

from valis_workstation.services import merge_slides
from valis_workstation.ui.dialogs.merge_slides_dialog import MergeSlidesDialog
from valis_workstation.utils.exceptions import UserVisibleError


@pytest.fixture()
def boxes(monkeypatch):
    """Record each message box with the thread that opened it."""
    shown = []

    def record(kind):
        def show(_parent, title, text, *_args, **_kwargs):
            shown.append((kind, title, text, threading.get_ident()))
            return QtWidgets.QMessageBox.StandardButton.Ok

        return staticmethod(show)

    for kind in ("information", "warning", "critical"):
        monkeypatch.setattr(QtWidgets.QMessageBox, kind, record(kind))
    return shown


@pytest.fixture()
def window(qtbot, tmp_path, monkeypatch, boxes):
    from valis_workstation.main_window import MainWindow
    from valis_workstation.utils.qt_logging import QtLogEmitter

    monkeypatch.setattr(MainWindow, "_build_central_widget", lambda self: QtWidgets.QWidget())
    monkeypatch.setattr(
        MergeSlidesDialog, "exec", lambda self: QtWidgets.QDialog.DialogCode.Accepted
    )
    win = MainWindow(tmp_path, QtLogEmitter(), simple_elastix_available=False)
    qtbot.addWidget(win)
    slides = {name: SimpleNamespace(name=name) for name in ("round_1", "round_2")}
    win._last_result = {
        "registrar": SimpleNamespace(slide_dict=slides),
        "output_dir": str(tmp_path / "out"),
    }
    win._update_tools_enabled()
    return win


def _trigger_merge(win) -> None:
    action = next(a for a in win.findChildren(QtGui.QAction) if a.text() == "Merge Slides...")
    assert action.isEnabled()
    action.trigger()


def _wait_idle(qtbot, win) -> None:
    qtbot.waitUntil(lambda: win._merge_thread is None, timeout=5000)


def test_success_box_opens_in_the_gui_thread(qtbot, window, boxes, monkeypatch, tmp_path):
    worker_threads = []

    def merge(**_kwargs):
        worker_threads.append(threading.get_ident())
        return tmp_path / "merged_image.ome.tiff"

    monkeypatch.setattr(merge_slides, "merge_registered_slides", merge)
    _trigger_merge(window)
    _wait_idle(qtbot, window)
    qtbot.waitUntil(lambda: len(boxes) == 1, timeout=5000)

    kind, title, text, thread = boxes[0]
    assert (kind, title) == ("information", "Merge Complete")
    assert "merged_image.ome.tiff" in text and "2 channels" in text
    assert worker_threads != [threading.get_ident()]
    assert thread == threading.get_ident()


def test_failure_box_opens_in_the_gui_thread(qtbot, window, boxes, monkeypatch):
    def merge(**_kwargs):
        raise UserVisibleError("disk full")

    monkeypatch.setattr(merge_slides, "merge_registered_slides", merge)
    _trigger_merge(window)
    _wait_idle(qtbot, window)
    qtbot.waitUntil(lambda: len(boxes) == 1, timeout=5000)

    kind, title, text, thread = boxes[0]
    assert (kind, title) == ("critical", "Merge Failed")
    assert "disk full" in text
    assert thread == threading.get_ident()
    # The tool is usable again after a failure.
    monkeypatch.setattr(merge_slides, "merge_registered_slides", lambda **_k: Path("x"))
    _trigger_merge(window)
    qtbot.waitUntil(lambda: len(boxes) == 2, timeout=5000)
    assert boxes[1][1] == "Merge Complete"
    _wait_idle(qtbot, window)


def _blocking_merge(started):
    def merge(progress_callback=None, cancel_check=None, **_kwargs):
        progress_callback(30)
        started.set()
        for _ in range(500):
            if cancel_check():
                raise UserVisibleError("Failed to merge slides: Merge cancelled by user")
            threading.Event().wait(0.01)
        return Path("never-cancelled")

    return merge


def test_progress_box_shows_progress_and_cancels(qtbot, window, boxes, monkeypatch):
    started = threading.Event()
    monkeypatch.setattr(merge_slides, "merge_registered_slides", _blocking_merge(started))
    _trigger_merge(window)
    progress = window.findChild(QtWidgets.QProgressDialog, "mergeProgressDialog")
    assert progress is not None
    qtbot.waitUntil(lambda: progress.value() == 30, timeout=5000)

    progress.findChild(QtWidgets.QPushButton).click()
    _wait_idle(qtbot, window)

    assert boxes == []  # the user asked for this; it is not an error
    assert window._status_bar.currentMessage() == "Merge cancelled"
    assert window._merge_progress is None


def test_closing_the_window_during_a_merge_opens_no_box(qtbot, window, boxes, monkeypatch):
    started = threading.Event()
    monkeypatch.setattr(merge_slides, "merge_registered_slides", _blocking_merge(started))
    _trigger_merge(window)
    assert started.wait(5)

    assert window.close()
    for _ in range(5):
        QtWidgets.QApplication.processEvents()

    assert boxes == []
    assert window._merge_thread is None
