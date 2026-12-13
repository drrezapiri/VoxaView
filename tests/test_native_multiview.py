"""Exercise native layout and display through the real workstation and Qt widgets."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pydicom
from pydicom.uid import PositronEmissionTomographyImageStorage
from PySide6.QtCore import QMimeData, QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QDropEvent, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog
import SimpleITK as sitk

from fixtures.generate_dicom_fixture import generate
from voxaview.app.diagnostics import DiagnosticLog
from voxaview.app.main_window import Workstation
from voxaview.app.session import LocalAuthManager, VoxaViewAuthDialog


def make_pet(folder):
    for path in folder.glob("*.dcm"):
        ds = pydicom.dcmread(path)
        ds.SOPClassUID = ds.file_meta.MediaStorageSOPClassUID = (
            PositronEmissionTomographyImageStorage
        )
        ds.Modality, ds.Units, ds.RescaleType = "PT", "BQML", "US"
        ds.RescaleSlope, ds.RescaleIntercept = 1.5, 0
        ds.PhotometricInterpretation = "MONOCHROME2"
        pixels = np.arange(ds.Rows * ds.Columns).reshape(ds.Rows, ds.Columns) % 100
        ds.PixelData = pixels.astype("<i2").tobytes()
        ds.save_as(path, enforce_file_format=True)


class BrowserDrop(QDropEvent):
    """Qt sets the source during a desktop drag. Supply the actual browser in offscreen tests."""

    def __init__(self, source, mime):
        super().__init__(
            QPointF(15, 15),
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        self.browser = source

    def source(self):
        return self.browser


class MultiviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.files = generate(self.root / "dicom")
        make_pet(self.files / "study-1/series-2")
        self.settings = QSettings(
            str(self.root / "prefs.ini"), QSettings.Format.IniFormat
        )
        self.win = Workstation(
            LocalAuthManager(self.root / "Auth"),
            "Tester",
            DiagnosticLog(self.root / "Logs"),
            self.settings,
        )
        self.win.show()
        self.addCleanup(self.win.close)
        self.assertTrue(self.win.open_paths([self.files]))
        self.app.processEvents()

    def layout(self, count):
        w = self.win
        if not w.viewport_collage_button.isChecked():
            w.viewport_collage_button.click()
        w.viewport_layout_combo.setCurrentIndex(w.viewport_layout_combo.findData(count))
        self.app.processEvents()

    def click(self, cell):
        widget = self.win.viewports[cell]
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton, pos=widget.rect().center())

    def assign(self, cell, row):
        self.click(cell)
        listing = self.win.series_list
        QTest.mouseClick(
            listing.viewport(),
            Qt.MouseButton.LeftButton,
            pos=listing.visualItemRect(listing.item(row)).center(),
        )

    def wheel(self, cell, delta, modifier=Qt.KeyboardModifier.NoModifier, pixel=False):
        widget = self.win.viewports[cell]
        pos = QPointF(widget.rect().center())
        move = QPoint(0, delta)
        event = QWheelEvent(
            pos,
            QPointF(widget.mapToGlobal(pos.toPoint())),
            move if pixel else QPoint(),
            QPoint() if pixel else move,
            Qt.MouseButton.NoButton,
            modifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        self.app.sendEvent(widget, event)
        self.assertTrue(event.isAccepted())

    def test_splitter_topologies_resize_maximize_and_single(self):
        w = self.win
        self.assertEqual(w.collage_layout_count, 1)
        self.layout(2)
        self.assertEqual(w.active_cell, 0)
        self.assertIsNone(w.viewports[1].native_frame)
        self.layout(3)
        self.assertEqual(w.active_cell, 2)
        h, v = w.collage_layout_splitters
        self.assertEqual(
            (h.orientation(), v.orientation()), (Qt.Horizontal, Qt.Vertical)
        )
        self.assertIs(h.widget(0), w.viewport_frames[0])
        self.assertIs(h.widget(1), v)
        self.assertIs(v.widget(1), w.viewport_frames[2])
        h.setSizes([200, 400])
        sizes = h.sizes()
        self.assign(2, 1)
        self.assertEqual(w.frame.modality, "PT")
        widget = w.image_widget
        QTest.mouseDClick(widget, Qt.LeftButton)
        self.app.processEvents()
        self.assertEqual(w.maximized_cell, 2)
        self.assertTrue(all(frame.isHidden() for frame in w.viewport_frames[:2]))
        QTest.mouseDClick(widget, Qt.LeftButton)
        self.app.processEvents()
        self.assertIsNone(w.maximized_cell)
        np.testing.assert_allclose(w.collage_layout_splitters[0].sizes(), sizes, atol=2)
        self.layout(4)
        top, upper, lower = w.collage_layout_splitters
        self.assertEqual(
            [x.orientation() for x in (top, upper, lower)],
            [Qt.Vertical, Qt.Horizontal, Qt.Horizontal],
        )
        self.assertIs(upper.widget(1), w.viewport_frames[1])
        self.assertIs(lower.widget(0), w.viewport_frames[2])
        self.click(2)
        w.viewport_collage_button.click()
        self.assertIs(w.image_widget, widget)
        self.assertEqual((w.active_cell, w.frame.modality), (0, "PT"))
        self.layout(4)
        self.assertEqual(w.viewports[2].native_frame.modality, "CT")
        self.assertEqual(w.navigation.cell(2).series_index, 0)

    def test_background_wheel_focus_keyboard_bounds_and_zoom(self):
        w = self.win
        self.layout(2)
        self.assign(1, 0)
        self.click(0)
        self.wheel(1, -3, pixel=True)
        self.wheel(1, -120)
        self.assertEqual(
            (w.active_cell, w.slice_slider.value(), w.navigation.cell(1).slice_index),
            (0, 0, 2),
        )
        self.wheel(1, 120, Qt.ControlModifier)
        self.assertEqual([x.zoom_factor for x in w.viewports], [1.0, 1.0])
        QTest.keyClick(w.image_widget, Qt.Key_PageDown)
        self.assertEqual(w.slice_slider.value(), 1)
        self.click(1)
        self.assertEqual(w.slice_slider.value(), 2)
        self.wheel(1, 120, Qt.ControlModifier)
        self.assertEqual(w.image_widget.zoom_factor, 1.2)
        for _ in range(7):
            self.wheel(1, -120)
        self.assertEqual(w.slice_slider.value(), 4)
        self.assertEqual(w.navigation.cell(0).slice_index, 1)
        QTest.keyClick(w.image_widget, Qt.Key_R)
        self.assertEqual(w.image_widget.zoom_factor, 1.0)
        self.layout(3)
        self.assertFalse(w.slice_slider.isEnabled())
        self.wheel(2, -120)
        QTest.keyClick(w.image_widget, Qt.Key_Plus)
        self.assertFalse(w.navigation.cell(2).assigned)
        self.assertEqual(w.image_widget.zoom_factor, 1.0)

    def test_drop_assigns_only_receiver_even_when_start_row_changes(self):
        w = self.win
        self.layout(2)
        listing = w.series_list
        initial = w.frame
        position = listing.visualItemRect(listing.item(1)).center()
        QTest.mousePress(listing.viewport(), Qt.LeftButton, pos=position)
        self.assertIs(w.frame, initial)
        mime = QMimeData()
        mime.setData(listing.MIME_TYPE, b"1")
        target = w.viewports[1]
        bad = BrowserDrop(target, mime)
        target.dropEvent(bad)
        self.assertFalse(bad.isAccepted())
        event = BrowserDrop(listing, mime)
        target.dropEvent(event)
        self.assertTrue(event.isAccepted())
        self.assertEqual((w.active_cell, w.frame.modality), (1, "PT"))
        self.assertIs(w.viewports[0].native_frame, initial)
        QTest.mouseRelease(listing.viewport(), Qt.LeftButton, pos=position)

    def test_ct_presets_and_transforms_survive_layout_switch(self):
        w = self.win
        self.layout(2)
        ct = w.viewports[0]
        raw = ct.native_frame.image.copy()
        for name, value in w.presets.items():
            w.viewport_window_combo.setCurrentText(name)
            self.assertEqual(w.window_level(), value)
        for name, value in (
            ("Lung", (1500, -600)),
            ("Mediastinum", (350, 40)),
            ("Bone", (2000, 300)),
        ):
            w.preset_actions[name].trigger()
            self.assertEqual(w.window_level(), value)
        for button, expected in (
            (w.hemorrhage_button, (80, 40)),
            (w.vascular_liver_button, (350, 50)),
        ):
            button.click()
            self.assertEqual(w.window_level(), expected)
        pt = ct.rect().center()
        QTest.mousePress(ct, Qt.LeftButton, pos=pt)
        QTest.mouseMove(ct, pt + QPoint(8, 3))
        QTest.mouseRelease(ct, Qt.LeftButton, pos=pt + QPoint(8, 3))
        self.assertEqual(w.window_level(), (366.0, 44.0))
        QTest.mousePress(ct, Qt.MiddleButton, pos=pt)
        QTest.mouseMove(ct, pt + QPoint(10, -5))
        QTest.mouseRelease(ct, Qt.MiddleButton, pos=pt + QPoint(10, -5))
        self.assertEqual(ct.pan_offset, QPoint(10, -5))
        self.assign(1, 0)
        self.assertEqual(w.window_level(), (400.0, 0.0))
        self.assertEqual(w.image_widget.pan_offset, QPoint())
        self.click(0)
        self.assertEqual(w.window_level(), (366.0, 44.0))
        np.testing.assert_array_equal(raw, w.frame.image)
        _, _, width, height, _, _ = ct.get_display_geometry()
        self.assertAlmostEqual(width / height, 2 / 3, delta=0.015)
        w.viewport_reset_button.click()
        self.assertEqual(ct.pan_offset, QPoint())

    def test_pet_palette_calibration_rgb_auto_and_dicom_units(self):
        w = self.win
        self.layout(2)
        self.assign(1, 1)
        image = w.frame.image.copy()
        self.assertEqual(image[0, 50], 75.0)
        self.assertTrue(w.viewport_pet_controls_container.isVisible())
        self.assertTrue(w.viewport_window_combo.isHidden())
        self.assertEqual(w.view_palette.pet_unit_label.text(), "Unit: BQML")
        w.viewport_pet_min_spin.setValue(5.0)
        w.view_palette.pet_max_spin.setValue(145.0)
        self.assertEqual(w.window_level(), (140.0, 75.0))
        self.assertEqual(w.viewport_pet_max_spin.value(), 145.0)
        self.assertEqual(w.view_palette.pet_min_spin.value(), 5.0)
        for name, rgb in (
            ("Hot", (255, 129, 0)),
            ("Rainbow", (129, 255, 125)),
            ("Viridis", (33, 145, 140)),
            ("Green", (128, 128, 128)),
            ("Magenta", (128, 128, 128)),
            ("Grayscale", (128, 128, 128)),
        ):
            w.viewport_pet_colormap_combo.setCurrentText(name)
            color = w.image_widget.pixmap.toImage().pixelColor(50, 0).getRgb()[:3]
            self.assertEqual(color, rgb)
            self.assertEqual(w.view_palette.pet_colormap_combo.currentText(), name)
        w.view_palette.pet_colormap_combo.setCurrentText("Viridis")
        w.viewport_pet_min_spin.setValue(146.0)
        self.assertEqual(w.viewport_pet_min_spin.value(), 5.0)
        self.assertEqual(w.window_level(), (140.0, 75.0))
        w.viewport_pet_auto_button.click()
        self.assertEqual(w.navigation.cell(1).pet_min, 0)
        self.assertAlmostEqual(w.navigation.cell(1).pet_max, np.percentile(image, 99))
        np.testing.assert_array_equal(image, w.frame.image)
        w.show_pixel_value(QPointF(50, 0), 1)
        self.assertIn("75 BQML", w.status_pixel_label.text())
        ds = w.frame.dataset
        ds.Units = "GML"
        self.assertEqual(w.value_unit(w.frame), "GML")
        del ds.Units
        ds.RescaleType = "SUV"
        self.assertEqual(w.value_unit(w.frame), "SUV")
        del ds.RescaleType
        self.assertEqual(w.value_unit(w.frame), "Value")
        self.click(0)
        self.assertTrue(w.viewport_pet_controls_container.isHidden())
        self.assertEqual(w.window_level(), (400.0, 0.0))
        self.click(1)
        self.assertEqual(w.viewport_pet_colormap_combo.currentText(), "Viridis")

    def test_study_selection_and_snapshot_restore_are_independent(self):
        w = self.win
        self.layout(3)
        self.assign(2, 1)
        w.viewport_pet_colormap_combo.setCurrentText("Rainbow")
        w.apply_pet_range(1, 20)
        self.wheel(2, -120)
        self.wheel(2, 120, Qt.ControlModifier)
        self.click(1)
        w.study_combo.setCurrentIndex(1)
        key = w.study_key
        self.wheel(1, -120)
        self.click(2)
        self.assertNotEqual(w.study_key, key)
        w.toggle_collage_viewport_maximized(w.image_widget)
        snap = w.snapshot_viewports()
        w.clear_cells()
        self.assertTrue(w.restore_viewports(snap))
        self.assertEqual(
            (w.active_cell, w.maximized_cell, w.frame.modality), (2, 2, "PT")
        )
        self.assertEqual((w.slice_slider.value(), w.image_widget.zoom_factor), (1, 1.2))
        self.assertEqual(w.window_level(), (19, 10.5))
        self.assertEqual(w.viewport_pet_colormap_combo.currentText(), "Rainbow")
        w.toggle_collage_viewport_maximized(w.image_widget)
        self.click(1)
        self.assertEqual((w.study_key, w.slice_slider.value()), (key, 1))
        self.assertEqual(w.frame.image[0, 0], -748.0)
        self.click(0)
        self.assertEqual(w.slice_slider.value(), 0)
        self.assertEqual(w.frame.image[0, 0], -850.0)
        self.assertEqual(w.viewports[2].native_frame.modality, "PT")

    def test_snapshot_rejection_is_atomic(self):
        w = self.win
        self.layout(3)
        self.assign(2, 1)
        snap = w.snapshot_viewports()
        self.assertIsNone(snap["cells"][1])
        for key, value in (
            ("window_width", float("nan")),
            ("pet_min", 100000),
            ("study_key", ("missing",)),
            ("series_uid", "missing"),
            ("zoom", 12),
            ("orientation", "sagittal"),
            ("pan", [float("inf"), 0]),
        ):
            invalid = deepcopy(snap)
            invalid["cells"][2][key] = value
            self.assertFalse(w.restore_viewports(invalid))
            self.assertEqual(w.snapshot_viewports(), snap)
        first = w.viewports[0].native_frame
        (self.files / "study-1/series-2/third.dcm").unlink()
        self.assertFalse(w.restore_viewports(snap))
        self.assertIs(w.viewports[0].native_frame, first)
        self.assertEqual((w.collage_layout_count, w.active_cell), (3, 2))

    def test_loaded_scalar_and_changed_detached_payload(self):
        w = self.win
        self.layout(2)
        self.click(1)
        path = self.root / "scalar.nhdr"
        data = np.arange(60, dtype=np.float32).reshape(3, 4, 5)
        image = sitk.GetImageFromArray(data)
        sitk.WriteImage(image, str(path), False)
        self.assertTrue(w.open_paths([path], mode="add"))
        snap = w.snapshot_viewports()
        self.assertTrue(w.restore_viewports(snap))
        pixel = w.frame
        data[:] += 1
        sitk.WriteImage(sitk.GetImageFromArray(data), str(path), False)
        self.assertFalse(w.restore_viewports(snap))
        self.assertIs(w.frame, pixel)
        self.click(0)
        self.assertEqual(w.frame.modality, "CT")

    def test_overlay_plane_projection_and_privacy(self):
        w = self.win
        text = w.image_widget.v321_debug_overlay_text
        ds = w.frame.dataset
        for line, uid in (
            ("Ser", ds.SeriesInstanceUID),
            ("Study", ds.StudyInstanceUID),
            ("Frame", ds.FrameOfReferenceUID),
        ):
            self.assertIn(f"{line} ...{uid[-7:]}", text)
            self.assertNotIn(str(uid), text)
        self.assertNotIn(str(ds.PatientID), text)
        self.assertNotIn(str(ds.PatientName), text)
        np.testing.assert_allclose(
            w.navigation.context_copy(0)["point_lps"], [33.625, 48.2, 51.15], atol=1e-10
        )
        self.wheel(0, -120)
        np.testing.assert_allclose(
            w.navigation.context_copy(0)["point_lps"], [33.625, 46.4, 53.55], atol=1e-10
        )
        # In-plane shifts between native frames must not move the saved point across the plane.
        ds = w.frame.dataset
        ds.ImagePositionPatient[0] += 5
        w.render_cell(0)
        self.assertAlmostEqual(w.navigation.context_copy(0)["point_lps"][0], 33.625)
        del ds.ImagePositionPatient
        w.render_cell(0)
        self.assertIn("XYZ: unavailable", w.image_widget.v321_debug_overlay_text)
        w.show_pixel_value(QPointF(0, 0))
        self.assertIn("HU   XYZ: unavailable", w.status_pixel_label.text())

    def test_append_anchor_remapping_and_rejected_replace(self):
        w = self.win
        folder = self.files / "study-1/series-1"
        paths = [folder / name for name in ("fifth.dcm", "first.dcm", "fourth.dcm")]
        self.assertTrue(w.open_paths(paths))
        self.layout(2)
        self.assign(1, 0)
        self.wheel(1, -120)
        original_sop = str(w.frame.dataset.SOPInstanceUID)
        self.click(0)
        self.assertTrue(w.open_paths([folder], mode="add"))
        self.assertEqual(w.navigation.cell(0).slice_index, 1)
        self.assertEqual(w.navigation.cell(1).slice_index, 2)
        self.assertEqual(
            str(w.viewports[1].native_frame.dataset.SOPInstanceUID), original_sop
        )
        old = w.snapshot_viewports()
        with patch.object(w, "show_error") as error:
            self.assertFalse(w.open_paths([self.root / "absent.dcm"]))
        error.assert_called_once()
        self.assertEqual(w.snapshot_viewports(), old)
        self.wheel(1, -120)
        self.assertEqual(w.viewports[1].native_frame.image[0, 0], -844.0)

    def test_active_menu_actions_file_and_diagnostic_shortcuts(self):
        from PySide6.QtWidgets import QFileDialog

        w = self.win
        self.layout(2)
        self.assign(1, 0)
        w.menu_zoom_in_action.trigger()
        self.assertAlmostEqual(w.image_widget.zoom_factor, 1.2)
        self.assertEqual(w.viewports[0].zoom_factor, 1)
        w.menu_zoom_out_action.trigger()
        self.assertEqual(w.image_widget.zoom_factor, 1)
        w.menu_zoom_in_action.trigger()
        w.menu_reset_view_action.trigger()
        self.assertEqual(w.image_widget.zoom_factor, 1)
        w.menu_wl_tool_action.trigger()
        self.assertEqual(w.tool_mode, "window_level")
        self.click(1)
        with patch.object(
            QFileDialog, "getOpenFileNames", return_value=([], "")
        ) as chooser:
            QTest.keyClick(w.image_widget, Qt.Key_O, Qt.ControlModifier)
            chooser.assert_called_once()
        QTest.keyClick(w.image_widget, Qt.Key_D, Qt.ControlModifier | Qt.ShiftModifier)
        self.assertTrue(w.debug_console.isVisible())
        self.assertEqual(w.active_cell, 1)

    def test_pet_drag_and_ct_explicit_rescale_unit(self):
        w = self.win
        w.frame.dataset.RescaleType = "MGML"
        w.show_pixel_value(QPointF(0, 0))
        self.assertIn("MGML", w.status_pixel_label.text())
        self.layout(2)
        self.assign(1, 1)
        w.apply_pet_range(0, 100)
        widget = w.image_widget
        pt = widget.rect().center()
        QTest.mousePress(widget, Qt.LeftButton, pos=pt)
        QTest.mouseMove(widget, pt + QPoint(10, -5))
        QTest.mouseRelease(widget, Qt.LeftButton, pos=pt + QPoint(10, -5))
        self.assertEqual(w.window_level(), (104.0, 52.0))
        self.assertEqual(
            (w.navigation.cell(1).pet_min, w.navigation.cell(1).pet_max), (0.0, 104.0)
        )
        self.assertEqual(w.navigation.cell(0).window_width, 400.0)

    def test_account_switch_clears_all_cells_and_browser(self):
        w = self.win
        self.layout(3)
        self.assign(2, 1)

        def accept(dialog):
            dialog.authenticated_username = "Second"
            return QDialog.DialogCode.Accepted

        with patch.object(VoxaViewAuthDialog, "exec", accept):
            w.logout_current_user()
        self.assertTrue(
            all(v.native_frame is None and v.pixmap is None for v in w.viewports)
        )
        self.assertTrue(
            all(
                not v.series_views and not v.v321_debug_overlay_text
                for v in w.viewports
            )
        )
        self.assertFalse(any(w.navigation.cell(i).assigned for i in range(3)))
        self.assertFalse(w.studies)
        self.assertFalse(w.thumbnail_cache)
        self.assertEqual(w.series_list.count(), 0)
