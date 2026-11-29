"""Zone graphique 3D (OpenGL via pyqtgraph).

Modes : modèle (pièce ombrée), maillage, résultat de simulation (champ coloré,
déformée), mécanisme (animation). Souris : gauche = orbite, molette = zoom,
milieu (ou Ctrl+gauche) = panoramique ; en mode sélection, un clic choisit l'arête
la plus proche du curseur.
"""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QEvent, QPoint, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

MATERIAL_COLORS = {
    "Acier": (0.74, 0.77, 0.82), "Aluminium": (0.84, 0.86, 0.89), "Laiton": (0.85, 0.70, 0.36),
    "Cuivre": (0.80, 0.48, 0.32), "Plastique noir": (0.20, 0.21, 0.23), "Plastique blanc": (0.92, 0.92, 0.90),
    "Bleu Konvergo": (0.30, 0.45, 0.70), "Orange Konvergo": (0.95, 0.40, 0.15),
}


def _lathe_to_view(points: np.ndarray) -> np.ndarray:
    """Repère tour (x, y, z = axe broche) → affichage (axe broche horizontal)."""
    return np.column_stack([points[:, 2], points[:, 0], points[:, 1]])


def shade_faces(verts: np.ndarray, faces: np.ndarray, base=(0.74, 0.77, 0.82)) -> np.ndarray:
    """Couleur par face : ambiante + deux lumières directionnelles (éclairage « CAO »)."""
    a, b, c = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    n = np.cross(b - a, c - a)
    norm = np.linalg.norm(n, axis=1, keepdims=True)
    n = n / np.where(norm == 0, 1, norm)
    key = np.array([0.45, -0.55, 0.70])
    fill = np.array([-0.60, 0.35, 0.40])
    key, fill = key / np.linalg.norm(key), fill / np.linalg.norm(fill)
    light = 0.38 + 0.50 * np.clip(n @ key, 0, None) + 0.22 * np.clip(n @ fill, 0, None)
    rgb = np.clip(np.outer(light, base), 0, 1)
    return np.column_stack([rgb, np.ones(len(rgb))])


def colormap(values: np.ndarray, vmin: float, vmax: float) -> np.ndarray:
    """Échelle de couleurs classique des logiciels de calcul : bleu → cyan → vert → jaune → rouge."""
    t = np.clip((values - vmin) / max(vmax - vmin, 1e-30), 0, 1)
    stops = np.array([[0.0, 0.0, 0.85], [0.0, 0.75, 1.0], [0.0, 0.85, 0.2], [1.0, 0.9, 0.0], [0.9, 0.05, 0.05]])
    x = t * (len(stops) - 1)
    i = np.minimum(x.astype(int), len(stops) - 2)
    f = (x - i)[:, None]
    rgb = stops[i] * (1 - f) + stops[i + 1] * f
    return np.column_stack([rgb, np.ones(len(rgb))])


def composite(black: np.ndarray, white: np.ndarray, background: np.ndarray | None) -> np.ndarray:
    """Détourage par double rendu (fond noir / fond blanc) puis composition sur un nouveau fond.

    black, white : images RGB uint8 (h,w,3) de la même scène ; background : RGB (h,w,3) ou None
    (PNG transparent). Renvoie RGBA uint8.
    """
    b = black.astype(float)
    w = white.astype(float)
    alpha = np.clip(1 - (w - b).mean(axis=2) / 255.0, 0, 1)
    color = np.where(alpha[..., None] > 1e-3, b / np.maximum(alpha[..., None], 1e-3), 0)
    color = np.clip(color, 0, 255)
    if background is None:
        return np.dstack([color, alpha * 255]).astype(np.uint8)
    out = color * alpha[..., None] + background.astype(float) * (1 - alpha[..., None])
    return np.dstack([out, np.full(alpha.shape, 255.0)]).astype(np.uint8)


def gradient(h: int, w: int, top, bottom) -> np.ndarray:
    t = np.linspace(0, 1, h)[:, None, None]
    return (np.array(top)[None, None, :] * (1 - t) + np.array(bottom)[None, None, :] * t).repeat(w, axis=1)


