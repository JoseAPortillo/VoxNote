"""Splitters whose handles advertise the drag direction.

Each divider paints a centered double arrow: left/right on a vertical divider
(the one that trades width) and up/down on a horizontal divider (the one that
trades height). The arrow is the affordance; the handle keeps the theme's hover
highlight, so it reads as draggable in both themes.
"""

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPolygon
from PySide6.QtWidgets import QSplitter, QSplitterHandle

# Wide enough for the arrow pair plus a little air; the default 4 px grip is
# too thin to show anything and too easy to miss with the mouse.
HANDLE_WIDTH = 14
# Arrow head half-length and the distance from the center to tip and base.
_ARROW = 4
_REACH = 6
_BASE = 2


class GripHandle(QSplitterHandle):
    """A splitter handle with a centered double arrow on its drag axis."""

    def __init__(self, orientation, parent=None):
        super().__init__(orientation, parent)
        if orientation == Qt.Orientation.Horizontal:
            # Vertical divider: dragging moves it left/right.
            self.setCursor(Qt.CursorShape.SplitHCursor)
        else:
            self.setCursor(Qt.CursorShape.SplitVCursor)

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = QColor(self.palette().color(QPalette.ColorRole.WindowText))
        color.setAlpha(190 if self.underMouse() else 120)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        for points in self._arrow_polygons():
            painter.drawPolygon(QPolygon(points))
        painter.end()

    def _arrow_polygons(self) -> list[list[QPoint]]:
        center = self.rect().center()
        x, y = center.x(), center.y()
        if self.orientation() == Qt.Orientation.Horizontal:
            # Left and right heads, tips outward on each side of the center.
            left = [
                QPoint(x - _REACH, y),
                QPoint(x - _BASE, y - _ARROW),
                QPoint(x - _BASE, y + _ARROW),
            ]
            right = [
                QPoint(x + _REACH, y),
                QPoint(x + _BASE, y - _ARROW),
                QPoint(x + _BASE, y + _ARROW),
            ]
            return [left, right]
        up = [
            QPoint(x, y - _REACH),
            QPoint(x - _ARROW, y - _BASE),
            QPoint(x + _ARROW, y - _BASE),
        ]
        down = [
            QPoint(x, y + _REACH),
            QPoint(x - _ARROW, y + _BASE),
            QPoint(x + _ARROW, y + _BASE),
        ]
        return [up, down]


class GripSplitter(QSplitter):
    """A splitter whose handles show which way they can be dragged."""

    def __init__(self, orientation, parent=None):
        super().__init__(orientation, parent)
        self.setHandleWidth(HANDLE_WIDTH)

    def createHandle(self) -> QSplitterHandle:
        return GripHandle(self.orientation(), self)
