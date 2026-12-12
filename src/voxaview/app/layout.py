# Copyright (c) 2026 Reza Piri.
from voxaview.app.qt import (
    QStyle,
    QTimer,
    QToolButton,
    QVBoxLayout,
    Qt,
)

class WorkstationLayout:
    def _install_main_workstation_side_toggle_buttons(self):
        """Install persistent collapse/expand buttons in the two splitter handles."""
        splitter = getattr(
            self,
            "main_workstation_splitter",
            None
        )
        if splitter is None:
            return

        specifications = (
            (
                1,
                0,
                "series_panel_toggle_button",
                "SeriesPanelToggleButton",
                "Collapse or expand the Series panel"
            ),
            (
                2,
                2,
                "tools_panel_toggle_button",
                "ToolsPanelToggleButton",
                "Collapse or expand the Tools panel"
            ),
        )

        for (
            handle_index,
            panel_index,
            attribute_name,
            object_name,
            tooltip
        ) in specifications:
            if getattr(self, attribute_name, None) is not None:
                continue

            try:
                handle = splitter.handle(handle_index)
            except Exception:
                handle = None
            if handle is None:
                continue

            button = QToolButton(handle)
            button.setObjectName(object_name)
            button.setAutoRaise(True)
            button.setFocusPolicy(
                Qt.FocusPolicy.NoFocus
            )
            button.setFixedSize(
                20,
                44
            )
            button.setToolTip(tooltip)
            button.clicked.connect(
                lambda checked=False, index=panel_index:
                    self._toggle_main_workstation_side_panel(index)
            )

            handle_layout = handle.layout()
            if handle_layout is None:
                handle_layout = QVBoxLayout(handle)
                handle_layout.setContentsMargins(1, 1, 1, 1)
                handle_layout.setSpacing(0)
                handle_layout.addStretch(1)
                handle_layout.addWidget(
                    button,
                    0,
                    Qt.AlignmentFlag.AlignCenter
                )
                handle_layout.addStretch(1)
            else:
                handle_layout.addWidget(button)

            setattr(
                self,
                attribute_name,
                button
            )

        self._update_main_workstation_side_toggle_buttons()

    def _toggle_main_workstation_side_panel(
        self,
        panel_index
    ):
        """Collapse or restore one side pane without imposing a minimum width."""
        splitter = getattr(
            self,
            "main_workstation_splitter",
            None
        )
        if splitter is None:
            return

        sizes = list(
            splitter.sizes()
        )
        if len(sizes) < 3 or panel_index not in (0, 2):
            return

        current_width = int(
            sizes[panel_index]
        )

        if panel_index == 0:
            memory_attribute = "_main_splitter_last_series_width"
            default_width = 200
        else:
            memory_attribute = "_main_splitter_last_tools_width"
            default_width = 320

        if current_width > 0:
            setattr(
                self,
                memory_attribute,
                current_width
            )
            sizes[panel_index] = 0
        else:
            restore_width = int(
                getattr(
                    self,
                    memory_attribute,
                    default_width
                )
                or default_width
            )
            sizes[panel_index] = max(
                1,
                restore_width
            )

        splitter.setSizes(sizes)
        self.save_main_workstation_splitter_state()
        QTimer.singleShot(
            0,
            self._update_main_workstation_side_toggle_buttons
        )

    def _update_main_workstation_side_toggle_buttons(
        self,
        *args
    ):
        splitter = getattr(
            self,
            "main_workstation_splitter",
            None
        )
        if splitter is None:
            return

        sizes = list(
            splitter.sizes()
        )
        if len(sizes) < 3:
            return

        if int(sizes[0]) > 0:
            self._main_splitter_last_series_width = int(sizes[0])
        if int(sizes[2]) > 0:
            self._main_splitter_last_tools_width = int(sizes[2])

        series_button = getattr(
            self,
            "series_panel_toggle_button",
            None
        )
        if series_button is not None:
            series_expanded = int(sizes[0]) > 0
            series_button.setIcon(
                self.style().standardIcon(
                    QStyle.StandardPixmap.SP_ArrowLeft
                    if series_expanded
                    else QStyle.StandardPixmap.SP_ArrowRight
                )
            )
            series_button.setToolTip(
                "Collapse Series panel"
                if series_expanded
                else "Expand Series panel"
            )

        tools_button = getattr(
            self,
            "tools_panel_toggle_button",
            None
        )
        if tools_button is not None:
            tools_expanded = int(sizes[2]) > 0
            tools_button.setIcon(
                self.style().standardIcon(
                    QStyle.StandardPixmap.SP_ArrowRight
                    if tools_expanded
                    else QStyle.StandardPixmap.SP_ArrowLeft
                )
            )
            tools_button.setToolTip(
                "Collapse Tools panel"
                if tools_expanded
                else "Expand Tools panel"
            )

    def save_main_workstation_splitter_state(
        self,
        *args
    ):
        """Persist the three-pane layout whenever a splitter handle moves."""
        splitter = getattr(
            self,
            "main_workstation_splitter",
            None
        )
        settings = getattr(
            self,
            "app_settings",
            None
        )
        if splitter is None or settings is None:
            return
        try:
            settings.setValue(
                "ui/main_workstation_splitter_state",
                splitter.saveState()
            )
            settings.sync()
        except Exception:
            pass

    def set_dark_ui_enabled(
        self,
        enabled
    ):
        """
        Enable/disable the charcoal radiology-style UI.

        The setting is persisted between launches.
        """
        self.dark_ui_enabled = bool(
            enabled
        )

        self.app_settings.setValue(
            "appearance/dark_ui",
            self.dark_ui_enabled
        )

        if hasattr(
            self,
            "theme_toggle_button"
        ):
            self.theme_toggle_button.blockSignals(
                True
            )
            self.theme_toggle_button.setChecked(
                self.dark_ui_enabled
            )
            self.theme_toggle_button.blockSignals(
                False
            )

        if hasattr(
            self,
            "menu_dark_ui_action"
        ):
            self.menu_dark_ui_action.blockSignals(
                True
            )
            self.menu_dark_ui_action.setChecked(
                self.dark_ui_enabled
            )
            self.menu_dark_ui_action.blockSignals(
                False
            )

        self.apply_ui_theme()

    def apply_ui_theme(
        self
    ):
        """
        Apply the exploratory commercial-workstation visual system.

        This function is deliberately presentation-only. It changes Qt
        styling, spacing appearance, and interaction states without changing
        signal connections, tool behavior, image processing, segmentation,
        dock ordering, shortcuts, or data flow.

        The image canvases keep their own black backgrounds.
        """
        if self.dark_ui_enabled:
            ui_style = """
                /* =========================================================
                   COMMERCIAL RADIOLOGY UI PREVIEW — DARK
                   Presentation only: no workflow or behavior changes.
                   ========================================================= */
                QMainWindow,
                QMainWindow > QWidget,
                QWidget {
                    background-color: #171a1f;
                    color: #d8dee8;
                    font-family: "Segoe UI";
                    font-size: 12px;
                }

                QFrame#PatientInfoBar {
                    background-color: #20242a;
                    border: 1px solid #313740;
                    border-radius: 7px;
                    padding: 2px;
                    min-height: 44px;
                }

                QLabel#PatientNameLabel {
                    color: #ffffff;
                    font-size: 14px;
                    font-weight: 650;
                    padding: 0 4px;
                }

                QWidget#WorkstationCentral {
                    background-color: #111419;
                    border: 1px solid #303741;
                    border-radius: 9px;
                }

                QWidget#RightPaletteContainer {
                    background-color: #181c21;
                    border: 1px solid #2b3139;
                    border-radius: 7px;
                }

                QSplitter#MainWorkstationSplitter::handle {
                    background-color: #303741;
                }

                QSplitter#MainWorkstationSplitter::handle:hover {
                    background-color: #4a83e8;
                }

                QWidget#SeriesPanel {
                    background-color: #181c21;
                    border: 1px solid #2b3139;
                    border-radius: 7px;
                }

                QPushButton#SeriesActionButton {
                    background-color: #222831;
                    color: #e4eaf2;
                    border: 1px solid #39424e;
                    border-radius: 7px;
                    padding: 8px 12px;
                    font-size: 12px;
                    font-weight: 650;
                    text-align: center;
                }

                QPushButton#SeriesActionButton[compact="true"] {
                    padding: 0px;
                }

                QPushButton#SeriesActionButton:hover {
                    background-color: #2a313b;
                    border-color: #536070;
                }

                QPushButton#SeriesActionButton[primary="true"] {
                    background-color: #2d6cdf;
                    color: #ffffff;
                    border-color: #4a83e8;
                }

                QPushButton#SeriesActionButton[primary="true"]:hover {
                    background-color: #3577e8;
                }

                QWidget#ViewportPanel {
                    background-color: #111418;
                    border: 1px solid #282e36;
                    border-radius: 7px;
                }

                QWidget#ReferenceCollage {
                    background-color: #070a0f;
                }

                QFrame#CollageViewportFrame {
                    background-color: #000000;
                    border: 1px solid #303946;
                    border-radius: 3px;
                }

                QFrame#CollageViewportFrame[activeViewport="true"] {
                    border: 2px solid #3b82f6;
                }

                QFrame#ViewportToolbar {
                    background-color: #181c21;
                    border: 1px solid #2c333c;
                    border-radius: 7px;
                    min-height: 38px;
                }

                QPushButton#ViewportToolButton {
                    background-color: transparent;
                    color: #cbd4df;
                    border: 1px solid transparent;
                    border-radius: 5px;
                    min-height: 0px;
                    padding: 0px 5px;
                    font-size: 12px;
                    font-weight: 600;
                }

                QPushButton#ViewportToolButton:hover {
                    background-color: #262c34;
                    border-color: #3b444f;
                    color: #ffffff;
                }

                QPushButton#ViewportToolButton:pressed {
                    background-color: #20252c;
                }

                QPushButton#ViewportToolButton:checked {
                    background-color: #245fc5;
                    border-color: #4c8df3;
                    color: #ffffff;
                }

                QComboBox#ViewportCompactCombo,
                QDoubleSpinBox#ViewportCompactSpin,
                QLineEdit#ViewportCompactLineEdit {
                    background-color: #121519;
                    color: #e6ebf2;
                    border: 1px solid #343c46;
                    border-radius: 5px;
                    min-height: 26px;
                    max-height: 28px;
                    padding: 1px 6px;
                    font-size: 10px;
                    font-weight: 600;
                }

                QLabel#ViewportInlineLabel {
                    color: #9aa7b8;
                    font-size: 10px;
                    font-weight: 600;
                }

                QFrame#ViewportToolbarSeparator {
                    color: #343b45;
                    background-color: #343b45;
                    max-width: 1px;
                    margin: 6px 4px;
                }

                QLabel#SectionTitle {
                    color: #aeb8c6;
                    font-size: 11px;
                    font-weight: 600;
                    padding: 5px 2px 3px 2px;
                }

                QMenuBar {
                    background-color: #14171b;
                    color: #d7dde6;
                    border-bottom: 1px solid #2d333b;
                    padding: 2px;
                }

                QMenuBar::item {
                    background: transparent;
                    border-radius: 4px;
                    padding: 5px 9px;
                    margin: 1px;
                }

                QMenuBar::item:selected,
                QMenuBar::item:pressed {
                    background-color: #252a31;
                    color: #ffffff;
                }

                QMenu {
                    background-color: #20242a;
                    color: #dce2eb;
                    border: 1px solid #363d47;
                    border-radius: 6px;
                    padding: 5px;
                }

                QMenu::item {
                    border-radius: 4px;
                    padding: 6px 26px 6px 9px;
                    margin: 1px 2px;
                }

                QMenu::item:selected {
                    background-color: #2d6cdf;
                    color: #ffffff;
                }

                QMenu::separator {
                    height: 1px;
                    background: #353b44;
                    margin: 5px 7px;
                }

                QToolBar {
                    background-color: #181b20;
                    border: none;
                    border-bottom: 1px solid #2d333b;
                    spacing: 5px;
                    padding: 4px;
                }

                QDockWidget {
                    color: #dce2eb;
                    font-weight: 600;
                }

                QDockWidget::title {
                    background: #1d2127;
                    border-bottom: 1px solid #313740;
                    padding: 7px 8px;
                    text-align: left;
                }

                QGroupBox {
                    background-color: #1d2127;
                    color: #cfd6e0;
                    border: 1px solid #303640;
                    border-radius: 8px;
                    margin-top: 14px;
                    padding: 12px 8px 8px 8px;
                    font-weight: 600;
                }

                QGroupBox::title {
                    subcontrol-origin: margin;
                    subcontrol-position: top left;
                    left: 9px;
                    padding: 0 5px;
                    color: #aeb8c6;
                    background-color: #171a1f;
                    font-size: 11px;
                    font-weight: 600;
                }

                QLabel {
                    color: #d8dee8;
                    background-color: transparent;
                }

                QPushButton {
                    background-color: #292e36;
                    color: #e4e9f0;
                    border: 1px solid #3c444f;
                    border-radius: 6px;
                    min-height: 27px;
                    padding: 4px 9px;
                    font-size: 11px;
                    font-weight: 500;
                }

                QPushButton:hover {
                    background-color: #343a44;
                    border-color: #566170;
                    color: #ffffff;
                }

                QPushButton:pressed {
                    background-color: #22272e;
                    border-color: #687484;
                }

                QPushButton:checked {
                    background-color: #245fc5;
                    color: #ffffff;
                    border: 1px solid #4c8df3;
                    font-weight: 600;
                }

                QPushButton:checked:hover {
                    background-color: #2b6bd5;
                    border-color: #68a2ff;
                }

                QPushButton:disabled {
                    color: #68717d;
                    background-color: #20242a;
                    border-color: #2c323a;
                }

                QLineEdit,
                QComboBox,
                QDoubleSpinBox {
                    background-color: #121519;
                    color: #e8edf3;
                    border: 1px solid #3a424c;
                    border-radius: 5px;
                    min-height: 25px;
                    padding: 3px 7px;
                    selection-background-color: #2d6cdf;
                    selection-color: #ffffff;
                }

                QLineEdit:hover,
                QComboBox:hover,
                QDoubleSpinBox:hover {
                    border-color: #566170;
                }

                QLineEdit:focus,
                QComboBox:focus,
                QDoubleSpinBox:focus {
                    border: 1px solid #4c8df3;
                }

                QComboBox::drop-down {
                    border: none;
                    width: 22px;
                }

                QComboBox QAbstractItemView {
                    background-color: #20242a;
                    color: #e2e8f0;
                    border: 1px solid #3b434e;
                    selection-background-color: #2d6cdf;
                    selection-color: #ffffff;
                    outline: 0;
                }

                QCheckBox {
                    color: #d7dde6;
                    spacing: 7px;
                    background: transparent;
                }

                QCheckBox::indicator {
                    width: 15px;
                    height: 15px;
                    border: 1px solid #566170;
                    border-radius: 4px;
                    background: #14171b;
                }

                QCheckBox::indicator:hover {
                    border-color: #76a8ff;
                }

                QCheckBox::indicator:checked {
                    background-color: #2d6cdf;
                    border-color: #6ba2ff;
                }

                QListWidget {
                    background-color: #14171b;
                    color: #dce2eb;
                    border: 1px solid #2e343d;
                    border-radius: 7px;
                    outline: 0;
                    alternate-background-color: #191d22;
                }

                QListWidget::item {
                    border-radius: 5px;
                    margin: 2px 3px;
                }

                QListWidget::item:hover {
                    background-color: #22272e;
                }

                QListWidget::item:selected {
                    background-color: #263f66;
                    color: #ffffff;
                    border: 1px solid #3f7fd8;
                }

                QWidget#RightPaletteSelector {
                    background-color: #15191e;
                    border-bottom: 1px solid #2c323a;
                }

                QWidget#RightPaletteDockContent {
                    background-color: #171a1f;
                }

                QPushButton#RightPaletteButton {
                    background-color: #1d2228;
                    color: #aeb8c6;
                    border: 1px solid #303741;
                    border-radius: 6px;
                    min-height: 32px;
                    padding: 3px 7px;
                    font-size: 10px;
                    font-weight: 600;
                    text-align: left;
                }

                QPushButton#RightPaletteButton:hover {
                    background-color: #272d35;
                    color: #eef3f8;
                    border-color: #47515e;
                }

                QPushButton#RightPaletteButton:checked {
                    background-color: #263f66;
                    color: #ffffff;
                    border: 1px solid #4c8df3;
                }

                QTabWidget::pane {
                    border: 1px solid #303640;
                    border-radius: 6px;
                    background: #171a1f;
                }

                QTabBar::tab {
                    background: #1d2127;
                    color: #9ea9b8;
                    border: 1px solid #303640;
                    padding: 7px 11px;
                    margin: 1px;
                    min-width: 54px;
                    font-size: 11px;
                    font-weight: 500;
                }

                QTabBar::tab:hover {
                    background: #272c34;
                    color: #e6ebf2;
                }

                QTabBar::tab:selected {
                    background: #273a58;
                    color: #ffffff;
                    border-color: #3f7fd8;
                    border-bottom: 2px solid #4c8df3;
                    font-weight: 600;
                }

                QTabWidget#ImageTabs QTabBar::tab {
                    border-radius: 5px;
                    padding: 6px 14px;
                }

                QTabWidget#ImageTabs::pane {
                    border: 1px solid #282e36;
                    border-radius: 6px;
                }

                QSlider::groove:vertical {
                    background: #2c323a;
                    width: 4px;
                    border-radius: 2px;
                }

                QSlider::handle:vertical {
                    background: #6f7b89;
                    border: 1px solid #8b97a5;
                    height: 14px;
                    margin: 0 -5px;
                    border-radius: 6px;
                }

                QSlider::handle:vertical:hover {
                    background: #4c8df3;
                    border-color: #77a9ff;
                }

                QSlider::groove:horizontal {
                    background: #2c323a;
                    height: 4px;
                    border-radius: 2px;
                }

                QSlider::handle:horizontal {
                    background: #6f7b89;
                    border: 1px solid #8b97a5;
                    width: 14px;
                    margin: -5px 0;
                    border-radius: 6px;
                }

                QSlider::handle:horizontal:hover {
                    background: #4c8df3;
                    border-color: #77a9ff;
                }

                QStatusBar {
                    background-color: #121519;
                    color: #9fa9b6;
                    border-top: 1px solid #2b3139;
                    font-size: 10px;
                }

                QStatusBar QLabel {
                    background-color: transparent;
                    color: #aeb8c6;
                    border-right: 1px solid #2f353d;
                    padding: 1px 7px;
                }

                QScrollBar:vertical {
                    background: #171a1f;
                    width: 10px;
                    margin: 0;
                }

                QScrollBar::handle:vertical {
                    background: #3b424c;
                    border-radius: 5px;
                    min-height: 28px;
                    margin: 2px;
                }

                QScrollBar::handle:vertical:hover {
                    background: #515b68;
                }

                QScrollBar::add-line:vertical,
                QScrollBar::sub-line:vertical,
                QScrollBar::add-page:vertical,
                QScrollBar::sub-page:vertical {
                    height: 0px;
                    background: transparent;
                }

                QScrollBar:horizontal {
                    background: #171a1f;
                    height: 10px;
                    margin: 0;
                }

                QScrollBar::handle:horizontal {
                    background: #3b424c;
                    border-radius: 5px;
                    min-width: 28px;
                    margin: 2px;
                }

                QScrollBar::add-line:horizontal,
                QScrollBar::sub-line:horizontal,
                QScrollBar::add-page:horizontal,
                QScrollBar::sub-page:horizontal {
                    width: 0px;
                    background: transparent;
                }

                QToolTip {
                    background-color: #111418;
                    color: #edf2f7;
                    border: 1px solid #47515e;
                    border-radius: 4px;
                    padding: 5px 7px;
                }

                QMessageBox,
                QDialog {
                    background-color: #1b1f24;
                    color: #dce2eb;
                }
            """
        else:
            ui_style = """
                /* =========================================================
                   COMMERCIAL RADIOLOGY UI PREVIEW — LIGHT
                   Presentation only: no workflow or behavior changes.
                   ========================================================= */
                QMainWindow,
                QMainWindow > QWidget,
                QWidget {
                    background-color: #f3f5f7;
                    color: #27313d;
                    font-family: "Segoe UI";
                    font-size: 12px;
                }

                QFrame#PatientInfoBar {
                    background-color: #ffffff;
                    border: 1px solid #d9dee5;
                    border-radius: 7px;
                    padding: 2px;
                    min-height: 44px;
                }

                QLabel#PatientNameLabel {
                    color: #1e2935;
                    font-size: 14px;
                    font-weight: 650;
                    padding: 0 4px;
                }

                QWidget#WorkstationCentral {
                    background-color: #e9edf2;
                    border: 1px solid #cfd6df;
                    border-radius: 9px;
                }

                QWidget#RightPaletteContainer {
                    background-color: #ffffff;
                    border: 1px solid #d9dee5;
                    border-radius: 7px;
                }

                QSplitter#MainWorkstationSplitter::handle {
                    background-color: #cfd6df;
                }

                QSplitter#MainWorkstationSplitter::handle:hover {
                    background-color: #2d6cdf;
                }

                QWidget#SeriesPanel {
                    background-color: #ffffff;
                    border: 1px solid #d9dee5;
                    border-radius: 7px;
                }

                QPushButton#SeriesActionButton {
                    background-color: #ffffff;
                    color: #2b3745;
                    border: 1px solid #c8d1dc;
                    border-radius: 7px;
                    padding: 8px 12px;
                    font-size: 12px;
                    font-weight: 650;
                    text-align: center;
                }

                QPushButton#SeriesActionButton[compact="true"] {
                    padding: 0px;
                }

                QPushButton#SeriesActionButton:hover {
                    background-color: #f0f4f8;
                    border-color: #aeb9c7;
                }

                QPushButton#SeriesActionButton[primary="true"] {
                    background-color: #2d6cdf;
                    color: #ffffff;
                    border-color: #2d6cdf;
                }

                QPushButton#SeriesActionButton[primary="true"]:hover {
                    background-color: #3b78e3;
                }

                QWidget#ViewportPanel {
                    background-color: #eef1f4;
                    border: 1px solid #d7dde4;
                    border-radius: 7px;
                }

                QWidget#ReferenceCollage {
                    background-color: #d8dee7;
                }

                QFrame#CollageViewportFrame {
                    background-color: #000000;
                    border: 1px solid #aeb8c6;
                    border-radius: 3px;
                }

                QFrame#CollageViewportFrame[activeViewport="true"] {
                    border: 2px solid #2563eb;
                }

                QFrame#ViewportToolbar {
                    background-color: #ffffff;
                    border: 1px solid #d7dde4;
                    border-radius: 7px;
                    min-height: 38px;
                }

                QPushButton#ViewportToolButton {
                    background-color: transparent;
                    color: #344050;
                    border: 1px solid transparent;
                    border-radius: 5px;
                    min-height: 0px;
                    padding: 0px 5px;
                    font-size: 12px;
                    font-weight: 600;
                }

                QPushButton#ViewportToolButton:hover {
                    background-color: #e9eef5;
                    border-color: #c8d1dc;
                    color: #17202b;
                }

                QPushButton#ViewportToolButton:pressed {
                    background-color: #dfe6ef;
                }

                QPushButton#ViewportToolButton:checked {
                    background-color: #2d6cdf;
                    border-color: #2d6cdf;
                    color: #ffffff;
                }

                QComboBox#ViewportCompactCombo,
                QDoubleSpinBox#ViewportCompactSpin,
                QLineEdit#ViewportCompactLineEdit {
                    background-color: #ffffff;
                    color: #263140;
                    border: 1px solid #cbd4df;
                    border-radius: 5px;
                    min-height: 26px;
                    max-height: 28px;
                    padding: 1px 6px;
                    font-size: 10px;
                    font-weight: 600;
                }

                QLabel#ViewportInlineLabel {
                    color: #6d7a8b;
                    font-size: 10px;
                    font-weight: 600;
                }

                QFrame#ViewportToolbarSeparator {
                    color: #d4dbe4;
                    background-color: #d4dbe4;
                    max-width: 1px;
                    margin: 6px 4px;
                }

                QLabel#SectionTitle {
                    color: #657180;
                    font-size: 11px;
                    font-weight: 600;
                    padding: 5px 2px 3px 2px;
                }

                QMenuBar {
                    background-color: #ffffff;
                    color: #293340;
                    border-bottom: 1px solid #d8dde4;
                    padding: 2px;
                }

                QMenuBar::item {
                    background: transparent;
                    border-radius: 4px;
                    padding: 5px 9px;
                    margin: 1px;
                }

                QMenuBar::item:selected,
                QMenuBar::item:pressed {
                    background-color: #e9edf2;
                }

                QMenu {
                    background-color: #ffffff;
                    color: #293340;
                    border: 1px solid #d7dce3;
                    border-radius: 6px;
                    padding: 5px;
                }

                QMenu::item {
                    border-radius: 4px;
                    padding: 6px 26px 6px 9px;
                    margin: 1px 2px;
                }

                QMenu::item:selected {
                    background-color: #2563d9;
                    color: #ffffff;
                }

                QMenu::separator {
                    height: 1px;
                    background: #e0e4e9;
                    margin: 5px 7px;
                }

                QDockWidget {
                    color: #27313d;
                    font-weight: 600;
                }

                QDockWidget::title {
                    background: #f8f9fb;
                    border-bottom: 1px solid #d9dee5;
                    padding: 7px 8px;
                    text-align: left;
                }

                QGroupBox {
                    background-color: #ffffff;
                    color: #35404d;
                    border: 1px solid #dce1e7;
                    border-radius: 8px;
                    margin-top: 14px;
                    padding: 12px 8px 8px 8px;
                    font-weight: 600;
                }

                QGroupBox::title {
                    subcontrol-origin: margin;
                    subcontrol-position: top left;
                    left: 9px;
                    padding: 0 5px;
                    color: #667384;
                    background-color: #f3f5f7;
                    font-size: 11px;
                    font-weight: 600;
                }

                QLabel {
                    color: #303b47;
                    background-color: transparent;
                }

                QPushButton {
                    background-color: #ffffff;
                    color: #2f3945;
                    border: 1px solid #ccd3dc;
                    border-radius: 6px;
                    min-height: 27px;
                    padding: 4px 9px;
                    font-size: 11px;
                    font-weight: 500;
                }

                QPushButton:hover {
                    background-color: #f2f5f8;
                    border-color: #9eabb9;
                }

                QPushButton:pressed {
                    background-color: #e8edf2;
                }

                QPushButton:checked {
                    background-color: #2563d9;
                    color: #ffffff;
                    border: 1px solid #1f55bc;
                    font-weight: 600;
                }

                QPushButton:disabled {
                    color: #a1a9b2;
                    background-color: #f0f2f4;
                    border-color: #dfe3e7;
                }

                QLineEdit,
                QComboBox,
                QDoubleSpinBox {
                    background-color: #ffffff;
                    color: #26313d;
                    border: 1px solid #cbd3dc;
                    border-radius: 5px;
                    min-height: 25px;
                    padding: 3px 7px;
                    selection-background-color: #2563d9;
                    selection-color: #ffffff;
                }

                QLineEdit:focus,
                QComboBox:focus,
                QDoubleSpinBox:focus {
                    border: 1px solid #3977e6;
                }

                QListWidget {
                    background-color: #ffffff;
                    color: #303b47;
                    border: 1px solid #d8dee5;
                    border-radius: 7px;
                    outline: 0;
                    alternate-background-color: #f7f8fa;
                }

                QListWidget::item {
                    border-radius: 5px;
                    margin: 2px 3px;
                }

                QListWidget::item:hover {
                    background-color: #f0f3f7;
                }

                QListWidget::item:selected {
                    background-color: #e3edff;
                    color: #173d79;
                    border: 1px solid #8db6f7;
                }

                QWidget#RightPaletteSelector {
                    background-color: #f5f7fa;
                    border-bottom: 1px solid #d8dee5;
                }

                QWidget#RightPaletteDockContent {
                    background-color: #f3f5f7;
                }

                QPushButton#RightPaletteButton {
                    background-color: #ffffff;
                    color: #627082;
                    border: 1px solid #d4dbe3;
                    border-radius: 6px;
                    min-height: 32px;
                    padding: 3px 7px;
                    font-size: 10px;
                    font-weight: 600;
                    text-align: left;
                }

                QPushButton#RightPaletteButton:hover {
                    background-color: #edf2f7;
                    color: #27313d;
                    border-color: #aeb9c6;
                }

                QPushButton#RightPaletteButton:checked {
                    background-color: #e3edff;
                    color: #174c98;
                    border: 1px solid #6fa1ec;
                }

                QTabWidget::pane {
                    border: 1px solid #d7dde4;
                    border-radius: 6px;
                    background: #f3f5f7;
                }

                QTabBar::tab {
                    background: #edf0f3;
                    color: #667384;
                    border: 1px solid #d5dbe2;
                    padding: 7px 11px;
                    margin: 1px;
                    min-width: 54px;
                    font-size: 11px;
                    font-weight: 500;
                }

                QTabBar::tab:hover {
                    background: #e4e9ef;
                    color: #35404d;
                }

                QTabBar::tab:selected {
                    background: #ffffff;
                    color: #1f5fc7;
                    border-color: #86aeea;
                    border-bottom: 2px solid #3977e6;
                    font-weight: 600;
                }

                QStatusBar {
                    background-color: #ffffff;
                    color: #687586;
                    border-top: 1px solid #d9dee5;
                    font-size: 10px;
                }

                QStatusBar QLabel {
                    background-color: transparent;
                    color: #657180;
                    border-right: 1px solid #e0e4e9;
                    padding: 1px 7px;
                }

                QSlider::groove:horizontal {
                    background: #d4dae1;
                    height: 4px;
                    border-radius: 2px;
                }

                QSlider::handle:horizontal {
                    background: #738193;
                    width: 14px;
                    margin: -5px 0;
                    border-radius: 6px;
                }

                QSlider::handle:horizontal:hover {
                    background: #3977e6;
                }

                QSlider::groove:vertical {
                    background: #d4dae1;
                    width: 4px;
                    border-radius: 2px;
                }

                QSlider::handle:vertical {
                    background: #738193;
                    height: 14px;
                    margin: 0 -5px;
                    border-radius: 6px;
                }

                QSlider::handle:vertical:hover {
                    background: #3977e6;
                }

                QToolTip {
                    background-color: #ffffff;
                    color: #26313d;
                    border: 1px solid #bfc7d1;
                    border-radius: 4px;
                    padding: 5px 7px;
                }
            """

        self.setStyleSheet(
            ui_style
        )