def _cylinder(radius: float, z0: float, z1: float, n: int = 64):
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    ring = np.column_stack([radius * np.cos(ang), radius * np.sin(ang)])
    verts = np.vstack([np.column_stack([ring, np.full(n, z0)]), np.column_stack([ring, np.full(n, z1)])])
    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces += [(i, j, n + i), (j, n + j, n + i)]
    return verts, np.array(faces)


def _bar(length: float, width: float, thick: float):
    """Barre plate de longueur `length` le long de X, depuis l'origine."""
    x0, x1 = -width / 2, length + width / 2
    y0, y1, z0, z1 = -width / 2, width / 2, -thick / 2, thick / 2
    v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                  [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], dtype=float)
    f = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4],
                  [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]])
    return v, f


class Viewer3D(QWidget):
    edge_picked = Signal(tuple)  # milieu (x, y, z) de l'arête cliquée

    def __init__(self, parent=None):
        super().__init__(parent)
        self.gl = None
        self._items: list = []
        self.show_stock = True
        self.show_edges = True
        self.base_color = MATERIAL_COLORS["Acier"]
        self.mode = "model"
        self._mesh = None
        self._stock = None
        self._lathe = False
        self._center = (0.0, 0.0, 0.0)
        self._extent = 100.0
        self._pick_edges: list[tuple[np.ndarray, tuple]] = []  # (polyligne, milieu)
        self.pick_mode = False
        self.highlight: list[tuple] = []
        self._press: QPoint | None = None
        self._field = None
        self._mech = None
        self._frame = 0
        self._mech_items: dict = {}
        self._paths: list = []  # trajectoires d'usinage affichées sur la pièce : (points N×3, rapide ?)
        self.message = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        try:
            import pyqtgraph.opengl as gl

            self._glmod = gl
            self.gl = gl.GLViewWidget()
            self.gl.setBackgroundColor((232, 236, 241))
            self.gl.installEventFilter(self)
            lay.addWidget(self.gl, 1)
            self.legend = QLabel(self.gl)
            self.legend.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.legend.hide()
        except Exception as exc:  # pas d'OpenGL : on le dit au lieu de planter
            msg = QLabel(f"Vue 3D indisponible sur ce poste ({exc}).")
            msg.setAlignment(Qt.AlignCenter)
            lay.addWidget(msg, 1)

    # --- données : modèle ------------------------------------------------------
    def clear(self) -> None:
        self._mesh, self._stock, self._field, self._mech = None, None, None, None
        self.mode = "model"
        self._redraw()

    def set_turning(self, part, stock, reframe: bool = False) -> None:
        self.mode, self._lathe = "model", True
        self._stock = (stock.diameter / 2, stock.face_allowance - stock.length, stock.face_allowance) if stock.length else None
        self._mesh, self._pick_edges, self.message = None, [], ""
        if part is not None and part.sections:
            try:
                from konvergo.cad import tessellate, turned_solid

                self._mesh = tessellate(turned_solid(part), deflection=0.03)
            except Exception as exc:
                self.message = f"Géométrie impossible : {exc}"
        self._redraw()
        if reframe:
            self.view_iso()

    def set_toolpaths(self, paths: list) -> None:
        self._paths = paths
        self._redraw()

    def set_shape(self, shape, reframe: bool = False) -> None:
        self.mode, self._lathe = "model", False
        self._paths = []
        self._stock, self._mesh, self._pick_edges, self.message = None, None, [], ""
        if shape is not None:
            try:
                from konvergo.cad import tessellate
                from konvergo.model.features import edge_midpoint, unique_edges

                self._mesh = tessellate(shape, deflection=0.05)
                polylines = self._mesh[2]
                for edge, _faces in unique_edges(shape):
                    mid = np.array(edge_midpoint(edge))
                    if polylines:
                        best = min(polylines, key=lambda pl: float(np.min(np.linalg.norm(pl - mid, axis=1))))
                        self._pick_edges.append((best, tuple(mid)))
            except Exception as exc:
                self.message = f"Affichage impossible : {exc}"
        self._redraw()
        if reframe:
            self.view_iso()

    # --- données : maillage, résultats, mécanisme --------------------------------
    def set_mesh_skin(self, nodes: np.ndarray, tris: np.ndarray, lathe: bool = False) -> None:
        self.mode, self._lathe = "mesh", lathe
        self._field = (nodes, tris, None, "", "", None)
        self._redraw()

    def set_field(self, nodes, tris, values, label: str, unit: str, displacement=None, scale: float = 0.0,
                  lathe: bool = False, overlay: list | None = None) -> None:
        """overlay : [(polyligne N×3, couleur RGBA, épaisseur), …] dessinées par-dessus (lignes de courant…)."""
        self.mode, self._lathe = "result", lathe
        self._overlay = overlay or []
        pts = nodes + (displacement * scale if displacement is not None and scale else 0)
        self._field = (pts, tris, values, label, unit, nodes)
        self._redraw()

    def set_points(self, points, values, label: str, unit: str) -> None:
        self.mode, self._lathe = "points", False
        self._field = (points, None, values, label, unit, None)
        self._redraw()

    def set_mechanism(self, motion, frame: int = 0) -> None:
        self.mode, self._lathe = "mechanism", False
        self._mech = motion
        self._frame = frame
        self._redraw()

    def show_frame(self, frame: int) -> None:
        if self.mode != "mechanism" or self._mech is None or self.gl is None:
            return
        self._frame = frame % len(self._mech.theta)
        self._place_mechanism()

    def _map(self, pts: np.ndarray) -> np.ndarray:
        return _lathe_to_view(pts) if self._lathe else pts

    # --- dessin --------------------------------------------------------------------
    def _redraw(self) -> None:
        if self.gl is None:
            return
        gl = self._glmod
        for it in self._items:
            self.gl.removeItem(it)
        self._items = []
        self.legend.hide()
        bounds = []
        if self.mode == "model":
            bounds += self._draw_model(gl)
        elif self.mode in ("mesh", "result") and self._field is not None:
            bounds += self._draw_field(gl)
        elif self.mode == "mechanism" and self._mech is not None:
            bounds += self._draw_mechanism(gl)
        elif self.mode == "points" and self._field is not None:
            pts, _t, values, label, unit, _o = self._field
            vmin, vmax = float(np.min(values)), float(np.max(values))
            self._add(gl.GLScatterPlotItem(pos=pts, color=colormap(values, vmin, vmax), size=4, pxMode=True))
            self._show_legend(label, unit, vmin, vmax)
            bounds.append(pts)
        if bounds:
            allp = np.vstack(bounds)
            lo, hi = allp.min(0), allp.max(0)
            self._center = tuple(float(c) for c in (lo + hi) / 2)
            self._extent = float(max(np.linalg.norm(hi - lo), 10.0))
        if not self._items:
            grid = gl.GLGridItem()
            grid.setSize(200, 200)
            grid.setSpacing(10, 10)
            grid.setColor((150, 155, 165, 120))
            self._add(grid)

    def _draw_model(self, gl) -> list:
        bounds = []
        if self._mesh is not None:
            verts, faces, edges = self._mesh
            if len(faces):
                v = self._map(verts)
                bounds.append(v)
                self._add(gl.GLMeshItem(vertexes=v, faces=faces, faceColors=shade_faces(v, faces, self.base_color),
                                        smooth=False, glOptions="opaque"))
            if self.show_edges and edges:
                segs = [np.repeat(self._map(e), 2, axis=0)[1:-1] for e in edges]
                self._add(gl.GLLinePlotItem(pos=np.vstack(segs), color=(0.10, 0.12, 0.15, 1),
                                            width=1.2, mode="lines", antialias=True, glOptions="opaque"))
            for mid in self.highlight:
                if not self._pick_edges:
                    break
                pl = min(self._pick_edges, key=lambda pe: np.linalg.norm(np.array(pe[1]) - np.array(mid)))[0]
                self._add(gl.GLLinePlotItem(pos=np.repeat(self._map(pl), 2, axis=0)[1:-1], color=(0.95, 0.40, 0.10, 1),
                                            width=4, mode="lines", antialias=True, glOptions="opaque"))
        if self._paths:
            for rapid in (False, True):
                segs = [np.repeat(pts, 2, axis=0)[1:-1] for pts, rp in self._paths if rp == rapid and len(pts) > 1]
                if segs:
                    color = (0.80, 0.15, 0.10, 0.55) if rapid else (0.0, 0.47, 0.83, 1.0)
                    self._add(gl.GLLinePlotItem(pos=np.vstack(segs), color=color, width=1.0 if rapid else 1.4,
                                                mode="lines", antialias=True))
        if self._stock is not None:
            r, z0, z1 = self._stock
            if self.show_stock:
                v, f = _cylinder(r, z0, z1)
                stock = gl.GLMeshItem(vertexes=_lathe_to_view(v), faces=f, color=(0.55, 0.58, 0.62, 0.16),
                                      smooth=False, glOptions="translucent", drawEdges=False)
                stock.setDepthValue(10)  # dessiné après la pièce, sinon il la masque
                self._add(stock)
            axis = np.array([[z1 + 10, 0, 0], [z0 - 10, 0, 0]], dtype=float)
            self._add(gl.GLLinePlotItem(pos=axis, color=(0.45, 0.48, 0.55, 1), width=1, mode="lines"))
            bounds.append(np.array([[z0, -r, -r], [z1, r, r]]))
        return bounds

    def _draw_field(self, gl) -> list:
        pts, tris, values, label, unit, _orig = self._field
        v = self._map(pts)
        if values is None:  # maillage seul
            self._add(gl.GLMeshItem(vertexes=v, faces=tris, faceColors=shade_faces(v, tris, self.base_color),
                                    smooth=False, glOptions="opaque", drawEdges=True, edgeColor=(0.1, 0.12, 0.16, 1)))
            return [v]
        vmin, vmax = float(np.min(values)), float(np.max(values))
        self._add(gl.GLMeshItem(vertexes=v, faces=tris, vertexColors=colormap(values, vmin, vmax),
                                smooth=True, glOptions="opaque"))
        for line, color, width in getattr(self, "_overlay", []):
            if len(line) > 1:
                seg = np.repeat(self._map(np.asarray(line, dtype=float)), 2, axis=0)[1:-1]
                self._add(gl.GLLinePlotItem(pos=seg, color=color, width=width, mode="lines", antialias=True))
        self._show_legend(label, unit, vmin, vmax)
        return [v]

    def _show_legend(self, label: str, unit: str, vmin: float, vmax: float) -> None:
        w, h = 170, 230
        pm = QPixmap(w, h)
        pm.fill(QColor(255, 255, 255, 215))
        p = QPainter(pm)
        g = QLinearGradient(0, 30, 0, h - 20)
        for pos, rgb in ((0, (0.9, 0.05, 0.05)), (0.25, (1.0, 0.9, 0.0)), (0.5, (0.0, 0.85, 0.2)),
                         (0.75, (0.0, 0.75, 1.0)), (1, (0.0, 0.0, 0.85))):
            g.setColorAt(pos, QColor.fromRgbF(*rgb))
        p.fillRect(10, 30, 22, h - 50, g)
        p.setPen(QColor("#1F1F1F"))
        f = QFont()
        f.setPointSizeF(8.5)
        p.setFont(f)
        p.drawText(8, 18, f"{label} ({unit})")
        for k in range(5):
            val = vmax - k * (vmax - vmin) / 4
            y = 30 + k * (h - 50) / 4
            p.drawText(40, int(y) + 4, f"{val:.4g}")
        p.end()
        self.legend.setPixmap(pm)
        self.legend.resize(w, h)
        self.legend.move(10, 10)
        self.legend.show()

    def _draw_mechanism(self, gl) -> list:
        m = self._mech
        J = m.joints
        allpts = np.vstack([np.column_stack([J[k], np.zeros(len(J[k]))]) for k in J])
        size = float(np.ptp(allpts[:, :2], axis=0).max()) or 100.0
        self._mech_items = {}
        width, thick = size * 0.06, size * 0.03
        links = [("O", "A", (0.95, 0.40, 0.15))]
        if m.kind == "bielle-manivelle":
            links.append(("A", "B", (0.30, 0.45, 0.70)))
            v, f = _bar(0, width * 2.2, width * 1.6)
            piston = gl.GLMeshItem(vertexes=v, faces=f, faceColors=shade_faces(v, f, (0.62, 0.66, 0.72)),
                                   smooth=False, glOptions="opaque")
            self._add(piston)
            self._mech_items["piston"] = piston
            y = float(J["B"][0, 1])
            rail = np.array([[allpts[:, 0].min() - width, y, -thick], [allpts[:, 0].max() + width * 2, y, -thick]])
            self._add(gl.GLLinePlotItem(pos=rail, color=(0.3, 0.3, 0.3, 1), width=2, mode="lines"))
        else:
            links += [("A", "B", (0.30, 0.45, 0.70)), ("B", "D", (0.20, 0.60, 0.35))]
            ground = np.array([[0, 0, -thick], [J["D"][0, 0], J["D"][0, 1], -thick]])
            self._add(gl.GLLinePlotItem(pos=ground, color=(0.3, 0.3, 0.3, 1), width=3, mode="lines"))
        for a, b, col in links:
            length = float(np.linalg.norm(J[b][0] - J[a][0]))
            v, f = _bar(length, width, thick)
            item = gl.GLMeshItem(vertexes=v, faces=f, faceColors=shade_faces(v, f, col), smooth=False, glOptions="opaque")
            self._add(item)
            self._mech_items[(a, b)] = item
        self._place_mechanism()
        return [allpts, allpts + [0, 0, size * 0.1]]

    def _place_mechanism(self) -> None:
        import pyqtgraph as pg

        m, i = self._mech, self._frame
        J = m.joints
        for key, item in self._mech_items.items():
            t = pg.Transform3D()
            if key == "piston":
                x, y = J["B"][i]
                t.translate(float(x), float(y), 0)
            else:
                (ax, ay), (bx, by) = J[key[0]][i], J[key[1]][i]
                t.translate(float(ax), float(ay), 0)
                t.rotate(float(np.degrees(np.arctan2(by - ay, bx - ax))), 0, 0, 1)
            item.setTransform(t)

    def _add(self, item) -> None:
        self.gl.addItem(item)
        self._items.append(item)

    def toggle_stock(self, on: bool) -> None:
        self.show_stock = on
        self._redraw()

    def toggle_edges(self, on: bool) -> None:
        self.show_edges = on
        self._redraw()

    def set_base_color(self, rgb) -> None:
        self.base_color = tuple(rgb)
        self._redraw()

    def set_highlight(self, mids: list[tuple]) -> None:
        self.highlight = list(mids)
        self._redraw()

    # --- sélection d'arêtes ------------------------------------------------------------
    def _mvp(self) -> np.ndarray:
        vp = self.gl.getViewport()
        P = np.array(self.gl.projectionMatrix(vp, vp).data()).reshape(4, 4).T
        V = np.array(self.gl.viewMatrix().data()).reshape(4, 4).T
        return P @ V

    def project(self, pts: np.ndarray) -> np.ndarray:
        """Points 3D (affichage) → pixels du widget."""
        h = np.column_stack([pts, np.ones(len(pts))]) @ self._mvp().T
        ndc = h[:, :3] / h[:, 3:4]
        return np.column_stack([(ndc[:, 0] + 1) / 2 * self.gl.width(), (1 - ndc[:, 1]) / 2 * self.gl.height()])

    def pick_edge(self, x: float, y: float, radius: float = 10.0):
        """Milieu de l'arête la plus proche du point écran (x, y), ou None."""
        best, best_d = None, radius
        for pl, mid in self._pick_edges:
            px = self.project(self._map(pl))
            a, b = px[:-1], px[1:]
            ab = b - a
            t = np.clip(np.einsum("ij,ij->i", np.array([x, y]) - a, ab) / np.maximum((ab ** 2).sum(1), 1e-9), 0, 1)
            d = float(np.linalg.norm(a + ab * t[:, None] - [x, y], axis=1).min())
            if d < best_d:
                best, best_d = mid, d
        return best

    def eventFilter(self, obj, ev):  # noqa: N802 (API Qt)
        if obj is self.gl and self.pick_mode:
            if ev.type() == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton:
                self._press = ev.position().toPoint()
            elif ev.type() == QEvent.MouseButtonRelease and ev.button() == Qt.LeftButton and self._press is not None:
                pos = ev.position().toPoint()
                if (pos - self._press).manhattanLength() < 5:  # un clic, pas une rotation
                    mid = self.pick_edge(pos.x(), pos.y())
                    if mid is not None:
                        self.edge_picked.emit(tuple(round(float(c), 4) for c in mid))
                self._press = None
        return super().eventFilter(obj, ev)

    # --- vues et images -------------------------------------------------------------
    def _cam(self, elevation: float, azimuth: float) -> None:
        if self.gl is None:
            return
        from pyqtgraph import Vector

        self.gl.setCameraPosition(pos=Vector(*self._center), distance=self._extent * 1.25,
                                  elevation=elevation, azimuth=azimuth)
        if self.legend.isVisible() and self.gl.width() > 0:  # décale la vue pour que la légende ne cache rien
            self.gl.pan((self.legend.width() + 20) / 2, 0, 0, relative="view")  # pan « view » : en pixels

    def view_iso(self) -> None:
        self._cam(28, -55)

    def view_front(self) -> None:
        self._cam(0, -90)

    def view_top(self) -> None:
        self._cam(90, -90)

    def view_right(self) -> None:
        self._cam(0, 0)

    def fit(self) -> None:
        if self.gl is None:
            return
        opts = self.gl.opts
        self._cam(opts["elevation"], opts["azimuth"])

    def render_rgb(self, width: int, height: int, background=(255, 255, 255)) -> np.ndarray:
        """Image RGB (h, w, 3) rendue hors écran à la résolution demandée."""
        if self.gl is None or not self.gl.isValid():
            # sans contexte OpenGL (vue jamais affichée), le rendu hors écran planterait le programme
            raise RuntimeError("La vue 3D n'est pas affichée : impossible de faire le rendu.")
        self.gl.setBackgroundColor(background)
        try:
            arr = self.gl.renderToArray((width, height))  # BGRA
        finally:
            self.gl.setBackgroundColor((232, 236, 241))
        return np.ascontiguousarray(arr[:, :, [2, 1, 0]])

    def photo(self, width: int, height: int, background: str = "dégradé clair") -> np.ndarray:
        """Photo studio RGBA : détourage par double rendu puis fond choisi."""
        black = self.render_rgb(width, height, (0, 0, 0))
        white = self.render_rgb(width, height, (255, 255, 255))
        return composite(black, white, studio_background(background, height, width))


STUDIO_BACKGROUNDS = ("dégradé clair", "blanc", "dégradé sombre", "studio bleu", "transparent")


def studio_background(name: str, h: int, w: int):
    if name == "transparent":
        return None
    colors = {"blanc": ((255, 255, 255), (255, 255, 255)), "dégradé clair": ((250, 251, 253), (196, 204, 214)),
              "dégradé sombre": ((58, 64, 76), (14, 16, 22)), "studio bleu": ((32, 58, 98), (8, 16, 32))}
    top, bottom = colors.get(name, colors["dégradé clair"])
    return gradient(h, w, top, bottom)


def save_rgba(rgba: np.ndarray, path) -> None:
    h, w = rgba.shape[:2]
    data = np.ascontiguousarray(rgba)
    img = QImage(data.data, w, h, 4 * w, QImage.Format_RGBA8888)
    if not img.copy().save(str(path)):
        raise OSError(f"Impossible d'écrire {path}")
