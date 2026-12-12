"""Normal workstation actions with disk DICOM, Qt events and isolated account state."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pydicom

from fixtures.generate_dicom_fixture import generate
from voxaview.app.diagnostics import DiagnosticLog
from voxaview.app.main_window import Workstation
from voxaview.app.qt import (QApplication, QDialog, QFileDialog, QLineEdit, QMessageBox,
                              QPoint, QPointF, QSettings, QTimer, Qt, QWheelEvent)
from PySide6.QtTest import QTest
from voxaview.app.session import LocalAuthManager, VoxaViewAuthDialog
from voxaview.data.local_io import discover, IntakeError, patient_position
from voxaview.viewer.axial import Nav2AxialEngine


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = generate(Path(self.temp.name) / "fixture")
        self.path = self.folder / "study-1/series-1/third.dcm"

    def test_geometry_and_order_all_studies(self):
        studies = discover([self.folder])
        self.assertEqual([len(s.series) for s in studies.values()], [2, 1])
        for a, study in enumerate(studies.values()):
            engine = Nav2AxialEngine()
            for b, uid in enumerate(study.series):
                for i in range(5):
                    frame = study.read_frame(engine, b, i)
                    self.assertEqual(frame.image.dtype, np.float32)
                    self.assertEqual(frame.series_uid, uid)
                    self.assertEqual(frame.image[0, 0], (-400+i+25*b+50*a)*2-50)
                    np.testing.assert_allclose(patient_position(frame.dataset, 2, 3),
                        [12.25, 22.4-1.8*i, 31.8+2.4*i], atol=1e-10, rtol=0)
                    self.assertEqual(frame.dataset.RescaleType, "HU")

    def test_guard_invalid_geometry_encoding_and_calibration(self):
        original = self.path.read_bytes()
        for tag, value in (("PixelSpacing", [0,1]), ("ImageOrientationPatient", [1,0,0,1,0,0]),
                           ("ImagePositionPatient", None), ("Rows", 2),
                           ("FrameOfReferenceUID", ""), ("NumberOfFrames", 2),
                           ("RescaleSlope", 0), ("PixelData", bytes(5))):
            with self.subTest(tag=tag):
                self.path.write_bytes(original)
                ds = pydicom.dcmread(self.path)
                if value is None:
                    delattr(ds, tag)
                else:
                    setattr(ds, tag, value)
                ds.save_as(self.path, enforce_file_format=True)
                with self.assertRaises(IntakeError):
                    discover([self.folder])

    def test_inconsistent_spacing_and_duplicate_positions(self):
        ds = pydicom.dcmread(self.path)
        ds.PixelSpacing = [1.5, 0.8]
        ds.save_as(self.path, enforce_file_format=True)
        with self.assertRaisesRegex(IntakeError, "Inconsistent"):
            discover([self.folder])
        ds.PixelSpacing = [1.5, 0.75]
        ds.ImagePositionPatient = [10, 18.2, 32.4]
        ds.save_as(self.path, enforce_file_format=True)
        with self.assertRaisesRegex(IntakeError, "Overlapping"):
            discover([self.folder])


class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.fixture = generate(self.root/"fixture")
        self.auth = LocalAuthManager(self.root/"Auth")
        self.log = DiagnosticLog(self.root/"Logs")
        self.settings = QSettings(str(self.root/"prefs.ini"), QSettings.Format.IniFormat)
        self.win = Workstation(self.auth, "FixtureUser", self.log, self.settings)
        self.win.show()
        self.app.processEvents()
        self.addCleanup(self.win.close)
        self.widget = self.win.image_widget

    def load(self):
        with patch.object(QFileDialog, "getExistingDirectory", return_value=str(self.fixture)):
            self.assertTrue(self.win.open_directory())
        self.app.processEvents()

    def test_account_workflow(self):
        dlg = VoxaViewAuthDialog(self.auth)
        dlg.username_edit.setText("FixtureUser")
        phrase = "synthetic-only-passphrase"
        dlg.password_edit.setText(phrase)
        dlg.confirm_edit.setText("mismatch")
        dlg._submit()
        self.assertFalse(self.auth.has_users())
        dlg.confirm_edit.setText(phrase)
        dlg._toggle_password_visibility(True)
        self.assertEqual(dlg.password_edit.echoMode(), QLineEdit.EchoMode.Normal)
        dlg._toggle_password_visibility(False)
        dlg.remember_checkbox.setChecked(True)
        dlg._submit()
        self.assertEqual(dlg.result(), QDialog.DialogCode.Accepted)
        self.assertNotIn(phrase, self.auth.database_path.read_text())
        self.assertNotIn(phrase, self.auth.session_path.read_text())
        self.assertEqual(VoxaViewAuthDialog(self.auth).exec(), QDialog.DialogCode.Accepted)
        self.auth.clear_remembered_session()
        self.assertIsNone(self.auth.authenticate_remembered_session())
        dlg = VoxaViewAuthDialog(self.auth)
        dlg.password_edit.setText("wrong")
        dlg._submit()
        self.assertEqual(dlg.password_edit.text(), "")
        dlg.password_edit.setText(phrase)
        dlg._submit()
        self.assertEqual(dlg.authenticated_username, "FixtureUser")
        self.auth.clear_remembered_session()
        dlg = VoxaViewAuthDialog(self.auth)
        QTimer.singleShot(0, dlg.reject)
        self.assertEqual(dlg.exec(), QDialog.DialogCode.Rejected)

    def test_files_study_series_and_thumbnails(self):
        paths = sorted(map(str, self.fixture.rglob("*.dcm")))
        with patch.object(QFileDialog, "getOpenFileNames", return_value=(paths,"")):
            self.assertTrue(self.win.open_files())
        self.assertEqual(self.win.series_list.count(), 2)
        self.assertFalse(self.win.series_list.item(0).icon().isNull())
        self.win.series_list.setCurrentRow(1)
        self.assertEqual(self.win.frame.photometric, "MONOCHROME1")
        self.win.study_combo.setCurrentIndex(1)
        self.assertEqual(self.win.series_list.count(), 1)
        self.assertEqual(self.win.frame.image[0, 0], -750.)
        self.assertEqual(self.win.slice_slider.value(), 0)

    def test_keys_slider_wheel_zoom_pan_fit(self):
        self.load()
        w=self.widget
        QTest.keyClick(w, Qt.Key.Key_PageDown)
        self.assertEqual(self.win.navigation.cell(0).slice_index, 1)
        self.win.slice_slider.setValue(4)
        QTest.keyClick(w, Qt.Key.Key_Right)
        self.assertEqual(self.win.slice_slider.value(), 4)
        def wheel(modifier):
            pos = QPointF(w.rect().center())
            event = QWheelEvent(pos, QPointF(w.mapToGlobal(pos.toPoint())), QPoint(), QPoint(0, 120),
                Qt.MouseButton.NoButton, modifier, Qt.ScrollPhase.NoScrollPhase, False)
            self.app.sendEvent(w, event)
        wheel(Qt.KeyboardModifier.NoModifier)
        self.assertEqual(self.win.slice_slider.value(), 3)
        wheel(Qt.KeyboardModifier.ControlModifier)
        self.assertAlmostEqual(w.zoom_factor, 1.2)
        pt = w.rect().center()
        QTest.mousePress(w, Qt.MouseButton.MiddleButton, pos=pt)
        QTest.mouseMove(w, pt+QPoint(15,9))
        QTest.mouseRelease(w, Qt.MouseButton.MiddleButton, pos=pt+QPoint(15,9))
        self.assertEqual(w.pan_offset, QPoint(15,9))
        self.win.viewport_reset_button.click()
        self.assertEqual((w.zoom_factor, w.pan_offset), (1., QPoint(0,0)))
        self.win.viewport_zoom_in_button.click()
        QTest.keyClick(w, Qt.Key.Key_R)
        self.assertEqual(w.zoom_factor, 1)

    def test_window_level_render_and_aspect(self):
        self.load()
        w=self.widget
        raw=self.win.frame.image.copy()
        pt=w.rect().center()
        QTest.mousePress(w, Qt.MouseButton.LeftButton, pos=pt)
        QTest.mouseMove(w, pt+QPoint(10,4))
        QTest.mouseRelease(w, Qt.MouseButton.LeftButton, pos=pt+QPoint(10,4))
        self.assertEqual(self.win.window_level(), (420., -8.))
        self.win.viewport_window_combo.setCurrentText("Lung")
        self.assertEqual(self.win.window_level(), (1500., -600.))
        self.win.viewport_window_combo.setCurrentText("Custom")
        self.win.viewport_custom_width_input.setText("400")
        self.win.viewport_custom_level_input.setText("0")
        self.win.viewport_custom_apply_button.click()
        self.assertEqual(self.win.window_level(), (400., 0.))
        img=w.pixmap.toImage()
        self.assertEqual(img.pixelColor(31,24).red(), 159)
        for width, height in ((960,610),(1390,810)):
            self.win.resize(width,height)
            self.app.processEvents()
            _,_,dx,dy,_,_=w.get_display_geometry()
            self.assertLessEqual(abs(dx-dy*(64*.75)/(48*1.5)),1.)
            coord=QPointF(31.5,24.5)
            restored=w.widget_to_image(w.image_to_widget(coord))
            self.assertAlmostEqual(restored.x(), coord.x())
            self.assertAlmostEqual(restored.y(), coord.y())
            painted=w.grab().toImage()
            self.assertEqual(painted.pixelColor(w.image_to_widget(coord).toPoint()).red(),159)
        np.testing.assert_array_equal(raw,self.win.frame.image)

    def test_failed_cancelled_load_keeps_context_and_logs_private(self):
        self.load()
        self.win.slice_slider.setValue(2)
        before=self.win.frame
        with patch.object(QFileDialog,"getOpenFileNames",return_value=([],"")):
            self.assertFalse(self.win.open_files())
        bad=self.root/"PATIENT-SENTINEL.dcm"
        bad.write_bytes(b"not dicom")
        with patch.object(QMessageBox,"warning") as warn:
            self.assertFalse(self.win.open_paths([bad]))
            warn.assert_called_once()
        self.assertIs(before,self.win.frame)
        self.win.show_debug_console()
        self.win.debug_console.copy_console()
        self.assertIn("DICOM",self.app.clipboard().text())
        text=Path(self.log.log_path).read_text()+self.app.clipboard().text()
        for private in (str(bad), str(self.root), "PATIENT-SENTINEL", "SYNTHETIC-1",
                        self.win.frame.series_uid, "FixtureUser"):
            self.assertNotIn(private,text)
        self.win.close()
        self.assertFalse(self.win.debug_console.refresh_timer.isActive())
        self.assertFalse(self.win.engine._dataset_cache)
        self.assertIsNone(self.win.frame)

    def test_changed_files_do_not_replace_current_slice(self):
        self.load()
        before=self.win.frame
        (self.fixture/"study-1/series-1/fifth.dcm").write_bytes(b"changed")
        with patch.object(QMessageBox,"warning"):
            self.win.slice_slider.setValue(1)
        self.assertIs(self.win.frame,before)
        self.assertEqual(self.win.slice_slider.value(),0)

    def test_settings_and_logout(self):
        self.load()
        self.win.theme_toggle_button.click()
        self.win.series_panel_toggle_button.click()
        self.app.processEvents()
        self.win.save_main_workstation_splitter_state()
        self.assertTrue(self.settings.value("appearance/dark_ui", False,type=bool))
        self.assertEqual(self.win.main_workstation_splitter.sizes()[0],0)
        self.auth.create_user("FixtureUser","synthetic")
        self.auth.remember_user("FixtureUser")
        with patch.object(VoxaViewAuthDialog,"exec", return_value=QDialog.DialogCode.Rejected):
            self.win.logout_current_user()
        self.assertIsNone(self.auth.authenticate_remembered_session())
        win2=Workstation(self.auth,"FixtureUser",self.log,self.settings)
        try:
            win2.show()
            self.app.processEvents()
            self.assertTrue(win2.dark_ui_enabled)
            self.assertEqual(win2.main_workstation_splitter.sizes()[0],0)
        finally:
            win2.close()

    def test_diagnostic_hooks_redact_and_restore(self):
        import sys
        import threading
        import warnings
        from voxaview.app.diagnostics import diagnostic_hooks
        old_hooks = sys.excepthook, threading.excepthook, warnings.showwarning
        with diagnostic_hooks(self.log):
            sys.excepthook(ValueError, ValueError("PHI_SENTINEL"), None)
            warnings.warn("PHI_SENTINEL")
        self.assertEqual((sys.excepthook,threading.excepthook,warnings.showwarning),old_hooks)
        text=Path(self.log.log_path).read_text()
        self.assertIn("Unhandled application error",text)
        self.assertIn("runtime warning",text)
        self.assertNotIn("PHI_SENTINEL",text)

    def test_navigation_snapshot_tracks_display_transform(self):
        self.load()
        self.win.zoom_active_image()
        self.assertEqual(self.win.navigation.cell(0).zoom,self.widget.zoom_factor)
        self.win.series_list.setCurrentRow(1)
        self.assertEqual(self.win.navigation.cell(0).zoom,self.widget.zoom_factor)
        self.win.reset_active_image_view()
        self.assertEqual(self.win.navigation.cell(0).zoom,1.)

    def test_compressed_rejected_without_using_a_codec(self):
        from pydicom.encaps import encapsulate
        from pydicom.uid import JPEGBaseline8Bit
        path=self.fixture/"study-1/series-1/third.dcm"
        ds=pydicom.dcmread(path)
        ds.file_meta.TransferSyntaxUID=JPEGBaseline8Bit
        ds.PixelData=encapsulate([b"synthetic unsupported transfer"])
        ds["PixelData"].is_undefined_length=True
        ds.save_as(path,enforce_file_format=True)
        with self.assertRaisesRegex(IntakeError,"uncompressed"):
            discover([self.fixture])

    def test_repeated_open_and_about(self):
        self.load()
        old_engine=self.win.engine
        self.win.slice_slider.setValue(4)
        self.assertTrue(self.win.open_paths([self.fixture/"study-2"]))
        self.assertFalse(old_engine._dataset_cache)
        self.assertEqual(self.win.slice_slider.value(),0)
        self.assertEqual(self.win.frame.image[0,0],-750)
        with patch.object(QMessageBox,"about") as about:
            self.win.show_about()
        self.assertIn("VoxaView 0.1.0.dev0",about.call_args.args[2])
