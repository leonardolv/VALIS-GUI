"""Check the files produced by a guided registration before showing success."""

from __future__ import annotations

import csv
from collections import Counter
from itertools import islice
from pathlib import Path
from typing import Callable

from valis_workstation.utils.exceptions import UserVisibleError


def verify_guided_outputs(
    result: dict, destination: Path, inputs: list[Path], cancel_check: Callable[[], bool],
) -> None:
    """Verify slide identities, the CSV and sampled TIFF pixels on the worker thread."""
    import pyvips

    def check_cancel() -> None:
        if cancel_check():
            raise UserVisibleError("Registration cancelled by user")

    check_cancel()
    destination = destination.resolve()
    registered_dir = Path(result["registered_dir"]).resolve()
    summary = Path(result["summary_csv"]).resolve()
    if (
        Path(result["output_dir"]).resolve() != destination
        or registered_dir != destination / "registered"
        or summary != destination / "summary.csv"
    ):
        raise UserVisibleError("Registration reported unexpected output paths.")

    slide_paths: dict[str, Path] = {}
    for slide in result["slides"]:
        name = slide["name"]
        if not isinstance(name, str) or not name or name in (".", "..") or any(c in name for c in "/\\"):
            raise UserVisibleError("Registration reported an invalid slide name.")
        if name in slide_paths:
            raise UserVisibleError("Registration reported a duplicate slide name.")
        slide_paths[name] = Path(slide["src"]).resolve()
    if Counter(slide_paths.values()) != Counter(path.resolve() for path in inputs):
        raise UserVisibleError("The reported slides do not match the selected inputs.")

    if not summary.is_file() or not summary.stat().st_size:
        raise UserVisibleError("The registration summary is missing or empty.")
    with summary.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        headers = reader.fieldnames or []
        if headers.count("from") != 1 or headers.count("filename") != 1:
            raise UserVisibleError("The registration summary is missing its slide columns.")
        reported: dict[str, Path] = {}
        for row in islice(reader, len(slide_paths) + 1):
            check_cancel()
            name, path = row["from"], row["filename"]
            if not name or not path or name in reported or None in row or None in row.values():
                raise UserVisibleError("The registration summary has an invalid or duplicate slide row.")
            reported[name] = Path(path).resolve()
        if reported != slide_paths:
            raise UserVisibleError("The registration summary does not match the selected slides.")

    expected = {f"{name}.ome.tiff" for name in slide_paths}
    observed = {path.name for path in registered_dir.iterdir() if path.name.lower().endswith(".ome.tiff")}
    if expected != observed:
        raise UserVisibleError("The registered image filenames do not match the selected slides.")

    for filename in sorted(expected):
        check_cancel()
        path = registered_dir / filename
        if not path.is_file() or path.resolve().parent != registered_dir:
            raise UserVisibleError(f"Invalid registered image: {filename}")
        try:
            # Opening and querying dimensions is lazy. Request a pixel from
            # two tiles without materializing the whole slide.
            image = pyvips.Image.tiffload(str(path), access="random", fail_on="error")
            image.getpoint(0, 0)
            image.getpoint(image.width // 2, image.height // 2)
        except pyvips.Error as exc:
            raise UserVisibleError(f"Could not decode registered image: {filename}") from exc
    check_cancel()
