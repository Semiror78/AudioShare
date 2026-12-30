"""
Minimalist studio PyQt6 widgets and monochrome vector icon helpers for AudioShare.
"""
import math
import struct
import time
from typing import List

from PyQt6.QtCore import QBuffer, QIODevice, QPointF, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)
from PyQt6.QtWidgets import QCheckBox, QWidget


def render_app_icon_image(size: int = 128, is_live: bool = False) -> QImage:
    """Render a flat minimalist monochrome AudioShare icon at the requested pixel size."""
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)

    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    margin = size * 0.06
    rect = QRectF(margin, margin, size - margin * 2, size - margin * 2)
    radius = size * 0.23

    # Flat matte obsidian square with subtle hairline border
    painter.setPen(QPen(QColor("#2E2E34"), max(1.0, size * 0.025)))
    painter.setBrush(QColor("#141417"))
    painter.drawRoundedRect(rect, radius, radius)

    # Symmetrical 5-bar waveform mark in crisp off-white
    heights = (0.24, 0.44, 0.62, 0.44, 0.24)
    bar_w = size * 0.075
    gap = size * 0.055
    total_w = len(heights) * bar_w + (len(heights) - 1) * gap
    start_x = (size - total_w) / 2.0
    cy = size / 2.0

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#FAFAFA"))
    for i, h_frac in enumerate(heights):
        bh = size * h_frac
        bx = start_x + i * (bar_w + gap)
        by = cy - bh / 2.0
        painter.drawRoundedRect(QRectF(bx, by, bar_w, bh), bar_w / 2.0, bar_w / 2.0)

    if is_live:
        dot_r = size * 0.145
        dot_cx = size * 0.81
        dot_cy = size * 0.19
        painter.setPen(QPen(QColor("#0A0A0B"), max(1.5, size * 0.045)))
        painter.setBrush(QColor("#10B981"))
        painter.drawEllipse(QRectF(dot_cx - dot_r, dot_cy - dot_r, dot_r * 2, dot_r * 2))

    painter.end()
    return img


def create_app_icon(is_live: bool = False) -> QIcon:
    """Create a multi-resolution QIcon for window and system tray."""
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(QPixmap.fromImage(render_app_icon_image(sz, is_live=is_live)))
    return icon


def save_app_ico(path: str) -> None:
    """Write a multi-resolution Windows .ico file (PNG-in-ICO format)."""
    sizes: List[int] = [16, 24, 32, 48, 64, 128, 256]
    frames: List[bytes] = []
    for sz in sizes:
        img = render_app_icon_image(sz, is_live=False)
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        frames.append(bytes(buf.data()))
        buf.close()

    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries = bytearray()
    for sz, data in zip(sizes, frames):
        dim = 0 if sz >= 256 else sz
        entries.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset))
        offset += len(data)

    with open(path, "wb") as f:
        f.write(header)
        f.write(bytes(entries))
        for data in frames:
            f.write(data)


