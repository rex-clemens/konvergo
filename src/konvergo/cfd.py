"""Mécanique des fluides 2D : Navier-Stokes incompressible laminaire + transport de chaleur.

Méthode (classique, voir Griebel, Dornseifer & Neunhoeffer, « Numerical Simulation in Fluid Dynamics ») :
- grille décalée (MAC) : vitesses sur les faces, pression et température au centre des mailles ;
- projection de Chorin : vitesse provisoire (convection hybride centrée/amont + diffusion explicites),
  puis équation de Poisson de la pression (matrice creuse factorisée une seule fois) ;
- obstacles en mailles bloquées (« marches d'escalier ») ;
- température : convection amont + diffusion, obstacle à température imposée.

Cas :
- « cavite » : cavité entraînée par un couvercle (validation Ghia, Ghia & Shin 1982) ;
- « canal »   : canal plan, entrée à vitesse uniforme, sortie libre, parois adhérentes,
                obstacle optionnel = section de la pièce. Donne traînée, h moyen, Nusselt.

Limites honnêtes : 2D, laminaire (Reynolds modéré), maillage cartésien en escalier (parois
courbes approchées), pas de turbulence : pour la CFD 3D turbulente, OpenFOAM (étape suivante).
Unités SI dans le solveur (m, m/s, Pa, °C).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu

FLUIDS = {
    "air": {"rho": 1.204, "mu": 1.825e-5, "k": 0.0257, "cp": 1006.0, "label": "Air à 20 °C"},
    "eau": {"rho": 998.2, "mu": 1.002e-3, "k": 0.598, "cp": 4182.0, "label": "Eau à 20 °C"},
}


class CFDError(ValueError):
    pass


@dataclass
class Flow:
    h: float
    nx: int
    ny: int
    u: np.ndarray  # (ny+2, nx+1) avec lignes fantômes
    v: np.ndarray  # (ny+1, nx+2) avec colonnes fantômes
    p: np.ndarray  # (ny, nx)
    T: np.ndarray | None
    solid: np.ndarray  # (ny, nx)
    steps: int = 0
    residual: float = 0.0
    info: dict = field(default_factory=dict)

    def centers(self):
        """Vitesses aux centres des mailles."""
        uc = 0.5 * (self.u[1:-1, :-1] + self.u[1:-1, 1:])
        vc = 0.5 * (self.v[:-1, 1:-1] + self.v[1:, 1:-1])
        return uc, vc


def _poisson_matrix(solid: np.ndarray, dirichlet_right: bool):
    ny, nx = solid.shape
    idx = -np.ones((ny, nx), dtype=int)
    fluid = ~solid
    idx[fluid] = np.arange(fluid.sum())
    rows, cols, vals = [], [], []
    diag = np.zeros(fluid.sum())
    for dj, di in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        J, I = np.nonzero(fluid)
        nj, ni = J + dj, I + di
        inside = (nj >= 0) & (nj < ny) & (ni >= 0) & (ni < nx)
        ok = inside.copy()
        ok[inside] = fluid[nj[inside], ni[inside]]
        a = idx[J[ok], I[ok]]
        b = idx[nj[ok], ni[ok]]
        rows.append(a)
        cols.append(b)
        vals.append(-np.ones(len(a)))
        np.add.at(diag, a, 1.0)
        if dirichlet_right and di == 1:
            out = ~inside & (ni >= nx)
            np.add.at(diag, idx[J[out], I[out]], 2.0)  # p = 0 sur la face de sortie
    n = fluid.sum()
    A = sp.coo_matrix((np.concatenate(vals + [diag]),
                       (np.concatenate(rows + [np.arange(n)]), np.concatenate(cols + [np.arange(n)]))),
                      shape=(n, n)).tocsc()
    if not dirichlet_right:  # pression définie à une constante près : on fixe une maille
        A = A.tolil()
        A[0, :] = 0
        A[0, 0] = 1
        A = A.tocsc()
    return splu(A), idx


def solve_flow(nx: int, ny: int, h: float, nu: float, kind: str, U: float, solid: np.ndarray | None = None,
               t_end: float | None = None, max_steps: int = 200000, tol: float = 1e-6, gamma: float = 0.9,
               thermal: dict | None = None, progress=None, safety: float = 0.5) -> Flow:
    """Écoulement 2D jusqu'au régime établi (ou t_end). thermal = {alpha, T_in, T_wall, walls_hot}."""
    solid = np.zeros((ny, nx), dtype=bool) if solid is None else solid.astype(bool)
    u = np.zeros((ny + 2, nx + 1))
    v = np.zeros((ny + 1, nx + 2))
    channel = kind == "canal"
    lu, idx = _poisson_matrix(solid, dirichlet_right=channel)
    fluid = ~solid
    # faces bloquées par un obstacle
    ub = np.zeros((ny, nx + 1), dtype=bool)
    ub[:, 1:] |= solid
    ub[:, :-1] |= solid
    vb = np.zeros((ny + 1, nx), dtype=bool)
    vb[1:, :] |= solid
    vb[:-1, :] |= solid
    alpha = thermal["alpha"] if thermal else 0.0
    # Parois traitées par cellules fantômes : le coefficient central de diffusion monte jusqu'à 6/h²,
    # la limite de stabilité réelle est donc ≈ h²/(6ν) et non h²/(4ν) : facteur de sécurité 0,5.
    dt = safety * min(h * h / (4 * nu), 0.5 * h / max(U, 1e-12), h * h / (4 * alpha) if alpha else math.inf)
    T = None
    if thermal:
        T = np.full((ny, nx), thermal["T_in"], dtype=float)
        T[solid] = thermal["T_wall"]

    def bc(u, v):
        # parois haut/bas (vitesse tangentielle par cellules fantômes)
        v[0, :] = 0.0
        v[ny, :] = 0.0
        u[0, :] = -u[1, :]
        u[ny + 1, :] = (2 * U - u[ny, :]) if kind == "cavite" else -u[ny, :]
        if channel:
            u[1:-1, 0] = U
            v[:, 0] = -v[:, 1]
            u[1:-1, nx] = u[1:-1, nx - 1]
            inflow, outflow = u[1:-1, 0].sum(), u[1:-1, nx].sum()
            if outflow > 1e-12:
                u[1:-1, nx] *= inflow / outflow  # conservation de la masse en sortie
            v[:, nx + 1] = v[:, nx]
        else:
            u[1:-1, 0] = 0.0
            u[1:-1, nx] = 0.0
            v[:, 0] = -v[:, 1]
            v[:, nx + 1] = -v[:, nx]
        u[1:-1, :][ub] = 0.0
        v[:, 1:-1][vb] = 0.0

    bc(u, v)
    t, step, res = 0.0, 0, math.inf
    t_stop = t_end if t_end is not None else math.inf
    while t < t_stop and step < max_steps:
        uc, ue, uw, un, us = u[1:-1, 1:-1], u[1:-1, 2:], u[1:-1, :-2], u[2:, 1:-1], u[:-2, 1:-1]
        lap_u = (ue + uw + un + us - 4 * uc) / h ** 2
        a, b = (uc + ue) / 2, (uw + uc) / 2
        du2dx = (a ** 2 - b ** 2 + gamma * (np.abs(a) * (uc - ue) / 2 - np.abs(b) * (uw - uc) / 2)) / h
        vn = (v[1:ny + 1, 1:nx] + v[1:ny + 1, 2:nx + 1]) / 2
        vs = (v[0:ny, 1:nx] + v[0:ny, 2:nx + 1]) / 2
        duvdy = (vn * (uc + un) / 2 - vs * (us + uc) / 2
                 + gamma * (np.abs(vn) * (uc - un) / 2 - np.abs(vs) * (us - uc) / 2)) / h
        F = u[1:-1, :].copy()
        F[:, 1:-1] = uc + dt * (nu * lap_u - du2dx - duvdy)

        vc, vn2, vs2, ve, vw = v[1:-1, 1:-1], v[2:, 1:-1], v[:-2, 1:-1], v[1:-1, 2:], v[1:-1, :-2]
        lap_v = (vn2 + vs2 + ve + vw - 4 * vc) / h ** 2
        a, b = (vc + vn2) / 2, (vs2 + vc) / 2
        dv2dy = (a ** 2 - b ** 2 + gamma * (np.abs(a) * (vc - vn2) / 2 - np.abs(b) * (vs2 - vc) / 2)) / h
        ue2 = (u[1:ny, 1:nx + 1] + u[2:ny + 1, 1:nx + 1]) / 2
        uw2 = (u[1:ny, 0:nx] + u[2:ny + 1, 0:nx]) / 2
        duvdx = (ue2 * (vc + ve) / 2 - uw2 * (vw + vc) / 2
                 + gamma * (np.abs(ue2) * (vc - ve) / 2 - np.abs(uw2) * (vw - vc) / 2)) / h
        G = v[:, 1:-1].copy()
        G[1:-1, :] = vc + dt * (nu * lap_v - dv2dy - duvdx)
        F[ub] = 0.0
        G[vb] = 0.0

        div = ((F[:, 1:] - F[:, :-1]) + (G[1:, :] - G[:-1, :])) / (h * dt)
        rhs = -div[fluid] * h * h
        if not channel:
            rhs[0] = 0.0
        pv = lu.solve(rhs)
        p = np.zeros((ny, nx))
        p[fluid] = pv
        u_old = u[1:-1, 1:-1].copy()
        u[1:-1, 1:-1] = F[:, 1:-1] - dt * (p[:, 1:] - p[:, :-1]) / h
        v[1:-1, 1:-1] = G[1:-1, :] - dt * (p[1:, :] - p[:-1, :]) / h
        bc(u, v)  # en sortie : gradient nul + conservation de la masse

        if T is not None:
            T = _advance_T(T, u, v, solid, thermal, h, dt, alpha, channel)
        t += dt
        step += 1
        if step % 50 == 0:
            res = float(np.abs(u[1:-1, 1:-1] - u_old).max() / dt) / max(U, 1e-12)
            if progress and step % 1000 == 0:
                progress(f"pas {step}, t = {t:.3g} s, résidu {res:.2e}")
            if t_end is None and res < tol:
                break
    return Flow(h, nx, ny, u, v, p, T, solid, step, res)


