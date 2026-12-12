# Copyright (c) 2026 Reza Piri.
from voxaview.app.qt import (
    QApplication,
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QLabel,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QPointF,
    QProgressBar,
    QRectF,
    QSplashScreen,
    Qt,
)

import math
from voxaview import __version__ as APP_VERSION
from .icons import create_medical_imaging_app_icon

def create_fallback_voxaview_splash_pixmap(
    width=1100,
    height=760,
    version_text=APP_VERSION
):
    """Create a polished in-code fallback splash screen when no PNG asset exists."""
    pixmap = QPixmap(int(width), int(height))
    pixmap.fill(QColor(9, 14, 22))

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    full_rect = QRectF(0, 0, float(width), float(height))

    background_gradient = QBrush(QColor(10, 16, 26))
    painter.fillRect(full_rect, background_gradient)

    panel_rect = QRectF(24, 24, width - 48, height - 48)
    painter.setPen(QPen(QColor(112, 130, 154, 120), 2))
    painter.setBrush(QColor(11, 19, 31, 242))
    painter.drawRoundedRect(panel_rect, 22, 22)

    center = QPointF(width * 0.52, height * 0.48)

    painter.setPen(QPen(QColor(82, 118, 170, 42), 2))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(QRectF(center.x() - 410, center.y() - 275, 820, 550))
    painter.drawEllipse(QRectF(center.x() - 300, center.y() - 210, 600, 420))

    painter.setPen(QPen(QColor(79, 118, 163, 55), 2))
    for tick_index in range(0, 24):
        angle = (math.pi * 2.0 * tick_index) / 24.0
        outer_radius = 410.0
        inner_radius = 392.0 if tick_index % 3 else 380.0
        x1 = center.x() + math.cos(angle) * inner_radius
        y1 = center.y() + math.sin(angle) * inner_radius
        x2 = center.x() + math.cos(angle) * outer_radius
        y2 = center.y() + math.sin(angle) * outer_radius
        painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    # Faint anatomical motif on the right.
    painter.setPen(QPen(QColor(105, 132, 170, 46), 2))
    painter.setBrush(QColor(62, 90, 122, 20))
    painter.drawEllipse(QRectF(width * 0.56, height * 0.17, 120, 230))
    painter.drawEllipse(QRectF(width * 0.67, height * 0.17, 120, 230))
    painter.drawEllipse(QRectF(width * 0.60, height * 0.50, 120, 85))
    painter.drawEllipse(QRectF(width * 0.67, height * 0.50, 92, 130))
    painter.drawLine(
        QPointF(width * 0.67, height * 0.13),
        QPointF(width * 0.67, height * 0.33)
    )
    painter.drawLine(
        QPointF(width * 0.67, height * 0.31),
        QPointF(width * 0.63, height * 0.37)
    )
    painter.drawLine(
        QPointF(width * 0.67, height * 0.31),
        QPointF(width * 0.71, height * 0.37)
    )

    # Faint torso/CT-like ring on the left.
    painter.setPen(QPen(QColor(103, 126, 152, 28), 2))
    painter.setBrush(QColor(93, 112, 135, 15))
    painter.drawEllipse(QRectF(width * 0.14, height * 0.22, 320, 230))
    painter.drawEllipse(QRectF(width * 0.21, height * 0.30, 54, 110))
    painter.drawEllipse(QRectF(width * 0.34, height * 0.30, 54, 110))

    # Main logo. create_medical_imaging_app_icon() returns QIcon, while
    # QPainter.drawPixmap() requires a QPixmap. Convert explicitly.
    icon = create_medical_imaging_app_icon(220)
    icon_pixmap = icon.pixmap(220, 220)
    logo_rect = QRectF(150, 284, 220, 220)
    painter.drawPixmap(
        logo_rect.toRect(),
        icon_pixmap
    )

    # Title.
    title_font = QFont("Segoe UI", 84)
    title_font.setWeight(QFont.Weight.DemiBold)
    painter.setFont(title_font)

    title_y = 405
    title_x = 410

    painter.setPen(QColor(241, 245, 249))
    painter.drawText(
        QPointF(title_x, title_y),
        "Voxa"
    )

    metrics = QFontMetrics(title_font)
    voxa_width = metrics.horizontalAdvance("Voxa")
    view_gradient = QLinearGradient(
        QPointF(title_x + voxa_width, title_y - 70),
        QPointF(title_x + voxa_width + 340, title_y + 20)
    )
    view_gradient.setColorAt(0.0, QColor(131, 189, 255))
    view_gradient.setColorAt(1.0, QColor(79, 139, 235))
    painter.setPen(QPen(QBrush(view_gradient), 1))
    painter.drawText(
        QPointF(title_x + voxa_width, title_y),
        "View"
    )

    subtitle_font = QFont("Segoe UI", 24)
    painter.setFont(subtitle_font)
    painter.setPen(QColor(171, 183, 196))
    painter.drawText(
        QRectF(408, 428, 520, 56),
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        "Medical Imaging & Quantitative Analysis"
    )

    # Startup status, progress animation and version are intentionally not
    # baked into this pixmap. VoxaViewSplashScreen draws them as live child
    # widgets so they stay current and work with both the packaged PNG and
    # the generated fallback background.

    painter.end()
    return pixmap