def _render_glyph_pixmap(name: str, color: str, px_size: int) -> QPixmap:
    """Draw crisp vector monochrome icons on a 16x16 logical grid scaled to px_size."""
    img = QImage(px_size, px_size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = px_size / 16.0
    col = QColor(color)
    pen = QPen(col, 1.5 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)

    if name == "play":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        poly = QPolygonF([QPointF(4.6 * s, 3.0 * s), QPointF(12.8 * s, 8.0 * s), QPointF(4.6 * s, 13.0 * s)])
        p.drawPolygon(poly)

    elif name == "stop":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(QRectF(4.0 * s, 4.0 * s, 8.0 * s, 8.0 * s), 1.4 * s, 1.4 * s)

    elif name == "refresh":
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(3.0 * s, 3.0 * s, 10.0 * s, 10.0 * s), 40 * 16, 275 * 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        head = QPolygonF([QPointF(13.4 * s, 2.8 * s), QPointF(13.6 * s, 6.4 * s), QPointF(10.0 * s, 5.8 * s)])
        p.drawPolygon(head)

    elif name == "shuffle":
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(QPointF(2.8 * s, 4.5 * s), QPointF(6.2 * s, 4.5 * s))
        p.drawLine(QPointF(6.2 * s, 4.5 * s), QPointF(10.2 * s, 11.5 * s))
        p.drawLine(QPointF(10.2 * s, 11.5 * s), QPointF(13.0 * s, 11.5 * s))
        p.drawLine(QPointF(2.8 * s, 11.5 * s), QPointF(6.2 * s, 11.5 * s))
        p.drawLine(QPointF(6.2 * s, 11.5 * s), QPointF(10.2 * s, 4.5 * s))
        p.drawLine(QPointF(10.2 * s, 4.5 * s), QPointF(13.0 * s, 4.5 * s))
        # Tiny arrowheads on right
        p.drawPolyline(QPolygonF([QPointF(11.4 * s, 2.9 * s), QPointF(13.2 * s, 4.5 * s), QPointF(11.4 * s, 6.1 * s)]))
        p.drawPolyline(QPolygonF([QPointF(11.4 * s, 9.9 * s), QPointF(13.2 * s, 11.5 * s), QPointF(11.4 * s, 13.1 * s)]))

    elif name == "help":
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(2.2 * s, 2.2 * s, 11.6 * s, 11.6 * s))
        path = QPainterPath()
        path.moveTo(6.2 * s, 6.3 * s)
        path.cubicTo(6.2 * s, 4.7 * s, 9.8 * s, 4.7 * s, 9.8 * s, 6.5 * s)
        path.cubicTo(9.8 * s, 7.8 * s, 8.0 * s, 7.8 * s, 8.0 * s, 9.2 * s)
        p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawEllipse(QPointF(8.0 * s, 11.4 * s), 0.9 * s, 0.9 * s)

    elif name == "copy":
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(5.5 * s, 5.5 * s, 7.5 * s, 7.5 * s), 1.3 * s, 1.3 * s)
        back = QPainterPath()
        back.moveTo(5.5 * s, 10.5 * s)
        back.lineTo(4.0 * s, 10.5 * s)
        back.quadTo(3.0 * s, 10.5 * s, 3.0 * s, 9.5 * s)
        back.lineTo(3.0 * s, 4.0 * s)
        back.quadTo(3.0 * s, 3.0 * s, 4.0 * s, 3.0 * s)
        back.lineTo(9.5 * s, 3.0 * s)
        back.quadTo(10.5 * s, 3.0 * s, 10.5 * s, 4.0 * s)
        back.lineTo(10.5 * s, 5.5 * s)
        p.drawPath(back)

    elif name == "open":
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        box = QPainterPath()
        box.moveTo(8.5 * s, 3.2 * s)
        box.lineTo(4.2 * s, 3.2 * s)
        box.quadTo(3.0 * s, 3.2 * s, 3.0 * s, 4.4 * s)
        box.lineTo(3.0 * s, 11.8 * s)
        box.quadTo(3.0 * s, 13.0 * s, 4.2 * s, 13.0 * s)
        box.lineTo(11.6 * s, 13.0 * s)
        box.quadTo(12.8 * s, 13.0 * s, 12.8 * s, 11.8 * s)
        box.lineTo(12.8 * s, 7.5 * s)
        p.drawPath(box)
        p.drawLine(QPointF(7.8 * s, 8.2 * s), QPointF(13.0 * s, 3.0 * s))
        p.drawPolyline(QPolygonF([QPointF(9.8 * s, 3.0 * s), QPointF(13.0 * s, 3.0 * s), QPointF(13.0 * s, 6.2 * s)]))

    elif name == "save":
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(QPointF(8.0 * s, 2.8 * s), QPointF(8.0 * s, 10.2 * s))
        p.drawPolyline(QPolygonF([QPointF(5.2 * s, 7.6 * s), QPointF(8.0 * s, 10.5 * s), QPointF(10.8 * s, 7.6 * s)]))
        p.drawPolyline(QPolygonF([
            QPointF(3.0 * s, 10.5 * s),
            QPointF(3.0 * s, 12.8 * s),
            QPointF(13.0 * s, 12.8 * s),
            QPointF(13.0 * s, 10.5 * s),
        ]))

    elif name in ("volume", "mute"):
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        cone = QPolygonF([
            QPointF(2.8 * s, 6.2 * s),
            QPointF(5.4 * s, 6.2 * s),
            QPointF(8.8 * s, 3.4 * s),
            QPointF(8.8 * s, 12.6 * s),
            QPointF(5.4 * s, 9.8 * s),
            QPointF(2.8 * s, 9.8 * s),
        ])
        p.drawPolygon(cone)
        if name == "volume":
            p.drawArc(QRectF(8.5 * s, 5.0 * s, 4.0 * s, 6.0 * s), -48 * 16, 96 * 16)
        else:
            p.drawLine(QPointF(11.0 * s, 5.8 * s), QPointF(14.0 * s, 10.2 * s))
            p.drawLine(QPointF(14.0 * s, 5.8 * s), QPointF(11.0 * s, 10.2 * s))

    p.end()
    return QPixmap.fromImage(img)


