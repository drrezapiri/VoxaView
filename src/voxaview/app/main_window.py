# Copyright (c) 2026 Reza Piri.
from voxaview.app.qt import (
    QApplication,
    QColor,
    QComboBox,
    QDialog,
    QFileDialog,
    QFont,
    QFrame,
    QHBoxLayout,
    QImage,
    QKeyEvent,
    QKeySequence,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPixmap,
    QPushButton,
    QRect,
    QSettings,
    QSignalBlocker,
    QSize,
    QSizePolicy,
    QSlider,
    QSplitter,
    QTabWidget,
    QTimer,
    QVBoxLayout,
    QWidget,
    Qt,
)

from pathlib import Path
import re
import warnings
import numpy as np
from voxaview import __version__
from voxaview.app.diagnostics import VoxaViewDebugConsoleDialog
from voxaview.app.icons import create_viewport_control_icon
from voxaview.app.layout import WorkstationLayout
from voxaview.app.session import VoxaViewAuthDialog
from voxaview.data.local_io import discover, IntakeError, patient_position
from voxaview.data.local_io import file_signature
from voxaview.data.series import classify, append_studies, reference_signatures
from voxaview.data.volumes import load_volume
from voxaview.viewer.intake_dialogs import IntakeDialogs
from voxaview.viewer.axial import Nav2AxialEngine
from voxaview.viewer.browser import SeriesBrowser, SeriesListWidget
from voxaview.viewer.controls import DisplayControls, ViewToolPalette, RightPaletteSelector
from voxaview.viewer.navigation import Nav2NavigationCore
from voxaview.viewer.viewport import DicomImageWidget


