"""Zone graphique 3D (OpenGL via pyqtgraph).

Souris : bouton gauche = orbite, molette = zoom, bouton milieu (ou Ctrl+gauche) = panoramique.
Les pièces de tournage sont affichées axe de broche horizontal, comme sur le tour ;
les pièces du modeleur sont affichées Z vers le haut.
"""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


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


def _cylinder(radius: float, z0: float, z1: float, n: int = 64):
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    ring = np.column_stack([radius * np.cos(ang), radius * np.sin(ang)])
    verts = np.vstack([np.column_stack([ring, np.full(n, z0)]), np.column_stack([ring, np.full(n, z1)])])
    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces += [(i, j, n + i), (j, n + j, n + i)]
    return verts, np.array(faces)


class Viewer3D(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.gl = None
        self._items: list = []
        self.show_stock = True
        self.show_edges = True
        self._mesh = None
        self._stock = None  # (rayon, z0, z1) en repère tour
        self._lathe = False
        self._center = (0.0, 0.0, 0.0)
        self._extent = 100.0
        self.message = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        try:
            import pyqtgraph.opengl as gl

            self._glmod = gl
            self.gl = gl.GLViewWidget()
            self.gl.setBackgroundColor((232, 236, 241))
            lay.addWidget(self.gl, 1)
        except Exception as exc:  # pas d'OpenGL : on le dit au lieu de planter
            msg = QLabel(f"Vue 3D indisponible sur ce poste ({exc}).")
            msg.setAlignment(Qt.AlignCenter)
            lay.addWidget(msg, 1)

    # --- données ------------------------------------------------------------
    def clear(self) -> None:
        self._mesh, self._stock = None, None
        self._redraw()

    def set_turning(self, part, stock, reframe: bool = False) -> None:
        self._lathe = True
        self._stock = (stock.diameter / 2, stock.face_allowance - stock.length, stock.face_allowance) if stock.length else None
        self._mesh = None
        self.message = ""
        if part is not None and part.sections:
            try:
                from konvergo.cad import tessellate, turned_solid

                self._mesh = tessellate(turned_solid(part), deflection=0.03)
            except Exception as exc:
                self.message = f"Géométrie impossible : {exc}"
        self._redraw()
        if reframe:
            self.view_iso()

    def set_shape(self, shape, reframe: bool = False) -> None:
        self._lathe = False
        self._stock = None
        self._mesh = None
        self.message = ""
        if shape is not None:
            try:
                from konvergo.cad import tessellate

                self._mesh = tessellate(shape, deflection=0.05)
            except Exception as exc:
                self.message = f"Affichage impossible : {exc}"
        self._redraw()
        if reframe:
            self.view_iso()

    def _map(self, pts: np.ndarray) -> np.ndarray:
        return _lathe_to_view(pts) if self._lathe else pts

    def _redraw(self) -> None:
        if self.gl is None:
            return
        gl = self._glmod
        for it in self._items:
            self.gl.removeItem(it)
        self._items = []
        bounds = []
        if self._mesh is not None:
            verts, faces, edges = self._mesh
            if len(faces):
                v = self._map(verts)
                bounds.append(v)
                self._add(gl.GLMeshItem(vertexes=v, faces=faces, faceColors=shade_faces(v, faces),
                                        smooth=False, glOptions="opaque"))
            if self.show_edges and edges:
                segs = [np.repeat(self._map(e), 2, axis=0)[1:-1] for e in edges]
                self._add(gl.GLLinePlotItem(pos=np.vstack(segs), color=(0.10, 0.12, 0.15, 1),
                                            width=1.2, mode="lines", antialias=True, glOptions="opaque"))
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

    def _add(self, item) -> None:
        self.gl.addItem(item)
        self._items.append(item)

    def toggle_stock(self, on: bool) -> None:
        self.show_stock = on
        self._redraw()

    def toggle_edges(self, on: bool) -> None:
        self.show_edges = on
        self._redraw()

    # --- vues ---------------------------------------------------------------
    def _cam(self, elevation: float, azimuth: float) -> None:
        if self.gl is None:
            return
        from pyqtgraph import Vector

        self.gl.setCameraPosition(pos=Vector(*self._center), distance=self._extent * 1.25,
                                  elevation=elevation, azimuth=azimuth)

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
