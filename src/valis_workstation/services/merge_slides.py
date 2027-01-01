"""Service for merging registered slides into multi-channel images."""

from __future__ import annotations

import importlib
import logging
import os
import shutil
import tempfile
from pathlib import Path
from typing import Callable

from valis_workstation.constants import compression_level_to_method
from valis_workstation.utils.exceptions import UserVisibleError
from valis_workstation.utils.validation import sanitize_project_name

logger = logging.getLogger(__name__)

# Matches valis.registration.DEFAULT_COMPRESSION's underlying value
# (pyvips.enums.ForeignTiffCompression.DEFLATE). Kept as a plain string here
# so this module never needs to import pyvips just to read a constant.
_DEFAULT_COMPRESSION = "deflate"

# Pixel formats this module knows the full-range ceiling for. Anything else
# (float, double, complex, ...) is left untouched by `_normalize_channels`
# rather than guessed at.
_FORMAT_MAX_VALUE = {
    "uchar": 255,
    "ushort": 65535,
}

# Matches the named options in `MergeSlidesDialog`'s per-channel "Color"
# combo box ("Auto" is deliberately absent - it means "let VALIS pick", not
# a color of its own). RGB, 0-255, matching `Valis.warp_and_merge_slides`'s
# own `colormap` parameter convention.
_NAMED_CHANNEL_COLORS: dict[str, tuple[int, int, int]] = {
    "Red": (255, 0, 0),
    "Green": (0, 255, 0),
    "Blue": (0, 0, 255),
    "Cyan": (0, 255, 255),
    "Magenta": (255, 0, 255),
    "Yellow": (255, 255, 0),
    "Gray": (128, 128, 128),
    "White": (255, 255, 255),
}


def _resolve_channel_colormap(
    channels: list[dict],
) -> dict[str, tuple[int, int, int]] | None:
    """Build the ``colormap`` dict ``Valis.warp_and_merge_slides`` expects
    from the per-channel "Color" choices ``MergeSlidesDialog`` collects.

    Each entry in ``channels`` is one row of the dialog's table -
    ``{"slide_name": ..., "channel_name": ..., "color": ...}``. Before this,
    ``color`` was collected into ``merge_config`` and never read anywhere in
    this module: every merge used VALIS's own automatic per-channel colors
    regardless of what a user picked in the dialog.

    Returns
    -------
    dict[str, tuple[int, int, int]] | None
        ``None`` when every channel is left on "Auto" - the caller should
        then leave ``Valis.warp_and_merge_slides``'s own ``colormap``
        default (``slide_io.CMAP_AUTO``) untouched rather than pass an
        equivalent-but-different value. Otherwise, a complete dict covering
        *every* configured channel name (not just the ones with an explicit
        color) - ``Valis.warp_and_merge_slides`` rejects a dict-style
        colormap outright, silently falling back to no colors at all, if
        any channel name it expects is missing from the dict. Channels left
        on "Auto" within an otherwise-explicit set are filled in via VALIS's
        own automatic color assignment (``valis.slide_io.get_colormap``),
        or white if that module can't be imported, so a user who colors
        some channels and leaves others on "Auto" still gets the colors
        they picked instead of losing all of them.
    """
    explicit = {
        ch["channel_name"]: _NAMED_CHANNEL_COLORS[ch["color"]]
        for ch in channels
        if ch.get("color") in _NAMED_CHANNEL_COLORS
    }
    if not explicit:
        return None

    channel_names = [ch["channel_name"] for ch in channels]
    auto_names = [name for name in channel_names if name not in explicit]

    colormap: dict[str, tuple[int, int, int]] = {}
    if auto_names:
        try:
            slide_io = importlib.import_module("valis.slide_io")
            colormap.update(slide_io.get_colormap(auto_names, is_rgb=False))
        except Exception:
            logger.warning(
                "Could not auto-assign colors for channels left on 'Auto' "
                "(%s); defaulting them to white.",
                auto_names,
            )
            colormap.update({name: (255, 255, 255) for name in auto_names})

    colormap.update(explicit)
    return colormap


DEFAULT_MERGED_NAME = "merged_image"
MERGED_SUFFIX = ".ome.tiff"
# Extensions a user may type themselves; any of them (any case) is replaced
# by the one format the merge actually writes, rather than doubled.
_TYPED_TIFF_SUFFIXES = (".ome.tiff", ".ome.tif", ".tiff", ".tif")


