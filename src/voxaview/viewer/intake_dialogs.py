# Copyright (c) 2026 Reza Piri.
"""Local open and series browser dialogs."""

import os
import numpy as np
from voxaview.app.qt import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTimer,
    Qt,
    QVBoxLayout,
)
from voxaview.data.nifti import nifti_geometry_matches


class IntakeDialogs:
    def choose_unified_open_mode(self):
        """Ask whether newly selected data should be added or replace the workspace."""
        if not self.studies and not self.role_plans:
            return "replace"

        dialog = QMessageBox(self)
        dialog.setWindowTitle("Open Data")
        dialog.setIcon(QMessageBox.Icon.Question)
        dialog.setText("How should the selected data be opened?")
        dialog.setInformativeText(
            "Add keeps the currently loaded data and appends images and reviewed role plans. "
            "Replace clears the current data list after protecting unsaved work."
        )
        add_button = dialog.addButton(
            "Add to Current List", QMessageBox.ButtonRole.AcceptRole
        )
        replace_button = dialog.addButton(
            "Replace Current List", QMessageBox.ButtonRole.DestructiveRole
        )
        cancel_button = dialog.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(add_button)
        dialog.exec()

        clicked = dialog.clickedButton()
        if clicked is add_button:
            return "add"
        if clicked is replace_button:
            return "replace"
        if clicked is cancel_button:
            return None
        return None

    def review_unified_nifti_roles(
        self, candidates, include_loaded_targets=True, other_selected_image_count=0
    ):
        """
        Review every selected NIfTI before loading.

        VoxaView pre-fills image/segmentation roles and exact-geometry
        segmentation targets, but the user can change the interpretation. A
        segmentation can be attached to a compatible selected/loaded image,
        left on automatic matching, opened as an independent 3D structure, or
        ignored. Geometry-incompatible image targets are intentionally not
        offered.
        """
        if not candidates:
            return candidates

        loaded_signatures = []
        if include_loaded_targets:
            try:
                loaded_signatures = self.collect_loaded_reference_signatures()
            except Exception:
                loaded_signatures = []

        dialog = QDialog(self)
        dialog.setWindowTitle("Review Open Selection")
        dialog.setModal(True)
        dialog.resize(1080, min(720, 210 + 48 * len(candidates)))

        layout = QVBoxLayout(dialog)
        instruction = QLabel(
            "VoxaView has prepared an initial open plan. Review each NIfTI file, "
            "especially which image a segmentation belongs to. Choose "
            "'Independent 3D structure' when a segmentation should be opened "
            "without a background image. Segmentation selections are plans only; masks are not loaded. The Image role uses the original NIfTI CT interpretation (HU)."
        )
        instruction.setWordWrap(True)
        layout.addWidget(instruction)

        if int(other_selected_image_count or 0) > 0:
            additional = QLabel(
                "DICOM / NRRD image data are also present in this selection. "
                "Use Auto-match for a segmentation that should be matched to "
                "one of those images; VoxaView will require exact physical "
                "geometry after the image is loaded."
            )
            additional.setWordWrap(True)
            layout.addWidget(additional)

        table = QTableWidget(len(candidates), 4)
        table.setHorizontalHeaderLabels(
            ["File", "Open as", "Show segmentation on", "Detection note"]
        )
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)

        role_controls = []
        target_controls = []

        for row, candidate in enumerate(candidates):
            filename = str(
                candidate.get(
                    "filename", os.path.basename(str(candidate.get("path", "")))
                )
            )
            file_item = QTableWidgetItem(filename)
            file_item.setToolTip(str(candidate.get("path", "")))
            table.setItem(row, 0, file_item)

            role_combo = QComboBox()
            role_combo.addItems(["Choose...", "Image", "Segmentation", "Ignore"])
            role = str(candidate.get("role", "ambiguous")).lower()
            if role == "image":
                role_combo.setCurrentText("Image")
            elif role == "segmentation":
                role_combo.setCurrentText("Segmentation")
            else:
                role_combo.setCurrentIndex(0)
            table.setCellWidget(row, 1, role_combo)
            role_controls.append(role_combo)

            target_combo = QComboBox()
            target_combo.setMinimumContentsLength(28)
            table.setCellWidget(row, 2, target_combo)
            target_controls.append(target_combo)

            note_text = str(candidate.get("reason", ""))
            note = QTableWidgetItem(note_text)
            note.setToolTip(note_text)
            table.setItem(row, 3, note)

        layout.addWidget(table, 1)

        def selected_image_candidates():
            selected = []
            for row, candidate in enumerate(candidates):
                if role_controls[row].currentText() == "Image":
                    selected.append(candidate)
            return selected

        def refresh_targets(*args):
            image_candidates = selected_image_candidates()

            for row, candidate in enumerate(candidates):
                target = target_controls[row]
                previous_token = str(target.currentData() or "")
                role_text = role_controls[row].currentText()

                target.blockSignals(True)
                target.clear()

                if role_text != "Segmentation":
                    target.addItem("—", "")
                    target.setEnabled(False)
                    target.blockSignals(False)
                    continue

                target.setEnabled(True)
                target.addItem("Auto-match compatible image", "auto")

                selected_tokens = []
                for image_candidate in image_candidates:
                    if image_candidate is candidate:
                        continue
                    if not nifti_geometry_matches(candidate, image_candidate):
                        continue
                    image_path = os.path.abspath(str(image_candidate.get("path", "")))
                    token = "selected|" + image_path
                    selected_tokens.append(token)
                    target.addItem(
                        f"{image_candidate.get('filename', os.path.basename(image_path))}  [selected image]",
                        token,
                    )

                loaded_tokens = []
                for signature in loaded_signatures:
                    if not nifti_geometry_matches(candidate, signature):
                        continue
                    uid = str(signature.get("uid", ""))
                    if not uid:
                        continue
                    token = "loaded|" + uid
                    loaded_tokens.append(token)
                    target.addItem(
                        f"{signature.get('label', 'Loaded image')}  [{signature.get('source_type', 'IMAGE')}; loaded]",
                        token,
                    )

                target.addItem("Independent 3D structure", "independent")

                valid_tokens = [
                    str(target.itemData(index) or "") for index in range(target.count())
                ]
                desired = previous_token
                if desired not in valid_tokens:
                    desired = str(candidate.get("open_target_token", "") or "")
                if desired not in valid_tokens:
                    if len(selected_tokens) == 1:
                        desired = selected_tokens[0]
                    elif not selected_tokens and len(loaded_tokens) == 1:
                        desired = loaded_tokens[0]
                    elif (
                        not selected_tokens
                        and not loaded_tokens
                        and int(other_selected_image_count or 0) <= 0
                    ):
                        desired = "independent"
                    else:
                        desired = "auto"

                index = target.findData(desired)
                target.setCurrentIndex(index if index >= 0 else 0)
                target.blockSignals(False)

        for control in role_controls:
            control.currentIndexChanged.connect(refresh_targets)
        refresh_targets()

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel_button = QPushButton("Cancel")
        open_button = QPushButton("Open")
        open_button.setDefault(True)
        buttons.addWidget(cancel_button)
        buttons.addWidget(open_button)
        layout.addLayout(buttons)

        cancel_button.clicked.connect(dialog.reject)

        def accept_plan():
            unresolved = []
            for row, control in enumerate(role_controls):
                if control.currentText() == "Choose...":
                    unresolved.append(
                        str(candidates[row].get("filename", f"row {row + 1}"))
                    )
            if unresolved:
                QMessageBox.information(
                    dialog,
                    "Choose File Roles",
                    "Choose Image, Segmentation, or Ignore for:\n\n• "
                    + "\n• ".join(unresolved),
                )
                return
            dialog.accept()

        open_button.clicked.connect(accept_plan)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None

        reviewed = []
        for row, candidate in enumerate(candidates):
            role_text = role_controls[row].currentText()
            if role_text == "Ignore":
                continue

            updated = dict(candidate)
            updated["role"] = "image" if role_text == "Image" else "segmentation"

            if role_text == "Segmentation":
                token = str(target_controls[row].currentData() or "auto")
                updated["open_target_token"] = token
                if token == "independent":
                    updated["open_target_kind"] = "independent"
                    updated["open_target_value"] = ""
                elif token.startswith("selected|"):
                    updated["open_target_kind"] = "selected"
                    updated["open_target_value"] = token.split("|", 1)[1]
                elif token.startswith("loaded|"):
                    updated["open_target_kind"] = "loaded"
                    updated["open_target_value"] = token.split("|", 1)[1]
                else:
                    updated["open_target_kind"] = "auto"
                    updated["open_target_value"] = ""

            reviewed.append(updated)

        return reviewed

    def choose_matching_reference_for_nifti(self, candidate, signatures):
        """Resolve a segmentation target, honoring the reviewed open plan."""
        matches = [
            signature
            for signature in signatures
            if nifti_geometry_matches(candidate, signature)
        ]
        if not matches:
            return None

        target_kind = str(candidate.get("open_target_kind", "auto") or "auto").lower()
        target_value = str(candidate.get("open_target_value", "") or "")

        if target_kind == "independent":
            return None

        if target_kind == "loaded":
            targets = [m for m in matches if m["uid"] == target_value]
            return targets[0] if len(targets) == 1 else None

        if target_kind == "selected":
            desired_path = os.path.normcase(os.path.abspath(target_value))
            for match in matches:
                source_path = str(match.get("source_path", "") or "")
                if (
                    source_path
                    and os.path.normcase(os.path.abspath(source_path)) == desired_path
                ):
                    return match
            return None

        if len(matches) == 1:
            return matches[0]

        labels = [
            f"{match['label']}  (series {match['uid']})  [{match['source_type']}]"
            for match in matches
        ]
        selected, accepted = QInputDialog.getItem(
            self,
            "Choose Background Image",
            (
                f"{candidate.get('filename', 'Segmentation')} matches more than one loaded image.\n"
                "Choose the background/reference it belongs to:"
            ),
            labels,
            0,
            False,
        )
        if not accepted:
            return None
        try:
            return matches[labels.index(selected)]
        except Exception:
            return None

    def confirm_independent_plan(self):
        dialog = QMessageBox(self)
        dialog.setWindowTitle("No Matching Background Image")
        dialog.setText(
            "The reviewed background could not be resolved. Keep an independent segmentation plan?"
        )
        independent = dialog.addButton(
            "Plan Independently", QMessageBox.ButtonRole.AcceptRole
        )
        skip = dialog.addButton("Skip", QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(skip)
        dialog.exec()
        return dialog.clickedButton() is independent

    def show_series_browser_context_menu(self, position):
        """Show contextual actions for the series underneath the mouse pointer."""
        item = self.series_list.itemAt(position)

        if item is None:
            return

        menu = QMenu(self.series_list)
        details_action = menu.addAction("Series Details…")

        selected_action = menu.exec(self.series_list.viewport().mapToGlobal(position))

        if selected_action == details_action:
            self.show_series_details_dialog(item)

    def format_series_detail_value(self, value, default="—"):
        """Return a compact human-readable representation of DICOM metadata."""
        if value is None:
            return str(default)

        try:
            if isinstance(value, np.ndarray):
                value = value.tolist()
        except Exception:
            pass

        if isinstance(value, (list, tuple)):
            parts = []
            for entry in value:
                text = str(entry).strip()
                if text:
                    parts.append(text)
            return ", ".join(parts) if parts else str(default)

        text = str(value).strip()
        return text if text else str(default)

    def summarize_series_numeric_values(self, values, unit=""):
        """Summarize one DICOM numeric attribute across all readable slices."""
        clean = []

        for value in values:
            try:
                numeric = float(value)
            except Exception:
                continue

            if np.isfinite(numeric):
                clean.append(numeric)

        if not clean:
            return "—"

        minimum = float(np.min(clean))
        maximum = float(np.max(clean))
        suffix = f" {unit}" if str(unit).strip() else ""

        if np.isclose(minimum, maximum, rtol=1.0e-6, atol=1.0e-6):
            return f"{minimum:.4g}{suffix}"

        return f"{minimum:.4g}–{maximum:.4g}{suffix} (range across slices)"

    def build_series_details_text(self, uid):
        """
        Build a shareable technical summary for one browser series.

        Patient name, patient ID, accession number and other direct patient
        identifiers are deliberately omitted so a screenshot/copy is more useful
        for research-method documentation. DICOM geometry is derived from the
        complete series when possible rather than trusting SliceThickness alone.
        """
        uid = str(uid or "")
        source_type = str(self.series_source_types.get(uid, "DICOM")).upper()
        info = dict(self.study.info.get(uid, {}) or {})

        lines = [
            "VoxaView Series Details",
            "=======================",
            "Patient-identifying fields are intentionally omitted.",
            "",
            "GENERAL",
            "-------",
            f"Source type: {source_type}",
            f"Series description: {self.format_series_detail_value(info.get('description'))}",
            f"Series number: {self.format_series_detail_value(info.get('number'))}",
            f"Modality: {self.format_series_detail_value(info.get('modality'))}",
        ]

        if str(info.get("dataset_mode", "")).upper() == "SEGMENTATION_ONLY":
            lines.append("Dataset mode: Segmentation only (no intensity image)")

        if source_type in ("NRRD", "NIFTI"):
            cache = dict(self.study.volumes.get(uid, {}) or {})
            if not cache["physical_grid"]:
                lines.append(
                    "Patient-space geometry unavailable. The values below describe the reader grid."
                )
            volume = cache.get("volume")
            spacing = cache.get("spacing")
            path = str(cache.get("path", "") or "")

            if volume is not None and getattr(volume, "ndim", 0) == 3:
                lines.append(
                    f"Matrix (X × Y × Z): {int(volume.shape[2])} × "
                    f"{int(volume.shape[1])} × {int(volume.shape[0])}"
                )
                lines.append(f"Number of slices: {int(volume.shape[0])}")

            lines.extend(
                [
                    "",
                    "GEOMETRY",
                    "--------",
                ]
            )

            if spacing is not None and len(spacing) >= 3:
                try:
                    sx, sy, sz = (
                        float(spacing[0]),
                        float(spacing[1]),
                        float(spacing[2]),
                    )
                    lines.extend(
                        [
                            f"Voxel spacing X/Y/Z: {sx:.4g} / {sy:.4g} / {sz:.4g} mm",
                            f"Effective z-spacing: {sz:.4g} mm",
                        ]
                    )

                    if volume is not None and getattr(volume, "ndim", 0) == 3:
                        lines.append(
                            "Physical field of view: "
                            f"{float(volume.shape[2]) * sx:.1f} × "
                            f"{float(volume.shape[1]) * sy:.1f} × "
                            f"{float(volume.shape[0]) * sz:.1f} mm"
                        )
                except Exception:
                    lines.append("Voxel spacing X/Y/Z: —")
            else:
                lines.append("Voxel spacing X/Y/Z: —")

            direction = cache.get("direction_matrix")
            if direction is not None:
                try:
                    direction_array = np.asarray(direction, dtype=np.float64)
                    if direction_array.shape == (3, 3):
                        lines.append("Direction matrix (LPS):")
                        for row in direction_array:
                            lines.append(
                                "  "
                                + "  ".join(f"{float(value): .5f}" for value in row)
                            )
                except Exception:
                    pass

            lines.extend(
                [
                    "",
                    "SOURCE",
                    "------",
                    f"File name: {os.path.basename(path) if path else '—'}",
                    f"Value unit: {self.format_series_detail_value(cache.get('value_unit'))}",
                ]
            )

            if source_type == "NIFTI" and cache.get("nifti_affine_ras") is not None:
                try:
                    affine = np.asarray(cache.get("nifti_affine_ras"), dtype=np.float64)
                    if affine.shape == (4, 4):
                        lines.extend(
                            [
                                "",
                                "NIfTI affine (RAS):",
                            ]
                        )
                        for row in affine:
                            lines.append(
                                "  "
                                + "  ".join(f"{float(value): .5f}" for value in row)
                            )
                except Exception:
                    pass

            return "\n".join(lines)

        filepaths = list(self.study.series.get(uid, []) or [])

        if not filepaths:
            lines.extend(
                [
                    "Number of images: 0",
                    "",
                    "No source files are available for this series.",
                ]
            )
            return "\n".join(lines)

        geometry_headers = self.study.headers(uid)
        first_ds = geometry_headers[0]

        def dicom_value(keyword, default="—"):
            return self.format_series_detail_value(
                getattr(first_ds, keyword, None), default=default
            )

        rows = None
        columns = None
        try:
            rows = int(getattr(first_ds, "Rows"))
            columns = int(getattr(first_ds, "Columns"))
        except Exception:
            pass

        lines.extend(
            [
                f"Study description: {dicom_value('StudyDescription')}",
                f"Protocol name: {dicom_value('ProtocolName')}",
                f"Body part examined: {dicom_value('BodyPartExamined')}",
                f"Number of images: {len(geometry_headers)}",
                (
                    f"Matrix (Rows × Columns): {rows} × {columns}"
                    if rows is not None and columns is not None
                    else "Matrix (Rows × Columns): —"
                ),
                "",
                "GEOMETRY",
                "--------",
            ]
        )

        pixel_spacing = getattr(first_ds, "PixelSpacing", None)
        row_spacing = None
        column_spacing = None
        if pixel_spacing is not None:
            try:
                row_spacing = float(pixel_spacing[0])
                column_spacing = float(pixel_spacing[1])
            except Exception:
                row_spacing = None
                column_spacing = None

        if row_spacing is not None and column_spacing is not None:
            lines.append(
                f"Pixel spacing (row × column): {row_spacing:.4g} × "
                f"{column_spacing:.4g} mm"
            )
            if rows is not None and columns is not None:
                lines.append(
                    "In-plane field of view: "
                    f"{float(columns) * column_spacing:.1f} × "
                    f"{float(rows) * row_spacing:.1f} mm "
                    "(width × height)"
                )
        else:
            lines.append("Pixel spacing (row × column): —")

        thickness_values = [
            getattr(ds, "SliceThickness", None)
            for ds in geometry_headers
            if getattr(ds, "SliceThickness", None) is not None
        ]
        between_values = [
            getattr(ds, "SpacingBetweenSlices", None)
            for ds in geometry_headers
            if getattr(ds, "SpacingBetweenSlices", None) is not None
        ]

        lines.append(
            "DICOM SliceThickness: "
            + self.summarize_series_numeric_values(thickness_values, "mm")
        )
        lines.append(
            "DICOM SpacingBetweenSlices: "
            + self.summarize_series_numeric_values(between_values, "mm")
        )

        orientation = getattr(first_ds, "ImageOrientationPatient", None)
        normal = None
        orientation_text = "—"
        plane_text = "—"

        if orientation is None:
            for ds in geometry_headers:
                orientation = getattr(ds, "ImageOrientationPatient", None)
                if orientation is not None:
                    break

        if orientation is not None:
            try:
                orientation_array = np.asarray(
                    [float(value) for value in orientation], dtype=np.float64
                )
                if orientation_array.shape == (6,):
                    row_cosines = orientation_array[:3]
                    column_cosines = orientation_array[3:]
                    normal = np.cross(row_cosines, column_cosines)
                    normal_length = float(np.linalg.norm(normal))
                    if normal_length > 0:
                        normal = normal / normal_length
                        main_axis = int(np.argmax(np.abs(normal)))
                        if float(np.abs(normal[main_axis])) >= 0.90:
                            plane_text = ("Sagittal", "Coronal", "Axial")[main_axis]
                        else:
                            plane_text = "Oblique"
                    orientation_text = ", ".join(
                        f"{float(value):.5f}" for value in orientation_array
                    )
            except Exception:
                normal = None

        lines.append(f"Approximate acquisition plane: {plane_text}")
        lines.append(f"ImageOrientationPatient: {orientation_text}")

        slice_positions = []
        if normal is not None:
            for ds in geometry_headers:
                position = getattr(ds, "ImagePositionPatient", None)
                if position is None:
                    continue
                try:
                    position_vector = np.asarray(
                        [float(value) for value in position], dtype=np.float64
                    )
                    if position_vector.shape == (3,):
                        slice_positions.append(float(np.dot(position_vector, normal)))
                except Exception:
                    continue

        if len(slice_positions) >= 2:
            sorted_positions = np.sort(np.asarray(slice_positions, dtype=np.float64))
            differences = np.abs(np.diff(sorted_positions))
            differences = differences[differences > 1.0e-5]

            if differences.size:
                median_spacing = float(np.median(differences))
                minimum_spacing = float(np.min(differences))
                maximum_spacing = float(np.max(differences))
                tolerance = max(0.01, 0.01 * median_spacing)
                if (maximum_spacing - minimum_spacing) <= tolerance:
                    actual_spacing_text = f"{median_spacing:.4g} mm (uniform)"
                else:
                    actual_spacing_text = (
                        f"median {median_spacing:.4g} mm; "
                        f"range {minimum_spacing:.4g}–{maximum_spacing:.4g} mm"
                    )

                lines.append(
                    "Actual slice spacing from ImagePositionPatient: "
                    + actual_spacing_text
                )
                lines.append(
                    "Position span across stack: "
                    f"{float(sorted_positions[-1] - sorted_positions[0]):.4g} mm"
                )
            else:
                lines.append("Actual slice spacing from ImagePositionPatient: —")
        else:
            lines.append("Actual slice spacing from ImagePositionPatient: —")

        lines.extend(
            [
                "",
                "SCANNER / ACQUISITION",
                "---------------------",
                f"Manufacturer: {dicom_value('Manufacturer')}",
                f"Scanner model: {dicom_value('ManufacturerModelName')}",
                f"Software versions: {dicom_value('SoftwareVersions')}",
                f"Patient position: {dicom_value('PatientPosition')}",
                f"Acquisition type: {dicom_value('AcquisitionType')}",
                f"Scan options: {dicom_value('ScanOptions')}",
                f"kVp: {dicom_value('KVP')}",
                f"Tube current: {dicom_value('XRayTubeCurrent')} mA"
                if dicom_value("XRayTubeCurrent") != "—"
                else "Tube current: —",
                f"Exposure time: {dicom_value('ExposureTime')} ms"
                if dicom_value("ExposureTime") != "—"
                else "Exposure time: —",
                f"Exposure: {dicom_value('Exposure')} mAs"
                if dicom_value("Exposure") != "—"
                else "Exposure: —",
                f"CTDIvol: {dicom_value('CTDIvol')} mGy"
                if dicom_value("CTDIvol") != "—"
                else "CTDIvol: —",
                f"Revolution time: {dicom_value('RevolutionTime')} s"
                if dicom_value("RevolutionTime") != "—"
                else "Revolution time: —",
                f"Spiral pitch factor: {dicom_value('SpiralPitchFactor')}",
                f"Gantry/detector tilt: {dicom_value('GantryDetectorTilt')}°"
                if dicom_value("GantryDetectorTilt") != "—"
                else "Gantry/detector tilt: —",
                "",
                "RECONSTRUCTION / PIXEL DATA",
                "---------------------------",
                f"Convolution kernel: {dicom_value('ConvolutionKernel')}",
                f"Reconstruction algorithm: {dicom_value('ReconstructionAlgorithm')}",
                f"Reconstruction diameter: {dicom_value('ReconstructionDiameter')} mm"
                if dicom_value("ReconstructionDiameter") != "—"
                else "Reconstruction diameter: —",
                f"Image type: {dicom_value('ImageType')}",
                f"Photometric interpretation: {dicom_value('PhotometricInterpretation')}",
                f"Bits stored: {dicom_value('BitsStored')}",
                "Rescale slope: "
                + self.summarize_series_numeric_values(
                    [getattr(h, "RescaleSlope", None) for h in geometry_headers], ""
                ),
                "Rescale intercept: "
                + self.summarize_series_numeric_values(
                    [getattr(h, "RescaleIntercept", None) for h in geometry_headers], ""
                ),
                "",
                "CONTRAST METADATA",
                "-----------------",
                f"Contrast agent: {dicom_value('ContrastBolusAgent')}",
                f"Contrast route: {dicom_value('ContrastBolusRoute')}",
                f"Contrast volume: {dicom_value('ContrastBolusVolume')} mL"
                if dicom_value("ContrastBolusVolume") != "—"
                else "Contrast volume: —",
                "",
                "NOTES",
                "-----",
                "• 'Actual slice spacing' is derived geometrically from ImagePositionPatient and ImageOrientationPatient.",
                "• DICOM SliceThickness describes nominal reconstructed slice thickness and may differ from inter-slice spacing.",
                "• Missing contrast tags do not by themselves prove that a scan is non-contrast.",
                "• Values describe this series only; they should not be generalized to an entire training cohort.",
            ]
        )

        return "\n".join(lines)

    def show_series_details_dialog(self, item):
        """Display acquisition and geometry metadata for a browser series."""
        if item is None:
            return

        uid = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if not uid:
            return

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            details_text = self.build_series_details_text(uid)
        except Exception:
            QMessageBox.warning(
                self,
                "Series Details",
                "Could not read the technical details for this series.\n\n"
                "Reopen the source data and try again.",
            )
            return
        finally:
            try:
                QApplication.restoreOverrideCursor()
            except Exception:
                pass

        dialog = QDialog(self)
        dialog.setWindowTitle("Series Details")
        dialog.resize(760, 680)

        layout = QVBoxLayout(dialog)
        heading = QLabel("Technical and acquisition metadata for the selected series")
        heading.setStyleSheet("font-weight: 600;")
        layout.addWidget(heading)

        privacy_hint = QLabel(
            "Direct patient fields are omitted. Review free-text fields and filenames "
            "before sharing the summary."
        )
        privacy_hint.setWordWrap(True)
        layout.addWidget(privacy_hint)

        details_box = QPlainTextEdit()
        details_box.setReadOnly(True)
        details_box.setPlainText(details_text)
        try:
            details_box.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        except Exception:
            pass
        layout.addWidget(details_box, 1)

        button_row = QHBoxLayout()
        copy_button = QPushButton("Copy Details")
        copy_button.setToolTip("Copy the displayed series summary to the clipboard.")
        close_button = QPushButton("Close")
        close_button.setDefault(True)

        def copy_details():
            QApplication.clipboard().setText(details_text)
            copy_button.setText("Copied")
            QTimer.singleShot(
                1200, copy_button, lambda: copy_button.setText("Copy Details")
            )

        copy_button.clicked.connect(copy_details)
        close_button.clicked.connect(dialog.accept)
        button_row.addStretch(1)
        button_row.addWidget(copy_button)
        button_row.addWidget(close_button)
        layout.addLayout(button_row)

        dialog.exec()
