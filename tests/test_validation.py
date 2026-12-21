"""Tests for validation utilities."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from valis_workstation.utils.validation import ValidationResult, validate_slides


class TestValidationResult:
    def test_no_errors_no_warnings(self) -> None:
        r = ValidationResult(is_valid=True)
        assert r.is_valid
        assert not r.has_errors()
        assert not r.has_warnings()

    def test_with_errors(self) -> None:
        r = ValidationResult(is_valid=False, errors=["bad"])
        assert not r.is_valid
        assert r.has_errors()

    def test_with_warnings(self) -> None:
        r = ValidationResult(is_valid=True, warnings=["watch out"])
        assert r.is_valid
        assert r.has_warnings()
        assert not r.has_errors()


class TestValidateSlides:
    def test_all_files_exist(self, tmp_path: Path) -> None:
        s1 = tmp_path / "s1.tif"
        s2 = tmp_path / "s2.tif"
        s1.write_bytes(b"\x00" * 100)
        s2.write_bytes(b"\x00" * 100)

        out = tmp_path / "output"
        result = validate_slides([s1, s2], out)
        assert result.is_valid

    def test_missing_file_produces_error(self, tmp_path: Path) -> None:
        missing = tmp_path / "does_not_exist.tif"
        out = tmp_path / "output"

        result = validate_slides([missing], out)
        assert result.has_errors()
        assert any("not found" in e for e in result.errors)

    def test_unsupported_extension_produces_warning(self, tmp_path: Path) -> None:
        f = tmp_path / "file.bmp"
        f.write_bytes(b"\x00" * 100)
        out = tmp_path / "output"

        result = validate_slides([f], out)
        # .bmp is not in supported_extensions → warning
        assert result.has_warnings()

    def test_output_dir_created(self, tmp_path: Path) -> None:
        f = tmp_path / "slide.tif"
        f.write_bytes(b"\x00" * 100)
        out = tmp_path / "nested" / "output"

        result = validate_slides([f], out)
        assert result.is_valid
        assert out.exists()

    def test_empty_slide_list(self, tmp_path: Path) -> None:
        out = tmp_path / "output"
        result = validate_slides([], out)
        # No missing files → valid
        assert result.is_valid

    def test_disk_space_check_targets_output_dir_not_cwd(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The free-space check must probe output_dir's own filesystem, even
        when output_dir does not exist yet -- not fall back to the process's
        cwd, which can be an unrelated filesystem."""
        import valis_workstation.utils.validation as validation_module

        f = tmp_path / "slide.tif"
        f.write_bytes(b"\x00" * 100)

        # output_dir itself doesn't exist; its parent does.
        out = tmp_path / "not_yet_created" / "output"

        # Point cwd somewhere else entirely, so a wrong fallback would be
        # observably different from the correct target.
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        monkeypatch.chdir(elsewhere)

        seen_paths = []
        real_disk_usage = shutil.disk_usage

        def _spy_disk_usage(path):
            seen_paths.append(Path(path))
            return real_disk_usage(path)

        monkeypatch.setattr(validation_module.shutil, "disk_usage", _spy_disk_usage)

        validate_slides([f], out)

        assert seen_paths, "disk_usage was never called"
        checked = seen_paths[0]
        assert checked != elsewhere.resolve()
        # The checked path must be an ancestor of (or equal to) output_dir,
        # i.e. somewhere under tmp_path -- not the unrelated cwd.
        assert tmp_path.resolve() in (checked, *checked.parents)


def test_duplicate_stems_warn(tmp_path: Path) -> None:
    a, b = tmp_path / "HE.tif", tmp_path / "HE.svs"
    a.write_bytes(b"x")
    b.write_bytes(b"x")
    r = validate_slides([a, b], tmp_path / "out", min_disk_space_gb=0.0)
    assert any("HE_0" in w for w in r.warnings)


