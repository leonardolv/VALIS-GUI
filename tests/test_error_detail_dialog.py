"""Tests for ErrorDetailDialog accessibility, tooltips, hand cursors, clipboard copy, and headless safety."""

from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from valis_workstation.ui.dialogs.error_detail_dialog import (
    ErrorDetailDialog,
    show_error_dialog,
)


def test_error_detail_dialog_accessibility_and_tooltips(qtbot):
    dialog = ErrorDetailDialog(
        error_message="Sample registration error",
        technical_details="Traceback (most recent call last):\n  File ...",
        log_excerpt="2026-10-02 INFO Step 1\n2026-10-02 ERROR Step 2",
    )
    qtbot.addWidget(dialog)

    # Check button attributes
    assert dialog.copy_btn.accessibleName() == "Copy Error Details to Clipboard"
    assert dialog.copy_btn.cursor().shape() == QtCore.Qt.CursorShape.PointingHandCursor
    assert "clipboard" in dialog.copy_btn.toolTip().lower()

    assert dialog.report_btn.accessibleName() == "Report Issue on GitHub"
    assert dialog.report_btn.cursor().shape() == QtCore.Qt.CursorShape.PointingHandCursor
    assert "github" in dialog.report_btn.toolTip().lower()

    assert dialog.close_btn.accessibleName() == "Close Error Details Dialog"
    assert dialog.close_btn.cursor().shape() == QtCore.Qt.CursorShape.PointingHandCursor
    assert "close" in dialog.close_btn.toolTip().lower()

    # Check details group
    assert dialog.details_group is not None
    assert dialog.details_group.accessibleName() == "Technical Details Collapsible Group"
    assert dialog.details_group.cursor().shape() == QtCore.Qt.CursorShape.PointingHandCursor

    assert dialog.details_text is not None
    assert dialog.details_text.accessibleName() == "Technical Error Details and Log Excerpt"


def test_error_detail_dialog_copy_action(qtbot):
    dialog = ErrorDetailDialog(
        error_message="Test message",
        technical_details="Traceback details",
        log_excerpt="Log lines",
    )
    qtbot.addWidget(dialog)

    dialog.copy_btn.click()
    assert dialog.copy_btn.text() == "✓ Copied!"
    clipboard_text = QtWidgets.QApplication.clipboard().text()
    assert "Test message" in clipboard_text
    assert "Traceback details" in clipboard_text
    assert "Log lines" in clipboard_text


def test_error_detail_dialog_report_issue_headless_safety(qtbot):
    dialog = ErrorDetailDialog(
        error_message="Test message",
    )
    qtbot.addWidget(dialog)
    # Under offscreen / pytest mode, report_btn click should return safely without browser popup
    dialog.report_btn.click()


def test_show_error_dialog_headless_safety(qtbot, tmp_path):
    parent = QtWidgets.QWidget()
    qtbot.addWidget(parent)

    log_file = tmp_path / "test.log"
    log_file.write_text("line 1\nline 2\n", encoding="utf-8")

    # show_error_dialog should not block in offscreen / pytest environment
    show_error_dialog(
        parent,
        error_message="Headless error message",
        exception=RuntimeError("Test exception"),
        log_file=log_file,
    )


def test_copy_button_label_survives_a_double_click(qtbot):
    dialog = ErrorDetailDialog(error_message="e", technical_details="t", log_excerpt="l")
    qtbot.addWidget(dialog)
    dialog.copy_btn.click()
    dialog.copy_btn.click()
    qtbot.waitUntil(lambda: dialog.copy_btn.text() == "Copy to Clipboard", timeout=4000)


def test_technical_details_hidden_until_group_is_expanded(qtbot):
    from valis_workstation.ui.dialogs.error_detail_dialog import ErrorDetailDialog

    dialog = ErrorDetailDialog("boom", "trace", "log")
    qtbot.addWidget(dialog)
    dialog.show()
    assert dialog.details_text.isHidden()
    dialog.details_group.setChecked(True)
    assert not dialog.details_text.isHidden()
    dialog.details_group.setChecked(False)
    assert dialog.details_text.isHidden()


def test_show_error_dialog_accepts_technical_details(qtbot, tmp_path):
    parent = QtWidgets.QWidget()
    qtbot.addWidget(parent)

    log_file = tmp_path / "app.log"
    log_file.write_text("line A\nline B\n", encoding="utf-8")

    show_error_dialog(
        parent,
        error_message="Registration failed: out of memory",
        technical_details="Traceback (most recent call last):\nMemoryError: OOM",
        log_file=log_file,
    )

    dialogs = parent.findChildren(ErrorDetailDialog)
    assert len(dialogs) == 1
    dlg = dialogs[0]
    assert dlg.error_message_text() == "Registration failed: out of memory"
    assert dlg.has_technical_details() is True
    assert "MemoryError: OOM" in dlg.technical_details_text()
    assert "line B" in dlg.technical_details_text()


def test_show_error_dialog_combines_exception_and_technical_details(qtbot):
    parent = QtWidgets.QWidget()
    qtbot.addWidget(parent)

    try:
        raise ValueError("bad slide")
    except ValueError as exc:
        show_error_dialog(
            parent,
            error_message="Combined error",
            exception=exc,
            technical_details="Context: stage=rigid",
        )

    dlg = parent.findChildren(ErrorDetailDialog)[0]
    details = dlg.technical_details_text()
    assert "Context: stage=rigid" in details
    assert "ValueError: bad slide" in details


def test_on_worker_failed_displays_error_dialog_without_type_error(
    qtbot, tmp_path, monkeypatch
):
    from valis_workstation.main_window import MainWindow
    from valis_workstation.ui import main_window_workflow
    from valis_workstation.utils.qt_logging import QtLogEmitter

    monkeypatch.setattr(MainWindow, "_build_central_widget", lambda self: QtWidgets.QWidget())
    log_dir = tmp_path / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    (log_dir / "valis_workstation.log").write_text(
        "2026-12-05 ERROR Pipeline crashed\n", encoding="utf-8"
    )

    win = MainWindow(tmp_path, QtLogEmitter(), simple_elastix_available=False)
    qtbot.addWidget(win)

    main_window_workflow.on_worker_failed(
        win,
        "Pipeline crashed",
        "Traceback (most recent call last):\nRuntimeError: Pipeline crashed",
    )

    assert win.status_dock.stage_text() == "Failed"
    assert "Registration failed" in win.statusBar().currentMessage()
    dialogs = win.findChildren(ErrorDetailDialog)
    assert len(dialogs) == 1
    assert "Pipeline crashed" in dialogs[0].error_message_text()
    assert "RuntimeError: Pipeline crashed" in dialogs[0].technical_details_text()
    assert "ERROR Pipeline crashed" in dialogs[0].technical_details_text()
    win.status_dock._timing_timer.stop()


def test_error_detail_dialog_copy_timer_stops_on_accept_and_close(qtbot):
    dialog = ErrorDetailDialog(error_message="boom", technical_details="trace")
    qtbot.addWidget(dialog)

    assert dialog._copy_reset_timer.parent() is dialog
    dialog.trigger_copy()
    assert dialog._copy_reset_timer.isActive() is True

    dialog.accept()
    assert dialog._copy_reset_timer.isActive() is False

    dialog.show()
    dialog.trigger_copy()
    assert dialog._copy_reset_timer.isActive() is True

    dialog.close()
    assert dialog._copy_reset_timer.isActive() is False
