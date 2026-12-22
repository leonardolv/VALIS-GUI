# VALIS-GUI - AI development rules

A desktop app (PySide6) for aligning whole-slide images, built on the VALIS registration library. This repository contains both.

## Before you start

1. Read [AGENTS.md](AGENTS.md) for shared rules, claims and review.
2. Check the In Progress sections of `AGENT_TASK_LOG.md` and `GUI_UX_TASK_LOG.md`, and open pull requests, before you claim work. Do not read the whole logs.
3. Trust the code over a guide. If they disagree, check the behavior and correct the guide.

## Where things are

- `src/valis_workstation/` is the desktop app. Most work belongs here. `python run_valis_workstation.py` starts it.
- `src/valis_workstation/services/valis_pipeline.py` connects the app to the library. `workers/` runs long jobs. `ui/` holds the windows and docks.
- `valis/` is the upstream registration library. Change it only when the fix belongs there, and explain why.

## Rules

- Never change registration settings, defaults, transforms or output scale silently. They change scientific results.
- Report success only after checking the real output. A missing, empty or wrongly named slide is a failure.
- If the library cannot apply a setting, tell the user (`unapplied_save_options`).
- Never load a whole slide into memory, and never write over the user's original slides.
- Run registration, merging and thumbnails in workers, with progress and cancel.
- Styles are in `src/valis_workstation/styles/`.
- The owner has decided that all his apps are dark only. Do not add or extend other themes. A high-contrast option still exists. Remove it only as a separate change. This covers the interface, not slide images, color maps or reports.

## Tests

- `python -m pytest tests -q` with `QT_QPA_PLATFORM=offscreen`. These tests cover the desktop app.
- Output checks in `test_registration_wizard.py` need `pyvips` and libvips. Without them they fail, which is not a fault in the code.
- Passing tests do not prove that two slides align. For registration changes, also run `scripts/smoke_windows_workstation.py --guided` on Windows, or say that it was not done.

## Documentation

When a control or workflow changes, update `VALIS-GUI-Manual.html` and `VALIS-GUI-Tutorial.html` in the same pull request.

## Delivery

- Work on a branch and open a pull request. Never push to `main` directly. Where `AGENTS.md` says `git push`, push the task branch only.
- This is a fork of `MathOnco/valis`. Open pull requests only in the owner's repository, never upstream. Keep upstream code, license and citations intact unless the change needs them.
- Before you call a failing test an existing problem, run it on a clean `main`.
- Keep this file short. Put detail in `docs/`.
