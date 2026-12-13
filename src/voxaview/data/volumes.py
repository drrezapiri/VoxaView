# Copyright (c) 2026 Reza Piri.
"""Scalar volume adapters used by the native frame engine."""

import os
import shlex
import uuid

import numpy as np


class NrrdSliceProxy:
    """
    Lightweight DICOM-like slice facade for a scalar 3D NRRD volume.

    It exposes only the attributes the existing viewer expects. The pixel
    array remains backed by the original float32 NRRD volume, so constructing
    the slice list does not duplicate the 3D data.
    """

    def __init__(
        self,
        volume,
        slice_index,
        *,
        series_uid,
        study_uid,
        frame_uid,
        sop_uid,
        description,
        source_path,
        spacing_xyz,
        origin_lps,
        direction_matrix,
        value_unit="Value",
        source_format="NRRD",
        modality="NRRD",
        patient_name="—",
        patient_id="—",
        study_description=None,
        series_number=None,
        window_center=None,
        window_width=None,
    ):
        self._volume = volume
        self._slice_index = int(slice_index)
        self._source_format = str(source_format).upper()
        self._source_path = str(source_path)

        spacing_x, spacing_y, spacing_z = (
            float(spacing_xyz[0]),
            float(spacing_xyz[1]),
            float(spacing_xyz[2]),
        )

        direction_matrix = np.asarray(direction_matrix, dtype=np.float64).reshape(3, 3)

        origin_lps = np.asarray(origin_lps, dtype=np.float64).reshape(3)

        column_direction = direction_matrix[:, 0]
        row_direction = direction_matrix[:, 1]
        slice_direction = direction_matrix[:, 2]

        slice_origin = origin_lps + slice_direction * spacing_z * float(
            self._slice_index
        )

        self.Rows = int(volume.shape[1])
        self.Columns = int(volume.shape[2])

        self.SeriesInstanceUID = str(series_uid)
        self.StudyInstanceUID = str(study_uid)
        self.FrameOfReferenceUID = str(frame_uid)
        self.SOPInstanceUID = str(sop_uid)

        self.SeriesDescription = str(description)
        self.StudyDescription = str(
            study_description
            if study_description is not None
            else ("NRRD Volume" if self._source_format == "NRRD" else "NIfTI Volume")
        )
        self.SeriesNumber = str(
            series_number if series_number is not None else self._source_format
        )
        self.InstanceNumber = int(self._slice_index + 1)
        self.Modality = str(modality)

        self.PatientName = str(patient_name)
        self.PatientID = str(patient_id)

        self.RescaleSlope = 1.0
        self.RescaleIntercept = 0.0
        self.RescaleType = str(value_unit)
        self.Units = str(value_unit)

        self.PixelSpacing = [spacing_y, spacing_x]
        self.SpacingBetweenSlices = spacing_z
        self.SliceThickness = spacing_z

        self.ImageOrientationPatient = [
            float(value) for value in np.concatenate((column_direction, row_direction))
        ]
        self.ImagePositionPatient = [float(value) for value in slice_origin]
        self.SliceLocation = float(np.dot(slice_origin, slice_direction))

        self.PhotometricInterpretation = "MONOCHROME2"

        if window_center is not None:
            self.WindowCenter = float(window_center)

        if window_width is not None:
            self.WindowWidth = float(window_width)

        self._volume_geometry = {
            "origin_lps": origin_lps.copy(),
            "column_direction": column_direction.copy(),
            "row_direction": row_direction.copy(),
            "slice_direction": slice_direction.copy(),
            "direction_matrix": direction_matrix.copy(),
            "row_spacing": spacing_y,
            "column_spacing": spacing_x,
            "slice_spacing": spacing_z,
            "frame_of_reference_uid": str(frame_uid),
        }

        # Backward-compatible alias used by the existing NRRD path.
        self._nrrd_geometry = self._volume_geometry

    @property
    def pixel_array(self):
        return self._volume[self._slice_index]


def deterministic_nrrd_uid(namespace_text, source_path):
    """
    Build a deterministic valid UID in the UUID-derived 2.25 namespace.

    The same NRRD reopened from the same path receives the same synthetic
    identifiers, which is useful for editable-project matching.
    """
    resolved = os.path.abspath(str(source_path))

    generated = uuid.uuid5(
        uuid.NAMESPACE_URL,
        ("dicom-viewer-nrrd:" + str(namespace_text) + ":" + resolved),
    )

    return "2.25." + str(generated.int)


def get_nrrd_value_unit(sitk_image):
    """
    Conservatively inspect common metadata keys for an intensity unit.

    Spatial 'space units' are intentionally ignored because they describe
    coordinates, not voxel intensity.
    """
    candidate_keys = (
        "intensity unit",
        "intensity units",
        "value unit",
        "value units",
        "unit",
        "units",
    )

    metadata_lookup = {}

    try:
        for key in sitk_image.GetMetaDataKeys():
            metadata_lookup[str(key).strip().lower()] = str(
                sitk_image.GetMetaData(key)
            ).strip()
    except Exception:
        metadata_lookup = {}

    for key in candidate_keys:
        value = metadata_lookup.get(key)

        if value:
            # Avoid accidentally labelling intensities with NRRD spatial
            # axis units such as a vector/list of millimetres.
            lower_value = value.lower()

            if (
                "[" in value
                or "]" in value
                or lower_value
                in ("mm", "millimeter", "millimeters", "millimetre", "millimetres")
            ):
                continue

            return value

    return "Value"


