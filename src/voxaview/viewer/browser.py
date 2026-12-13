# Copyright (c) 2026 Reza Piri.
from voxaview.app.qt import (
    QAbstractItemView,
    QByteArray,
    QColor,
    QDrag,
    QIcon,
    QImage,
    QListWidget,
    QListWidgetItem,
    QMimeData,
    QPainter,
    QPixmap,
    QRect,
    QSize,
    Qt,
)

import numpy as np

class SeriesListWidget(QListWidget):
    """Series browser with a PiriView-specific drag payload for collage drop."""

    MIME_TYPE = "application/x-voxaview-series-index"

    def __init__(self, viewer):
        super().__init__()
        self.viewer = viewer
        self.handling_mouse = False
        self.setDragEnabled(True)
        self.setDragDropMode(
            QAbstractItemView.DragDropMode.DragOnly
        )
        self.setDefaultDropAction(
            Qt.DropAction.CopyAction
        )

    def mousePressEvent(self, event):
        # A drag starts with a row change. Assignment belongs to the actual click or drop.
        self.handling_mouse = True
        try:
            super().mousePressEvent(event)
        finally:
            self.handling_mouse = False

    def startDrag(self, supported_actions):
        row = int(self.currentRow())
        item = self.currentItem()
        if row < 0 or item is None:
            return

        mime_data = QMimeData()
        mime_data.setData(
            self.MIME_TYPE,
            QByteArray(
                str(row).encode("ascii")
            )
        )

        drag = QDrag(self)
        drag.setMimeData(mime_data)

        try:
            icon_pixmap = item.icon().pixmap(
                QSize(96, 96)
            )
            if not icon_pixmap.isNull():
                drag.setPixmap(icon_pixmap)
        except Exception:
            pass

        drag.exec(
            Qt.DropAction.CopyAction
        )