def make_glyph_icon(name: str, color: str = "#D4D4D8", size: int = 16) -> QIcon:
    """Create a HiDPI-crisp monochrome QIcon for buttons."""
    icon = QIcon()
    icon.addPixmap(_render_glyph_pixmap(name, color, size))
    icon.addPixmap(_render_glyph_pixmap(name, color, size * 2))
    return icon


class StereoVUMeter(QWidget):
    """Minimalist segmented LED-style studio L/R VU meter in dBFS with peak hold."""

    DB_MIN = -48.0
    DB_MAX = 0.0
    NUM_SEGMENTS = 36

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(48)
        self.setMaximumHeight(54)

        self._level_l = 0.0
        self._level_r = 0.0
        self._peak_l = 0.0
        self._peak_r = 0.0
        self._peak_ts_l = 0.0
        self._peak_ts_r = 0.0
        self._muted = False

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    @classmethod
    def _linear_to_norm(cls, linear_val: float) -> float:
        if linear_val <= 1e-4:
            return 0.0
        db = 20.0 * math.log10(min(1.0, linear_val))
        norm = (db - cls.DB_MIN) / (cls.DB_MAX - cls.DB_MIN)
        return max(0.0, min(1.0, norm))

    def set_levels(self, left_linear: float, right_linear: float) -> None:
        now = time.monotonic()
        nl = self._linear_to_norm(left_linear)
        nr = self._linear_to_norm(right_linear)

        self._level_l = max(nl, self._level_l * 0.65)
        self._level_r = max(nr, self._level_r * 0.65)

        if nl >= self._peak_l:
            self._peak_l = nl
            self._peak_ts_l = now
        if nr >= self._peak_r:
            self._peak_r = nr
            self._peak_ts_r = now

        if not self._timer.isActive():
            self._timer.start()
        self.update()

    def set_muted(self, muted: bool) -> None:
        self._muted = bool(muted)
        self.update()

    def reset(self) -> None:
        self._level_l = 0.0
        self._level_r = 0.0
        self._peak_l = 0.0
        self._peak_r = 0.0
        self._timer.stop()
        self.update()

    def _tick(self) -> None:
        now = time.monotonic()
        self._level_l = max(0.0, self._level_l - 0.035)
        self._level_r = max(0.0, self._level_r - 0.035)

        if now - self._peak_ts_l > 0.75:
            self._peak_l = max(0.0, self._peak_l - 0.025)
        if now - self._peak_ts_r > 0.75:
            self._peak_r = max(0.0, self._peak_r - 0.025)

        if self._level_l <= 0.001 and self._level_r <= 0.001 and self._peak_l <= 0.001 and self._peak_r <= 0.001:
            self._level_l = self._level_r = self._peak_l = self._peak_r = 0.0
            self._timer.stop()
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w = self.width()
        label_w = 16
        bar_x = label_w + 6
        bar_w = max(60, w - bar_x - 4)
        bar_h = 11
        gap = 5
        top_y = 4

        painter.setFont(QFont("Consolas", 8, QFont.Weight.Bold))
        channels = [
            ("L", self._level_l, self._peak_l, top_y),
            ("R", self._level_r, self._peak_r, top_y + bar_h + gap),
        ]

        seg_gap = 1.6
        inner_pad = 2.0
        usable_w = bar_w - inner_pad * 2
        seg_w = (usable_w - seg_gap * (self.NUM_SEGMENTS - 1)) / self.NUM_SEGMENTS

        for ch_name, level, peak, y in channels:
            painter.setPen(QColor("#71717A"))
            painter.drawText(QRectF(0, y - 1, label_w, bar_h + 2), Qt.AlignmentFlag.AlignCenter, ch_name)

            # Matte track container
            painter.setPen(QPen(QColor("#222226"), 1))
            painter.setBrush(QColor("#0A0A0B"))
            painter.drawRoundedRect(QRectF(bar_x, y, bar_w, bar_h), 3, 3)

            lit_count = int(round(level * self.NUM_SEGMENTS))
            peak_idx = int(round(peak * self.NUM_SEGMENTS)) - 1

            painter.setPen(Qt.PenStyle.NoPen)
            for idx in range(self.NUM_SEGMENTS):
                sx = bar_x + inner_pad + idx * (seg_w + seg_gap)
                seg_rect = QRectF(sx, y + 2, max(1.5, seg_w), bar_h - 4)
                is_peak = (peak > 0.02 and idx == peak_idx)
                is_lit = (idx < lit_count)

                if is_peak:
                    painter.setBrush(QColor("#71717A") if self._muted else QColor("#FAFAFA"))
                elif is_lit:
                    if self._muted:
                        painter.setBrush(QColor("#3F3F46"))
                    else:
                        frac = (idx + 1) / self.NUM_SEGMENTS
                        if frac > 0.96:
                            painter.setBrush(QColor("#EF4444"))
                        elif frac > 0.875:
                            painter.setBrush(QColor("#F59E0B"))
                        else:
                            painter.setBrush(QColor("#E4E4E7"))
                else:
                    painter.setBrush(QColor("#18181B"))

                painter.drawRoundedRect(seg_rect, 1.0, 1.0)

        # Bottom dBFS scale
        scale_y = top_y + bar_h * 2 + gap + 3
        painter.setFont(QFont("Consolas", 7))
        painter.setPen(QColor("#71717A"))
        for db in (-48, -24, -12, -6, 0):
            norm = (db - self.DB_MIN) / (self.DB_MAX - self.DB_MIN)
            tx = bar_x + norm * bar_w
            text = f"{db}" if db < 0 else "0 dB"
            align = (
                Qt.AlignmentFlag.AlignLeft
                if db == -48
                else (Qt.AlignmentFlag.AlignRight if db == 0 else Qt.AlignmentFlag.AlignHCenter)
            )
            rx = tx if db == -48 else (tx - 30 if db == 0 else tx - 15)
            painter.drawText(QRectF(rx, scale_y, 30, 12), align, text)

        painter.end()


