# VoxaView

VoxaView is a native Qt medical imaging workstation for research and education. It opens local scalar images, groups studies and series, and displays calibrated native slices with window/level, zoom, pan and physical spacing. Local sign-in and image review run independently of AI services.

## Windows with Conda

Open **Anaconda Prompt**. For a fresh review checkout, run these commands.

```bat
cd /d "%USERPROFILE%"
git clone --branch task-007-local-scalar-intake https://github.com/drrezapiri/VoxaView.git VoxaView-TASK007
cd VoxaView-TASK007
conda create -n voxaview_task007 python=3.11 pip -y
conda activate voxaview_task007
python -m pip install -r requirements-local-intake.txt -e .
python -m pip check
python -m unittest discover -s tests -v
python tests\fixtures\generate_scalar_fixture.py --output "%TEMP%\voxaview-test-%RANDOM%-%RANDOM%"
python -m voxaview
```

The generator prints the folder to open. Later, update the same review checkout with these commands.

```bat
cd /d "%USERPROFILE%\VoxaView-TASK007"
conda activate voxaview_task007
git switch task-007-local-scalar-intake
git pull --ff-only origin task-007-local-scalar-intake
python -m pip install -r requirements-local-intake.txt -e .
python -m pip check
python -m unittest discover -s tests -v
python -m voxaview
```

## Linux

Run in the review checkout. A desktop session is required for interactive use.

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-local-intake.txt -e .
.venv/bin/python -m pip check
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tests/fixtures/generate_scalar_fixture.py --output ../scalar-fixture
.venv/bin/python -m voxaview
```

## Review the mixed fixture

1. Create a local test account. Use **File → Open Directory** and select the generated fixture. The review dialog identifies `reference.nii.gz` as an image and `reference_mask.nii` as a segmentation. Choose **Ignore** for the ambiguous `review.nii`. Check the proposed background for the mask and click **Open**.
2. Select **Enhanced phantom**. At the top-left pixel the three slices read −50, 10 and 130 HU. The LPS z coordinates are 36, 33 and 30 mm in stored frame order.
3. Switch between `reference.nii.gz`, `scalar.nrrd` and `detached.nhdr`. All three have the same voxel grid. The NIfTI Image role imports a CT reference in HU. The NRRD fixture declares its own intensity unit, “relative.” Right-click a series card, choose **Series Details…**, then **Copy Details** to inspect geometry and calibration.
4. Adjust a slice and window/level, switch studies and return. Open another file and try **Add to Current List**, **Replace Current List** and **Cancel**. **File → Reviewed Segmentation Plans…** shows session-only choices. Replacing or closing prompts before discarding plans. Editable mask payloads and project saving are scheduled for later development.

## Local formats

| Format | Reader behavior |
| --- | --- |
| Classic or enhanced grayscale DICOM | Implicit and explicit VR little endian, explicit VR big endian, deflated explicit VR little endian and RLE Lossless. Physical geometry and linear intensity calibration are required for display. A missing linear transform defaults to identity. Enhanced single-object stacks retain frame order. Shared and per-frame geometry, window and intensity tags are honored. JPEG 2000 Lossless also works with a compatible pydicom decoder installed. Other JPEG-family transfer syntaxes, separate nonlinear mappings, color, SEG, overlapping planes and time/multi-echo stacks sharing positions are rejected. |
| NIfTI-1/2 scalar 3D (`.nii`, `.nii.gz`) | Every selection goes through role review. The Image role uses the CT reference convention (HU, initial W/L 400/40). Uses the scaled array and converts the RAS affine to the LPS grid. Rotations, flips and orthogonal oblique grids are supported. Sheared reference grids and explicitly non-millimetre spatial units are rejected. Unspecified NIfTI units follow the reader's millimetre convention. |
| NRRD and detached NHDR | Scalar 3D volumes retain ITK voxel order, spacing and direction. Keep the referenced payload beside its header or at its declared location. Intensity units come from metadata and default to “Value.” Spatial coordinates use the millimetre convention. |
| Segmentation role | Review an exact-shape, affine-compatible image or choose an independent plan. No resampling occurs. A missing declared physical grid prevents background matching. |

## Review the classic DICOM fixture

1. Create a local test account with a nonempty password. Try showing and hiding the password and signing in with Remember me. The account files are in the current OS profile, under `%LOCALAPPDATA%\VoxaView\Auth` on Windows and `~/.voxaview/Auth` on Linux. Logs are in the sibling Logs directory.
2. Choose **File → Open Directory** and open the `classic` subfolder of the generated fixture. Choose **Phantom study 1**. It contains two five-image series. The second uses MONOCHROME1. **Phantom study 2** contains one five-image series. File → Open File accepts an explicit multi-file selection. The fixture generator requires an empty output directory.
3. In study 1, select **Calibration 1**. The first slice starts at patient coordinates (10, 20, 30) mm. Its corner pixel is −850 HU. At row 24, column 31 (zero-based), the calibrated value is 50 HU. Moving one slice forward adds 2 HU. Pixels are 1.5 mm high and 0.75 mm wide. The whole displayed image is two-thirds as wide as it is high.
4. Use the wheel, vertical slider, arrow keys or Page Up/Down to navigate. Left-drag adjusts W/L. Try Lung and Custom on the toolbar. Right- or middle-drag pans. Ctrl+wheel and +/− zoom. The Fit button, double-click and R restore the view. Move the pointer across the image to read calibrated values and patient coordinates.
5. Toggle Dark UI and the side panels. Open Help → Debug Console and About. Cancel a file chooser or select an invalid file, then verify the current image remains visible. Try logging out and signing in again, then closing and restarting.

## Validation environment

Automated tests use synthetic files, Qt events and actual application startup on Linux. Windows x64 CPython 3.11 packages are available. Interactive Windows acceptance remains pending.
