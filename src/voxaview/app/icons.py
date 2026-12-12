# Copyright (c) 2026 Reza Piri.
from voxaview.app.qt import (
    QColor,
    QIcon,
    QPainter,
    QPen,
    QPixmap,
    QPointF,
    QPolygonF,
    QRectF,
    Qt,
)


def create_medical_imaging_app_icon(size=256):
    """Create a self-contained CT / airway themed application icon."""
    side = max(64, int(size))
    pixmap = QPixmap(side, side)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    scale = float(side) / 256.0

    # App tile.
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(24, 31, 42))
    painter.drawRoundedRect(
        QRectF(8 * scale, 8 * scale, 240 * scale, 240 * scale),
        42 * scale,
        42 * scale
    )

    # CT gantry / axial image ring.
    ring_pen = QPen(QColor(225, 233, 240), 18 * scale)
    ring_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(ring_pen)
    painter.setBrush(QColor(49, 63, 78))
    painter.drawEllipse(
        QRectF(42 * scale, 42 * scale, 172 * scale, 172 * scale)
    )

    # Two simplified lung fields make the icon immediately medical/radiologic.
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(18, 24, 32))
    painter.drawEllipse(
        QRectF(70 * scale, 90 * scale, 48 * scale, 82 * scale)
    )
    painter.drawEllipse(
        QRectF(138 * scale, 90 * scale, 48 * scale, 82 * scale)
    )

    # Trachea and main bronchi.
    airway_pen = QPen(QColor(67, 208, 224), 14 * scale)
    airway_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    airway_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(airway_pen)
    painter.drawLine(
        QPointF(128 * scale, 68 * scale),
        QPointF(128 * scale, 125 * scale)
    )
    painter.drawLine(
        QPointF(128 * scale, 123 * scale),
        QPointF(101 * scale, 149 * scale)
    )
    painter.drawLine(
        QPointF(128 * scale, 123 * scale),
        QPointF(155 * scale, 149 * scale)
    )

    # Small AI nodes in the upper-right, kept subtle enough to remain readable
    # at taskbar/icon sizes.
    node_pen = QPen(QColor(245, 248, 250), 4 * scale)
    node_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(node_pen)
    painter.drawLine(
        QPointF(177 * scale, 63 * scale),
        QPointF(197 * scale, 75 * scale)
    )
    painter.drawLine(
        QPointF(177 * scale, 63 * scale),
        QPointF(184 * scale, 87 * scale)
    )
    painter.drawLine(
        QPointF(197 * scale, 75 * scale),
        QPointF(184 * scale, 87 * scale)
    )

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(245, 248, 250))
    for x, y in ((177, 63), (197, 75), (184, 87)):
        painter.drawEllipse(
            QPointF(x * scale, y * scale),
            6 * scale,
            6 * scale
        )

    painter.end()
    return QIcon(pixmap)


