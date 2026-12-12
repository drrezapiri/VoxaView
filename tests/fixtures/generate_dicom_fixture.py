"""Generate two entirely synthetic studies for native DICOM workstation checks."""
import argparse
from pathlib import Path
import numpy as np
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, generate_uid


def generate(output):
    root = Path(output)
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        raise ValueError("Choose an empty output folder.")
    yy, xx = np.mgrid[:48, :64]
    base = np.full((48, 64), -400, dtype=np.int16)
    base[((xx-31)/25)**2 + ((yy-24)/19)**2 <= 1] = 50
    base[(xx-24)**2 + (yy-23)**2 <= 36] = 200
    base[(xx-43)**2 + (yy-25)**2 <= 16] = -150
    for study_index, number_series in enumerate((2, 1)):
        study_uid, frame_uid = generate_uid(), generate_uid()
        for series_index in range(number_series):
            series_uid = generate_uid()
            folder = root / f"study-{study_index+1}" / f"series-{series_index+1}"
            folder.mkdir(parents=True)
            for i, name in enumerate(("third", "fifth", "first", "fourth", "second")):
                path = folder / (name + ".dcm")
                meta = FileMetaDataset()
                meta.MediaStorageSOPClassUID = CTImageStorage
                meta.MediaStorageSOPInstanceUID = generate_uid()
                meta.TransferSyntaxUID = ExplicitVRLittleEndian
                ds = FileDataset(path, {}, file_meta=meta, preamble=bytes(128))
                ds.SOPClassUID = CTImageStorage
                ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
                ds.StudyInstanceUID, ds.SeriesInstanceUID = study_uid, series_uid
                ds.FrameOfReferenceUID = frame_uid
                ds.PatientName = f"Synthetic^Study{study_index+1}"
                ds.PatientID = f"SYNTHETIC-{study_index+1}"
                ds.StudyDescription = f"Phantom study {study_index+1}"
                ds.SeriesDescription = f"Calibration {series_index+1}"
                ds.SeriesNumber = series_index+1
                ds.Modality = "CT"
                ds.ImageType = ["ORIGINAL", "PRIMARY", "AXIAL"]
                ds.InstanceNumber = 100-i
                ds.ImageOrientationPatient = [1, 0, 0, 0, 0.8, 0.6]
                ds.ImagePositionPatient = [10, 20-1.8*i, 30+2.4*i]
                ds.PixelSpacing = [1.5, 0.75]
                ds.SliceThickness = 3
                ds.Rows, ds.Columns = base.shape
                ds.PhotometricInterpretation = "MONOCHROME2" if series_index == 0 else "MONOCHROME1"
                ds.SamplesPerPixel = 1
                ds.BitsStored = ds.BitsAllocated = 16
                ds.HighBit, ds.PixelRepresentation = 15, 1
                ds.RescaleType = "HU"
                ds.RescaleSlope, ds.RescaleIntercept = 2, -50
                ds.WindowCenter, ds.WindowWidth = 0, 400
                ds.PixelData = (base + i + 25*series_index + 50*study_index).astype("<i2").tobytes()
                ds.save_as(path, enforce_file_format=True)
    return root


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    generate(parser.parse_args().output)
