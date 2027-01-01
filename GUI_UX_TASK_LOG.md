# GUI & UX Maintenance Log

## In Progress

### GUI-20270101-merge-output
- 2027-01-01T00:55Z | Claude | claude/ecstatic-bell-letatc | base d138537 | RUN-20270101T0055Z-claude. A failed merge must keep the earlier merged slide, and success needs a real file.
- **Problem**: Merge Slides wrote straight onto the file the user agreed to replace. On a full disk the earlier merged slide became an unreadable file. The app also never checked that a file was written.
- **Fix**: `merge_registered_slides` writes in a temporary folder next to the result, checks the file, and only then replaces the earlier one. A late cancel discards the new file. Pixels, settings and names do not change.
- **Verification**: real libvips and the real `save_ome_tiff` on a 150 KB test drive: `main` left a broken file, this branch kept the earlier slide. Normal merges read back with identical pixels. Eight new test cases. Full suite on Linux, Python 3.12: 762 passed. Ten of them build VALIS settings and need model weights that could not be downloaded here, so they ran with untrained weights. Manual and Tutorial updated.
- **Not checked**: a complete registration and merge of real slides.

## Blocked / Needs Review

## Completed

- 2026-12-22T22:16:53.891Z - Dot, GUI-20261223-VA1; branch feat/guided-review-transparency, base 7b9a73af. Clarify existing guided registration fallbacks and requested settings; no pipeline, source, numerical or output-format changes. Full GUI CI pending; local attached cloud is read-only and lacks PySide6. Python syntax checked. See draft PR for exact test status.
  [Reconciled 2026-12-31 by Claude: PR #79 merged]

### Task: Replace remaining Yes/No confirmation prompts with action-verb buttons and clean up QualityReportDialog context menu (2026-12-30T15:18:00Z)
- **Completed**: 2026-12-30
- **Problem / Root Cause**:
  - `ProjectDock._clear_all_slides()` (`src/valis_workstation/ui/project_dock.py`), `PropertiesDock._delete_selected_preset()` (`src/valis_workstation/ui/properties_dock.py`), `PreferencesDialog._restore_defaults()` (`src/valis_workstation/ui/dialogs/preferences_dialog.py`), and `PerformanceStatsDialog._clear_thumbnail_cache()` (`src/valis_workstation/ui/dialogs/performance_stats_dialog.py`) still used generic `QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No` confirmation prompts instead of explicit action-verb buttons.
  - `QualityReportDialog._show_context_menu()` (`src/valis_workstation/ui/dialogs/quality_report.py`) did not call `menu.deleteLater()` after `menu.exec(...)`.
- **Solution & Code Changes**:
  - `src/valis_workstation/ui/project_dock.py`: Replaced `Yes | No` in `_clear_all_slides()` with `"Remove All"` (`AcceptRole`) and `"Cancel"` (`RejectRole`, default).
  - `src/valis_workstation/ui/properties_dock.py`: Replaced `Yes | No` in `_delete_selected_preset()` with `"Delete Preset"` (`AcceptRole`) and `"Cancel"` (`RejectRole`, default).
  - `src/valis_workstation/ui/dialogs/preferences_dialog.py`: Replaced `Yes | No` in `_restore_defaults()` with `"Restore Defaults"` (`AcceptRole`) and `"Cancel"` (`RejectRole`, default).
  - `src/valis_workstation/ui/dialogs/performance_stats_dialog.py`: Replaced `Yes | No` in `_clear_thumbnail_cache()` with `"Clear Cache"` (`AcceptRole`) and `"Cancel"` (`RejectRole`, default).
  - `src/valis_workstation/ui/dialogs/quality_report.py`: Wrapped `menu.exec(...)` in `try ... finally: menu.deleteLater()`.
  - `tests/test_project_dock_accessibility.py`, `tests/test_properties_dock_accessibility.py`, `tests/test_preferences_dialog_accessibility.py`, `tests/test_gui_components.py`, `tests/test_quality_report_dialog.py`: Added regression tests verifying action-verb button labels, `Cancel` defaults, and `menu.deleteLater()` scheduling.
- **Test Results & Verification Evidence** (`QT_QPA_PLATFORM=offscreen`, Python 3.14.3):
  - `ruff check` across all 10 modified files (`--select F821,F822,F823,E9,F63,F7,B023,F811`): `All checks passed!`.
  - `python -u -m pytest tests/test_project_dock_accessibility.py tests/test_properties_dock_accessibility.py tests/test_preferences_dialog_accessibility.py tests/test_quality_report_dialog.py tests/test_performance_monitoring_wiring.py tests/test_gui_components.py -v --tb=short`: `73 passed in 26.89s`.
  - `python -u -m pytest tests/test_gui_components.py tests/test_status_dock_accessibility.py tests/test_non_interactive_ui.py tests/test_main_window_lifecycle.py -q --tb=short`: `39 passed in 26.51s`.
- **Status**: Completed

### Task: Remove duplicate QuickTutorialDialog close button wiring and modernize StatusDock clear-log confirmation (2026-12-28T20:27:00Z)
- **Completed**: 2026-12-28
- **Problem / Root Cause**:
  - `QuickTutorialDialog.__init__()` (`src/valis_workstation/ui/dialogs/quick_tutorial_dialog.py`) duplicated `self._close_btn` configuration, `clicked.connect(self.accept)`, and `footer_layout.addWidget(self._close_btn)` twice in succession.
  - `StatusDock` (`src/valis_workstation/ui/status_dock.py`) wired `self._clear_log_button.clicked` directly to `_clear_log(force=False)`, did not schedule `menu.deleteLater()` on the log context `QMenu`, and used generic `QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No` instead of explicit action-verb buttons.
- **Solution & Code Changes**:
  - `src/valis_workstation/ui/dialogs/quick_tutorial_dialog.py`:
    - Removed the duplicated close-button setup, signal connection, and layout insertion.
  - `src/valis_workstation/ui/status_dock.py`:
    - Wrapped `self._clear_log_button.clicked` in `lambda _checked=False: self._clear_log()`.
    - Replaced `QMessageBox.question` `Yes | No` in `_clear_log()` with explicit `"Clear Log"` / `"Cancel"` action-verb buttons (default `"Cancel"`).
    - Ensured `_show_log_context_menu()` calls `menu.deleteLater()` in `finally:`.
  - `tests/test_status_dock_accessibility.py` & `tests/test_quick_tutorial_footer_style.py`:
    - Added `test_status_dock_clear_log_interactive_action_verbs_and_button_click` and `test_close_button_added_once_in_footer`.
- **Test Results & Verification Evidence** (`QT_QPA_PLATFORM=offscreen`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`):
  - `ruff check src/valis_workstation/ui/dialogs/quick_tutorial_dialog.py src/valis_workstation/ui/status_dock.py tests/test_status_dock_accessibility.py tests/test_quick_tutorial_footer_style.py --select F821,F822,F823,E9,F63,F7,B023,F811`: `All checks passed!`.
  - `.venv\Scripts\python.exe -u -m pytest -p pytestqt.plugin tests/test_status_dock_accessibility.py tests/test_status_dock_timing.py tests/test_quick_tutorial_footer_style.py tests/test_quick_tutorial_dialog_timer.py tests/test_quick_tutorial_run_step.py tests/test_gui_components.py -q --tb=short`: `43 passed in 8.63s`.
  - `.venv\Scripts\python.exe -u -m pytest -p pytestqt.plugin tests/test_non_interactive_ui.py tests/test_main_window_lifecycle.py tests/test_all_features.py tests/test_first_run_wizard_and_analysis_plot.py -q --tb=short`: `137 passed in 31.55s`.
- **Status**: Completed

### Task: Fit ProjectDock buttons and LayerControlsDock table columns within minimum sidebar widths on Windows (GUI-20261223-sidebar-fit)
- **Completed**: 2026-12-23
- **Problem / Root Cause**:
  - `ProjectDock` (`src/valis_workstation/ui/project_dock.py`) placed `Remove Selected` and `Clear All` side-by-side in an `QHBoxLayout`, forcing `minimumSizeHint().width()` to 382 px against `LEFT_SIDEBAR_MIN = 260` px on Windows.
  - `LayerControlsDock` (`src/valis_workstation/ui/layer_controls_dock.py`) placed `Solo Selected` (194 px) beside `Lock edits` (142 px), exceeding `RIGHT_SIDEBAR_MIN = 340` px (354 px, 16 px horizontal scrollbar overflow), and used `ResizeToContents` on `Visible` and `Opacity` widget columns, defaulting each to 105 px and pushing `Opacity` and `Colormap` off-screen.
- **Solution & Code Changes**:
  - `src/valis_workstation/ui/project_dock.py`:
    - Stacked `Remove Selected` and `Clear All` vertically in a `QVBoxLayout` so `ProjectDock` fits cleanly inside `LEFT_SIDEBAR_MIN` (260 px).
  - `src/valis_workstation/ui/layer_controls_dock.py`:
    - Arranged action buttons across 3 compact grid rows (`Show All` + `Lock edits` on row 0, `Solo Selected` spanning row 1, `Reset Opacity` spanning row 2) so all controls fit within 340 px.
    - Lowered table header `minimumSectionSize` to 32 px and set `Fixed` widths on `Visible` (54 px) and `Opacity` (68 px) while keeping `Name` stretched (`ElideMiddle`) and `Colormap` sized to contents.
- **Test Results & Verification Evidence** (`QT_QPA_PLATFORM=offscreen`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`):
  - `python -m ruff check src/valis_workstation/ui/project_dock.py src/valis_workstation/ui/layer_controls_dock.py --select F821,F822,F823,E9,F63,F7,B023,F401,F841,F811`: `All checks passed!` (0 errors).
  - `.venv\Scripts\python.exe -u -m pytest -p pytestqt.plugin tests/test_sidebar_fit.py tests/test_project_dock_accessibility.py tests/test_layer_controls_dock_accessibility.py tests/test_gui_components.py tests/test_main_window_lifecycle.py -q --tb=short`: `37 passed in 4.54s` (0 failures, 0 errors).
- **Status**: Completed

### Task: Guard ValisWorker registration callbacks against closed/deleted MainWindow
- **Completed**: 2026-12-23
- **Problem / Root Cause**:
  - `src/valis_workstation/ui/main_window_workflow.py` (`on_worker_finished`, `on_worker_failed`, `on_worker_cancelled`, `cleanup_worker`, and `start_registration_from_context` `started`/`progress`/`stage_changed` lambdas) did not check whether `MainWindow` was closing (`_closing`) or C++-deleted (`shiboken6.isValid`), allowing late worker signals arriving during or after window close to mutate destroyed UI widgets or show completion/error dialogs.
  - `MainWindow.showEvent()` (`src/valis_workstation/main_window.py`) did not reset `self._closing = False` if a closed window was shown again.
- **Solution & Code Changes**:
  - `src/valis_workstation/ui/main_window_workflow.py`:
    - Added `_is_window_closing_or_deleted(window)` checking `window._closing` and `shiboken6.isValid(window)`.
    - Guarded `on_worker_finished`, `on_worker_failed`, `on_worker_cancelled`, `cleanup_worker` (while still clearing `_worker_thread`/`_worker`/`_guided_output_marker`), and `_on_started`/`_on_progress`/`_on_stage` callbacks.
  - `src/valis_workstation/main_window.py`:
    - Reset `self._closing = False` in `showEvent()`.
  - `tests/test_main_window_lifecycle.py`:
    - Added `test_registration_worker_callbacks_guarded_after_close_and_delete` verifying no-op safety after `close()` and `deleteLater()` + `DeferredDelete` flush.
- **Test Results & Verification Evidence** (`QT_QPA_PLATFORM=offscreen`):
  - `python -m ruff check src/valis_workstation/ui/main_window_workflow.py src/valis_workstation/main_window.py tests/test_main_window_lifecycle.py --select F821,F822,F823,E9,F63,F7,B023,F401,F841`: `All checks passed!` (0 errors).
  - `python -m pytest tests/test_main_window_lifecycle.py -q --tb=short`: `5 passed in 11.37s`.
  - Full suite (pre-DeferredDelete test fix) + targeted batch (`test_main_window_lifecycle.py`, `test_error_detail_dialog.py`, `test_merge_slides_run.py`, `test_all_features.py`): 735 passed on full run; 5 pre-existing failures (`3` `pyvips` missing in `test_registration_wizard.py`, `2` Windows font-width in `test_sidebar_fit.py`) verified failing identically on `origin/main` (`7b9a73a`).
- **Status**: Completed

### 2026-12-22T23:47:00Z - GUI-20261222-guided-review-context (Dot)
- Guided runs intentionally retain the original Project list and settings. The empty state previously said No slides yet even when the guided run finished. Label the list Project slides, explain separate guided inputs, and show a completion hint. Normal runs retain their existing Review hint. No registration/output logic changed.
- Independent review confirmed no production overlap with #79; two new tests failed on base at the missing hint, passed on patch, and a normal-run control passed. Local isolated PySide6 GUI/reader/validation/lifecycle suites: 76 passed; 17 compact/accessibility tests passed at 150% scale. Actual themed 1280x650 mock-result layout inspected, not a real local registration. Full engine suite not run. Added actual guided Windows smoke assertion and focused CI tests; draft CI pending.

### Task GUI-20261222-VA1: Layer buttons were cut off at every size, and every second slide name was unreadable on a light-mode PC
- **Completed**: 2026-12-22 01:00 UTC, Claude, base `8d08bff`, branch `claude/ecstatic-bell-hka2gn`, PR open, not merged
- **Problem / Root Cause**:
  - The Layers tab put Search, Lock edits and three buttons on one line that needs about 540 px; the right sidebar is at most 520. Reset Opacity and Show All were never fully visible, and the Opacity and Colormap columns needed scrolling (`resizeColumnsToContents` overruled the stretching name column).
  - The slide list had no colour for alternate rows, so Qt used the one from the system: white behind light text.
  - The left sidebar could be 15 px narrower than its two buttons.
- **Solution**: `layer_controls_dock.py` (search row plus a 2 x 2 grid, all four columns fit, names shortened in the middle with a tooltip), `adobe_dark.qss`, `high_contrast_overrides.qss`, `layout_constants.py` (left minimum 260), `project_dock.py`, Manual and Tutorial.
- **Verification** (Linux, offscreen): new `tests/test_sidebar_fit.py`: 3 of 3 fail on the base, 3 pass now. Full suite 706 passed, 15 failed, 4 errors: the same tests fail on the base in this sandbox (10 need a model download that is blocked). Screenshot at 1280 x 650 inspected with stand-in layers, because the sandbox has no OpenGL for napari. Not checked on Windows.
- **Status**: Completed

### Task GUI-20261221-VA1: Merge Slides opened its result dialog in the worker thread and had no progress or cancel
- **Completed**: 2026-12-21 20:20 UTC
- **Owner**: Claude (branch `claude/ecstatic-bell-5tptc0`, base `2f7ff9d`, PR open, not merged)
- **Affected user**: someone with registered slides who runs Tools -> Merge Slides.
- **Problem / Root Cause**: `_merge_slides()` connected the worker's `finished` and `failed` signals to plain nested functions. PySide runs those in the emitting thread, so "Merge Complete" and "Merge Failed" were created in the worker thread (Qt warned "Cannot create children for a parent that is in a different thread"), which can hang or crash the app. The merge service already supported progress and cancellation, but neither was connected to the window.
- **Solution & Code Changes**:
  - `src/valis_workstation/workers/merge_worker.py` (new): `MergeWorker` with `progress`, `finished`, `failed` and `cancelled` signals and a thread-safe `cancel()`.
  - `src/valis_workstation/main_window.py`: results go to slots of the window, so dialogs open in the GUI thread. A Merge Slides progress box shows the stage and offers Cancel. Closing the window during a merge opens no dialog. The worker is deleted once, after its thread has ended.
  - `VALIS-GUI-Manual.html` and `VALIS-GUI-Tutorial.html` (recipe C): progress, cancel and recovery.
- **Verification** (`QT_QPA_PLATFORM=offscreen`): new `tests/test_merge_slides_run.py` (4 tests, all fail on the base; 25 repeated runs without a failure). Full suite 718 passed (base 714 passed). Screenshots checked at 1024x700 and 1600x950.
- **Not verified**: a real merge (valis, pyvips and napari are not installed here; the merge service is replaced in the tests) and Windows. The merged pixels are not affected by this change.
- **Known limit**: VALIS cannot be interrupted while writing the file. Closing the window still ends a merge by force after 2 seconds, which can leave an incomplete output file.
- **Status**: Completed

### Task: Replace remaining QTimer.singleShot callbacks in app startup and dialogs with parented stop-on-close timers
- **Completed**: 2026-12-21
- **Problem / Root Cause**:
  - `src/valis_workstation/app.py` scheduled `main_window._show_quick_tutorial` via an unparented `QtCore.QTimer.singleShot(100, ...)`, which could still fire if `MainWindow` closed before the 100 ms delay elapsed.
  - `DiagnosticsDialog._copy_to_clipboard()`, `ErrorDetailDialog._copy_to_clipboard()`, and `QualityReportDialog._copy_table()` scheduled `QtCore.QTimer.singleShot(...)` callbacks for copy-button label restoration without restarting on rapid repeated clicks or stopping timers in `done()` / `closeEvent()`.
- **Solution & Code Changes**:
  - `src/valis_workstation/main_window.py` & `src/valis_workstation/app.py`:
    - Added parented single-shot `self._quick_tutorial_timer = QtCore.QTimer(self)` and `schedule_quick_tutorial()`, guarded `_show_quick_tutorial()` on `self._closing`, stopped `_quick_tutorial_timer` in `_stop_window_timers()`, and replaced `QTimer.singleShot` in `app.py` with `main_window.schedule_quick_tutorial()`.
  - `src/valis_workstation/ui/dialogs/diagnostics_dialog.py`, `src/valis_workstation/ui/dialogs/error_detail_dialog.py`, & `src/valis_workstation/ui/dialogs/quality_report.py`:
    - Replaced `QTimer.singleShot` copy-reset callbacks with parented single-shot `self._copy_reset_timer = QtCore.QTimer(self)` instances restarted on repeat clicks and stopped via `_stop_timers()` in both `done()` and `closeEvent()`.
  - `tests/test_main_window_lifecycle.py`, `tests/test_diagnostics_dialog.py`, `tests/test_error_detail_dialog.py`, & `tests/test_quality_report_dialog.py`:
    - Added regression tests covering `schedule_quick_tutorial()` timer cancellation on `MainWindow.close()`, parented copy-reset timer lifecycle across `accept()`/`reject()` and `close()`, and removed two unused imports in `tests/test_quality_report_dialog.py`.
- **Test Results & Verification Evidence**:
  - `python -m ruff check src/valis_workstation/app.py src/valis_workstation/main_window.py src/valis_workstation/ui/dialogs/diagnostics_dialog.py src/valis_workstation/ui/dialogs/error_detail_dialog.py src/valis_workstation/ui/dialogs/quality_report.py tests/test_main_window_lifecycle.py tests/test_diagnostics_dialog.py tests/test_error_detail_dialog.py tests/test_quality_report_dialog.py --select F821,F822,F823,E9,F63,F7,B023,F401,F841`: `All checks passed!` (0 errors).
  - `QT_QPA_PLATFORM=offscreen python -m pytest tests/ -q --tb=short --timeout=30`: `714 passed in 62.34s`, 0 errors.
- **Status**: Completed

### Task: Fix unparented layer-loading timers and closeEvent cleanup in MainWindow
- **Completed**: 2026-12-08
- **Problem / Root Cause**:
  - `MainWindow._load_registered_layers()` (`src/valis_workstation/main_window.py`) scheduled unparented `QtCore.QTimer.singleShot` callbacks for `_load_next()` and empty-folder progress dialog dismissal, and `MainWindow.showEvent()` used an unparented `QTimer.singleShot` for `_adapt_toolbars_to_width()`. Closing `MainWindow` mid-load cleared `self._viewer = None` while queued callbacks remained active, risking post-close `AttributeError` or `RuntimeError`.
  - `MainWindow.closeEvent()` also left `StatusDock._timing_timer` active and called `QtWidgets.QMessageBox.question()` without a headless guard when `ui/confirm_close` was enabled.
- **Solution & Code Changes**:
  - `src/valis_workstation/main_window.py`:
    - Added `_is_headless()` helper and guarded `ui/confirm_close` `QMessageBox.question` in `closeEvent()`.
    - Replaced unparented `QTimer.singleShot` calls with parented single-shot `QTimer(self)` instances (`_layer_load_timer`, `_layer_progress_close_timer`, `_toolbar_adapt_timer`), tracked `_closing` and `_layer_load_generation`, and added `_cancel_layer_loading()` and `_stop_window_timers()` invoked on `closeEvent()`.
  - `tests/test_main_window_lifecycle.py`:
    - Added regression tests covering mid-load close safety, empty-folder progress timer cancellation, timer cleanup on `close()`, and headless `confirm_close` bypass.
- **Test Results & Verification Evidence**:
  - `python -m ruff check src/valis_workstation/main_window.py tests/test_main_window_lifecycle.py --select F821,F822,F823,E9,F63,F7,B023,F401,F841`: 0 errors (`All checks passed!`).
  - `QT_QPA_PLATFORM=offscreen python -m pytest tests/ -q --tb=short`: 659 passed in 45.44s, 0 errors.
- **Status**: Completed

### Task: Fix on_worker_failed TypeError crash in show_error_dialog and stop StatusDock timing on failure
- **Completed**: 2026-12-05
- **Problem / Root Cause**: `main_window_workflow.on_worker_failed()` (`src/valis_workstation/ui/main_window_workflow.py`) invoked `show_error_dialog(..., technical_details=technical_details, ...)` when registration failed, but `show_error_dialog()` (`src/valis_workstation/ui/dialogs/error_detail_dialog.py`) only accepted `(parent, error_message, exception=None, log_file=None)`, raising `TypeError` instead of displaying `ErrorDetailDialog`. Additionally, `StatusDock.set_stage()` (`src/valis_workstation/ui/status_dock.py`) left `_run_started_at` active on `Failed` and `Cancelled` stages, causing the 1 s timer to keep advancing the elapsed/ETA readout after failure.
- **Solution & Code Changes**:
  - `src/valis_workstation/ui/dialogs/error_detail_dialog.py`:
    - Added `technical_details: str = ""` parameter to `show_error_dialog()`, combining it cleanly with any formatted `exception` traceback before constructing `ErrorDetailDialog`.
    - Added `errors="replace"` when reading `log_file` excerpts to avoid `UnicodeDecodeError` on malformed log bytes.
  - `src/valis_workstation/ui/status_dock.py`:
    - Updated `StatusDock.set_stage()` to clear `_run_started_at = None` when transitioning to `failed` or `cancelled` so elapsed/ETA updates stop cleanly.
  - `tests/test_error_detail_dialog.py`:
    - Added regression tests covering `show_error_dialog(..., technical_details=...)`, combined `exception` + `technical_details`, and `main_window_workflow.on_worker_failed()` end-to-end with `MainWindow`; removed unused `os` import.
  - `tests/test_status_dock_timing.py`:
    - Added parametrized regression tests verifying `set_stage("Failed")` and `set_stage("Cancelled")` clear `_run_started_at` and freeze timing updates.
- **Test Results & Verification Evidence**:
  - `python -m ruff check src/valis_workstation/ui/dialogs/error_detail_dialog.py tests/test_error_detail_dialog.py tests/test_status_dock_timing.py`: 0 errors (`All checks passed!`).
  - `python -m ruff check src/ tests/ --select F821,F822,F823,E9,F63,F7,B023`: 0 errors (`All checks passed!`).
  - `python -m ruff check src/ tests/`: 185 pre-existing errors (down from 187 baseline; 0 new findings in touched code).
  - `QT_QPA_PLATFORM=offscreen python -m pytest tests/ -q --tb=short`: 656 passed in 47.61s, 0 errors.
- **Status**: Completed

### Task: WelcomePanel accessibility metadata, object names, public properties, ergonomics helpers, and MainWindow property
- **Completed**: 2026-12-05
- **Problem / Root Cause**: `WelcomePanel` (`src/valis_workstation/ui/welcome_panel.py`) lacked `accessibleName` and `accessibleDescription` metadata, standardized object names on title/intro/steps/card controls, public widget properties, ergonomic slide count/status/button queries, a programmatic `trigger_open_folder()` action, and a `MainWindow.welcome_panel` accessor; `set_slide_count(0)` also left prior status text behind when hiding the banner.
- **Solution & Code Changes**:
  - `src/valis_workstation/ui/welcome_panel.py`:
    - Configured accessible name (`Welcome Panel`) and description on `WelcomePanel`, plus accessible description on `WelcomeOpenButton`.
    - Standardized object names and accessible names (`WelcomeCard`, `WelcomeTitle`, `WelcomeIntro`, `WelcomeSteps`, `WelcomeStatus`).
    - Updated `set_slide_count()` to track `_slide_count` and clear `_status_label` text when `count <= 0`.
    - Exposed 7 public widget properties (`scroll_area`, `title_label`, `intro_label`, `status_label`, `open_button`, `steps_label`, `viewer_note_label`).
    - Added ergonomic query and trigger helpers (`slide_count()`, `status_text()`, `is_status_visible()`, `open_button_text()`, `viewer_note_text()`, `trigger_open_folder()`).
  - `src/valis_workstation/main_window.py`:
    - Exposed `welcome_panel` property on `MainWindow`.
  - `tests/test_welcome_panel_accessibility.py`:
    - Created dedicated unit tests covering accessibility metadata, object names, cursor shape, public properties, `set_slide_count()` transitions, `trigger_open_folder()`, and `MainWindow.welcome_panel`.
- **Test Results & Verification Evidence**:
  - `python -m ruff check src/ tests/ --select F821,F822,F823,E9,F63,F7,B023`: 0 errors (`All checks passed!`).
  - `QT_QPA_PLATFORM=offscreen python -m pytest tests/ -q --tb=short`: 651 passed in 43.95s, 0 errors.
- **Status**: Completed

### Task: SlidePreviewDock accessibility metadata, object names, public properties, ergonomics helpers, and action triggers
- **Completed**: 2026-11-22
- **Problem / Root Cause**: `SlidePreviewDock` lacked accessible descriptions, standardized object names for filter/sort/size controls, pointing hand cursors on interactive toggles/sliders, public widget properties, ergonomic state queries/setters for programmatic slide inspection/selection, and action triggers for automated navigation.
- **Solution & Code Changes**:
  - `src/valis_workstation/ui/slide_preview_dock.py`:
    - Configured explicit accessible name (`Slide Preview Dock`) and description on `SlidePreviewDock`.
    - Standardized explicit object names across controls: `slidePreviewContainer`, `slidePreviewHeader`, `slideFilterLabel`, `slideFilterEdit`, `slideSortLabel`, `slideSortCombo`, `slideSizeLabel`, `slideSizeSlider`, `slideSummaryLabel`, `slideGridViewBtn`, `slideListViewBtn`, `slideViewGroup`, `slideScrollArea`, and `slideGridContainer`.
    - Configured pointing hand cursor affordances across interactive controls (`slideSortCombo`, `slideSizeSlider`, `slideGridViewBtn`, and `slideListViewBtn`).
    - Standardized accessible names and descriptions on thumbnail card widgets (`SlideCard`, `SlideThumb`, `SlideName`).
    - Exposed 9 public widget property accessors: `header_label`, `filter_edit`, `sort_combobox`, `size_slider`, `summary_label`, `grid_view_button`, `list_view_button`, `scroll_area`, and `grid_container`.
    - Added 21 ergonomic state query and setter helpers: `has_slides()`, `slide_names()`, `visible_slide_count()`, `visible_slide_names()`, `selected_slide_name()`, `is_slide_selected()`, `select_slide()`, `filter_text()`, `set_filter_text()`, `clear_filter()`, `sort_mode()`, `set_sort_mode()`, `thumbnail_size()`, `set_thumbnail_size()`, `is_grid_view()`, `is_list_view()`, `set_view_mode()`, `summary_text()`, `slide_metadata()`, `slide_widget()`, and `slide_pixmap()`.
    - Added 5 programmatic action triggers: `trigger_grid_view()`, `trigger_list_view()`, `trigger_select_next()`, `trigger_select_previous()`, and `trigger_clear()`.
  - `src/valis_workstation/main_window.py`:
    - Exposed public dock properties on `MainWindow`: `slide_preview_dock`, `project_dock`, `properties_dock`, `status_dock`, and `layer_controls_dock`.
  - `tests/test_slide_preview_dock_accessibility.py`:
    - Created dedicated unit test suite validating dock metadata, object names, pointing hand cursors, public properties, ergonomic queries/setters, slide selection, filtering/sorting, view mode toggles, and action triggers.
- **Verification**: Verified headlessly with `python -m pytest tests/test_slide_preview_dock_accessibility.py tests/test_status_dock_accessibility.py tests/test_layer_controls_dock_accessibility.py tests/test_properties_dock_accessibility.py tests/test_project_dock_accessibility.py tests/test_save_options_dialog.py tests/test_preferences_dialog_accessibility.py tests/test_gui_components.py tests/test_thumbnail_cache.py tests/test_thumbnail_numpy_conversion.py -v` (84 passed in 12.36s, 0 errors) and full suite sweep `python -m pytest -v` (645 passed in 33.85s, 0 errors); ruff clean.
- **Status**: Completed

### Task: StatusDock accessibility metadata, object names, public properties, ergonomics helpers, headless dialog guards, and action triggers
- **Completed**: 2026-11-18
- **Changes**:
  - `src/valis_workstation/ui/status_dock.py`:
    - Added `_is_headless()` checking `QT_QPA_PLATFORM == "offscreen"`, `PYTEST_CURRENT_TEST`, or `HEADLESS == "1"`.
    - Configured accessible name (`Pipeline Status and Log Dock`) and description on `StatusDock`.
    - Standardized explicit object names across controls: `statusProgressBar`, `statusStageLabel`, `statusTimingLabel`, `statusLogHeader`, `statusLogFilterEdit`, `statusAutoScrollCheck`, `statusClearLogBtn`, `statusCopyLogBtn`, `statusCancelBtn`, and `statusLogConsole`.
    - Configured accessible names and pointing hand cursor affordances across interactive controls (`statusAutoScrollCheck`, `statusClearLogBtn`, `statusCopyLogBtn`, and `statusCancelBtn`).
    - Added headless execution safety guards for confirmation questions in `_clear_log` and file dialogs in `_save_log_as`.
    - Exposed 9 public widget property accessors: `progress_bar`, `stage_label`, `timing_label`, `filter_edit`, `auto_scroll_checkbox`, `clear_button`, `copy_button`, `cancel_button`, and `log_console`.
    - Added 14 ergonomic state query and setter helpers: `progress_value()`, `stage_text()`, `timing_text()`, `log_line_count()`, `log_lines()`, `log_text()`, `console_text()`, `filter_text()`, `set_filter_text()`, `is_auto_scroll_enabled()`, `set_auto_scroll_enabled()`, `is_cancel_visible()`, `append_log_line()`, and `_save_log_as()`.
    - Added 3 programmatic action triggers: `trigger_clear_log()`, `trigger_copy_log()`, and `trigger_cancel()`.
    - Wrapped cancel button disconnect in `warnings.catch_warnings()` to silence PySide6 RuntimeWarnings on empty slot disconnections.
  - `tests/test_status_dock_accessibility.py`:
    - Created comprehensive unit test suite validating dock metadata, object names, pointing hand cursors, public properties, ergonomic queries/setters, log filtering, copy/save log actions, and programmatic action triggers.
- **Verification**: Verified headlessly with `python -m pytest tests/test_status_dock_accessibility.py tests/test_layer_controls_dock_accessibility.py tests/test_properties_dock_accessibility.py tests/test_project_dock_accessibility.py tests/test_save_options_dialog.py tests/test_preferences_dialog_accessibility.py tests/test_gui_components.py -v` (59 passed in 4.82s, 0 errors).
- **Status**: Completed

### Task: LayerControlsDock accessibility metadata, object names, public properties, ergonomics helpers, and programmatic action triggers
- **Completed**: 2026-11-17
- **Changes**:
  - `src/valis_workstation/ui/layer_controls_dock.py`:
    - Configured accessible name and description on `LayerControlsDock`.
    - Standardized explicit object names, accessible names, and pointing hand cursor affordances across: `layerSearchEdit`, `layerLockEditsCheck`, `layerSoloBtn`, `layerResetOpacityBtn`, `layerShowAllBtn`, and `layerTableWidget`.
    - Standardized cell widget object names, accessible descriptions, and hand cursor affordances across visibility checkboxes, opacity sliders, and colormap combos.
    - Exposed 6 public widget property accessors: `search_edit`, `lock_checkbox`, `solo_button`, `reset_opacity_button`, `show_all_button`, and `table_widget`.
    - Added 15 ergonomic state query and setter helpers: `layer_count()`, `visible_layer_count()`, `has_layers()`, `is_locked()`, `set_locked()`, `filter_text()`, `set_filter_text()`, `layer_names()`, `layer_row()`, `is_layer_visible()`, `set_layer_visible()`, `layer_opacity()`, `set_layer_opacity()`, `layer_colormap()`, and `set_layer_colormap()`.
    - Added 4 programmatic action triggers: `trigger_solo_selected()`, `trigger_reset_opacity()`, `trigger_show_all()`, and `trigger_refresh()`.
  - `tests/test_layer_controls_dock_accessibility.py`:
    - Created dedicated unit test suite validating dock metadata, object names, pointing hand cursors, public properties, ergonomic state queries/setters, layer mutations, search filters, edit locks, and action triggers.
- **Verification**: Verified headlessly with `python -m pytest tests/test_layer_controls_dock_accessibility.py tests/test_properties_dock_accessibility.py tests/test_project_dock_accessibility.py tests/test_save_options_dialog.py tests/test_preferences_dialog_accessibility.py tests/test_quality_report_dialog.py -v` (36 passed in 3.39s, 0 errors).
- **Status**: Completed

### Task: PropertiesDock accessibility metadata, object names, public properties, ergonomics helpers, and headless preset guards
- **Completed**: 2026-11-17
- **Changes**:
  - `src/valis_workstation/ui/properties_dock.py`:
    - Configured accessible name and description on `PropertiesDock`.
    - Standardized explicit object names, accessible names, and pointing hand cursor affordances across: `presetCombo`, `savePresetBtn`, `loadPresetBtn`, `deletePresetBtn`, `projectNameEdit`, `rigidCheck`, `nonRigidCheck`, `maxSizeSpin`, `useGpuCheck`, `featureDetectorCombo`, `transformerTypeCombo`, `referenceSlideCombo`, `cropModeCombo`, `useMasksCheck`, `denoiseCheck`, `imgsOrderedCheck`, `cropForRigidCheck`, `nonRigidMethodCombo`, `useColorFeaturesCheck`, `microRegistrationCheck`, `microMaxSizeSpin`, `outputProfileCombo`, `formatCombo`, `writePyramidCheck`, `compressionLevelSpin`, `pyramidLevelsSpin`, `tileSizeSpin`, and `imageQualitySpin`.
    - Added headless safety guards for preset save and delete dialogues (`QInputDialog`, `QMessageBox`) and statusBar message calls.
    - Exposed 28 public widget property accessors: `preset_combo`, `save_preset_btn`, `load_preset_btn`, `delete_preset_btn`, `project_name_edit`, `rigid_check`, `non_rigid_check`, `working_resolution_spin`, `use_gpu_check`, `feature_detector_combo`, `transformer_type_combo`, `reference_slide_combo`, `crop_mode_combo`, `use_masks_check`, `denoise_check`, `imgs_ordered_check`, `crop_for_rigid_check`, `non_rigid_method_combo`, `use_color_features_check`, `micro_registration_check`, `micro_max_size_spin`, `output_profile_combo`, `format_combo`, `write_pyramid_check`, `compression_level_spin`, `pyramid_levels_spin`, `tile_size_spin`, and `image_quality_spin`.
    - Added 35 ergonomic query, setter, preset management, and programmatic action triggers: `project_name()`, `set_project_name()`, `is_rigid_enabled()`, `set_rigid_enabled()`, `is_non_rigid_enabled()`, `set_non_rigid_enabled()`, `working_resolution()`, `set_working_resolution()`, `is_gpu_enabled()`, `set_gpu_enabled()`, `feature_detector()`, `set_feature_detector()`, `transformer_type()`, `set_transformer_type()`, `crop_mode()`, `set_crop_mode()`, `reference_slide()`, `set_reference_slide()`, `is_use_masks_enabled()`, `set_use_masks_enabled()`, `is_denoise_enabled()`, `set_denoise_enabled()`, `is_imgs_ordered_enabled()`, `set_imgs_ordered_enabled()`, `is_crop_for_rigid_enabled()`, `set_crop_for_rigid_enabled()`, `is_color_features_enabled()`, `set_color_features_enabled()`, `non_rigid_method()`, `set_non_rigid_method()`, `is_micro_registration_enabled()`, `set_micro_registration_enabled()`, `micro_resolution()`, `set_micro_resolution()`, `output_format()`, `set_output_format()`, `output_profile()`, `set_output_profile()`, `is_write_pyramid_enabled()`, `set_write_pyramid_enabled()`, `compression_level()`, `set_compression_level()`, `pyramid_levels()`, `set_pyramid_levels()`, `tile_size()`, `set_tile_size()`, `image_quality()`, `set_image_quality()`, `selected_preset_name()`, `select_preset()`, `preset_names()`, `save_preset()`, `load_preset()`, `delete_preset()`, `trigger_save_preset()`, `trigger_load_preset()`, and `trigger_delete_preset()`.
  - `tests/test_properties_dock_accessibility.py`:
    - Created comprehensive unit tests validating dock metadata, object names, button cursor affordances, public properties, ergonomic getters/setters, preset operations, and action triggers.
- **Verification**: Verified headlessly with `python -m pytest tests/test_properties_dock_accessibility.py tests/test_project_dock_accessibility.py tests/test_save_options_dialog.py tests/test_preferences_dialog_accessibility.py tests/test_quality_report_dialog.py -v` (34 passed in 3.35s, 0 errors).
- **Status**: Completed

### Task: ProjectDock and SaveOptionsDialog explicit object names, public properties, headless guards, and ergonomics helpers
- **Completed**: 2026-11-08
- **Changes**:
  - `src/valis_workstation/ui/project_dock.py`:
    - Configured accessible name and description on `ProjectDock`.
    - Standardized explicit object names and accessible names on `projectSlidesHeader`, `projectFilterInput`, `projectEmptyLabel`, `projectOpenFolderBtn`, `projectListWidget`, `projectClearAllBtn`, and `projectRemoveSelectedBtn`.
    - Added pointing hand cursor affordances on `clear_button` and `remove_selected_button`.
    - Added headless safety guard on `_clear_all_slides` to avoid blocking modal confirmation dialogs in headless test environments.
    - Exposed 7 public properties: `filter_edit`, `list_widget`, `clear_button`, `remove_selected_button`, `open_folder_button`, `empty_label`, and `slides_header`.
    - Added 13 ergonomic query, setter, selection, and action helpers: `slide_count()`, `visible_slide_count()`, `has_slides()`, `selected_slide_paths()`, `selected_slide_names()`, `select_slide()`, `select_all_slides()`, `clear_selection()`, `filter_text()`, `set_filter_text()`, `trigger_open_folder()`, `trigger_clear_all()`, and `trigger_remove_selected()`.
  - `src/valis_workstation/ui/dialogs/save_options_dialog.py`:
    - Added 17 ergonomic state queries, setters, and programmatic action triggers: `preset_name()`, `set_preset()`, `is_write_pyramid_enabled()`, `set_write_pyramid()`, `pyramid_levels()`, `set_pyramid_levels()`, `compression_level()`, `set_compression_level()`, `quality_value()`, `set_quality_value()`, `tile_size()`, `set_tile_size()`, `format_name()`, `set_format()`, `info_text()`, `trigger_accept()`, `trigger_reject()`, and `trigger_reset_defaults()`.
  - `tests/test_project_dock_accessibility.py` & `tests/test_save_options_dialog.py`:
    - Added comprehensive unit tests validating dock metadata, object names, button cursor affordances, public property accessors, slide queries, mutations, selection helpers, action triggers, and dialog ergonomics.
- **Verification**: Verified headlessly with `pytest tests/test_project_dock_accessibility.py tests/test_save_options_dialog.py tests/test_gui_components.py tests/test_roi_export_dialog.py tests/test_quality_report_dialog.py tests/test_preferences_dialog_accessibility.py tests/test_first_run_wizard_and_analysis_plot.py -v` (67 passed in 14.28s, 0 errors).
- **Status**: Completed


### Task: WarpAnnotationsDialog and BlinkViewerDialog slide selection helpers and programmatic action triggers
- **Completed**: 2026-11-08
- **Changes**:
  - `src/valis_workstation/ui/dialogs/warp_annotations.py`:
    - Added slide selection helper `select_source_slide(name_or_path: str | Path) -> bool`.
    - Added programmatic action triggers: `trigger_browse_annotation() -> None`, `trigger_browse_output() -> None`, `trigger_warp() -> None`, and `trigger_cancel() -> None`.
  - `src/valis_workstation/ui/dialogs/blink_viewer.py`:
    - Added slide selection helpers `select_slide_a(name_or_path: str | Path) -> bool` and `select_slide_b(name_or_path: str | Path) -> bool`.
    - Added programmatic action triggers: `trigger_toggle_blink() -> bool`, `trigger_start_blink() -> None`, `trigger_stop_blink() -> None`, and `trigger_close() -> None`.
  - `tests/test_warp_annotations_dialog.py` & `tests/test_blink_viewer_dialog.py`:
    - Added unit tests `test_warp_annotations_dialog_selection_helpers_and_action_triggers` and `test_blink_viewer_slide_selection_and_action_triggers`.
- **Verification**: Verified headlessly with `python -m pytest tests/test_warp_annotations_dialog.py tests/test_blink_viewer_dialog.py tests/test_merge_slides_dialog.py tests/test_preferences_dialog_accessibility.py -v` (36 passed in 0.45s, 0 errors).
- **Status**: Completed

### Task: MergeSlidesDialog configuration setters, row lookups, and programmatic action triggers
- **Completed**: 2026-11-08
- **Changes**:
  - `src/valis_workstation/ui/dialogs/merge_slides_dialog.py`:
    - Added option query and setter helpers: `output_image_name() -> str`, `set_output_image_name(name: str) -> None`, `duplicate_handling() -> str`, `set_duplicate_handling(method: str) -> bool`, `is_normalize_enabled() -> bool`, `set_normalize(enabled: bool) -> None`.
    - Added channel mapping row lookups and setters: `slide_row_index(slide_name: str) -> int`, `is_slide_included(slide_name: str) -> bool`, `set_slide_included(slide_name: str, included: bool) -> bool`, `channel_name(slide_name: str) -> str | None`, `set_channel_name(slide_name: str, channel_name: str) -> bool`, `channel_color(slide_name: str) -> str | None`, `set_channel_color(slide_name: str, color: str) -> bool`.
    - Added programmatic action triggers: `trigger_select_all() -> None`, `trigger_select_none() -> None`, `trigger_export_config() -> None`, `trigger_accept() -> None`, and `trigger_reject() -> None`.
  - `tests/test_merge_slides_dialog.py`:
    - Added unit test `test_merge_slides_dialog_ergonomics_helpers_and_action_triggers` verifying output image name, duplicate handling method selection, normalization toggling, slide row index lookup, slide inclusion mutations, channel renaming, channel pseudo-color changes, and programmatic action triggers.
- **Verification**: Verified headlessly with `python -m pytest tests/test_merge_slides_dialog.py tests/test_preferences_dialog_accessibility.py tests/test_quality_report_dialog.py -v` (28 passed in 1.26s, 0 errors).
- **Status**: Completed


### Task: PreferencesDialog public properties, ergonomic query/action helpers, and headless safety guards
- **Completed**: 2026-11-08
- **Changes**:
  - `src/valis_workstation/ui/dialogs/preferences_dialog.py`:
    - Added headless safety guard on `_restore_defaults` to prevent blocking modal confirmation popups during automated test execution.
    - Exposed 17 public property accessors: `cache_dir_edit`, `browse_cache_button`, `max_thumb_cache_spin`, `persist_cache_check`, `parallel_workers_spin`, `perf_monitoring_check`, `auto_refresh_spin`, `show_tooltips_check`, `show_statusbar_check`, `confirm_close_check`, `recent_files_spin`, `default_thumb_size_spin`, `high_contrast_check`, `reduced_motion_check`, `ok_button`, `cancel_button`, and `restore_defaults_button`.
    - Added 30 ergonomic query, setter, and action helpers: `cache_directory()`, `set_cache_directory()`, `max_thumbnail_cache_mb()`, `set_max_thumbnail_cache_mb()`, `is_cache_persisted()`, `set_cache_persisted()`, `parallel_workers()`, `set_parallel_workers()`, `is_perf_monitoring_enabled()`, `set_perf_monitoring_enabled()`, `auto_refresh_seconds()`, `set_auto_refresh_seconds()`, `is_show_tooltips_enabled()`, `set_show_tooltips_enabled()`, `is_show_statusbar_enabled()`, `set_show_statusbar_enabled()`, `is_confirm_close_enabled()`, `set_confirm_close_enabled()`, `recent_files_count()`, `set_recent_files_count()`, `default_thumbnail_size()`, `set_default_thumbnail_size()`, `is_high_contrast_enabled()`, `set_high_contrast_enabled()`, `is_reduced_motion_enabled()`, `set_reduced_motion_enabled()`, `current_category()`, `set_category()`, `trigger_accept()`, `trigger_reject()`, and `trigger_restore_defaults()`.
  - `tests/test_preferences_dialog_accessibility.py`:
    - Added unit test `test_preferences_dialog_properties_and_ergonomics` validating all 17 public properties, tab category switching, getters/setters, headless default restoration, and programmatic acceptance/rejection triggers.
- **Verification**: Verified headlessly with `python -m pytest tests/test_preferences_dialog_accessibility.py tests/test_quality_report_dialog.py tests/test_first_run_wizard_and_analysis_plot.py tests/test_save_options_dialog.py tests/test_quick_tutorial_dialog_timer.py -v` (35 passed in 2.25s, 0 errors).
- **Status**: Completed

### Task: QualityReportDialog accessibility metadata, object names, properties, and ergonomics helpers
- **Completed**: 2026-11-08
- **Changes**:
  - src/valis_workstation/ui/dialogs/quality_report.py:
    - Assigned explicit object name (qualityReportDialog) and accessible name (Alignment Quality Report Dialog) on QualityReportDialog.
    - Exposed public widget property accessors: 	able, copy_table_button, export_csv_button, and close_button.
    - Added ergonomic query and action helpers: 
ow_count(), column_count(), has_data(), headers(), cell_text(row, col), 	rigger_copy_table(), and 	rigger_close().
  - 	ests/test_quality_report_dialog.py:
    - Added unit tests 	est_quality_report_dialog_properties_and_ergonomics and 	est_quality_report_dialog_empty_state_queries verifying dialog metadata, property accessors, table row/column counts, cell text extraction, header listing, clipboard copy triggers, and clean dismissal.
- **Verification**: Verified headlessly with python -m pytest tests/test_quality_report_dialog.py tests/test_first_run_wizard_and_analysis_plot.py tests/test_save_options_dialog.py tests/test_quick_tutorial_dialog_timer.py -v (17 passed in 1.91s, 0 errors).
- **Status**: Completed

### Task: Decouple QuickTutorialDialog styling from Python into QSS with dynamic bubble state properties
- **Completed**: 2026-11-08
- **Changes**:
  - `src/valis_workstation/styles/adobe_dark.qss`:
    - Added dedicated styling rules for `#TutorialHeader`, `#tutorialIconLabel`, `#tutorialTitleLabel`, `#tutorialStepCounter`, `#tutorialBodyContainer`, `#tutorialBody`, `#tutorialActionBtn`, `#tutorialBubblesContainer`, `QLabel[tutorialBubble="true"]`, `QLabel[tutorialBubble="true"][active="true"]`, and transport navigation buttons (`#tutorialPrevBtn`, `#tutorialNextBtn`, `#tutorialCloseBtn`).
  - `src/valis_workstation/styles/high_contrast_overrides.qss`:
    - Added high contrast overrides for tutorial header, text browser, action button, bubbles, and navigation buttons.
  - `src/valis_workstation/ui/dialogs/quick_tutorial_dialog.py`:
    - Removed hardcoded inline `setStyleSheet` calls across header, title, counter, body container, body browser, action button, bubble container, and navigation buttons.
    - Standardized bubble indicator state styling via Qt dynamic properties `tutorialBubble="true"` and `active="true"|"false"` with `unpolish`/`polish` re-styling.
    - Assigned explicit object name `tutorialBodyContainer` on the body container frame.
  - `tests/test_first_run_wizard_and_analysis_plot.py`:
    - Added `test_quick_tutorial_qss_styling_and_bubble_properties` validating QSS rule definitions, object names, and dynamic bubble property toggling across all tutorial steps.
- **Verification**: Verified headlessly with `python -m pytest tests/test_first_run_wizard_and_analysis_plot.py tests/test_quick_tutorial_dialog_timer.py tests/test_quick_tutorial_footer_style.py tests/test_quick_tutorial_run_step.py tests/test_accessibility_settings.py -v` (44 passed in 7.23s, 0 errors).
- **Status**: Completed

### Task: FirstRunWizard, AnalysisPlotDialog, and QuickTutorialDialog properties and ergonomics helpers
- **Completed**: 2026-11-07
- **Changes**:
  - `src/valis_workstation/ui/dialogs/first_run_wizard.py`:
    - Configured accessible name and description on `FirstRunWizard`.
    - Exposed public property accessors: `project_name_edit`, `output_profile_combo`, `open_tutorial_check`, `welcome_page`, `options_page`, `finish_page`.
    - Added ergonomic mutation and query helpers: `set_project_name(name)`, `set_output_profile(profile)`, `set_open_tutorial(enabled)`, `has_valid_project_name()`, `output_profiles()`.
  - `src/valis_workstation/ui/dialogs/analysis_plot.py`:
    - Configured accessible name and description on `AnalysisPlotDialog`.
    - Stored active metric column and values.
    - Exposed public property accessors: `canvas`, `summary_label`, `button_box`, `close_button`.
    - Added ergonomic query and action helpers: `summary_text()`, `metric_column_name()`, `has_metrics()`, `trigger_close()`.
  - `src/valis_workstation/ui/dialogs/quick_tutorial_dialog.py`:
    - Exposed public property accessors: `header`, `icon_label`, `title_label`, `step_counter`, `body_browser`, `action_button`, `dont_show_checkbox`, `prev_button`, `next_button`, `close_button`, `bubbles`.
    - Added ergonomic query and state helpers: `icon_text()`, `step_counter_text()`, `body_html()`, `body_plain_text()`, `is_action_button_visible()`, `action_button_text()`, `is_dont_show_checked()`, `set_dont_show_checked(checked)`, `close_button_text()`, `bubble_count()`, `is_bubble_active(index)`.
  - `tests/test_first_run_wizard_and_analysis_plot.py`:
    - Expanded unit test assertions verifying accessibility metadata, property references, project name validation, profile mutations, analysis plot metric state, programmatic close trigger, and quick tutorial properties, navigation, action button visibility, and bubble states.
- **Verification**: Verified headlessly with `python -m pytest tests/test_first_run_wizard_and_analysis_plot.py tests/test_warp_annotations_dialog.py tests/test_diagnostics_dialog.py tests/test_error_and_diagnostics_dialogs.py -v` (17 passed in 6.91s, 0 errors).
- **Status**: Completed

### Task: Fix Slide.warp_geojson_from_to invalid crop argument and add warp execution error handling
- **Completed**: 2026-11-07
- **Changes**:
  - `src/valis_workstation/ui/dialogs/warp_annotations.py`:
    - Removed unsupported `crop=True` parameter passed to `source_slide.warp_geojson_from_to`, resolving a runtime `TypeError` when invoking with upstream/vendored VALIS API.
    - Wrapped warp loop in exception handling so failures during file operations or geometric transformations gracefully report errors to `self._status` without crashing the application.
  - `tests/test_warp_annotations_dialog.py`:
    - Updated `MockSlide.warp_geojson_from_to` signature to match the exact VALIS API parameters (`geojson_f`, `to_slide_obj`, `src_slide_level`, `src_pt_level`, `dst_slide_level`, `non_rigid`) without swallowing unexpected keyword arguments.
    - Added unit test `test_warp_annotations_dialog_run_warp_handles_exception` verifying error handling during warp failures.
- **Verification**: Verified headlessly with `python -m pytest tests/test_warp_annotations_dialog.py tests/test_error_and_diagnostics_dialogs.py tests/test_diagnostics_dialog.py tests/test_performance_stats_dialog.py tests/test_blink_viewer_dialog.py -v` (23 passed in 2.53s, 0 errors).
- **Status**: Completed

### Task: ErrorDetailDialog public properties, query and trigger helpers, and unit tests
- **Completed**: 2026-11-05
- **Changes**:
  - `src/valis_workstation/ui/dialogs/error_detail_dialog.py`:
    - Configured accessible description on `ErrorDetailDialog`: `Dialog displaying error message, technical traceback, and action options`.
    - Exposed public property accessors: `error_text_label`, `details_group_box`, `details_text_edit`, `copy_button`, `report_button`, and `close_button`.
    - Added ergonomic query and action helpers: `error_message_text()`, `has_technical_details()`, `technical_details_text()`, `is_details_expanded()`, `set_details_expanded(expanded)`, `copy_button_text()`, `trigger_copy()`, `trigger_report()`, and `trigger_close()`.
  - `tests/test_error_and_diagnostics_dialogs.py`:
    - Expanded test suite asserting accessible description, property accessors, error text and technical detail predicates, details expansion toggling, programmatic triggers, and simple error handling without technical details.
- **Verification**: Verified headlessly with `python -m pytest tests/test_error_and_diagnostics_dialogs.py tests/test_diagnostics_dialog.py tests/test_performance_stats_dialog.py -v` (12 passed in 2.52s, 0 errors).
- **Status**: Completed

### Task: DiagnosticsDialog public properties, query and trigger helpers, and unit tests
- **Completed**: 2026-11-05
- **Changes**:
  - `src/valis_workstation/ui/dialogs/diagnostics_dialog.py`:
    - Exposed public property accessors on `DiagnosticsDialog`: `text_edit`, `refresh_button`, `copy_button`, `close_button`.
    - Added ergonomic query and action helpers: `diagnostics_text()`, `has_diagnostics_content()`, `is_copy_enabled()`, `is_refresh_enabled()`, `trigger_refresh()`, and `trigger_copy()`.
  - `tests/test_diagnostics_dialog.py`:
    - Added unit test `test_diagnostics_dialog_properties_and_query_helpers` verifying property accessors, content predicates, text queries, programmatic copy to clipboard, and refresh lifecycle.
- **Verification**: Verified headlessly with `python -m pytest tests/test_diagnostics_dialog.py tests/test_error_and_diagnostics_dialogs.py tests/test_performance_stats_dialog.py -v` (12 passed in 2.43s, 0 errors).
- **Status**: Completed

### Task: PerformanceStatsDialog public properties, metric query helpers, and unit tests
- **Completed**: 2026-11-05
- **Changes**:
  - `src/valis_workstation/ui/dialogs/performance_stats_dialog.py`:
    - Exposed public property accessors on `PerformanceStatsDialog`: `tabs`, `refresh_button`, `clear_cache_button`, `close_button`, `thumb_cache_bar`.
    - Added ergonomic query helpers: `uptime_text()`, `current_memory_text()`, `peak_memory_text()`, `thumb_hit_rate_text()`, `slides_loaded_count()`, `registration_runs_count()`, `cached_thumbnails_count()`, `is_auto_refresh_active()`, `tab_count()`, `current_tab_title()`.
  - `tests/test_performance_stats_dialog.py`:
    - Added unit test `test_performance_stats_dialog_properties_and_query_helpers` asserting property accessors, default metric query helpers, tab switching queries, and timer deactivation on dialog accept.
- **Verification**: Verified headlessly with `python -m pytest tests/test_performance_stats_dialog.py tests/test_warp_annotations_dialog.py tests/test_blink_viewer_dialog.py tests/test_roi_export_dialog.py tests/test_save_options_dialog.py tests/test_merge_slides_dialog.py -v` (30 passed in 0.74s, 0 errors).
- **Status**: Completed

### Task: WarpAnnotationsDialog public properties, query and path mutation helpers, and unit tests
- **Completed**: 2026-11-04
- **Changes**:
  - `src/valis_workstation/ui/dialogs/warp_annotations.py`:
    - Exposed public property accessors on `WarpAnnotationsDialog`: `annotation_path_edit`, `browse_annotation_button`, `source_slide_combo`, `output_dir_edit`, `browse_output_button`, `status_label`, `button_box`, `ok_button`, and `cancel_button`.
    - Added ergonomic query and mutation helpers: `annotation_file_path()`, `set_annotation_file_path(path)`, `output_directory()`, `set_output_directory(path)`, `selected_source_slide_name()`, `selected_source_slide_path()`, `source_slide_count()`, `select_source_slide_index(index)`, `status_text()`, and `is_non_rigid()`.
  - `tests/test_warp_annotations_dialog.py`:
    - Added unit test `test_warp_annotations_dialog_properties_and_query_helpers` verifying property accessors, default paths and slide counts, path mutation helpers, and slide index selection.
- **Verification**: Verified headlessly with `python -m pytest tests/test_warp_annotations_dialog.py tests/test_blink_viewer_dialog.py tests/test_roi_export_dialog.py tests/test_save_options_dialog.py tests/test_merge_slides_dialog.py -v` (25 passed in 0.44s, 0 errors).
- **Status**: Completed

### Task: BlinkViewerDialog public properties, query helpers, and unit tests
- **Completed**: 2026-11-04
- **Changes**:
  - `src/valis_workstation/ui/dialogs/blink_viewer.py`:
    - Exposed public property accessors on `BlinkViewerDialog`: `slide_a_combo`, `slide_b_combo`, `mode_combo`, `interval_spin`, `opacity_slider`, `blink_toggle_button`, `button_box`, and `close_button`.
    - Added ergonomic query and mutation helpers: `selected_slide_a()`, `selected_slide_b()`, `current_mode()`, `set_mode(mode)`, `interval_ms()`, `set_interval_ms(ms)`, `blend_ratio()`, `set_blend_ratio(ratio)`, and `is_blinking()`.
  - `tests/test_blink_viewer_dialog.py`:
    - Added unit test `test_blink_viewer_properties_and_query_helpers` verifying property accessors, selected slide paths, mode queries/changes, interval and blend settings, and auto-blink state toggling.
- **Verification**: Verified headlessly with `python -m pytest tests/test_blink_viewer_dialog.py tests/test_blink_viewer_modes.py tests/test_roi_export_dialog.py tests/test_save_options_dialog.py -v` (21 passed in 0.47s, 0 errors).
- **Status**: Completed

### Task: ROIExportDialog public properties, bounding box query helpers, and unit tests
- **Completed**: 2026-11-04
- **Changes**:
  - `src/valis_workstation/ui/dialogs/roi_export_dialog.py`:
    - Saved dialog button box instance as `self._button_box`.
    - Exposed public property accessors for form controls (`x_spin`, `y_spin`, `width_spin`, `height_spin`, `format_combo`, `reopen_checkbox`, `feedback_label`, `button_box`).
    - Added ergonomic bounding box query helpers and state predicates: `coordinates()`, `area()`, `is_valid_roi()`, `selected_format()`, `should_reopen()`, `feedback_text()`.
    - Refactored `get_options()` to reuse `coordinates()`, `selected_format()`, and `should_reopen()`.
  - `tests/test_roi_export_dialog.py`:
    - Added `test_roi_export_dialog_properties_and_query_helpers` verifying property accessors, initial and mutated coordinates, area calculation, validity predicates, format and reopen query helpers, and feedback message updates.
- **Verification**: Verified headlessly with `python -m pytest tests/test_roi_export_dialog.py tests/test_save_options_dialog.py tests/test_warp_annotations_dialog.py tests/test_merge_slides_dialog.py tests/test_preferences_dialog_accessibility.py -v` (36 passed in 0.48s, 0 errors).
- **Status**: Completed

### Task: SaveOptionsDialog object names, accessibility metadata, button affordances, and unit test assertions
- **Completed**: 2026-11-04
- **Changes**:
  - `src/valis_workstation/ui/dialogs/save_options_dialog.py`:
    - Configured explicit `setObjectName("saveOptionsDialog")`, `setAccessibleName("Save Options Dialog")`, and `setAccessibleDescription(...)` on root dialog.
    - Added pointing hand cursors on preset combo, write pyramid checkbox, and dialog buttons.
    - Assigned explicit object names on dialog buttons (`save_options_ok_btn`, `save_options_cancel_btn`, `reset_defaults_btn`).
    - Added ergonomic property accessors (`preset_combo`, `write_pyramid_check`, `pyramid_levels_spin`, `compression_spin`, `quality_spin`, `tile_size_combo`, `format_combo`, `info_label`, `button_box`, `ok_button`, `cancel_button`, `reset_button`).
  - `tests/test_save_options_dialog.py`:
    - Expanded test suite asserting dialog accessibility metadata, object names, pointing hand cursors, and property accessors.
- **Verification**: Verified headlessly with `python -m pytest tests/test_save_options_dialog.py tests/test_merge_slides_dialog.py tests/test_preferences_dialog_accessibility.py tests/test_performance_stats_dialog.py -v` (29 passed in 0.70s, 0 errors).
- **Status**: Completed

### Task: MergeSlidesDialog object names, accessibility metadata, public properties, selection queries, and tooltip hyphen standardization
- **Completed**: 2026-10-26
- **Changes**:
  - `src/valis_workstation/ui/dialogs/merge_slides_dialog.py`:
    - Configured explicit `setObjectName("mergeSlidesDialog")`, `setAccessibleName("Merge Slides Dialog")`, and `setAccessibleDescription(...)` on root dialog.
    - Assigned explicit object names and accessible names on info banner (`mergeInfoBanner`), channel mapping group (`channelMappingGroup`), and merge options group (`mergeOptionsGroup`).
    - Standardized duplicate handling tooltip to use hyphens (`- Average: ...`, `- Maximum: ...`).
    - Exposed public widget properties (`table`, `button_box`, `select_all_button`, `select_none_button`, `export_config_button`, `ok_button`, `cancel_button`, `duplicate_handling_combo`, `output_name_edit`, `normalize_checkbox`).
    - Added ergonomic query helpers (`included_slide_count()`, `is_all_selected()`, `is_none_selected()`, `selected_slide_names()`).
  - `tests/test_merge_slides_dialog.py`:
    - Expanded test suite asserting dialog metadata, group and banner object names, public widget properties, and selection query helpers.
- **Verification**: Verified headlessly with `python -m pytest tests/test_merge_slides_dialog.py tests/test_preferences_dialog_accessibility.py -v` (20 passed in 0.53s, 0 errors).
- **Status**: Completed

### Task: PreferencesDialog object names, accessibility metadata, tabs container properties, and unit tests
- **Completed**: 2026-10-26
- **Changes**:
  - `src/valis_workstation/ui/dialogs/preferences_dialog.py`:
    - Configured explicit `setObjectName("preferencesDialog")` and `setAccessibleName("Preferences Dialog")` on root dialog.
    - Added explicit `setObjectName("preferencesTabs")` and `setAccessibleName("Preferences Categories")` on tab container.
    - Assigned explicit object names across all form controls (`prefCacheDirEdit`, `prefBrowseCacheBtn`, `prefMaxThumbCacheSpin`, `prefPersistCacheCheck`, `prefParallelWorkersSpin`, `prefPerfMonitoringCheck`, `prefAutoRefreshSpin`, `prefShowTooltipsCheck`, `prefShowStatusbarCheck`, `prefConfirmCloseCheck`, `prefRecentFilesSpin`, `prefDefaultThumbSizeSpin`, `prefHighContrastCheck`, `prefReducedMotionCheck`, `prefButtonBox`, `prefOkBtn`, `prefCancelBtn`, `prefRestoreBtn`).
    - Exposed `tabs` and `button_box` properties on `PreferencesDialog`.
  - `tests/test_preferences_dialog_accessibility.py`:
    - Added `test_preferences_dialog_metadata_and_object_names` asserting dialog metadata, tab container properties, and control object names.
- **Verification**: Verified headlessly with `python -m pytest tests/test_preferences_dialog_accessibility.py -v` (17 passed in 0.23s, 0 errors).
- **Status**: Completed

### Task: QuickTutorialDialog Accessibility Metadata, Bubble Tooltips, and Public Navigation Helpers
- **Completed**: 2026-10-25
- **Changes**:
  - `src/valis_workstation/ui/dialogs/quick_tutorial_dialog.py`:
    - Configured explicit `setAccessibleName("Quick Tutorial Dialog")` and `setAccessibleDescription("Interactive beginner tutorial for VALIS Workstation")` on dialog instance.
    - Added informative step title tooltips (`Step X of 13: <Title>`) across all progress bubbles.
    - Added public ergonomic query properties and navigation helper methods: `current_step`, `total_steps`, `step_title`, `is_first_step()`, `is_last_step()`, `can_go_next()`, `can_go_prev()`, `next_step()`, `prev_step()`, and `go_to_step()`.
  - `tests/test_quick_tutorial_run_step.py`:
    - Expanded `test_controls_have_accessible_names` and added `test_quick_tutorial_dialog_query_and_navigation_helpers` verifying dialog accessibility metadata, bubble tooltips, and navigation methods.
- **Verification**: Verified headlessly with `python -m pytest tests/test_quick_tutorial_dialog_timer.py tests/test_quick_tutorial_footer_style.py tests/test_quick_tutorial_run_step.py -v` (9 passed in 0.55s, 0 errors).
- **Status**: Completed

### Task: PerformanceStatsDialog object names, accessibility metadata, and button affordances
- **Completed**: 2026-10-25
- **Changes**:
  - `src/valis_workstation/ui/dialogs/performance_stats_dialog.py`:
    - Configured explicit `setObjectName("performanceStatsDialog")` and `setAccessibleName("Performance Statistics Dialog")` on dialog instance.
    - Added explicit `setObjectName("performanceTabs")` and `setAccessibleName("Performance Statistics Categories")` on tab widget.
    - Added explicit object names across action buttons (`perfRefreshBtn`, `perfClearCacheBtn`, `perfCloseBtn`) and cache progress bar (`perfThumbCacheBar`).
  - `tests/test_performance_stats_dialog.py`:
    - Expanded unit tests asserting dialog and tab object names, accessible names, button object names, tooltips, and pointing hand cursor affordances.
- **Verification**: Verified headlessly with `python -m pytest tests/test_performance_stats_dialog.py tests/test_error_and_diagnostics_dialogs.py -v` (6 passed in 1.31s, 0 errors).
- **Status**: Completed

### Task: ErrorDetailDialog and DiagnosticsDialog object names, accessibility metadata, and visual copy confirmation
- **Completed**: 2026-10-25
- **Changes**:
  - `src/valis_workstation/ui/dialogs/error_detail_dialog.py`:
    - Configured explicit `setObjectName("errorDetailDialog")` and `setAccessibleName("Error Details Dialog")` on dialog instance.
    - Added explicit object names across message label (`errorMessageLabel`), error text label (`errorTextLabel`), details group (`errorDetailsGroup`), details text (`errorDetailsText`), copy button (`errorCopyBtn`), report button (`errorReportBtn`), and close button (`errorCloseBtn`).
  - `src/valis_workstation/ui/dialogs/diagnostics_dialog.py`:
    - Configured explicit `setObjectName("diagnosticsDialog")` and `setAccessibleName("Diagnostics Dialog")` on dialog instance.
    - Added explicit object names across output text area (`diagnosticsText`), refresh button (`diagnosticsRefreshBtn`), copy button (`diagnosticsCopyBtn`), and close button (`diagnosticsCloseBtn`).
  - `tests/test_error_and_diagnostics_dialogs.py`:
    - Added comprehensive unit test coverage asserting dialog and widget object names, accessible names, button cursors, tooltips, and non-blocking copy confirmation feedback.
- **Verification**: Verified headlessly with `python -m pytest tests/test_error_and_diagnostics_dialogs.py tests/test_roi_export_dialog.py tests/test_warp_annotations_dialog.py -v` (11 passed in 0.40s, 0 errors).
- **Status**: Completed

### Task: ROIExportDialog and WarpAnnotationsDialog object names, accessibility metadata, button tooltips, and pointer cursor affordances
- **Completed**: 2026-10-25
- **Changes**:
  - `src/valis_workstation/ui/dialogs/roi_export_dialog.py`:
    - Configured explicit `setObjectName` ("roiExportDialog") and `setAccessibleName` ("ROI Export Dialog") on dialog instance.
    - Configured explicit `setObjectName` across coordinate spinboxes (`roiXCoordSpin`, `roiYCoordSpin`, `roiWidthSpin`, `roiHeightSpin`), format combobox (`roiFormatCombo`), reopen checkbox (`roiReopenCheck`), and feedback label (`roiFeedbackLabel`).
    - Added `PointingHandCursor` affordances across format combobox, reopen checkbox, JSON clipboard action buttons (`roiCopyJsonBtn`, `roiPasteJsonBtn`), reset button (`roiResetBtn`), and dialog action buttons (`roiOkBtn`, `roiCancelBtn`).
    - Configured explicit `setObjectName`, `setAccessibleName`, and descriptive tooltips on primary Ok and Cancel buttons.
  - `src/valis_workstation/ui/dialogs/warp_annotations.py`:
    - Configured explicit `setObjectName` ("warpAnnotationsDialog") and `setAccessibleName` ("Warp Annotations Dialog") on dialog instance.
  - `tests/test_roi_export_dialog.py` and `tests/test_warp_annotations_dialog.py`:
    - Expanded unit tests validating dialog and control object names, accessible names, button tooltips, and pointing hand cursor affordances.
- **Verification**: Verified headlessly with `python -m pytest tests/test_roi_export_dialog.py tests/test_warp_annotations_dialog.py -v` (9 passed in 0.47s, 0 errors).
- **Status**: Completed

### Task: FirstRunWizard Finish Page Quick Tutorial Checkbox and Repository-Wide Dash Standardization
- **Completed**: 2026-10-22
- **Changes**:
  - `src/valis_workstation/ui/dialogs/first_run_wizard.py`:
    - Added `_open_tutorial_check` checkbox to `_build_finish_page` with explicit object name (`first_run_open_tutorial_check`), accessible name, tooltip, pointer cursor, and transparent background styling.
    - Added `should_open_tutorial()` predicate returning whether user selected to launch tutorial upon completing setup.
  - `src/valis_workstation/app.py`:
    - Wired `wizard.should_open_tutorial()` to trigger `main_window._show_quick_tutorial` on startup completion.
  - Standardized em dashes and en dashes to hyphens across `app.py`, `models/config.py`, `services/valis_pipeline.py`, `ui/layer_controls_dock.py`, `ui/properties_dock.py`, `ui/slide_preview_dock.py`, `ui/splash_screen.py`, and `utils/performance.py`.
  - `tests/test_first_run_wizard_and_analysis_plot.py`:
    - Added unit test assertions verifying `first_run_open_tutorial_check` object name, accessible name, tooltip, pointer cursor, and `should_open_tutorial()` toggle behavior.
- **Verification**: Verified headlessly with `pytest tests/test_first_run_wizard_and_analysis_plot.py tests/test_gui_polish_layout.py -v` (11 passed in 3.98s, 0 errors).
- **Status**: Completed

### Task: Welcome Panel Note and Splash Subtitle WCAG AA Contrast Polish and Hyphen Standardization
- **Completed**: 2026-10-22
- **Changes**:
  - `src/valis_workstation/ui/welcome_panel.py`:
    - Updated `WelcomeViewerNote` stylesheet from `#888` to `#a0a0a0` for enhanced legibility and >= 6.5:1 WCAG AA contrast on dark card backgrounds.
    - Added explicit `setAccessibleName("Viewer availability note")`.
    - Replaced `&mdash;` HTML entities with standard hyphens in welcome step descriptions.
    - Standardized button labels from ellipsis characters to standard periods (`...`).
  - `src/valis_workstation/ui/splash_screen.py`:
    - Updated `subtitle` stylesheet from `#888888` to `#a0a0a0` for WCAG AA compliance against `#1e1e1e` card backgrounds.
  - `tests/test_gui_polish_layout.py`:
    - Added unit test `test_welcome_panel_and_splash_contrast_and_accessibility` validating contrast colors, accessible names, and hyphen standardization.
- **Verification**: Verified headlessly with `pytest tests/test_gui_polish_layout.py tests/test_first_time_user_guidance.py -v` (17 passed in 8.27s, 0 errors).
- **Status**: Completed

### Task: QuickActionsToolbar concise action labels, width threshold optimization, and responsive adaptation
- **Completed**: 2026-10-22
- **Changes**:
  - `src/valis_workstation/ui/main_window_actions.py`:
    - Added concise `iconText` labels across toolbar actions ("Open", "Run", "Cancel", "Recent", "Resume", "Reset", "Focus", "Fit", "Blink", "Tutorial") while preserving full descriptive labels for application menus.
    - Reduced full toolbar button width requirement from 2546px down to 1226px, enabling labels on standard desktop resolutions (~1400px+) and clean automatic fallback to icon-only buttons on compact/narrow viewports.
- **Verification**: Verified headlessly with `pytest tests/test_gui_polish_layout.py -v` (7 passed) and full test suite `pytest tests/ -q` (546 passed, 0 failures).
- **Status**: Completed

### Task: Enhance QuickTutorialDialog Accessibility, Object Names, Checkbox Styling, Dynamic Button Tooltips, and Dash Standardization
- **Completed**: 2026-10-20
- **Changes**:
  - `src/valis_workstation/ui/dialogs/quick_tutorial_dialog.py`:
    - Added screen-reader accessible names, object names, and descriptive tooltips across `quickTutorialDialog`, `_icon_label` (`tutorialIconLabel`), `_title_label` (`tutorialTitleLabel`), `_step_counter` (`tutorialStepCounter`), `_body` (`tutorialBody`), `_action_btn` (`tutorialActionBtn`), `_bubbles_container` (`tutorialBubblesContainer`), `_dont_show` (`tutorialDontShowCheck`), `_prev_btn` (`tutorialPrevBtn`), `_next_btn` (`tutorialNextBtn`), and `_close_btn` (`tutorialCloseBtn`).
    - Added object names and accessible names to individual progress bubbles (`tutorialBubble_0` through `tutorialBubble_12`).
    - Removed stray border/line behind the "Don't show on startup" checkbox label by applying `background: transparent; border: none;`.
    - Added dynamic tooltips and accessible names on `_close_btn` ("Finish tutorial" on the final step vs "Close tutorial" on intermediate steps) and `_action_btn`.
    - Standardized dashes strictly to hyphens only across window title, docstrings, and step comments (no em dashes, no en dashes).
  - `tests/test_quick_tutorial_run_step.py`:
    - Expanded test suite to validate window title hyphenation, object names, accessible names across all header/body/footer widgets and bubble indicators, cursor shapes, and finish step dynamic button states.
- **Verification**: Verified headlessly with `pytest tests/test_quick_tutorial_run_step.py tests/test_quick_tutorial_dialog_timer.py tests/test_blink_viewer_dialog.py tests/test_first_run_wizard_and_analysis_plot.py tests/test_preferences_dialog_accessibility.py tests/test_warp_annotations_dialog.py tests/test_merge_slides_dialog.py tests/test_quality_report_dialog.py tests/test_performance_stats_dialog.py tests/test_error_detail_dialog.py tests/test_diagnostics_dialog.py tests/test_save_options_dialog.py tests/test_roi_export_dialog.py tests/test_gui_components.py -v` (85 passed in 13.28s, 0 errors).
- **Status**: Completed

### Task: Enhance BlinkViewerDialog Accessibility, Object Names, Interval Speed Control, Tooltips, Hand Cursors, and Dash Standardization
- **Completed**: 2026-10-20
- **Changes**:
  - `src/valis_workstation/ui/dialogs/blink_viewer.py`:
    - Added screen-reader accessible names, object names, and descriptive tooltips across `blinkViewerDialog`, `_slide_a` (`blinkSlideACombo`), `_slide_b` (`blinkSlideBCombo`), `_mode` (`blinkModeCombo`), `_interval_spin` (`blinkIntervalSpin`), `_opacity` (`blinkOpacitySlider`), `_blink_toggle` (`blinkToggleBtn`), `_button_box` (`blinkButtonBox`), and `_close_btn` (`blinkCloseBtn`).
    - Added `PointingHandCursor` shapes across interactive comboboxes, toggle buttons, and close buttons.
    - Added configurable blink interval spinbox (`_interval_spin`) with range 100-3000 ms, single step 50 ms, suffix " ms", and tooltip.
    - Added safe exception guards when interacting with viewer layer collections and opacity properties.
    - Standardized punctuation strictly to hyphens only in comments, docstrings, and user-facing tooltips (no em dashes, no en dashes).
  - `tests/test_blink_viewer_dialog.py`:
    - Created unit tests validating accessible names, object names, cursor shapes, tooltips, interval adjustments, display modes switching, timer lifecycle stopping upon accept/reject/close dismissal, and empty slide handling.
- **Verification**: Verified headlessly with `pytest tests/test_blink_viewer_dialog.py tests/test_first_run_wizard_and_analysis_plot.py tests/test_warp_annotations_dialog.py tests/test_merge_slides_dialog.py tests/test_quality_report_dialog.py tests/test_performance_stats_dialog.py tests/test_error_detail_dialog.py tests/test_diagnostics_dialog.py tests/test_save_options_dialog.py tests/test_roi_export_dialog.py tests/test_gui_components.py -v` (63 passed, 0 failures in 4.95s).
- **Status**: Completed

### Task: Screenshot audit and layout/contrast polish (main window, status dock, slide preview, welcome, dialogs)
- **Completed**: 2026-10-16
- **Changes**:
  - QSS: spin/combo arrows were CSS border-triangles (Qt paints solid squares); now SVGs (`styles/arrow_up.svg`, `arrow_down.svg`), checked checkboxes show a tick (`check.svg`); `@STYLES_DIR@` is resolved in `accessibility.base_stylesheet`. Checkbox/radio background transparent (dark strip on dialogs).
  - Quick toolbar: icon-only when labelled buttons do not fit (`MainWindow._adapt_toolbars_to_width`), no more elided "Open...lder" / hidden buttons.
  - Status dock: stage/timing on one row, filter + Auto-scroll + Copy/Clear on one row (they overlapped), log console gets the stretch.
  - Welcome panel scrolls; Slide Preview controls split into two rows with icon-only Grid/List; Properties forms wrap long rows; sidebar minimums raised (left 240, right 340, init 380).
  - Dialogs: merge info banner (light bg with light text) darkened; grey italic notes lightened for contrast; ROI export buttons no longer clipped at min width.
  - Tests: `tests/test_gui_polish_layout.py`.
- **Evidence**: offscreen `QWidget.grab()` of all tabs at 1400x900 and 1000x640 and 11 dialogs before/after.

### Task: Enhance FirstRunWizard and AnalysisPlotDialog Accessibility, Tooltips, Hand Cursors, and Backend Compatibility
- **Completed**: 2026-10-14
- **Changes**:
  - `src/valis_workstation/ui/dialogs/first_run_wizard.py`:
    - Added screen-reader accessible names, object names, descriptive tooltips, and placeholder text to `_project_name_edit` and `_output_profile_combo`.
    - Added `PointingHandCursor` shapes to `_output_profile_combo` and wizard navigation buttons (Next, Back, Finish, Cancel).
    - Added object names and accessible names to page message labels.
  - `src/valis_workstation/ui/dialogs/analysis_plot.py`:
    - Replaced legacy `matplotlib.backends.backend_qt5agg` with modern `backend_qtagg` with fallback.
    - Added accessible names, object names, and `PointingHandCursor` shapes to `_close_btn`, `_summary_label`, and `_canvas`.
    - Guarded empty and null dataframe inputs in `_update_plot` preventing unhandled exceptions.
  - `tests/test_first_run_wizard_and_analysis_plot.py`:
    - Created unit tests validating accessible names, tooltips, cursor shapes, page navigation, and metrics plot handling.
- **Verification**: Verified headlessly with `pytest tests/test_first_run_wizard_and_analysis_plot.py tests/test_warp_annotations_dialog.py tests/test_merge_slides_dialog.py tests/test_quality_report_dialog.py tests/test_performance_stats_dialog.py tests/test_error_detail_dialog.py tests/test_diagnostics_dialog.py tests/test_save_options_dialog.py tests/test_roi_export_dialog.py tests/test_gui_components.py -v` (59 passed, 0 failures in 3.07s).
- **Status**: Completed

### Task: Enhance WarpAnnotationsDialog Accessibility, Tooltips, Hand Cursors, and Headless Safety
- **Completed**: 2026-10-06
- **Changes**:
  - `src/valis_workstation/ui/dialogs/warp_annotations.py`:
    - Added screen-reader accessible names, object names, and descriptive placeholder text to `_annotation_path` and `_output_dir_edit`.
    - Added screen-reader accessible names, descriptive tooltips, and pointing hand cursors (`PointingHandCursor`) across `_browse_annotation_btn`, `_browse_output_btn`, and `_source_slide`.
    - Exposed dialog buttons (`_button_box`, `_ok_btn`, `_cancel_btn`) with pointing hand cursors, accessible names, object names, and tooltips.
    - Guarded `QtWidgets.QMessageBox.warning` calls with headless and offscreen execution checks (`QT_QPA_PLATFORM != "offscreen"` and not `PYTEST_CURRENT_TEST`) to prevent blocking modal popups during automated tests.
  - `tests/test_warp_annotations_dialog.py`:
    - Created unit tests validating accessible names, tooltips, cursor shapes, browse callbacks, validation handling, and headless GeoJSON warping output.
- **Verification**: Verified headlessly with `pytest tests/test_warp_annotations_dialog.py tests/test_merge_slides_dialog.py tests/test_quality_report_dialog.py tests/test_performance_stats_dialog.py tests/test_error_detail_dialog.py tests/test_diagnostics_dialog.py tests/test_save_options_dialog.py tests/test_roi_export_dialog.py tests/test_gui_components.py -v` (56 passed, 0 failures in 4.66s).
- **Status**: Completed

### Task: Enhance MergeSlidesDialog Accessibility, Tooltips, Hand Cursors, and Headless Export Safety
- **Completed**: 2026-10-03
- **Changes**:
  - `src/valis_workstation/ui/dialogs/merge_slides_dialog.py`:
    - Added screen-reader accessible name (`setAccessibleName("Channel Mapping Table")`) and detailed description to `_table`.
    - Added accessible names, descriptive tooltips, object names, and `PointingHandCursor` shapes across all table row checkboxes (`include_cb`) and pseudo-color dropdowns (`color_combo`).
    - Added accessible names, object names, and `PointingHandCursor` shapes to merge options (`_duplicate_handling`, `_output_name`, `_normalize`).
    - Exposed action and dialog buttons as instance attributes (`_button_box`, `_select_all_btn`, `_select_none_btn`, `_export_config_btn`, `_ok_btn`, `_cancel_btn`) with descriptive tooltips, accessible names, object names, and `PointingHandCursor` shapes.
    - Guarded `QMessageBox.information` and `QMessageBox.critical` in `_export_config` with headless/pytest offscreen execution guards to prevent modal popup blocking in automated test runs.
  - `tests/test_merge_slides_dialog.py`:
    - Created unit tests validating accessible names, tooltips, cursor shapes, selection toggle actions (`Select All` / `Select None`), and headless JSON configuration export.
- **Verification**: Verified headlessly with `pytest tests/test_merge_slides_dialog.py tests/test_quality_report_dialog.py tests/test_performance_stats_dialog.py tests/test_error_detail_dialog.py tests/test_diagnostics_dialog.py tests/test_save_options_dialog.py tests/test_roi_export_dialog.py -v` (26 passed, 0 failures in 1.11s).
- **Status**: Completed

### Task: Enhance QualityReportDialog Accessibility, Table Copy Action, Hand Cursors, and Headless Export Safety
- **Completed**: 2026-10-03
- **Changes**:
  - `src/valis_workstation/ui/dialogs/quality_report.py`:
    - Added screen-reader accessible names and descriptions (`setAccessibleName("Alignment Quality Metrics Table")`, `setAccessibleDescription(...)`) to `_table`.
    - Added discoverable "Copy Table" button (`_copy_table_btn`) in the button row with inline visual feedback (`✓ Copied!`) and safe timer-based text restoration.
    - Added screen-reader accessible names, descriptive tooltips, and `PointingHandCursor` shapes to `_copy_table_btn`, `_export_csv_btn`, and `_close_btn`.
    - Guarded `QMessageBox.information` and `QMessageBox.critical` in `_export_csv` with headless/pytest offscreen execution guards to prevent modal popup blocking in automated runs.
  - `tests/test_quality_report_dialog.py`:
    - Created unit tests validating accessible names, tooltips, cursor shapes, copy table action and visual feedback, and headless CSV export.
- **Verification**: Verified headlessly with `pytest tests/test_quality_report_dialog.py tests/test_performance_stats_dialog.py tests/test_error_detail_dialog.py tests/test_diagnostics_dialog.py tests/test_save_options_dialog.py tests/test_roi_export_dialog.py -v` (23 passed, 0 failures in 1.39s).
- **Status**: Completed

### Task: Add Error Detail Dialog Accessibility, Pointing Hand Cursors, Lifetime-Safe Clipboard Copy, and Headless Safety
- **Completed**: 2026-10-02
- **Changes**:
  - `src/valis_workstation/ui/dialogs/error_detail_dialog.py`:
    - Exposed buttons as instance attributes (`copy_btn`, `report_btn`, `close_btn`) and collapsible group as `details_group` and text edit as `details_text`.
    - Added screen-reader accessible names, descriptive tooltips, and `PointingHandCursor` shapes across all dialog buttons and the collapsible technical details group.
    - Added lifetime-safe timer callback handling (`singleShot(2000, self, ...)` with `RuntimeError` guards) to prevent object deletion exceptions when dialog is closed during copy confirmation.
    - Added headless/pytest offscreen execution guards to `_report_issue` and `show_error_dialog` to prevent blocking modal popups during automated test runs.
  - `tests/test_error_detail_dialog.py`:
    - Added comprehensive unit tests validating accessible names, tooltips, cursor shapes, copy to clipboard action, and headless safety across `ErrorDetailDialog` and `show_error_dialog`.
- **Verification**: Verified headlessly with `pytest tests/test_error_detail_dialog.py tests/test_performance_stats_dialog.py tests/test_diagnostics_dialog.py -q` (10 passed, 0 failures in 0.47s) and `pytest tests/test_all_features.py -k ErrorDetailDialog -v` (4 passed in 0.39s).
- **Status**: Completed

### Task: Add Performance Statistics Dialog Accessibility and Headless Cache Safety
- **Completed**: 2026-10-02
- **Changes**:
  - `src/valis_workstation/ui/dialogs/performance_stats_dialog.py`:
    - Added screen-reader accessible names, descriptive tooltips, and pointing hand cursors for `_refresh_btn`, `_clear_thumb_cache_btn`, and `_close_btn`.
    - Added accessible name `"Thumbnail Cache Usage"` for the cache progress bar `_thumb_cache_bar`.
    - Added headless/test environment safety guard to `_clear_thumbnail_cache` to prevent modal popup blocking during automated test runs.
  - `tests/test_performance_stats_dialog.py`:
    - Added comprehensive unit tests validating accessible names, tooltips, cursor shapes, refresh trigger, and headless cache clearing.
- **Verification**: Verified headlessly with `pytest tests/test_performance_stats_dialog.py tests/test_all_features.py -q` (126 passed, 0 failures).
- **Status**: Completed

### Task: Add Diagnostics Dialog Clipboard Copy, Safe Lifetime Handling, and Accessibility Affordances
- **Completed**: 2026-10-02
- **Changes**:
  - `src/valis_workstation/ui/dialogs/diagnostics_dialog.py`:
    - Added "Copy to Clipboard" button (`self._copy_btn`) with inline visual `✓ Copied!` confirmation.
    - Attached context object `self` and `RuntimeError` exception protection to timer callback to prevent Qt object lifecycle errors when dialog is closed before timeout.
    - Added accessible names, descriptive tooltips, and `PointingHandCursor` across all controls (`_text`, `_refresh_btn`, `_copy_btn`, `_close_btn`).
  - `tests/test_diagnostics_dialog.py`:
    - Added unit tests validating accessibility metadata, tooltips, clipboard copy, and refresh functionality.
- **Verification**: Verified headlessly with `pytest tests/test_diagnostics_dialog.py -v` (3 passed in 0.51s) and `pytest tests/test_layout_splitters.py -v` (53 passed).
- **Status**: Completed

### Task: Remediate Pipeline Dictionary Log Formatting and Test Logger Propagation
- **Completed**: 2026-10-02
- **Changes**:
  - `src/valis_workstation/services/valis_pipeline.py`:
    - Converted `kwargs` and `vars(config)` dictionary arguments in `logger.info` calls to `str(...)` to avoid Python logging `TypeError: not all arguments converted during string formatting` when logging dictionaries with `%s`.
  - `tests/conftest.py`:
    - Added `_restore_valis_logging_propagation` fixture ensuring `valis_workstation` logger propagates to root during testing so `caplog` captures service logs reliably across the entire test suite.
- **Verification**: Verified headlessly with `pytest tests/ -q` (439 passed, 0 failures in 24.79s).
- **Status**: Completed
- **Changes**:
  - `src/valis_workstation/ui/dialogs/save_options_dialog.py`:
    - Added batch export presets (`Default (Balanced OME-TIFF)`, `Diagnostic High-Quality`, `Web / Fast Preview`, `Archival Lossless`, `Custom`) via `self._preset_combo`, allowing fast scenario-based configuration of formats, pyramid levels, compression, quality, and tile sizes.
    - Added `initial_options: dict | None = None` support to `SaveOptionsDialog.__init__` and `apply_options()` to seamlessly pre-populate the dialog from active Properties dock output settings.
    - Added "Reset to Defaults" button (`QtWidgets.QDialogButtonBox.StandardButton.Reset`) restoring recommended workstation defaults in a single click.
    - Added full screen reader accessible names and descriptive tooltips across all dialog controls (`_preset_combo`, `_write_pyramid`, `_pyramid_levels`, `_compression`, `_quality`, `_tile_size`, `_format`, `_info_label`, `reset_defaults_btn`).
  - `src/valis_workstation/main_window.py`:
    - Updated `_show_save_options()` to pass current output parameters from `_properties_dock` into `SaveOptionsDialog(self, initial_options=current_options)`.
  - `tests/test_save_options_dialog.py`:
    - Added comprehensive unit tests validating initial options mapping, preset switching, custom modifications, accessibility names, and reset to defaults.
- **Verification**: Verified headlessly with `pytest tests/test_save_options_dialog.py tests/test_all_features.py -k "SaveOptions" -v` (9 passed, 0 failures).
- **Status**: Completed

### Task: Enhance ROI Export Dialog with JSON Import/Export, Reset to Defaults, and Non-blocking Feedback
- **Completed**: 2026-09-25
- **Changes**:
  - `src/valis_workstation/ui/dialogs/roi_export_dialog.py`:
    - Replaced blocking `QMessageBox.information` modal on clipboard copy with inline visual status banner (`_feedback_label`), eliminating workflow disruption.
    - Added "Paste from JSON" action (`self.paste_json_btn`) to parse and populate `x`, `y`, `width`, `height`, and `format` directly from clipboard JSON with real-time feedback.
    - Added "Reset to Defaults" button (`QtWidgets.QDialogButtonBox.StandardButton.Reset`) restoring coordinates and export settings to standard defaults.
    - Added accessible names and tooltips across all form inputs and action buttons (`X Coordinate Pixels`, `Y Coordinate Pixels`, `Width Pixels`, `Height Pixels`, `Export Image Format`, `Reopen in Viewer`, `Copy Coordinates as JSON`, `Paste Coordinates from JSON`, `Reset to Defaults`).
  - `tests/test_roi_export_dialog.py`:
    - Created comprehensive unit tests validating defaults, accessible names, copy to JSON, paste from JSON, invalid JSON handling, and reset to defaults.
- **Verification**: Verified headlessly with `pytest tests/test_roi_export_dialog.py -v` (5 passed in 0.58s).
- **Status**: Completed

### Task: Fix scikit-image ImportError crash in _get_transformer_cls fallback
- **Completed**: 2026-09-07
- **Changes**:
  - `src/valis_workstation/services/valis_pipeline.py`:
    - Resolved circular `ModuleNotFoundError: No module named 'skimage'` where `_get_transformer_cls` caught `ImportError` from `skimage` and then erroneously attempted `from skimage.transform import SimilarityTransform`.
    - Introduced a safe, standalone `SimilarityTransform` placeholder class fallback with logging when `scikit-image` is not installed or importable.
  - `tests/test_pipeline.py`:
    - Added `test_transformer_cls_scikit_image_import_error_fallback` verifying that `_get_transformer_cls` cleanly falls back to `SimilarityTransform` without raising when `skimage` imports fail.
- **Verification**: Verified with `pytest tests/ -v` (327 passed, 0 failures across the complete test suite in 32.26s).
- **Status**: Completed


### Task: Restore MainWindow constructor backward compatibility, worker signal fallback, and resilient dock signals
- **Completed**: 2026-09-07
- **Changes**:
  - `src/valis_workstation/main_window.py`:
    - Added default argument `gpu_available: bool = False` to `MainWindow.__init__` to ensure backwards compatibility with 3-arg call sites (`app.py`, test fixtures).
    - Guarded `_project_dock.count_changed` and `_slide_preview_dock.count_changed` signal connections using `hasattr`.
    - Hardened `_update_left_tab_titles` against missing dock attributes or uninitialized tabs.
  - `src/valis_workstation/workers/valis_worker.py`:
    - Added `@property def _cancel_requested` getter/setter wrapping `_cancel_event` to restore compatibility with cancellation assertion tests.
    - Added dynamic fallback for `run_valis_pipeline` when pipeline functions or test mocks do not accept `stage_callback`.
  - `src/valis_workstation/ui/status_dock.py`:
    - Added `_show_status_message` helper to safely check `hasattr(win, "statusBar")` and prevent `AttributeError` when `StatusDock` is unparented or parented to a non-`QMainWindow`.
  - `src/valis_workstation/ui/project_dock.py` & `src/valis_workstation/ui/slide_preview_dock.py`:
    - Added `count_changed = QtCore.Signal(int)` to both docks, emitted when slides or previews are added, removed, or filtered.
    - Added `SlidePreviewDock.slide_count()` method returning total thumbnail count.
  - `tests/test_models.py` & `tests/test_all_features.py`:
    - Updated `Config` field count assertions and expected dictionary key sets to match the 23 fields added in VALIS v1.2.0.
  - `tests/test_gui_components.py`:
    - Mocked `QMessageBox.question` in `TestStatusDock.dock` fixture to adhere to headless test standards and ensure clean non-interactive log clearing.
- **Verification**: Verified with `pytest tests/ -q` (326 passed, 0 failures across the complete test suite).
- **Status**: Completed

## Backlog

- **Remaining audit plan (2026-10-16)**: (1) ~~Properties combos still elide long values~~ (done 2026-10-22: per-item tooltips + wide popup). (2) Not yet screenshotted: Layers tab (needs napari), WarpAnnotationsDialog, BlinkViewerDialog, FirstRunWizard at small size, Results toolbar, menus. (3) ~~Quick Tutorial uses hard-coded colours in Python; move to QSS~~ (done 2026-11-08: decoupled into adobe_dark.qss and high_contrast_overrides.qss with dynamic property selectors). (4) ~~Quick Tutorial "Don't show" checkbox and FirstRun wizard tutorial checkbox~~ (done 2026-10-22). (5) ~~Hard-coded #888 in splash/welcome note: check contrast~~ (done 2026-10-22: polished to #a0a0a0 >= 6.5:1 WCAG AA). (6) Update VALIS-GUI-Manual.html screenshots/text if toolbar labels matter (toolbar is icon-only below ~1450px).
- ~~Add thumbnail caching for large whole-slide image formats.~~ (Completed in `ThumbnailCache` and `thumbnail_generator.py`)
- ~~Implement batch export options for registered slide sets.~~ (Completed via `SaveOptionsDialog` batch export presets)
