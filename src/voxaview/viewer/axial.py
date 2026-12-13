# Copyright (c) 2026 Reza Piri.
"""Native axial image engine for PiriView Collage2/Nav2."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from voxaview.core.geometry import Nav2PlaneGeometry


class Nav2AxialError(RuntimeError):
    pass


@dataclass
class Nav2AxialFrame:
    image: np.ndarray
    series_uid: str
    source_type: str
    modality: str
    photometric: str = ""
    window_center: Optional[float] = None
    window_width: Optional[float] = None
    dataset: Any = None


class Nav2AxialEngine:
    """Cell-agnostic axial data engine with no legacy navigation state."""

    def __init__(self) -> None:
        self._ordered_entry_cache: Dict[str, Dict[str, Any]] = {}
        self._dataset_cache: Dict[str, Any] = {}
        self._dataset_cache_order: List[str] = []
        self._dataset_cache_limit = 48
        self._patient_geometry_cache: Dict[str, Dict[str, Any]] = {}

    def clear(self) -> None:
        self._ordered_entry_cache.clear()
        self._dataset_cache.clear()
        self._dataset_cache_order.clear()
        self._patient_geometry_cache.clear()

    @staticmethod
    def _series_uid(series_index: int, series_dict: Mapping[str, Any]) -> str:
        try:
            index = int(series_index)
        except Exception as error:
            raise Nav2AxialError("Invalid Nav2 series index") from error
        uids = list(series_dict.keys())
        if index < 0 or index >= len(uids):
            raise Nav2AxialError("Nav2 series index is outside the loaded study")
        return str(uids[index])

    @staticmethod
    def _source_type(uid: str, source_types: Mapping[str, Any]) -> str:
        return str(source_types.get(uid, "DICOM") or "DICOM").upper()

    @staticmethod
    def _first_number(value: Any) -> Optional[float]:
        if value is None:
            return None
        try:
            if isinstance(value, (str, bytes)):
                return float(value)
            if hasattr(value, "__len__") and not np.isscalar(value):
                if len(value) <= 0:
                    return None
                return float(value[0])
            return float(value)
        except Exception:
            return None

    @staticmethod
    def _slice_sort_key(dataset: Any, fallback_index: int) -> Tuple[int, float, int]:
        try:
            position = np.asarray(dataset.ImagePositionPatient, dtype=np.float64)
            orientation = np.asarray(dataset.ImageOrientationPatient, dtype=np.float64)
            if position.size >= 3 and orientation.size >= 6:
                normal = np.cross(orientation[:3], orientation[3:6])
                norm = float(np.linalg.norm(normal))
                if norm > 1.0e-12:
                    coordinate = float(np.dot(position[:3], normal / norm))
                    if np.isfinite(coordinate):
                        return (0, coordinate, int(fallback_index))
        except Exception:
            pass
        try:
            value = float(dataset.SliceLocation)
            if np.isfinite(value):
                return (1, value, int(fallback_index))
        except Exception:
            pass
        try:
            return (2, float(dataset.InstanceNumber), int(fallback_index))
        except Exception:
            return (3, float(fallback_index), int(fallback_index))

    @staticmethod
    def _entry_signature(entries: Sequence[Any]) -> Tuple[str, ...]:
        signature: List[str] = []
        for entry in entries:
            if isinstance(entry, (str, bytes, Path)):
                signature.append("path:" + str(entry))
            else:
                signature.append("obj:{}:{}".format(
                    id(entry), str(getattr(entry, "SOPInstanceUID", "") or "")
                ))
        return tuple(signature)

    @staticmethod
    def _read_header(entry: Any) -> Any:
        if isinstance(entry, (str, bytes, Path)):
            import pydicom
            return pydicom.dcmread(str(entry), stop_before_pixels=True, force=True)
        return entry

    def _read_dataset(self, entry: Any) -> Any:
        if not isinstance(entry, (str, bytes, Path)):
            return entry
        path = str(entry)
        cached = self._dataset_cache.get(path)
        if cached is not None:
            return cached
        import pydicom
        dataset = pydicom.dcmread(path, force=True)
        self._dataset_cache[path] = dataset
        self._dataset_cache_order.append(path)
        while len(self._dataset_cache_order) > self._dataset_cache_limit:
            old = self._dataset_cache_order.pop(0)
            self._dataset_cache.pop(old, None)
        return dataset

    def _ordered_dicom_entries(self, uid: str, series_dict: Mapping[str, Any]) -> List[Any]:
        raw = list(series_dict.get(uid, []) or [])
        if not raw:
            raise Nav2AxialError("The selected DICOM series contains no files")
        signature = self._entry_signature(raw)
        cached = self._ordered_entry_cache.get(uid)
        if cached is not None and cached.get("signature") == signature:
            return list(cached.get("entries", []))
        sortable = []
        for index, entry in enumerate(raw):
            try:
                header = self._read_header(entry)
                sortable.append((self._slice_sort_key(header, index), entry))
            except Exception:
                sortable.append(((4, float(index), int(index)), entry))
        sortable.sort(key=lambda pair: pair[0])
        ordered = [entry for _key, entry in sortable]
        if not ordered:
            raise Nav2AxialError("The selected DICOM series has no readable entries")
        self._ordered_entry_cache[uid] = {"signature": signature, "entries": list(ordered)}
        return ordered

    def plane_count(
        self,
        series_index: int,
        series_dict: Mapping[str, Any],
        source_types: Mapping[str, Any],
        volume_cache: Mapping[str, Any],
    ) -> int:
        uid = self._series_uid(series_index, series_dict)
        source_type = self._source_type(uid, source_types)
        if source_type in {"NRRD", "NIFTI"}:
            entry = volume_cache.get(uid, {}) or {}
            volume = np.asarray(entry.get("volume"))
            return int(volume.shape[0]) if volume.ndim >= 3 and volume.shape[0] > 0 else 0
        entries = self._ordered_dicom_entries(uid, series_dict)
        if len(entries) == 1:
            try:
                frames = int(getattr(self._read_header(entries[0]), "NumberOfFrames", 1) or 1)
                if frames > 1:
                    return frames
            except Exception:
                pass
        return len(entries)

    @staticmethod
    def _patient_geometry_values(dataset: Any, frame_index: Optional[int] = None):
        position = getattr(dataset, "ImagePositionPatient", None)
        orientation = getattr(dataset, "ImageOrientationPatient", None)

        if frame_index is not None:
            try:
                group = dataset.PerFrameFunctionalGroupsSequence[int(frame_index)]
                try:
                    position = group.PlanePositionSequence[0].ImagePositionPatient
                except Exception:
                    pass
                try:
                    orientation = group.PlaneOrientationSequence[0].ImageOrientationPatient
                except Exception:
                    pass
            except Exception:
                pass
            try:
                shared = dataset.SharedFunctionalGroupsSequence[0]
                if position is None:
                    try:
                        position = shared.PlanePositionSequence[0].ImagePositionPatient
                    except Exception:
                        pass
                if orientation is None:
                    try:
                        orientation = shared.PlaneOrientationSequence[0].ImageOrientationPatient
                    except Exception:
                        pass
            except Exception:
                pass

        try:
            point = np.asarray(position, dtype=np.float64).reshape(-1)
            orient = np.asarray(orientation, dtype=np.float64).reshape(-1)
        except Exception as error:
            raise Nav2AxialError("geometry mismatch: DICOM patient geometry is missing") from error
        if point.size < 3 or orient.size < 6:
            raise Nav2AxialError("geometry mismatch: DICOM patient geometry is incomplete")
        normal = np.cross(orient[:3], orient[3:6])
        norm = float(np.linalg.norm(normal))
        if norm <= 1.0e-12:
            raise Nav2AxialError("geometry mismatch: invalid DICOM slice orientation")
        normal = normal / norm
        frame_uid = str(getattr(dataset, "FrameOfReferenceUID", "") or "").strip()
        if not frame_uid:
            raise Nav2AxialError("geometry mismatch: FrameOfReferenceUID missing")
        return (
            (float(point[0]), float(point[1]), float(point[2])),
            (float(normal[0]), float(normal[1]), float(normal[2])),
            frame_uid,
        )


    def patient_plane_geometry(
        self,
        series_index: int,
        slice_index: int,
        series_dict: Mapping[str, Any],
        source_types: Mapping[str, Any],
        volume_cache: Mapping[str, Any],
    ) -> Nav2PlaneGeometry:
        """Return one plane from the v346a per-series geometry cache."""
        geometries = self.patient_plane_geometries(
            series_index,
            series_dict,
            source_types,
            volume_cache,
        )
        if not geometries:
            raise Nav2AxialError("geometry mismatch: patient geometry unavailable")
        index = max(0, min(int(slice_index), len(geometries) - 1))
        return geometries[index]

    def patient_plane_geometries(
        self,
        series_index: int,
        series_dict: Mapping[str, Any],
        source_types: Mapping[str, Any],
        volume_cache: Mapping[str, Any],
    ) -> List[Nav2PlaneGeometry]:
        """Return cached DICOM patient-plane geometry for one series.

        v346 rebuilt every target plane on every wheel tick. v346a extracts
        the geometry once per series signature and then reuses immutable
        Nav2PlaneGeometry records for all later sync operations.
        """
        uid = self._series_uid(series_index, series_dict)
        source_type = self._source_type(uid, source_types)
        if source_type in {"NRRD", "NIFTI"}:
            raise Nav2AxialError(
                "geometry mismatch: patient-space sync currently requires DICOM-backed geometry"
            )

        count = self.plane_count(series_index, series_dict, source_types, volume_cache)
        if count <= 0:
            raise Nav2AxialError("geometry mismatch: series has no image planes")

        entries = self._ordered_dicom_entries(uid, series_dict)
        signature = (self._entry_signature(entries), int(count), str(source_type))
        cached = self._patient_geometry_cache.get(uid)
        if cached is not None and cached.get("signature") == signature:
            geometries = cached.get("geometries", []) or []
            if geometries:
                return list(geometries)

        geometries: List[Nav2PlaneGeometry] = []
        if len(entries) == 1 and count > 1:
            dataset = self._read_header(entries[0])
            for index in range(int(count)):
                point, normal, frame_uid = self._patient_geometry_values(
                    dataset,
                    frame_index=index,
                )
                geometries.append(
                    Nav2PlaneGeometry(
                        slice_index=int(index),
                        patient_point=point,
                        normal=normal,
                        frame_of_reference_uid=frame_uid,
                        series_uid=uid,
                    )
                )
        else:
            if len(entries) < int(count):
                raise Nav2AxialError("geometry mismatch: DICOM plane list is incomplete")
            for index in range(int(count)):
                dataset = self._read_header(entries[index])
                point, normal, frame_uid = self._patient_geometry_values(dataset)
                geometries.append(
                    Nav2PlaneGeometry(
                        slice_index=int(index),
                        patient_point=point,
                        normal=normal,
                        frame_of_reference_uid=frame_uid,
                        series_uid=uid,
                    )
                )

        if not geometries:
            raise Nav2AxialError("geometry mismatch: target patient geometry unavailable")

        self._patient_geometry_cache[uid] = {
            "signature": signature,
            "geometries": tuple(geometries),
        }
        return list(geometries)

    @staticmethod
    def _ensure_2d(image: np.ndarray) -> np.ndarray:
        image = np.asarray(image)
        if image.ndim == 2:
            return np.asarray(image, dtype=np.float32)
        if image.ndim == 3 and image.shape[-1] in (3, 4):
            rgb = np.asarray(image[..., :3], dtype=np.float32)
            return (0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]).astype(np.float32)
        raise Nav2AxialError("Nav2 v344 axial rendering expected a 2D image plane")

    @classmethod
    def _rescaled_image(cls, dataset: Any, array: np.ndarray) -> np.ndarray:
        slope = cls._first_number(getattr(dataset, "RescaleSlope", 1.0))
        intercept = cls._first_number(getattr(dataset, "RescaleIntercept", 0.0))
        slope = 1.0 if slope is None else float(slope)
        intercept = 0.0 if intercept is None else float(intercept)
        return np.asarray(array, dtype=np.float32) * slope + intercept

    def frame(
        self,
        series_index: int,
        slice_index: int,
        series_dict: Mapping[str, Any],
        series_info: Mapping[str, Any],
        source_types: Mapping[str, Any],
        volume_cache: Mapping[str, Any],
    ) -> Nav2AxialFrame:
        uid = self._series_uid(series_index, series_dict)
        source_type = self._source_type(uid, source_types)
        count = self.plane_count(series_index, series_dict, source_types, volume_cache)
        if count <= 0:
            raise Nav2AxialError("The selected series contains no axial image planes")
        index = max(0, min(int(slice_index), count - 1))
        if source_type in {"NRRD", "NIFTI"}:
            entry = volume_cache.get(uid, {}) or {}
            volume = np.asarray(entry.get("volume"))
            image = self._ensure_2d(volume[index])
            info = series_info.get(uid, {}) or {}
            modality = str(info.get("modality", "CT") or "CT").upper()
            return Nav2AxialFrame(
                image=np.ascontiguousarray(image, dtype=np.float32),
                series_uid=uid,
                source_type=source_type,
                modality=modality,
            )
        entries = self._ordered_dicom_entries(uid, series_dict)
        if len(entries) == 1 and count > 1:
            dataset = self._read_dataset(entries[0])
            pixels = np.asarray(dataset.pixel_array)
            if pixels.ndim < 3:
                raise Nav2AxialError("Multi-frame DICOM pixel data is not 3D")
            pixel_plane = pixels[index]
        else:
            dataset = self._read_dataset(entries[index])
            pixel_plane = np.asarray(dataset.pixel_array)
        return self.frame_from_pixels(uid, dataset, pixel_plane, series_info)

    def frame_from_pixels(self, uid, dataset, pixel_plane, series_info):
        """Apply the effective frame transform before creating the native raster."""
        image = self._ensure_2d(self._rescaled_image(dataset, pixel_plane))
        info = series_info.get(uid, {}) or {}
        modality = str(getattr(dataset, "Modality", "") or info.get("modality", "") or "OT").upper()
        return Nav2AxialFrame(
            image=np.ascontiguousarray(image, dtype=np.float32),
            series_uid=uid,
            source_type="DICOM",
            modality=modality,
            photometric=str(getattr(dataset, "PhotometricInterpretation", "") or "").upper(),
            window_center=self._first_number(getattr(dataset, "WindowCenter", None)),
            window_width=self._first_number(getattr(dataset, "WindowWidth", None)),
            dataset=dataset,
        )

    @staticmethod
    def robust_range(image: np.ndarray) -> Tuple[float, float]:
        finite = np.asarray(image, dtype=np.float32)
        finite = finite[np.isfinite(finite)]
        if finite.size <= 0:
            return 0.0, 1.0
        if finite.size < 64:
            low, high = float(np.min(finite)), float(np.max(finite))
        else:
            low, high = [float(v) for v in np.percentile(finite, [1.0, 99.0])]
        if not np.isfinite(low):
            low = 0.0
        if not np.isfinite(high) or high <= low:
            high = low + 1.0
        return low, high

    @classmethod
    def default_window(cls, frame: Nav2AxialFrame) -> Tuple[float, float]:
        center = cls._first_number(frame.window_center)
        width = cls._first_number(frame.window_width)
        if center is not None and width is not None and width > 0:
            return float(center), float(width)
        low, high = cls.robust_range(frame.image)
        return (low + high) * 0.5, max(high - low, 1.0e-6)

    @classmethod
    def default_pet_range(cls, frame: Nav2AxialFrame) -> Tuple[float, float]:
        finite = np.asarray(frame.image, dtype=np.float32)
        finite = finite[np.isfinite(finite)]
        if finite.size <= 0:
            return 0.0, 1.0
        low = max(0.0, float(np.min(finite)))
        high = float(np.max(finite)) if finite.size < 64 else float(np.percentile(finite, 99.5))
        if not np.isfinite(high) or high <= low:
            high = low + 1.0
        return low, high

    @classmethod
    def to_uint8(
        cls,
        frame: Nav2AxialFrame,
        window_center: Optional[float] = None,
        window_width: Optional[float] = None,
        display_min: Optional[float] = None,
        display_max: Optional[float] = None,
    ) -> np.ndarray:
        image = np.asarray(frame.image, dtype=np.float32)
        if display_min is not None and display_max is not None:
            low, high = float(display_min), float(display_max)
        elif window_center is not None and window_width is not None:
            width = max(float(window_width), 1.0e-6)
            center = float(window_center)
            low, high = center - width * 0.5, center + width * 0.5
        else:
            low, high = cls.robust_range(image)
        if not np.isfinite(low):
            low = 0.0
        if not np.isfinite(high) or high <= low:
            high = low + 1.0
        normalized = np.clip((image - low) / (high - low), 0.0, 1.0)
        if frame.photometric == "MONOCHROME1":
            normalized = 1.0 - normalized
        return np.ascontiguousarray(np.round(normalized * 255.0), dtype=np.uint8)
