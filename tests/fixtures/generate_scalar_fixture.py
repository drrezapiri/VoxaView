"""Generate a small, entirely synthetic multi-format intake set in an empty directory."""

import argparse
from pathlib import Path

import nibabel as nib
import numpy as np
import pydicom
import SimpleITK as sitk
from pydicom.dataset import Dataset
from pydicom.uid import EnhancedCTImageStorage, generate_uid

if __package__:
    from .generate_dicom_fixture import generate as generate_classic
else:
    from generate_dicom_fixture import generate as generate_classic


def group(**values):
    ds = Dataset()
    for name, value in values.items():
        setattr(ds, name, value)
    return ds


def generate(output):
    root = Path(output)
    root.mkdir(exist_ok=True, parents=True)
    if any(root.iterdir()):
        raise ValueError("Choose an empty fixture directory.")
    classic = generate_classic(root / "classic")
    ds = pydicom.dcmread(next(classic.rglob("*.dcm")))
    ds.StudyInstanceUID, ds.SeriesInstanceUID, ds.SOPInstanceUID = (
        generate_uid() for _ in range(3)
    )
    ds.SOPClassUID = ds.file_meta.MediaStorageSOPClassUID = EnhancedCTImageStorage
    ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPInstanceUID
    ds.StudyDescription = "Enhanced phantom"
    ds.SeriesDescription = "Frame calibration"
    ds.Rows, ds.Columns, ds.NumberOfFrames = 5, 6, 3
    for name in (
        "ImagePositionPatient",
        "ImageOrientationPatient",
        "PixelSpacing",
        "RescaleSlope",
        "RescaleIntercept",
        "WindowCenter",
        "WindowWidth",
    ):
        delattr(ds, name)
    ds.SharedFunctionalGroupsSequence = [
        group(
            PlaneOrientationSequence=[
                group(ImageOrientationPatient=[1, 0, 0, 0, 1, 0])
            ],
            PixelMeasuresSequence=[group(PixelSpacing=[2, 1], SliceThickness=3)],
        )
    ]
    ds.PerFrameFunctionalGroupsSequence = [
        group(
            PlanePositionSequence=[group(ImagePositionPatient=[10, 20, 36 - 3 * i])],
            PixelValueTransformationSequence=[
                group(RescaleSlope=i + 1, RescaleIntercept=-50, RescaleType="HU")
            ],
            FrameVOILUTSequence=[group(WindowCenter=10 * i, WindowWidth=100 + i)],
        )
        for i in range(3)
    ]
    ds.PixelData = np.arange(90, dtype="<i2").reshape(3, 5, 6).tobytes()
    ds.save_as(root / "enhanced.dcm", enforce_file_format=True)

    xyz = np.arange(60, dtype=np.float32).reshape(4, 5, 3) / 4 - 4.5
    affine = np.array(
        [[0, -2, 0, 10], [1, 0, 0, 20], [0, 0, -3, 30], [0, 0, 0, 1]], dtype=float
    )

    def write_nifti(data, name):
        img = nib.Nifti1Image(data, affine)
        img.header.set_xyzt_units("mm")
        nib.save(img, root / name)

    write_nifti(xyz, "reference.nii.gz")
    write_nifti((xyz > 5).astype("uint8"), "reference_mask.nii")
    write_nifti(np.zeros(xyz.shape, dtype=np.int16), "review.nii")

    image = sitk.GetImageFromArray(xyz.transpose(2, 1, 0))
    image.SetOrigin((-10, -20, 30))
    image.SetSpacing((1, 2, 3))
    image.SetDirection((0, 1, 0, -1, 0, 0, 0, 0, -1))
    image.SetMetaData("intensity unit", "relative")
    sitk.WriteImage(image, str(root / "scalar.nrrd"))
    sitk.WriteImage(image, str(root / "detached.nhdr"))
    return root


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    print(generate(parser.parse_args().output).resolve())
