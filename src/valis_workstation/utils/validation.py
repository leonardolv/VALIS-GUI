"""Pre-registration validation utilities."""

from __future__ import annotations

import logging
import re
import shutil
from pathlib import Path

from valis_workstation.constants import has_supported_extension, valis_slide_name

logger = logging.getLogger(__name__)


_INVALID_NAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
DEFAULT_PROJECT_NAME = "New Project"


def is_reserved_device_name(name: str) -> bool:
    """True when Windows would treat ``name`` as a device (``NUL``, ``con.txt``)."""
    return name.strip().split(".", 1)[0].rstrip().upper() in RESERVED_NAMES


def sanitize_project_name(text: str) -> str:
    """Return a safe single-folder name for ``output/<project_name>/``.

    Replaces characters Windows forbids (including control characters such as
    a pasted tab or newline), drops trailing dots and spaces (the
    OS strips them silently, so "x." and "x" would share a folder), and
    refuses names made only of dots: ``".."`` would send the results to the
    parent of ``output/``. Empty results fall back to the default name and
    reserved device names (with or without an extension, e.g. ``NUL.v2``)
    get a ``_project`` suffix.
    """
    name = _INVALID_NAME_CHARS.sub("_", text.strip()).rstrip(". ")
    if not name:
        name = DEFAULT_PROJECT_NAME
    # Windows treats "NUL.v2" like "NUL": the device name is whatever precedes
    # the first dot, ignoring trailing spaces.
    if is_reserved_device_name(name):
        name = f"{name}_project"
    return name


def is_valid_project_name(text: str) -> bool:
    """True when ``text`` can be used as the folder name unchanged."""
    return bool(text.strip()) and sanitize_project_name(text) == text.strip()


class ValidationResult:
    """Result of pre-registration validation."""

    def __init__(
        self,
        is_valid: bool,
        warnings: list[str] | None = None,
        errors: list[str] | None = None,
    ):
        self.is_valid = is_valid
        self.warnings = warnings or []
        self.errors = errors or []

    def has_warnings(self) -> bool:
        return len(self.warnings) > 0

    def has_errors(self) -> bool:
        return len(self.errors) > 0


