from __future__ import annotations

from PySide6 import QtCore, QtWidgets

WELCOME_STEPS: list[tuple[str, str]] = [
    ("Load", "Open a folder that contains the slide images you want to align (at least 2). "
             "You can also drag a folder into this window."),
    ("Configure", "Check the settings on the right. The defaults suit most slide sets, "
                  "so you can usually leave them as they are."),
    ("Register", "Press Run Registration (Ctrl+R). VALIS aligns the slides; "
                 "progress is shown at the bottom."),
    ("Review", "Inspect the result with Blink, the Quality Report and other Tools, "
               "then export or merge the aligned slides."),
]


class WelcomePanel(QtWidgets.QWidget):
    """Getting-started page shown in the centre until slides are loaded.

    ``viewer_note`` is an optional, deliberately low-key footnote (for example
    that the napari viewer is not installed) so that a missing optional
    component never reads as the main message of the first screen.
    """

    open_folder_requested = QtCore.Signal()
    guided_registration_requested = QtCore.Signal()

    def __init__(self, viewer_note: str = "", parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("WelcomePanel")
        self.setAccessibleName("Welcome Panel")
        self.setAccessibleDescription(
            "Getting-started workspace panel showing workflow steps, slide load status, and folder picker action."
        )
        self._slide_count = 0
        # The content lives in a frameless scroll area so a short window
        # scrolls the steps instead of clipping them.
        frame_layout = QtWidgets.QVBoxLayout(self)
        frame_layout.setContentsMargins(0, 0, 0, 0)
        scroll = QtWidgets.QScrollArea()
        scroll.setObjectName("WelcomeScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(
            QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        scroll.viewport().setAutoFillBackground(False)
        self._scroll_area = scroll
        inner = QtWidgets.QWidget()
        inner.setObjectName("WelcomeInner")
        scroll.setWidget(inner)
        frame_layout.addWidget(scroll)
        outer = QtWidgets.QVBoxLayout(inner)
        outer.addStretch(1)

        card = QtWidgets.QWidget()
        card.setObjectName("WelcomeCard")
        card.setMaximumWidth(560)
        layout = QtWidgets.QVBoxLayout(card)
        layout.setSpacing(10)

        title = QtWidgets.QLabel("<h2>Welcome to VALIS Workstation</h2>")
        title.setObjectName("WelcomeTitle")
        title.setAccessibleName("Welcome Title")
        title.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        self._title_label = title

        intro = QtWidgets.QLabel(
            "Line up a series of tissue slides (for example serial sections or "
            "different stains of the same sample) so they overlay precisely."
        )
        intro.setObjectName("WelcomeIntro")
        intro.setAccessibleName("Welcome Introduction")
        intro.setWordWrap(True)
        intro.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(intro)

        self._status_label = QtWidgets.QLabel("")
        self._status_label.setObjectName("WelcomeStatus")
        self._status_label.setAccessibleName("Loaded Slide Status")
        self._status_label.setWordWrap(True)
        self._status_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self._status_label.setVisible(False)
        layout.addWidget(self._status_label)

        self._open_button = QtWidgets.QPushButton("Open Slide Folder... (Ctrl+O)")
        self._open_button.setObjectName("WelcomeOpenButton")
        self._open_button.setProperty("primary", True)
        self._open_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._open_button.setToolTip("Choose a folder containing your slide images")
        self._open_button.setAccessibleName("Open slide folder")
        self._open_button.setAccessibleDescription(
            "Opens a folder picker to load whole-slide or microscopy images for registration."
        )
        self._open_button.clicked.connect(self.open_folder_requested.emit)
        layout.addWidget(self._open_button)

        self._guided_button = QtWidgets.QPushButton("Register a Slide Set…")
        self._guided_button.setObjectName("WelcomeGuidedRegistrationButton")
        self._guided_button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._guided_button.setAccessibleName("Register a slide set (guided)")
        self._guided_button.setAccessibleDescription(
            "Choose loaded slides, a folder, or the bundled example and review the plan before registering."
        )
        self._guided_button.setToolTip("Guided registration: choose slides and review a new output folder")
        self._guided_button.clicked.connect(self.guided_registration_requested.emit)
        layout.addWidget(self._guided_button)

        steps = "".join(
            f"<p><b>{i}. {name}</b> - {text}</p>"
            for i, (name, text) in enumerate(WELCOME_STEPS, start=1)
        )
        self._intro = intro
        self._steps_label = QtWidgets.QLabel(steps)
        self._steps_label.setObjectName("WelcomeSteps")
        self._steps_label.setAccessibleName("Workflow Steps Guide")
        self._steps_label.setWordWrap(True)
        layout.addWidget(self._steps_label)

        self._viewer_note_label: QtWidgets.QLabel | None = None
        if viewer_note:
            note = QtWidgets.QLabel(viewer_note)
            note.setWordWrap(True)
            note.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            note.setStyleSheet("color: #a0a0a0;")
            note.setAccessibleName("Viewer availability note")
            note.setObjectName("WelcomeViewerNote")
            layout.addWidget(note)
            self._viewer_note_label = note

        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        row.addWidget(card)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(1)

    def set_slide_count(self, count: int) -> None:
        """Reflect how many slides are loaded so the page never goes stale."""
        self._slide_count = max(0, int(count))
        if self._slide_count <= 0:
            self._status_label.setText("")
            self._status_label.setVisible(False)
            self._intro.setVisible(True)
            self._open_button.setText("Open Slide Folder... (Ctrl+O)")
            return
        if self._slide_count == 1:
            text = (
                "<b>1 slide loaded.</b> Registration aligns slides to each other, "
                "so add at least one more: open a folder with 2 or more slides."
            )
        else:
            text = (
                f"<b>{self._slide_count} slides loaded.</b> Next: check the settings on the right, "
                "then press Run Registration (Ctrl+R)."
            )
        self._status_label.setText(text)
        self._status_label.setVisible(True)
        self._intro.setVisible(False)
        self._open_button.setText("Open a Different Folder...")

    # ================================================================== #
    #  Public Properties & Ergonomics Helpers                            #
    # ================================================================== #

    @property
    def scroll_area(self) -> QtWidgets.QScrollArea:
        """Public access to the welcome scroll area."""
        return self._scroll_area

    @property
    def title_label(self) -> QtWidgets.QLabel:
        """Public access to the welcome title label."""
        return self._title_label

    @property
    def intro_label(self) -> QtWidgets.QLabel:
        """Public access to the introductory description label."""
        return self._intro

    @property
    def status_label(self) -> QtWidgets.QLabel:
        """Public access to the dynamic slide count status label."""
        return self._status_label

    @property
    def open_button(self) -> QtWidgets.QPushButton:
        """Public access to the Open Slide Folder button."""
        return self._open_button

    @property
    def guided_button(self) -> QtWidgets.QPushButton:
        """Optional guided registration action on the welcome page."""
        return self._guided_button

    @property
    def steps_label(self) -> QtWidgets.QLabel:
        """Public access to the workflow steps label."""
        return self._steps_label

    @property
    def viewer_note_label(self) -> QtWidgets.QLabel | None:
        """Public access to the optional viewer availability note label."""
        return self._viewer_note_label

    def slide_count(self) -> int:
        """Return the last recorded slide count."""
        return self._slide_count

    def status_text(self) -> str:
        """Return the current slide status message text."""
        return self._status_label.text()

    def is_status_visible(self) -> bool:
        """Return True if the dynamic slide status banner is visible."""
        return not self._status_label.isHidden()

    def open_button_text(self) -> str:
        """Return the current label of the folder picker button."""
        return self._open_button.text()

    def viewer_note_text(self) -> str:
        """Return the viewer availability footnote text, or empty string."""
        return self._viewer_note_label.text() if self._viewer_note_label is not None else ""

    def trigger_open_folder(self) -> None:
        """Programmatically trigger the Open Slide Folder button."""
        self._open_button.click()
