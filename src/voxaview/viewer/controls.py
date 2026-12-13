# Copyright (c) 2026 Reza Piri.
from voxaview.app.qt import (
    QComboBox,
    QFrame,
    QDoubleSpinBox,
    QGridLayout,
    Qt,
    QSizePolicy,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSize,
    QVBoxLayout,
    QWidget,
)

from voxaview.app.icons import create_viewport_control_icon, create_right_palette_icon

class DisplayControls:
    def build_controls(self):

        # Window presets
        self.auto_button = QPushButton(
            "Auto"
        )
        self.lung_button = QPushButton(
            "Lung"
        )
        self.mediastinum_button = QPushButton(
            "Mediastinum"
        )
        self.bone_button = QPushButton(
            "Bone"
        )
        self.abdomen_button = QPushButton(
            "Abdomen"
        )
        self.vascular_liver_button = QPushButton(
            "Vascular Liver"
        )
        self.cns_button = QPushButton(
            "CNS"
        )
        self.stroke_button = QPushButton(
            "Stroke"
        )
        self.hemorrhage_button = QPushButton(
            "Hemorrhage"
        )

        self.auto_button.setToolTip(
            "Automatic window from the current image."
        )
        self.lung_button.setToolTip(
            "Lung preset: W 1500 / L -600"
        )
        self.mediastinum_button.setToolTip(
            "Mediastinum preset: W 350 / L 40"
        )
        self.bone_button.setToolTip(
            "Bone preset: W 2000 / L 300"
        )
        self.abdomen_button.setToolTip(
            "Abdomen preset: W 400 / L 50"
        )
        self.vascular_liver_button.setToolTip(
            "Vascular Liver preset: W 350 / L 50"
        )
        self.cns_button.setToolTip(
            "CNS preset: W 80 / L 40"
        )
        self.stroke_button.setToolTip(
            "Stroke preset: W 40 / L 40"
        )
        self.hemorrhage_button.setToolTip(
            "Hemorrhage preset: W 80 / L 40"
        )

        self.auto_button.clicked.connect(
            self.set_auto_window
        )
        self.lung_button.clicked.connect(
            lambda:
            self.set_window_level(
                1500,
                -600
            )
        )
        self.mediastinum_button.clicked.connect(
            lambda:
            self.set_window_level(
                350,
                40
            )
        )
        self.bone_button.clicked.connect(
            lambda:
            self.set_window_level(
                2000,
                300
            )
        )
        self.abdomen_button.clicked.connect(
            lambda:
            self.set_window_level(
                400,
                50
            )
        )
        self.vascular_liver_button.clicked.connect(
            lambda:
            self.set_window_level(
                350,
                50
            )
        )
        self.cns_button.clicked.connect(
            lambda:
            self.set_window_level(
                80,
                40
            )
        )
        self.stroke_button.clicked.connect(
            lambda:
            self.set_window_level(
                40,
                40
            )
        )
        self.hemorrhage_button.clicked.connect(
            lambda:
            self.set_window_level(
                80,
                40
            )
        )

        # Manual W/L
        self.width_input = QLineEdit()
        self.width_input.setPlaceholderText("Width")
        self.width_input.setFixedWidth(85)

        self.level_input = QLineEdit()
        self.level_input.setPlaceholderText("Level")
        self.level_input.setFixedWidth(85)

        self.apply_wl_button = QPushButton("Apply")
        self.apply_wl_button.clicked.connect(self.apply_manual_window)
        self.width_input.returnPressed.connect(self.apply_manual_window)
        self.level_input.returnPressed.connect(self.apply_manual_window)

        # View controls
        self.zoom_in_button = QPushButton("Zoom +")
        self.zoom_out_button = QPushButton("Zoom -")
        self.reset_view_button = QPushButton("Reset View")

        self.zoom_in_button.clicked.connect(
            self.zoom_active_image
        )
        self.zoom_out_button.clicked.connect(
            self.zoom_out_active_image
        )
        self.reset_view_button.clicked.connect(
            self.reset_active_image_view
        )
        self.viewport_toolbar = QFrame()
        self.viewport_toolbar.setObjectName("ViewportToolbar")

        viewport_toolbar_layout = QHBoxLayout()
        viewport_toolbar_layout.setContentsMargins(6, 4, 6, 4)
        viewport_toolbar_layout.setSpacing(4)

        def make_view_icon_button(icon_key, tooltip, checkable=False):
            button = QPushButton("")
            button.setObjectName("ViewportToolButton")
            button.setCheckable(bool(checkable))
            button.setFixedSize(31, 30)
            button.setIcon(create_viewport_control_icon(icon_key, 18))
            button.setIconSize(QSize(18, 18))
            button.setToolTip(str(tooltip))
            return button

        # Icon-only quick actions.
        self.viewport_wl_button = make_view_icon_button(
            "window_level",
            "Window / Level tool — left-drag on the image.",
            checkable=True
        )
        self.viewport_wl_button.setChecked(True)
        self.viewport_wl_button.clicked.connect(
            lambda checked=False: self.set_tool_mode("window_level")
        )

        self.viewport_zoom_out_button = make_view_icon_button(
            "zoom_out",
            "Zoom out"
        )
        self.viewport_zoom_out_button.clicked.connect(
            self.zoom_out_active_image
        )

        self.viewport_zoom_in_button = make_view_icon_button(
            "zoom_in",
            "Zoom in"
        )
        self.viewport_zoom_in_button.clicked.connect(
            self.zoom_active_image
        )

        self.viewport_reset_button = make_view_icon_button(
            "fit",
            "Fit image to viewport / reset zoom and pan"
        )
        self.viewport_reset_button.clicked.connect(
            self.reset_active_image_view
        )

        for button in (self.viewport_wl_button, self.viewport_zoom_out_button,
                       self.viewport_zoom_in_button, self.viewport_reset_button):
            viewport_toolbar_layout.addWidget(button)
        viewport_separator_1 = QFrame()
        viewport_separator_1.setObjectName("ViewportToolbarSeparator")
        viewport_separator_1.setFrameShape(QFrame.Shape.VLine)
        viewport_separator_1.setFrameShadow(QFrame.Shadow.Plain)
        viewport_toolbar_layout.addWidget(viewport_separator_1)
        self.viewport_collage_button = make_view_icon_button(
            "layout",
            "Enable / disable multi-view collage",
            checkable=True
        )
        self.viewport_collage_button.setChecked(False)
        self.viewport_collage_button.toggled.connect(
            self.toggle_collage_mode
        )
        viewport_toolbar_layout.addWidget(self.viewport_collage_button)

        self.viewport_layout_combo = QComboBox()
        self.viewport_layout_combo.setObjectName("ViewportCompactCombo")
        self.viewport_layout_combo.addItem("1×2", 2)
        self.viewport_layout_combo.addItem("1+2", 3)
        self.viewport_layout_combo.addItem("2×2", 4)
        try:
            saved_collage_count = int(
                self.app_settings.value(
                    "ui/collage/layout_count",
                    2
                )
            )
        except Exception:
            saved_collage_count = 2
        saved_layout_index = self.viewport_layout_combo.findData(
            saved_collage_count
        )
        if saved_layout_index >= 0:
            self.viewport_layout_combo.setCurrentIndex(
                saved_layout_index
            )
        self.viewport_layout_combo.setFixedWidth(68)
        self.viewport_layout_combo.setToolTip(
            "Multi-view collage layout"
        )
        self.viewport_layout_combo.currentIndexChanged.connect(
            self.collage_layout_combo_changed
        )
        self.viewport_layout_combo.setVisible(False)
        viewport_toolbar_layout.addWidget(self.viewport_layout_combo)
        plane = QComboBox()
        plane.setObjectName("ViewportCompactCombo")
        plane.addItem("Axial")
        plane.setFixedWidth(98)
        viewport_toolbar_layout.addWidget(plane)
        viewport_separator_2 = QFrame()
        viewport_separator_2.setObjectName("ViewportToolbarSeparator")
        viewport_separator_2.setFrameShape(QFrame.Shape.VLine)
        viewport_separator_2.setFrameShadow(QFrame.Shadow.Plain)
        viewport_toolbar_layout.addWidget(viewport_separator_2)

        # Window/Level preset dropdown. CT-specific entries are exposed only
        # when the active Reference/Fusion view actually contains a CT target.
        self.viewport_window_combo = QComboBox()
        self.viewport_window_combo.setObjectName("ViewportCompactCombo")
        self.viewport_window_combo.setFixedWidth(112)
        self.viewport_window_combo.setToolTip("Window / Level preset")
        self.viewport_window_combo.currentTextChanged.connect(
            self.viewport_window_preset_changed
        )
        viewport_toolbar_layout.addWidget(self.viewport_window_combo)

        # Custom W/L controls are hidden until 'Custom' is selected.
        self.viewport_custom_wl_container = QWidget()
        self.viewport_custom_wl_container.setObjectName("ViewportInlineControls")
        custom_wl_layout = QHBoxLayout(self.viewport_custom_wl_container)
        custom_wl_layout.setContentsMargins(0, 0, 0, 0)
        custom_wl_layout.setSpacing(3)

        self.viewport_custom_w_label = QLabel("W")
        self.viewport_custom_w_label.setObjectName("ViewportInlineLabel")
        self.viewport_custom_width_input = QLineEdit()
        self.viewport_custom_width_input.setObjectName("ViewportCompactLineEdit")
        self.viewport_custom_width_input.setPlaceholderText("W")
        self.viewport_custom_width_input.setFixedWidth(58)

        self.viewport_custom_l_label = QLabel("L")
        self.viewport_custom_l_label.setObjectName("ViewportInlineLabel")
        self.viewport_custom_level_input = QLineEdit()
        self.viewport_custom_level_input.setObjectName("ViewportCompactLineEdit")
        self.viewport_custom_level_input.setPlaceholderText("L")
        self.viewport_custom_level_input.setFixedWidth(58)

        self.viewport_custom_apply_button = make_view_icon_button(
            "apply",
            "Apply custom Window / Level"
        )
        self.viewport_custom_apply_button.setFixedSize(29, 28)
        self.viewport_custom_apply_button.clicked.connect(
            self.apply_viewport_custom_window
        )
        self.viewport_custom_width_input.returnPressed.connect(
            self.apply_viewport_custom_window
        )
        self.viewport_custom_level_input.returnPressed.connect(
            self.apply_viewport_custom_window
        )

        custom_wl_layout.addWidget(self.viewport_custom_w_label)
        custom_wl_layout.addWidget(self.viewport_custom_width_input)
        custom_wl_layout.addWidget(self.viewport_custom_l_label)
        custom_wl_layout.addWidget(self.viewport_custom_level_input)
        custom_wl_layout.addWidget(self.viewport_custom_apply_button)
        self.viewport_custom_wl_container.setVisible(False)
        viewport_toolbar_layout.addWidget(self.viewport_custom_wl_container)
        self.viewport_pet_controls_container = QWidget()
        self.viewport_pet_controls_container.setObjectName(
            "ViewportInlineControls"
        )
        viewport_pet_layout = QHBoxLayout(
            self.viewport_pet_controls_container
        )
        viewport_pet_layout.setContentsMargins(0, 0, 0, 0)
        viewport_pet_layout.setSpacing(3)

        self.viewport_pet_colormap_combo = QComboBox()
        self.viewport_pet_colormap_combo.setObjectName(
            "ViewportCompactCombo"
        )
        self.viewport_pet_colormap_combo.addItems(
            [
                "Hot",
                "Rainbow",
                "Viridis",
                "Green",
                "Magenta",
                "Grayscale"
            ]
        )
        self.viewport_pet_colormap_combo.setFixedWidth(92)
        self.viewport_pet_colormap_combo.setToolTip(
            "PET color map"
        )

        self.viewport_pet_min_label = QLabel("Min")
        self.viewport_pet_min_label.setObjectName("ViewportInlineLabel")
        self.viewport_pet_min_spin = QDoubleSpinBox()
        self.viewport_pet_min_spin.setObjectName("ViewportCompactSpin")

        self.viewport_pet_max_label = QLabel("Max")
        self.viewport_pet_max_label.setObjectName("ViewportInlineLabel")
        self.viewport_pet_max_spin = QDoubleSpinBox()
        self.viewport_pet_max_spin.setObjectName("ViewportCompactSpin")

        for spin in (
            self.viewport_pet_min_spin,
            self.viewport_pet_max_spin
        ):
            spin.setRange(-1.0e12, 1.0e12)
            spin.setDecimals(3)
            spin.setKeyboardTracking(False)
            spin.setFixedWidth(76)

        self.viewport_pet_min_spin.setToolTip(
            "PET display range minimum"
        )
        self.viewport_pet_max_spin.setToolTip(
            "PET display range maximum"
        )

        self.viewport_pet_auto_button = QPushButton("Auto")
        self.viewport_pet_auto_button.setObjectName("ViewportCompactAction")
        self.viewport_pet_auto_button.setFixedSize(45, 28)
        self.viewport_pet_auto_button.setToolTip(
            "Automatically choose a robust PET display range"
        )

        viewport_pet_layout.addWidget(self.viewport_pet_colormap_combo)
        viewport_pet_layout.addWidget(self.viewport_pet_min_label)
        viewport_pet_layout.addWidget(self.viewport_pet_min_spin)
        viewport_pet_layout.addWidget(self.viewport_pet_max_label)
        viewport_pet_layout.addWidget(self.viewport_pet_max_spin)
        viewport_pet_layout.addWidget(self.viewport_pet_auto_button)

        self.viewport_pet_colormap_combo.currentTextChanged.connect(
            self.set_pet_display_colormap
        )
        self.viewport_pet_min_spin.valueChanged.connect(
            self.viewport_pet_range_changed
        )
        self.viewport_pet_max_spin.valueChanged.connect(
            self.viewport_pet_range_changed
        )
        self.viewport_pet_auto_button.clicked.connect(
            self.set_pet_display_auto_range
        )

        self.viewport_pet_controls_container.setVisible(False)
        viewport_toolbar_layout.addWidget(
            self.viewport_pet_controls_container
        )
        viewport_toolbar_layout.addStretch(1)
        self.viewport_toolbar.setLayout(viewport_toolbar_layout)
        self.window_group = QGroupBox(
            "Window / Level"
        )
        window_layout = QVBoxLayout()
        window_layout.setContentsMargins(
            6,
            8,
            6,
            6
        )
        window_layout.setSpacing(
            5
        )

        window_preset_row_1 = QHBoxLayout()
        window_preset_row_1.setSpacing(
            4
        )
        window_preset_row_1.addWidget(
            self.auto_button
        )
        window_preset_row_1.addWidget(
            self.lung_button
        )
        window_preset_row_1.addWidget(
            self.mediastinum_button
        )

        window_preset_row_2 = QHBoxLayout()
        window_preset_row_2.setSpacing(
            4
        )
        window_preset_row_2.addWidget(
            self.bone_button
        )
        window_preset_row_2.addWidget(
            self.abdomen_button
        )
        window_preset_row_2.addWidget(
            self.vascular_liver_button
        )

        window_preset_row_3 = QHBoxLayout()
        window_preset_row_3.setSpacing(
            4
        )
        window_preset_row_3.addWidget(
            self.cns_button
        )
        window_preset_row_3.addWidget(
            self.stroke_button
        )
        window_preset_row_3.addWidget(
            self.hemorrhage_button
        )

        window_manual_row = QHBoxLayout()
        window_manual_row.setSpacing(
            4
        )
        window_manual_row.addWidget(
            QLabel(
                "W"
            )
        )
        window_manual_row.addWidget(
            self.width_input,
            1
        )
        window_manual_row.addWidget(
            QLabel(
                "L"
            )
        )
        window_manual_row.addWidget(
            self.level_input,
            1
        )
        window_manual_row.addWidget(
            self.apply_wl_button
        )

        window_layout.addLayout(
            window_preset_row_1
        )
        window_layout.addLayout(
            window_preset_row_2
        )
        window_layout.addLayout(
            window_preset_row_3
        )
        window_layout.addLayout(
            window_manual_row
        )

        self.window_group.setLayout(
            window_layout
        )

