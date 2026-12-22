"""The sidebars must show every control at their narrowest width, and every slide row must be readable."""

from __future__ import annotations

import types
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6 import QtGui, QtWidgets

from valis_workstation.app import apply_theme
from valis_workstation.app import _load_stylesheet
from valis_workstation.layout_constants import LEFT_SIDEBAR_MIN, RIGHT_SIDEBAR_MIN
from valis_workstation.ui.layer_controls_dock import LayerControlsDock
from valis_workstation.ui.project_dock import ProjectDock

REPO = Path(__file__).resolve().parent.parent
SCROLLBAR = 14


@pytest.fixture
def themed_light_pc(qtbot):
    """The app's theme on a computer whose own colours are light."""
    app = QtWidgets.QApplication.instance()
    sheet, palette = app.styleSheet(), app.palette()
    light = QtGui.QPalette(QtGui.QColor("#f0f0f0"))
    light.setColor(QtGui.QPalette.ColorRole.AlternateBase, QtGui.QColor("#ffffff"))
    app.setPalette(light)
    apply_theme(_load_stylesheet(REPO), app)
    yield app
    app.setStyleSheet(sheet)
    app.setPalette(palette)


def _show(qtbot, dock, width, height=360):
    """Show the dock content the way the main window does: in a scroll area of the sidebar's width."""
    area = QtWidgets.QScrollArea()
    qtbot.addWidget(area)
    area.setWidgetResizable(True)
    area.setWidget(dock.widget())
    area.resize(width, height)
    area.show()
    qtbot.wait(20)
    return area


def _layers():
    return [
        types.SimpleNamespace(name=f"Registered: Patient07_block_B_slide_{n}", visible=True, opacity=0.5,
                              colormap=types.SimpleNamespace(name="gray"))
        for n in ("01_HE", "02_CD3", "03_CD20")
    ]


def test_layer_buttons_and_columns_fit_the_sidebar(qtbot, themed_light_pc) -> None:
    layers = _layers()
    dock = LayerControlsDock(types.SimpleNamespace(layers=layers))
    qtbot.addWidget(dock)
    area = _show(qtbot, dock, RIGHT_SIDEBAR_MIN)
    assert area.horizontalScrollBar().maximum() == 0

    for button in (dock.solo_button, dock.show_all_button, dock.reset_opacity_button):
        assert button.width() >= button.sizeHint().width()
    table = dock.table_widget
    assert table.horizontalScrollBar().maximum() == 0, "Opacity and Colormap must be visible without scrolling"
    assert table.item(1, 1).toolTip() == layers[1].name

    dock.solo_button.click()
    assert [layer.visible for layer in layers] == [True, False, False]
    dock.show_all_button.click()
    dock.reset_opacity_button.click()
    assert all(layer.visible and layer.opacity == 1.0 for layer in layers)


def test_project_buttons_fit_the_sidebar(qtbot, themed_light_pc) -> None:
    dock = ProjectDock()
    qtbot.addWidget(dock)
    assert dock.widget().minimumSizeHint().width() + SCROLLBAR <= LEFT_SIDEBAR_MIN


def test_every_slide_row_is_readable(qtbot, themed_light_pc) -> None:
    dock = ProjectDock()
    qtbot.addWidget(dock)
    dock.set_slides([Path(f"slide_{n:02d}.tif") for n in range(4)])
    rows = dock.widget().findChild(QtWidgets.QListWidget, "projectListWidget")
    area = _show(qtbot, dock, 300, 500)
    assert area.isVisible()
    image = rows.viewport().grab().toImage()
    for i in range(4):
        rect = rows.visualItemRect(rows.item(i))
        background = image.pixelColor(rect.right() - 6, rect.center().y())
        assert background.lightness() < 90, f"row {i} is {background.name()} behind light text"