def _is_folder(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def validate_guided_output_names(slides: list[Path]) -> list[str]:
    """Block known output collisions before a guided worker can create files.

    VALIS's registration engine adds numbered suffixes to exact duplicate
    stems; check the names *after* that step, including collisions with an
    already-suffixed name. Compare case-insensitively for portable output.
    """
    errors = []
    resolved: dict[Path, Path] = {}
    groups: dict[str, list[Path]] = {}
    for path in slides:
        try:
            identity = path.resolve()
        except (OSError, RuntimeError):
            identity = path.absolute()
        if identity in resolved:
            errors.append(f"Slide is listed more than once: {path.name}. Select distinct files.")
            continue
        resolved[identity] = path
        groups.setdefault(valis_slide_name(path), []).append(path)

    projected: dict[str, list[tuple[str, Path]]] = {}
    for stem, paths in groups.items():
        width = len(str(len(paths)))
        for index, path in enumerate(paths):
            name = stem if len(paths) == 1 else f"{stem}_{str(index).zfill(width)}"
            projected.setdefault(name.casefold(), []).append((name, path))
    for matches in projected.values():
        if len(matches) > 1:
            names = " + ".join(path.name for _, path in matches)
            errors.append(
                f"Output filename collision ({names}): their registered OME-TIFF names "
                "would be identical on a case-insensitive filesystem. Rename a slide."
            )
    return errors


def validate_slides(
    slides: list[Path], output_dir: Path, min_disk_space_gb: float = 10.0,
    *, probe_output: bool = True,
) -> ValidationResult:
    """
    Validate slides before registration.

    Args:
        slides: List of slide file paths
        output_dir: Output directory for registration results
        min_disk_space_gb: Minimum required disk space in GB
        probe_output: Create/probe the output directory. Disable for a read-only review.

    Returns:
        ValidationResult with errors and warnings
    """
    errors = []
    warnings = []

    # Check that all files exist
    missing_files = [s for s in slides if not s.exists()]
    if missing_files:
        errors.append(
            f"{len(missing_files)} slide file(s) not found: {', '.join(f.name for f in missing_files[:3])}"
        )

    # The same file listed twice would be registered twice and counted twice
    # below; report it plainly and treat it once.
    unique_slides = list(dict.fromkeys(slides))
    if len(unique_slides) < len(slides):
        warnings.append(
            f"{len(slides) - len(unique_slides)} slide(s) are listed more than once "
            f"and will be treated as a single slide."
        )
        slides = unique_slides

    # Check file formats (basic check - just extension)
    unsupported_files = [
        s for s in slides if not has_supported_extension(s)
    ]
    if unsupported_files:
        warnings.append(
            f"{len(unsupported_files)} file(s) may not be supported slide formats: "
            f"{', '.join(f.name for f in unsupported_files[:3])}"
        )

    # VALIS names slides by file name minus its format (so HE.ome.tiff is
    # "HE", like HE.tif) and renames clashes (HE_0, HE_1), which changes
    # every output file name; tell the user before they start.
    by_stem: dict[str, list[Path]] = {}
    for s in slides:
        by_stem.setdefault(valis_slide_name(s), []).append(s)
    clashes = [v for v in by_stem.values() if len(v) > 1]
    if clashes:
        shown = "; ".join(" + ".join(f.name for f in v) for v in clashes[:3])
        warnings.append(
            f"{len(clashes)} group(s) of slides share a file name once the "
            f"extension is ignored ({shown}). VALIS will rename them with a "
            f"numeric suffix (for example HE_0, HE_1) in its output."
        )

    # VALIS compares names case-sensitively, so A.tif and a.tif keep the names
    # "A" and "a" - but Windows and macOS treat output files named A.* and a.*
    # as the same file, so the second slide's results overwrite the first's.
    by_folded: dict[str, set[str]] = {}
    for name in by_stem:
        by_folded.setdefault(name.casefold(), set()).add(name)
    case_clashes = [sorted(v) for v in by_folded.values() if len(v) > 1]
    if case_clashes:
        shown = "; ".join(" / ".join(v) for v in case_clashes[:3])
        warnings.append(
            f"{len(case_clashes)} group(s) of slides differ only in upper/lower "
            f"case ({shown}). Windows and macOS treat their output files as the "
            f"same file, so one slide's results would overwrite the other's. "
            f"Rename one of the slides."
        )

    # Calculate total size
    existing_slides = [s for s in slides if s.exists()]
    if existing_slides:
        total_size_bytes = 0
        for s in existing_slides:
            try:
                total_size_bytes += s.stat().st_size
            except OSError as exc:
                warnings.append(f"Could not read file size for {s.name}: {exc}")
        total_size_gb = total_size_bytes / (1024**3)

        logger.info(f"Total slide size: {total_size_gb:.2f} GB")

        # Estimate required disk space (slides + registration results ~2-3x)
        estimated_space_needed = total_size_gb * 3

        # Check available disk space. output_dir may not exist yet (it is
        # created later, below) so walk up to its nearest existing ancestor
        # rather than falling back to the process's cwd, which can be on a
        # different filesystem than the actual output target.
        try:
            disk_check_path = output_dir.resolve()
            while not disk_check_path.exists():
                disk_check_path = disk_check_path.parent
            disk_usage = shutil.disk_usage(disk_check_path)
            available_gb = disk_usage.free / (1024**3)

            logger.info(f"Available disk space: {available_gb:.2f} GB")
            logger.info(f"Estimated space needed: {estimated_space_needed:.2f} GB")

            if available_gb < min_disk_space_gb:
                errors.append(
                    f"Insufficient disk space: {available_gb:.1f} GB available, {min_disk_space_gb:.1f} GB minimum required"
                )
            elif available_gb < estimated_space_needed:
                warnings.append(
                    f"Low disk space: {available_gb:.1f} GB available, "
                    f"~{estimated_space_needed:.1f} GB estimated needed. "
                    f"Registration may fail if space runs out."
                )
        except Exception:
            logger.exception("Failed to check disk space")
            warnings.append("Could not verify available disk space")

        # Warn about very large slides
        large_slides = []
        for s in existing_slides:
            try:
                if s.stat().st_size > 5 * 1024**3:  # > 5GB
                    large_slides.append(s)
            except OSError:
                # Already reported above; a file that vanished or became
                # unreadable between checks must not abort validation.
                continue
        if large_slides:
            warnings.append(
                f"{len(large_slides)} very large slide(s) detected (>5GB). "
                f"Registration may require significant memory and time."
            )

    # A folder named like a slide (``scan.tif/``) exists but cannot be read.
    not_files = [s for s in slides if _is_folder(s)]
    if not_files:
        errors.append(
            f"{len(not_files)} slide path(s) are folders, not files: "
            f"{', '.join(f.name for f in not_files[:3])}"
        )

    # Check if output path is a file (not a directory)
    if output_dir.exists() and not output_dir.is_dir():
        errors.append("Output path exists as a file, not a directory")

    if probe_output:
        # Check if output directory is writable (skipped when the path is a file:
        # that was reported above and mkdir would only add a confusing duplicate)
        try:
            if output_dir.exists() and not output_dir.is_dir():
                raise NotADirectoryError(str(output_dir))
            output_dir.mkdir(parents=True, exist_ok=True)
            test_file = output_dir / ".write_test"
            test_file.touch()
            test_file.unlink()
        except NotADirectoryError:
            pass  # already reported
        except Exception as e:
            errors.append(f"Output directory is not writable: {str(e)}")

    is_valid = len(errors) == 0
    return ValidationResult(is_valid, warnings, errors)


def log_validation_result(
    result: ValidationResult, slide_count: int, output_dir: Path
) -> None:
    """Log a structured summary of validation results.

    Parameters
    ----------
    result : ValidationResult
        Validation result from validate_slides()
    slide_count : int
        Number of slides to be registered
    output_dir : Path
        Output directory path
    """
    logger.info(
        "Validation: %d slides, output → %s",
        slide_count,
        output_dir,
    )
    if result.warnings:
        for warning in result.warnings:
            logger.warning("  ⚠ %s", warning)
    if result.errors:
        for error in result.errors:
            logger.error("  ✗ %s", error)
    if result.is_valid:
        logger.info("Validation passed")