class ViewToolPalette(QWidget):
    """
    Compact dockable view/navigation panel.

    The palette reuses the viewer's existing MPR and zoom controls so there is
    only one source of truth for plane selection and navigation behavior.
    """

    def __init__(
        self,
        viewer
    ):
        super().__init__(
            viewer
        )

        self.viewer = viewer

        self.setObjectName(
            "ViewToolsPanel"
        )
        self.setMinimumWidth(
            280
        )

        layout = QVBoxLayout()
        layout.setContentsMargins(
            6,
            6,
            6,
            6
        )
        layout.setSpacing(
            5
        )

        # -----------------------------------------------------
        # Window / Level
        # -----------------------------------------------------
        # The viewer's existing W/L controls are moved here rather than
        # duplicated. This is deliberately the first group in the View
        # palette.
        layout.addWidget(
            self.viewer.window_group
        )
        self.pet_display_group = QGroupBox(
            "PET Display"
        )
        pet_display_layout = QVBoxLayout()

        self.pet_target_label = QLabel(
            "PET source: —"
        )
        self.pet_target_label.setWordWrap(
            True
        )
        self.pet_target_label.setStyleSheet(
            "font-weight: bold;"
        )
        pet_display_layout.addWidget(
            self.pet_target_label
        )

        pet_color_row = QHBoxLayout()
        pet_color_row.addWidget(
            QLabel(
                "Color map"
            )
        )

        self.pet_colormap_combo = QComboBox()
        self.pet_colormap_combo.addItems(
            [
                "Hot",
                "Rainbow",
                "Viridis",
                "Green",
                "Magenta",
                "Grayscale"
            ]
        )
        self.pet_colormap_combo.setToolTip(
            "Color map for PET. In CT+PET fusion this changes only the PET "
            "overlay; CT Window/Level remains independent."
        )
        pet_color_row.addWidget(
            self.pet_colormap_combo,
            1
        )
        pet_display_layout.addLayout(
            pet_color_row
        )

        pet_range_row = QHBoxLayout()
        pet_range_row.addWidget(
            QLabel(
                "Min"
            )
        )

        self.pet_min_spin = QDoubleSpinBox()
        self.pet_max_spin = QDoubleSpinBox()

        for spin in (
            self.pet_min_spin,
            self.pet_max_spin
        ):
            spin.setRange(
                -1.0e12,
                1.0e12
            )
            spin.setDecimals(
                3
            )
            spin.setKeyboardTracking(
                False
            )
            spin.setMinimumWidth(
                90
            )

        pet_range_row.addWidget(
            self.pet_min_spin,
            1
        )
        pet_range_row.addWidget(
            QLabel(
                "Max"
            )
        )
        pet_range_row.addWidget(
            self.pet_max_spin,
            1
        )
        pet_display_layout.addLayout(
            pet_range_row
        )

        self.pet_auto_range_button = QPushButton(
            "Auto Range"
        )
        self.pet_auto_range_button.setToolTip(
            "Choose a robust PET display range from the available image/volume. "
            "Values stay in the original DICOM PET units."
        )
        pet_display_layout.addWidget(
            self.pet_auto_range_button
        )

        self.pet_unit_label = QLabel(
            "Unit: —"
        )
        self.pet_unit_label.setWordWrap(
            True
        )
        pet_display_layout.addWidget(
            self.pet_unit_label
        )

        self.pet_display_group.setLayout(
            pet_display_layout
        )
        self.pet_display_group.setVisible(
            False
        )
        layout.addWidget(
            self.pet_display_group
        )

        self.pet_colormap_combo.currentTextChanged.connect(
            self.viewer.set_pet_display_colormap
        )
        self.pet_min_spin.valueChanged.connect(
            self.viewer.pet_display_range_changed
        )
        self.pet_max_spin.valueChanged.connect(
            self.viewer.pet_display_range_changed
        )
        self.pet_auto_range_button.clicked.connect(
            self.viewer.set_pet_display_auto_range
        )
        navigation_group = QGroupBox(
            "Navigation"
        )
        navigation_layout = QVBoxLayout()

        zoom_row = QHBoxLayout()
        zoom_row.addWidget(
            self.viewer.zoom_out_button
        )
        zoom_row.addWidget(
            self.viewer.zoom_in_button
        )
        navigation_layout.addLayout(
            zoom_row
        )

        navigation_layout.addWidget(
            self.viewer.reset_view_button
        )

        navigation_group.setLayout(
            navigation_layout
        )
        layout.addWidget(
            navigation_group
        )

        layout.addStretch(
            1
        )

        self.setLayout(
            layout
        )


