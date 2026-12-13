"""Disk, analytical geometry and real Qt dialog checks for unified scalar intake."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import nibabel as nib
import numpy as np
import pydicom
import SimpleITK as sitk
from pydicom.uid import RLELossless

from fixtures.generate_scalar_fixture import generate, group
from voxaview.app.diagnostics import DiagnosticLog
from voxaview.app.main_window import Workstation
from voxaview.app.qt import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSettings,
    QTableWidget,
    QTimer,
)
from voxaview.app.session import LocalAuthManager
from voxaview.data.local_io import discover, IntakeError, patient_position
from voxaview.data.nifti import inspect_nifti_file, nifti_geometry_matches
from voxaview.data.series import classify, reference_signatures
from voxaview.data.volumes import load_volume
from voxaview.viewer.axial import Nav2AxialEngine


class ScalarFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = generate(tmp.name)

    def test_enhanced_native_order_frame_calibration_voi_and_patient_points(self):
        study = next(iter(discover([self.root / "enhanced.dcm"]).values()))
        uid = next(iter(study.series))
        self.assertEqual(study.count(uid), 3)
        engine = Nav2AxialEngine()
        for i in range(3):
            frame = study.read_frame(engine, 0, i)
            np.testing.assert_array_equal(
                frame.image,
                np.arange(30).reshape(5, 6) * (i + 1) + i * 30 * (i + 1) - 50,
            )
            np.testing.assert_array_equal(
                patient_position(frame.dataset, 2, 4), [14, 24, 36 - 3 * i]
            )
            self.assertEqual(
                (frame.window_center, frame.window_width), (10 * i, 100 + i)
            )
        (signature,) = reference_signatures({0: study})
        np.testing.assert_array_equal(
            signature["affine"] @ [4, 2, 2, 1], [-14, -24, 30, 1]
        )

    def test_shared_transform_optional_per_frame_and_rle_lossless(self):
        path = self.root / "enhanced.dcm"
        ds = pydicom.dcmread(path)
        for g in ds.PerFrameFunctionalGroupsSequence:
            del g.PixelValueTransformationSequence
        ds.SharedFunctionalGroupsSequence[0].PixelValueTransformationSequence = [
            group(RescaleSlope=2, RescaleIntercept=-13, RescaleType="HU")
        ]
        ds.compress(RLELossless, generate_instance_uid=False)
        ds.save_as(path, enforce_file_format=True)
        study = next(iter(discover([path]).values()))
        self.assertEqual(study.read_frame(Nav2AxialEngine(), 0, 2).image[0, 0], 107)

    def test_invalid_multiframe_geometry_and_nonlinear_calibration(self):
        path = self.root / "enhanced.dcm"
        for defect in ("position", "inconsistent", "count", "nonlinear", "slope"):
            with self.subTest(defect=defect):
                ds = pydicom.dcmread(path)
                frame = ds.PerFrameFunctionalGroupsSequence[-1]
                if defect == "position":
                    del frame.PlanePositionSequence
                elif defect == "inconsistent":
                    frame.PixelMeasuresSequence = [group(PixelSpacing=[3, 5])]
                elif defect == "count":
                    ds.PerFrameFunctionalGroupsSequence.pop()
                elif defect == "nonlinear":
                    frame.RealWorldValueMappingSequence = [group()]
                else:
                    frame.PixelValueTransformationSequence[0].RescaleSlope = 0
                bad = self.root / "bad.dcm"
                ds.save_as(bad, enforce_file_format=True)
                with self.assertRaises(IntakeError):
                    discover([bad])

    def test_gzip_nifti_nrrd_and_detached_grid_values_identity_and_units(self):
        files = ("reference.nii.gz", "scalar.nrrd", "detached.nhdr")
        grids = []
        for name in files:
            path = self.root / name
            key, study = load_volume(path)
            uid = next(iter(study.series))
            self.assertEqual(list(load_volume(path)[1].series), [uid])
            (sig,) = reference_signatures({key: study})
            grids.append(sig)
            self.assertEqual(sig["shape"], (4, 5, 3))
            for i in range(3):
                frame = study.read_frame(Nav2AxialEngine(), 0, i)
                raw = np.arange(60).reshape(4, 5, 3) / 4 - 4.5
                np.testing.assert_array_equal(frame.image, raw[:, :, i].T)
                self.assertEqual(frame.image.dtype, np.float32)
                np.testing.assert_allclose(
                    patient_position(frame.dataset, 2, 1),
                    [-6, -21, 30 - 3 * i],
                    atol=1e-10,
                )
                self.assertEqual(
                    frame.dataset.RescaleType,
                    "HU" if name.endswith(".gz") else "relative",
                )
        self.assertEqual(len({s["uid"] for s in grids}), 3)
        self.assertTrue(all(nifti_geometry_matches(grids[0], g) for g in grids))

    def test_nifti_proxy_scaling_oblique_shear_4d_and_nonfinite(self):
        path = self.root / "scaled.nii"
        affine = np.eye(4)
        affine[:3, :3] = [[2, 0, 0], [0, 2.4, -2.4], [0, 1.8, 3.2]]
        xyz = np.arange(60, dtype=np.int16).reshape(4, 5, 3)
        image = nib.Nifti1Image(xyz, affine)
        image.header.set_slope_inter(2.0, -100.0)
        nib.save(image, path)
        _, study = load_volume(path)
        frame = study.read_frame(Nav2AxialEngine(), 0, 2)
        np.testing.assert_array_equal(frame.image, xyz[:, :, 2].T * 2.0 - 100.0)
        np.testing.assert_allclose(
            patient_position(frame.dataset, 3, 1), [-2, -2.4, 11.8], atol=1e-6
        )
        affine[0, 1] = 2.0
        nib.save(nib.Nifti1Image(xyz, affine), path)
        with self.assertRaisesRegex(IntakeError, "shear"):
            load_volume(path)
        for data in (np.zeros((2, 2, 2, 2)), np.full((2, 2, 2), np.nan)):
            nib.save(nib.Nifti1Image(data, np.eye(4)), path)
            with self.assertRaises(ValueError):
                inspect_nifti_file(path)
        good = {"shape": (2, 2, 2), "affine": np.eye(4)}
        for wrong in (
            {"shape": (3, 2, 2), "affine": np.eye(4)},
            {**good, "affine": np.ones((4, 4)) * np.nan},
            {**good, "affine": np.diag([-1, 1, 1, 1])},
        ):
            self.assertFalse(nifti_geometry_matches(good, wrong))

    def test_recursive_discovery_role_inference_and_missing_detached_data(self):
        dicom, nrrd, candidates, ignored = classify(
            [self.root, self.root / "reference.nii.gz"]
        )
        self.assertEqual((len(dicom), len(nrrd), ignored), (16, 2, 1))
        self.assertEqual(
            {c["filename"]: c["role"] for c in candidates},
            {
                "reference.nii.gz": "image",
                "reference_mask.nii": "segmentation",
                "review.nii": "ambiguous",
            },
        )
        (self.root / "detached.raw").unlink()
        with self.assertRaises(RuntimeError):
            load_volume(self.root / "detached.nhdr")

    def test_optional_jpeg2000_lossless_reader_or_actionable_missing_codec(self):
        import base64
        from pydicom.encaps import encapsulate
        from pydicom.pixels import get_decoder
        from pydicom.uid import JPEG2000Lossless

        # Raw lossless JPEG 2000 codestream for the 8x8 ramp 0..63.
        compressed = base64.b64decode(
            "/0//UQApAAAAAAAIAAAACAAAAAAAAAAAAAAACAAAAAgAAAAAAAAAAAABBwEB/1IADAAAAAEAAwQE"
            "AAH/XAANQEBISFBISFBISFD/ZAAlAAFDcmVhdGVkIGJ5IE9wZW5KUEVHIHZlcnNpb24gMi41LjT/"
            "kAAKAAAAAAA0AAH/k8+0CAg/wHwgw+oCAAMEP8A6HB84MAz/fws9h8ARQPkBgCIXA3/n/9k="
        )
        path = self.root / "jpeg2000.dcm"
        ds = pydicom.dcmread(next((self.root / "classic").rglob("*.dcm")))
        ds.Rows = ds.Columns = 8
        ds.BitsStored = ds.BitsAllocated = 8
        ds.HighBit, ds.PixelRepresentation = 7, 0
        ds.file_meta.TransferSyntaxUID = JPEG2000Lossless
        ds.PixelData = encapsulate([compressed])
        ds["PixelData"].is_undefined_length = True
        ds.save_as(path, enforce_file_format=True)
        if not get_decoder(JPEG2000Lossless).is_available:
            with self.assertRaisesRegex(
                IntakeError, "requires an installed pydicom decoder"
            ):
                discover([path])
            return
        study = next(iter(discover([path]).values()))
        plane = study.read_frame(Nav2AxialEngine(), 0, 0)
        np.testing.assert_array_equal(plane.image, np.arange(64).reshape(8, 8) * 2 - 50)

    def test_missing_nifti_patient_space_is_never_an_attachment_target(self):
        path = self.root / "no_registration.nii"
        img = nib.Nifti1Image(np.arange(60, dtype=np.int16).reshape(4, 5, 3), None)
        nib.save(img, path)
        key, study = load_volume(path)
        self.assertEqual(reference_signatures({key: study}), [])
        metadata = inspect_nifti_file(path)
        self.assertFalse(nifti_geometry_matches(metadata, metadata))

    def test_nrrd_without_anatomical_space_and_explicit_nonmillimetre_units(self):
        header = self.root / "detached.nhdr"
        text = header.read_text()
        header.write_text(text.replace("space origin: (-10,-20,30)\n", ""))
        key, study = load_volume(header)
        self.assertEqual(reference_signatures({key: study}), [])
        header.write_text(
            text.replace("space origin:", 'space units: "cm" "cm" "cm"\nspace origin:')
        )
        with self.assertRaisesRegex(ValueError, "millimetre"):
            load_volume(header)

    def test_irregular_dicom_stack_is_viewable_but_has_no_regular_target_grid(self):
        paths = sorted((self.root / "classic/study-1/series-1").glob("*.dcm"))
        ds = pydicom.dcmread(paths[0])
        ds.ImagePositionPatient[2] += 0.6
        ds.save_as(paths[0], enforce_file_format=True)
        studies = discover(paths)
        self.assertEqual(reference_signatures(studies), [])
        study = next(iter(studies.values()))
        self.assertEqual(study.count(next(iter(study.series))), 5)


class ScalarWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tmp = Path(tmp.name)
        self.root = generate(tmp / "fixtures")
        self.window = Workstation(
            LocalAuthManager(tmp / "auth"),
            "Fixture",
            DiagnosticLog(tmp / "logs"),
            QSettings(str(tmp / "settings.ini"), QSettings.Format.IniFormat),
        )
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self.close_window)

    def close_window(self):
        with patch.object(self.window, "confirm_discard_plans", return_value=True):
            self.window.close()

    def drive_dialog(self, interact):
        # Propagate assertions from the nested Qt event loop into unittest.
        def callback():
            dialog = self.app.activeModalWidget()
            try:
                interact(dialog)
            except Exception as error:
                self.dialog_errors.append(error)
                if dialog:
                    dialog.reject()

        self.dialog_errors = []
        QTimer.singleShot(0, callback)

    def check_dialog(self):
        if self.dialog_errors:
            raise self.dialog_errors[0]

    def test_role_table_target_choices_ignore_and_cancel(self):
        w = self.window
        paths = [
            self.root / "reference.nii.gz",
            self.root / "reference_mask.nii",
            self.root / "review.nii",
        ]

        def review(dialog):
            table = dialog.findChild(QTableWidget)
            self.assertEqual(table.cellWidget(2, 1).currentText(), "Choose...")
            table.cellWidget(2, 1).setCurrentText("Ignore")
            self.assertEqual(
                table.cellWidget(1, 2).currentData(), "selected|" + str(paths[0])
            )
            next(
                b for b in dialog.findChildren(QPushButton) if b.text() == "Open"
            ).click()

        self.drive_dialog(review)
        with patch.object(
            QFileDialog, "getOpenFileNames", return_value=([str(p) for p in paths], "")
        ):
            opened = w.open_files()
        self.check_dialog()
        self.assertTrue(opened)
        self.assertEqual(w.role_plans[str(paths[1])], (w.study_key, w.frame.series_uid))
        self.assertEqual(len(w.studies), 1)
        self.assertIn("3 slices", w.series_list.item(0).toolTip())
        self.assertFalse(w.series_list.item(0).icon().isNull())
        before = w.frame
        self.drive_dialog(lambda d: d.reject())
        self.assertFalse(w.open_paths(paths, mode="add"))
        self.check_dialog()
        self.assertIs(w.frame, before)
        self.drive_dialog(lambda d: d.reject())
        self.assertFalse(w.open_paths([self.root / "enhanced.dcm"], mode=None))
        self.check_dialog()
        self.assertIs(w.frame, before)
        self.assertTrue(w.plans_action.isEnabled())

    def test_independent_plan_without_image_and_guard_cancel_or_discard(self):
        w = self.window
        mask = self.root / "reference_mask.nii"
        self.drive_dialog(lambda d: d.accept())
        self.assertTrue(w.open_paths([mask]))
        self.check_dialog()
        self.assertEqual(w.role_plans[str(mask)], "Independent")
        self.assertIsNone(w.frame)
        with patch.object(
            QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel
        ):
            self.assertFalse(w.open_paths([self.root / "scalar.nrrd"]))
            self.assertFalse(w.close())
        self.assertIn(str(mask), w.role_plans)
        with patch.object(
            QMessageBox, "question", return_value=QMessageBox.StandardButton.Discard
        ):
            self.assertTrue(w.open_paths([self.root / "scalar.nrrd"]))
        self.assertFalse(w.role_plans)

    def test_mixed_intake_target_specificity_ambiguous_match_and_mismatch(self):
        w = self.window
        base = self.root / "scalar.nrrd"
        self.assertTrue(
            w.open_paths(
                [base, self.root / "detached.nhdr", self.root / "enhanced.dcm"]
            )
        )
        sigs = w.collect_loaded_reference_signatures()
        mask = inspect_nifti_file(self.root / "reference_mask.nii")
        with patch.object(
            QInputDialog, "getItem", side_effect=lambda *a: (a[3][1], True)
        ) as choose:
            result = w.choose_matching_reference_for_nifti(mask, sigs)
        self.assertEqual(result["source_path"], str(self.root / "detached.nhdr"))
        choose.assert_called_once()
        bad = dict(
            mask,
            open_target_kind="selected",
            open_target_value=str(self.root / "enhanced.dcm"),
        )
        self.assertIsNone(w.choose_matching_reference_for_nifti(bad, sigs))
        shifted = dict(mask, affine=np.array(mask["affine"]))
        shifted["affine"][0, 3] += 5
        self.assertIsNone(w.choose_matching_reference_for_nifti(shifted, sigs))

    def test_right_clicked_series_details_copy_and_frame_specific_window(self):
        w = self.window
        self.assertTrue(w.open_paths([self.root / "enhanced.dcm"]))
        w.slice_slider.setValue(2)
        self.assertEqual(w.window_level(), (102.0, 20.0))

        def copy(dialog):
            text = dialog.findChild(QPlainTextEdit).toPlainText()
            self.assertIn("Number of images: 3", text)
            self.assertIn(
                "Actual slice spacing from ImagePositionPatient: 3 mm (uniform)", text
            )
            self.assertNotIn("SYNTHETIC-", text)
            next(
                b
                for b in dialog.findChildren(QPushButton)
                if b.text() == "Copy Details"
            ).click()
            self.assertEqual(self.app.clipboard().text(), text)
            dialog.accept()

        self.drive_dialog(copy)
        w.show_series_details_dialog(w.series_list.item(0))
        self.check_dialog()
        self.assertTrue(w.open_paths([self.root / "detached.nhdr"], mode="add"))
        text = w.build_series_details_text(w.frame.series_uid)
        self.assertIn("Direction matrix (LPS)", text)
        self.assertIn("Value unit: relative", text)
        self.assertIn("4 × 5 × 3", text)

    def test_append_order_context_duplicate_and_failed_replace(self):
        w = self.window
        folder = self.root / "classic/study-1/series-1"
        self.assertTrue(w.open_paths([folder / "fifth.dcm", folder / "fourth.dcm"]))
        w.slice_slider.setValue(1)
        before = str(w.frame.dataset.SOPInstanceUID)
        w.set_window_level(722.0, -33.0)
        w.zoom_active_image()
        zoom = w.image_widget.zoom_factor
        self.assertTrue(w.open_paths([folder], mode="add"))
        self.assertEqual(str(w.frame.dataset.SOPInstanceUID), before)
        self.assertEqual(w.slice_slider.value(), 3)
        self.assertEqual(w.window_level(), (722.0, -33.0))
        self.assertTrue(w.open_paths([folder], mode="add"))
        self.assertEqual(w.slice_slider.maximum(), 4)
        self.assertTrue(w.open_paths([self.root / "scalar.nrrd"], mode="add"))
        self.assertEqual(len(w.studies), 2)
        w.study_combo.setCurrentIndex(0)
        self.assertEqual(
            (w.slice_slider.value(), w.window_level(), w.image_widget.zoom_factor),
            (3, (722.0, -33.0), zoom),
        )
        active = w.frame
        (self.root / "detached.raw").unlink()
        with patch.object(QMessageBox, "warning") as warn:
            self.assertFalse(w.open_paths([self.root / "detached.nhdr"]))
            warn.assert_called_once()
        self.assertIs(w.frame, active)

    def test_blank_middle_slice_draws_placeholder_and_keeps_real_volume(self):
        w = self.window
        path = self.root / "blank-middle.nrrd"
        source = sitk.ReadImage(str(self.root / "scalar.nrrd"))
        voxels = sitk.GetArrayFromImage(source)
        voxels[1] = np.nan
        image = sitk.GetImageFromArray(voxels)
        image.CopyInformation(source)
        sitk.WriteImage(image, str(path))
        with patch.object(
            w,
            "create_series_placeholder_thumbnail",
            wraps=w.create_series_placeholder_thumbnail,
        ) as placeholder:
            self.assertTrue(w.open_paths([path]))
            placeholder.assert_called_once_with("NRRD", target_size=128)
        self.assertFalse(w.series_list.item(0).icon().isNull())
        self.assertIn("3 slices", w.series_list.item(0).toolTip())
        np.testing.assert_array_equal(w.frame.image, voxels[0])
        w.slice_slider.setValue(2)
        np.testing.assert_array_equal(w.frame.image, voxels[2])

    def test_changed_duplicate_nrrd_never_overwrites_existing_payload(self):
        path = self.root / "scalar.nrrd"
        w = self.window
        self.assertTrue(w.open_paths([path]))
        frame = w.frame
        source = sitk.ReadImage(str(path))
        sitk.WriteImage(source + 3, str(path))
        with patch.object(QMessageBox, "warning"):
            self.assertFalse(w.open_paths([path], mode="add"))
        self.assertIs(w.frame, frame)
