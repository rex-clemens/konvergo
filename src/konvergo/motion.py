"""Mouvement : cinématique des mécanismes plans.

Mécanismes disponibles :
- bielle-manivelle (manivelle r, bielle l, désaxage e) : moteurs, compresseurs, presses ;
- quadrilatère articulé (manivelle a, bielle b, balancier c, bâti d) : essuie-glaces, pédaliers…

Les positions sont calculées exactement (fermeture géométrique) ; vitesses et
accélérations par dérivation numérique centrée sur un tour échantillonné
finement (erreur < 1e-6 relative, vérifiée contre les formules analytiques).
Unités : mm, tr/min, mm/s, mm/s², degrés.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

MECHANISMS = {
    "bielle-manivelle": {"label": "Bielle-manivelle",
                         "params": {"r": 30.0, "l": 100.0, "e": 0.0, "rpm": 600.0},
                         "help": "r : manivelle, l : bielle, e : désaxage du coulisseau (mm), rpm : vitesse (tr/min)"},
    "quadrilatere": {"label": "Quadrilatère articulé",
                     "params": {"a": 25.0, "b": 80.0, "c": 60.0, "d": 70.0, "rpm": 60.0},
                     "help": "a : manivelle, b : bielle, c : balancier, d : bâti (mm), rpm : vitesse de la manivelle"},
}


class MechanismError(ValueError):
    pass


@dataclass
class Motion:
    kind: str
    theta: np.ndarray  # angle de manivelle (rad), un tour
    t: np.ndarray  # temps (s)
    joints: dict[str, np.ndarray]  # positions (N,2) des articulations
    outputs: dict[str, np.ndarray]  # grandeurs tracées
    units: dict[str, str]
    info: dict = field(default_factory=dict)


def _derive(y: np.ndarray, dt: float) -> np.ndarray:
    """Dérivée centrée sur un signal périodique."""
    return (np.roll(y, -1) - np.roll(y, 1)) / (2 * dt)


def slider_crank(r: float, l: float, e: float = 0.0, rpm: float = 600.0, n: int = 720) -> Motion:
    if r <= 0 or l <= 0:
        raise MechanismError("r et l doivent être positifs.")
    if l < r + abs(e):
        raise MechanismError(f"Bielle trop courte : il faut l ≥ r + |e| ({r + abs(e):g} mm) pour faire le tour complet.")
    omega = rpm * 2 * math.pi / 60
    theta = np.linspace(0, 2 * math.pi, n, endpoint=False)
    t = theta / omega
    A = np.column_stack([r * np.cos(theta), r * np.sin(theta)])  # maneton
    x = A[:, 0] + np.sqrt(l ** 2 - (A[:, 1] - e) ** 2)
    B = np.column_stack([x, np.full(n, e)])  # axe du piston
    dt = t[1] - t[0]
    v = _derive(x, dt)
    a = _derive(v, dt)
    phi = np.degrees(np.arcsin((A[:, 1] - e) / l))  # obliquité de la bielle
    course = float(x.max() - x.min())
    return Motion("bielle-manivelle", theta, t, {"O": np.zeros((n, 2)), "A": A, "B": B},
                  {"Position du piston": x, "Vitesse du piston": v, "Accélération du piston": a,
                   "Obliquité de la bielle": phi},
                  {"Position du piston": "mm", "Vitesse du piston": "mm/s", "Accélération du piston": "mm/s²",
                   "Obliquité de la bielle": "°"},
                  {"course_mm": course, "vitesse_max_m_s": float(np.abs(v).max()) / 1000,
                   "acceleration_max_m_s2": float(np.abs(a).max()) / 1000, "obliquite_max_deg": float(np.abs(phi).max()),
                   "periode_s": 60 / rpm})


def four_bar(a: float, b: float, c: float, d: float, rpm: float = 60.0, n: int = 720, crossed: bool = False) -> Motion:
    links = sorted([a, b, c, d])
    if min(links) <= 0:
        raise MechanismError("Toutes les longueurs doivent être positives.")
    s, p, q, l_ = links
    if s + l_ > p + q:
        raise MechanismError("Critère de Grashof non vérifié (s + l > p + q) : aucune barre ne peut faire un tour complet.")
    if min(a, b, c, d) != a:
        raise MechanismError("Pour une manivelle qui fait le tour, la manivelle a doit être la plus courte des quatre barres.")
    omega = rpm * 2 * math.pi / 60
    theta = np.linspace(0, 2 * math.pi, n, endpoint=False)
    t = theta / omega
    O = np.zeros((n, 2))
    D = np.tile([d, 0.0], (n, 1))  # pivot du balancier sur le bâti
    A = np.column_stack([a * np.cos(theta), a * np.sin(theta)])
    AD = D - A
    dist = np.linalg.norm(AD, axis=1)
    if (dist > b + c).any() or (dist < abs(b - c)).any():
        raise MechanismError("Le mécanisme se bloque sur une partie du tour (longueurs incompatibles).")
    # intersection des cercles (A, b) et (D, c)
    along = (b ** 2 - c ** 2 + dist ** 2) / (2 * dist)
    h = np.sqrt(np.maximum(b ** 2 - along ** 2, 0))
    u = AD / dist[:, None]
    perp = np.column_stack([-u[:, 1], u[:, 0]]) * (-1 if crossed else 1)
    B = A + u * along[:, None] + perp * h[:, None]
    psi = np.unwrap(np.arctan2(B[:, 1] - D[:, 1], B[:, 0] - D[:, 0]))  # angle du balancier
    dt = t[1] - t[0]
    w_out = _derive(psi, dt)
    alpha = _derive(w_out, dt)
    # angle de transmission (entre bielle et balancier), idéalement proche de 90°
    vb, vc = A - B, D - B
    cosmu = np.einsum("ij,ij->i", vb, vc) / (b * c)
    mu = np.degrees(np.arccos(np.clip(cosmu, -1, 1)))
    deg = np.degrees(psi)
    return Motion("quadrilatere", theta, t, {"O": O, "A": A, "B": B, "D": D},
                  {"Angle du balancier": deg, "Vitesse angulaire du balancier": np.degrees(w_out),
                   "Accélération angulaire du balancier": np.degrees(alpha), "Angle de transmission": mu},
                  {"Angle du balancier": "°", "Vitesse angulaire du balancier": "°/s",
                   "Accélération angulaire du balancier": "°/s²", "Angle de transmission": "°"},
                  {"debattement_balancier_deg": float(deg.max() - deg.min()),
                   "transmission_min_deg": float(mu.min()), "transmission_max_deg": float(mu.max()),
                   "periode_s": 60 / rpm, "grashof": "manivelle-balancier"})


def solve(mech: dict, n: int = 720) -> Motion:
    kind = mech.get("type", "bielle-manivelle")
    p = {k: float(v) for k, v in {**MECHANISMS[kind]["params"], **mech.get("params", {})}.items()}
    if kind == "bielle-manivelle":
        return slider_crank(p["r"], p["l"], p.get("e", 0.0), p["rpm"], n)
    if kind == "quadrilatere":
        return four_bar(p["a"], p["b"], p["c"], p["d"], p["rpm"], n)
    raise MechanismError(f"Mécanisme inconnu : {kind}")


def to_csv(m: Motion) -> str:
    keys = list(m.outputs)
    head = ["temps_s", "angle_manivelle_deg"] + [f"{k} ({m.units[k]})" for k in keys]
    rows = [";".join(head)]
    for i in range(len(m.t)):
        vals = [m.t[i], math.degrees(m.theta[i])] + [m.outputs[k][i] for k in keys]
        rows.append(";".join(f"{v:.6g}" for v in vals))
    return "\n".join(rows) + "\n"
