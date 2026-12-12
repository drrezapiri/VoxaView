"""Read signed classic DICOM pixels from actual files."""
from pathlib import Path
import tempfile
import unittest

import numpy as np
from voxaview.viewer.axial import Nav2AxialEngine


class DicomFileTests(unittest.TestCase):
    def test_real_classic_dicom_file_decode_and_calibration(self):
        from pydicom.dataset import FileDataset, FileMetaDataset
        from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, generate_uid

        with tempfile.TemporaryDirectory(prefix='voxaview-synthetic-') as tmp:
            study, series, frame = generate_uid(), generate_uid(), generate_uid()
            paths = []
            for i, name in [(2, 'a.dcm'), (0, 'z.dcm'), (1, 'm.dcm')]:
                path = Path(tmp) / name
                meta = FileMetaDataset()
                meta.MediaStorageSOPClassUID = CTImageStorage
                meta.MediaStorageSOPInstanceUID = generate_uid()
                meta.TransferSyntaxUID = ExplicitVRLittleEndian
                ds = FileDataset(str(path), {}, file_meta=meta, preamble=b'\0' * 128)
                ds.SOPClassUID = CTImageStorage
                ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
                ds.StudyInstanceUID = study
                ds.SeriesInstanceUID = series
                ds.FrameOfReferenceUID = frame
                ds.PatientName = 'Synthetic^Fixture'
                ds.PatientID = 'SYNTHETIC-ONLY'
                ds.Modality = 'CT'
                ds.ImageType = ['ORIGINAL', 'PRIMARY', 'AXIAL']
                ds.InstanceNumber = 100-i
                ds.ImagePositionPatient = [10., 20., 30. + 3. * i]
                ds.ImageOrientationPatient = [1., 0., 0., 0., 1., 0.]
                ds.PixelSpacing = [1.5, 0.75]
                ds.SliceThickness = 3.
                ds.Rows = 2
                ds.Columns = 2
                ds.SamplesPerPixel = 1
                ds.PhotometricInterpretation = 'MONOCHROME2'
                ds.BitsAllocated = 16
                ds.BitsStored = 16
                ds.HighBit = 15
                ds.PixelRepresentation = 1
                ds.RescaleSlope = 2.
                ds.RescaleIntercept = -50.
                ds.WindowCenter = 50.
                ds.WindowWidth = 400.
                ds.PixelData = (np.array([[-100, 0], [100, 200]], dtype='<i2') + i).astype('<i2').tobytes()
                ds.save_as(str(path), enforce_file_format=True)
                paths.append(str(path))
            engine = Nav2AxialEngine()
            result = engine.frame(0, 0, {series: paths}, {}, {}, {})
            np.testing.assert_array_equal(result.image, [[-250., -50.], [150., 350.]])
            self.assertEqual(result.series_uid, series)
            planes = engine.patient_plane_geometries(0, {series: paths}, {}, {})
            self.assertEqual([p.patient_point[2] for p in planes], [30., 33., 36.])
            engine.clear()
