"""Classic DICOM intake for the native workstation."""
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pydicom
from pydicom.errors import InvalidDicomError
from pydicom.uid import ExplicitVRBigEndian, ExplicitVRLittleEndian, ImplicitVRLittleEndian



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

    def read_frame(self, engine, index, plane):
        uid = list(self.series)[index]
        ordered = engine._ordered_dicom_entries(uid, self.series)
        path = Path(ordered[plane])
        expected = self.signatures[str(path)]
        if file_signature(path) != expected:
            raise IntakeError("The study files have changed. Reopen the study.")
        frame = engine.frame(index, plane, self.series, self.info, {}, {})
        if file_signature(path) != expected:
            raise IntakeError("The study files changed during reading. Reopen the study.")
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


def validate_instance(ds):
    if (ds.file_meta.TransferSyntaxUID not in
            (ImplicitVRLittleEndian, ExplicitVRLittleEndian, ExplicitVRBigEndian)
            or int(getattr(ds, "NumberOfFrames", 1)) != 1
            or hasattr(ds, "SharedFunctionalGroupsSequence")
            or hasattr(ds, "PerFrameFunctionalGroupsSequence")
            or ds.PhotometricInterpretation not in ("MONOCHROME1", "MONOCHROME2")
            or ds.SamplesPerPixel != 1):
        raise IntakeError("Choose uncompressed, single-frame grayscale DICOM images.")
    if any(hasattr(ds, name) for name in ("ModalityLUTSequence", "RealWorldValueMappingSequence", "DoseGridScaling")):
        raise IntakeError("This DICOM calibration requires a mapping outside the native reader.")
    for tag in ("StudyInstanceUID", "SeriesInstanceUID", "SOPInstanceUID", "FrameOfReferenceUID"):
        if not str(getattr(ds, tag, "")).strip():
            raise IntakeError("A required DICOM study, series, instance or frame identifier is missing.")
    orientation = finite_vector(ds.ImageOrientationPatient, 6)
    point = finite_vector(ds.ImagePositionPatient, 3)
    spacing = finite_vector(ds.PixelSpacing, 2)
    if (min(spacing) <= 0 or not np.allclose(
            orientation.reshape(2, 3) @ orientation.reshape(2, 3).T,
            np.eye(2), atol=1e-4, rtol=0)):
        raise IntakeError("Invalid pixel spacing or direction cosines.")
    normal = np.cross(orientation[:3], orientation[3:])
    if np.argmax(np.abs(normal)) != 2:
        raise IntakeError("The CP-01 viewport requires an axial or oblique-axial acquisition.")
    scale = finite_vector([getattr(ds, "RescaleSlope", 1), getattr(ds, "RescaleIntercept", 0)], 2)
    if scale[0] == 0:
        raise IntakeError("Invalid DICOM rescale slope.")
    if "PixelData" not in ds or ds.pixel_array.shape != (ds.Rows, ds.Columns):
        raise IntakeError("The DICOM pixel frame could not be decoded.")
    return orientation, spacing, point


def discover(paths):
    """Build the candidate registry before replacing any active study."""
    studies, signatures, positions, seen_instances = {}, {}, {}, set()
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
                raise IntakeError("One of the selected files is not a readable DICOM instance.") from None
            try:
                if folder and not any(tag in ds for tag in ("Rows","Columns","PixelData")):
                    continue
                orientation, spacing, point = validate_instance(ds)
                patient = (str(getattr(ds, "PatientID", "")), str(getattr(ds, "IssuerOfPatientID", "")))
                key = (*patient, str(ds.StudyInstanceUID))
                uid = str(ds.SeriesInstanceUID)
                series_key = (*key, uid)
                if str(ds.SOPInstanceUID) in seen_instances:
                    raise IntakeError("Duplicate SOP instance identifier in the selection.")
                seen_instances.add(str(ds.SOPInstanceUID))
                identity = (str(ds.FrameOfReferenceUID), int(ds.Rows), int(ds.Columns),
                            str(ds.PhotometricInterpretation), str(getattr(ds, "Modality", "")))
                reference = signatures.setdefault(series_key, (identity, orientation, spacing))
                if (identity != reference[0]
                    or not np.allclose(orientation, reference[1], rtol=0, atol=1e-4)
                    or not np.allclose(spacing, reference[2], rtol=0, atol=1e-5)):
                    raise IntakeError("Inconsistent DICOM geometry or pixel type within a series.")
                normal = np.cross(reference[1][:3], reference[1][3:])
                positions.setdefault(series_key, []).append(float(point @ normal))
                label = str(getattr(ds, "StudyDescription", "") or getattr(ds, "StudyDate", "") or "Study")
                study = studies.setdefault(key, Study(label))
                study.signatures[str(path)] = signature
                study.series.setdefault(uid, []).append(str(path))
                study.info.setdefault(uid, {
                    "description": str(getattr(ds, "SeriesDescription", "Unnamed Series")),
                    "number": str(getattr(ds, "SeriesNumber", "?")),
                    "modality": str(getattr(ds, "Modality", "")),
                })
            except IntakeError:
                raise
            except (ValueError, KeyError, AttributeError, TypeError, RuntimeError, NotImplementedError):
                raise IntakeError("Incomplete DICOM metadata or unreadable pixel data.") from None
    if not studies:
        raise IntakeError("No DICOM image series were found.")
    for coordinates in positions.values():
        if np.any(np.diff(sorted(coordinates)) < 1e-5):
            raise IntakeError("Overlapping planes in one series require a separate volume selection.")
    return studies
