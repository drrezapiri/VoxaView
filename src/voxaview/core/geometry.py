# Copyright (c) 2026 Reza Piri.
"""Pure patient-space geometry helpers for PiriView Nav2.

This module deliberately contains no Qt, pydicom, NumPy, legacy collage state,
or rendering logic.  It receives already-extracted DICOM plane geometry and
performs the clinical navigation decisions used by v346.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from statistics import median
from typing import Iterable, List, Optional, Sequence, Tuple


Vector3 = Tuple[float, float, float]


@dataclass(frozen=True)
class Nav2PlaneGeometry:
    slice_index: int
    patient_point: Vector3
    normal: Vector3
    frame_of_reference_uid: str
    series_uid: str = ""


def _vector3(value: Sequence[float]) -> Vector3:
    if value is None or len(value) < 3:
        raise ValueError("Expected a 3-vector")
    return (float(value[0]), float(value[1]), float(value[2]))


def normalize_vector(value: Sequence[float]) -> Vector3:
    x, y, z = _vector3(value)
    length = sqrt(x * x + y * y + z * z)
    if length <= 1.0e-12:
        raise ValueError("Zero-length geometry vector")
    return (x / length, y / length, z / length)


def dot(first: Sequence[float], second: Sequence[float]) -> float:
    a = _vector3(first)
    b = _vector3(second)
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def subtract(first: Sequence[float], second: Sequence[float]) -> Vector3:
    a = _vector3(first)
    b = _vector3(second)
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def normals_compatible(
    first: Sequence[float],
    second: Sequence[float],
    minimum_absolute_dot: float = 0.995,
) -> bool:
    """Treat parallel and anti-parallel slice normals as the same plane family."""
    try:
        value = abs(dot(normalize_vector(first), normalize_vector(second)))
    except Exception:
        return False
    return value >= float(minimum_absolute_dot)


def nearest_patient_plane(
    source: Nav2PlaneGeometry,
    targets: Iterable[Nav2PlaneGeometry],
    minimum_absolute_dot: float = 0.995,
) -> Tuple[Optional[int], Optional[float], str]:
    """Map one source plane to the nearest compatible target patient-space plane.

    Returns ``(slice_index, distance_mm, reason)``.  No proportional or index
    fallback is ever used.  The caller should not synchronize when slice_index
    is None.
    """
    source_uid = str(source.frame_of_reference_uid or "").strip()
    if not source_uid:
        return None, None, "geometry mismatch: source FrameOfReferenceUID missing"

    source_normal = normalize_vector(source.normal)
    source_point = _vector3(source.patient_point)

    compatible: List[Tuple[float, int]] = []
    saw_frame_mismatch = False
    saw_orientation_mismatch = False
    saw_geometry = False

    for target in targets:
        saw_geometry = True
        target_uid = str(target.frame_of_reference_uid or "").strip()
        if not target_uid or target_uid != source_uid:
            saw_frame_mismatch = True
            continue
        if not normals_compatible(
            source_normal,
            target.normal,
            minimum_absolute_dot=minimum_absolute_dot,
        ):
            saw_orientation_mismatch = True
            continue
        target_normal = normalize_vector(target.normal)
        distance = abs(dot(target_normal, subtract(source_point, target.patient_point)))
        compatible.append((float(distance), int(target.slice_index)))

    if compatible:
        compatible.sort(key=lambda pair: (pair[0], pair[1]))
        distance, slice_index = compatible[0]
        return int(slice_index), float(distance), "ok"

    if saw_frame_mismatch:
        return None, None, "geometry mismatch: FrameOfReferenceUID differs or is missing"
    if saw_orientation_mismatch:
        return None, None, "geometry mismatch: slice orientations are incompatible"
    if not saw_geometry:
        return None, None, "geometry mismatch: target patient geometry unavailable"
    return None, None, "geometry mismatch: no compatible target plane"

def _series_frame_uid(planes: Sequence[Nav2PlaneGeometry]) -> str:
    values = {
        str(plane.frame_of_reference_uid or "").strip()
        for plane in planes
        if str(plane.frame_of_reference_uid or "").strip()
    }
    if len(values) != 1:
        return ""
    return next(iter(values))


def _projected_series_coordinates(
    planes: Sequence[Nav2PlaneGeometry],
    reference_normal: Sequence[float],
) -> List[Tuple[float, int]]:
    normal = normalize_vector(reference_normal)
    rows = [
        (float(dot(normal, plane.patient_point)), int(plane.slice_index))
        for plane in planes
    ]
    rows.sort(key=lambda row: (row[0], row[1]))
    return rows


def _median_positive_spacing(rows: Sequence[Tuple[float, int]]) -> Optional[float]:
    differences = []
    for index in range(1, len(rows)):
        value = abs(float(rows[index][0]) - float(rows[index - 1][0]))
        if value > 1.0e-6:
            differences.append(value)
    if not differences:
        return None
    return float(median(differences))


def nearest_patient_plane_verified_cross_frame(
    source: Nav2PlaneGeometry,
    source_planes: Sequence[Nav2PlaneGeometry],
    target_planes: Sequence[Nav2PlaneGeometry],
    minimum_absolute_dot: float = 0.995,
    minimum_overlap_fraction: float = 0.90,
    maximum_spacing_difference_mm: float = 0.50,
    maximum_spacing_difference_fraction: float = 0.15,
) -> Tuple[Optional[int], Optional[float], str]:
    """Safely map CT/PT planes whose FrameOfReferenceUID values differ.

    This is deliberately stricter than ordinary same-frame mapping.  A UID
    mismatch is accepted only when both complete series independently prove
    that they describe the same parallel stack: consistent non-empty UIDs
    within each series, compatible normals, similar slice spacing, and at
    least 90% overlap of the smaller patient-coordinate coverage.  Mapping is
    still nearest physical plane only; no slice-index ratio fallback exists.
    """
    source_list = list(source_planes or [])
    target_list = list(target_planes or [])
    if len(source_list) < 2 or len(target_list) < 2:
        return None, None, "geometry mismatch: insufficient planes for cross-frame verification"

    source_uid = _series_frame_uid(source_list)
    target_uid = _series_frame_uid(target_list)
    if not source_uid or not target_uid:
        return None, None, "geometry mismatch: inconsistent or missing FrameOfReferenceUID within series"
    if source_uid == target_uid:
        return nearest_patient_plane(
            source,
            target_list,
            minimum_absolute_dot=minimum_absolute_dot,
        )

    reference_normal = normalize_vector(source.normal)
    for plane in source_list:
        if not normals_compatible(
            reference_normal,
            plane.normal,
            minimum_absolute_dot=minimum_absolute_dot,
        ):
            return None, None, "geometry mismatch: source slice orientations are inconsistent"
    for plane in target_list:
        if not normals_compatible(
            reference_normal,
            plane.normal,
            minimum_absolute_dot=minimum_absolute_dot,
        ):
            return None, None, "geometry mismatch: CT/PET slice orientations are incompatible"

    source_rows = _projected_series_coordinates(source_list, reference_normal)
    target_rows = _projected_series_coordinates(target_list, reference_normal)
    source_spacing = _median_positive_spacing(source_rows)
    target_spacing = _median_positive_spacing(target_rows)
    if source_spacing is None or target_spacing is None:
        return None, None, "geometry mismatch: slice spacing unavailable for cross-frame verification"

    spacing_difference = abs(float(source_spacing) - float(target_spacing))
    allowed_spacing_difference = max(
        float(maximum_spacing_difference_mm),
        float(maximum_spacing_difference_fraction) * max(float(source_spacing), float(target_spacing)),
    )
    if spacing_difference > allowed_spacing_difference:
        return None, None, "geometry mismatch: CT/PET slice spacing differs too much"

    source_min, source_max = float(source_rows[0][0]), float(source_rows[-1][0])
    target_min, target_max = float(target_rows[0][0]), float(target_rows[-1][0])
    source_span = source_max - source_min
    target_span = target_max - target_min
    smaller_span = min(source_span, target_span)
    if smaller_span <= 1.0e-6:
        return None, None, "geometry mismatch: patient-coordinate coverage is degenerate"

    overlap = max(0.0, min(source_max, target_max) - max(source_min, target_min))
    overlap_fraction = overlap / smaller_span
    if overlap_fraction < float(minimum_overlap_fraction):
        return None, None, "geometry mismatch: CT/PET patient-coordinate coverage does not overlap enough"

    source_coordinate = float(dot(reference_normal, source.patient_point))
    nearest_distance, nearest_slice = min(
        (abs(source_coordinate - coordinate), int(slice_index))
        for coordinate, slice_index in target_rows
    )
    maximum_nearest_distance = max(2.0, 1.25 * float(target_spacing))
    if float(nearest_distance) > maximum_nearest_distance:
        return None, None, "geometry mismatch: nearest CT/PET plane is too far away"

    return (
        int(nearest_slice),
        float(nearest_distance),
        "ok: verified cross-frame CT/PET geometry",
    )
