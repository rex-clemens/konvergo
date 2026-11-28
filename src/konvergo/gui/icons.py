"""Icônes de l'application, dessinées en vectoriel (style ligne, bleu Windows).

Dessinées par programme pour rester nettes à toutes les échelles d'affichage
et éviter des dizaines de fichiers images à maintenir.
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QStyle

INK = QColor("#2B2B2B")
BLUE = QColor("#0078D4")
FILL = QColor("#CDE3F6")
RED = QColor("#C42B1C")
ORANGE = QColor("#E8762B")
GREEN = QColor("#107C10")
GREY = QColor("#8A8A8A")


def _poly(*pts):
    return QPolygonF([QPointF(x, y) for x, y in pts])


def _box(p: QPainter, x: float, y: float, w: float, h: float, d: float, fill=FILL) -> None:
    p.setBrush(fill)
    p.drawPolygon(_poly((x, y + d), (x + w, y + d), (x + w, y + d + h), (x, y + d + h)))
    p.setBrush(fill.lighter(108))
    p.drawPolygon(_poly((x, y + d), (x + d, y), (x + w + d, y), (x + w, y + d)))
    p.setBrush(fill.darker(108))
    p.drawPolygon(_poly((x + w, y + d), (x + w + d, y), (x + w + d, y + h), (x + w, y + d + h)))


def _cyl(p: QPainter, cx: float, top: float, w: float, h: float, fill=FILL) -> None:
    p.setBrush(fill)
    path = QPainterPath()
    path.moveTo(cx - w / 2, top)
    path.lineTo(cx - w / 2, top + h)
    path.arcTo(QRectF(cx - w / 2, top + h - w / 6, w, w / 3), 180, 180)
    path.lineTo(cx + w / 2, top)
    path.closeSubpath()
    p.drawPath(path)
    p.setBrush(fill.lighter(110))
    p.drawEllipse(QRectF(cx - w / 2, top - w / 6, w, w / 3))


def _draw(name: str, p: QPainter) -> None:
    pen = QPen(INK, 1.4)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    if name == "box":
        _box(p, 3, 6, 13, 12, 5)
    elif name == "cylinder":
        _cyl(p, 12, 6, 14, 13)
    elif name == "extrude":
        p.setBrush(FILL)
        p.drawPolygon(_poly((4, 17), (14, 17), (20, 13), (10, 13)))
        p.setPen(QPen(BLUE, 1.8))
        p.drawLine(QPointF(12, 15), QPointF(12, 4))
        p.drawPolyline(_poly((9, 7), (12, 3.5), (15, 7)))
    elif name == "revolve":
        _cyl(p, 13, 7, 12, 11)
        p.setPen(QPen(BLUE, 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(2, 3, 20, 8), 200 * 16, 280 * 16)
        p.drawLine(QPointF(13, 2), QPointF(13, 22))
    elif name == "hole":
        _box(p, 3, 8, 13, 9, 5)
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(8, 9, 7, 3))
        p.setPen(QPen(BLUE, 1.6))
        p.drawLine(QPointF(11.5, 1.5), QPointF(11.5, 8))
    elif name == "fillet":
        p.setBrush(FILL)
        path = QPainterPath()
        path.moveTo(4, 20)
        path.lineTo(4, 10)
        path.quadTo(4, 4, 10, 4)
        path.lineTo(20, 4)
        path.lineTo(20, 20)
        path.closeSubpath()
        p.drawPath(path)
        p.setPen(QPen(BLUE, 2))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(4, 4, 12, 12), 90 * 16, 90 * 16)
    elif name == "chamfer":
        p.setBrush(FILL)
        p.drawPolygon(_poly((4, 20), (4, 10), (10, 4), (20, 4), (20, 20)))
        p.setPen(QPen(BLUE, 2))
        p.drawLine(QPointF(4, 10), QPointF(10, 4))
    elif name == "import":
        p.setBrush(QColor("white"))
        p.drawPolygon(_poly((5, 3), (14, 3), (19, 8), (19, 21), (5, 21)))
        p.drawPolyline(_poly((14, 3), (14, 8), (19, 8)))
        p.setPen(QPen(BLUE, 1.8))
        p.drawLine(QPointF(12, 10), QPointF(12, 18))
        p.drawPolyline(_poly((9, 15), (12, 18.5), (15, 15)))
    elif name == "params":
        p.setFont(p.font())
        f = p.font()
        f.setBold(True)
        f.setPointSizeF(9)
        p.setFont(f)
        p.setBrush(QColor("white"))
        p.drawRect(QRectF(3, 4, 18, 16))
        p.setPen(BLUE)
        p.drawText(QRectF(3, 4, 18, 16), Qt.AlignCenter, "ƒx")
    elif name == "material":
        p.setBrush(QColor("#B8C2CC"))
        p.drawPolygon(_poly((3, 16), (12, 11), (21, 16), (12, 21)))
        p.setBrush(QColor("#D5DCE3"))
        p.drawPolygon(_poly((3, 11), (12, 6), (21, 11), (12, 16)))
        p.setBrush(QColor("#EEF1F4"))
        p.drawPolygon(_poly((3, 7), (12, 2), (21, 7), (12, 12)))
    elif name == "section":
        p.setBrush(FILL)
        p.drawRect(QRectF(2, 9, 7, 6))
        p.drawRect(QRectF(9, 6, 7, 12))
        p.drawRect(QRectF(16, 4, 6, 16))
        p.setPen(QPen(GREY, 1, Qt.DashDotLine))
        p.drawLine(QPointF(1, 12), QPointF(23, 12))
    elif name == "groove":
        p.setBrush(FILL)
        p.drawPolygon(_poly((2, 5), (9, 5), (9, 9), (14, 9), (14, 5), (22, 5), (22, 19), (14, 19), (14, 15),
                            (9, 15), (9, 19), (2, 19)))
        p.setPen(QPen(BLUE, 2))
        p.drawLine(QPointF(11.5, 1), QPointF(11.5, 9))
    elif name == "drill":
        p.setBrush(FILL)
        p.drawRect(QRectF(3, 5, 18, 14))
        p.setBrush(QColor("white"))
        p.drawPolygon(_poly((3, 9.5), (13, 9.5), (16, 12), (13, 14.5), (3, 14.5)))
        p.setPen(QPen(BLUE, 1.6))
        p.drawLine(QPointF(1, 12), QPointF(19, 12))
    elif name == "thread":
        p.setBrush(FILL)
        p.drawRect(QRectF(3, 7, 18, 10))
        p.setPen(QPen(BLUE, 1.4))
        for x in range(5, 21, 3):
            p.drawLine(QPointF(x, 7), QPointF(x + 2, 17))
    elif name == "stock":
        p.setPen(QPen(GREY, 1.3, Qt.DashLine))
        _cyl(p, 12, 5, 16, 14, QColor(235, 235, 235))
    elif name == "turning":
        _cyl(p, 12, 4, 10, 16)
        p.setPen(QPen(ORANGE, 2))
        p.drawLine(QPointF(19, 4), QPointF(15, 9))
    elif name == "part":
        _box(p, 3, 7, 12, 11, 6)
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(7, 8, 6, 2.6))
    elif name == "gamme":
        p.setBrush(QColor("white"))
        p.drawRect(QRectF(4, 3, 16, 18))
        p.setPen(QPen(BLUE, 1.4))
        for y in (8, 12, 16):
            p.drawLine(QPointF(7, y), QPointF(17, y))
    elif name == "proof":
        p.setBrush(QColor("white"))
        p.drawRect(QRectF(4, 3, 16, 18))
        p.setPen(QPen(GREEN, 2.2))
        p.drawPolyline(_poly((7, 12), (10.5, 16), (17, 7)))
    elif name.startswith("view_"):
        if name == "view_fit":
            p.setPen(QPen(INK, 1.4))
            for (x, y, dx, dy) in ((3, 3, 1, 1), (21, 3, -1, 1), (3, 21, 1, -1), (21, 21, -1, -1)):
                p.drawPolyline(_poly((x, y + 5 * dy), (x, y), (x + 5 * dx, y)))
            _box(p, 8, 9, 6, 5, 3)
            return
        _box(p, 4, 7, 12, 11, 5, QColor("#EEF1F4"))
        hl = {"view_iso": None, "view_front": "front", "view_top": "top", "view_right": "right"}[name]
        p.setBrush(BLUE)
        if hl == "front":
            p.drawPolygon(_poly((4, 12), (16, 12), (16, 23), (4, 23)))
        elif hl == "top":
            p.drawPolygon(_poly((4, 12), (9, 7), (21, 7), (16, 12)))
        elif hl == "right":
            p.drawPolygon(_poly((16, 12), (21, 7), (21, 18), (16, 23)))
        else:
            p.setPen(QPen(BLUE, 1.6))
            p.drawLine(QPointF(16, 12), QPointF(16, 23))
            p.drawLine(QPointF(16, 12), QPointF(4, 12))
            p.drawLine(QPointF(16, 12), QPointF(21, 7))
    elif name == "mesh":
        p.setBrush(FILL)
        p.drawPolygon(_poly((3, 20), (12, 3), (21, 20)))
        p.setPen(QPen(BLUE, 1.2))
        p.drawPolyline(_poly((7.5, 11.5), (16.5, 11.5), (12, 20), (7.5, 11.5)))
    elif name == "sim":
        p.setPen(Qt.NoPen)
        for k, col in enumerate(("#1E40C8", "#14B4E6", "#18B43A", "#F0D200", "#E0281E")):
            p.setBrush(QColor(col))
            p.drawRect(QRectF(3 + k * 3.6, 9 - k * 0.8, 3.7, 7 + k * 1.6))
        p.setPen(QPen(INK, 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(3, 5.8, 18, 13.5))
    elif name == "motion":
        p.setBrush(ORANGE)
        p.drawEllipse(QRectF(2, 9, 6, 6))
        p.setPen(QPen(BLUE, 2.4))
        p.drawLine(QPointF(5, 12), QPointF(9, 5))
        p.drawLine(QPointF(9, 5), QPointF(17, 12))
        p.setPen(QPen(INK, 1.4))
        p.setBrush(FILL)
        p.drawRect(QRectF(16, 9, 6, 6))
        p.drawLine(QPointF(1, 19), QPointF(23, 19))
    elif name == "studio":
        p.setBrush(QColor("#3C4150"))
        p.drawRoundedRect(QRectF(2, 7, 20, 13), 2, 2)
        p.drawRect(QRectF(8, 4, 8, 4))
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(7.5, 9, 9, 9))
        p.setBrush(BLUE)
        p.drawEllipse(QRectF(10, 11.5, 4, 4))
    elif name == "design":
        p.setPen(QPen(INK, 1.4))
        p.setBrush(FILL)
        p.drawPolygon(_poly((4, 20), (4, 9), (12, 4), (20, 9), (20, 20)))
        p.setPen(QPen(ORANGE, 2))
        p.drawLine(QPointF(8, 17), QPointF(19, 6))
    elif name == "version":
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(3, 3, 18, 18))
        p.setPen(QPen(BLUE, 1.8))
        p.drawLine(QPointF(12, 12), QPointF(12, 6.5))
        p.drawLine(QPointF(12, 12), QPointF(16, 14))
    elif name == "play":
        p.setPen(Qt.NoPen)
        p.setBrush(GREEN)
        p.drawPolygon(_poly((6, 4), (20, 12), (6, 20)))
    elif name == "record":
        p.setPen(Qt.NoPen)
        p.setBrush(RED)
        p.drawEllipse(QRectF(5, 5, 14, 14))
    elif name == "run":
        p.setPen(Qt.NoPen)
        p.setBrush(GREEN)
        p.drawPolygon(_poly((5, 4), (19, 12), (5, 20)))
        p.setBrush(QColor("#1E40C8"))
        p.drawRect(QRectF(15, 15, 6, 6))
    elif name in ("ok", "error", "warning", "suppressed"):
        color = {"ok": GREEN, "error": RED, "warning": ORANGE, "suppressed": GREY}[name]
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawEllipse(QRectF(5, 5, 14, 14))
        p.setPen(QPen(QColor("white"), 2.2))
        if name == "ok":
            p.drawPolyline(_poly((8.5, 12), (11, 14.5), (15.5, 9.5)))
        elif name == "error":
            p.drawLine(QPointF(9, 9), QPointF(15, 15))
            p.drawLine(QPointF(15, 9), QPointF(9, 15))
        elif name == "warning":
            p.drawLine(QPointF(12, 8), QPointF(12, 13))
            p.drawPoint(QPointF(12, 16))
        else:
            p.drawLine(QPointF(9, 12), QPointF(15, 12))


@lru_cache(maxsize=None)
def icon(name: str) -> QIcon:
    """Icône dessinée, ou icône standard Windows (préfixe « std: »)."""
    if name.startswith("std:"):
        style = QApplication.style()
        return style.standardIcon(getattr(QStyle.StandardPixmap, name[4:]))
    ic = QIcon()
    for size in (16, 24, 32, 48):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(size / 24, size / 24)
        _draw(name, p)
        p.end()
        ic.addPixmap(pm)
    return ic


FEATURE_ICONS = {
    "box": "box", "cylinder": "cylinder", "extrude": "extrude", "revolve": "revolve", "hole": "hole",
    "fillet": "fillet", "chamfer": "chamfer", "import_step": "import",
}
