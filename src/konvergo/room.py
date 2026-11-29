"""Aéraulique et thermique de locaux 2D : convection mixte, ventilateurs, sources de chaleur.

Usage premier : salles de serveurs (refroidissement des baies, allées chaudes et froides),
mais le solveur est générique (local ventilé, armoire, cavité chauffée).

Méthode
-------
- Navier-Stokes incompressible 2D sur grille décalée (MAC), projection de Chorin, convection
  hybride centrée/amont (Griebel et al.), pas de temps adaptatif ;
- flottabilité de Boussinesq : force g·β·(T − T_ref) sur la vitesse verticale ;
- « faces imposées » : parois, bouches de soufflage, bouches de reprise (débit sortant = débit
  entrant) et traversée des baies à débit imposé (ventilateurs des serveurs). L'équation de
  pression ne porte que sur les faces libres : la conservation de la masse est exacte ;
- sources de chaleur volumiques (puissance électrique des serveurs) ;
- turbulence : modèle à zéro équation de Chen et Xu (1998), conçu pour l'air intérieur :
  ν_t = 0,03874 · |V| · l, l = distance à la paroi la plus proche ; Pr_t = 0,9.

Validation : cavité différentiellement chauffée de de Vahl Davis (1983), et bilan d'énergie
(puissance des baies = débit × cp × échauffement de l'air) sur chaque calcul de salle.

Limites honnêtes : 2D (une tranche d'allée, par mètre de longueur de rangée), modèle de turbulence
algébrique (bon pour les tendances et les comparaisons d'aménagement, pas pour le détail des
jets) ; pour le 3D, cas OpenFOAM « buoyant » (étape suivante).
Unités SI : m, m/s, °C, W.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import scipy.sparse as sp
from scipy.ndimage import distance_transform_edt
from scipy.sparse.linalg import splu

AIR = {"rho": 1.19, "mu": 1.81e-5, "k": 0.0259, "cp": 1006.0, "beta": 1 / 293.15}
G = 9.81
CHEN_XU = 0.03874
PR_T = 0.9


class RoomError(ValueError):
    pass


@dataclass
class Opening:
    """Bouche sur un bord du domaine : cellules [i0, i1) le long du bord."""
    side: str            # "bas", "haut", "gauche", "droite"
    i0: int
    i1: int
    kind: str            # "soufflage" ou "reprise"
    velocity: float = 0.0  # m/s, vers l'intérieur (soufflage)
    T: float = 20.0


@dataclass
class Fan:
    """Zone traversée à débit imposé (baie de serveurs) : vitesse horizontale u dans la zone."""
    mask: np.ndarray     # (ny, nx) bool
    u: float             # m/s, signe = sens de traversée
    power: float = 0.0   # W par mètre de profondeur, réparti dans la zone (voir rho_cp)
    name: str = ""


@dataclass
class RoomFlow:
    h: float
    u: np.ndarray        # (ny+2, nx+1) avec lignes fantômes
    v: np.ndarray        # (ny+1, nx+2) avec colonnes fantômes
    p: np.ndarray        # (ny, nx), pression cinématique
    T: np.ndarray        # (ny, nx)
    nut: np.ndarray      # (ny, nx), viscosité turbulente
    solid: np.ndarray
    fan_cells: np.ndarray
    t: float = 0.0
    steps: int = 0
    residual: float = math.inf
    info: dict = field(default_factory=dict)

    def centers(self):
        uc = 0.5 * (self.u[1:-1, :-1] + self.u[1:-1, 1:])
        vc = 0.5 * (self.v[:-1, 1:-1] + self.v[1:, 1:-1])
        return uc, vc


def _faces(solid, fans, openings, nx, ny):
    """Masques et valeurs des faces imposées. u : (ny, nx+1), v : (ny+1, nx)."""
    ufix = np.zeros((ny, nx + 1), dtype=bool)
    vfix = np.zeros((ny + 1, nx), dtype=bool)
    uval = np.zeros((ny, nx + 1))
    vval = np.zeros((ny + 1, nx))
    ufix[:, 0] = ufix[:, -1] = True     # bords : parois (ou bouches, valeurs ci-dessous)
    vfix[0, :] = vfix[-1, :] = True
    ufix[:, 1:] |= solid
    ufix[:, :-1] |= solid
    vfix[1:, :] |= solid
    vfix[:-1, :] |= solid
    fan_cells = np.zeros((ny, nx), dtype=bool)
    for f in fans:
        m = f.mask & ~solid
        fan_cells |= m
        uf = np.zeros((ny, nx + 1), dtype=bool)
        uf[:, 1:] |= m
        uf[:, :-1] |= m
        ufix |= uf
        uval[uf] = f.u
        vf = np.zeros((ny + 1, nx), dtype=bool)
        vf[1:, :] |= m
        vf[:-1, :] |= m
        vfix |= vf
        vval[vf] = 0.0
    for o in openings:
        if o.kind == "soufflage":
            sl = slice(o.i0, o.i1)
            if o.side == "bas":
                vval[0, sl] = o.velocity
            elif o.side == "haut":
                vval[-1, sl] = -o.velocity
            elif o.side == "gauche":
                uval[sl, 0] = o.velocity
            else:
                uval[sl, -1] = -o.velocity
    return ufix, vfix, uval, vval, fan_cells


def _poisson(pcell, ufix, vfix):
    """Matrice de pression sur les cellules libres ; couplage seulement à travers les faces libres."""
    ny, nx = pcell.shape
    idx = -np.ones((ny, nx), dtype=int)
    n = int(pcell.sum())
    idx[pcell] = np.arange(n)
    rows, cols = [], []
    diag = np.zeros(n)
    # faces verticales internes libres (entre i-1 et i)
    free_u = ~ufix[:, 1:-1] & pcell[:, :-1] & pcell[:, 1:]
    free_v = ~vfix[1:-1, :] & pcell[:-1, :] & pcell[1:, :]
    J, I = np.nonzero(free_u)
    a, b = idx[J, I], idx[J, I + 1]
    rows += [a, b]
    cols += [b, a]
    np.add.at(diag, a, 1.0)
    np.add.at(diag, b, 1.0)
    J, I = np.nonzero(free_v)
    a, b = idx[J, I], idx[J + 1, I]
    rows += [a, b]
    cols += [b, a]
    np.add.at(diag, a, 1.0)
    np.add.at(diag, b, 1.0)
    r = np.concatenate(rows + [np.arange(n)])
    c = np.concatenate(cols + [np.arange(n)])
    vals = np.concatenate([-np.ones(len(x)) for x in rows] + [diag])
    A = sp.coo_matrix((vals, (r, c)), shape=(n, n))
    from scipy.sparse.csgraph import connected_components

    ncomp, _ = connected_components(A, directed=False)
    if ncomp > 1:
        raise RoomError(f"L'air est coupé en {ncomp} zones sans communication : laisse un passage "
                        "(fuite, porte, grille) entre elles.")
    A = A.tolil()
    # pression définie à une constante près (toutes les faces de bord sont imposées) : on fixe une maille
    A[0, :] = 0
    A[0, 0] = 1
    if np.any(diag == 0):
        raise RoomError("Une zone d'air est entièrement fermée (aucune face libre) : vérifie la géométrie.")
    return splu(A.tocsc()), idx, free_u, free_v


def _wall_distance(solid, fan_cells, h):
    ny, nx = solid.shape
    block = np.ones((ny + 2, nx + 2), dtype=bool)
    block[1:-1, 1:-1] = solid | fan_cells
    d = distance_transform_edt(~block) * h
    return d[1:-1, 1:-1]


def solve_room(nx: int, ny: int, h: float, solid: np.ndarray | None = None, fans: list[Fan] | None = None,
               openings: list[Opening] | None = None, *, nu: float, alpha: float, gbeta: float = 0.0,
               T_ref: float = 20.0, T0: float | None = None, wall_T: dict | None = None,
               turbulence: str = "chen-xu", t_end: float = 60.0, max_steps: int = 400000, tol: float = 1e-5,
               safety: float = 0.4, progress=None, U_ref: float | None = None, rho_cp: float = 1.0) -> RoomFlow:
    """Écoulement et température jusqu'au régime établi (ou t_end secondes simulées).

    wall_T : {"gauche": 30.0, ...} parois à température imposée (les autres sont adiabatiques).
    """
    solid = np.zeros((ny, nx), dtype=bool) if solid is None else solid.astype(bool)
    fans = fans or []
    openings = openings or []
    wall_T = wall_T or {}
    ufix, vfix, uval, vval, fan_cells = _faces(solid, fans, openings, nx, ny)
    pcell = ~solid & ~fan_cells
    lu, idx, free_u, free_v = _poisson(pcell, ufix, vfix)
    air = ~solid  # cellules où la température est transportée

    # sources de chaleur : puissance des baies répartie sur leurs cellules (W/m³ par m de profondeur)
    q = np.zeros((ny, nx))
    for f in fans:
        m = f.mask & ~solid
        if f.power and m.any():
            q[m] += f.power / (m.sum() * h * h)

    inlets = [o for o in openings if o.kind == "soufflage"]
    outlets = [o for o in openings if o.kind == "reprise"]
    q_in = sum(o.velocity * (o.i1 - o.i0) * h for o in inlets)
    if inlets and not outlets:
        raise RoomError("Il faut au moins une bouche de reprise pour évacuer l'air soufflé.")

    u = np.zeros((ny + 2, nx + 1))
    v = np.zeros((ny + 1, nx + 2))
    T = np.full((ny, nx), T_ref if T0 is None else T0, dtype=float)
    p = np.zeros((ny, nx))
    nut = np.zeros((ny, nx))
    dist = _wall_distance(solid, fan_cells, h)
    U_ref = U_ref or max([abs(o.velocity) for o in inlets] + [abs(f.u) for f in fans] + [1e-3])

    def set_faces(u, v):
        U = u[1:-1, :]
        V = v[:, 1:-1]
        U[ufix] = uval[ufix]
        V[vfix] = vval[vfix]
        # reprises : vitesse sortante extrapolée, puis mise à l'échelle pour sortir exactement q_in
        if outlets:
            parts = []
            for o in outlets:
                sl = slice(o.i0, o.i1)
                if o.side == "haut":
                    w = np.maximum(V[-2, sl], 0.0)
                elif o.side == "bas":
                    w = np.maximum(-V[1, sl], 0.0)
                elif o.side == "droite":
                    w = np.maximum(U[sl, -2], 0.0)
                else:
                    w = np.maximum(-U[sl, 1], 0.0)
                parts.append(w)
            total = sum(w.sum() for w in parts) * h
            for o, w in zip(outlets, parts):
                sl = slice(o.i0, o.i1)
                if total > 1e-12:
                    w = w * (q_in / total)
                else:
                    w = np.full(o.i1 - o.i0, q_in / (h * sum(x.i1 - x.i0 for x in outlets)))
                if o.side == "haut":
                    V[-1, sl] = w
                elif o.side == "bas":
                    V[0, sl] = -w
                elif o.side == "droite":
                    U[sl, -1] = w
                else:
                    U[sl, 0] = -w
        # vitesses tangentielles aux parois (cellules fantômes, adhérence)
        u[0, :] = -u[1, :]
        u[-1, :] = -u[-2, :]
        v[:, 0] = -v[:, 1]
        v[:, -1] = -v[:, -2]

    def temperature_ghosts(T):
        P = np.empty((ny + 2, nx + 2))
        P[1:-1, 1:-1] = T
        P[1:-1, 0] = T[:, 0]
        P[1:-1, -1] = T[:, -1]
        P[0, 1:-1] = T[0, :]
        P[-1, 1:-1] = T[-1, :]
        for side, Tw in wall_T.items():
            if side == "gauche":
                P[1:-1, 0] = 2 * Tw - T[:, 0]
            elif side == "droite":
                P[1:-1, -1] = 2 * Tw - T[:, -1]
            elif side == "bas":
                P[0, 1:-1] = 2 * Tw - T[0, :]
            elif side == "haut":
                P[-1, 1:-1] = 2 * Tw - T[-1, :]
        for o in inlets:  # air soufflé à température imposée
            sl = slice(o.i0 + 1, o.i1 + 1)
            if o.side == "bas":
                P[0, sl] = 2 * o.T - P[1, sl]
            elif o.side == "haut":
                P[-1, sl] = 2 * o.T - P[-2, sl]
            elif o.side == "gauche":
                P[sl, 0] = 2 * o.T - P[sl, 1]
            else:
                P[sl, -1] = 2 * o.T - P[sl, -2]
        return P

    set_faces(u, v)
    t, step, res = 0.0, 0, math.inf
    nu_max = nu
    while t < t_end and step < max_steps:
        uc, vc = 0.5 * (u[1:-1, :-1] + u[1:-1, 1:]), 0.5 * (v[:-1, 1:-1] + v[1:, 1:-1])
        if turbulence == "chen-xu" and step % 10 == 0:
            nut = CHEN_XU * np.hypot(uc, vc) * dist
            nut[solid] = 0.0
            nu_max = nu + float(nut.max())
        nue = nu + nut
        ae = alpha + nut / PR_T
        ae_min = alpha
        umax = max(float(np.abs(u).max()), float(np.abs(v).max()), 1e-9)
        dt = safety * min(h * h / (4 * nu_max), h * h / (4 * float(ae.max())), h / umax,
                          math.sqrt(h / max(gbeta * float(np.ptp(T)) + 1e-12, 1e-12)))
        gamma = min(1.0, 1.2 * umax * dt / h)

        # --- quantité de mouvement (u sur les faces verticales internes)
        ucn, ue, uw, un, us = u[1:-1, 1:-1], u[1:-1, 2:], u[1:-1, :-2], u[2:, 1:-1], u[:-2, 1:-1]
        nu_u = 0.5 * (nue[:, :-1] + nue[:, 1:])
        lap_u = (ue + uw + un + us - 4 * ucn) / h ** 2
        a, b = (ucn + ue) / 2, (uw + ucn) / 2
        du2dx = (a ** 2 - b ** 2 + gamma * (np.abs(a) * (ucn - ue) / 2 - np.abs(b) * (uw - ucn) / 2)) / h
        vn = (v[1:, 1:nx] + v[1:, 2:nx + 1]) / 2
        vs = (v[:-1, 1:nx] + v[:-1, 2:nx + 1]) / 2
        duvdy = (vn * (ucn + un) / 2 - vs * (us + ucn) / 2
                 + gamma * (np.abs(vn) * (ucn - un) / 2 - np.abs(vs) * (us - ucn) / 2)) / h
        F = u[1:-1, :].copy()
        F[:, 1:-1] = ucn + dt * (nu_u * lap_u - du2dx - duvdy)

        vcn, vn2, vs2, ve, vw = v[1:-1, 1:-1], v[2:, 1:-1], v[:-2, 1:-1], v[1:-1, 2:], v[1:-1, :-2]
        nu_v = 0.5 * (nue[:-1, :] + nue[1:, :])
        lap_v = (vn2 + vs2 + ve + vw - 4 * vcn) / h ** 2
        a, b = (vcn + vn2) / 2, (vs2 + vcn) / 2
        dv2dy = (a ** 2 - b ** 2 + gamma * (np.abs(a) * (vcn - vn2) / 2 - np.abs(b) * (vs2 - vcn) / 2)) / h
        ue2 = (u[1:ny, 1:] + u[2:ny + 1, 1:]) / 2
        uw2 = (u[1:ny, :-1] + u[2:ny + 1, :-1]) / 2
        duvdx = (ue2 * (vcn + ve) / 2 - uw2 * (vw + vcn) / 2
                 + gamma * (np.abs(ue2) * (vcn - ve) / 2 - np.abs(uw2) * (vw - vcn) / 2)) / h
        buoy = gbeta * (0.5 * (T[:-1, :] + T[1:, :]) - T_ref)
        Gv = v[:, 1:-1].copy()
        Gv[1:-1, :] = vcn + dt * (nu_v * lap_v - dv2dy - duvdx + buoy)

        # --- projection : faces imposées remises à leur valeur, pression sur les faces libres
        tmp_u, tmp_v = u.copy(), v.copy()
        tmp_u[1:-1, :] = F
        tmp_v[:, 1:-1] = Gv
        set_faces(tmp_u, tmp_v)
        F, Gv = tmp_u[1:-1, :], tmp_v[:, 1:-1]
        div = ((F[:, 1:] - F[:, :-1]) + (Gv[1:, :] - Gv[:-1, :])) / h
        rhs = -div[pcell] * h * h / dt
        rhs[0] = 0.0
        p = np.zeros((ny, nx))
        p[pcell] = lu.solve(rhs)
        u_old, T_old = u[1:-1, 1:-1].copy(), T.copy()
        F[:, 1:-1] = np.where(free_u, F[:, 1:-1] - dt * (p[:, 1:] - p[:, :-1]) / h, F[:, 1:-1])
        Gv[1:-1, :] = np.where(free_v, Gv[1:-1, :] - dt * (p[1:, :] - p[:-1, :]) / h, Gv[1:-1, :])
        u, v = tmp_u, tmp_v
        set_faces(u, v)

        # --- température : convection hybride + diffusion (moléculaire + turbulente) + sources
        P = temperature_ghosts(T)
        C = P[1:-1, 1:-1]
        Ue, Uw = u[1:-1, 1:], u[1:-1, :-1]
        Vn, Vs = v[1:, 1:-1], v[:-1, 1:-1]
        E, W, N, S = P[1:-1, 2:], P[1:-1, :-2], P[2:, 1:-1], P[:-2, 1:-1]
        # diffusion : flux nul vers les solides et à travers les parois adiabatiques
        A = np.zeros((ny + 2, nx + 2))
        A[1:-1, 1:-1] = np.where(air, ae, 0.0)
        A[1:-1, 0] = A[1:-1, 1] if "gauche" in wall_T else 0.0
        A[1:-1, -1] = A[1:-1, -2] if "droite" in wall_T else 0.0
        A[0, 1:-1] = A[1, 1:-1] if "bas" in wall_T else 0.0
        A[-1, 1:-1] = A[-2, 1:-1] if "haut" in wall_T else 0.0
        for o in inlets:
            sl = slice(o.i0 + 1, o.i1 + 1)
            if o.side == "bas":
                A[0, sl] = A[1, sl]
            elif o.side == "haut":
                A[-1, sl] = A[-2, sl]
            elif o.side == "gauche":
                A[sl, 0] = A[sl, 1]
            else:
                A[sl, -1] = A[sl, -2]
        Ac = A[1:-1, 1:-1]

        def kf(Anb):
            return np.where((Ac > 0) & (Anb > 0), 0.5 * (Ac + Anb), 0.0)

        ke, kw, kn, ks = kf(A[1:-1, 2:]), kf(A[1:-1, :-2]), kf(A[2:, 1:-1]), kf(A[:-2, 1:-1])
        diff = (ke * (E - C) + kw * (W - C) + kn * (N - C) + ks * (S - C)) / h ** 2

        def g(vel, kface):  # schéma hybride (Patankar) : amont si Péclet de maille > 2, sinon centré
            return np.where(np.abs(vel) * h > 2 * np.maximum(kface, ae_min), 1.0, gamma)

        adv = (Ue * (C + E) / 2 - Uw * (W + C) / 2
               + g(Ue, ke) * np.abs(Ue) * (C - E) / 2 - g(Uw, kw) * np.abs(Uw) * (W - C) / 2
               + Vn * (C + N) / 2 - Vs * (S + C) / 2
               + g(Vn, kn) * np.abs(Vn) * (C - N) / 2 - g(Vs, ks) * np.abs(Vs) * (S - C) / 2) / h
        T = np.where(air, C + dt * (diff - adv + q / rho_cp), C)
        t += dt
        step += 1
        if step % 50 == 0:
            du = float(np.abs(u[1:-1, 1:-1] - u_old).max()) / (dt * U_ref)
            dT = float(np.abs(T - T_old).max()) / dt
            res = max(du, dT / max(float(np.ptp(T)), 1e-9))
            if progress and step % 2000 == 0:
                progress(f"pas {step}, t = {t:.1f} s, résidu {res:.2e}")
            if res < tol:
                break
    return RoomFlow(h, u, v, p, T, nut, solid, fan_cells, t, step, res)


# --------------------------------------------------------------------- validation : cavité chauffée
def heated_cavity(Ra: float, n: int = 40, Pr: float = 0.71, t_end: float | None = None) -> dict:
    """Cavité carrée (côté 1) : paroi gauche chaude (1), droite froide (0), haut et bas adiabatiques.

    Grandeurs sans dimension (α = 1, ν = Pr, gβΔT = Ra·Pr). Référence : de Vahl Davis (1983),
    Nu moyen = 1,118 (Ra 1e3), 2,243 (1e4), 4,519 (1e5).
    """
    h = 1.0 / n
    flow = solve_room(n, n, h, nu=Pr, alpha=1.0, gbeta=Ra * Pr, T_ref=0.5, T0=0.5,
                      wall_T={"gauche": 1.0, "droite": 0.0}, turbulence="laminaire",
                      t_end=t_end or 1.5, tol=1e-6, U_ref=math.sqrt(Ra))
    T = flow.T
    nu_hot = float(np.mean((1.0 - T[:, 0]) / (h / 2)))
    nu_cold = float(np.mean((T[:, -1] - 0.0) / (h / 2)))
    uc, vc = flow.centers()
    return {"nusselt": 0.5 * (nu_hot + nu_cold), "nu_chaud": nu_hot, "nu_froid": nu_cold,
            "v_max": float(np.abs(vc[n // 2, :]).max()), "u_max": float(np.abs(uc[:, n // 2]).max()),
            "pas": flow.steps, "residu": flow.residual}


# --------------------------------------------------------------------- étude « salle de serveurs »
ROOM_DEFAULTS = {
    "longueur_salle": 7.2,        # m, coupe transversale (perpendiculaire aux rangées)
    "hauteur_salle": 3.0,         # m, sous faux plafond
    "largeur_allee_froide": 1.2,  # m, dalles perforées du faux plancher
    "hauteur_baie": 2.0,          # m (42 U ≈ 2,0 m)
    "profondeur_baie": 1.2,       # m
    "largeur_baie": 0.6,          # m (pour passer d'une baie à « par mètre de rangée »)
    "puissance_baie_kW": 20.0,    # kW électriques par baie (IA : 30 à 100 kW)
    "delta_T_serveurs": 12.0,     # K, échauffement de l'air à travers les serveurs
    "T_soufflage": 18.0,          # °C
    "taux_soufflage": 1.1,        # débit soufflé / débit aspiré par les serveurs
    "largeur_reprise": 0.6,       # m, grille de reprise au plafond au-dessus de chaque allée chaude
    "confinement": "aucun",       # "aucun", "allée froide", "allée chaude"
    "cellule": 0.05,              # m, taille des mailles
    "duree": 90.0,                # s simulées (régime établi atteint avant, en général)
    "classe_ashrae": "A1",        # classe des serveurs (plage admissible)
    "part_liquide": 0.0,          # part de la puissance évacuée par liquide (plaques froides, porte froide)
    "T_eau_entree": 32.0,         # °C, eau du circuit liquide (classes ASHRAE W17 à W45)
    "delta_T_eau": 10.0,          # K, échauffement de l'eau dans les baies
}
CONTAINMENTS = ("aucun", "allée froide", "allée chaude")
# ASHRAE TC 9.9 : plage recommandée commune à l'aspiration des serveurs, puis plages admissibles par classe
ASHRAE_REC = (18.0, 27.0)
ASHRAE_CLASSES = {"A1": (15.0, 32.0), "A2": (10.0, 35.0), "A3": (5.0, 40.0), "A4": (5.0, 45.0)}
ASHRAE_ALLOW = ASHRAE_CLASSES["A1"]
WATER = {"rho": 997.0, "cp": 4180.0}


def _param(study: dict, key: str) -> float:
    val = study.get(key, ROOM_DEFAULTS[key])
    try:
        return float(val)
    except (TypeError, ValueError) as exc:
        raise RoomError(f"Paramètre « {key} » invalide : {val!r}") from exc


def room_layout(study: dict) -> dict:
    """Géométrie de la coupe : allée froide centrale, une rangée de baies de chaque côté, allées chaudes
    contre les murs, reprises au plafond. Renvoie la grille, les masques et les débits."""
    L, H = _param(study, "longueur_salle"), _param(study, "hauteur_salle")
    c, hb, d = _param(study, "largeur_allee_froide"), _param(study, "hauteur_baie"), _param(study, "profondeur_baie")
    wb, P = _param(study, "largeur_baie"), _param(study, "puissance_baie_kW") * 1000
    f_liq = _param(study, "part_liquide")
    if not 0 <= f_liq <= 0.95:
        raise RoomError("La part évacuée par liquide doit être comprise entre 0 et 0,95 (il reste toujours de l'air).")
    P_air = P * (1 - f_liq)
    dT, Ts = _param(study, "delta_T_serveurs"), _param(study, "T_soufflage")
    ratio, wr, h = _param(study, "taux_soufflage"), _param(study, "largeur_reprise"), _param(study, "cellule")
    conf = str(study.get("confinement", "aucun"))
    if conf not in CONTAINMENTS:
        raise RoomError(f"Confinement inconnu : {conf} (choix : {', '.join(CONTAINMENTS)})")
    if min(L, H, c, hb, d, wb, dT, h, wr) <= 0 or P < 0 or ratio <= 0:
        raise RoomError("Les dimensions, l'échauffement, la taille de maille et le taux de soufflage doivent être > 0.")
    hot = (L - c - 2 * d) / 2
    if hot < 2 * h:
        raise RoomError(f"Salle trop étroite : il reste {hot:.2f} m pour chaque allée chaude.")
    if hb > H - 3 * h:
        raise RoomError("Les baies touchent le plafond : augmente la hauteur de salle.")
    nx, ny = int(round(L / h)), int(round(H / h))
    if nx * ny > 200_000:
        raise RoomError(f"Grille trop fine ({nx} × {ny}) : augmente la taille de maille.")
    xs, ys = (np.arange(nx) + 0.5) * h, (np.arange(ny) + 0.5) * h

    def cells(a, b):
        return int(round(a / h)), int(round(b / h))

    ia0, ia1 = cells(hot, hot + d)                 # rangée A (gauche), face avant à droite
    ib0, ib1 = cells(L - hot - d, L - hot)         # rangée B (droite), face avant à gauche
    jb = int(round(hb / h))
    rack_a = np.zeros((ny, nx), dtype=bool)
    rack_b = np.zeros((ny, nx), dtype=bool)
    rack_a[:jb, ia0:ia1] = True
    rack_b[:jb, ib0:ib1] = True
    rho, cp = AIR["rho"], AIR["cp"]
    q_rack = P_air / (rho * cp * dT) / wb          # m³/s par mètre de rangée, pour une rangée (air seul)
    u_fan = q_rack / (jb * h)
    fans = [Fan(rack_a, -u_fan, P_air / wb, "Rangée A"), Fan(rack_b, u_fan, P_air / wb, "Rangée B")]
    solid = np.zeros((ny, nx), dtype=bool)
    if conf == "allée froide":    # toit entre les deux rangées, une maille de fuite à chaque bout
        solid[jb, ia1 + 1:ib0 - 1] = True
    elif conf == "allée chaude":  # cloisons au-dessus de l'arrière des baies jusqu'au plafond, fuite en haut
        solid[jb:ny - 1, ia0] = True
        solid[jb:ny - 1, ib1 - 1] = True
    i_c0, i_c1 = ia1, ib0
    v_in = ratio * 2 * q_rack / ((i_c1 - i_c0) * h)
    nr = max(1, int(round(wr / h)))
    ret_a = max(int(round(hot / 2 / h)) - nr // 2, 0)
    ret_b = min(int(round((L - hot / 2) / h)) - nr // 2, nx - nr)
    openings = [Opening("bas", i_c0, i_c1, "soufflage", v_in, Ts),
                Opening("haut", ret_a, ret_a + nr, "reprise"),
                Opening("haut", ret_b, ret_b + nr, "reprise")]
    return {"nx": nx, "ny": ny, "h": h, "x": xs, "y": ys, "solid": solid, "fans": fans, "openings": openings,
            "racks": rack_a | rack_b, "front_a": ia1, "front_b": ib0 - 1, "back_a": ia0 - 1, "back_b": ib1,
            "jb": jb, "q_rack": q_rack, "u_fan": u_fan, "v_in": v_in, "P_m": 2 * P_air / wb, "T_s": Ts, "dT": dT,
            "conf": conf, "P_it_m": 2 * P / wb, "P_liq_m": 2 * P * f_liq / wb, "f_liq": f_liq,
            "P_baie": P, "ratio": ratio, "cold": (ia1, ib0), "hot_a": (0, ia0), "hot_b": (ib1, nx)}


def run_server_room(study: dict, progress=None) -> dict:
    """Calcule la coupe d'une salle de serveurs et ses indicateurs de refroidissement."""
    lay = room_layout(study)
    rho, cp, k = AIR["rho"], AIR["cp"], AIR["k"]
    nu, alpha = AIR["mu"] / rho, k / (rho * cp)
    Ts = lay["T_s"]
    tol = float(study.get("tol", 2e-4))
    flow = solve_room(lay["nx"], lay["ny"], lay["h"], lay["solid"], lay["fans"], lay["openings"],
                      nu=nu, alpha=alpha, gbeta=G * AIR["beta"], T_ref=Ts, T0=Ts,
                      turbulence=str(study.get("turbulence", "chen-xu")), t_end=_param(study, "duree"),
                      tol=tol, progress=progress, rho_cp=rho * cp)
    T, h, jb = flow.T, lay["h"], lay["jb"]
    uc, vc = flow.centers()
    speed = np.hypot(uc, vc)
    # températures d'aspiration : colonne d'air devant la face avant de chaque rangée, sur la hauteur des baies
    inlet_a = T[:jb, lay["front_a"]]
    inlet_b = T[:jb, lay["front_b"]]
    inlets = np.concatenate([inlet_a, inlet_b])
    lo, hi = ASHRAE_REC
    cls = str(study.get("classe_ashrae", "A1"))
    if cls not in ASHRAE_CLASSES:
        raise RoomError(f"Classe ASHRAE inconnue : {cls} (choix : {', '.join(ASHRAE_CLASSES)})")
    lo_a, hi_a = ASHRAE_CLASSES[cls]
    rci_hi = 100 * (1 - np.maximum(inlets - hi, 0).sum() / (len(inlets) * (hi_a - hi)))
    rci_lo = 100 * (1 - np.maximum(lo - inlets, 0).sum() / (len(inlets) * (lo - lo_a)))
    # reprises : température moyenne pondérée par le débit sortant
    w_sum, wT = 0.0, 0.0
    for o in lay["openings"]:
        if o.kind == "reprise":
            w = np.maximum(flow.v[-1, 1 + o.i0:1 + o.i1], 0)
            w_sum += float(w.sum())
            wT += float((w * T[-1, o.i0:o.i1]).sum())
    T_ret = wT / w_sum if w_sum > 0 else float("nan")
    supply = lay["openings"][0]
    q_supply = lay["v_in"] * (supply.i1 - supply.i0) * h
    P_removed = rho * cp * q_supply * (T_ret - Ts)
    balance = 100 * (P_removed - lay["P_m"]) / lay["P_m"] if lay["P_m"] else 0.0
    rti = 100 * (T_ret - Ts) / lay["dT"]
    warnings = []
    if inlets.max() > hi:
        warnings.append(f"Aspiration jusqu'à {inlets.max():.1f} °C : au-dessus de la plage recommandée ASHRAE "
                        f"({lo:.0f}–{hi:.0f} °C) — recirculation d'air chaud.")
    if inlets.max() > hi_a:
        warnings.append(f"Aspiration au-delà de la limite admissible de la classe {cls} ({hi_a:.0f} °C) : "
                        "risque pour le matériel.")
    if abs(balance) > 5:
        warnings.append(f"Bilan d'énergie écarté de {balance:.1f} % : régime pas établi "
                        "(augmente la durée) ou maillage trop grossier.")
    if flow.residual > 10 * tol:
        warnings.append(f"Régime pas tout à fait établi (résidu {flow.residual:.1e}) : augmente la durée.")
    air = ~lay["solid"]
    p_pa = flow.p * rho
    # circuit liquide : débit d'eau et température de la chaleur fatale (TWH du règlement 2024/1364)
    T_w_in, dT_w = _param(study, "T_eau_entree"), _param(study, "delta_T_eau")
    q_water = lay["P_liq_m"] / (WATER["rho"] * WATER["cp"] * dT_w) if dT_w > 0 else 0.0
    twh = (T_w_in + dT_w) if lay["f_liq"] > 0 else T_ret
    summary = {
        "puissance_IT_kW_par_m": lay["P_it_m"] / 1000,
        "puissance_air_kW_par_m": lay["P_m"] / 1000,
        "puissance_liquide_kW_par_m": lay["P_liq_m"] / 1000,
        "debit_eau_L_min_par_m": q_water * 60000,
        "debit_serveurs_m3_s_par_m": 2 * lay["q_rack"],
        "debit_souffle_m3_s_par_m": q_supply,
        "vitesse_soufflage_m_s": lay["v_in"],
        "T_soufflage_C": Ts,
        "T_aspiration_max_C": float(inlets.max()),
        "T_aspiration_moy_C": float(inlets.mean()),
        "T_reprise_C": T_ret,
        "RCI_HI_pct": float(rci_hi),
        "RCI_LO_pct": float(rci_lo),
        "RTI_pct": float(rti),
        "bilan_energie_pct": float(balance),
        "T_air_max_C": float(T[air].max()),
        "vitesse_max_m_s": float(speed[air].max()),
        "T_chaleur_fatale_C": float(twh),
        "classe_ashrae": cls,
        "confinement": lay["conf"],
        "maillage": f"{lay['nx']} × {lay['ny']} mailles de {h * 100:.0f} cm",
        "temps_simule_s": flow.t,
        "pas_de_temps": flow.steps,
    }
    practices = best_practices(summary, lay, study)
    return {"x": lay["x"], "y": lay["y"], "solid": lay["solid"], "racks": lay["racks"], "vitesse": speed,
            "pression": p_pa, "temperature": np.where(air, T, Ts), "u": uc, "v": vc,
            "aspiration_A": inlet_a, "aspiration_B": inlet_b, "summary": summary, "warnings": warnings,
            "bonnes_pratiques": practices}


