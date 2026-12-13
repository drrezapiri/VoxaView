# Copyright (c) 2026 Reza Piri.
"""Local selection, series registry transactions and reference geometry."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pydicom
from pydicom.errors import InvalidDicomError

from .local_io import discover, IntakeError, file_signature
from .nifti import inspect_nifti_file, is_nifti_path, is_nrrd_path


def classify(paths):
    dicom, nrrd, candidates, ignored = [], [], [], 0
    seen = set()
    for selected in map(Path, paths):
        folder = selected.is_dir()
        for path in sorted(selected.rglob("*")) if folder else [selected]:
            path = path.resolve()
            if path in seen or path.is_dir():
                continue
            seen.add(path)
            if is_nifti_path(path):
                try:
                    signature = file_signature(path)
                    candidate = inspect_nifti_file(str(path))
                    candidate["file_signature"] = signature
                    candidates.append(candidate)
                except Exception:
                    raise IntakeError(
                        "The NIfTI header, spatial units or scalar data could not be read."
                    ) from None
            elif is_nrrd_path(path):
                nrrd.append(path)
            else:
                try:
                    header = pydicom.dcmread(
                        path, stop_before_pixels=True, specific_tags=["Rows", "Columns"]
                    )
                    if "Rows" not in header or "Columns" not in header:
                        raise InvalidDicomError()
                    dicom.append(path)
                except InvalidDicomError:
                    if path.suffix.lower() in (".dcm", ".dicom"):
                        raise IntakeError(
                            "One of the selected DICOM images could not be read."
                        ) from None
                    ignored += 1
    if not (dicom or nrrd or candidates):
        raise IntakeError("No readable DICOM, NIfTI or NRRD images were found.")
    return dicom, nrrd, candidates, ignored


def reference_signatures(studies):
    """Offer only full regular physical grids as segmentation backgrounds."""
    result = []
    for key, study in studies.items():
        for uid, paths in study.series.items():
            cache = study.volumes.get(uid)
            if cache:
                if not cache["physical_grid"]:
                    continue
                shape = cache["volume"].shape[::-1]
                affine = cache["affine_ras"]
            else:
                headers = study.headers(uid)
                first = headers[0]
                shape = (first.Columns, first.Rows, len(headers))
                directions = np.array(first.ImageOrientationPatient).reshape(2, 3)
                positions = np.array(
                    [ds.ImagePositionPatient for ds in headers], dtype=float
                )
                if len(headers) > 1:
                    step = (positions[-1] - positions[0]) / (len(headers) - 1)
                    if not np.allclose(
                        positions,
                        positions[0] + np.arange(len(headers))[:, None] * step,
                        rtol=0,
                        atol=1e-3,
                    ):
                        continue
                else:
                    dz = float(
                        getattr(first, "SpacingBetweenSlices", 0)
                        or getattr(first, "SliceThickness", 0)
                        or 0
                    )
                    if not np.isfinite(dz) or dz <= 0:
                        continue
                    step = np.cross(*directions) * dz
                dy, dx = map(float, first.PixelSpacing)
                affine = np.eye(4)
                affine[:3, :3] = np.column_stack(
                    (directions[0] * dx, directions[1] * dy, step)
                )
                affine[:3, 3] = positions[0]
                affine = np.diag([-1.0, -1.0, 1.0, 1.0]) @ affine
            result.append(
                dict(
                    shape=shape,
                    affine=affine,
                    uid=uid,
                    study_key=key,
                    source_type=study.source_types.get(uid, "DICOM"),
                    source_path=paths[0] if cache else "",
                    label=study.info[uid]["description"],
                )
            )
    return result


def append_studies(current, incoming, protected):
    """Build a replacement registry; retain existing series and their edit contexts."""
    result = dict(current)
    for key, new in incoming.items():
        old = result.get(key)
        if old is None:
            result[key] = new
            continue
        merged = replace(
            old,
            series=old.series.copy(),
            info=old.info.copy(),
            signatures=old.signatures.copy(),
            volumes=old.volumes.copy(),
            source_types=old.source_types.copy(),
            planes=old.planes.copy(),
        )
        for uid, paths in new.series.items():
            item = new
            if uid in old.series:
                existing = old.series[uid]
                if uid in old.volumes:
                    if paths != existing or uid not in new.volumes:
                        raise IntakeError(
                            "The selected series conflicts with an existing volume."
                        )
                    prior, candidate = old.volumes[uid], new.volumes[uid]
                    if (
                        not np.array_equal(prior["affine_ras"], candidate["affine_ras"])
                        or prior["value_unit"] != candidate["value_unit"]
                        or prior["physical_grid"] != candidate["physical_grid"]
                        or not np.array_equal(
                            prior["volume"], candidate["volume"], equal_nan=True
                        )
                    ):
                        raise IntakeError(
                            "The volume changed since it was opened. Use Replace to reload."
                        )
                    continue
                if any(old.signatures[p] != file_signature(Path(p)) for p in existing):
                    raise IntakeError(
                        "The existing series changed on disk. Use Replace to reload."
                    )
                if all(p in existing for p in paths):
                    continue
                if (key, uid) in protected:
                    raise IntakeError(
                        "This series has a reviewed segmentation plan. Replace to change its grid."
                    )
                combined = list(dict.fromkeys([*existing, *paths]))
                item = discover(combined)[key]
            merged.series[uid] = item.series[uid]
            merged.info[uid] = item.info[uid]
            merged.signatures.update(item.signatures)
            if uid in item.planes:
                merged.planes[uid] = item.planes[uid]
            if uid in item.volumes:
                merged.volumes[uid] = item.volumes[uid]
                merged.source_types[uid] = item.source_types[uid]
        result[key] = merged
    return result
