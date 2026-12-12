# Copyright (c) 2026 Reza Piri.
"""PiriView Collage2 NavigationCore namespace.

This module is intentionally isolated from legacy collage/navigation state.
During the v344 stabilization phase, every new navigation object uses the
Nav2/nav2_ namespace so accidental reads/writes of old current_* or collage
navigation variables are easier to detect and block.

v344 scope remains intentionally small:
- independent per-cell state;
- direct series assignment to one cell;
- independent scrolling state;
- no inter-cell synchronization;
- no crosshair/locator ownership.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


NAV2_ORIENTATIONS = {"axial", "coronal", "sagittal", "oblique"}


@dataclass
class Nav2CellState:
    """State owned by exactly one Collage2 cell."""

    cell_id: int
    assigned: bool = False
    series_index: Optional[int] = None
    orientation: str = "axial"
    slice_index: Optional[int] = None
    orientation_indices: Dict[str, int] = field(default_factory=dict)
    window_center: Optional[float] = None
    window_width: Optional[float] = None
    pet_min: Optional[float] = None
    pet_max: Optional[float] = None
    zoom: float = 1.0
    pan: Tuple[float, float] = (0.0, 0.0)
    render_context: Optional[Dict[str, Any]] = None
    last_reason: str = "created"

    @staticmethod
    def _finite_float(value: Any) -> Optional[float]:
        try:
            number = float(value)
        except Exception:
            return None
        if number != number or number in (float("inf"), float("-inf")):
            return None
        return number

    @staticmethod
    def _first_present(context: Dict[str, Any], names: Tuple[str, ...]) -> Any:
        for name in names:
            if name in context and context.get(name) is not None:
                return context.get(name)
        return None

    def clear(self, reason: str = "") -> None:
        """Clear only this state object."""
        self.assigned = False
        self.series_index = None
        self.orientation = "axial"
        self.slice_index = None
        self.orientation_indices = {}
        self.window_center = None
        self.window_width = None
        self.pet_min = None
        self.pet_max = None
        self.zoom = 1.0
        self.pan = (0.0, 0.0)
        self.render_context = None
        self.last_reason = str(reason or "cleared")

    def update_from_context(self, context: Dict[str, Any], reason: str = "") -> None:
        """Replace this cell's own state from a context copy."""
        if not isinstance(context, dict):
            raise TypeError("context must be a dict")

        context_copy = deepcopy(context)
        try:
            series_index = int(context_copy.get("series_index"))
        except Exception:
            series_index = None

        orientation = str(context_copy.get("orientation", self.orientation) or "axial").lower()
        if orientation not in NAV2_ORIENTATIONS:
            orientation = "axial"

        orientation_indices: Dict[str, int] = {}
        raw_indices = context_copy.get("orientation_indices") or {}
        if isinstance(raw_indices, dict):
            for key, value in raw_indices.items():
                key = str(key or "").lower()
                if key not in NAV2_ORIENTATIONS or value is None:
                    continue
                try:
                    orientation_indices[key] = int(value)
                except Exception:
                    pass

        slice_value = context_copy.get("slice", None)
        if orientation in orientation_indices:
            slice_value = orientation_indices[orientation]
        try:
            slice_index = int(slice_value)
        except Exception:
            slice_index = None

        if slice_index is not None:
            orientation_indices[orientation] = slice_index
            context_copy["slice"] = slice_index
        context_copy["orientation"] = orientation
        context_copy["orientation_indices"] = deepcopy(orientation_indices)

        self.assigned = series_index is not None
        self.series_index = series_index
        self.orientation = orientation
        self.slice_index = slice_index
        self.orientation_indices = orientation_indices
        self.window_center = self._finite_float(
            self._first_present(context_copy, ("window_center", "window_level", "wl_center"))
        )
        self.window_width = self._finite_float(
            self._first_present(context_copy, ("window_width", "level_width", "wl_width"))
        )
        self.pet_min = self._finite_float(
            self._first_present(context_copy, ("pet_min", "pet_display_min", "suv_min"))
        )
        self.pet_max = self._finite_float(
            self._first_present(context_copy, ("pet_max", "pet_display_max", "suv_max"))
        )

        zoom = self._finite_float(
            self._first_present(context_copy, ("zoom", "zoom_factor", "scale_factor"))
        )
        if zoom is not None and zoom > 0:
            self.zoom = zoom

        pan_value = self._first_present(context_copy, ("pan", "pan_offset", "translation"))
        try:
            if pan_value is not None and len(pan_value) >= 2:
                self.pan = (float(pan_value[0]), float(pan_value[1]))
        except Exception:
            pass

        self.render_context = context_copy
        self.last_reason = str(reason or "context update")

    def assign_series(
        self,
        series_index: int,
        context: Optional[Dict[str, Any]] = None,
        reason: str = "series assignment",
    ) -> None:
        """Assign one series to this cell only."""
        series_index = int(series_index)
        if isinstance(context, dict):
            context_copy = deepcopy(context)
            context_copy["series_index"] = series_index
            self.update_from_context(context_copy, reason=reason)
            return

        self.assigned = True
        self.series_index = series_index
        self.orientation = "axial"
        self.slice_index = 0
        self.orientation_indices = {"axial": 0}
        self.render_context = {
            "series_index": series_index,
            "orientation": "axial",
            "slice": 0,
            "orientation_indices": {"axial": 0},
        }
        self.last_reason = str(reason or "series assignment")

    def set_slice(self, slice_index: int, reason: str = "scroll") -> None:
        """Change only this cell's slice state."""
        slice_index = int(slice_index)
        self.slice_index = slice_index
        self.orientation_indices[self.orientation] = slice_index
        if isinstance(self.render_context, dict):
            self.render_context["slice"] = slice_index
            indices = dict(self.render_context.get("orientation_indices") or {})
            indices[self.orientation] = slice_index
            self.render_context["orientation_indices"] = indices
        self.last_reason = str(reason or "scroll")

    def context_copy(self) -> Optional[Dict[str, Any]]:
        if not self.assigned or not isinstance(self.render_context, dict):
            return None
        return deepcopy(self.render_context)

    def snapshot(self) -> Dict[str, Any]:
        return {
            "cell_id": self.cell_id,
            "assigned": self.assigned,
            "series_index": self.series_index,
            "orientation": self.orientation,
            "slice_index": self.slice_index,
            "orientation_indices": deepcopy(self.orientation_indices),
            "window_center": self.window_center,
            "window_width": self.window_width,
            "pet_min": self.pet_min,
            "pet_max": self.pet_max,
            "zoom": self.zoom,
            "pan": tuple(self.pan),
            "render_context": self.context_copy(),
            "last_reason": self.last_reason,
        }


