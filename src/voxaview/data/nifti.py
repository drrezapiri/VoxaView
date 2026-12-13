# Copyright (c) 2026 Reza Piri.
"""Shared file-discovery and NIfTI inspection helpers for VoxaView.

This module deliberately contains no application-state mutations.  It performs
lightweight path classification, NIfTI role inference, and strict geometry
comparison so the main viewer can build a safe Open plan before changing the
current workspace.
"""

from __future__ import annotations

import os
from typing import Any, Dict

import numpy as np


NIFTI_SUFFIXES = (".nii", ".nii.gz")
NRRD_SUFFIXES = (".nrrd", ".nhdr")


def is_nifti_path(path: str) -> bool:
    name = str(path or "").strip().lower()
    return any(name.endswith(suffix) for suffix in NIFTI_SUFFIXES)


def is_nrrd_path(path: str) -> bool:
    name = str(path or "").strip().lower()
    return any(name.endswith(suffix) for suffix in NRRD_SUFFIXES)


def nifti_geometry_matches(left: Dict[str, Any], right: Dict[str, Any]) -> bool:
    """Return True only for the same 3D matrix and effectively identical affine."""
    try:
        left_shape = tuple(int(value) for value in left.get("shape", ()))
        right_shape = tuple(int(value) for value in right.get("shape", ()))
        if not left.get("physical_grid", True) or not right.get("physical_grid", True):
            return False
        if left_shape != right_shape or len(left_shape) != 3:
            return False

        left_affine = np.asarray(left.get("affine"), dtype=np.float64)
        right_affine = np.asarray(right.get("affine"), dtype=np.float64)
        if left_affine.shape != (4, 4) or right_affine.shape != (4, 4):
            return False
        if not np.all(np.isfinite(left_affine)) or not np.all(
            np.isfinite(right_affine)
        ):
            return False
        return bool(
            np.allclose(
                left_affine,
                right_affine,
                rtol=1.0e-4,
                atol=1.0e-3,
            )
        )
    except Exception:
        return False


def _sample_nifti_proxy(dataobj, shape, target_voxels: int = 200_000):
    """Sample a 3D proxy without intentionally materializing the full volume."""
    voxel_count = max(1, int(np.prod(shape, dtype=np.int64)))
    if voxel_count <= target_voxels:
        return np.asarray(dataobj)

    scale = float(voxel_count / max(1, target_voxels)) ** (1.0 / 3.0)
    stride = max(1, int(np.floor(scale)))
    sample = np.asarray(dataobj[::stride, ::stride, ::stride])

    if sample.size > target_voxels * 2:
        flat = np.asarray(sample).reshape(-1)
        step = max(1, int(np.ceil(flat.size / float(target_voxels * 2))))
        sample = flat[::step]
    return sample


def inspect_nifti_file(path: str) -> Dict[str, Any]:
    """Inspect one NIfTI and infer whether it is an image, segmentation, or ambiguous.

    The inference is intentionally conservative.  Geometry is always returned
    when readable, and ambiguous label-like volumes are sent back to the UI for
    explicit user review instead of being silently interpreted.
    """
    import nibabel as nib

    filepath = os.path.abspath(str(path))
    image = nib.load(filepath)
    shape = tuple(int(value) for value in image.shape)
    if len(shape) != 3 or any(value <= 0 for value in shape):
        raise ValueError("Only non-empty scalar 3D NIfTI files are supported.")

    affine = np.asarray(image.affine, dtype=np.float64)
    if affine.shape != (4, 4) or not np.all(np.isfinite(affine)):
        raise ValueError("The NIfTI file does not contain a valid spatial affine.")

    if np.dtype(image.get_data_dtype()).kind not in "biuf":
        raise ValueError("Choose a real-valued scalar NIfTI image.")
    if image.header.get_xyzt_units()[0] not in ("unknown", "mm"):
        raise ValueError("This reader expects NIfTI spatial units in millimetres.")

    sample = np.asarray(_sample_nifti_proxy(image.dataobj, shape))
    sample = sample.reshape(-1)
    finite = sample[np.isfinite(sample)]
    if finite.size == 0:
        raise ValueError("The NIfTI volume contains no finite voxel values.")

    # Limit unique-value work to the bounded sample created above.
    unique = np.unique(finite)
    unique_count = int(unique.size)
    rounded = np.rint(unique)
    integer_like = bool(np.allclose(unique, rounded, rtol=0.0, atol=1.0e-5))
    nonzero = unique[np.abs(unique) > 1.0e-12]
    nonzero_count = int(nonzero.size)

    filename = os.path.basename(filepath)
    lower_name = filename.lower()
    segmentation_hint = any(
        token in lower_name
        for token in (
            "_seg",
            "-seg",
            "segmentation",
            "_mask",
            "-mask",
            "mask_",
            "_label",
            "-label",
            "labels",
            "labelmap",
            "annotation",
            "_roi",
        )
    )

    dtype = np.dtype(image.get_data_dtype())
    dtype_is_bool = dtype.kind == "b"
    dtype_is_small_unsigned = dtype.kind == "u" and dtype.itemsize <= 1

    role = "ambiguous"
    confidence = "review"
    reason = "The sampled value pattern could represent either an image or a label map."

    if dtype_is_bool:
        role = "segmentation"
        confidence = "high"
        reason = "Boolean voxel type is characteristic of a segmentation mask."
    elif segmentation_hint and integer_like and unique_count <= 1025:
        role = "segmentation"
        confidence = "high"
        reason = "Filename and discrete integer labels both indicate segmentation data."
    elif dtype_is_small_unsigned and integer_like and unique_count <= 64:
        role = "segmentation"
        confidence = "high"
        reason = "Small unsigned integer data with a small discrete label set indicates a mask/label map."
    elif (
        integer_like
        and nonzero_count > 0
        and unique_count <= 16
        and float(np.min(unique)) >= 0.0
    ):
        role = "segmentation"
        confidence = "medium"
        reason = "The volume contains only a small set of non-negative integer labels."
    elif not integer_like:
        role = "image"
        confidence = "high"
        reason = "Continuous-valued voxels indicate an intensity image rather than a label map."
    elif unique_count >= 64 or float(np.min(unique)) < 0.0:
        role = "image"
        confidence = "high"
        reason = "The sampled voxel distribution has many intensity values / negative values typical of an image."
    elif unique_count == 1 and float(unique[0]) == 0.0:
        role = "ambiguous"
        confidence = "review"
        reason = "The sample contains background only; a sparse segmentation may have been missed by sampling."

    return {
        "path": filepath,
        "filename": filename,
        "shape": shape,
        "affine": affine,
        "physical_grid": bool(image.header["sform_code"] or image.header["qform_code"]),
        "dtype": str(dtype),
        "role": role,
        "confidence": confidence,
        "reason": reason,
        "sample_unique_count": unique_count,
        "sample_nonzero_unique_count": nonzero_count,
        "integer_like": integer_like,
    }
