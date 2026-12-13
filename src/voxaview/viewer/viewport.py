# Copyright (c) 2026 Reza Piri.
from voxaview.app.qt import (
    QPainter,
    QPoint,
    QPointF,
    QWidget,
    Qt,
)

from .axial import Nav2AxialEngine
from .browser import SeriesListWidget

class DicomImageWidget(QWidget):
    """Main image canvas: display, zoom, pan, W/L and measurements."""

    def __init__(
        self,
        viewer,
        empty_message="No DICOM study loaded", cell_id=0
    ):
        super().__init__()
        self.viewer = viewer
        self.cell_id = cell_id
        self.series_views = {}
        self.native_frame = None
        self.engine = Nav2AxialEngine()
        self.empty_message = str(
            empty_message
        )
        self.pixmap = None
        self.zoom_factor = 1.0
        self.pan_offset = QPoint(0, 0)
        self.drag_mode = None
        self.last_mouse_position = None
        self.setMinimumSize(220, 180)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet("background-color: black;")

    def set_image(self, pixmap):
        self.pixmap = pixmap
        self.update()

    def reset_view(self):
        self.zoom_factor = 1.0
        self.pan_offset = QPoint(0, 0)
        self.sync_transform()

    def zoom_in(self):
        if self.native_frame is None:
            return
        self.zoom_factor = min(self.zoom_factor * 1.20, 10.0)
        self.sync_transform()

    def zoom_out(self):
        if self.native_frame is None:
            return
        self.zoom_factor = max(self.zoom_factor / 1.20, 0.10)
        self.sync_transform()

    def sync_transform(self):
        nav = self.viewer.navigation
        context = nav.context_copy(self.cell_id)
        if context is not None:
            context.update(zoom=self.zoom_factor, pan=(self.pan_offset.x(), self.pan_offset.y()))
            nav.update_cell_from_context(self.cell_id, context, reason="Viewport transform")
        self.update()

    def get_display_geometry(self):
        if self.pixmap is None:
            return None

        image_width = self.pixmap.width()
        image_height = self.pixmap.height()
        if image_width <= 0 or image_height <= 0:
            return None

        vertical_spacing, horizontal_spacing = self.viewer.get_current_view_spacing(self.cell_id)
        vertical_spacing = max(float(vertical_spacing), 1e-6)
        horizontal_spacing = max(float(horizontal_spacing), 1e-6)

        physical_width = image_width * horizontal_spacing
        physical_height = image_height * vertical_spacing

        fit_scale = min(
            self.width() / physical_width,
            self.height() / physical_height
        )
        display_scale = fit_scale * self.zoom_factor

        target_width = max(1, int(round(physical_width * display_scale)))
        target_height = max(1, int(round(physical_height * display_scale)))

        left = (self.width() - target_width) // 2 + self.pan_offset.x()
        top = (self.height() - target_height) // 2 + self.pan_offset.y()

        scale_x = target_width / image_width
        scale_y = target_height / image_height

        return scale_x, scale_y, target_width, target_height, left, top

    def widget_to_image(self, position):
        geometry = self.get_display_geometry()
        if geometry is None:
            return None

        scale_x, scale_y, target_width, target_height, left, top = geometry
        x_display = position.x() - left
        y_display = position.y() - top

        if (
            x_display < 0 or y_display < 0
            or x_display >= target_width or y_display >= target_height
        ):
            return None

        return QPointF(x_display / scale_x, y_display / scale_y)

    def image_to_widget(self, image_point):
        geometry = self.get_display_geometry()
        if geometry is None:
            return None

        scale_x, scale_y, _, _, left, top = geometry
        return QPointF(
            left + image_point.x() * scale_x,
            top + image_point.y() * scale_y
        )

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)
        if self.pixmap is None:
            painter.setPen(Qt.GlobalColor.lightGray)
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                self.empty_message
            )
            return

        geometry = self.get_display_geometry()
        if geometry is None:
            return

        _, _, target_width, target_height, left, top = geometry

        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        scaled = self.pixmap.scaled(
            target_width,
            target_height,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )
        painter.drawPixmap(left, top, scaled)

        self.viewer.draw_viewport_corner_overlays(painter, self)

    def mousePressEvent(self, event):
        self.viewer.activate_cell(self.cell_id)
        self.setFocus()
        if self.pixmap is None:
            return
        self.last_mouse_position = event.globalPosition().toPoint()
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_mode = "window_level"
            self.start_width, self.start_level = self.viewer.window_level()
        elif event.button() in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton):
            self.drag_mode = "pan"

    def mouseMoveEvent(self, event):
        if self.pixmap is None:
            return
        self.viewer.show_pixel_value(self.widget_to_image(event.position()), self.cell_id)
        if self.drag_mode is None or self.cell_id != self.viewer.active_cell:
            return
        position = event.globalPosition().toPoint()
        delta = position - self.last_mouse_position
        if self.drag_mode == "pan":
            self.pan_offset += delta
            self.last_mouse_position = position
            self.sync_transform()
        elif self.drag_mode == "window_level":
            is_pet = self.viewer.is_pet()
            sensitivity = max(abs(self.start_width) / 250.0, 0.01) if is_pet else 2.0
            width = max(1e-6 if is_pet else 1.0, self.start_width + delta.x() * sensitivity)
            self.viewer.set_window_level(width, self.start_level - delta.y() * sensitivity)

    def mouseReleaseEvent(self, event):
        self.drag_mode = None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.viewer.toggle_collage_viewport_maximized(self):
            event.accept()
            return
        if self.pixmap is not None:
            self.reset_view()

    def wheelEvent(self, event):
        delta = event.angleDelta().y() or event.pixelDelta().y()
        if delta and self.pixmap is not None:
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                if self.cell_id == self.viewer.active_cell:
                    self.zoom_in() if delta > 0 else self.zoom_out()
            else:
                self.viewer.scroll_cell(self.cell_id, -1 if delta > 0 else 1)
        event.accept()

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(SeriesListWidget.MIME_TYPE):
            event.acceptProposedAction()

    def dropEvent(self, event):
        if event.source() is self.viewer.series_list and event.mimeData().hasFormat(SeriesListWidget.MIME_TYPE):
            try:
                row = int(bytes(event.mimeData().data(SeriesListWidget.MIME_TYPE)).decode("ascii"))
            except (UnicodeError, ValueError):
                return
            self.viewer.assign_dropped_series(self.cell_id, row)
            event.acceptProposedAction()
