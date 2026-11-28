"""Maillage volumique d'une pièce avec Gmsh (tétraèdres quadratiques T10).

Gmsh (GPL) est appelé ici ; dans l'application, ce module tourne dans un
processus séparé (voir worker.py) : un plantage du mailleur ne ferme pas
Konvergo.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from konvergo.sim.fea import EDGES, TRI_EDGES


@dataclass
class Surface:
    tag: int
    kind: str  # "Plane", "Cylinder", "Cone", "BSpline surface"…
    bbox: tuple[float, ...]
    faces: np.ndarray  # (k,6) indices de nœuds (T6)
    normals: np.ndarray  # (k,3) normales sortantes

    @property
    def area(self) -> float:
        from konvergo.sim.fea import tri_areas

        return float(tri_areas(self._nodes, self.faces).sum()) if hasattr(self, "_nodes") else 0.0


@dataclass
class Mesh:
    nodes: np.ndarray
    tets: np.ndarray
    surfaces: list[Surface] = field(default_factory=list)
    size: float = 0.0
    quality_min: float = 0.0
    quality_mean: float = 0.0

    @property
    def bbox(self):
        return (*self.nodes.min(0), *self.nodes.max(0))

    def stats(self) -> dict:
        return {"nodes": int(len(self.nodes)), "elements": int(len(self.tets)), "size_mm": self.size,
                "quality_min": self.quality_min, "quality_mean": self.quality_mean}


GMSH_DEFAULT = {4: np.array([0, 1, 2, 3, 5, 4]), 3: np.array([0, 1, 2])}  # ordre documenté de Gmsh


def _edge_permutation(X: np.ndarray, pairs: list[tuple[int, int]], n_corner: int) -> np.ndarray:
    """Ordre des nœuds milieux Gmsh → nos arêtes, déterminé géométriquement (vote sur les éléments)."""
    mids = X[:, n_corner:, :]  # (m, k, 3)
    expected = np.stack([(X[:, i] + X[:, j]) / 2 for i, j in pairs], axis=1)  # (m, k, 3)
    d = np.linalg.norm(mids[:, :, None, :] - expected[:, None, :, :], axis=3)  # (m, k_gmsh, k_nous)
    votes = np.argmin(d, axis=2)  # pour chaque nœud milieu Gmsh : notre arête la plus proche
    perm = np.array([np.bincount(votes[:, a], minlength=len(pairs)).argmax() for a in range(len(pairs))])
    if sorted(perm) != list(range(len(pairs))):
        return GMSH_DEFAULT[n_corner]  # vote ambigu (éléments très courbes) : ordre documenté
    order = np.empty(len(pairs), dtype=int)
    order[perm] = np.arange(len(pairs))  # order[notre arête] = indice Gmsh
    return order


def mesh_step(step_path: Path, size: float, curvature_points: int = 12, optimize: bool = True) -> Mesh:
    import gmsh

    gmsh.initialize(["-noenv"]) if not gmsh.isInitialized() else None
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("piece")
        gmsh.model.occ.importShapes(str(step_path))
        gmsh.model.occ.synchronize()
        if not gmsh.model.getEntities(3):
            raise ValueError("Le fichier ne contient pas de volume à mailler.")
        gmsh.option.setNumber("Mesh.MeshSizeMax", size)
        gmsh.option.setNumber("Mesh.MeshSizeMin", size / 20)
        gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", curvature_points)  # affine dans les trous et congés
        gmsh.option.setNumber("Mesh.ElementOrder", 2)
        gmsh.option.setNumber("Mesh.SecondOrderLinear", 0)
        gmsh.option.setNumber("Mesh.Optimize", 1 if optimize else 0)
        gmsh.option.setNumber("Mesh.OptimizeNetgen", 1 if optimize else 0)  # supprime les tétraèdres aplatis
        gmsh.option.setNumber("Mesh.HighOrderOptimize", 2 if optimize else 0)  # éléments quadratiques non retournés
        gmsh.model.mesh.generate(3)

        tags, coords, _ = gmsh.model.mesh.getNodes()
        coords = coords.reshape(-1, 3)
        index = {int(t): i for i, t in enumerate(tags)}
        etags, enodes = gmsh.model.mesh.getElementsByType(11)  # tétraèdres à 10 nœuds
        if len(etags) == 0:
            raise ValueError("Gmsh n'a produit aucun tétraèdre.")
        tets = np.vectorize(index.get)(enodes.reshape(-1, 10).astype(np.int64))
        try:
            qual = gmsh.model.mesh.getElementQualities(etags, "gamma")
            qmin, qmean = float(np.min(qual)), float(np.mean(qual))
        except Exception:
            qmin = qmean = 0.0

        surfaces = []
        for _, stag in gmsh.model.getEntities(2):
            ftags, fnodes = gmsh.model.mesh.getElementsByType(9, stag)  # triangles à 6 nœuds
            if len(ftags) == 0:
                continue
            faces = np.vectorize(index.get)(fnodes.reshape(-1, 6).astype(np.int64))
            surfaces.append(Surface(int(stag), gmsh.model.getType(2, stag),
                                    tuple(gmsh.model.getBoundingBox(2, stag)), faces, np.zeros((len(faces), 3))))
    finally:
        gmsh.finalize()

    # Nœuds réellement utilisés, renumérotés 0..n-1
    used = np.unique(tets)
    remap = -np.ones(len(coords), dtype=np.int64)
    remap[used] = np.arange(len(used))
    nodes = coords[used]
    tets = remap[tets]
    X = nodes[tets]
    tets = np.concatenate([tets[:, :4], tets[:, 4:][:, _edge_permutation(X, EDGES, 4)]], axis=1)

    # Orientation positive des éléments (det J > 0) : on échange 1 et 2 si besoin
    a, b, c, d = (nodes[tets[:, i]] for i in range(4))
    neg = np.einsum("ij,ij->i", np.cross(b - a, c - a), d - a) < 0
    if neg.any():
        t = tets[neg].copy()
        # échange des sommets 1 et 2 → arêtes (0,1)↔(0,2), (1,3)↔(2,3) ; (1,2) inchangée
        tets[neg] = t[:, [0, 2, 1, 3, 6, 5, 4, 7, 9, 8]]

    # Faces de bord : renumérotation, ordre des milieux, normales sortantes
    owner = {}
    for e, tet in enumerate(tets[:, :4]):
        for opp in range(4):
            tri = tuple(sorted(int(v) for k, v in enumerate(tet) if k != opp))
            owner[tri] = int(tet[opp])
    all_faces = np.concatenate([remap[s.faces] for s in surfaces]) if surfaces else np.zeros((0, 6), int)
    tri_order = _edge_permutation(nodes[all_faces], TRI_EDGES, 3) if len(all_faces) else GMSH_DEFAULT[3]
    for s in surfaces:
        f = remap[s.faces]
        f = np.concatenate([f[:, :3], f[:, 3:][:, tri_order]], axis=1)
        p0, p1, p2 = nodes[f[:, 0]], nodes[f[:, 1]], nodes[f[:, 2]]
        n = np.cross(p1 - p0, p2 - p0)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)
        centre = (p0 + p1 + p2) / 3
        for k, tri in enumerate(f[:, :3]):
            opp = owner.get(tuple(sorted(int(v) for v in tri)))
            if opp is not None and np.dot(n[k], centre[k] - nodes[opp]) < 0:
                n[k] = -n[k]
        s.faces, s.normals = f, n
        s._nodes = nodes
    return Mesh(nodes, tets, surfaces, size, qmin, qmean)
