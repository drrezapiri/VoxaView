# Copyright (c) 2026 Reza Piri.
"""Validated local DICOM datasets and scalar reference grids."""

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pydicom
from pydicom.errors import InvalidDicomError
from pydicom.pixels import get_decoder
from pydicom.uid import (
    ExplicitVRBigEndian,
    ExplicitVRLittleEndian,
    ImplicitVRLittleEndian,
    RLELossless,
    JPEG2000Lossless,
    DeflatedExplicitVRLittleEndian,
    SegmentationStorage,
)


class IntakeError(ValueError):
    """Fixed, display-safe reason for refusing an input."""


def finite_vector(value, length):
    vector = np.asarray(value, dtype=np.float64)
    if vector.shape != (length,) or not np.isfinite(vector).all():
        raise IntakeError("Missing or invalid DICOM patient geometry.")
    return vector


@dataclass
class Study:
    label: str
    series: dict = field(default_factory=dict)
    info: dict = field(default_factory=dict)
    signatures: dict = field(default_factory=dict)

    volumes: dict = field(default_factory=dict)
    source_types: dict = field(default_factory=dict)
    planes: dict = field(default_factory=dict)

    def count(self, uid):
        if uid in self.volumes:
            return len(self.volumes[uid]["slices"])
        return len(self.planes[uid])

    def headers(self, uid):
        if uid in self.volumes:
            return self.volumes[uid]["slices"]
        return [header for path, number, header in self.planes[uid]]

    def read_frame(self, engine, index, plane):
        uid = list(self.series)[index]
        if uid in self.volumes:
            frame = engine.frame(
                index, plane, self.series, self.info, self.source_types, self.volumes
            )
            header = self.volumes[uid]["slices"][plane]
            frame.dataset = header
            frame.window_center = getattr(header, "WindowCenter", None)
            frame.window_width = getattr(header, "WindowWidth", None)
            frame.photometric = header.PhotometricInterpretation
            return frame
        filename, frame_number, header = self.planes[uid][plane]
        path = Path(filename)
        expected = self.signatures[filename]
        if file_signature(path) != expected:
            raise IntakeError("The study files have changed. Reopen the study.")
        if frame_number is None:
            frame = engine.frame(index, plane, self.series, self.info, {}, {})
        else:
            pixels = engine._read_dataset(filename).pixel_array
            raw = pixels if pixels.ndim == 2 else pixels[frame_number]
            frame = engine.frame_from_pixels(uid, header, raw, self.info)
        if file_signature(path) != expected:
            raise IntakeError(
                "The study files changed during reading. Reopen the study."
            )
        return frame


def file_signature(path):
    stat = path.stat()
    return stat.st_size, stat.st_mtime_ns, stat.st_dev, stat.st_ino


def patient_position(dataset, row, column):
    """Physical pixel center in DICOM patient coordinates, in millimetres."""
    origin = np.asarray(dataset.ImagePositionPatient, dtype=np.float64)
    directions = np.asarray(dataset.ImageOrientationPatient, dtype=np.float64)
    dy, dx = map(float, dataset.PixelSpacing)
    return origin + directions[:3] * (column * dx) + directions[3:] * (row * dy)


GROUP_ATTRIBUTES = {
    "PlanePositionSequence": ("ImagePositionPatient",),
    "PlaneOrientationSequence": ("ImageOrientationPatient",),
    "PixelMeasuresSequence": ("PixelSpacing", "SliceThickness", "SpacingBetweenSlices"),
    "PixelValueTransformationSequence": (
        "RescaleSlope",
        "RescaleIntercept",
        "RescaleType",
    ),
    "FrameVOILUTSequence": ("WindowCenter", "WindowWidth"),
}


