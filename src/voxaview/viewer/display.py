# Copyright (c) 2026 Reza Piri.
"""Native cell rendering and the modality-specific display palette."""

import numpy as np
from voxaview.app.qt import QImage, QPixmap, QSignalBlocker
from voxaview.data.local_io import patient_position


class NativeDisplay:
    pet_maps = ("Hot", "Rainbow", "Viridis", "Green", "Magenta", "Grayscale")

    @staticmethod
    def value_unit(frame):
        ds = frame.dataset
        units = str(getattr(ds, "Units", "") or "").strip()
        rescale_type = str(getattr(ds, "RescaleType", "") or "").strip()
        if frame.modality == "CT":
            # Preserve the existing reader's explicit scale on derived CT series.
            return rescale_type or units or "HU"
        return units or rescale_type or "Value"

    @staticmethod
    def plane_point(frame, physical, previous=None):
        if not physical:
            return None
        try:
            ds = frame.dataset
            height, width = frame.image.shape
            center = np.asarray(patient_position(ds, (height - 1) / 2, (width - 1) / 2))
            directions = np.asarray(ds.ImageOrientationPatient, dtype=float).reshape(
                2, 3
            )
            normal = np.cross(*directions)
            length = np.linalg.norm(normal)
            if not np.isfinite(center).all() or not np.isfinite(length) or length == 0:
                return None
            if previous is not None:
                normal /= length
                base = np.asarray(previous, dtype=float)
                center = base + normal * np.dot(center - base, normal)
            return tuple(map(float, center))
        except (ValueError, AttributeError, IndexError, TypeError):
            return None

    @staticmethod
    def diagnostic_overlay(frame, xyz):
        ds = frame.dataset

        def tail(uid):
            return ("..." + uid[-7:] if len(uid) > 7 else uid) or "—"

        lines = [
            "Ser " + tail(frame.series_uid),
            "Study " + tail(str(getattr(ds, "StudyInstanceUID", ""))),
        ]
        frame_uid = str(getattr(ds, "FrameOfReferenceUID", ""))
        if frame_uid:
            lines.append("Frame " + tail(frame_uid))
        lines.append(
            "X={:.1f} Y={:.1f} Z={:.1f} mm".format(*xyz)
            if xyz is not None and np.shape(xyz) == (3,) and np.isfinite(xyz).all()
            else "XYZ: unavailable"
        )
        return "\n".join(lines)

    def render_cell(self, index):
        widget = self.viewports[index]
        frame = widget.native_frame
        state = self.navigation.cell(index)
        ctx = state.render_context
        study = self.studies[ctx["study_key"]]
        if frame.modality in ("PT", "PET"):
            gray = widget.engine.to_uint8(
                frame, display_min=state.pet_min, display_max=state.pet_max
            )
            pixels = self.nav2_pet_colormap_rgb(gray, ctx["pet_colormap"])
            fmt = QImage.Format.Format_RGB888
        else:
            pixels = widget.engine.to_uint8(
                frame,
                window_width=state.window_width,
                window_center=state.window_center,
            )
            fmt = QImage.Format.Format_Grayscale8
        height, width = pixels.shape[:2]
        image = QImage(pixels.data, width, height, pixels.strides[0], fmt).copy()
        physical = study.volumes.get(frame.series_uid, {}).get("physical_grid", True)
        point = self.plane_point(frame, physical, ctx.get("point_lps"))
        ctx["point_lps"] = point
        widget.v321_debug_overlay_text = self.diagnostic_overlay(frame, point)
        widget.set_image(QPixmap.fromImage(image))

    def apply_menu_preset(self, name):
        if name == "Auto":
            self.set_auto_window()
        elif self.frame and self.frame.modality == "CT":
            width, level = {
                "Lung": (1500, -600),
                "Mediastinum": (350, 40),
                "Bone": (2000, 300),
            }[name]
            self.set_window_level(
                width, level, preset=name if name in self.presets else "Custom"
            )

    def sync_active_controls(self):
        frame = self.frame
        assigned = frame is not None
        ct = assigned and frame.modality == "CT"
        pet = self.is_pet()
        state = self.navigation.cell(self.active_cell)
        self.window_group.setEnabled(assigned and not pet)
        self.viewport_wl_button.setEnabled(assigned)
        self.viewport_window_combo.setVisible(assigned and not pet)
        self.viewport_window_combo.setEnabled(assigned)
        self.view_palette.pet_display_group.setVisible(pet)
        self.viewport_pet_controls_container.setVisible(pet)
        for button in (
            self.lung_button,
            self.mediastinum_button,
            self.bone_button,
            self.abdomen_button,
            self.vascular_liver_button,
            self.cns_button,
            self.stroke_button,
            self.hemorrhage_button,
        ):
            button.setEnabled(ct)
        for label, action in self.preset_actions.items():
            action.setEnabled(assigned if label == "Auto" else ct)
        self.slice_slider.setEnabled(assigned)
        count = self.study.count(frame.series_uid) if assigned else 0
        with QSignalBlocker(self.slice_slider):
            self.slice_slider.setRange(0, max(0, count - 1))
            self.slice_slider.setValue(state.slice_index or 0)
        preset = state.render_context.get("preset", "Auto") if assigned else "Auto"
        with QSignalBlocker(self.viewport_window_combo):
            options = (
                ["Auto", *(self.presets if ct else ()), "Custom"] if assigned else []
            )
            if [
                self.viewport_window_combo.itemText(i)
                for i in range(self.viewport_window_combo.count())
            ] != options:
                self.viewport_window_combo.clear()
                self.viewport_window_combo.addItems(options)
            self.viewport_window_combo.setCurrentText(preset)
        self.status_pixel_label.clear()
        if not assigned:
            self.viewport_custom_wl_container.hide()
            self.status_slice_label.setText("Slice: —")
            self.status_wl_label.setText("W/L: —")
            self.status_plane_label.setText("Plane: —")
            for field in (
                self.width_input,
                self.viewport_custom_width_input,
                self.level_input,
                self.viewport_custom_level_input,
            ):
                field.clear()
            return
        self.viewport_custom_wl_container.setVisible(not pet and preset == "Custom")
        width, level = state.window_width, state.window_center
        for field in (self.width_input, self.viewport_custom_width_input):
            field.setText(f"{width:g}")
        for field in (self.level_input, self.viewport_custom_level_input):
            field.setText(f"{level:g}")
        self.status_slice_label.setText(f"Slice: {state.slice_index + 1}/{count}")
        directions = np.array(frame.dataset.ImageOrientationPatient).reshape(2, 3)
        plane = ("Sagittal", "Coronal", "Axial")[np.argmax(abs(np.cross(*directions)))]
        physical = self.study.volumes.get(frame.series_uid, {}).get(
            "physical_grid", True
        )
        self.status_plane_label.setText(
            "Plane: " + (plane if physical else "Native grid")
        )
        self.status_wl_label.setText(f"W/L: {width:g} / {level:g}")
        if pet:
            self.sync_pet_controls(state, frame)

    def sync_pet_controls(self, state, frame):
        palette = self.view_palette
        unit = self.value_unit(frame)
        palette.pet_unit_label.setText(f"Unit: {unit}")
        palette.pet_target_label.setText("PET source: Reference")
        for combo in (self.viewport_pet_colormap_combo, palette.pet_colormap_combo):
            with QSignalBlocker(combo):
                combo.setCurrentText(state.render_context["pet_colormap"])
        for spin, value in (
            (self.viewport_pet_min_spin, state.pet_min),
            (self.viewport_pet_max_spin, state.pet_max),
            (palette.pet_min_spin, state.pet_min),
            (palette.pet_max_spin, state.pet_max),
        ):
            with QSignalBlocker(spin):
                spin.setValue(value)
                spin.setToolTip(f"PET display range ({unit})")
        self.status_wl_label.setText(
            f"PET: {state.pet_min:g} – {state.pet_max:g} {unit}"
        )

    def set_pet_display_colormap(self, name):
        if not self.is_pet() or name not in self.pet_maps:
            return
        ctx = self.navigation.context_copy(self.active_cell)
        ctx["pet_colormap"] = name
        self.navigation.update_cell_from_context(
            self.active_cell, ctx, reason="PET color map"
        )
        self.render_cell(self.active_cell)
        self.sync_active_controls()

    def apply_pet_range(self, low, high, preset="Custom"):
        if not self.is_pet():
            return
        if not np.isfinite([low, high]).all() or low >= high:
            self.sync_active_controls()
            self.statusBar().showMessage(
                "PET minimum must be lower than maximum.", 4000
            )
            return
        self.set_window_level(high - low, 0.5 * (low + high), preset=preset)

    def pet_display_range_changed(self, *_):
        self.apply_pet_range(
            self.view_palette.pet_min_spin.value(),
            self.view_palette.pet_max_spin.value(),
        )

    def viewport_pet_range_changed(self, *_):
        self.apply_pet_range(
            self.viewport_pet_min_spin.value(), self.viewport_pet_max_spin.value()
        )

    def set_pet_display_auto_range(self):
        if self.is_pet():
            cache = self.study.volumes.get(self.frame.series_uid, {})
            values = cache.get("volume", self.frame.image)
            limits = self.calculate_pet_auto_display_range(values)
            if limits is not None:
                self.apply_pet_range(*limits, preset="Auto")

    def calculate_pet_auto_display_range(self, values):
        if values is None:
            return None

        finite = np.asarray(values).reshape(-1)
        finite = finite[np.isfinite(finite)]

        if finite.size == 0:
            return None

        if finite.size > 1_000_000:
            stride = max(1, int(np.ceil(finite.size / 1_000_000)))
            finite = finite[::stride]

        low = float(np.percentile(finite, 1.0))
        high = float(np.percentile(finite, 99.0))

        minimum_value = float(np.min(finite))

        if minimum_value >= 0.0:
            low = 0.0

        if not np.isfinite(low):
            low = minimum_value

        if not np.isfinite(high) or high <= low:
            high = float(np.max(finite))

        if high <= low:
            high = low + 1.0

        return (float(low), float(high))