def create_right_palette_icon(kind, size=18):
    """Create small self-contained line icons for right-side palette navigation."""
    side = max(14, int(size))
    pixmap = QPixmap(side, side)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    scale = float(side) / 18.0
    pen = QPen(QColor(145, 160, 181), max(1.25, 1.55 * scale))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    key = str(kind).strip().lower()

    if key == "view":
        # Eye / image viewing.
        painter.drawEllipse(QRectF(2.0 * scale, 5.0 * scale, 14.0 * scale, 8.0 * scale))
        painter.setBrush(QColor(145, 160, 181))
        painter.drawEllipse(QPointF(9.0 * scale, 9.0 * scale), 2.1 * scale, 2.1 * scale)

    elif key == "measure":
        # Caliper / ruler.
        painter.drawLine(QPointF(3.0 * scale, 14.0 * scale), QPointF(14.5 * scale, 2.5 * scale))
        painter.drawLine(QPointF(2.2 * scale, 11.8 * scale), QPointF(5.2 * scale, 14.8 * scale))
        painter.drawLine(QPointF(12.8 * scale, 2.2 * scale), QPointF(15.8 * scale, 5.2 * scale))
        painter.drawLine(QPointF(7.0 * scale, 9.1 * scale), QPointF(8.5 * scale, 10.6 * scale))
        painter.drawLine(QPointF(9.5 * scale, 6.6 * scale), QPointF(11.0 * scale, 8.1 * scale))

    elif key == "segment":
        # Contoured structure / segmentation mask.
        polygon = QPolygonF([
            QPointF(4.0 * scale, 3.0 * scale),
            QPointF(12.7 * scale, 2.4 * scale),
            QPointF(15.3 * scale, 7.0 * scale),
            QPointF(13.4 * scale, 14.4 * scale),
            QPointF(7.0 * scale, 15.5 * scale),
            QPointF(2.6 * scale, 11.0 * scale),
            QPointF(3.2 * scale, 6.0 * scale)
        ])
        painter.drawPolygon(polygon)
        painter.setBrush(QColor(145, 160, 181, 90))
        painter.drawEllipse(QPointF(9.0 * scale, 9.0 * scale), 3.0 * scale, 3.0 * scale)

    elif key == "ai":
        # Small neural-network graph.
        nodes = [
            QPointF(4.0 * scale, 5.0 * scale),
            QPointF(4.0 * scale, 13.0 * scale),
            QPointF(9.0 * scale, 9.0 * scale),
            QPointF(14.0 * scale, 4.0 * scale),
            QPointF(14.0 * scale, 14.0 * scale)
        ]
        for first, second in ((0, 2), (1, 2), (2, 3), (2, 4)):
            painter.drawLine(nodes[first], nodes[second])
        painter.setBrush(QColor(145, 160, 181))
        for point in nodes:
            painter.drawEllipse(point, 1.55 * scale, 1.55 * scale)

    elif key == "brush":
        # Paint brush: filled bristles plus an outlined diagonal handle.
        bristles = QPolygonF([
            QPointF(2.8 * scale, 14.8 * scale),
            QPointF(4.3 * scale, 10.5 * scale),
            QPointF(7.5 * scale, 13.7 * scale)
        ])
        painter.setBrush(QColor(145, 160, 181, 150))
        painter.drawPolygon(bristles)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(QPointF(5.2 * scale, 10.9 * scale), QPointF(12.7 * scale, 3.4 * scale))
        painter.drawLine(QPointF(7.5 * scale, 13.2 * scale), QPointF(15.0 * scale, 5.7 * scale))
        painter.drawLine(QPointF(12.7 * scale, 3.4 * scale), QPointF(15.0 * scale, 5.7 * scale))
        painter.drawLine(QPointF(5.2 * scale, 10.9 * scale), QPointF(7.5 * scale, 13.2 * scale))

    elif key == "eraser":
        # Tilted eraser with a visible sleeve/seam.
        eraser = QPolygonF([
            QPointF(5.0 * scale, 3.0 * scale),
            QPointF(15.2 * scale, 8.1 * scale),
            QPointF(10.0 * scale, 15.0 * scale),
            QPointF(2.4 * scale, 11.2 * scale)
        ])
        painter.setBrush(QColor(145, 160, 181, 105))
        painter.drawPolygon(eraser)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(QPointF(6.2 * scale, 13.1 * scale), QPointF(11.5 * scale, 6.3 * scale))

    elif key == "stats":
        # Bar chart.
        painter.drawLine(QPointF(2.8 * scale, 15.0 * scale), QPointF(15.5 * scale, 15.0 * scale))
        painter.drawLine(QPointF(4.5 * scale, 14.0 * scale), QPointF(4.5 * scale, 9.5 * scale))
        painter.drawLine(QPointF(9.0 * scale, 14.0 * scale), QPointF(9.0 * scale, 5.5 * scale))
        painter.drawLine(QPointF(13.5 * scale, 14.0 * scale), QPointF(13.5 * scale, 2.8 * scale))

    painter.end()
    return QIcon(pixmap)