class VoxaViewSplashScreen(QSplashScreen):
    """Compact branded splash with live status, busy bar and version overlay."""

    def __init__(self, pixmap, version_text=APP_VERSION):
        super().__init__(
            pixmap,
            Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.SplashScreen
        )

        self.version_text = str(version_text)

        self.status_label = QLabel(
            "Initializing application...",
            self
        )
        self.status_label.setAlignment(
            Qt.AlignmentFlag.AlignHCenter
            | Qt.AlignmentFlag.AlignVCenter
        )
        self.status_label.setStyleSheet(
            "QLabel { color: #c9d4e2; background: transparent; "
            "font-family: 'Segoe UI'; font-size: 13px; }"
        )

        self.progress_bar = QProgressBar(self)
        # Busy/indeterminate mode: this is a real Qt loading animation rather
        # than a percentage that pretends to know startup progress.
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setStyleSheet(
            "QProgressBar {"
            "  background-color: rgba(20, 31, 45, 185);"
            "  border: 1px solid rgba(133, 156, 185, 150);"
            "  border-radius: 4px;"
            "}"
            "QProgressBar::chunk {"
            "  background-color: #58a9ff;"
            "  border-radius: 3px;"
            "}"
        )

        self.version_label = QLabel(
            self.version_text,
            self
        )
        self.version_label.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignVCenter
        )
        self.version_label.setStyleSheet(
            "QLabel { color: #7890ad; background: transparent; "
            "font-family: 'Segoe UI'; font-size: 11px; }"
        )

        self._layout_overlay_widgets()

    def _layout_overlay_widgets(self):
        width = max(1, int(self.width()))
        height = max(1, int(self.height()))

        status_width = int(width * 0.66)
        status_height = 28
        status_x = int((width - status_width) / 2)
        status_y = int(height * 0.735)
        self.status_label.setGeometry(
            status_x,
            status_y,
            status_width,
            status_height
        )

        bar_width = int(width * 0.50)
        bar_x = int((width - bar_width) / 2)
        bar_y = int(height * 0.805)
        self.progress_bar.setGeometry(
            bar_x,
            bar_y,
            bar_width,
            8
        )

        version_width = 90
        version_height = 24
        margin_x = max(18, int(width * 0.028))
        margin_y = max(14, int(height * 0.028))
        self.version_label.setGeometry(
            width - version_width - margin_x,
            height - version_height - margin_y,
            version_width,
            version_height
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_overlay_widgets()

    def set_status(self, message):
        self.status_label.setText(str(message))
        self.status_label.raise_()
        self.progress_bar.raise_()
        self.version_label.raise_()


def scale_voxaview_splash_pixmap(pixmap):
    """Keep the splash compact and centered rather than nearly full-screen."""
    if pixmap is None or pixmap.isNull():
        return pixmap

    # A good desktop splash-card target: large enough to read, but clearly
    # smaller than the main application. Also adapt down on smaller displays.
    max_width = 850
    max_height = 640

    app = QApplication.instance()
    screen = None
    if app is not None:
        screen = app.primaryScreen()

    if screen is not None:
        available = screen.availableGeometry()
        max_width = min(
            max_width,
            max(520, int(available.width() * 0.62))
        )
        max_height = min(
            max_height,
            max(390, int(available.height() * 0.68))
        )

    if (
        pixmap.width() <= max_width
        and pixmap.height() <= max_height
    ):
        return pixmap

    return pixmap.scaled(
        max_width,
        max_height,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation
    )


def center_voxaview_splash(splash):
    """Explicitly center the splash on the primary display."""
    if splash is None:
        return

    app = QApplication.instance()
    if app is None:
        return

    screen = app.primaryScreen()
    if screen is None:
        return

    available = screen.availableGeometry()
    target_x = (
        available.x()
        + int((available.width() - splash.width()) / 2)
    )
    target_y = (
        available.y()
        + int((available.height() - splash.height()) / 2)
    )
    splash.move(target_x, target_y)