def nrrd_physical_grid(path):
    """Check declared space before treating an ITK default grid as patient LPS."""
    fields = {}
    with path.open("rb") as stream:
        for line in stream:
            if not line.strip():
                break
            key, sep, value = line.partition(b":")
            if sep and key.lower() in (
                b"space",
                b"space directions",
                b"space origin",
                b"space units",
            ):
                fields[key.lower()] = value.decode("ascii").strip().lower()
    if b"space units" in fields:
        units = shlex.split(fields[b"space units"])
        if len(units) != 3 or any(
            u not in ("mm", "millimeter", "millimeters", "millimetre", "millimetres")
            for u in units
        ):
            raise ValueError("The NRRD reader expects millimetre spatial units.")
    return (
        fields.get(b"space")
        in {
            "lps",
            "ras",
            "las",
            "left-posterior-superior",
            "right-anterior-superior",
            "left-anterior-superior",
        }
        and b"space directions" in fields
        and b"space origin" in fields
    )


def load_volume(path):
    """Map one scalar reference into the viewer's [slice, row, column] grid."""
    from .nifti import is_nifti_path
    from .local_io import IntakeError, Study

    filepath = str(path.resolve())
    ras_to_lps = np.diag([-1.0, -1.0, 1.0, 1.0])
    nifti = is_nifti_path(filepath)
    if nifti:
        import nibabel as nib

        image = nib.load(filepath)
        if (
            len(image.shape) != 3
            or np.dtype(image.get_data_dtype()).kind not in "biuf"
            or image.header.get_xyzt_units()[0] not in ("mm", "unknown")
        ):
            raise IntakeError("Choose a real scalar 3D NIfTI with millimetre geometry.")
        physical_grid = bool(image.header["sform_code"] or image.header["qform_code"])
        affine_ras = np.asarray(image.affine, dtype=np.float64)
        affine_lps = ras_to_lps @ affine_ras
        axes = affine_lps[:3, :3]
        spacing = np.linalg.norm(axes, axis=0)
        if np.any(spacing <= 0):
            raise IntakeError("Invalid NIfTI voxel spacing.")
        direction = axes / spacing
        origin = affine_lps[:3, 3]
        volume = np.ascontiguousarray(
            np.asarray(image.dataobj, dtype=np.float32).transpose(2, 1, 0)
        )
        source, modality, unit, prefix = "NIFTI", "CT", "HU", "nifti-"
    else:
        import SimpleITK as sitk

        physical_grid = nrrd_physical_grid(path)
        image = sitk.ReadImage(filepath)
        if image.GetDimension() != 3 or image.GetNumberOfComponentsPerPixel() != 1:
            raise IntakeError("Choose a scalar 3D NRRD volume.")
        array = sitk.GetArrayFromImage(image)
        if array.dtype.kind not in "biuf":
            raise IntakeError("Choose a real-valued NRRD volume.")
        volume = np.ascontiguousarray(array, dtype=np.float32)
        spacing = np.asarray(image.GetSpacing())
        origin = np.asarray(image.GetOrigin())
        direction = np.asarray(image.GetDirection()).reshape(3, 3)
        affine_lps = np.eye(4)
        affine_lps[:3, :3] = direction * spacing
        affine_lps[:3, 3] = origin
        affine_ras = ras_to_lps @ affine_lps
        source, modality, unit, prefix = "NRRD", "NRRD", get_nrrd_value_unit(image), ""

    if (
        not all(volume.shape)
        or not np.isfinite(affine_ras).all()
        or np.any(spacing <= 0)
        or not np.allclose(direction.T @ direction, np.eye(3), rtol=1e-4, atol=1e-3)
    ):
        raise IntakeError(
            "The volume requires a finite, non-empty orthogonal grid without shear."
        )
    uid = deterministic_nrrd_uid(prefix + "series", filepath)
    study_uid = deterministic_nrrd_uid(prefix + "study", filepath)
    frame_uid = deterministic_nrrd_uid(prefix + "frame", filepath)
    slices = [
        NrrdSliceProxy(
            volume,
            index,
            series_uid=uid,
            study_uid=study_uid,
            frame_uid=frame_uid,
            sop_uid=deterministic_nrrd_uid(f"{prefix}slice-{index}", filepath),
            source_path=filepath,
            description=path.name,
            spacing_xyz=spacing,
            origin_lps=origin,
            direction_matrix=direction,
            modality=modality,
            value_unit=unit,
            source_format=source,
            series_number="NIfTI" if nifti else "NRRD",
            window_center=40.0 if nifti else None,
            window_width=400.0 if nifti else None,
        )
        for index in range(volume.shape[0])
    ]
    info = {
        "description": path.name,
        "number": slices[0].SeriesNumber,
        "modality": modality,
    }
    cache = dict(
        path=filepath,
        slices=slices,
        volume=volume,
        value_unit=unit,
        spacing=spacing,
        origin_lps=origin,
        direction_matrix=direction,
        affine_ras=affine_ras,
        physical_grid=physical_grid,
    )
    if nifti:
        cache["nifti_affine_ras"] = affine_ras
    return ("", "", study_uid), Study(
        path.name,
        series={uid: [filepath]},
        info={uid: info},
        volumes={uid: cache},
        source_types={uid: source},
    )