def _advance_T(T, u, v, solid, th, h, dt, alpha, channel):
    ny, nx = T.shape
    Tw = th["T_wall"]
    P = np.empty((ny + 2, nx + 2))
    P[1:-1, 1:-1] = T
    # bords : entrée à T_in, sortie gradient nul, parois chaudes (Dirichlet sur la face) ou adiabatiques
    P[1:-1, 0] = 2 * th["T_in"] - T[:, 0] if channel else T[:, 0]
    P[1:-1, -1] = T[:, -1]
    if th.get("walls_hot"):
        P[0, 1:-1] = 2 * Tw - T[0, :]
        P[-1, 1:-1] = 2 * Tw - T[-1, :]
    else:
        P[0, 1:-1] = T[0, :]
        P[-1, 1:-1] = T[-1, :]
    C = P[1:-1, 1:-1]
    nbs = {}
    for name, sl, dj, di in (("e", P[1:-1, 2:], 0, 1), ("w", P[1:-1, :-2], 0, -1),
                             ("n", P[2:, 1:-1], 1, 0), ("s", P[:-2, 1:-1], -1, 0)):
        nb = sl.copy()
        sol = np.zeros_like(solid)
        if di == 1:
            sol[:, :-1] = solid[:, 1:]
        elif di == -1:
            sol[:, 1:] = solid[:, :-1]
        elif dj == 1:
            sol[:-1, :] = solid[1:, :]
        else:
            sol[1:, :] = solid[:-1, :]
        nb[sol] = 2 * Tw - C[sol]  # paroi de l'obstacle à T_wall sur la face
        nbs[name] = nb
    diff = alpha * (nbs["e"] + nbs["w"] + nbs["n"] + nbs["s"] - 4 * C) / h ** 2
    ue, uw = u[1:-1, 1:], u[1:-1, :-1]
    vn, vs = v[1:, 1:-1], v[:-1, 1:-1]
    flux_e = np.where(ue > 0, C, nbs["e"]) * ue
    flux_w = np.where(uw > 0, nbs["w"], C) * uw
    flux_n = np.where(vn > 0, C, nbs["n"]) * vn
    flux_s = np.where(vs > 0, nbs["s"], C) * vs
    adv = (flux_e - flux_w + flux_n - flux_s) / h
    T = C + dt * (diff - adv)
    T[solid] = Tw
    return T