class FrameHeader:
    """Expose the effective geometry and linear calibration for one DICOM frame."""

    def __init__(self, header, groups):
        self.header = header
        for group in groups:
            if hasattr(group, "RealWorldValueMappingSequence"):
                raise IntakeError(
                    "Real-world value mappings require a separate calibration route."
                )
            for seq, names in GROUP_ATTRIBUTES.items():
                items = getattr(group, seq, None)
                if items is None:
                    continue
                if len(items) != 1:
                    raise IntakeError("Invalid DICOM functional group.")
                item = items[0]
                if hasattr(item, "ModalityLUTSequence") or hasattr(
                    item, "VOILUTSequence"
                ):
                    raise IntakeError(
                        "This DICOM lookup table requires a separate display route."
                    )
                if seq == "PixelValueTransformationSequence" and not all(
                    hasattr(item, key) for key in ("RescaleSlope", "RescaleIntercept")
                ):
                    raise IntakeError("Incomplete frame-specific calibration.")
                for name in names:
                    if hasattr(item, name):
                        setattr(self, name, getattr(item, name))

    def __getattr__(self, name):
        return getattr(self.header, name)


def validate_geometry(ds):
    orientation = finite_vector(ds.ImageOrientationPatient, 6)
    point = finite_vector(ds.ImagePositionPatient, 3)
    spacing = finite_vector(ds.PixelSpacing, 2)
    if min(spacing) <= 0 or not np.allclose(
        orientation.reshape(2, 3) @ orientation.reshape(2, 3).T,
        np.eye(2),
        atol=1e-4,
        rtol=0,
    ):
        raise IntakeError("Invalid pixel spacing or direction cosines.")
    scale = finite_vector(
        [getattr(ds, "RescaleSlope", 1), getattr(ds, "RescaleIntercept", 0)], 2
    )
    if scale[0] == 0:
        raise IntakeError("Invalid DICOM rescale slope.")
    return orientation, spacing, point