def merged_output_file_name(text: str | None) -> str:
    """Return a safe file name for the merged image, ending in ``.ome.tiff``.

    The "Output name" field is free text, so it is cleaned before it becomes
    a file name: a typed TIFF extension in any case (``x.OME.TIFF``,
    ``x.tif``) is not doubled, path separators and other characters Windows
    forbids become ``_`` (so ``../x`` or ``C:\\x`` cannot write outside the
    output folder), reserved device names get a suffix, and an empty name
    falls back to ``merged_image``.
    """
    name = (text or "").strip()
    lower = name.lower()
    for suffix in _TYPED_TIFF_SUFFIXES:
        if lower.endswith(suffix):
            name = name[: -len(suffix)]
            break
    if not name.strip().rstrip(". "):
        name = DEFAULT_MERGED_NAME
    return sanitize_project_name(name) + MERGED_SUFFIX


def merged_output_path(output_dir: Path | str, text: str | None) -> Path:
    """Return the file the merge would write for ``text`` inside ``output_dir``."""
    return Path(output_dir) / merged_output_file_name(text)


def merged_output_exists(output_dir: Path | str, text: str | None) -> bool:
    """True when a merge with this output name would replace an existing file."""
    return merged_output_path(output_dir, text).exists()


def unique_merged_output_name(output_dir: Path | str, text: str | None) -> str:
    """Return an output *name* (no extension) that does not exist yet.

    ``merged_image`` becomes ``merged_image_2``, ``merged_image_3``, ... when
    ``merged_image.ome.tiff`` is already in ``output_dir``. The name is
    returned unchanged when it is free.
    """
    file_name = merged_output_file_name(text)
    base = file_name[: -len(MERGED_SUFFIX)]
    if not (Path(output_dir) / file_name).exists():
        return base
    counter = 2
    while (Path(output_dir) / f"{base}_{counter}{MERGED_SUFFIX}").exists():
        counter += 1
    return f"{base}_{counter}"


def _keep_last_occurrence(
    selected_slides: list[str], channel_name_dict: dict[str, list[str]]
) -> list[str]:
    """Resolve duplicate channel *names* for "Last" duplicate handling.

    ``channel_name_dict[slide_name]`` is always a single-item list here (one
    row per slide in ``MergeSlidesDialog``'s table), so a "duplicate" means
    two different slides given the identical channel name - e.g. two rounds
    of staining both labeled "DAPI". VALIS's own ``drop_duplicates=True``
    (``Valis.warp_and_merge_slides``) always keeps whichever occurrence
    comes FIRST in slide order; there is no native "keep the last one" mode,
    which is what made "Last" byte-for-byte identical to "First" before this
    - see ``merge_registered_slides``'s docstring.

    This keeps, for each channel name shared by more than one slide, only
    the slide occurring LAST in ``selected_slides``'s order, dropping the
    earlier duplicate(s) entirely - the mirror image of what VALIS's
    ``drop_duplicates=True`` already does for "First". Slides that are kept
    stay in their original relative order (a channel name appearing once is
    always kept, regardless of position).

    Parameters
    ----------
    selected_slides : list[str]
        Slide names in the order ``MergeSlidesDialog``'s table listed them.
    channel_name_dict : dict[str, list[str]]
        ``{slide_name: [channel_name]}``, as built by
        ``merge_registered_slides``.

    Returns
    -------
    list[str]
        The subset of ``selected_slides`` to keep, in their original order.
    """
    last_index_for_name: dict[str, int] = {}
    for idx, slide_name in enumerate(selected_slides):
        channel_name = channel_name_dict[slide_name][0]
        last_index_for_name[channel_name] = idx

    return [
        slide_name
        for idx, slide_name in enumerate(selected_slides)
        if last_index_for_name[channel_name_dict[slide_name][0]] == idx
    ]


