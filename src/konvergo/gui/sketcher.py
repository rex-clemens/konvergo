"""Esquisseur graphique 2D.

Dessine à la souris les contours d'une esquisse (rectangles, cercles, polygones) avec une
grille aimantée ; les cotes se règlent dans le tableau (expressions des paramètres acceptées).
Le résultat est le texte d'esquisse habituel (« rect cx=0 cy=0 w=80 h=50 », etc.), si bien que
l'esquisse reste lisible, modifiable à la main et versionnable.

Limites : pas de contraintes géométriques automatiques (parallélisme, tangence…) : les
cotes et les paramètres jouent ce rôle.
"""

from __future__ import annotations

import math
import re

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QHBoxLayout, QHeaderView,
    QLabel, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from konvergo.model.document import evaluate

TOOLS = ("Sélection", "Rectangle", "Cercle", "Polygone")


def parse_sketch(text: str) -> list[dict]:
    """Texte d'esquisse → entités {kind, add, args}."""
    out = []
    for raw in text.splitlines():
        line = raw.split("#")[0].strip()
        if not line:
            continue
        add = True
        if line[0] in "+-":
            add = line[0] == "+"
            line = line[1:].strip()
        kind, _, args = line.partition(" ")
        kind = {"rectangle": "rect", "cercle": "circle", "polygone": "poly"}.get(kind.lower(), kind.lower())
        out.append({"kind": kind, "add": add, "args": args.strip()})
    return out


def sketch_text(entities: list[dict]) -> str:
    return "\n".join(f"{'' if e['add'] else '- '}{e['kind']} {e['args']}".strip() for e in entities)


def geometry(entity: dict, env: dict):
    """Géométrie évaluée : ("rect", cx, cy, w, h) | ("circle", cx, cy, r) | ("poly", [(x, y)…]) ou None."""
    try:
        if entity["kind"] == "poly":
            pts = []
            for tok in entity["args"].split():
                a, _, b = tok.partition(",")
                pts.append((evaluate(a, env), evaluate(b, env)))
            return ("poly", pts) if len(pts) >= 2 else None
        kv = {}
        for tok in entity["args"].split():
            k, _, v = tok.partition("=")
            kv[k] = evaluate(v, env)
        if entity["kind"] == "rect":
            return ("rect", kv.get("cx", 0.0), kv.get("cy", 0.0), kv["w"], kv["h"])
        if entity["kind"] == "circle":
            r = kv.get("r", kv.get("d", 0) / 2)
            return ("circle", kv.get("cx", 0.0), kv.get("cy", 0.0), r)
    except Exception:
        return None
    return None


def _num(v: float) -> str:
    return f"{round(v, 4):g}"