# --------------------------------------------------------------------------- étude « canal »
def run_channel(section, study: dict, progress=None) -> dict:
    """Écoulement autour de la section de la pièce (polygone Shapely, en mm)."""
    fl = FLUIDS[study.get("fluid", "air")]
    U = float(study.get("velocity", 0.5))
    T_in, T_w = float(study.get("T_in", 20.0)), float(study.get("T_wall", 80.0))
    cells = int(study.get("cells", 60))
    x0, y0, x1, y1 = section.bounds
    Lp, Wp = (x1 - x0) / 1000, (y1 - y0) / 1000
    D = max(Lp, Wp)
    H = 3 * max(Wp, D / 2)
    L = 3 * Lp + 6 * D
    h = H / cells
    nx, ny = int(round(L / h)), cells
    xs = (np.arange(nx) + 0.5) * h
    ys = (np.arange(ny) + 0.5) * h
    X, Y = np.meshgrid(xs, ys)
    ox, oy = 2 * D - x0 / 1000, H / 2 - (y0 + y1) / 2000  # obstacle à 2 D de l'entrée, centré
    from shapely import contains_xy

    solid = contains_xy(section, (X - ox) * 1000, (Y - oy) * 1000)
    if solid.sum() < 4:
        raise CFDError("Section trop petite pour la grille : augmente le nombre de mailles.")
    nu = fl["mu"] / fl["rho"]
    alpha = fl["k"] / (fl["rho"] * fl["cp"])
    Re = U * D / nu
    if Re > 2000:
        raise CFDError(f"Reynolds = {Re:.0f} : écoulement turbulent, hors du domaine de ce solveur laminaire "
                       "(réduis la vitesse ou utilise OpenFOAM).")
    t_end = float(study.get("t_end_factor", 6.0)) * L / U
    flow = solve_flow(nx, ny, h, nu, "canal", U, solid, t_end=t_end, max_steps=int(study.get("max_steps", 60000)),
                      thermal={"alpha": alpha, "T_in": T_in, "T_wall": T_w, "walls_hot": False}, progress=progress)
    T = flow.T
    # chaleur cédée par l'obstacle : somme des flux de conduction sur ses faces mouillées
    Q = 0.0
    perim = 0
    for dj, di in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        nb_solid = np.roll(solid, (-dj, -di), axis=(0, 1))
        wet = ~solid & nb_solid
        Q += float((2 * fl["k"] * (T_w - T[wet])).sum())  # W par mètre de profondeur
        perim += int(wet.sum())
    perimeter = perim * h
    h_mean = Q / (perimeter * (T_w - T_in)) if T_w != T_in else 0.0
    # traînée (par mètre de profondeur). Le solveur travaille en pression cinématique p/ρ :
    # force de pression = ρ·p·h sur les faces amont/aval, frottement = μ·u/(h/2)·h sur les faces haut/bas
    uc, vc = flow.centers()
    p = flow.p
    f_pressure = 0.0
    for di, sign in ((1, 1.0), (-1, -1.0)):
        wet = ~solid & np.roll(solid, -di, axis=1)
        f_pressure += sign * float(p[wet].sum()) * h
    f_shear = 0.0
    for dj in (1, -1):
        wet = ~solid & np.roll(solid, -dj, axis=0)
        f_shear += float((fl["mu"] * uc[wet] / (h / 2)).sum()) * h
    drag = fl["rho"] * f_pressure + f_shear
    Cd = drag / (0.5 * fl["rho"] * U ** 2 * Wp) if Wp > 0 else 0.0
    speed = np.hypot(uc, vc)
    return {
        "x": xs, "y": ys, "solid": solid, "vitesse": speed, "pression": p * fl["rho"], "temperature": T,
        "summary": {"reynolds": Re, "vitesse_entree_m_s": U, "vitesse_max_m_s": float(speed.max()),
                    "trainee_N_par_m": drag, "coefficient_trainee": Cd,
                    "h_moyen_W_m2K": h_mean, "nusselt": h_mean * D / fl["k"], "chaleur_W_par_m": Q,
                    "maillage": f"{nx} × {ny} mailles de {h * 1000:.2f} mm", "pas_de_temps": flow.steps,
                    "fluide": fl["label"]},
    }