class Nav2NavigationCore:
    """Authoritative state container for new Collage2 navigation."""

    def __init__(self, cell_count: int = 0):
        self._nav2_cells: List[Nav2CellState] = []
        self.nav2_active_cell_id: Optional[int] = None
        self.ensure_cells(cell_count)

    def ensure_cells(self, cell_count: int) -> None:
        cell_count = max(0, int(cell_count))
        while len(self._nav2_cells) < cell_count:
            self._nav2_cells.append(Nav2CellState(cell_id=len(self._nav2_cells)))

    @property
    def cell_count(self) -> int:
        return len(self._nav2_cells)

    def cell(self, cell_id: int) -> Nav2CellState:
        cell_id = int(cell_id)
        if cell_id < 0:
            raise IndexError(cell_id)
        self.ensure_cells(cell_id + 1)
        return self._nav2_cells[cell_id]

    def select_cell(self, cell_id: int, reason: str = "cell selected") -> Nav2CellState:
        state = self.cell(cell_id)
        self.nav2_active_cell_id = int(cell_id)
        state.last_reason = str(reason or "cell selected")
        return state

    def clear_cell(self, cell_id: int, reason: str = "") -> None:
        self.cell(cell_id).clear(reason=reason)

    def update_cell_from_context(
        self,
        cell_id: int,
        context: Dict[str, Any],
        reason: str = "",
    ) -> Nav2CellState:
        state = self.cell(cell_id)
        state.update_from_context(context, reason=reason)
        return state

    def assign_series(
        self,
        cell_id: int,
        series_index: int,
        context: Optional[Dict[str, Any]] = None,
        reason: str = "series assignment",
    ) -> Nav2CellState:
        state = self.cell(cell_id)
        state.assign_series(series_index, context=context, reason=reason)
        return state

    def set_slice(self, cell_id: int, slice_index: int, reason: str = "scroll") -> None:
        self.cell(cell_id).set_slice(slice_index, reason=reason)

    def context_copy(self, cell_id: int) -> Optional[Dict[str, Any]]:
        return self.cell(cell_id).context_copy()

    def set_orientation(
        self,
        cell_id: int,
        orientation: str,
        reason: str = "orientation",
    ) -> None:
        """Change one cell orientation and restore its own remembered index."""
        state = self.cell(cell_id)
        orientation = str(orientation or "axial").strip().lower()
        if orientation not in NAV2_ORIENTATIONS:
            raise ValueError("Unsupported Nav2 orientation: " + orientation)

        old_orientation = str(state.orientation or "axial").lower()
        if state.slice_index is not None:
            state.orientation_indices[old_orientation] = int(state.slice_index)

        state.orientation = orientation
        restored = int(state.orientation_indices.get(orientation, 0) or 0)
        state.slice_index = restored
        state.orientation_indices[orientation] = restored

        if isinstance(state.render_context, dict):
            state.render_context["orientation"] = orientation
            state.render_context["slice"] = restored
            indices = dict(state.render_context.get("orientation_indices") or {})
            indices.update(state.orientation_indices)
            indices[orientation] = restored
            state.render_context["orientation_indices"] = indices

        state.last_reason = str(reason or "orientation")

    def different_series_same_orientation_targets(
        self,
        source_cell_id: int,
        visible_count: int,
    ) -> List[int]:
        """Return visible different-series cells sharing the source orientation."""
        source_cell_id = int(source_cell_id)
        visible_count = max(0, int(visible_count))
        source = self.cell(source_cell_id)
        if not source.assigned or source.series_index is None:
            return []
        limit = min(visible_count, self.cell_count)
        targets: List[int] = []
        for target_id in range(limit):
            if target_id == source_cell_id:
                continue
            target = self.cell(target_id)
            if not target.assigned or target.series_index is None:
                continue
            if target.series_index == source.series_index:
                continue
            if str(target.orientation) != str(source.orientation):
                continue
            targets.append(target_id)
        return targets

    def same_series_same_orientation_targets(
        self,
        source_cell_id: int,
        visible_count: int,
    ) -> List[int]:
        """Return visible cells eligible for v345b exact slice-index sync."""
        source_cell_id = int(source_cell_id)
        visible_count = max(0, int(visible_count))
        source = self.cell(source_cell_id)
        if not source.assigned or source.series_index is None:
            return []

        limit = min(visible_count, self.cell_count)
        targets: List[int] = []
        for target_id in range(limit):
            if target_id == source_cell_id:
                continue
            target = self.cell(target_id)
            if not target.assigned:
                continue
            if target.series_index != source.series_index:
                continue
            if str(target.orientation) != str(source.orientation):
                continue
            targets.append(target_id)
        return targets

    def swap_cells(self, first_id: int, second_id: int) -> None:
        """Swap two complete Nav2 cell payloads without dropping either state."""
        first_id = int(first_id)
        second_id = int(second_id)
        if first_id == second_id:
            return
        if first_id < 0 or second_id < 0:
            raise IndexError((first_id, second_id))
        self.ensure_cells(max(first_id, second_id) + 1)
        self._nav2_cells[first_id], self._nav2_cells[second_id] = (
            self._nav2_cells[second_id],
            self._nav2_cells[first_id],
        )
        self._nav2_cells[first_id].cell_id = first_id
        self._nav2_cells[second_id].cell_id = second_id
        if self.nav2_active_cell_id == first_id:
            self.nav2_active_cell_id = second_id
        elif self.nav2_active_cell_id == second_id:
            self.nav2_active_cell_id = first_id

    def snapshot(self) -> Dict[str, Any]:
        return {
            "nav2_active_cell_id": self.nav2_active_cell_id,
            "cells": [state.snapshot() for state in self._nav2_cells],
        }