def _average_duplicate_bands(
    merged_img, all_channel_names: list[str], mode: str = "average"
) -> tuple[object, list[str]]:
    """Collapse bands that share a channel name into a single reduced band.

    ``mode`` selects the pixelwise reduction: ``"average"`` (default, mean),
    ``"maximum"`` or ``"minimum"`` (``pyvips`` ``maxpair``/``minpair``). The
    description below is written for the average case; the other two differ
    only in the reduction.

    ``Valis.warp_and_merge_slides(drop_duplicates=False)`` - what
    ``merge_registered_slides`` asks for under "Average" duplicate handling
    - keeps every duplicate-named channel as its own separate band; VALIS
    has no averaging mode of its own. This is the piece that was missing:
    for each channel name that appears more than once, replace its bands
    with their pixelwise mean, producing exactly one band per unique name,
    in first-occurrence order - the same one-band-per-name shape "First"/
    "Last" duplicate handling already produce, so an "Average" merge is
    comparable (same band count/order) to the other four options.

    Parameters
    ----------
    merged_img : pyvips.Image
        The merged image returned by ``Valis.warp_and_merge_slides`` with
        ``drop_duplicates=False`` - one band per ``(slide, channel)`` entry,
        including duplicates.
    all_channel_names : list[str]
        The channel name for each band in ``merged_img``, same order,
        same length - VALIS's own second return value.

    Returns
    -------
    tuple[pyvips.Image, list[str]]
        The band-reduced image and its deduplicated channel names, in
        matching order. When no channel name repeats, ``merged_img`` and
        ``all_channel_names`` are returned unchanged (same object, not a
        copy) - a no-op merge should not pay for one.
    """
    order: list[str] = []
    indices_by_name: dict[str, list[int]] = {}
    for idx, name in enumerate(all_channel_names):
        if name not in indices_by_name:
            indices_by_name[name] = []
            order.append(name)
        indices_by_name[name].append(idx)

    if all(len(idxs) == 1 for idxs in indices_by_name.values()):
        return merged_img, all_channel_names

    averaged_bands = []
    for name in order:
        idxs = indices_by_name[name]
        if len(idxs) == 1:
            averaged_bands.append(merged_img[idxs[0]])
            continue
        bands = [merged_img[idx] for idx in idxs]
        total = bands[0]
        for band in bands[1:]:
            if mode == "maximum":
                total = total.maxpair(band)
            elif mode == "minimum":
                total = total.minpair(band)
            else:
                total = total + band
        if mode in ("maximum", "minimum"):
            averaged_bands.append(total.cast(merged_img.format))
        else:
            averaged_bands.append((total / len(bands)).cast(merged_img.format))

    if len(averaged_bands) == 1:
        result = averaged_bands[0]
    else:
        result = averaged_bands[0].bandjoin(averaged_bands[1:])

    # Mirrors `Valis.warp_and_merge_slides`'s own interpretation handling
    # (registration.py, right after it finishes band-joining) - a
    # single-band image is "b-w", not "multiband".
    result = result.copy(interpretation="b-w" if result.bands == 1 else "multiband")

    return result, order


def _rebuild_ome_xml_for_channels(
    registrar, merged_img, channel_names: list[str], colormap, level: int = 0
) -> str:
    """Rebuild the OME-XML metadata for a band count ``warp_and_merge_slides``
    did not itself produce.

    Averaging duplicate bands (`_average_duplicate_bands`) can shrink the
    band count below what VALIS's own returned ``ome_xml`` describes (it
    was built for the pre-averaged image, with one entry per duplicate).
    Saving the averaged pixels under metadata that still lists the
    dropped duplicate channels would desynchronize the file's channel
    count from its own header. This reproduces VALIS's own OME-XML
    construction (`Valis.warp_and_merge_slides`, `registration.py`) for
    the reduced channel list instead of trying to edit the original XML.
    """
    slide_io = importlib.import_module("valis.slide_io")
    ref_slide = registrar.get_ref_slide()
    px_phys_size = ref_slide.reader.scale_physical_size(level)
    bf_dtype = slide_io.vips2bf_dtype(merged_img.format)
    out_xyczt = slide_io.get_shape_xyzct(
        (merged_img.width, merged_img.height), merged_img.bands
    )
    cmap_dict = (
        slide_io.check_colormap(colormap, channel_names)
        if colormap is not None
        else None
    )
    ome_xml_obj = slide_io.create_ome_xml(
        out_xyczt,
        bf_dtype,
        is_rgb=False,
        pixel_physical_size_xyu=px_phys_size,
        channel_names=channel_names,
        colormap=cmap_dict,
    )
    return ome_xml_obj.to_xml()


