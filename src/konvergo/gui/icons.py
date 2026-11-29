"""Icônes de Konvergo : style « trait » professionnel, vectoriel.

Règles du jeu d'icônes (à respecter pour toute nouvelle icône) :
- grille 24 × 24, trait graphite de 1,5 px, extrémités et jonctions arrondies ;
- volumes en aplats gris clair (deux tons pour suggérer la 3D), jamais de dégradé ;
- une seule couleur d'accent (bleu) pour l'action de l'icône : sens d'une extrusion,
  arête traitée, élément sélectionné ;
- vert / orange / rouge réservés aux états (OK, attention, erreur).
Dessinées par programme : nettes à toutes les échelles, sans fichiers à maintenir.
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QStyle

INK = QColor("#2F3640")      # trait
LIGHT = QColor("#E7EAEE")    # face claire
MID = QColor("#CDD3DA")      # face ombrée
ACCENT = QColor("#1F6FD1")   # action
OK = QColor("#1E7B34")
WARN = QColor("#C8780A")
ERR = QColor("#C42B1C")
OFF = QColor("#8C939D")


def P(*pts):
    return QPolygonF([QPointF(x, y) for x, y in pts])


def _pen(p: QPainter, color=INK, w: float = 1.5, style=Qt.SolidLine) -> None:
    pen = QPen(color, w, style)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)


def _cube(p: QPainter, x, y, s, d, top=LIGHT, front=LIGHT, side=MID) -> None:
    """Cube en perspective cavalière : face avant (x, y+d, s), profondeur d."""
    _pen(p)
    p.setBrush(front)
    p.drawPolygon(P((x, y + d), (x + s, y + d), (x + s, y + d + s), (x, y + d + s)))
    p.setBrush(top)
    p.drawPolygon(P((x, y + d), (x + d, y), (x + s + d, y), (x + s, y + d)))
    p.setBrush(side)
    p.drawPolygon(P((x + s, y + d), (x + s + d, y), (x + s + d, y + s), (x + s, y + d + s)))


def _cyl(p: QPainter, cx, top, w, h, fill=LIGHT) -> None:
    _pen(p)
    p.setBrush(fill)
    path = QPainterPath()
    path.moveTo(cx - w / 2, top)
    path.lineTo(cx - w / 2, top + h)
    path.arcTo(QRectF(cx - w / 2, top + h - w / 5, w, w / 2.5), 180, 180)
    path.lineTo(cx + w / 2, top)
    p.drawPath(path)
    p.setBrush(LIGHT if fill == LIGHT else fill.lighter(110))
    p.drawEllipse(QRectF(cx - w / 2, top - w / 5, w, w / 2.5))


def _arrow(p: QPainter, x1, y1, x2, y2, color=ACCENT) -> None:
    import math

    _pen(p, color, 1.7)
    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    a = math.atan2(y2 - y1, x2 - x1)
    for da in (0.5, -0.5):  # demi-angle de la pointe : ~29°
        p.drawLine(QPointF(x2, y2), QPointF(x2 - 3.5 * math.cos(a + da), y2 - 3.5 * math.sin(a + da)))


def _doc(p: QPainter) -> None:
    _pen(p)
    p.setBrush(QColor("white"))
    p.drawPolygon(P((5, 2.5), (14.5, 2.5), (19, 7), (19, 21.5), (5, 21.5)))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(P((14.5, 2.5), (14.5, 7), (19, 7)))


def _draw(name: str, p: QPainter) -> None:  # noqa: C901 (catalogue d'icônes)
    p.setBrush(Qt.NoBrush)
    if name == "box":
        _cube(p, 3.5, 5, 12, 5)
    elif name == "cylinder":
        _cyl(p, 12, 6, 13, 12)
    elif name == "extrude":
        _pen(p)
        p.setBrush(LIGHT)
        p.drawPolygon(P((3, 18), (14, 18), (20, 14), (9, 14)))
        _arrow(p, 11.5, 15.5, 11.5, 3.5)
    elif name == "revolve":
        _pen(p, INK, 1.2, Qt.DashLine)
        p.drawLine(QPointF(12, 2), QPointF(12, 22))
        _pen(p)
        p.setBrush(LIGHT)
        p.drawPolygon(P((12, 6), (17, 6), (17, 10), (19, 10), (19, 18), (12, 18)))
        _pen(p, ACCENT, 1.6)
        p.drawArc(QRectF(3, 15, 18, 6), 200 * 16, 140 * 16)
    elif name == "hole":
        _cube(p, 3, 7, 13, 5)
        _pen(p)
        p.setBrush(MID)
        p.drawEllipse(QRectF(7.3, 10.2, 7.4, 2.6))
        _arrow(p, 11, 1.5, 11, 9)
    elif name == "fillet":
        _pen(p)
        p.setBrush(LIGHT)
        path = QPainterPath()
        path.moveTo(4, 20)
        path.lineTo(4, 11)
        path.quadTo(4, 4, 11, 4)
        path.lineTo(20, 4)
        path.lineTo(20, 20)
        path.closeSubpath()
        p.drawPath(path)
        _pen(p, ACCENT, 2.2)
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(4, 4, 14, 14), 90 * 16, 90 * 16)
    elif name == "chamfer":
        _pen(p)
        p.setBrush(LIGHT)
        p.drawPolygon(P((4, 20), (4, 10), (10, 4), (20, 4), (20, 20)))
        _pen(p, ACCENT, 2.2)
        p.drawLine(QPointF(4, 10), QPointF(10, 4))
    elif name in ("import", "archive"):
        _doc(p)
        if name == "archive":
            _pen(p, INK, 1.2)
            for y in (5, 8, 11):
                p.drawLine(QPointF(10, y), QPointF(12, y))
            p.drawRect(QRectF(9.5, 13, 3, 3.5))
        else:
            _arrow(p, 12, 9, 12, 18)
    elif name == "params":
        _pen(p)
        p.setBrush(QColor("white"))
        p.drawRoundedRect(QRectF(3, 4, 18, 16), 2, 2)
        _pen(p, INK, 1.2)
        for y, x in ((8.5, 14), (12, 8.5), (15.5, 12)):
            p.drawLine(QPointF(6, y), QPointF(18, y))
        _pen(p, ACCENT, 1.3)
        p.setBrush(QColor("white"))
        for y, x in ((8.5, 14), (12, 8.5), (15.5, 12)):
            p.drawEllipse(QPointF(x, y), 1.6, 1.6)
    elif name == "material":
        _pen(p)
        for k, col in enumerate((MID, LIGHT, QColor("white"))):
            y = 15 - k * 4.5
            p.setBrush(col)
            p.drawPolygon(P((3, y + 2), (12, y - 2.5), (21, y + 2), (12, y + 6.5)))
    elif name == "section":
        _pen(p, INK, 1.1, Qt.DashDotLine)
        p.drawLine(QPointF(1, 12), QPointF(23, 12))
        _pen(p)
        p.setBrush(LIGHT)
        p.drawPolygon(P((2, 9), (8, 9), (8, 6.5), (15, 6.5), (15, 4.5), (22, 4.5), (22, 19.5), (15, 19.5), (15, 17.5),
                        (8, 17.5), (8, 15), (2, 15)))
    elif name == "groove":
        _pen(p)
        p.setBrush(LIGHT)
        p.drawPolygon(P((2, 5), (9, 5), (9, 8.5), (14, 8.5), (14, 5), (22, 5), (22, 19), (14, 19), (14, 15.5),
                        (9, 15.5), (9, 19), (2, 19)))
        _pen(p, ACCENT, 2)
        p.drawLine(QPointF(9, 8.5), QPointF(14, 8.5))
    elif name == "drill":
        _pen(p)
        p.setBrush(LIGHT)
        p.drawRect(QRectF(3, 5, 18, 14))
        p.setBrush(QColor("white"))
        p.drawPolygon(P((3, 9.5), (13, 9.5), (16, 12), (13, 14.5), (3, 14.5)))
        _pen(p, ACCENT, 1.3, Qt.DashLine)
        p.drawLine(QPointF(1, 12), QPointF(19, 12))
    elif name == "thread":
        _pen(p)
        p.setBrush(LIGHT)
        p.drawRect(QRectF(3, 7, 18, 10))
        _pen(p, ACCENT, 1.3)
        for x in range(6, 21, 3):
            p.drawLine(QPointF(x - 1, 7), QPointF(x + 1, 17))
    elif name == "stock":
        _pen(p, OFF, 1.3, Qt.DashLine)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(4, 3, 16, 5))
        p.drawLine(QPointF(4, 5.5), QPointF(4, 18.5))
        p.drawLine(QPointF(20, 5.5), QPointF(20, 18.5))
        p.drawArc(QRectF(4, 16, 16, 5), 180 * 16, 180 * 16)
    elif name == "turning":
        _cyl(p, 11, 5, 11, 14)
        _pen(p, INK, 1.2, Qt.DashDotLine)
        p.drawLine(QPointF(11, 1.5), QPointF(11, 22.5))
        _pen(p, ACCENT, 1.8)
        p.drawLine(QPointF(21, 6), QPointF(17, 10))
    elif name == "part":
        _cube(p, 3.5, 6, 12, 5)
        _pen(p)
        p.setBrush(MID)
        p.drawEllipse(QRectF(7.5, 7, 5.5, 2))
    elif name == "gamme":
        _doc(p)
        _pen(p, INK, 1.2)
        for y in (10, 13.5, 17):
            p.drawLine(QPointF(8, y), QPointF(16, y))
    elif name == "proof":
        _doc(p)
        _pen(p, OK, 2)
        p.drawPolyline(P((8, 13.5), (11, 16.5), (16.5, 10)))
    elif name == "mesh":
        _pen(p)
        p.setBrush(LIGHT)
        p.drawPolygon(P((3, 20), (12, 3.5), (21, 20)))
        _pen(p, INK, 1.1)
        p.drawPolyline(P((7.5, 11.8), (16.5, 11.8), (12, 20), (7.5, 11.8)))
    elif name == "sim":
        _pen(p)
        p.setBrush(LIGHT)
        p.drawRect(QRectF(4, 11, 17, 4.5))
        p.drawLine(QPointF(4, 7), QPointF(4, 20))  # encastrement
        _pen(p, INK, 1.1)
        for y in (8, 11.5, 15, 18.5):
            p.drawLine(QPointF(4, y), QPointF(1.5, y + 2))
        _arrow(p, 19, 3, 19, 10)
    elif name == "cfd":
        _pen(p, ACCENT, 1.5)
        for y in (6, 12, 18):
            path = QPainterPath()
            path.moveTo(2, y)
            path.cubicTo(8, y - 3, 14, y + 3, 22, y)
            p.drawPath(path)
        _pen(p)
        p.setBrush(LIGHT)
        p.drawEllipse(QRectF(8, 9, 7, 6))
    elif name == "motion":
        _pen(p)
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(2.5, 9.5, 5, 5))
        _pen(p, INK, 2)
        p.drawLine(QPointF(5, 12), QPointF(9, 5))
        _pen(p, ACCENT, 2)
        p.drawLine(QPointF(9, 5), QPointF(17, 12))
        _pen(p)
        p.setBrush(LIGHT)
        p.drawRect(QRectF(15.5, 9.5, 6, 5))
        p.drawLine(QPointF(1, 18.5), QPointF(23, 18.5))
    elif name == "studio":
        _pen(p)
        p.setBrush(LIGHT)
        p.drawRoundedRect(QRectF(2.5, 7, 19, 13), 2, 2)
        p.drawRect(QRectF(8, 4, 8, 3))
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(7.5, 9, 9, 9))
        p.setBrush(INK)
        p.drawEllipse(QRectF(10.5, 12, 3, 3))
    elif name == "design":
        _pen(p)
        p.setBrush(LIGHT)
        p.drawPolygon(P((3, 20), (3, 11), (11, 4), (21, 4), (21, 20)))
        _pen(p, ACCENT, 1.8)
        p.drawLine(QPointF(7, 17), QPointF(17, 7))
    elif name == "version":
        _pen(p)
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(3.5, 3.5, 17, 17))
        p.drawLine(QPointF(12, 12), QPointF(12, 7))
        _pen(p, ACCENT, 1.6)
        p.drawLine(QPointF(12, 12), QPointF(15.5, 14))
    elif name in ("play", "run"):
        _pen(p, OK, 1.5)
        p.setBrush(QColor(OK).lighter(185))
        p.drawPolygon(P((7, 4.5), (19, 12), (7, 19.5)))
    elif name == "record":
        _pen(p, ERR, 1.5)
        p.setBrush(QColor(ERR).lighter(170))
        p.drawEllipse(QRectF(5, 5, 14, 14))
    elif name == "server":
        _pen(p)
        p.setBrush(LIGHT)
        for y in (3.5, 9.5, 15.5):
            p.drawRoundedRect(QRectF(4, y, 16, 5), 1, 1)
        _pen(p, ACCENT, 2)
        for y in (6, 12, 18):
            p.drawPoint(QPointF(16.5, y))
    elif name.startswith("view_"):
        if name == "view_fit":
            _pen(p)
            for (x, y, dx, dy) in ((3, 3, 1, 1), (21, 3, -1, 1), (3, 21, 1, -1), (21, 21, -1, -1)):
                p.drawPolyline(P((x, y + 5 * dy), (x, y), (x + 5 * dx, y)))
            _cube(p, 8, 8.5, 6, 3)
            return
        hl = {"view_iso": None, "view_front": "front", "view_top": "top", "view_right": "right"}[name]
        _cube(p, 4, 6, 12, 5, QColor("white"), QColor("white"), LIGHT)
        if hl:
            _pen(p, ACCENT, 1.5)
            p.setBrush(QColor(ACCENT).lighter(175))
            poly = {"front": P((4, 11), (16, 11), (16, 23), (4, 23)),
                    "top": P((4, 11), (9, 6), (21, 6), (16, 11)),
                    "right": P((16, 11), (21, 6), (21, 18), (16, 23))}[hl]
            p.drawPolygon(poly)
    elif name in ("ok", "error", "warning", "suppressed"):
        color = {"ok": OK, "error": ERR, "warning": WARN, "suppressed": OFF}[name]
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawEllipse(QRectF(5, 5, 14, 14))
        _pen(p, QColor("white"), 2)
        if name == "ok":
            p.drawPolyline(P((8.5, 12), (11, 14.5), (15.5, 9.5)))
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
        return QApplication.style().standardIcon(getattr(QStyle.StandardPixmap, name[4:]))
    ic = QIcon()
    for size in (16, 20, 24, 32, 48):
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