class MinimalCheckBox(QCheckBox):
    """Flat minimalist checkbox with crisp vector checkmark."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)

    def sizeHint(self) -> QSize:
        fm = self.fontMetrics()
        w = 24 + fm.horizontalAdvance(self.text()) + 8
        h = max(22, fm.height() + 4)
        return QSize(w, h)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        h = self.height()
        box_sz = 15.0
        box_y = (h - box_sz) / 2.0
        box_rect = QRectF(1.0, box_y, box_sz, box_sz)

        enabled = self.isEnabled()
        checked = self.isChecked()
        hovered = self.underMouse()

        if checked:
            fill = QColor("#FAFAFA") if enabled else QColor("#3F3F46")
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(box_rect, 4.0, 4.0)

            check_col = QColor("#09090B") if enabled else QColor("#0A0A0B")
            pen = QPen(check_col, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPolyline(QPolygonF([
                QPointF(1.0 + 3.6, box_y + 7.8),
                QPointF(1.0 + 6.5, box_y + 10.7),
                QPointF(1.0 + 11.4, box_y + 4.8),
            ]))
        else:
            fill = QColor("#18181B") if enabled else QColor("#141416")
            border = QColor("#71717A") if (hovered and enabled) else (QColor("#3F3F46") if enabled else QColor("#222226"))
            painter.setPen(QPen(border, 1.0))
            painter.setBrush(fill)
            painter.drawRoundedRect(box_rect, 4.0, 4.0)

        text_col = QColor("#A1A1AA") if enabled else QColor("#52525B")
        painter.setPen(text_col)
        painter.setFont(self.font())
        painter.drawText(QRectF(23.0, 0.0, max(10.0, self.width() - 23.0), float(h)), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        painter.end()