class Workstation(QMainWindow, WorkstationLayout, SeriesBrowser, DisplayControls, IntakeDialogs):
    def __init__(self, manager, username, log, settings=None):
        super().__init__()
        self.auth_manager = manager
        self.authenticated_username = username
        self.log = log
        self.app_settings = settings or QSettings("VoxaView", "VoxaView")
        self.dark_ui_enabled = self.app_settings.value("appearance/dark_ui", False, type=bool)
        self.debug_console = None
        self.selected_series = {}
        self.series_edit_states = {}
        self.role_plans = {}
        self.studies = {}
        self.study_key = None
        self.study = None
        self.series_source_types = {}
        self.navigation = Nav2NavigationCore(1)
        self.engine = Nav2AxialEngine()
        self.frame = None
        self.tool_mode = "window_level"
        self.setWindowTitle("VoxaView")
        self.resize(1400, 850)
        self.image_widget = DicomImageWidget(self)
        self.build_controls()
        self.build_workstation()
        self.build_menus()
        self.set_dark_ui_enabled(self.dark_ui_enabled)
        self.viewport_toolbar.setEnabled(False)
        self.right_palette_container.setEnabled(False)
        self.image_widget.setFocus()

    def build_workstation(self):
        self.series_list = SeriesListWidget(self)
        self.series_list.setObjectName("SeriesBrowser")
        # UI Step 3: series cards are intentionally image-dominant. The
        # thumbnail is the primary visual cue; text is limited to the
        # series name plus one compact modality/count line.
        self.series_list.setMinimumWidth(0)
        self.series_list.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding
        )
        self.series_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.series_list.setIconSize(QSize(128, 128))
        self.series_list.setSpacing(5)
        self.series_list.setWordWrap(False)
        self.series_list.setUniformItemSizes(True)
        self.series_list.setSelectionMode(
            QListWidget.SelectionMode.SingleSelection
        )
        self.series_list.setTextElideMode(
            Qt.TextElideMode.ElideRight
        )
        self.series_list.setStyleSheet(
            """
            QListWidget::item {
                padding: 5px;
                font-size: 10px;
                margin: 2px 0px;
                border: 1px solid rgba(128, 128, 128, 55);
                border-radius: 6px;
            }
            QListWidget::item:selected {
                font-weight: 600;
                border: 1px solid rgba(45, 135, 245, 210);
            }
            """
        )
        self.series_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.series_list.customContextMenuRequested.connect(self.show_series_browser_context_menu)
        self.series_list.currentRowChanged.connect(self.select_series)
        left_widget = QWidget()
        left_widget.setObjectName("SeriesPanel")
        normal_series_layout = QVBoxLayout(left_widget)
        normal_series_layout.setContentsMargins(4, 4, 4, 4)
        normal_series_layout.setSpacing(4)
        series_title = QLabel("Studies / Series")
        series_title.setObjectName("SectionTitle")
        series_title.setAlignment(
            Qt.AlignmentFlag.AlignLeft
            | Qt.AlignmentFlag.AlignVCenter
        )
        normal_series_layout.addWidget(series_title)
        self.study_combo = QComboBox()
        self.study_combo.setAccessibleName("Study")
        self.study_combo.currentIndexChanged.connect(self.select_study)
        self.study_combo.hide()
        normal_series_layout.addWidget(self.study_combo)
        normal_series_layout.addWidget(self.series_list, 1)
        self.open_button = QPushButton()
        self.open_button.clicked.connect(self.open_files)
        series_actions_row = QHBoxLayout()
        series_actions_row.setContentsMargins(0, 2, 0, 0)
        series_actions_row.setSpacing(6)

        self.open_button.setText("")
        self.open_button.setObjectName("SeriesActionButton")
        self.open_button.setProperty("primary", True)
        self.open_button.setProperty("compact", True)
        self.open_button.setIcon(create_viewport_control_icon("open", 20))
        self.open_button.setIconSize(QSize(20, 20))
        self.open_button.setFixedSize(36, 36)
        self.open_button.setAccessibleName("Open File")
        self.open_button.setToolTip("Open File (Ctrl+O). Use File > Open Directory for folders.")

        series_actions_row.addWidget(self.open_button)
        series_actions_row.addStretch()
        normal_series_layout.addLayout(series_actions_row)
        self.slice_slider = QSlider(Qt.Orientation.Vertical)
        self.slice_slider.setRange(0, 0)
        self.slice_slider.setValue(0)
        self.slice_slider.setInvertedAppearance(True)
        self.slice_slider.setInvertedControls(True)
        self.slice_slider.setMinimumWidth(28)
        self.slice_slider.valueChanged.connect(self.slider_slice_changed)

        self.image_tabs = QTabWidget()
        self.image_tabs.setObjectName("ImageTabs")
        self.reference_tab = QWidget()
        reference_tab_layout = QHBoxLayout(self.reference_tab)
        reference_tab_layout.setContentsMargins(0, 0, 0, 0)
        active_frame = QFrame()
        active_frame.setObjectName("CollageViewportFrame")
        active_frame.setProperty("activeViewport", True)
        cell_layout = QVBoxLayout(active_frame)
        cell_layout.setContentsMargins(2, 2, 2, 2)
        cell_layout.addWidget(self.image_widget)
        reference_tab_layout.addWidget(active_frame)
        self.image_tabs.addTab(self.reference_tab, "Reference")
        image_and_slider = QHBoxLayout()
        image_and_slider.setContentsMargins(0, 0, 0, 0)
        image_and_slider.addWidget(self.image_tabs, 1)
        image_and_slider.addWidget(self.slice_slider)
        right_layout = QVBoxLayout()
        right_layout.setContentsMargins(4, 0, 4, 4)
        right_layout.setSpacing(4)
        right_layout.addWidget(self.viewport_toolbar)
        right_layout.addLayout(image_and_slider, 1)
        right_widget = QWidget()
        right_widget.setObjectName("ViewportPanel")
        right_widget.setMinimumWidth(0)
        right_widget.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding
        )
        right_widget.setLayout(right_layout)

        # Main workstation: one splitter owns all horizontal allocation.
        # Series and Tools are fully collapsible; the image viewport remains
        # the stable center pane and receives spare width.
        self.right_palette_container = QWidget()
        self.right_palette_container.setObjectName("RightPaletteContainer")
        self.right_palette_container.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        palette_layout = QVBoxLayout(self.right_palette_container)
        palette_layout.setContentsMargins(0, 0, 0, 0)
        palette_layout.setSpacing(3)
        palette_layout.addWidget(RightPaletteSelector(self, ""))
        self.view_palette = ViewToolPalette(self)
        self.view_palette.setMinimumWidth(0)
        palette_layout.addWidget(self.view_palette, 1)
        self.main_workstation_splitter = QSplitter(
            Qt.Orientation.Horizontal
        )
        self.main_workstation_splitter.setObjectName(
            "MainWorkstationSplitter"
        )
        self.main_workstation_splitter.setChildrenCollapsible(True)
        # v285: wider handles host always-available side-panel toggle buttons.
        self.main_workstation_splitter.setHandleWidth(22)
        self.main_workstation_splitter.addWidget(left_widget)
        self.main_workstation_splitter.addWidget(right_widget)
        self.main_workstation_splitter.addWidget(
            self.right_palette_container
        )
        self.main_workstation_splitter.setCollapsible(0, True)
        self.main_workstation_splitter.setCollapsible(1, False)
        self.main_workstation_splitter.setCollapsible(2, True)
        self.main_workstation_splitter.setStretchFactor(0, 0)
        self.main_workstation_splitter.setStretchFactor(1, 1)
        self.main_workstation_splitter.setStretchFactor(2, 0)

        splitter_restored = False
        try:
            saved_splitter_state = self.app_settings.value(
                "ui/main_workstation_splitter_state",
                None
            )
            if saved_splitter_state is not None:
                splitter_restored = bool(
                    self.main_workstation_splitter.restoreState(
                        saved_splitter_state
                    )
                )
        except Exception:
            splitter_restored = False

        if not splitter_restored:
            self.main_workstation_splitter.setSizes([
                200,
                1200,
                320
            ])

        self.main_workstation_splitter.splitterMoved.connect(
            self.save_main_workstation_splitter_state
        )

        # v285: Series and Tools can already collapse to zero width. Put the
        # explicit collapse/expand controls in the splitter handles themselves
        # so the control remains reachable even while its side panel is hidden.
        self.main_workstation_splitter.splitterMoved.connect(
            self._update_main_workstation_side_toggle_buttons
        )
        self._install_main_workstation_side_toggle_buttons()
        QTimer.singleShot(
            0,
            self._update_main_workstation_side_toggle_buttons
        )

        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        main_layout.addWidget(
            self.main_workstation_splitter
        )

        main_row_widget = QWidget()
        main_row_widget.setObjectName("WorkstationMainRow")
        main_row_widget.setLayout(main_layout)
        shell_layout = QVBoxLayout()
        shell_layout.setContentsMargins(5, 5, 5, 5)
        shell_layout.setSpacing(5)
        shell_layout.addWidget(main_row_widget, 1)

        container = QWidget()
        container.setObjectName("WorkstationCentral")
        container.setLayout(shell_layout)

        self.setCentralWidget(container)

    def build_menus(self):
        menu = self.menuBar().addMenu("&File")
        menu.addAction("Open File...", self.open_files, QKeySequence("Ctrl+O"))
        menu.addAction("Open Directory...", self.open_directory)
        self.plans_action = menu.addAction("Reviewed Segmentation Plans…", self.show_role_plans)
        self.plans_action.setEnabled(False)
        menu.addSeparator()
        menu.addAction("Log Out...", self.logout_current_user)
        menu.addAction("Exit", self.close, QKeySequence("Ctrl+Q"))
        view = self.menuBar().addMenu("&View")
        self.menu_dark_ui_action = view.addAction("Radiology Dark UI")
        self.menu_dark_ui_action.setCheckable(True)
        self.menu_dark_ui_action.toggled.connect(self.set_dark_ui_enabled)
        help_menu = self.menuBar().addMenu("&Help")
        help_menu.addAction("Debug Console...", self.show_debug_console)
        help_menu.addAction("About VoxaView...", self.show_about)
        user_label = self.status_user_label = QLabel(f"User: {self.authenticated_username}")
        user_label.setTextFormat(Qt.TextFormat.PlainText)
        self.statusBar().addPermanentWidget(user_label)
        self.logout_button = QPushButton("Log out")
        self.logout_button.setObjectName("LogoutStatusButton")
        self.logout_button.setFlat(True)
        self.logout_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.logout_button.clicked.connect(self.logout_current_user)
        self.statusBar().addPermanentWidget(self.logout_button)
        self.status_slice_label = QLabel("Slice: —")
        self.status_wl_label = QLabel("W/L: Auto")
        self.status_pixel_label = QLabel()
        self.theme_toggle_button = QPushButton("Dark UI")
        self.theme_toggle_button.setCheckable(True)
        self.theme_toggle_button.toggled.connect(self.set_dark_ui_enabled)
        self.status_plane_label = QLabel("Plane: Axial")
        for widget in (QLabel("Tool: W/L"), self.status_plane_label, self.status_slice_label,
                       self.status_wl_label, self.status_pixel_label, self.theme_toggle_button):
            self.statusBar().addPermanentWidget(widget)

    def show_about(self):
        QMessageBox.about(self, "About VoxaView", f"VoxaView {__version__}\n"
                          "Medical imaging research and educational software.\nDeveloper: Reza Piri")

    def show_debug_console(self):
        if self.debug_console is None:
            self.debug_console = VoxaViewDebugConsoleDialog(self.log, self)
        self.debug_console.show()
        self.debug_console.raise_()

    def open_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Open File", "", "Supported Imaging Files (*.dcm *.dicom *.nii *.nii.gz *.nrrd *.nhdr);;"
                                            "NIfTI (*.nii *.nii.gz);;NRRD (*.nrrd *.nhdr);;DICOM (*.dcm *.dicom);;All Files (*)")
        return self.open_paths(paths, mode=None)

    def open_directory(self):
        path = QFileDialog.getExistingDirectory(self, "Open Directory")
        return self.open_paths([path] if path else [], mode=None)

    def show_error(self, reason):
        self.log.append("WARNING", reason, source="DICOM")
        self.statusBar().showMessage(reason, 10000)
        QMessageBox.warning(self, "Open Imaging Data", reason)

    def collect_loaded_reference_signatures(self):
        return reference_signatures(self.studies)

    def show_role_plans(self):
        rows = []
        for path, target in self.role_plans.items():
            label = target
            if isinstance(target, tuple):
                key, uid = target
                label = self.studies[key].info[uid]["description"]
            rows.append(f"{Path(path).name} → {label}")
        QMessageBox.information(self, "Reviewed Segmentation Plans",
                                "Session plans only. No mask pixels are loaded.\n\n" + "\n".join(rows))

    def confirm_discard_plans(self):
        if not self.role_plans:
            return True
        buttons = QMessageBox.StandardButton
        return QMessageBox.question(self, "Unsaved Series Changes",
            "Discard reviewed segmentation plans for this session?", buttons.Discard | buttons.Cancel,
            buttons.Cancel) == buttons.Discard

    def open_paths(self, paths, mode="replace"):
        if not paths:
            return False
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                dicom, nrrd, candidates, ignored = classify(paths)
                if mode is None:
                    mode = self.choose_unified_open_mode()
                if mode not in ("add", "replace"):
                    return False
                reviewed = self.review_unified_nifti_roles(candidates, mode == "add", len(nrrd) + bool(dicom))
                if reviewed is None:
                    return False
                incoming = discover(dicom) if dicom else {}
                for path in [*nrrd, *(Path(c["path"]) for c in reviewed if c["role"] == "image")]:
                    key, study = load_volume(path)
                    incoming[key] = study
                for candidate in reviewed:
                    if file_signature(Path(candidate["path"])) != candidate["file_signature"]:
                        raise IntakeError("A NIfTI changed during role review. Reopen the selection.")
                plans = self.role_plans.copy() if mode == "add" else {}
                protected = {t for t in plans.values() if isinstance(t, tuple)}
                studies = append_studies(self.studies, incoming, protected) if mode == "add" else incoming
                masks = [c for c in reviewed if c["role"] == "segmentation"]
                signatures = reference_signatures(studies) if masks else []
                kept_plans = 0
                for candidate in masks:
                    target = self.choose_matching_reference_for_nifti(candidate, signatures)
                    if target:
                        plan = (target["study_key"], target["uid"])
                    elif candidate["open_target_kind"] == "independent" or self.confirm_independent_plan():
                        plan = "Independent"
                    else:
                        continue
                    plans[candidate["path"]] = plan
                    kept_plans += 1
                if not incoming and not kept_plans:
                    return False
                # A plan alone never removes an existing intensity background.
                if not incoming and mode == "replace" and self.studies:
                    studies = self.studies
                key = None
                if incoming:
                    choices = [(k, u) for k, item in incoming.items() for u in item.series]
                    key, uid = choices[0]
                    if mode == "add":
                        key, uid = next(((k, u) for k, u in choices
                                         if k not in self.studies or u not in self.studies[k].series), (key, uid))
                    prepared = self.prepare_study(studies[key], uid, restore=(mode == "add"), key=key)
                if mode == "replace" and not self.confirm_discard_plans():
                    return False
        except IntakeError as error:
            self.show_error(str(error))
            return False
        except Exception:
            self.show_error("The selected imaging data could not be opened. Check the files and geometry.")
            return False
        if mode == "add":
            self.cache_current_series_view()
        elif incoming:
            self.selected_series.clear()
            self.series_edit_states.clear()
        self.role_plans = plans
        self.plans_action.setEnabled(bool(plans))
        self.studies = studies
        if key is not None:
            with QSignalBlocker(self.study_combo):
                self.study_combo.clear()
                for ordinal, (study_key, study) in enumerate(studies.items(), 1):
                    self.study_combo.addItem(f"{ordinal}. {study.label}", study_key)
                self.study_combo.setCurrentIndex(list(studies).index(key))
            self.study_combo.setVisible(len(studies) > 1)
            self.install_study(key, prepared)
        self.log.append("INFO", "Local imaging selection reviewed.", source="Import")
        summary = f"Open completed. {ignored} unsupported file(s) ignored."
        if plans:
            summary += f" {len(plans)} segmentation plan(s) retained for this session. No mask pixels loaded."
        self.statusBar().showMessage(summary, 8000)
        return True

    def cache_current_series_view(self):
        if self.frame is None:
            return
        self.series_edit_states[self.study_key, self.frame.series_uid] = self.current_view_state()

    def current_view_state(self):
        w = self.image_widget
        uid = self.frame.series_uid
        plane = self.slice_slider.value()
        frames = self.study.planes.get(uid)
        return dict(slice=plane, width_level=self.window_level(),
                    preset=self.viewport_window_combo.currentText(), zoom=w.zoom_factor,
                    pan=w.pan_offset, sop=str(self.frame.dataset.SOPInstanceUID),
                    frame_number=frames[plane][1] if frames else None)

    def saved_state(self, study, key, uid):
        if self.frame and (key, uid) == (self.study_key, self.frame.series_uid):
            state = self.current_view_state()
        else:
            state = self.series_edit_states.get((key, uid), {})
        plane = min(state.get("slice", 0), study.count(uid)-1)
        if state and uid in study.planes:
            # An append can move the selected physical plane in a sorted stack.
            plane = next((i for i, (_, number, ds) in enumerate(study.planes[uid])
                          if str(ds.SOPInstanceUID) == state["sop"] and number == state["frame_number"]), plane)
        return state, plane

    def prepare_study(self, study, uid=None, restore=True, key=None):
        engine = Nav2AxialEngine()
        thumbs = []
        for i, series_uid in enumerate(study.series):
            frame = study.read_frame(engine, i, study.count(series_uid)//2)
            thumbs.append(self.create_series_thumbnail_from_array(
                frame.image, frame.photometric, frame.window_center, frame.window_width, 128))
        uid = uid or self.selected_series.get(key) or next(iter(study.series))
        index = list(study.series).index(uid)
        state, plane = self.saved_state(study, key, uid) if restore else ({}, 0)
        return engine, thumbs, index, plane, study.read_frame(engine, index, plane), state

    def install_study(self, key, prepared):
        engine, thumbnails, index, plane, frame, state = prepared
        self.engine.clear()
        self.engine = engine
        self.study_key = key
        self.study = self.studies[key]
        self.series_source_types = self.study.source_types
        self.navigation.clear_cell(0)
        with QSignalBlocker(self.series_list):
            self.series_list.clear()
            for uid, thumb in zip(self.study.series, thumbnails):
                self.add_series_browser_item(uid, self.study.info[uid], self.study.count(uid), thumb)
            self.series_list.setCurrentRow(index)
        self.assign_frame(index, frame, plane, state)
        self.viewport_toolbar.setEnabled(True)
        self.right_palette_container.setEnabled(True)

    def select_study(self, index):
        keys = list(self.studies)
        if not 0 <= index < len(keys):
            return
        key = keys[index]
        try:
            prepared = self.prepare_study(self.studies[key], key=key)
        except Exception:
            with QSignalBlocker(self.study_combo):
                self.study_combo.setCurrentIndex(keys.index(self.study_key))
            self.show_error("The selected study is no longer readable.")
            return
        self.cache_current_series_view()
        self.install_study(key, prepared)

    def select_series(self, index):
        if self.study is None or not 0 <= index < len(self.study.series):
            return
        uid = list(self.study.series)[index]
        try:
            state, plane = self.saved_state(self.study, self.study_key, uid)
            frame = self.study.read_frame(self.engine, index, plane)
        except Exception:
            with QSignalBlocker(self.series_list):
                self.series_list.setCurrentRow(self.navigation.cell(0).series_index)
            self.show_error("The selected series is no longer readable.")
            return
        self.cache_current_series_view()
        self.assign_frame(index, frame, plane, state)

    def assign_frame(self, index, frame, plane, state):
        self.frame = frame
        self.selected_series[self.study_key] = frame.series_uid
        self.image_widget.reset_view()
        if state:
            self.image_widget.zoom_factor = state["zoom"]
            self.image_widget.pan_offset = state["pan"]
        self.navigation.assign_series(0, index, context={
            "series_index": index, "slice": plane, "orientation": "axial",
            "zoom": self.image_widget.zoom_factor,
            "pan": (self.image_widget.pan_offset.x(), self.image_widget.pan_offset.y()),
        })
        self.navigation.select_cell(0)
        self.image_widget.drag_mode = None
        directions = np.array(frame.dataset.ImageOrientationPatient).reshape(2, 3)
        normal = np.cross(*directions)
        self.status_plane_label.setText("Plane: " + ("Sagittal", "Coronal", "Axial")[np.argmax(abs(normal))])
        cache = self.study.volumes.get(frame.series_uid)
        if cache and not cache["physical_grid"]:
            self.status_plane_label.setText("Plane: Native grid")
        with QSignalBlocker(self.slice_slider):
            self.slice_slider.setRange(0, self.study.count(frame.series_uid)-1)
            self.slice_slider.setValue(plane)
        with QSignalBlocker(self.viewport_window_combo):
            self.viewport_window_combo.clear()
            self.viewport_window_combo.addItems(
                ["Auto"] + (list(self.presets) if frame.modality == "CT" else []) + ["Custom"])
        for button in (self.lung_button, self.mediastinum_button, self.bone_button, self.abdomen_button,
                       self.vascular_liver_button, self.cns_button, self.stroke_button, self.hemorrhage_button):
            button.setEnabled(frame.modality == "CT")
        self.viewport_custom_wl_container.hide()
        if state:
            self.set_window_level(*state["width_level"], preset=state["preset"])
        else:
            self.set_auto_window()

    def slider_slice_changed(self, index):
        if self.frame is None:
            return
        cell = self.navigation.cell(0)
        try:
            frame = self.study.read_frame(self.engine, cell.series_index, index)
        except Exception:
            with QSignalBlocker(self.slice_slider):
                self.slice_slider.setValue(cell.slice_index)
            self.show_error("The selected DICOM frame is no longer readable.")
            return
        self.frame = frame
        self.navigation.set_slice(0, index)
        if (self.viewport_window_combo.currentText() == "Auto" and
                self.study.planes.get(frame.series_uid) and self.study.planes[frame.series_uid][index][1] is not None):
            self.set_auto_window()
        else:
            self.render_frame()

    def change_slice(self, step):
        self.slice_slider.setValue(self.slice_slider.value() + step)

    def get_current_view_spacing(self):
        return tuple(self.frame.dataset.PixelSpacing) if self.frame is not None else (1, 1)

    def show_pixel_value(self, point):
        if self.frame is None or point is None:
            self.status_pixel_label.clear()
            return
        row, column = int(point.y()), int(point.x())
        ds = self.frame.dataset
        value = self.frame.image[row, column]
        unit = str(getattr(ds, "RescaleType", "") or getattr(ds, "Units", ""))
        cache = self.study.volumes.get(self.frame.series_uid)
        if cache and not cache["physical_grid"]:
            self.status_pixel_label.setText(f"{value:g} {unit}   Voxel: {column}, {row}, {self.slice_slider.value()}")
            return
        xyz = patient_position(ds, row, column)
        self.status_pixel_label.setText(
            f"{value:g} {unit}   XYZ: {xyz[0]:.1f}, {xyz[1]:.1f}, {xyz[2]:.1f} mm")

    def zoom_active_image(self):
        self.image_widget.zoom_in()

    def zoom_out_active_image(self):
        self.image_widget.zoom_out()

    def reset_active_image_view(self):
        self.image_widget.reset_view()

    def set_tool_mode(self, mode):
        self.tool_mode = mode
        self.viewport_wl_button.setChecked(True)

    def is_pet(self):
        return self.frame is not None and self.frame.modality in ("PT", "PET")

    def set_auto_window(self):
        if self.frame is None:
            return
        if self.is_pet():
            low, high = self.engine.default_pet_range(self.frame)
            center, width = (high+low)*0.5, high-low
        else:
            center, width = self.engine.default_window(self.frame)
        self.set_window_level(width, center, "Auto")

    presets = {"Abdomen": (400, 50), "Lung": (1500, -600), "Bone": (2000, 300),
               "Liver": (350, 50), "CNS": (80, 40), "Stroke": (40, 40)}

    def viewport_window_preset_changed(self, text):
        self.viewport_custom_wl_container.setVisible(text == "Custom")
        if text == "Auto":
            self.set_auto_window()
        elif text in self.presets:
            self.set_window_level(*self.presets[text], preset=text)

    def apply_manual_window(self):
        self.apply_fields(self.width_input, self.level_input)

    def apply_viewport_custom_window(self):
        self.apply_fields(self.viewport_custom_width_input, self.viewport_custom_level_input)

    def apply_fields(self, width_field, level_field):
        try:
            width, level = float(width_field.text()), float(level_field.text())
            if width <= 0 or not np.isfinite([width, level]).all():
                raise ValueError
        except ValueError:
            QMessageBox.warning(self, "Window / Level", "Enter a positive finite width and a finite level.")
            return
        self.set_window_level(width, level)

    def window_level(self):
        cell = self.navigation.cell(0)
        return cell.window_width, cell.window_center

    def set_window_level(self, width, level, preset="Custom"):
        if self.frame is None:
            return
        context = self.navigation.context_copy(0)
        context.update(window_width=width, window_center=level, window_level=level)
        self.navigation.update_cell_from_context(0, context, reason="Window / Level")
        with QSignalBlocker(self.viewport_window_combo):
            self.viewport_window_combo.setCurrentText(preset)
        self.viewport_custom_wl_container.setVisible(preset == "Custom")
        for field in (self.width_input, self.viewport_custom_width_input):
            field.setText(f"{width:g}")
        for field in (self.level_input, self.viewport_custom_level_input):
            field.setText(f"{level:g}")
        self.render_frame()

    def render_frame(self):
        width, level = self.window_level()
        gray = self.engine.to_uint8(self.frame, window_center=level, window_width=width)
        pixels = self.nav2_pet_colormap_rgb(gray, "Hot") if self.is_pet() else gray
        fmt = QImage.Format.Format_RGB888 if self.is_pet() else QImage.Format.Format_Grayscale8
        height, columns = gray.shape
        image = QImage(pixels.data, columns, height, pixels.strides[0], fmt).copy()
        self.image_widget.set_image(QPixmap.fromImage(image))
        index = self.navigation.cell(0).slice_index
        count = self.slice_slider.maximum()+1
        self.status_slice_label.setText(f"Slice: {index+1}/{count}")
        self.status_wl_label.setText(f"W/L: {width:g} / {level:g}")
        self.status_pixel_label.clear()
        self.image_widget.v321_debug_overlay_text = (
            f"Ser {self.frame.series_uid}\nStudy {self.frame.dataset.StudyInstanceUID}\nSlice {index+1}/{count}")

    def nav2_pet_colormap_rgb(
        self,
        gray,
        color_map
    ):
        """Convert an 8-bit PET image to RGB without adding a new dependency."""
        data = np.ascontiguousarray(gray, dtype=np.uint8)
        x = data.astype(np.float32) / 255.0
        key = re.sub(r"[^a-z0-9]+", "", str(color_map or "").strip().lower())

        def _rgb(r, g, b):
            stacked = np.stack((r, g, b), axis=-1)
            return np.ascontiguousarray(np.clip(stacked * 255.0, 0.0, 255.0), dtype=np.uint8)

        if key in {"", "gray", "grey", "grayscale", "greyscale", "bw", "blackwhite"}:
            return np.ascontiguousarray(np.stack((data, data, data), axis=-1), dtype=np.uint8)

        if "hot" in key or key in {"iron", "hotiron", "hotmetal"}:
            r = np.clip(3.0 * x, 0.0, 1.0)
            g = np.clip(3.0 * x - 1.0, 0.0, 1.0)
            b = np.clip(3.0 * x - 2.0, 0.0, 1.0)
            return _rgb(r, g, b)

        if key in {"cool", "coolmap"}:
            return _rgb(x, 1.0 - x, np.ones_like(x))

        if key in {"rainbow", "jet", "spectrum", "spectral"}:
            r = np.clip(1.5 - np.abs(4.0 * x - 3.0), 0.0, 1.0)
            g = np.clip(1.5 - np.abs(4.0 * x - 2.0), 0.0, 1.0)
            b = np.clip(1.5 - np.abs(4.0 * x - 1.0), 0.0, 1.0)
            return _rgb(r, g, b)

        # Lightweight anchor interpolation for common scientific maps.
        anchor_maps = {
            "viridis": (
                ((0.267, 0.005, 0.329), (0.230, 0.322, 0.546), (0.128, 0.567, 0.551), (0.369, 0.789, 0.383), (0.993, 0.906, 0.144))
            ),
            "plasma": (
                ((0.050, 0.030, 0.528), (0.494, 0.012, 0.658), (0.798, 0.280, 0.470), (0.973, 0.586, 0.252), (0.940, 0.975, 0.131))
            ),
            "inferno": (
                ((0.002, 0.001, 0.014), (0.258, 0.039, 0.406), (0.578, 0.148, 0.404), (0.865, 0.317, 0.226), (0.988, 0.998, 0.645))
            ),
            "magma": (
                ((0.001, 0.000, 0.014), (0.251, 0.038, 0.404), (0.550, 0.161, 0.506), (0.868, 0.288, 0.409), (0.987, 0.991, 0.750))
            ),
        }
        anchors = anchor_maps.get(key)
        if anchors is not None:
            points = np.linspace(0.0, 1.0, len(anchors), dtype=np.float32)
            flat = x.reshape(-1)
            channels = []
            for channel in range(3):
                values = np.array([item[channel] for item in anchors], dtype=np.float32)
                channels.append(np.interp(flat, points, values).reshape(x.shape))
            return _rgb(channels[0], channels[1], channels[2])

        # Unknown historical PET map names remain safe and visible.
        return np.ascontiguousarray(np.stack((data, data, data), axis=-1), dtype=np.uint8)

    def draw_viewport_corner_overlays(
        self,
        painter,
        image_widget
    ):
        """Draw compact v321 UID/CURRENT-XYZ diagnostic text over a viewport."""
        text = getattr(image_widget, "v321_debug_overlay_text", "")
        if not text:
            return
        painter.save()
        try:
            font = QFont()
            font.setPointSize(8)
            painter.setFont(font)
            metrics = painter.fontMetrics()
            lines = text.splitlines()
            width = max(metrics.horizontalAdvance(line) for line in lines) + 12
            height = metrics.height() * len(lines) + 10
            rect = QRect(8, 8, width, height)
            painter.fillRect(rect, QColor(0, 0, 0, 150))
            painter.setPen(QColor(230, 230, 230))
            painter.drawText(
                rect.adjusted(6, 5, -6, -5),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                text
            )
        finally:
            painter.restore()

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()

        if key in (
            Qt.Key.Key_Up,
            Qt.Key.Key_Left,
            Qt.Key.Key_PageUp
        ):
            self.change_slice(-1)

        elif key in (
            Qt.Key.Key_Down,
            Qt.Key.Key_Right,
            Qt.Key.Key_PageDown
        ):
            self.change_slice(1)

        elif key == Qt.Key.Key_R:
            self.image_widget.reset_view()

        elif key in (
            Qt.Key.Key_Plus,
            Qt.Key.Key_Equal
        ):
            self.image_widget.zoom_in()

        elif key == Qt.Key.Key_Minus:
            self.image_widget.zoom_out()

        else:
            super().keyPressEvent(event)

    def logout_current_user(self):
        if not self.confirm_discard_plans():
            return
        self.auth_manager.clear_remembered_session()
        if self.auth_manager.authenticate_remembered_session():
            QMessageBox.warning(self, "Log Out", "Could not revoke the remembered session.")
            return
        self.role_plans.clear()
        self.plans_action.setEnabled(False)
        if self.debug_console is not None:
            self.debug_console.hide()
        self.hide()
        app = QApplication.instance()
        app.setProperty("voxaview_authenticated_user", "")
        self.log.append("INFO", "Signed out.", source="Session")
        dialog = VoxaViewAuthDialog(self.auth_manager, __version__)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            if self.authenticated_username != dialog.authenticated_username:
                self.series_edit_states.clear()
                self.selected_series.clear()
                self.series_source_types = {}
                self.studies.clear()
                self.study_key = self.study = self.frame = None
                self.engine.clear()
                self.navigation.clear_cell(0)
                self.image_widget.set_image(None)
                self.series_list.clear()
                self.study_combo.clear()
                self.study_combo.hide()
                self.slice_slider.setRange(0, 0)
                self.status_slice_label.setText("Slice: —")
                self.status_wl_label.setText("W/L: Auto")
                self.status_pixel_label.clear()
                self.viewport_toolbar.setEnabled(False)
                self.right_palette_container.setEnabled(False)
            self.authenticated_username = dialog.authenticated_username
            self.status_user_label.setText(f"User: {self.authenticated_username}")
            app.setProperty("voxaview_authenticated_user", self.authenticated_username)
            self.show()
        else:
            self.close()
            app.quit()

    def closeEvent(self, event):
        if not self.confirm_discard_plans():
            event.ignore()
            return
        self.role_plans.clear()
        self.series_edit_states.clear()
        self.selected_series.clear()
        self.save_main_workstation_splitter_state()
        if self.debug_console is not None:
            self.debug_console.refresh_timer.stop()
            self.debug_console.close()
        self.engine.clear()
        self.navigation.clear_cell(0)
        self.studies.clear()
        self.study = self.frame = None
        self.image_widget.set_image(None)
        QApplication.instance().setProperty("voxaview_authenticated_user", "")
        self.log.append("INFO", "Workspace closed.", source="Session")
        super().closeEvent(event)