def best_practices(summary: dict, lay: dict, study: dict) -> list[dict]:
    """Lecture des résultats au regard du guide des bonnes pratiques du code de conduite européen
    (JRC, édition 2025) : numéro de pratique, statut (« ok », « à améliorer », « info ») et explication."""
    out = []

    def add(code, title, status, text):
        out.append({"pratique": code, "titre": title, "statut": status, "detail": text})

    add("5.1.1", "Allées chaudes et froides", "ok", "Disposition en allées chaudes et froides modélisée.")
    rci = summary["RCI_HI_pct"]
    if lay["conf"] == "aucun":
        add("5.1.2", "Confinement de l'air chaud ou froid", "à améliorer" if rci < 100 else "info",
            f"Pas de confinement (RCI haut {rci:.0f} %). Compare avec une étude « allée froide » ou « allée chaude ».")
    else:
        add("5.1.2", "Confinement de l'air chaud ou froid", "ok", f"Confinement {lay['conf']} (RCI haut {rci:.0f} %).")
    ratio, rti = lay["ratio"], summary["RTI_pct"]
    if ratio < 1.0:
        add("5.1.12", "Léger excès de soufflage", "à améliorer",
            f"Soufflage à {ratio:.0%} du besoin des serveurs : l'air chaud recircule (RTI {rti:.0f} %).")
    elif ratio > 1.15:
        add("5.1.12", "Léger excès de soufflage", "à améliorer",
            f"Soufflage à {ratio:.0%} du besoin : air froid gaspillé qui contourne les baies (RTI {rti:.0f} %) "
            "et énergie de ventilation perdue.")
    else:
        add("5.1.12", "Léger excès de soufflage", "ok", f"Soufflage à {ratio:.0%} du besoin des serveurs (RTI {rti:.0f} %).")
    margin = ASHRAE_REC[1] - summary["T_aspiration_max_C"]
    if margin > 3.0:
        add("5.3.1", "Relever la température d'admission", "à améliorer",
            f"Aspiration maxi {summary['T_aspiration_max_C']:.1f} °C : marge de {margin:.1f} K sous 27 °C. "
            f"Essayer un soufflage plus chaud d'environ {margin - 2:.0f} K (2 K de marge gardés) réduirait le "
            "travail des groupes froids : à confirmer par une nouvelle étude.")
    else:
        add("5.3.1", "Relever la température d'admission", "ok", "Aspiration déjà proche de la limite recommandée.")
    if lay["P_baie"] >= 30000 and lay["f_liq"] == 0:
        add("5.6.1", "Refroidissement liquide direct", "à améliorer",
            f"{lay['P_baie'] / 1000:.0f} kW par baie refroidis par air seul : étudier le liquide (part liquide > 0).")
    elif lay["f_liq"] > 0:
        add("5.6.1", "Refroidissement liquide direct", "ok",
            f"{lay['f_liq']:.0%} de la puissance évacuée par liquide ({summary['debit_eau_L_min_par_m']:.0f} L/min "
            "par mètre de rangée).")
    add("5.7", "Réutilisation de la chaleur fatale", "info",
        f"Chaleur disponible à environ {summary['T_chaleur_fatale_C']:.0f} °C ; au-dessous de l'usage visé, une pompe "
        "à chaleur peut la relever (pratique 5.7.2).")
    return out


