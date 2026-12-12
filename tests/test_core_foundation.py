"""Synthetic, in-memory checks of migrated donor geometry and native axial code.

These are not DICOM-file, GUI, or complete CP-01 workflow tests.
"""
import math
from types import SimpleNamespace
import unittest
import numpy as np

from voxaview.core.geometry import (
    Nav2PlaneGeometry, nearest_patient_plane, normalize_vector,
    normals_compatible, nearest_patient_plane_verified_cross_frame,
)
from voxaview.viewer.axial import Nav2AxialEngine, Nav2AxialFrame, Nav2AxialError
from voxaview.viewer.navigation import Nav2NavigationCore


def plane(position_mm, normal=(0., 0., 1.), uid='synthetic-frame', index=0):
    return Nav2PlaneGeometry(index, (0., 0., float(position_mm)), normal, uid, 'synthetic-series')


def synthetic_dataset(position_mm, uid='synthetic-frame', offset=0, photo='MONOCHROME2'):
    # Row/column directions are orthogonal; normal is oblique to scanner z.
    a = math.sqrt(0.5)
    normal = np.array([a, -a, 0.])
    origin = np.array([10., 20., 30.])
    return SimpleNamespace(
        ImagePositionPatient=(origin + position_mm * normal).tolist(),
        ImageOrientationPatient=[a, a, 0., 0., 0., 1.],
        FrameOfReferenceUID=uid,
        SOPInstanceUID=f'synthetic-instance-{position_mm}-{offset}',
        PixelSpacing=[1.5, 0.75],
        InstanceNumber=int(100-position_mm),  # intentionally contrary to geometry
        Modality='CT', PhotometricInterpretation=photo,
        RescaleSlope=2., RescaleIntercept=-50.,
        WindowCenter=50., WindowWidth=400.,
        pixel_array=np.array([[-100, 0], [100, 200]], dtype=np.int16) + offset,
    )


class GeometryTests(unittest.TestCase):
    def test_normalization_and_invalid_zero(self):
        self.assertEqual(normalize_vector((0, 0, 5)), (0., 0., 1.))
        with self.assertRaises(ValueError):
            normalize_vector((0., 0., 0.))

    def test_parallel_antiparallel_and_incompatible(self):
        self.assertTrue(normals_compatible((0, 0, 1), (0, 0, -3)))
        self.assertFalse(normals_compatible((0, 0, 1), (1, 0, 0)))

    def test_nearest_physical_plane_and_tie(self):
        source = plane(3.)
        self.assertEqual(nearest_patient_plane(source, [plane(4., index=8), plane(2., index=2)]), (2, 1., 'ok'))

    def test_missing_and_mismatched_frames_never_index_fallback(self):
        for source, target in [(plane(0., uid=''), plane(0.)), (plane(0.), plane(0., uid='other'))]:
            index, distance, reason = nearest_patient_plane(source, [target])
            self.assertIsNone(index)
            self.assertIsNone(distance)
            self.assertIn('geometry mismatch', reason)

    def test_verified_cross_frame_requires_overlapping_stacks(self):
        # Donor geometry helper, not a registration-estimation test.
        source = [plane(i * 2, index=i) for i in range(5)]
        matching = [plane(i * 2 + 0.1, uid='other', index=i) for i in range(5)]
        index, distance, reason = nearest_patient_plane_verified_cross_frame(source[2], source, matching)
        self.assertEqual(index, 2)
        self.assertAlmostEqual(distance, 0.1, places=10)
        self.assertIn('verified', reason)
        disjoint = [plane(100 + i * 2, uid='other', index=i) for i in range(5)]
        self.assertIsNone(nearest_patient_plane_verified_cross_frame(source[2], source, disjoint)[0])


