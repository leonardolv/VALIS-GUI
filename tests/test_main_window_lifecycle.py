from __future__ import annotations

from unittest.mock import MagicMock

from PySide6 import QtCore, QtWidgets


def _make_window(qtbot, tmp_path, monkeypatch):
    from valis_workstation.main_window import MainWindow
    from valis_workstation.utils.qt_logging import QtLogEmitter

    monkeypatch.setattr(MainWindow, "_build_central_widget", lambda self: QtWidgets.QWidget())
    win = MainWindow(tmp_path, QtLogEmitter(), simple_elastix_available=False)
    qtbot.addWidget(win)
    return win


def test_load_registered_layers_stops_timers_on_close_without_crash(
    qtbot, tmp_path, monkeypatch
) -> None:
    win = _make_window(qtbot, tmp_path, monkeypatch)

    reg_dir = tmp_path / "registered"
    reg_dir.mkdir()
    slide_a = reg_dir / "a.tif"
    slide_b = reg_dir / "b.tif"
    slide_a.write_bytes(b"")
    slide_b.write_bytes(b"")

    fake_viewer = MagicMock()
    fake_viewer.layers = []
    win._napari_available = True
    win._viewer = fake_viewer

    win._load_registered_layers({"registered_dir": str(reg_dir), "format": "tiff"})
    assert fake_viewer.open.call_count == 1
    assert win._layer_load_timer.isActive() is True

    win.close()
    assert win._closing is True
    assert win._layer_load_timer.isActive() is False
    assert win._active_layer_progress is None
    assert win._viewer is None

    # Processing events must not crash with AttributeError on None viewer
    QtWidgets.QApplication.processEvents()
    assert fake_viewer.open.call_count == 1


def test_load_registered_layers_empty_folder_timer_stops_on_close(
    qtbot, tmp_path, monkeypatch
) -> None:
    win = _make_window(qtbot, tmp_path, monkeypatch)

    reg_dir = tmp_path / "empty_registered"
    reg_dir.mkdir()

    fake_viewer = MagicMock()
    fake_viewer.layers = []
    win._napari_available = True
    win._viewer = fake_viewer

    win._load_registered_layers({"registered_dir": str(reg_dir), "format": "tiff"})
    assert win._layer_progress_close_timer.isActive() is True

    win.close()
    assert win._layer_progress_close_timer.isActive() is False
    assert win._active_layer_progress is None


def test_close_event_stops_timers_and_skips_confirm_modal_when_headless(
    qtbot, tmp_path, monkeypatch
) -> None:
    win = _make_window(qtbot, tmp_path, monkeypatch)
    settings = QtCore.QSettings("VALIS", "Workstation")
    prev_confirm = settings.value("ui/confirm_close", False, type=bool)
    settings.setValue("ui/confirm_close", True)
    question_mock = MagicMock()
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", question_mock)

    try:
        win.show()
        win.status_dock.set_stage("Starting")
        assert win.status_dock._timing_timer.isActive() is True

        win.close()
        question_mock.assert_not_called()
        assert win._toolbar_adapt_timer.isActive() is False
        assert win.status_dock._timing_timer.isActive() is False
    finally:
        settings.setValue("ui/confirm_close", prev_confirm)


def test_quick_tutorial_timer_stops_on_close_without_opening_dialog(
    qtbot, tmp_path, monkeypatch
) -> None:
    win = _make_window(qtbot, tmp_path, monkeypatch)

    win.schedule_quick_tutorial(delay_ms=50)
    assert win._quick_tutorial_timer.parent() is win
    assert win._quick_tutorial_timer.isActive() is True

    win.close()
    assert win._quick_tutorial_timer.isActive() is False

    win._show_quick_tutorial()
    QtWidgets.QApplication.processEvents()
    assert getattr(win, "_quick_tutorial_dialog", None) is None


def test_registration_worker_callbacks_guarded_after_close_and_delete(
    qtbot, tmp_path, monkeypatch
) -> None:
    """Registration worker callbacks must be safe no-ops after close() or deleteLater()."""
    from valis_workstation.ui import main_window_workflow

    win = _make_window(qtbot, tmp_path, monkeypatch)
    info_mock = MagicMock()
    err_mock = MagicMock()
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", info_mock)
    monkeypatch.setattr(main_window_workflow, "show_error_dialog", err_mock)

    win.show()
    assert win._closing is False
    win.close()
    assert win._closing is True

    main_window_workflow.on_worker_finished(win, {"registered_dir": str(tmp_path)})
    main_window_workflow.on_worker_failed(win, "boom", "trace")
    main_window_workflow.on_worker_cancelled(win)
    main_window_workflow.cleanup_worker(win)
    info_mock.assert_not_called()
    err_mock.assert_not_called()

    # Re-showing resets _closing; post-deleteLater C++ deletion must still guard callbacks
    win.show()
    assert win._closing is False
    win.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    QtWidgets.QApplication.processEvents()
    main_window_workflow.on_worker_finished(win, {"registered_dir": str(tmp_path)})
    main_window_workflow.on_worker_failed(win, "boom")
    main_window_workflow.on_worker_cancelled(win)
    main_window_workflow.cleanup_worker(win)
    info_mock.assert_not_called()
    err_mock.assert_not_called()