class SketchCanvas(QWidget):
    changed = Signal()
    selected = Signal(int)

    def __init__(self, entities: list[dict], env: dict, plane: str, parent=None):
        super().__init__(parent)
        self.entities, self.env, self.plane = entities, env, plane
        self.tool = "Sélection"
        self.grid = 5.0
        self.snap = True
        self.subtract = False
        self.scale = 4.0  # pixels par mm
        self.offset = QPointF(0, 0)
        self.sel = -1
        self._drag = None
        self._poly: list[tuple[float, float]] = []
        self._pan = None
        self._cursor = (0.0, 0.0)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(560, 420)

    # --- repère ----------------------------------------------------------------
    def to_screen(self, x: float, y: float) -> QPointF:
        c = QPointF(self.width() / 2, self.height() / 2) + self.offset
        return QPointF(c.x() + x * self.scale, c.y() - y * self.scale)

    def to_world(self, p: QPointF) -> tuple[float, float]:
        c = QPointF(self.width() / 2, self.height() / 2) + self.offset
        return (p.x() - c.x()) / self.scale, (c.y() - p.y()) / self.scale

    def snapped(self, p: QPointF) -> tuple[float, float]:
        x, y = self.to_world(p)
        # aimantation sur les points existants (sommets, centres) à 8 pixels
        for pt in self._key_points():
            if math.hypot(pt[0] - x, pt[1] - y) * self.scale < 8:
                return pt
        if self.snap and self.grid > 0:
            x, y = round(x / self.grid) * self.grid, round(y / self.grid) * self.grid
        return round(x, 4), round(y, 4)

    def _key_points(self):
        pts = []
        for e in self.entities:
            g = geometry(e, self.env)
            if g is None:
                continue
            if g[0] == "rect":
                _, cx, cy, w, h = g
                pts += [(cx, cy), (cx - w / 2, cy - h / 2), (cx + w / 2, cy - h / 2), (cx + w / 2, cy + h / 2), (cx - w / 2, cy + h / 2)]
            elif g[0] == "circle":
                pts.append((g[1], g[2]))
            else:
                pts += g[1]
        return pts

    # --- dessin ---------------------------------------------------------------
    def paintEvent(self, _ev):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("white"))
        # grille
        if self.grid > 0 and self.grid * self.scale >= 6:
            p.setPen(QPen(QColor(232, 235, 240), 1))
            x0, y1 = self.to_world(QPointF(0, 0))
            x1, y0 = self.to_world(QPointF(self.width(), self.height()))
            gx = math.floor(x0 / self.grid) * self.grid
            while gx <= x1:
                a = self.to_screen(gx, 0)
                p.drawLine(QPointF(a.x(), 0), QPointF(a.x(), self.height()))
                gx += self.grid
            gy = math.floor(y0 / self.grid) * self.grid
            while gy <= y1:
                a = self.to_screen(0, gy)
                p.drawLine(QPointF(0, a.y()), QPointF(self.width(), a.y()))
                gy += self.grid
        # axes du plan
        u, v = {"XY": ("X", "Y"), "XZ": ("X", "Z"), "YZ": ("Y", "Z")}.get(self.plane, ("u", "v"))
        o = self.to_screen(0, 0)
        p.setPen(QPen(QColor("#C42B1C"), 1.5))
        p.drawLine(o, o + QPointF(40, 0))
        p.drawText(o + QPointF(44, 4), u)
        p.setPen(QPen(QColor("#107C10"), 1.5))
        p.drawLine(o, o + QPointF(0, -40))
        p.drawText(o + QPointF(-4, -46), v)
        # entités
        for i, e in enumerate(self.entities):
            g = geometry(e, self.env)
            if g is None:
                continue
            color = QColor("#0078D4") if e["add"] else QColor("#C42B1C")
            pen = QPen(color, 2.6 if i == self.sel else 1.6)
            if not e["add"]:
                pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            fill = QColor(color)
            fill.setAlpha(40 if e["add"] else 25)
            p.setBrush(QBrush(fill))
            self._draw_geom(p, g)
        # aperçu en cours
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#E8762B"), 1.5, Qt.DashLine))
        if self._drag and self._drag[0] in ("Rectangle", "Cercle"):
            (ax, ay), (bx, by) = self._drag[1], self._cursor
            if self._drag[0] == "Rectangle":
                self._draw_geom(p, ("rect", (ax + bx) / 2, (ay + by) / 2, abs(bx - ax), abs(by - ay)))
            else:
                self._draw_geom(p, ("circle", ax, ay, math.hypot(bx - ax, by - ay)))
        if self._poly:
            pts = self._poly + [self._cursor]
            p.drawPolyline(QPolygonF([self.to_screen(*q) for q in pts]))
        p.setPen(QColor("#5A6475"))
        p.drawText(8, self.height() - 8, f"{self.tool}   ·   x = {self._cursor[0]:g}  y = {self._cursor[1]:g} mm   ·   "
                                         "molette : zoom, clic droit : déplacer la vue")
        p.end()

    def _draw_geom(self, p: QPainter, g) -> None:
        if g[0] == "rect":
            _, cx, cy, w, h = g
            a, b = self.to_screen(cx - w / 2, cy + h / 2), self.to_screen(cx + w / 2, cy - h / 2)
            p.drawRect(QRectF(a, b))
        elif g[0] == "circle":
            _, cx, cy, r = g
            c = self.to_screen(cx, cy)
            p.drawEllipse(c, r * self.scale, r * self.scale)
        else:
            path = QPainterPath()
            pts = [self.to_screen(*q) for q in g[1]]
            path.addPolygon(QPolygonF(pts))
            path.closeSubpath()
            p.drawPath(path)

    # --- souris / clavier ---------------------------------------------------------
    def _hit(self, x: float, y: float) -> int:
        tol = 6 / self.scale
        for i in reversed(range(len(self.entities))):
            g = geometry(self.entities[i], self.env)
            if g is None:
                continue
            if g[0] == "rect":
                _, cx, cy, w, h = g
                if abs(x - cx) <= w / 2 + tol and abs(y - cy) <= h / 2 + tol:
                    return i
            elif g[0] == "circle":
                if math.hypot(x - g[1], y - g[2]) <= g[3] + tol:
                    return i
            else:
                from shapely.geometry import Point, Polygon

                if len(g[1]) >= 3 and Polygon(g[1]).buffer(tol).contains(Point(x, y)):
                    return i
        return -1

    def mousePressEvent(self, ev):  # noqa: N802
        if ev.button() == Qt.RightButton or ev.button() == Qt.MiddleButton:
            self._pan = (ev.position(), QPointF(self.offset))
            return
        pt = self.snapped(ev.position())
        if self.tool == "Sélection":
            self.sel = self._hit(*self.to_world(ev.position()))
            self.selected.emit(self.sel)
            if self.sel >= 0:
                self._drag = ("move", pt, pt)
        elif self.tool in ("Rectangle", "Cercle"):
            self._drag = (self.tool, pt)
        elif self.tool == "Polygone":
            if self._poly and math.dist(pt, self._poly[0]) < 1e-9 and len(self._poly) >= 3:
                self._finish_poly()
            else:
                self._poly.append(pt)
        self.update()

    def mouseMoveEvent(self, ev):  # noqa: N802
        if self._pan is not None:
            start, off = self._pan
            self.offset = off + (ev.position() - start)
            self.update()
            return
        self._cursor = self.snapped(ev.position())
        if self._drag and self._drag[0] == "move" and self.sel >= 0:
            last = self._drag[2]
            dx, dy = self._cursor[0] - last[0], self._cursor[1] - last[1]
            if dx or dy:
                self._translate(self.sel, dx, dy)
                self._drag = ("move", self._drag[1], self._cursor)
                self.changed.emit()
        self.update()

    def mouseReleaseEvent(self, ev):  # noqa: N802
        if self._pan is not None:
            self._pan = None
            return
        if self._drag and self._drag[0] in ("Rectangle", "Cercle"):
            (ax, ay), (bx, by) = self._drag[1], self.snapped(ev.position())
            if self._drag[0] == "Rectangle" and abs(bx - ax) > 1e-6 and abs(by - ay) > 1e-6:
                self._add("rect", f"cx={_num((ax + bx) / 2)} cy={_num((ay + by) / 2)} w={_num(abs(bx - ax))} h={_num(abs(by - ay))}")
            elif self._drag[0] == "Cercle" and math.hypot(bx - ax, by - ay) > 1e-6:
                self._add("circle", f"cx={_num(ax)} cy={_num(ay)} d={_num(2 * math.hypot(bx - ax, by - ay))}")
        self._drag = None
        self.update()

    def mouseDoubleClickEvent(self, ev):  # noqa: N802
        if self.tool == "Polygone" and len(self._poly) >= 3:
            self._finish_poly()

    def keyPressEvent(self, ev):  # noqa: N802
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter) and len(self._poly) >= 3:
            self._finish_poly()
        elif ev.key() == Qt.Key_Escape:
            self._poly, self._drag = [], None
            self.update()
        elif ev.key() == Qt.Key_Delete and self.sel >= 0:
            self.entities.pop(self.sel)
            self.sel = -1
            self.changed.emit()
            self.update()

    def wheelEvent(self, ev):  # noqa: N802
        factor = 1.2 if ev.angleDelta().y() > 0 else 1 / 1.2
        before = self.to_world(ev.position())
        self.scale = min(max(self.scale * factor, 0.2), 200)
        after = self.to_screen(*before)
        self.offset += ev.position() - after
        self.update()

    def _finish_poly(self) -> None:
        pts = self._poly[:-1] if len(self._poly) > 3 and self._poly[-1] == self._poly[-2] else self._poly
        self._add("poly", " ".join(f"{_num(x)},{_num(y)}" for x, y in pts))
        self._poly = []

    def _add(self, kind: str, args: str) -> None:
        self.entities.append({"kind": kind, "add": not self.subtract, "args": args})
        self.sel = len(self.entities) - 1
        self.changed.emit()
        self.selected.emit(self.sel)

    def _translate(self, i: int, dx: float, dy: float) -> None:
        e = self.entities[i]
        if e["kind"] == "poly":
            g = geometry(e, self.env)
            if g:
                e["args"] = " ".join(f"{_num(x + dx)},{_num(y + dy)}" for x, y in g[1])
            return
        def shift(m: re.Match) -> str:
            key, val = m.group(1), m.group(2)
            try:
                num = evaluate(val, self.env) + (dx if key == "cx" else dy)
            except Exception:
                return m.group(0)
            return f"{key}={_num(num)}"
        e["args"] = re.sub(r"\b(cx|cy)=(\S+)", shift, e["args"])
        if "cx=" not in e["args"]:
            e["args"] += f" cx={_num(dx)}"
        if "cy=" not in e["args"]:
            e["args"] += f" cy={_num(dy)}"

    def fit(self) -> None:
        pts = self._key_points()
        for e in self.entities:
            g = geometry(e, self.env)
            if g and g[0] == "circle":
                pts += [(g[1] - g[3], g[2] - g[3]), (g[1] + g[3], g[2] + g[3])]
        if not pts:
            return
        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
        w, h = max(xs) - min(xs) or 10, max(ys) - min(ys) or 10
        self.scale = 0.8 * min(self.width() / w, self.height() / h)
        cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        self.offset = QPointF(-cx * self.scale, cy * self.scale)
        self.update()