class AxialTests(unittest.TestCase):
    def setUp(self):
        self.engine = Nav2AxialEngine()
        self.series = {'first': [synthetic_dataset(6., offset=6), synthetic_dataset(0.), synthetic_dataset(3., offset=3)],
                       'second': [synthetic_dataset(0., offset=100)]}

    def frame(self, i, j):
        return self.engine.frame(i, j, self.series, {}, {}, {})

    def test_oblique_physical_order_and_signed_calibration(self):
        # The array corresponds to the geometric first plane, not the first input file.
        frame = self.frame(0, 0)
        np.testing.assert_array_equal(frame.image, np.array([[-250., -50.], [150., 350.]], dtype=np.float32))
        self.assertEqual(frame.image.dtype, np.dtype('float32'))
        self.assertEqual(frame.series_uid, 'first')
        self.assertEqual(frame.dataset.PixelSpacing, [1.5, 0.75])
        planes = self.engine.patient_plane_geometries(0, self.series, {}, {})
        self.assertEqual(len(planes), 3)
        normal = np.array([math.sqrt(0.5), -math.sqrt(0.5), 0.])
        np.testing.assert_allclose(planes[0].patient_point, [10., 20., 30.], rtol=0., atol=1e-10)
        np.testing.assert_allclose(planes[0].normal, normal, rtol=0., atol=1e-10)
        np.testing.assert_allclose(np.diff([np.dot(p.patient_point, normal) for p in planes]), [3., 3.], rtol=0., atol=1e-10)

    def test_series_selection_and_renderer_clamps_out_of_range(self):
        self.assertEqual(self.engine.plane_count(0, self.series, {}, {}), 3)
        np.testing.assert_array_equal(self.frame(0, -5).image, self.frame(0, 0).image)
        np.testing.assert_array_equal(self.frame(0, 500).image, self.frame(0, 2).image)
        second = self.frame(1, 0)
        self.assertEqual(second.series_uid, 'second')
        np.testing.assert_array_equal(second.image, self.frame(0, 0).image + 200.)
        with self.assertRaises(Nav2AxialError):
            self.frame(2, 0)

    def test_explicit_window_and_raw_data_unchanged(self):
        frame = self.frame(0, 0)
        before = frame.image.copy()
        self.assertEqual(self.engine.default_window(frame), (50., 400.))
        actual = self.engine.to_uint8(frame, window_center=50., window_width=400.)
        np.testing.assert_array_equal(actual, [[0, 64], [191, 255]])
        self.assertEqual(actual.dtype, np.dtype('uint8'))
        self.assertTrue(actual.flags.c_contiguous)
        self.engine.to_uint8(frame, window_center=0., window_width=20.)
        np.testing.assert_array_equal(frame.image, before)

    def test_monochrome1_display_inversion_not_raw_inversion(self):
        frame = self.frame(0, 0)
        frame.photometric = 'MONOCHROME1'
        before = frame.image.copy()
        np.testing.assert_array_equal(self.engine.to_uint8(frame, 50., 400.), [[255, 191], [64, 0]])
        np.testing.assert_array_equal(frame.image, before)

    def test_automatic_window_and_finite_range(self):
        frame = Nav2AxialFrame(np.array([[0., 2.], [4., 6.]], dtype=np.float32), 'synthetic', 'DICOM', 'CT')
        self.assertEqual(self.engine.default_window(frame), (3., 6.))
        self.assertEqual(self.engine.robust_range(np.array([np.nan, np.inf])), (0., 1.))

    def test_missing_frame_uid_and_degenerate_orientation_rejected(self):
        ds = synthetic_dataset(0., uid='')
        with self.assertRaisesRegex(Nav2AxialError, 'FrameOfReferenceUID missing'):
            self.engine._patient_geometry_values(ds)
        ds = synthetic_dataset(0.)
        ds.ImageOrientationPatient = [1., 0., 0., 1., 0., 0.]
        with self.assertRaisesRegex(Nav2AxialError, 'invalid DICOM slice orientation'):
            self.engine._patient_geometry_values(ds)

    def test_clear_invalidates_order_and_geometry_caches(self):
        self.engine.patient_plane_geometries(0, self.series, {}, {})
        self.assertTrue(self.engine._ordered_entry_cache)
        self.assertTrue(self.engine._patient_geometry_cache)
        self.engine.clear()
        self.assertFalse(self.engine._ordered_entry_cache)
        self.assertFalse(self.engine._patient_geometry_cache)
        self.assertFalse(self.engine._dataset_cache)


class NavigationTests(unittest.TestCase):
    def test_assignment_selection_and_independent_slice_state(self):
        nav = Nav2NavigationCore(2)
        nav.select_cell(0)
        nav.assign_series(0, 5)
        nav.assign_series(1, 8)
        nav.set_slice(0, 11)
        self.assertEqual(nav.nav2_active_cell_id, 0)
        self.assertEqual(nav.cell(0).series_index, 5)
        self.assertEqual(nav.cell(0).slice_index, 11)
        self.assertEqual(nav.cell(1).slice_index, 0)
        self.assertEqual(nav.cell(1).series_index, 8)

    def test_context_state_and_copy_isolation(self):
        nav = Nav2NavigationCore(1)
        context = {'series_index': 2, 'orientation': 'axial', 'slice': 3,
                   'window_center': 40., 'window_width': 400., 'zoom': 1.5, 'pan': (2., 3.)}
        nav.update_cell_from_context(0, context)
        state = nav.cell(0)
        self.assertEqual((state.window_center, state.window_width, state.zoom, state.pan), (40., 400., 1.5, (2., 3.)))
        context['slice'] = 999
        snapshot = nav.context_copy(0)
        snapshot['slice'] = 888
        self.assertEqual(nav.context_copy(0)['slice'], 3)
        nav.clear_cell(0)
        self.assertFalse(state.assigned)
        self.assertIsNone(state.series_index)
        self.assertIsNone(nav.context_copy(0))

    def test_original_orientation_index_memory(self):
        # Adapted from tools/test_modular_v001_foundation.py, L62-82.
        nav = Nav2NavigationCore(4)
        nav.select_cell(2)
        nav.assign_series(2, 5)
        nav.set_slice(2, 11)
        nav.set_orientation(2, 'coronal')
        self.assertEqual(nav.cell(2).slice_index, 0)
        nav.set_slice(2, 7)
        nav.set_orientation(2, 'axial')
        self.assertEqual(nav.cell(2).slice_index, 11)
        self.assertEqual(nav.snapshot()['nav2_active_cell_id'], 2)
        self.assertEqual(len(nav.snapshot()['cells']), 4)
        # This verifies donor state memory, not MPR display or linked navigation.


if __name__ == '__main__':
    unittest.main()