class TestValidateSlidesRobustness:
    def test_stat_failure_during_large_slide_check_does_not_crash(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        f = tmp_path / "s1.tif"
        f.write_bytes(b"\x00" * 100)
        real_stat = Path.stat
        calls = {"n": 0}

        def flaky_stat(self, *a, **k):  # type: ignore[no-untyped-def]
            if self.name == "s1.tif":
                calls["n"] += 1
                if calls["n"] > 2:  # exists() + size loop succeed, later call fails
                    raise PermissionError("denied")
            return real_stat(self, *a, **k)

        monkeypatch.setattr(Path, "stat", flaky_stat)
        result = validate_slides([f], tmp_path / "output")
        assert isinstance(result, ValidationResult)

    def test_output_path_that_is_a_file_reports_one_error(
        self, tmp_path: Path
    ) -> None:
        s = tmp_path / "s1.tif"
        s.write_bytes(b"\x00" * 100)
        out = tmp_path / "out"
        out.write_text("x")
        result = validate_slides([s], out)
        assert not result.is_valid
        assert len(result.errors) == 1
        assert "file, not a directory" in result.errors[0]


@pytest.mark.parametrize(
    "names",
    [
        ("HE.ome.tiff", "HE.tif"),
        ("HE.ome.tif", "HE.svs"),
        ("HE.OME.TIFF", "HE.ndpi"),
    ],
)
def test_compound_extension_clash_warns(tmp_path: Path, names: tuple[str, str]) -> None:
    # VALIS names HE.ome.tiff "HE" (Path.stem gives "HE.ome"), so it clashes
    # with HE.tif and both are renamed HE_0 / HE_1.
    paths = [tmp_path / n for n in names]
    for p in paths:
        p.write_bytes(b"x")
    r = validate_slides(paths, tmp_path / "out", min_disk_space_gb=0.0)
    assert any("HE_0" in w for w in r.warnings)


def test_different_names_with_ome_extension_do_not_warn(tmp_path: Path) -> None:
    a, b = tmp_path / "HE.ome.tiff", tmp_path / "HE_ome.tif"
    a.write_bytes(b"x")
    b.write_bytes(b"x")
    r = validate_slides([a, b], tmp_path / "out", min_disk_space_gb=0.0)
    assert not any("HE_0" in w for w in r.warnings)


@pytest.mark.parametrize(
    ("file_name", "expected"),
    [
        ("HE.ome.tiff", "HE"),
        ("HE.ome.tif", "HE"),
        ("HE.OME.TIFF", "HE"),
        ("HE.tif", "HE"),
        ("sample.v2.svs", "sample.v2"),
        ("notes.txt", "notes"),
    ],
)
def test_valis_slide_name(file_name: str, expected: str) -> None:
    from valis_workstation.constants import valis_slide_name

    assert valis_slide_name(Path("/x") / file_name) == expected


def test_folder_named_like_a_slide_is_an_error(tmp_path):
    (tmp_path / "scan.tif").mkdir()
    result = validate_slides([tmp_path / "scan.tif"], tmp_path / "out", 0.0001)
    assert any("folders, not files" in e for e in result.errors)


def test_duplicate_slide_path_is_reported_once_not_as_a_name_clash(tmp_path):
    f = tmp_path / "a.tif"
    f.write_bytes(b"x")
    result = validate_slides([f, f], tmp_path / "out", 0.0001)
    assert any("listed more than once" in w for w in result.warnings)
    assert not any("share a file name" in w for w in result.warnings)

def test_case_only_name_clash_warns(tmp_path: Path) -> None:
    # VALIS keeps "A" and "a" distinct, but their output files share a name on
    # case-insensitive file systems (Windows, macOS).
    a, b = tmp_path / "A.tif", tmp_path / "a.svs"
    a.write_bytes(b"x")
    b.write_bytes(b"x")
    r = validate_slides([a, b], tmp_path / "out", min_disk_space_gb=0.0)
    assert any("upper/lower case" in w and "A / a" in w for w in r.warnings)
    assert not any("HE_0" in w for w in r.warnings)


def test_identical_case_clash_does_not_double_warn(tmp_path: Path) -> None:
    a, b = tmp_path / "HE.tif", tmp_path / "HE.svs"
    a.write_bytes(b"x")
    b.write_bytes(b"x")
    r = validate_slides([a, b], tmp_path / "out", min_disk_space_gb=0.0)
    assert not any("upper/lower case" in w for w in r.warnings)