def create_viewport_control_icon(kind, size=18):
    """Create self-contained monochrome icons for the compact view toolbar."""
    side = max(14, int(size))
    pixmap = QPixmap(side, side)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    scale = float(side) / 18.0
    pen = QPen(QColor(154, 169, 190), max(1.2, 1.45 * scale))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    key = str(kind).strip().lower()

    if key in ("zoom_in", "zoom_out"):
        # Magnifying glass with + / -.
        painter.drawEllipse(QRectF(2.5 * scale, 2.5 * scale, 9.5 * scale, 9.5 * scale))
        painter.drawLine(QPointF(10.6 * scale, 10.6 * scale), QPointF(15.6 * scale, 15.6 * scale))
        painter.drawLine(QPointF(5.0 * scale, 7.25 * scale), QPointF(9.5 * scale, 7.25 * scale))
        if key == "zoom_in":
            painter.drawLine(QPointF(7.25 * scale, 5.0 * scale), QPointF(7.25 * scale, 9.5 * scale))

    elif key == "fit":
        # Four crop/fit corners.
        painter.drawLine(QPointF(3.0 * scale, 7.0 * scale), QPointF(3.0 * scale, 3.0 * scale))
        painter.drawLine(QPointF(3.0 * scale, 3.0 * scale), QPointF(7.0 * scale, 3.0 * scale))
        painter.drawLine(QPointF(11.0 * scale, 3.0 * scale), QPointF(15.0 * scale, 3.0 * scale))
        painter.drawLine(QPointF(15.0 * scale, 3.0 * scale), QPointF(15.0 * scale, 7.0 * scale))
        painter.drawLine(QPointF(3.0 * scale, 11.0 * scale), QPointF(3.0 * scale, 15.0 * scale))
        painter.drawLine(QPointF(3.0 * scale, 15.0 * scale), QPointF(7.0 * scale, 15.0 * scale))
        painter.drawLine(QPointF(11.0 * scale, 15.0 * scale), QPointF(15.0 * scale, 15.0 * scale))
        painter.drawLine(QPointF(15.0 * scale, 15.0 * scale), QPointF(15.0 * scale, 11.0 * scale))

    elif key == "window_level":
        # Split circle: a compact contrast / W-L symbol.
        painter.drawEllipse(QRectF(2.5 * scale, 2.5 * scale, 13.0 * scale, 13.0 * scale))
        painter.drawLine(QPointF(9.0 * scale, 3.0 * scale), QPointF(9.0 * scale, 15.0 * scale))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(154, 169, 190, 120))
        painter.drawPie(QRectF(3.2 * scale, 3.2 * scale, 11.6 * scale, 11.6 * scale), 90 * 16, 180 * 16)

    elif key == "3d":
        # Wireframe cube.
        front = QPolygonF([
            QPointF(4.0 * scale, 6.0 * scale),
            QPointF(10.5 * scale, 6.0 * scale),
            QPointF(10.5 * scale, 13.5 * scale),
            QPointF(4.0 * scale, 13.5 * scale)
        ])
        back = QPolygonF([
            QPointF(7.0 * scale, 3.0 * scale),
            QPointF(13.5 * scale, 3.0 * scale),
            QPointF(13.5 * scale, 10.5 * scale),
            QPointF(7.0 * scale, 10.5 * scale)
        ])
        painter.drawPolygon(front)
        painter.drawPolygon(back)
        for a, b in (
            (QPointF(4.0 * scale, 6.0 * scale), QPointF(7.0 * scale, 3.0 * scale)),
            (QPointF(10.5 * scale, 6.0 * scale), QPointF(13.5 * scale, 3.0 * scale)),
            (QPointF(10.5 * scale, 13.5 * scale), QPointF(13.5 * scale, 10.5 * scale)),
            (QPointF(4.0 * scale, 13.5 * scale), QPointF(7.0 * scale, 10.5 * scale))
        ):
            painter.drawLine(a, b)

    elif key == "brush":
        # Small angled paintbrush: handle plus a tapered brush head.
        painter.drawLine(
            QPointF(8.0 * scale, 11.0 * scale),
            QPointF(14.2 * scale, 4.8 * scale)
        )
        brush_head = QPolygonF([
            QPointF(3.0 * scale, 12.0 * scale),
            QPointF(6.4 * scale, 8.6 * scale),
            QPointF(9.4 * scale, 11.6 * scale),
            QPointF(6.0 * scale, 15.0 * scale)
        ])
        painter.drawPolygon(brush_head)
        painter.drawLine(
            QPointF(3.4 * scale, 12.7 * scale),
            QPointF(5.3 * scale, 14.6 * scale)
        )

    elif key == "eraser":
        # Tilted eraser with a separation line for the sleeve/end face.
        eraser = QPolygonF([
            QPointF(4.0 * scale, 12.7 * scale),
            QPointF(9.8 * scale, 6.9 * scale),
            QPointF(14.2 * scale, 11.3 * scale),
            QPointF(8.4 * scale, 17.1 * scale)
        ])
        painter.drawPolygon(eraser)
        painter.drawLine(
            QPointF(7.0 * scale, 9.7 * scale),
            QPointF(11.4 * scale, 14.1 * scale)
        )

    elif key == "open":
        # Folder / open-study symbol.
        painter.drawLine(QPointF(2.5 * scale, 6.0 * scale), QPointF(6.3 * scale, 6.0 * scale))
        painter.drawLine(QPointF(6.3 * scale, 6.0 * scale), QPointF(7.7 * scale, 4.2 * scale))
        painter.drawLine(QPointF(7.7 * scale, 4.2 * scale), QPointF(15.0 * scale, 4.2 * scale))
        painter.drawLine(QPointF(15.0 * scale, 4.2 * scale), QPointF(15.5 * scale, 13.8 * scale))
        painter.drawLine(QPointF(15.5 * scale, 13.8 * scale), QPointF(2.5 * scale, 13.8 * scale))
        painter.drawLine(QPointF(2.5 * scale, 13.8 * scale), QPointF(2.5 * scale, 6.0 * scale))
        painter.drawLine(QPointF(4.1 * scale, 8.0 * scale), QPointF(13.8 * scale, 8.0 * scale))

    elif key == "export":
        # Export arrow leaving a tray.
        painter.drawLine(QPointF(9.0 * scale, 3.0 * scale), QPointF(9.0 * scale, 11.0 * scale))
        painter.drawLine(QPointF(5.8 * scale, 6.2 * scale), QPointF(9.0 * scale, 3.0 * scale))
        painter.drawLine(QPointF(12.2 * scale, 6.2 * scale), QPointF(9.0 * scale, 3.0 * scale))
        painter.drawLine(QPointF(3.2 * scale, 10.0 * scale), QPointF(3.2 * scale, 14.6 * scale))
        painter.drawLine(QPointF(3.2 * scale, 14.6 * scale), QPointF(14.8 * scale, 14.6 * scale))
        painter.drawLine(QPointF(14.8 * scale, 14.6 * scale), QPointF(14.8 * scale, 10.0 * scale))

    elif key in ("undo", "redo"):
        # Curved history arrow. Redo mirrors Undo.
        if key == "undo":
            painter.drawArc(
                QRectF(3.0 * scale, 4.0 * scale, 12.0 * scale, 10.0 * scale),
                35 * 16,
                235 * 16
            )
            painter.drawLine(QPointF(4.0 * scale, 6.0 * scale), QPointF(2.5 * scale, 8.5 * scale))
            painter.drawLine(QPointF(2.5 * scale, 8.5 * scale), QPointF(5.3 * scale, 9.3 * scale))
        else:
            painter.drawArc(
                QRectF(3.0 * scale, 4.0 * scale, 12.0 * scale, 10.0 * scale),
                -90 * 16,
                235 * 16
            )
            painter.drawLine(QPointF(14.0 * scale, 6.0 * scale), QPointF(15.5 * scale, 8.5 * scale))
            painter.drawLine(QPointF(15.5 * scale, 8.5 * scale), QPointF(12.7 * scale, 9.3 * scale))

    elif key == "clear_slice":
        # One image slice with an X.
        painter.drawRect(QRectF(2.8 * scale, 3.4 * scale, 12.4 * scale, 11.2 * scale))
        painter.drawLine(QPointF(6.0 * scale, 6.5 * scale), QPointF(12.0 * scale, 12.0 * scale))
        painter.drawLine(QPointF(12.0 * scale, 6.5 * scale), QPointF(6.0 * scale, 12.0 * scale))

    elif key == "clear_all":
        # Stacked slices with an X across the active stack.
        painter.drawRect(QRectF(4.5 * scale, 2.5 * scale, 11.0 * scale, 10.0 * scale))
        painter.drawRect(QRectF(2.5 * scale, 5.0 * scale, 11.0 * scale, 10.0 * scale))
        painter.drawLine(QPointF(5.2 * scale, 7.7 * scale), QPointF(10.8 * scale, 12.5 * scale))
        painter.drawLine(QPointF(10.8 * scale, 7.7 * scale), QPointF(5.2 * scale, 12.5 * scale))

    elif key == "advanced":
        # Three horizontal adjustment sliders.
        for y, knob_x in ((4.5, 7.0), (9.0, 12.0), (13.5, 5.0)):
            painter.drawLine(QPointF(2.5 * scale, y * scale), QPointF(15.5 * scale, y * scale))
            painter.setBrush(QColor(154, 169, 190))
            painter.drawEllipse(QPointF(knob_x * scale, y * scale), 1.8 * scale, 1.8 * scale)
            painter.setBrush(Qt.BrushStyle.NoBrush)

    elif key == "layout":
        for x, y in ((2.5, 2.5), (9.5, 2.5), (2.5, 9.5), (9.5, 9.5)):
            painter.drawRect(QRectF(x * scale, y * scale, 6.0 * scale, 6.0 * scale))

    elif key == "crosshair":
        painter.drawLine(QPointF(9.0 * scale, 2.0 * scale), QPointF(9.0 * scale, 16.0 * scale))
        painter.drawLine(QPointF(2.0 * scale, 9.0 * scale), QPointF(16.0 * scale, 9.0 * scale))
        painter.drawEllipse(QPointF(9.0 * scale, 9.0 * scale), 2.2 * scale, 2.2 * scale)

    elif key == "plane_locator":
        # Orthogonal slice-position locator: a reference plane cutting a view.
        painter.drawRect(QRectF(2.5 * scale, 3.0 * scale, 13.0 * scale, 12.0 * scale))
        painter.drawLine(QPointF(3.5 * scale, 9.0 * scale), QPointF(14.5 * scale, 9.0 * scale))
        painter.drawLine(QPointF(6.0 * scale, 6.8 * scale), QPointF(6.0 * scale, 11.2 * scale))
        painter.drawLine(QPointF(12.0 * scale, 6.8 * scale), QPointF(12.0 * scale, 11.2 * scale))

    elif key == "apply":
        painter.drawLine(QPointF(3.0 * scale, 9.0 * scale), QPointF(7.0 * scale, 13.0 * scale))
        painter.drawLine(QPointF(7.0 * scale, 13.0 * scale), QPointF(15.0 * scale, 4.0 * scale))

    painter.end()
    return QIcon(pixmap)