def _normalize_channels(merged_img):
    """Linearly stretch each channel/band to the full range of its pixel format.

    Each band is stretched independently so its own observed minimum maps to
    0 and its own observed maximum maps to the format's maximum value -
    equivalent to per-channel min/max contrast stretching. This is what the
    "Normalize intensities" checkbox in ``MergeSlidesDialog`` has always
    claimed to do ("Recommended for better visualization"); the flag was
    previously read into ``merge_config["normalize"]`` and then never
    consulted anywhere in this module.

    Parameters
    ----------
    merged_img : pyvips.Image
        The merged, multi-band image returned by
        ``Valis.warp_and_merge_slides`` *before* it has been saved to disk.

    Returns
    -------
    pyvips.Image
        A new image with the same number of bands, each independently
        contrast-stretched. If ``merged_img``'s pixel format isn't one this
        function knows the ceiling for, or a band is already flat (constant
        value, so there is nothing to stretch), that band is returned
        unchanged rather than risking a division by zero or guessing at a
        format's range.
    """
    max_value = _FORMAT_MAX_VALUE.get(merged_img.format)
    if max_value is None:
        logger.warning(
            "Skipping channel normalization: unsupported pixel format %r "
            "(only %s are supported)",
            merged_img.format,
            sorted(_FORMAT_MAX_VALUE),
        )
        return merged_img

    stretched_bands = []
    for band_idx in range(merged_img.bands):
        band = merged_img[band_idx]
        band_min = band.min()
        band_max = band.max()
        if band_max <= band_min:
            stretched_bands.append(band)
            continue
        scale = max_value / (band_max - band_min)
        stretched_bands.append(((band - band_min) * scale).cast(merged_img.format))

    if len(stretched_bands) == 1:
        return stretched_bands[0]
    return stretched_bands[0].bandjoin(stretched_bands[1:])