class SketchDialog(QDialog):
    def __init__(self, text: str, env: dict, plane: str = "XY", parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Esquisseur — plan {plane}")
        self.resize(1100, 680)
        self.entities = parse_sketch(text)
        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.tool_box = QComboBox()
        self.tool_box.addItems(list(TOOLS))
        bar.addWidget(QLabel("Outil :"))
        bar.addWidget(self.tool_box)
        self.subtract = QCheckBox("Contour retiré (trou)")
        bar.addWidget(self.subtract)
        bar.addWidget(QLabel("Grille :"))
        self.grid = QDoubleSpinBox()
        self.grid.setRange(0, 100)
        self.grid.setValue(5)
        self.grid.setSuffix(" mm")
        bar.addWidget(self.grid)
        self.snap = QCheckBox("Aimanter")
        self.snap.setChecked(True)
        bar.addWidget(self.snap)
        fit = QPushButton("Ajuster la vue")
        bar.addWidget(fit)
        bar.addStretch(1)
        lay.addLayout(bar)
        split = QSplitter()
        self.canvas = SketchCanvas(self.entities, env, plane)
        split.addWidget(self.canvas)
        right = QWidget()
        rl = QVBoxLayout(right)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Type", "Retiré", "Cotes (expressions acceptées)"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        rl.addWidget(self.table)
        rl.addWidget(QLabel("Rectangle : clic-glisser · Cercle : centre puis rayon · Polygone : clics, puis double-clic "
                            "ou Entrée · Suppr : effacer · Échap : annuler"))
        rem = QPushButton("Supprimer le contour sélectionné")
        rl.addWidget(rem)
        split.addWidget(right)
        split.setSizes([700, 400])
        lay.addWidget(split, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Valider l'esquisse")
        buttons.button(QDialogButtonBox.Cancel).setText("Annuler")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

        self.tool_box.currentTextChanged.connect(self._tool)
        self.subtract.toggled.connect(lambda b: setattr(self.canvas, "subtract", b))
        self.grid.valueChanged.connect(lambda v: (setattr(self.canvas, "grid", v), self.canvas.update()))
        self.snap.toggled.connect(lambda b: setattr(self.canvas, "snap", b))
        fit.clicked.connect(self.canvas.fit)
        rem.clicked.connect(self._remove)
        self.canvas.changed.connect(self._fill)
        self.canvas.selected.connect(lambda i: self.table.selectRow(i) if i >= 0 else self.table.clearSelection())
        self.table.itemChanged.connect(self._edited)
        self._fill()
        if self.entities:
            self.canvas.resize(700, 560)
            self.canvas.fit()

    def _tool(self, name: str) -> None:
        self.canvas.tool = name
        self.canvas._poly = []
        self.canvas.update()

    def _fill(self) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.entities))
        labels = {"rect": "Rectangle", "circle": "Cercle", "poly": "Polygone"}
        for r, e in enumerate(self.entities):
            t = QTableWidgetItem(labels.get(e["kind"], e["kind"]))
            t.setFlags(t.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(r, 0, t)
            c = QTableWidgetItem()
            c.setFlags((c.flags() | Qt.ItemIsUserCheckable) & ~Qt.ItemIsEditable)
            c.setCheckState(Qt.Unchecked if e["add"] else Qt.Checked)
            self.table.setItem(r, 1, c)
            self.table.setItem(r, 2, QTableWidgetItem(e["args"]))
        self.table.blockSignals(False)

    def _edited(self, item) -> None:
        r = item.row()
        if r >= len(self.entities):
            return
        if item.column() == 1:
            self.entities[r]["add"] = item.checkState() != Qt.Checked
        elif item.column() == 2:
            self.entities[r]["args"] = item.text().strip()
        self.canvas.update()

    def _remove(self) -> None:
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            self.entities.pop(r)
        self.canvas.sel = -1
        self._fill()
        self.canvas.update()

    def text(self) -> str:
        return sketch_text(self.entities)
