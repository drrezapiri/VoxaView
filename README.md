# VoxaView

VoxaView is a native Qt medical imaging workstation for research and education. It opens local scalar images, groups studies and series, and displays calibrated native slices with window/level, zoom, pan and physical spacing. Local sign-in and image review run independently of AI services.

## Windows with Conda

For an existing TASK-007 checkout, open **Anaconda Prompt**. The first command assumes the folder name used in the earlier installation instructions. These commands fetch the TASK-008 review branch and check out its exact revision. Local commits and branches are preserved.

```bat
cd /d "%USERPROFILE%\VoxaView-TASK007"
conda activate voxaview_task007
git fetch origin refs/heads/task-008-native-multiview
git switch --detach FETCH_HEAD
python -m pip install -r requirements-local-intake.txt -e .
python -m pip check
python -m unittest discover -s tests -v
python -m voxaview
```

For a **fresh checkout**, use the following commands instead.

```bat
cd /d "%USERPROFILE%"
git clone --branch task-008-native-multiview https://github.com/drrezapiri/VoxaView.git VoxaView-TASK008
cd VoxaView-TASK008
conda create -n voxaview_task008 python=3.11 pip -y
conda activate voxaview_task008
python -m pip install -r requirements-local-intake.txt -e .
python -m pip check
python -m unittest discover -s tests -v
python -m voxaview
```

## Review native multiview

1. Sign in locally. Choose **File → Open Directory…** and select an authorized study with two series. For separate studies, open the second study using **Add to Current List**. The first series appears in a single native viewport.
2. Click the grid icon above **Reference** and select **1+2**. The large pane is on the left. Drag a series card onto an empty right pane. Alternatively, click an empty pane and then click the series card. Try **1×2** and **2×2** and drag the splitters to resize the panes.
3. Click the left pane and hover over the right image. Scroll the wheel. The right image should advance while the selection border, slider and toolbar stay with the left pane. Use Page Down after clicking an image. Ctrl+wheel zooms the selected pane. Right- or middle-drag pans it, and **R** resets the transform.
4. In a CT pane, select **Lung** and then **Bone**. Try **View → Window / Level Presets → Mediastinum** or left-drag on the image. Verify that the other pane keeps its W/L. Move the pointer across each image to inspect its calibrated pixel value. The corner overlay shows abbreviated identifiers and the current patient-space point when geometry is available.
5. If you have a supported grayscale PET series, assign it to another pane. Select **Hot** and **Viridis**, adjust **Min** and **Max**, and use the auto-range button. The pixel readout uses the declared PET units. Switching back to CT restores its controls. In the native renderer, the original **Green** and **Magenta** options use the grayscale fallback.
6. Double-click a collage pane to maximize it and double-click again to restore the layout. With a populated pane selected, turn the grid icon off and back on. The selected image should occupy the single pane, and the other assignments should return when the layout expands. Viewport snapshots are available in memory for integration. Persistent project save and restore are scheduled separately.

## Linux

Run in the review checkout. A desktop session is required for interactive use.

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-local-intake.txt -e .
.venv/bin/python -m pip check
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m voxaview
```

## Local formats

| Format | Reader behavior |
| --- | --- |
| Classic or enhanced grayscale DICOM | Implicit and explicit VR little endian, explicit VR big endian, deflated explicit VR little endian and RLE Lossless. Physical geometry and linear intensity calibration are required for display. A missing linear transform defaults to identity. Enhanced single-object stacks retain frame order. Shared and per-frame geometry, window and intensity tags are honored. JPEG 2000 Lossless also works with a compatible pydicom decoder installed. Other JPEG-family transfer syntaxes, separate nonlinear mappings, color, SEG, overlapping planes and time/multi-echo stacks sharing positions are rejected. |
| NIfTI-1/2 scalar 3D (`.nii`, `.nii.gz`) | Every selection goes through role review. The Image role uses the CT reference convention (HU, initial W/L 400/40). Uses the scaled array and converts the RAS affine to the LPS grid. Rotations, flips and orthogonal oblique grids are supported. Sheared reference grids and explicitly non-millimetre spatial units are rejected. Unspecified NIfTI units follow the reader's millimetre convention. |
| NRRD and detached NHDR | Scalar 3D volumes retain ITK voxel order, spacing and direction. Keep the referenced payload beside its header or at its declared location. Intensity units come from metadata and default to “Value.” Spatial coordinates use the millimetre convention. |
| Segmentation role | Review an exact-shape, affine-compatible image or choose an independent plan. No resampling occurs. A missing declared physical grid prevents background matching. |

## Optional developer fixtures

The test suite creates its own temporary images. To create a separate example folder for visual inspection, run the following command from the checkout in Anaconda Prompt. The generator prints the new folder's location.

```bat
python tests\fixtures\generate_scalar_fixture.py --output "%TEMP%\voxaview-test-%RANDOM%-%RANDOM%"
```

The generated folder includes classic and enhanced DICOM, NIfTI and NRRD examples. “Enhanced phantom” is the series description in generated test data. Normal startup opens the local sign-in and workstation. You can use your own supported studies for all multiview review steps.

## Validation environment

Automated tests exercise generated disk images, Qt events and actual application startup on Linux. Interactive Windows acceptance is pending.