class SeriesBrowser:
    def create_series_thumbnail_from_array(
        self,
        image,
        photometric="",
        window_center=None,
        window_width=None,
        target_size=96
    ):
        try:
            array = np.asarray(image)

            while array.ndim > 2:
                if (
                    array.ndim == 3
                    and array.shape[-1] in (3, 4)
                ):
                    rgb = array[..., :3].astype(
                        np.float32,
                        copy=False
                    )
                    array = (
                        0.299 * rgb[..., 0]
                        + 0.587 * rgb[..., 1]
                        + 0.114 * rgb[..., 2]
                    )
                    break

                array = array[
                    array.shape[0] // 2
                ]

            if array.ndim != 2:
                return None

            array = np.asarray(
                array,
                dtype=np.float32
            )
            finite = array[
                np.isfinite(array)
            ]

            if finite.size == 0:
                return None

            low = None
            high = None

            if (
                window_center is not None
                and window_width is not None
            ):
                try:
                    center = float(window_center[0])
                except Exception:
                    center = float(window_center)

                try:
                    width = float(window_width[0])
                except Exception:
                    width = float(window_width)

                if (
                    np.isfinite(center)
                    and np.isfinite(width)
                    and width > 0
                ):
                    low = center - width / 2.0
                    high = center + width / 2.0

            if (
                low is None
                or high is None
                or high <= low
            ):
                low, high = np.percentile(
                    finite,
                    (2.0, 98.0)
                )
                low = float(low)
                high = float(high)

                if high <= low:
                    low = float(np.min(finite))
                    high = float(np.max(finite))

                if high <= low:
                    high = low + 1.0

            normalized = (
                np.clip(array, low, high) - low
            ) / max(high - low, 1.0e-12)

            thumb = np.asarray(
                np.round(normalized * 255.0),
                dtype=np.uint8
            )

            if str(photometric).upper() == "MONOCHROME1":
                thumb = 255 - thumb

            thumb = np.ascontiguousarray(thumb)
            height, width = thumb.shape

            qimage = QImage(
                thumb.data,
                int(width),
                int(height),
                int(thumb.strides[0]),
                QImage.Format.Format_Grayscale8
            ).copy()

            return QPixmap.fromImage(qimage).scaled(
                QSize(int(target_size), int(target_size)),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )

        except Exception:
            return None

    def create_series_placeholder_thumbnail(
        self,
        label,
        target_size=96
    ):
        size = max(48, int(target_size))

        pixmap = QPixmap(
            QSize(size, size)
        )
        pixmap.fill(
            QColor(40, 40, 40)
        )

        painter = QPainter(pixmap)

        try:
            painter.setPen(
                QColor(220, 220, 220)
            )
            font = painter.font()
            font.setBold(True)
            font.setPointSize(12)
            painter.setFont(font)

            painter.drawText(
                pixmap.rect(),
                (
                    Qt.AlignmentFlag.AlignCenter
                    | Qt.TextFlag.TextWordWrap
                ),
                str(label)[:12]
            )
        finally:
            painter.end()

        return pixmap

    def add_series_browser_item(
        self,
        uid,
        info,
        image_count,
        thumbnail=None
    ):
        source_type = str(
            self.series_source_types.get(
                uid,
                "DICOM"
            )
        ).upper()

        modality = str(
            info.get("modality", "")
        ).strip()
        number = str(
            info.get("number", "?")
        ).strip()
        description = str(
            info.get(
                "description",
                "Unnamed Series"
            )
        ).strip()

        if source_type == "NRRD":
            title = description or "NRRD Volume"
            compact_meta = "NRRD"
            tooltip_heading = "NRRD | 3D Volume"
            count_text = f"{int(image_count)} slices"
        elif source_type == "NIFTI":
            title = description or "NIfTI Volume"
            compact_meta = modality or "NIfTI"
            tooltip_heading = f"{modality or 'NIfTI'} | NIfTI Volume"
            count_text = f"{int(image_count)} slices"
        else:
            clean_number = number if number not in ("", "?") else ""
            title = (
                f"{clean_number}. {description}"
                if clean_number
                else description
            )
            compact_meta = modality or "DICOM"
            tooltip_heading = (
                f"{modality or 'DICOM'} | Series {number}"
            )
            count_text = f"{int(image_count)} images"

        if thumbnail is None:
            thumbnail = (
                self.create_series_placeholder_thumbnail(
                    modality or source_type,
                    target_size=128
                )
            )

        # v286: the image/slice count belongs to the image itself. Paint a
        # compact high-contrast badge across the lower edge of a copy so the
        # cached source thumbnail remains untouched.
        try:
            counted_thumbnail = QPixmap(thumbnail)
            if not counted_thumbnail.isNull():
                painter = QPainter(counted_thumbnail)
                painter.setRenderHint(
                    QPainter.RenderHint.TextAntialiasing,
                    True
                )
                badge_height = max(
                    20,
                    min(
                        28,
                        int(round(counted_thumbnail.height() * 0.22))
                    )
                )
                badge_rect = QRect(
                    0,
                    max(0, counted_thumbnail.height() - badge_height),
                    counted_thumbnail.width(),
                    badge_height
                )
                painter.fillRect(
                    badge_rect,
                    QColor(0, 0, 0, 178)
                )
                badge_font = painter.font()
                badge_font.setBold(True)
                badge_font.setPointSize(9)
                painter.setFont(badge_font)
                painter.setPen(QColor(255, 255, 255))
                painter.drawText(
                    badge_rect.adjusted(5, 0, -5, 0),
                    Qt.AlignmentFlag.AlignCenter,
                    count_text
                )
                painter.end()
                thumbnail = counted_thumbnail
        except Exception:
            pass

        item = QListWidgetItem(
            QIcon(thumbnail),
            f"{title}  •  {compact_meta}"
        )
        item.setData(
            Qt.ItemDataRole.UserRole,
            str(uid)
        )
        # Height stays fixed for the 128 px thumbnail, while width follows
        # the resizable Studies / Series pane.
        item.setSizeHint(
            QSize(0, 142)
        )
        item.setToolTip(
            (
                f"{tooltip_heading}\n"
                f"{description}\n"
                f"{count_text}"
            )
        )

        self.series_list.addItem(item)