def merge_registered_slides(
    registrar,
    merge_config: dict,
    output_path: Path,
    save_config: dict | None = None,
    progress_callback: Callable[[int], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> Path:
    """Merge registered slides into a single multi-channel image.

    Parameters
    ----------
    registrar
        VALIS registrar object with registered slides
    merge_config : dict
        Configuration from MergeSlidesDialog:
        - channels: list of dict with slide_name, channel_name, color (a
          named color, e.g. "Red", or "Auto" to let VALIS pick - see
          `_resolve_channel_colormap`). Only rows still checked in the
          dialog's "Include" column are present here, and the merge is
          restricted to exactly those slides (via an explicit
          `src_f_list`) - VALIS's own `warp_and_merge_slides` default is
          every slide in the registrar.
        - duplicate_handling: "average", "maximum", "minimum", "first", "last"
          - a duplicate is two different slides given the same channel name.
            "First"/"Last" keep whichever slide's channel occurs first/last
            in `channels`'s order and drop the other(s); "Maximum"/"Minimum"
            aren't supported by VALIS and fall back to "first" with a
            logged warning; "Average" builds the image with every
            duplicate band still present (VALIS has no averaging mode of
            its own) and then collapses same-named bands into their
            pixelwise mean itself - see `_average_duplicate_bands`.
            "Last" used to be silently identical to "First"
            (it set the same VALIS flag and never actually reordered
            anything, despite its own log message claiming otherwise) -
            see `_keep_last_occurrence`.
        - output_name: str
        - normalize: bool
    output_path : Path
        Directory where merged image will be saved
    save_config : dict | None
        Optional save configuration (pyramid, compression, tile_wh, Q)
    progress_callback : Callable[[int], None] | None
        Optional callback for progress updates (0-100)
    cancel_check : Callable[[], bool] | None
        Optional callback to check if cancellation was requested

    Returns
    -------
    Path
        Path to the saved merged image

    Raises
    ------
    UserVisibleError
        If merge fails or is cancelled
    """
    if not merge_config.get("channels"):
        raise UserVisibleError("No channels selected for merging.")

    logger.info(f"Merging {len(merge_config['channels'])} channels")

    if progress_callback:
        progress_callback(10)

    # Build channel name dictionary
    # Format: {slide_filename: [channel_names]}
    channel_name_dict = {}
    selected_slides = []

    for ch in merge_config["channels"]:
        slide_name = ch["slide_name"]
        channel_name = ch["channel_name"]

        if slide_name not in channel_name_dict:
            channel_name_dict[slide_name] = []
            selected_slides.append(slide_name)

        channel_name_dict[slide_name].append(channel_name)

    logger.info(f"Channel mapping: {channel_name_dict}")

    # Resolve "Last" duplicate handling BEFORE `src_f_list` is built below -
    # VALIS's own `drop_duplicates` flag (set further down) always keeps
    # whichever occurrence comes first in slide order, so "Last" has to be
    # resolved ourselves by dropping the earlier duplicate slide(s) here.
    # See `_keep_last_occurrence`'s docstring.
    duplicate_handling = merge_config.get("duplicate_handling", "average").lower()
    if duplicate_handling == "last":
        selected_slides = _keep_last_occurrence(selected_slides, channel_name_dict)
        channel_name_dict = {name: channel_name_dict[name] for name in selected_slides}
        logger.info(f"Channel mapping after 'last' dedup: {channel_name_dict}")

    # Restrict the merge to only the slides still checked in the "Include"
    # column of MergeSlidesDialog's table (also driven by its "Select
    # All"/"Select None" buttons). `Valis.warp_and_merge_slides` defaults
    # `src_f_list` to `registrar.get_sorted_img_f_list()` - EVERY slide in
    # the registrar - whenever it isn't passed explicitly, so leaving this
    # unset silently merged every registered slide regardless of what the
    # user unchecked. Worse than a no-op: any slide left out of
    # `channel_name_dict` above (because its row was unchecked) has no
    # entry for `warp_and_merge_slides` to look up, so it raised a bare
    # `KeyError` the moment a real merge tried to process it - deselecting
    # even one slide could crash the merge outright rather than merely
    # ignoring the choice.
    try:
        src_f_list = [registrar.slide_dict[name].src_f for name in selected_slides]
    except KeyError as exc:
        raise UserVisibleError(
            f"Selected slide {exc} was not found among the registered slides."
        ) from exc

    if progress_callback:
        progress_callback(20)

    if cancel_check and cancel_check():
        raise UserVisibleError("Merge cancelled by user")

    # Prepare output path
    output_name = merged_output_file_name(merge_config.get("output_name"))
    output_file = output_path / output_name
    output_file.parent.mkdir(parents=True, exist_ok=True)

    logger.info(f"Output file: {output_file}")

    # Written here first. An earlier merged slide with the same name is
    # replaced only by a finished one. The folder keeps the file name free of
    # extra dots, which VALIS would read as another extension.
    staging_dir = Path(tempfile.mkdtemp(prefix=".merge-", dir=output_file.parent))
    staged_file = staging_dir / output_file.name

    # Build merge parameters
    merge_kwargs = {
        "dst_f": str(staged_file),
        "channel_name_dict": channel_name_dict,
        "src_f_list": src_f_list,
        "non_rigid": True,  # Use non-rigid warping if available
    }

    # Per-channel colors chosen in MergeSlidesDialog. Leave VALIS's own
    # `colormap` default (auto-assigned) untouched when every channel is
    # still on "Auto" - only override it when the user actually picked
    # something.
    colormap = _resolve_channel_colormap(merge_config["channels"])
    if colormap is not None:
        merge_kwargs["colormap"] = colormap

    # Handle duplicate channels based on user selection. `duplicate_handling`
    # was already read above (needed before `src_f_list` was built for the
    # "last" case); this just maps it to VALIS's own `drop_duplicates` flag.
    if duplicate_handling == "average":
        merge_kwargs["drop_duplicates"] = False  # Keep duplicates and average
    elif duplicate_handling in ["maximum", "minimum"]:
        # VALIS has no max/min mode; keep every band and reduce them
        # ourselves via `_average_duplicate_bands(mode=...)` below.
        merge_kwargs["drop_duplicates"] = False
    elif duplicate_handling == "first":
        merge_kwargs["drop_duplicates"] = True
    elif duplicate_handling == "last":
        # Duplicates were already resolved above by `_keep_last_occurrence`
        # (only the last-occurring slide for each channel name survived
        # into `selected_slides`/`channel_name_dict`/`src_f_list`), so no
        # duplicate channel names remain for VALIS itself to drop.
        merge_kwargs["drop_duplicates"] = False

    # Add save options if provided
    if save_config:
        if save_config.get("pyramid_levels", 0) > 0:
            merge_kwargs["pyramid"] = True
        if save_config.get("compression_level") is not None:
            # `compression_level` is the GUI's 0-9 spinbox value, not a
            # compression *method name* - VALIS forwards this straight
            # through to `pyvips.Image.tiffsave`, which calls `.lower()`
            # on it, so passing the raw int crashed every merge that
            # reached the save step with `AttributeError: 'int' object
            # has no attribute 'lower'`.
            merge_kwargs["compression"] = compression_level_to_method(
                save_config["compression_level"]
            )
        if save_config.get("tile_size"):
            merge_kwargs["tile_wh"] = save_config["tile_size"]
        if save_config.get("image_quality"):
            merge_kwargs["Q"] = save_config["image_quality"]

    logger.info(f"Merge parameters: {merge_kwargs}")

    if progress_callback:
        progress_callback(30)

    normalize = bool(merge_config.get("normalize"))

    # Whether there is anything for "Average" duplicate handling to actually
    # average - computed from `channel_name_dict` itself (a duplicate is two
    # different slides sharing one channel name) rather than by always
    # taking the slower unsaved-build-then-save-ourselves path "just in
    # case". Unaffected by the "last" dedup above, since that only mutates
    # `channel_name_dict` when `duplicate_handling == "last"`.
    flattened_channel_names = [
        name for names in channel_name_dict.values() for name in names
    ]
    has_duplicate_channel_names = len(set(flattened_channel_names)) != len(
        flattened_channel_names
    )

    try:
        if cancel_check and cancel_check():
            raise UserVisibleError("Merge cancelled by user")

        # Call VALIS warp_and_merge_slides
        logger.info("Starting slide merge operation")

        # "Average" needs the same unsaved-build-then-save-ourselves path as
        # normalize: collapsing duplicate bands into their mean is pixel
        # work this module has to do, and VALIS's own direct-to-disk save
        # (the `else` branch below) never hands the pixels back for that.
        reduces_duplicates = duplicate_handling in (
            "average",
            "maximum",
            "minimum",
        )
        needs_unsaved_build = normalize or (
            reduces_duplicates and has_duplicate_channel_names
        )

        if needs_unsaved_build:
            # Ask VALIS to build (and return) the merged image instead of
            # having it write to disk directly, so this module can rewrite
            # pixels (averaging and/or normalizing) before the real save.
            unsaved_kwargs = dict(merge_kwargs)
            unsaved_kwargs["dst_f"] = None
            merged_img, all_channel_names, ome_xml = registrar.warp_and_merge_slides(
                **unsaved_kwargs
            )

            if cancel_check and cancel_check():
                raise UserVisibleError("Merge cancelled by user")

            if progress_callback:
                progress_callback(60)

            if reduces_duplicates:
                original_names = all_channel_names
                merged_img, all_channel_names = _average_duplicate_bands(
                    merged_img, all_channel_names, mode=duplicate_handling
                )
                if all_channel_names != original_names:
                    # Averaging actually dropped duplicate bands - VALIS's
                    # own `ome_xml` still describes the pre-averaged band
                    # count/names, which would now disagree with what is
                    # about to be saved.
                    ome_xml = _rebuild_ome_xml_for_channels(
                        registrar, merged_img, all_channel_names, colormap
                    )

            if normalize:
                merged_img = _normalize_channels(merged_img)

            slide_io = importlib.import_module("valis.slide_io")
            tile_wh = merge_kwargs.get("tile_wh")
            if tile_wh is None:
                ref_slide = registrar.get_ref_slide()
                tile_wh = slide_io.get_tile_wh(
                    reader=ref_slide.reader,
                    level=0,
                    out_shape_wh=(merged_img.width, merged_img.height),
                )

            slide_io.save_ome_tiff(
                merged_img,
                dst_f=str(staged_file),
                ome_xml=ome_xml,
                tile_wh=tile_wh,
                compression=merge_kwargs.get("compression", _DEFAULT_COMPRESSION),
                Q=merge_kwargs.get("Q", 100),
                pyramid=merge_kwargs.get("pyramid", True),
            )
        else:
            registrar.warp_and_merge_slides(**merge_kwargs)

        if progress_callback:
            progress_callback(90)

        # save_ome_tiff can return without writing (float pixels with JPEG).
        # The app offers no such combination today, but never report it as done.
        if not staged_file.is_file() or staged_file.stat().st_size == 0:
            raise UserVisibleError(
                "No merged slide was written. Check the log for the reason."
            )
        if cancel_check and cancel_check():
            raise UserVisibleError("Merge cancelled by user")
        os.replace(staged_file, output_file)

        logger.info(f"Merge completed successfully: {output_file}")

        if progress_callback:
            progress_callback(100)

        return output_file

    except Exception as exc:
        logger.exception("Slide merge failed")
        raise UserVisibleError(f"Failed to merge slides: {exc}") from exc
    finally:
        shutil.rmtree(staging_dir, ignore_errors=True)
