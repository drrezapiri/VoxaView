# VoxaView

VoxaView 0.1.0.dev0 is a native Qt medical imaging workstation for research and education. This development build opens classic, uncompressed, single-frame grayscale DICOM studies with axial or oblique-axial geometry. It includes local sign-in, a study selector, series thumbnails, a native image viewport, window/level, zoom, pan, fit/reset, layout preferences and a diagnostic console.

## First run on Windows

Install 64-bit Python 3.11 with the Windows Python launcher. Download the source ZIP. From PowerShell, unpack into a fresh directory.

```powershell
Expand-Archive "$HOME\Downloads\VoxaView_CP01.zip" -DestinationPath "$HOME\VoxaView-CP01"
Set-Location "$HOME\VoxaView-CP01\VoxaView"
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -c requirements-cp01.txt -e .
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe tests\fixtures\generate_dicom_fixture.py --output ..\cp01-fixture
.\.venv\Scripts\python.exe -m voxaview
```

Later sessions in the same extraction use the existing environment.

```powershell
Set-Location "$HOME\VoxaView-CP01\VoxaView"
.\.venv\Scripts\python.exe -m voxaview
```

## Source checkout and subsequent updates

For a review checkout from the supplied Git bundle, place the bundle in Downloads. The bundle contains the development branch and its base history. The checkout can be used without GitHub credentials.

```powershell
git clone --branch task-006-native-dicom-foundation "$HOME\Downloads\VoxaView_CP01.bundle" VoxaView
Set-Location VoxaView
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -c requirements-cp01.txt -e .
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m voxaview
```

If an updated review bundle is supplied, use the following in this checkout after downloading the newer bundle to the same location.

```powershell
git fetch origin task-006-native-dicom-foundation
git merge --ff-only FETCH_HEAD
.\.venv\Scripts\python.exe -m pip install -c requirements-cp01.txt -e .
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m voxaview
```

## Linux

Run from the extracted VoxaView directory using 64-bit Python 3.11. PySide6 uses the native platform plugin and requires a working graphical session for interactive use.

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -c requirements-cp01.txt -e .
.venv/bin/python -m pip check
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tests/fixtures/generate_dicom_fixture.py --output ../cp01-fixture
.venv/bin/python -m voxaview
```

## Review the fixture

1. Create a local test account with a nonempty password. Try showing and hiding the password and signing in with Remember me. The account files are in the current OS profile, under `%LOCALAPPDATA%\VoxaView\Auth` on Windows and `~/.voxaview/Auth` on Linux. Logs are in the sibling Logs directory.
2. Choose **File → Open Directory** and open the generated `cp01-fixture` folder. Choose **Phantom study 1**. It contains two five-image series. The second uses MONOCHROME1. **Phantom study 2** contains one five-image series. File → Open File accepts an explicit multi-file selection. The fixture generator requires an empty output directory.
3. In study 1, select **Calibration 1**. The first slice starts at patient coordinates (10, 20, 30) mm. Its corner pixel is −850 HU. At row 24, column 31 (zero-based), the calibrated value is 50 HU. Moving one slice forward adds 2 HU. Pixels are 1.5 mm high and 0.75 mm wide. The whole displayed image is two-thirds as wide as it is high.
4. Use the wheel, vertical slider, arrow keys or Page Up/Down to navigate. Left-drag adjusts W/L. Try Lung and Custom on the toolbar. Right- or middle-drag pans. Ctrl+wheel and +/− zoom. The Fit button, double-click and R restore the view. Move the pointer across the image to read calibrated values and patient coordinates.
5. Toggle Dark UI and the side panels. Open Help → Debug Console and About. Cancel a file chooser or select an invalid file, then verify the current image remains visible. Try logging out and signing in again, then closing and restarting.

## Scope of verification

The fixture and automated Qt checks run on Linux. Windows CPython 3.11 x64 wheels were resolved. An interactive Windows desktop review remains outstanding. The application rejects compressed or enhanced/multiframe images, unsupported calibration mappings, inconsistent in-plane geometry and overlapping slice positions. Classic files must include physical geometry for the native display. Other image formats, editing and advanced palettes are outside this build. The external login artwork is omitted pending asset clearance. The runtime depends on NumPy, pydicom and the PySide6 Essentials Qt binding with shiboken6. No model or model service is required.
