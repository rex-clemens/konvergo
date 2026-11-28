"""Solveur éléments finis de Konvergo : tétraèdres quadratiques à 10 nœuds (T10).

Pourquoi des éléments quadratiques ? Un tétraèdre linéaire (4 nœuds) est trop
raide en flexion : il sous-estime fortement les flèches. Le T10 donne des
résultats fiables avec un maillage raisonnable ; c'est l'élément standard des
logiciels de CAO pour les pièces volumiques.

Numérotation locale : sommets 0..3, puis milieux d'arêtes
(0,1) (1,2) (0,2) (0,3) (1,3) (2,3).
Unités : mm, N, MPa (mécanique) ; W, °C, W/(mm·K) (thermique).
"""

from __future__ import annotations

import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import spsolve

EDGES = [(0, 1), (1, 2), (0, 2), (0, 3), (1, 3), (2, 3)]
# Triangle quadratique (T6) : sommets 0..2 puis milieux (0,1) (1,2) (2,0)
TRI_EDGES = [(0, 1), (1, 2), (2, 0)]
TRI6_MASS = np.array([
    [6, -1, -1, 0, -4, 0],
    [-1, 6, -1, 0, 0, -4],
    [-1, -1, 6, -4, 0, 0],
    [0, 0, -4, 32, 16, 16],
    [-4, 0, 0, 16, 32, 16],
    [0, -4, 0, 16, 16, 32],
], dtype=float) / 180.0  # × aire : ∫ Ni Nj dA

# Gauss à 4 points sur le tétraèdre de référence (exact au degré 2)
_A, _B = 0.5854101966249685, 0.1381966011250105
GAUSS = np.array([[_B, _B, _B], [_A, _B, _B], [_B, _A, _B], [_B, _B, _A]])
GAUSS_W = np.full(4, 1.0 / 24.0)
NODE_XI = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1],
                    [.5, 0, 0], [.5, .5, 0], [0, .5, 0], [0, 0, .5], [.5, 0, .5], [0, .5, .5]], dtype=float)