def discover(paths):
    """Build the candidate registry before replacing any active study."""
    studies, geometry, positions, seen_instances = {}, {}, {}, set()
    seen_paths = set()
    for selected in map(Path, paths):
        folder = selected.is_dir()
        candidates = sorted(selected.rglob("*")) if folder else [selected]
        for path in candidates:
            path = path.resolve()
            if path.is_dir() or path in seen_paths:
                continue
            seen_paths.add(path)
            try:
                signature = file_signature(path)
                ds = pydicom.dcmread(path)
            except InvalidDicomError:
                if folder and path.suffix.lower() not in (".dcm", ".dicom"):
                    continue
                raise IntakeError(
                    "One of the selected files is not a readable DICOM instance."
                ) from None
            try:
                if folder and not any(
                    tag in ds for tag in ("Rows", "Columns", "PixelData")
                ):
                    continue
                syntax = ds.file_meta.TransferSyntaxUID
                if syntax == JPEG2000Lossless and not get_decoder(syntax).is_available:
                    raise IntakeError(
                        "JPEG 2000 Lossless requires an installed pydicom decoder."
                    )
                if syntax not in (
                    ImplicitVRLittleEndian,
                    ExplicitVRLittleEndian,
                    ExplicitVRBigEndian,
                    DeflatedExplicitVRLittleEndian,
                    RLELossless,
                    JPEG2000Lossless,
                ):
                    raise IntakeError(
                        "Unsupported transfer syntax. Choose uncompressed, deflated, RLE Lossless or JPEG 2000 Lossless DICOM."
                    )
                if (
                    ds.SOPClassUID == SegmentationStorage
                    or getattr(ds, "Modality", "") == "SEG"
                    or ds.SamplesPerPixel != 1
                    or ds.PhotometricInterpretation
                    not in ("MONOCHROME1", "MONOCHROME2")
                ):
                    raise IntakeError("Choose scalar grayscale DICOM reference images.")
                if any(
                    hasattr(ds, name)
                    for name in (
                        "ModalityLUTSequence",
                        "RealWorldValueMappingSequence",
                        "DoseGridScaling",
                    )
                ):
                    raise IntakeError(
                        "This DICOM calibration requires a separate mapping."
                    )
                for name in (
                    "StudyInstanceUID",
                    "SeriesInstanceUID",
                    "SOPInstanceUID",
                    "FrameOfReferenceUID",
                ):
                    if not str(getattr(ds, name, "")).strip():
                        raise IntakeError("A required DICOM identifier is missing.")
                count = int(getattr(ds, "NumberOfFrames", 1))
                shared = getattr(ds, "SharedFunctionalGroupsSequence", [])
                per_frame = getattr(ds, "PerFrameFunctionalGroupsSequence", None)
                if (
                    count < 1
                    or len(shared) > 1
                    or (per_frame is not None and len(per_frame) != count)
                ):
                    raise IntakeError(
                        "Inconsistent DICOM frame count or functional groups."
                    )
                enhanced = count > 1 or bool(shared) or per_frame is not None
                shape = (ds.Rows, ds.Columns)
                if count > 1:
                    shape = (count, *shape)
                if ds.pixel_array.shape != shape:
                    raise IntakeError(
                        "The DICOM frame dimensions disagree with the pixel data."
                    )
                # Retain geometry headers without pixel data or decoded arrays.
                header = pydicom.dcmread(path, stop_before_pixels=True)
                if signature != file_signature(path):
                    raise IntakeError(
                        "The source changed during intake. Reopen the study."
                    )
                key = (
                    str(getattr(ds, "PatientID", "")),
                    str(getattr(ds, "IssuerOfPatientID", "")),
                    str(ds.StudyInstanceUID),
                )
                uid = str(ds.SeriesInstanceUID)
                series_key = (*key, uid)
                if str(ds.SOPInstanceUID) in seen_instances:
                    raise IntakeError(
                        "Duplicate SOP instance identifier in the selection."
                    )
                seen_instances.add(str(ds.SOPInstanceUID))
                label = str(
                    getattr(ds, "StudyDescription", "")
                    or getattr(ds, "StudyDate", "")
                    or "Study"
                )
                study = studies.setdefault(key, Study(label))
                study.signatures[str(path)] = signature
                study.series.setdefault(uid, []).append(str(path))
                study.info.setdefault(
                    uid,
                    {
                        "description": str(
                            getattr(ds, "SeriesDescription", "Unnamed Series")
                        ),
                        "number": str(getattr(ds, "SeriesNumber", "?")),
                        "modality": str(getattr(ds, "Modality", "")),
                    },
                )
                for i in range(count):
                    groups = list(getattr(header, "SharedFunctionalGroupsSequence", []))
                    if per_frame is not None:
                        groups.append(header.PerFrameFunctionalGroupsSequence[i])
                    effective = FrameHeader(header, groups) if enhanced else header
                    orientation, spacing, point = validate_geometry(effective)
                    identity = (
                        str(ds.FrameOfReferenceUID),
                        ds.Rows,
                        ds.Columns,
                        str(ds.PhotometricInterpretation),
                        str(getattr(ds, "Modality", "")),
                        enhanced,
                    )
                    reference = geometry.setdefault(
                        series_key, (identity, orientation, spacing)
                    )
                    if (
                        identity != reference[0]
                        or not np.allclose(orientation, reference[1], rtol=0, atol=1e-4)
                        or not np.allclose(spacing, reference[2], rtol=0, atol=1e-5)
                    ):
                        raise IntakeError(
                            "Inconsistent DICOM geometry or pixel type within a series."
                        )
                    normal = np.cross(reference[1][:3], reference[1][3:])
                    positions.setdefault(series_key, []).append(float(point @ normal))
                    study.planes.setdefault(uid, []).append(
                        (str(path), i if enhanced else None, effective)
                    )
            except IntakeError:
                raise
            except (
                ValueError,
                KeyError,
                AttributeError,
                TypeError,
                RuntimeError,
                NotImplementedError,
            ):
                raise IntakeError(
                    "Incomplete DICOM metadata or unreadable pixel data."
                ) from None
    if not studies:
        raise IntakeError("No DICOM image series were found.")
    for key, study in studies.items():
        for uid, planes in study.planes.items():
            coords = positions[(*key, uid)]
            if np.any(np.diff(sorted(coords)) < 1e-5):
                raise IntakeError(
                    "Overlapping planes in one series require a separate volume selection."
                )
            # Preserve the stored order of a single enhanced object as in the native engine.
            if len(study.series[uid]) > 1:
                planes[:] = [planes[i] for i in np.argsort(coords)]
    return studies
