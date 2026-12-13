# Copyright (c) 2026 Reza Piri.
"""Native collage layout, selection and workspace state."""

import hashlib
import json
from pathlib import Path

import numpy as np
from voxaview.app.qt import (
    QFrame,
    QHBoxLayout,
    QPoint,
    QSignalBlocker,
    QSizePolicy,
    QSplitter,
    Qt,
)
from voxaview.data.local_io import file_signature
from voxaview.data.volumes import load_volume
from voxaview.viewer.viewport import DicomImageWidget


class NativeMultiview:
    @property
    def active_cell(self):
        return self.navigation.nav2_active_cell_id

    @property
    def image_widget(self):
        return self.viewports[self.active_cell]

    @property
    def frame(self):
        return self.image_widget.native_frame

    @property
    def engine(self):
        return self.image_widget.engine

    def add_viewport(self):
        index = len(self.viewports)
        message = (
            "Empty viewport — drag a series here, or click and choose one from the Series list"
            if index
            else "No DICOM study loaded"
        )
        widget = DicomImageWidget(self, message, cell_id=index)
        frame = QFrame(self.reference_tab)
        frame.setObjectName("CollageViewportFrame")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.addWidget(widget)
        widget.setMinimumSize(0, 0)
        self.viewports.append(widget)
        self.viewport_frames.append(frame)
        self.navigation.ensure_cells(index + 1)

    def toggle_collage_mode(self, enabled):
        self.viewport_layout_combo.setVisible(enabled)
        if enabled:
            self.apply_collage_layout(
                self.viewport_layout_combo.currentData(), activate_new=False
            )
        else:
            active = self.active_cell
            if active:
                self.navigation.swap_cells(0, active)
                # Reuse the widgets with their rendered frames, engine caches and transforms.
                for entries in (self.viewports, self.viewport_frames):
                    entries[0], entries[active] = entries[active], entries[0]
                self.viewports[0].cell_id = 0
                self.viewports[active].cell_id = active
            self.apply_collage_layout(1, activate_new=False)

    def collage_layout_combo_changed(self, index):
        if self.viewport_collage_button.isChecked():
            self.apply_collage_layout(int(self.viewport_layout_combo.itemData(index)))

    def save_splitter_sizes(self, *_):
        if (
            self.collage_layout_count > 1
            and self.collage_layout_splitters
            and self.maximized_cell is None
        ):
            sizes = [s.sizes() for s in self.collage_layout_splitters]
            self.app_settings.setValue(
                f"ui/collage/splitter_sizes_{self.collage_layout_count}",
                json.dumps(sizes),
            )

    def restore_collage_splitter_sizes(self, count):
        settings = getattr(self, "app_settings", None)
        if settings is None:
            return

        try:
            raw_sizes = settings.value(f"ui/collage/splitter_sizes_{int(count)}", "")
            saved_sizes = json.loads(str(raw_sizes or "[]"))
        except Exception:
            return

        if not isinstance(saved_sizes, list):
            return

        for splitter, values in zip(
            getattr(self, "collage_layout_splitters", []), saved_sizes
        ):
            if (
                isinstance(values, list)
                and len(values) == splitter.count()
                and all(type(value) is int and value >= 0 for value in values)
                and sum(int(value) for value in values) > 0
            ):
                splitter.setSizes([int(value) for value in values])

    def _create_collage_layout_splitter(self, orientation):
        """Create one responsive splitter used only inside the collage host."""
        splitter = QSplitter(orientation, self.reference_tab)
        splitter.setObjectName("CollageLayoutSplitter")
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(6)
        splitter.setMinimumSize(0, 0)
        splitter.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        splitter.splitterMoved.connect(self.save_splitter_sizes)
        self.collage_layout_splitters.append(splitter)

        return splitter

    def apply_collage_layout(self, count, activate_new=True):
        if count not in (1, 2, 3, 4):
            raise ValueError("Invalid native layout")
        previous_count = self.collage_layout_count
        self.save_splitter_sizes()
        self.maximized_cell = None
        while len(self.viewports) < count:
            self.add_viewport()
        for frame in self.viewport_frames:
            frame.setParent(self.reference_tab)
            frame.hide()
        host_layout = self.reference_tab.layout()
        while host_layout.count():
            item = host_layout.takeAt(0)
            root = item.widget()
            if root is not None and root not in self.viewport_frames:
                root.hide()
                root.deleteLater()
        self.collage_layout_splitters = []
        visible_frames = self.viewport_frames[:count]
        if count == 1:
            layout_root = visible_frames[0]

        elif count == 2:
            # 1 x 2: one draggable vertical boundary.
            layout_root = self._create_collage_layout_splitter(
                Qt.Orientation.Horizontal
            )
            layout_root.addWidget(visible_frames[0])
            layout_root.addWidget(visible_frames[1])
            layout_root.setStretchFactor(0, 1)
            layout_root.setStretchFactor(1, 1)
            layout_root.setSizes([600, 600])

        elif count == 3:
            # 1 + 2 clinical layout: large left pane plus a right column whose
            # upper/lower boundary is independently draggable.
            layout_root = self._create_collage_layout_splitter(
                Qt.Orientation.Horizontal
            )
            right_splitter = self._create_collage_layout_splitter(
                Qt.Orientation.Vertical
            )

            layout_root.addWidget(visible_frames[0])
            right_splitter.addWidget(visible_frames[1])
            right_splitter.addWidget(visible_frames[2])
            layout_root.addWidget(right_splitter)

            layout_root.setStretchFactor(0, 1)
            layout_root.setStretchFactor(1, 1)
            right_splitter.setStretchFactor(0, 1)
            right_splitter.setStretchFactor(1, 1)
            layout_root.setSizes([600, 600])
            right_splitter.setSizes([400, 400])

        else:
            # 2 x 2: vertical row boundary plus an independent left/right
            # divider in each row. Every pane can therefore be resized without
            # introducing hard-coded minimum widths/heights.
            layout_root = self._create_collage_layout_splitter(Qt.Orientation.Vertical)
            top_splitter = self._create_collage_layout_splitter(
                Qt.Orientation.Horizontal
            )
            bottom_splitter = self._create_collage_layout_splitter(
                Qt.Orientation.Horizontal
            )

            top_splitter.addWidget(visible_frames[0])
            top_splitter.addWidget(visible_frames[1])
            bottom_splitter.addWidget(visible_frames[2])
            bottom_splitter.addWidget(visible_frames[3])
            layout_root.addWidget(top_splitter)
            layout_root.addWidget(bottom_splitter)

            for row_splitter in (top_splitter, bottom_splitter):
                row_splitter.setStretchFactor(0, 1)
                row_splitter.setStretchFactor(1, 1)
                row_splitter.setSizes([600, 600])

            layout_root.setStretchFactor(0, 1)
            layout_root.setStretchFactor(1, 1)
            layout_root.setSizes([400, 400])

        host_layout.addWidget(layout_root, 1)

        # Divider geometry is remembered independently for each collage shape.
        self.restore_collage_splitter_sizes(count)

        for frame in visible_frames:
            frame.show()
        self.collage_layout_count = count
        if count > 1:
            self.app_settings.setValue("ui/collage/layout_count", count)
        target = (
            count - 1
            if activate_new and count > previous_count
            else min(self.active_cell, count - 1)
        )
        self.activate_cell(target)

    def toggle_collage_viewport_maximized(self, widget):
        if self.collage_layout_count == 1:
            return False
        if self.maximized_cell is not None:
            self.apply_collage_layout(self.collage_layout_count, activate_new=False)
        else:
            self.save_splitter_sizes()
            self.activate_cell(widget.cell_id)
            self.maximized_cell = widget.cell_id
            for index, frame in enumerate(
                self.viewport_frames[: self.collage_layout_count]
            ):
                frame.setVisible(index == widget.cell_id)
            # Hide empty row/column splitters as well as their children.
            for splitter in reversed(self.collage_layout_splitters):
                splitter.setVisible(
                    any(
                        not splitter.widget(i).isHidden()
                        for i in range(splitter.count())
                    )
                )
        return True

    def activate_cell(self, index):
        if not 0 <= index < self.collage_layout_count:
            return
        self.navigation.select_cell(index)
        for i, frame in enumerate(self.viewport_frames):
            frame.setProperty("activeViewport", i == index)
            frame.style().unpolish(frame)
            frame.style().polish(frame)
        if not hasattr(self, "status_slice_label"):
            return
        state = self.navigation.cell(index)
        if state.assigned:
            key = state.render_context["study_key"]
            if key != self.study_key:
                self.display_series_list(key)
            with QSignalBlocker(self.series_list):
                self.series_list.setCurrentRow(state.series_index)
        else:
            with QSignalBlocker(self.series_list):
                self.series_list.setCurrentRow(-1)
        self.sync_active_controls()

    def clear_cells(self):
        for i, widget in enumerate(self.viewports):
            self.navigation.clear_cell(i)
            widget.native_frame = None
            widget.series_views.clear()
            widget.engine.clear()
            widget.v321_debug_overlay_text = ""
            widget.set_image(None)
            widget.reset_view()
            widget.drag_mode = None
        self.thumbnail_cache.clear()

    def assign_dropped_series(self, cell_id, row):
        if self.study is None or not 0 <= row < len(self.study.series):
            return
        key = self.study_key
        uid = list(self.study.series)[row]
        try:
            prepared = self.prepare_study(self.study, uid, restore=False, key=key)
        except Exception:
            self.show_error("The dropped series is no longer readable.")
            return
        self.activate_cell(cell_id)
        self.cache_current_series_view()
        self.install_study(key, prepared)

    def scroll_cell(self, cell_id, step):
        state = self.navigation.cell(cell_id)
        if state.assigned:
            self.set_cell_slice(cell_id, state.slice_index + step)

    def set_cell_slice(self, cell_id, requested):
        state = self.navigation.cell(cell_id)
        if not state.assigned:
            return
        widget = self.viewports[cell_id]
        study = self.studies[state.render_context["study_key"]]
        uid = state.render_context["series_uid"]
        plane = max(0, min(requested, study.count(uid) - 1))
        if plane == state.slice_index:
            return
        try:
            frame = study.read_frame(widget.engine, state.series_index, plane)
        except Exception:
            if cell_id == self.active_cell:
                with QSignalBlocker(self.slice_slider):
                    self.slice_slider.setValue(state.slice_index)
            self.show_error("The selected image frame is no longer readable.")
            return
        widget.native_frame = frame
        self.navigation.set_slice(cell_id, plane)
        if (
            state.render_context.get("preset") == "Auto"
            and study.planes.get(uid)
            and study.planes[uid][plane][1] is not None
            and frame.modality not in ("PT", "PET")
        ):
            center, width = widget.engine.default_window(frame)
            context = state.context_copy()
            context.update(
                window_center=center, window_level=center, window_width=width
            )
            self.navigation.update_cell_from_context(
                cell_id, context, reason="Frame-specific window"
            )
        self.render_cell(cell_id)
        if cell_id == self.active_cell:
            self.sync_active_controls()

    def remap_appended_cells(self, studies):
        """Keep existing native frames anchored to the same instance and frame after append."""
        for index, widget in enumerate(self.viewports):
            state = self.navigation.cell(index)
            if not state.assigned:
                continue
            key, uid = (
                state.render_context["study_key"],
                state.render_context["series_uid"],
            )
            old, new = self.studies[key], studies[key]
            if (
                new is old
                or uid not in old.planes
                or new.planes[uid] is old.planes[uid]
            ):
                continue
            path, number, _ = old.planes[uid][state.slice_index]
            pos = next(
                i
                for i, (p, n, _) in enumerate(new.planes[uid])
                if (p, n) == (path, number)
            )
            self.navigation.set_slice(index, pos)

    @staticmethod
    def series_stamp(study, uid):
        """In-memory restore requires the original source grid and unchanged DICOM files."""
        if uid in study.volumes:
            cache = study.volumes[uid]
            volume = cache["volume"]
            fingerprint = hashlib.sha256(
                memoryview(np.ascontiguousarray(volume)).cast("B")
            )
            fingerprint.update(np.ascontiguousarray(cache["affine_ras"]).tobytes())
            return (
                "volume",
                volume.dtype.str,
                volume.shape,
                cache["value_unit"],
                cache["physical_grid"],
                fingerprint.digest(),
            )
        paths = study.series[uid]
        expected = tuple((path, study.signatures[path]) for path in paths)
        if any(file_signature(Path(path)) != stamp for path, stamp in expected):
            raise ValueError("A viewport source changed on disk.")
        return ("dicom", expected)

    def snapshot_viewports(self):
        cells = []
        for i in range(len(self.viewports)):
            ctx = self.navigation.context_copy(i)
            if ctx is not None:
                ctx["source_stamp"] = self.series_stamp(
                    self.studies[ctx["study_key"]], ctx["series_uid"]
                )
            cells.append(ctx)
        return dict(
            layout_count=self.collage_layout_count,
            active_index=self.active_cell,
            maximized_index=self.maximized_cell,
            cells=cells,
            splitter_sizes=[s.sizes() for s in self.collage_layout_splitters]
            if self.maximized_cell is None
            else self.saved_sizes_for_layout(),
        )

    def saved_sizes_for_layout(self):
        try:
            sizes = json.loads(
                self.app_settings.value(
                    f"ui/collage/splitter_sizes_{self.collage_layout_count}", "[]"
                )
            )
            if isinstance(sizes, list):
                return sizes
        except (ValueError, TypeError):
            pass
        return [s.sizes() for s in self.collage_layout_splitters]

    def restore_viewports(self, snapshot):
        """Validate all assignments and frames before applying an in-memory workspace snapshot."""
        from .axial import Nav2AxialEngine

        try:
            count, active, cells = (
                snapshot["layout_count"],
                snapshot["active_index"],
                snapshot["cells"],
            )
            maximum = snapshot["maximized_index"]
            if (
                type(count) is not int
                or type(active) is not int
                or count not in (1, 2, 3, 4)
                or not 0 <= active < count
                or not count <= len(cells) <= 4
                or maximum is not None
                and (type(maximum) is not int or maximum != active or count < 2)
            ):
                return False
            sizes = snapshot["splitter_sizes"]
            shape = {1: [], 2: [2], 3: [2, 2], 4: [2, 2, 2]}[count]
            if len(sizes) != len(shape) or any(
                len(row) != n
                or any(type(v) is not int or not 0 <= v < 2**31 for v in row)
                for n, row in zip(shape, sizes)
            ):
                return False
            prepared = []
            thumbnails = {}
            verified = {}
            for ctx in cells:
                if ctx is None:
                    prepared.append(None)
                    continue
                ctx = dict(ctx)
                key, uid = ctx["study_key"], ctx["series_uid"]
                study = self.studies[key]
                source = key, uid
                if source not in verified:
                    stamp = self.series_stamp(study, uid)
                    if uid in study.volumes:
                        try:
                            disk_key, disk = load_volume(
                                Path(study.volumes[uid]["path"])
                            )
                        except Exception:
                            # Image providers have separate exception classes for invalid headers and payloads.
                            return False
                        if disk_key != key or self.series_stamp(disk, uid) != stamp:
                            return False
                    verified[source] = stamp
                if (
                    ctx.pop("source_stamp") != verified[source]
                    or ctx.get("preset") not in ("Auto", "Custom", *self.presets)
                    or ctx["orientation"] != "axial"
                    or ctx["orientation_indices"]["axial"] != ctx["slice"]
                    or type(ctx["slice"]) is not int
                    or not 0 <= ctx["slice"] < study.count(uid)
                    or not 0.1 <= ctx["zoom"] <= 10
                    or len(ctx["pan"]) != 2
                    or any(abs(v) > 2**31 - 1 or int(v) != v for v in ctx["pan"])
                    or not np.isfinite(
                        [*ctx["pan"], ctx["window_width"], ctx["window_center"]]
                    ).all()
                    or ctx["window_width"] <= 0
                ):
                    return False
                point = ctx.get("point_lps")
                if point is not None and (
                    np.shape(point) != (3,) or not np.isfinite(point).all()
                ):
                    return False
                ctx["series_index"] = list(study.series).index(uid)
                engine = Nav2AxialEngine()
                frame = study.read_frame(engine, ctx["series_index"], ctx["slice"])
                if frame.modality in ("PET", "PT") and (
                    ctx["pet_colormap"] not in self.pet_maps
                    or not np.isfinite([ctx["pet_min"], ctx["pet_max"]]).all()
                    or ctx["pet_min"] >= ctx["pet_max"]
                ):
                    return False
                if (
                    key not in thumbnails
                    and self.thumbnail_cache.get(key, (None,))[0] is not study
                ):
                    thumbnails[key] = (study, self.study_thumbnails(study, engine))
                prepared.append((ctx, engine, frame))
        except (
            KeyError,
            TypeError,
            IndexError,
            ValueError,
            OSError,
            RuntimeError,
            OverflowError,
        ):
            return False
        self.thumbnail_cache.update(thumbnails)
        while len(self.viewports) < len(cells):
            self.add_viewport()
        for index, widget in enumerate(self.viewports):
            widget.engine.clear()
            widget.series_views.clear()
            entry = prepared[index] if index < len(prepared) else None
            if entry is None:
                self.navigation.clear_cell(index)
                widget.native_frame = None
                widget.v321_debug_overlay_text = ""
                widget.set_image(None)
                widget.reset_view()
            else:
                ctx, widget.engine, widget.native_frame = entry
                self.navigation.update_cell_from_context(
                    index, ctx, reason="Restore workspace"
                )
                widget.zoom_factor = ctx["zoom"]
                widget.pan_offset = QPoint(*map(int, ctx["pan"]))
                self.render_cell(index)
        self.navigation.select_cell(active)
        with (
            QSignalBlocker(self.viewport_collage_button),
            QSignalBlocker(self.viewport_layout_combo),
        ):
            self.viewport_collage_button.setChecked(count > 1)
            self.viewport_layout_combo.setVisible(count > 1)
            if count > 1:
                self.viewport_layout_combo.setCurrentIndex(
                    self.viewport_layout_combo.findData(count)
                )
        self.apply_collage_layout(count, activate_new=False)
        for splitter, values in zip(self.collage_layout_splitters, sizes):
            splitter.setSizes(values)
        if maximum is not None:
            self.toggle_collage_viewport_maximized(self.viewports[maximum])
        return True
