"""Tests for WelcomePanel accessibility metadata, public properties, and ergonomics."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6 import QtCore
from valis_workstation.main_window import MainWindow
from valis_workstation.ui.welcome_panel import WelcomePanel
from valis_workstation.utils.qt_logging import QtLogEmitter


def test_welcome_panel_accessibility_properties_and_ergonomics(qtbot) -> None:
    panel = WelcomePanel(viewer_note="Optional Napari 3D viewer is not installed.")
    qtbot.addWidget(panel)

    assert panel.objectName() == "WelcomePanel"
    assert panel.accessibleName() == "Welcome Panel"
    assert len(panel.accessibleDescription()) > 0

    assert panel.scroll_area.objectName() == "WelcomeScroll"
    assert panel.title_label.objectName() == "WelcomeTitle"
    assert panel.title_label.accessibleName() == "Welcome Title"
    assert panel.intro_label.objectName() == "WelcomeIntro"
    assert panel.intro_label.accessibleName() == "Welcome Introduction"
    assert panel.status_label.objectName() == "WelcomeStatus"
    assert panel.status_label.accessibleName() == "Loaded Slide Status"
    assert panel.steps_label.objectName() == "WelcomeSteps"
    assert panel.steps_label.accessibleName() == "Workflow Steps Guide"
    assert panel.open_button.objectName() == "WelcomeOpenButton"
    assert panel.open_button.accessibleName() == "Open slide folder"
    assert len(panel.open_button.accessibleDescription()) > 0
    assert panel.open_button.cursor().shape() == QtCore.Qt.CursorShape.PointingHandCursor
    assert panel.guided_button.accessibleName() == "Register a slide set (guided)"
    assert panel.guided_button.accessibleDescription()
    guided = []
    panel.guided_registration_requested.connect(lambda: guided.append(True))
    panel.guided_button.click()
    assert guided == [True]
    assert panel.viewer_note_label is not None
    assert panel.viewer_note_text() == "Optional Napari 3D viewer is not installed."

    # Initial empty state
    assert panel.slide_count() == 0
    assert panel.is_status_visible() is False
    assert panel.status_text() == ""
    assert "Open Slide Folder" in panel.open_button_text()

    # Single slide state
    panel.set_slide_count(1)
    assert panel.slide_count() == 1
    assert panel.is_status_visible() is True
    assert "1 slide loaded" in panel.status_text()
    assert "Different Folder" in panel.open_button_text()

    # Multi-slide state
    panel.set_slide_count(4)
    assert panel.slide_count() == 4
    assert "4 slides loaded" in panel.status_text()

    # Reset back to empty
    panel.set_slide_count(0)
    assert panel.slide_count() == 0
    assert panel.is_status_visible() is False
    assert panel.status_text() == ""
    assert "Open Slide Folder" in panel.open_button_text()

    # Signal trigger
    triggered: list[bool] = []
    panel.open_folder_requested.connect(lambda: triggered.append(True))
    panel.trigger_open_folder()
    assert triggered == [True]


def test_main_window_exposes_welcome_panel_property(qtbot, tmp_path, monkeypatch) -> None:
    import importlib.util
    real_find_spec = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a, **k: None if name == "napari" else real_find_spec(name, *a, **k))
    window = MainWindow(
        repo_root=tmp_path,
        log_emitter=QtLogEmitter(),
        simple_elastix_available=False,
    )
    qtbot.addWidget(window)
    assert isinstance(window.welcome_panel, WelcomePanel)


def test_welcome_and_toolbar_open_same_single_guided_task(qtbot, tmp_path, monkeypatch):
    import importlib.util
    from PySide6 import QtGui, QtWidgets
    from valis_workstation.ui.dialogs.registration_wizard import RegistrationWizard

    real_find_spec = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a, **k: None if name == "napari" else real_find_spec(name, *a, **k))
    window = MainWindow(tmp_path, QtLogEmitter(), simple_elastix_available=False)
    qtbot.addWidget(window)
    window.show()
    panel = window.welcome_panel
    toolbar = window.findChild(QtWidgets.QToolBar, "QuickActionsToolbar")
    action = window.findChild(QtGui.QAction, "registerSlideSetAction")
    assert action in toolbar.actions()
    assert panel.guided_button.isEnabled()
    panel.guided_button.click()
    first = window.findChild(RegistrationWizard, "registerSlideSetWizard")
    assert first is not None and first.isVisible()
    action.trigger()
    assert [w for w in window.findChildren(RegistrationWizard) if w.isVisible()] == [first]
    first.reject()
    qtbot.wait(50)
    window._set_registration_running(True)
    assert not action.isEnabled()
    assert not panel.guided_button.isEnabled()
    window._set_registration_running(False)
    assert action.isEnabled()
    assert panel.guided_button.isEnabled()
    assert not (tmp_path / "output").exists()
