"""Vérification indépendante d'un programme de tournage.

Le simulateur relit le *texte* du programme (et non la gamme interne) : il
contrôle donc ce qui partirait réellement vers la machine.

Modèle de matière : pour chaque abscisse z, on mémorise le rayon R(z) de la
matière restante (carte de hauteur 1D, valable pour l'usinage extérieur).
- Un outil de chariotage est modélisé comme un quart de plan : sa pointe en
  (z, r) et son corps du côté des z plus grands et des rayons plus grands.
  Il enlève donc la matière telle que z' ≥ z et r' ≥ r.
- Une lame de tronçonnage de largeur w enlève la matière entre z - w et z.

Contrôles :
- aucun déplacement rapide (G00) ne traverse de la matière ;
- la pièce finie n'est entamée nulle part (pas de « talonnage ») ;
- toute la matière en trop a été enlevée (contour atteint) ;
- la face est dressée et, si demandé, la pièce est séparée.

Limites : la géométrie réelle de la plaquette (angles, rayon de bec) et les
collisions porte-outil / mandrin ne sont pas modélisées.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np

from konvergo.turning.part import Stock, TurnedPart

_WORD = re.compile(r"([A-Z])\s*(-?\d+(?:\.\d*)?|-?\.\d+)")


@dataclass
class SimMove:
    line: int
    rapid: bool
    tool: int
    x0: float
    z0: float
    x1: float
    z1: float


@dataclass
class SimReport:
    ok: bool
    errors: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)
    max_gouge_mm: float = 0.0
    max_leftover_mm: float = 0.0
    moves: int = 0


def parse_program(text: str, home: tuple[float, float]) -> list[SimMove]:
    moves: list[SimMove] = []
    x, z = home
    modal_rapid = True
    tool = 0
    for n, raw in enumerate(text.splitlines(), start=1):
        line = re.sub(r"\(.*?\)", "", raw).strip().upper()
        if not line or line == "%":
            continue
        words = _WORD.findall(line)
        nx, nz = x, z
        has_motion = False
        for letter, value in words:
            if letter == "G":
                g = int(float(value))
                if g == 0:
                    modal_rapid = True
                elif g == 1:
                    modal_rapid = False
                elif g in (2, 3):
                    raise ValueError(f"Ligne {n} : interpolation circulaire non gérée par ce simulateur.")
            elif letter == "T":
                tool = int(value[:2]) if len(value) >= 3 else int(value)
            elif letter == "X":
                nx, has_motion = float(value), True
            elif letter == "Z":
                nz, has_motion = float(value), True
        if has_motion:
            moves.append(SimMove(n, modal_rapid, tool, x, z, nx, nz))
            x, z = nx, nz
    return moves


def simulate(program: str, part: TurnedPart, stock: Stock, diameters: list[float],
             tools_by_position: dict[int, dict], home: tuple[float, float],
             dz: float = 0.02, eps: float = 0.02) -> SimReport:
    rep = SimReport(ok=True)
    try:
        moves = parse_program(program, home)
    except ValueError as exc:
        return SimReport(ok=False, errors=[str(exc)])
    rep.moves = len(moves)

    s = stock.face_allowance
    z_lo = s - stock.length
    z_hi = s + 2.0
    n = int(round((z_hi - z_lo) / dz)) + 1
    zs = z_lo + dz * np.arange(n)
    R = np.where(zs <= s + 1e-9, stock.diameter / 2, 0.0)

    def region(tool: dict | None, zt: float) -> slice:
        if tool and tool.get("kind") == "parting":
            w = float(tool.get("width", 3.0))
            i0 = math.ceil((zt - w - z_lo) / dz - 1e-9)
            i1 = math.floor((zt - z_lo) / dz + 1e-9)
            return slice(max(i0, 0), max(min(i1 + 1, n), 0))
        i0 = math.ceil((zt - z_lo) / dz - 1e-9)
        return slice(min(max(i0, 0), n), n)

    collisions: list[str] = []
    for mv in moves:
        tool = tools_by_position.get(mv.tool)
        dist = math.hypot((mv.x1 - mv.x0) / 2, mv.z1 - mv.z0)
        steps = max(1, math.ceil(dist / dz))
        for k in range(1, steps + 1):
            t = k / steps
            r = (mv.x0 + t * (mv.x1 - mv.x0)) / 2
            zt = mv.z0 + t * (mv.z1 - mv.z0)
            sl = region(tool, zt)
            if sl.start >= sl.stop:
                continue
            if mv.rapid:
                over = float(R[sl].max()) - max(r, 0.0)
                if over > eps:
                    collisions.append(f"Ligne {mv.line} : déplacement rapide dans la matière ({over:.2f} mm).")
                    break
            else:
                np.minimum(R[sl], max(r, 0.0), out=R[sl])

    if collisions:
        rep.errors += collisions[:5]
        if len(collisions) > 5:
            rep.errors.append(f"… et {len(collisions) - 5} autre(s) collision(s).")
    else:
        rep.checks.append("Aucun déplacement rapide dans la matière.")

    # Contour : ni entamé, ni laissé en surépaisseur.
    L = part.total_length
    vertices = [z for z, _ in part.outer_profile(diameters)]
    gouge = leftover = 0.0
    for i in range(n):
        z = float(zs[i])
        if z < -L or z > 0 or any(abs(z - v) < 1.5 * dz for v in vertices):
            continue
        target = part.diameter_at(z, diameters) / 2
        gouge = max(gouge, target - float(R[i]))
        leftover = max(leftover, float(R[i]) - target)
    rep.max_gouge_mm = max(gouge, 0.0)
    rep.max_leftover_mm = max(leftover, 0.0)
    if gouge > eps:
        rep.errors.append(f"La pièce est entamée de {gouge:.3f} mm (au rayon).")
    else:
        rep.checks.append(f"Contour fini non entamé (écart max {rep.max_gouge_mm:.3f} mm).")
    if leftover > eps:
        rep.errors.append(f"Matière restante sur le contour : {leftover:.3f} mm (au rayon).")
    else:
        rep.checks.append(f"Contour atteint partout (matière restante max {rep.max_leftover_mm:.3f} mm).")

    face = R[(zs > dz) & (zs <= s)]
    if face.size and float(face.max()) > eps:
        rep.errors.append("La face n'est pas entièrement dressée.")
    else:
        rep.checks.append("Face dressée.")

    if part.parting_off:
        parting = [t for t in tools_by_position.values() if t.get("kind") == "parting"]
        w = float(parting[0].get("width", 3.0)) if parting else 3.0
        cut = R[(zs > -L - w + dz) & (zs < -L - dz)]
        if cut.size == 0 or float(cut.max()) > eps:
            rep.errors.append("La pièce n'est pas séparée du brut.")
        else:
            rep.checks.append("Pièce séparée du brut.")

    rep.ok = not rep.errors
    return rep