def save_room(res: dict, folder) -> None:
    import json
    from pathlib import Path

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(folder / "resultat_cfd.npz", x=res["x"], y=res["y"], solid=res["solid"],
                        racks=res["racks"], vitesse=res["vitesse"], pression=res["pression"],
                        temperature=res["temperature"], u=res["u"], v=res["v"])
    meta = {"study": res.get("study", {}), "summary": res["summary"], "warnings": res.get("warnings", []),
            "converged": not any("établi" in w for w in res.get("warnings", [])), "kind": "salle",
            "bonnes_pratiques": res.get("bonnes_pratiques", [])}
    (folder / "resultat.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def compare(study: dict, key: str, values, progress=None) -> list[dict]:
    """Même salle, un paramètre qui varie (ex. confinement) : tableau d'indicateurs pour décider."""
    rows = []
    for val in values:
        s = dict(study)
        s[key] = val
        res = run_server_room(s, progress)
        rows.append({key: val, **{k: v for k, v in res["summary"].items() if isinstance(v, float)},
                     "alertes": len(res["warnings"])})
    return rows


# --------------------------------------------------------------------- lignes de courant
def _bilinear(F: np.ndarray, x0: float, y0: float, h: float, px: float, py: float) -> float:
    ny, nx = F.shape
    fx = min(max((px - x0) / h, 0.0), nx - 1.000001)
    fy = min(max((py - y0) / h, 0.0), ny - 1.000001)
    i, j = int(fx), int(fy)
    tx, ty = fx - i, fy - j
    return ((1 - tx) * (1 - ty) * F[j, i] + tx * (1 - ty) * F[j, i + 1]
            + (1 - tx) * ty * F[j + 1, i] + tx * ty * F[j + 1, i + 1])


def streamlines(x: np.ndarray, y: np.ndarray, u: np.ndarray, v: np.ndarray, solid: np.ndarray,
                seeds: list[tuple[float, float]] | None = None, n_seed: int = 14, max_points: int = 1500) -> list:
    """Lignes de courant (Runge-Kutta 2) du champ aux centres des mailles. Renvoie des polylignes (m)."""
    h = float(x[1] - x[0])
    x0, y0 = float(x[0]), float(y[0])
    L, H = float(x[-1]) + h / 2, float(y[-1]) + h / 2
    speed = np.hypot(u, v)
    smax = float(speed.max()) or 1.0
    if seeds is None:
        nsy = max(2, int(n_seed * H / L))
        seeds = [(L * (i + 0.5) / n_seed, H * (j + 0.5) / nsy) for i in range(n_seed) for j in range(nsy)]
    lines = []
    ds = 0.5 * h
    # grille d'occupation (pas « sep ») : une ligne s'arrête en rejoignant une autre ou en se refermant
    sep = max(L, H) / (2.5 * n_seed)
    occ = -np.ones((int(H / sep) + 1, int(L / sep) + 1), dtype=int)
    for k, (sx, sy) in enumerate(seeds):
        if occ[int(sy / sep), int(sx / sep)] >= 0:
            continue
        pts = [(sx, sy)]
        px, py = sx, sy
        own = [(int(sy / sep), int(sx / sep))]
        for _ in range(max_points):
            i, j = int(px / h), int(py / h)
            if not (0 <= i < solid.shape[1] and 0 <= j < solid.shape[0]) or solid[j, i]:
                break
            cell = (int(py / sep), int(px / sep))
            if cell != own[-1]:
                if occ[cell] >= 0 or cell in own[:-3]:
                    break
                own.append(cell)
            a, b = _bilinear(u, x0, y0, h, px, py), _bilinear(v, x0, y0, h, px, py)
            s = math.hypot(a, b)
            if s < 1e-3 * smax:
                break
            mx, my = px + 0.5 * ds * a / s, py + 0.5 * ds * b / s
            a, b = _bilinear(u, x0, y0, h, mx, my), _bilinear(v, x0, y0, h, mx, my)
            s = math.hypot(a, b)
            if s < 1e-3 * smax:
                break
            px, py = px + ds * a / s, py + ds * b / s
            if not (0 <= px <= L and 0 <= py <= H):
                break
            pts.append((px, py))
        if len(pts) > 5:
            for c in own:
                occ[c] = k
            lines.append(np.array(pts))
    return lines