class RightPaletteSelector(QWidget):
    """Responsive icon + text selector for the right-side tool palettes."""

    PALETTES = (
        ("measure", "Measure"),
        ("segment", "Segment"),
        ("stats", "Stats")
    )

    def __init__(self, viewer, active_key):
        super().__init__()
        self.viewer = viewer
        self.active_key = str(active_key)
        self._last_columns = None
        self.setObjectName("RightPaletteSelector")

        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(4, 4, 4, 4)
        self.grid.setHorizontalSpacing(4)
        self.grid.setVerticalSpacing(4)

        self.buttons = {}

        for key, label in self.PALETTES:
            button = QPushButton(label)
            button.setObjectName("RightPaletteButton")
            button.setCheckable(True)
            button.setChecked(key == self.active_key)
            button.setIcon(create_right_palette_icon(key, 18))
            button.setIconSize(QSize(18, 18))
            button.setMinimumHeight(34)
            button.setMaximumWidth(96)
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding,
                QSizePolicy.Policy.Fixed
            )
            button.setToolTip(f"{label} is unavailable in this version.")
            button.setEnabled(False)
            self.buttons[key] = button

        self._reflow(force=True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow()

    def _reflow(self, force=False):
        # Around 100 px per icon+text button keeps labels readable. At the
        # normal right-dock width this can naturally become 2 + 2 rows.
        available = max(1, self.width() - 8)
        preferred_button_width = 102
        spacing = 4
        columns = max(1, min(4, int((available + spacing) / (preferred_button_width + spacing))))

        if not force and columns == self._last_columns:
            return

        self._last_columns = columns

        while self.grid.count():
            self.grid.takeAt(0)

        for index, (key, _label) in enumerate(self.PALETTES):
            row = index // columns
            column = index % columns
            self.grid.addWidget(
                self.buttons[key],
                row,
                column,
                Qt.AlignmentFlag.AlignHCenter
            )

        for column in range(columns):
            self.grid.setColumnStretch(column, 1)

        self.updateGeometry()