_DL = np.array([[-1, -1, -1], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=float)  # dL_i / dξ


def shape_grad(xi: np.ndarray) -> np.ndarray:
    """Dérivées des 10 fonctions de forme par rapport à (ξ, η, ζ) : tableau 10×3."""
    L = np.array([1 - xi.sum(), xi[0], xi[1], xi[2]])
    g = np.zeros((10, 3))
    for i in range(4):
        g[i] = (4 * L[i] - 1) * _DL[i]
    for k, (i, j) in enumerate(EDGES):
        g[4 + k] = 4 * (L[j] * _DL[i] + L[i] * _DL[j])
    return g


def _jacobian(X: np.ndarray, dN: np.ndarray):
    """X : (nE,10,3) ; dN : (10,3). Renvoie dN/dx (nE,10,3) et det J (nE)."""
    J = np.einsum("eai,ak->eik", X, dN)
    det = np.linalg.det(J)
    inv = np.linalg.inv(J)
    return np.einsum("ak,ekj->eaj", dN, inv), det


def elasticity_matrix(E: float, nu: float) -> np.ndarray:
    lam = E * nu / ((1 + nu) * (1 - 2 * nu))
    mu = E / (2 * (1 + nu))
    D = np.zeros((6, 6))
    D[:3, :3] = lam
    D[np.arange(3), np.arange(3)] = lam + 2 * mu
    D[3, 3] = D[4, 4] = D[5, 5] = mu
    return D


def _B(dNdx: np.ndarray) -> np.ndarray:
    """Matrice déformation-déplacement (nE,6,30), déformations de Voigt (xx,yy,zz,xy,yz,xz)."""
    nE = dNdx.shape[0]
    B = np.zeros((nE, 6, 30))
    dx, dy, dz = dNdx[:, :, 0], dNdx[:, :, 1], dNdx[:, :, 2]
    B[:, 0, 0::3] = dx
    B[:, 1, 1::3] = dy
    B[:, 2, 2::3] = dz
    B[:, 3, 0::3], B[:, 3, 1::3] = dy, dx
    B[:, 4, 1::3], B[:, 4, 2::3] = dz, dy
    B[:, 5, 0::3], B[:, 5, 2::3] = dz, dx
    return B


def check_mesh(nodes: np.ndarray, tets: np.ndarray) -> float:
    """Volume total ; lève ValueError si un élément est retourné ou dégénéré."""
    X = nodes[tets]
    total = 0.0
    for xi, w in zip(GAUSS, GAUSS_W):
        _, det = _jacobian(X, shape_grad(xi))
        if (det <= 0).any():
            raise ValueError(f"{int((det <= 0).sum())} élément(s) dégénéré(s) ou retourné(s) dans le maillage.")
        total += float((det * w).sum())
    return total


# --------------------------------------------------------------------------- mécanique
def solve_static(nodes: np.ndarray, tets: np.ndarray, E: float, nu: float,
                 fixed: np.ndarray, forces: np.ndarray) -> dict:
    """Statique linéaire.

    fixed  : booléens (n,3) des degrés de liberté bloqués ;
    forces : (n,3) efforts nodaux en N.
    Renvoie u (n,3) en mm, von Mises nodal (n) en MPa, contraintes nodales (n,6).
    """
    n = len(nodes)
    X = nodes[tets]
    D = elasticity_matrix(E, nu)
    Ke = np.zeros((len(tets), 30, 30))
    for xi, w in zip(GAUSS, GAUSS_W):
        dNdx, det = _jacobian(X, shape_grad(xi))
        B = _B(dNdx)
        Ke += np.einsum("eki,kl,elj->eij", B, D, B) * (det * w)[:, None, None]
    dofs = (3 * tets[:, :, None] + np.arange(3)).reshape(len(tets), 30)
    rows = np.repeat(dofs, 30, axis=1).ravel()
    cols = np.tile(dofs, (1, 30)).ravel()
    K = sp.coo_matrix((Ke.ravel(), (rows, cols)), shape=(3 * n, 3 * n)).tocsr()
    free = ~fixed.ravel()
    if free.all():
        raise ValueError("Aucun déplacement bloqué : la pièce n'est pas maintenue (ajoute un encastrement).")
    u = np.zeros(3 * n)
    Kff = K[free][:, free].tocsc()
    u[free] = spsolve(Kff, forces.ravel()[free])
    if not np.isfinite(u).all():
        raise ValueError("Système singulier : la pièce n'est pas suffisamment maintenue.")
    u = u.reshape(n, 3)
    stress = nodal_stress(nodes, tets, u, D)
    s = stress
    vm = np.sqrt(0.5 * ((s[:, 0] - s[:, 1]) ** 2 + (s[:, 1] - s[:, 2]) ** 2 + (s[:, 2] - s[:, 0]) ** 2)
                 + 3 * (s[:, 3] ** 2 + s[:, 4] ** 2 + s[:, 5] ** 2))
    reaction = (K @ u.ravel()).reshape(n, 3)
    return {"u": u, "vm": vm, "stress": stress, "reaction": reaction}


def nodal_stress(nodes: np.ndarray, tets: np.ndarray, u: np.ndarray, D: np.ndarray) -> np.ndarray:
    """Contraintes calculées aux nœuds de chaque élément, puis moyennées par nœud."""
    n = len(nodes)
    X = nodes[tets]
    ue = u[tets].reshape(len(tets), 30)
    acc = np.zeros((n, 6))
    cnt = np.zeros(n)
    for a, xi in enumerate(NODE_XI):
        dNdx, _ = _jacobian(X, shape_grad(xi))
        sig = np.einsum("kl,elj,ej->ek", D, _B(dNdx), ue)
        np.add.at(acc, tets[:, a], sig)
        np.add.at(cnt, tets[:, a], 1)
    return acc / np.maximum(cnt, 1)[:, None]


# --------------------------------------------------------------------------- thermique
def solve_thermal(nodes: np.ndarray, tets: np.ndarray, k: float,
                  fixed_T: dict[int, float], conv_faces: list[tuple[np.ndarray, float, float]],
                  flux_faces: list[tuple[np.ndarray, float]]) -> dict:
    """Conduction stationnaire : k∇²T = 0.

    fixed_T     : {nœud: température imposée (°C)} ;
    conv_faces  : [(faces T6 (m,6), h en W/(mm²·K), T∞ en °C)] — convection ;
    flux_faces  : [(faces T6, q en W/mm² entrant)].
    """
    n = len(nodes)
    X = nodes[tets]
    Ke = np.zeros((len(tets), 10, 10))
    for xi, w in zip(GAUSS, GAUSS_W):
        dNdx, det = _jacobian(X, shape_grad(xi))
        Ke += k * np.einsum("eai,ebi->eab", dNdx, dNdx) * (det * w)[:, None, None]
    rows = [np.repeat(tets, 10, axis=1).ravel()]
    cols = [np.tile(tets, (1, 10)).ravel()]
    data = [Ke.ravel()]
    F = np.zeros(n)
    for faces, h, t_inf in conv_faces:
        area = tri_areas(nodes, faces)
        rows.append(np.repeat(faces, 6, axis=1).ravel())
        cols.append(np.tile(faces, (1, 6)).ravel())
        data.append((h * area[:, None, None] * TRI6_MASS).ravel())
        np.add.at(F, faces[:, 3:].ravel(), np.repeat(h * t_inf * area / 3, 3))
    for faces, q in flux_faces:
        area = tri_areas(nodes, faces)
        np.add.at(F, faces[:, 3:].ravel(), np.repeat(q * area / 3, 3))
    K = sp.coo_matrix((np.concatenate(data), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsr()
    T = np.zeros(n)
    fixed = np.zeros(n, dtype=bool)
    for node, value in fixed_T.items():
        fixed[node] = True
        T[node] = value
    if not fixed.any() and not conv_faces:
        raise ValueError("Aucune température imposée ni convection : le problème thermique n'a pas de solution unique.")
    free = ~fixed
    rhs = F[free] - K[free][:, fixed] @ T[fixed]
    T[free] = spsolve(K[free][:, free].tocsc(), rhs)
    # flux de chaleur sortant par convection (bilan)
    q_out = 0.0
    for faces, h, t_inf in conv_faces:
        for f, A in zip(faces, tri_areas(nodes, faces)):
            q_out += h * (float(np.dot(TRI6_MASS.sum(axis=0) * A, T[f])) - t_inf * A)
    return {"T": T, "heat_out_W": q_out}


def tri_areas(nodes: np.ndarray, faces: np.ndarray) -> np.ndarray:
    a, b, c = nodes[faces[:, 0]], nodes[faces[:, 1]], nodes[faces[:, 2]]
    return 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)


def surface_force(nodes: np.ndarray, faces: np.ndarray, total: np.ndarray) -> np.ndarray:
    """Effort total (N) réparti uniformément sur des faces T6 → efforts nodaux (charge consistante)."""
    F = np.zeros((len(nodes), 3))
    area = tri_areas(nodes, faces)
    A = area.sum()
    if A <= 0:
        raise ValueError("Surface de chargement nulle.")
    t = np.asarray(total, dtype=float) / A
    for k in range(3):  # T6 sous charge uniforme : tout va aux nœuds milieux
        np.add.at(F, faces[:, 3 + k], np.outer(area / 3, t))
    return F


def surface_pressure(nodes: np.ndarray, faces: np.ndarray, outward: np.ndarray, p: float) -> np.ndarray:
    """Pression p (MPa) appliquée vers l'intérieur de la matière (normales sortantes fournies)."""
    F = np.zeros((len(nodes), 3))
    for f, a, nrm in zip(faces, tri_areas(nodes, faces), outward):
        F[f[3:]] += -p * nrm * a / 3
    return F