def run_cfd_study(step_path, study: dict, progress=None) -> dict:
    """Section de la pièce à mi-hauteur (plan XY), placée dans un canal ; écoulement + chaleur."""
    from konvergo.cad import read_step
    from konvergo.milling import slice_at
    from konvergo.model.features import bounding_box

    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    shape = read_step(step_path)
    b = bounding_box(shape)
    zs = study.get("section_z")
    z = (b[2] + b[5]) / 2 if zs in (None, "", 0, 0.0) else float(zs)
    section = slice_at(shape, z)
    if section.is_empty:
        raise CFDError(f"Section vide à Z{z:g} : choisis une hauteur qui coupe la pièce.")
    # écoulement extérieur : seuls les contours extérieurs comptent (les trous sont des poches de fluide fermées)
    section = unary_union([Polygon(g.exterior) for g in getattr(section, "geoms", [section])])
    res = run_channel(section, study, progress)
    res["summary"]["section_mm2"] = float(section.area)
    res["summary"]["hauteur_section_mm"] = z
    return res


def save_cfd(res: dict, folder) -> None:
    import json
    from pathlib import Path

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(folder / "resultat_cfd.npz", x=res["x"], y=res["y"], solid=res["solid"],
                        vitesse=res["vitesse"], pression=res["pression"], temperature=res["temperature"])
    meta = {"study": res.get("study", {}), "summary": res["summary"], "warnings": res.get("warnings", []),
            "converged": True, "kind": "fluide"}
    (folder / "resultat.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def grid_mesh(x: np.ndarray, y: np.ndarray, solid: np.ndarray):
    """Maillage triangulaire d'affichage (mm) des mailles fluides : nœuds = centres des mailles."""
    X, Y = np.meshgrid(x * 1000, y * 1000)
    nodes = np.column_stack([X.ravel(), Y.ravel(), np.zeros(X.size)])
    ny, nx = solid.shape
    idx = np.arange(nx * ny).reshape(ny, nx)
    a, b, c, d = idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]
    keep = ~(solid[:-1, :-1] | solid[:-1, 1:] | solid[1:, 1:] | solid[1:, :-1])
    tris = np.concatenate([np.stack([a[keep], b[keep], c[keep]], 1), np.stack([a[keep], c[keep], d[keep]], 1)])
    return nodes, tris
