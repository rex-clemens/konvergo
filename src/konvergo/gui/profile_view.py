"""Vue 2D d'une pièce de révolution : brut, pièce (demi-coupes) et trajectoires."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

# Couleurs de FAO classiques : pièce grise, avance travail bleue, rapides rouges en pointillés.
NAVY = "#4A5566"     # pièce (coupe)
LIGHT = "#E6E8EB"    # brut
GREY = "#C42B1C"     # rapides
ORANGE = "#0078D4"   # avance travail
AXIS = "#8A8A8A"


class ProfileView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(420, 260)
        self.plan = None
        self.show_paths = True
        self.message = "Aucun calcul pour l'instant."

    def set_plan(self, plan) -> None:
        self.plan = plan
        self.message = ""
        self.update()

    def set_message(self, text: str) -> None:
        self.plan = None
        self.message = text
        self.update()

    def paintEvent(self, event):  # noqa: N802 (API Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("white"))
        if self.plan is None:
            p.setPen(QColor(AXIS))
            p.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap, self.message)
            return

        plan = self.plan
        st = plan.stock
        s = st.face_allowance
        z_min, z_max = s - st.length - 2, s + 6
        r_max = st.diameter / 2 + 4
        margin = 28
        w, h = self.width() - 2 * margin, self.height() - 2 * margin - 18
        k = min(w / (z_max - z_min), h / (2 * r_max))
        cx = margin + (w - k * (z_max - z_min)) / 2
        cy = margin + 18 + h / 2

        def pt(z: float, r: float) -> QPointF:
            return QPointF(cx + (z - z_min) * k, cy - r * k)

        # brut
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(LIGHT))
        p.drawRect(QRectF(pt(s - st.length, st.diameter / 2), pt(s, -st.diameter / 2)))

        # pièce (deux demi-profils)
        prof = plan.profile()
        upper = [pt(0, 0)] + [pt(z, d / 2) for z, d in prof] + [pt(prof[-1][0], 0)]
        lower = [pt(0, 0)] + [pt(z, -d / 2) for z, d in prof] + [pt(prof[-1][0], 0)]
        p.setBrush(QColor(NAVY))
        p.setPen(QPen(QColor(NAVY), 1))
        p.drawPolygon(QPolygonF(upper))
        p.setBrush(QColor("#6B7686"))
        p.drawPolygon(QPolygonF(lower))
        for hole in plan.part.holes:  # perçage axial, en coupe
            r, zt = hole.diameter / 2, hole.total_depth
            poly = [pt(0, r), pt(-hole.depth, r), pt(-zt, 0), pt(-hole.depth, -r), pt(0, -r)]
            p.setBrush(QColor("white"))
            p.drawPolygon(QPolygonF(poly))

        # axe
        pen = QPen(QColor(AXIS), 1, Qt.DashDotLine)
        p.setPen(pen)
        p.drawLine(pt(z_min, 0), pt(z_max, 0))

        # trajectoires (demi-plan supérieur, X diamètre → rayon)
        if self.show_paths:
            p.setClipRect(QRectF(margin / 2, margin / 2, self.width() - margin, self.height() - margin))
            hx, hz = plan.home
            for op in plan.operations:
                x, z = hx, hz
                feed_path, rapid_path = QPainterPath(), QPainterPath()
                for mv in op.moves:
                    if not hasattr(mv, "rapid"):
                        continue  # cycle (ex. G76) : pas de trajectoire explicite
                    target = rapid_path if mv.rapid else feed_path
                    target.moveTo(pt(z, x / 2))
                    target.lineTo(pt(mv.z, mv.x / 2))
                    x, z = mv.x, mv.z
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(GREY), 0.8, Qt.DashLine))
                p.drawPath(rapid_path)
                p.setPen(QPen(QColor(ORANGE), 1.4))
                p.drawPath(feed_path)
            p.setClipping(False)

        # légende
        p.setPen(QColor(NAVY))
        p.drawText(QPointF(margin, margin), f"Brut Ø{st.diameter:g} × {st.length:g}   ·   Z0 = face finie   ·   X en diamètre")
        y = margin
        lx = self.width() - margin - 230
        p.setPen(QPen(QColor(ORANGE), 2))
        p.drawLine(QPointF(lx, y - 4), QPointF(lx + 24, y - 4))
        p.setPen(QColor(NAVY))
        p.drawText(QPointF(lx + 30, y), "avance travail")
        p.setPen(QPen(QColor(GREY), 1, Qt.DashLine))
        p.drawLine(QPointF(lx + 120, y - 4), QPointF(lx + 144, y - 4))
        p.setPen(QColor(NAVY))
        p.drawText(QPointF(lx + 150, y), "rapide")
        p.end()
