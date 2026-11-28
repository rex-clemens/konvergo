"""Vérification indépendante d'un programme de tournage.

Le simulateur relit le *texte* du programme (et non la gamme interne) : il
contrôle donc ce qui partirait réellement vers la machine.

Modèle de matière : pour chaque abscisse z, la matière restante est un anneau
entre le rayon intérieur Rin(z) (alésage, 0 si plein) et le rayon extérieur R(z).
- Outil extérieur (chariotage, finition) : quart de plan, pointe en (z, r),
  corps vers les z et les rayons plus grands → enlève z' ≥ z, r' ≥ r.
- Lame (tronçonnage, gorge) de largeur w : enlève entre z - w et z, r' ≥ r.
- Foret sur l'axe (X0) : cône de pointe puis cylindre de rayon d/2 vers les z
  plus grands → fait grandir Rin.
- Cycle G76 (filetage) : non simulé géométriquement, signalé.

Contrôles : aucun rapide dans la matière ; contour extérieur ni entamé ni
laissé en surépaisseur (gorges comprises) ; perçage à la bonne cote ; face
dressée ; pièce séparée.

Limites : géométrie réelle des plaquettes (angles, rayon de bec), collisions
porte-outil / mandrin et filet non modélisés.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np

from konvergo.turning.part import Stock, TurnedPart

_WORD = re.compile(r"([A-Z])\s*(-?\d+(?:\.\d*)?|-?\.\d+)")
_BLADES = ("parting", "grooving")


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
    notes: list[str] = field(default_factory=list)
    max_gouge_mm: float = 0.0
    max_leftover_mm: float = 0.0
    moves: int = 0


def parse_program(text: str, home: tuple[float, float]) -> tuple[list[SimMove], list[int]]:
    """Mouvements G00/G01 et numéros de ligne des cycles G76 (ignorés géométriquement)."""
    moves: list[SimMove] = []
    cycles: list[int] = []
    x, z = home
    modal_rapid = True
    tool = 0
    for n, raw in enumerate(text.splitlines(), start=1):
        line = re.sub(r"\(.*?\)", "", raw).strip().upper()
        if not line or line == "%":
            continue
        words = _WORD.findall(line)
        if any(l == "G" and int(float(v)) == 76 for l, v in words):
            cycles.append(n)  # l'outil revient à son point de départ en fin de cycle
            continue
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
    return moves, cycles


def simulate(program: str, part: TurnedPart, stock: Stock, diameters: list[float],
             tools_by_position: dict[int, dict], home: tuple[float, float],
             dz: float = 0.02, eps: float = 0.02) -> SimReport:
    rep = SimReport(ok=True)
    try:
        moves, cycles = parse_program(program, home)
    except ValueError as exc:
        return SimReport(ok=False, errors=[str(exc)])
    rep.moves = len(moves)
    if cycles:
        rep.notes.append(f"{len(cycles) // 2 or 1} cycle(s) de filetage G76 non simulé(s) géométriquement.")

    s = stock.face_allowance
    z_lo = s - stock.length
    z_hi = s + 2.0
    n = int(round((z_hi - z_lo) / dz)) + 1
    zs = z_lo + dz * np.arange(n)
    R = np.where(zs <= s + 1e-9, stock.diameter / 2, 0.0)
    Rin = np.zeros(n)

    def idx_ge(z: float) -> int:
        return min(max(math.ceil((z - z_lo) / dz - 1e-9), 0), n)

    collisions: list[str] = []
    for mv in moves:
        tool = tools_by_position.get(mv.tool) or {}
        kind = tool.get("kind", "turning")
        dist = math.hypot((mv.x1 - mv.x0) / 2, mv.z1 - mv.z0)
        steps = max(1, math.ceil(dist / dz))
        for k in range(1, steps + 1):
            t = k / steps
            r = max((mv.x0 + t * (mv.x1 - mv.x0)) / 2, 0.0)
            zt = mv.z0 + t * (mv.z1 - mv.z0)
            if kind == "drill":
                i0 = idx_ge(zt)
                if i0 >= n:
                    continue
                d = float(tool.get("diameter", 0.0))
                half = math.radians(float(tool.get("tip_angle", 118.0)) / 2)
                r_drill = np.minimum(d / 2, (zs[i0:] - zt) * math.tan(half))
                solid = R[i0:] > Rin[i0:] + eps
                if mv.rapid:
                    over = (r_drill - Rin[i0:])[solid]
                    if over.size and float(over.max()) > eps:
                        collisions.append(f"Ligne {mv.line} : déplacement rapide du foret dans la matière ({float(over.max()):.2f} mm).")
                        break
                else:
                    np.maximum(Rin[i0:], r_drill, out=Rin[i0:])
                continue
            if kind in _BLADES:
                w = float(tool.get("width", 3.0))
                i0 = idx_ge(zt - w)
                i1 = min(math.floor((zt - z_lo) / dz + 1e-9) + 1, n)
            else:
                i0, i1 = idx_ge(zt), n
            if i0 >= i1:
                continue
            sl = slice(i0, i1)
            if mv.rapid:
                solid = R[sl] > Rin[sl] + eps
                if solid.any():
                    over = float(R[sl][solid].max()) - r
                    if over > eps:
                        collisions.append(f"Ligne {mv.line} : déplacement rapide dans la matière ({over:.2f} mm).")
                        break
            else:
                np.minimum(R[sl], r, out=R[sl])

    if collisions:
        rep.errors += collisions[:5]
        if len(collisions) > 5:
            rep.errors.append(f"… et {len(collisions) - 5} autre(s) collision(s).")
    else:
        rep.checks.append("Aucun déplacement rapide dans la matière.")

    # Contour extérieur : ni entamé, ni laissé en surépaisseur.
    L = part.total_length
    vertices = [z for z, _ in part.outer_profile(diameters)]
    hole = part.holes[0] if part.holes else None
    if hole:
        vertices += [-hole.depth, -hole.total_depth]
    near_vertex = np.zeros(n, dtype=bool)
    for v in vertices:
        near_vertex |= np.abs(zs - v) < 1.5 * dz
    gouge = leftover = 0.0
    in_gouge = in_left = 0.0
    for i in range(n):
        z = float(zs[i])
        if z < -L or z > 0 or near_vertex[i]:
            continue
        target = part.diameter_at(z, diameters) / 2
        gouge = max(gouge, target - float(R[i]))
        leftover = max(leftover, float(R[i]) - target)
        if hole:
            rt = hole.radius_at(z)
            in_gouge = max(in_gouge, float(Rin[i]) - rt)
            in_left = max(in_left, rt - float(Rin[i]))
    rep.max_gouge_mm = max(gouge, in_gouge, 0.0)
    rep.max_leftover_mm = max(leftover, in_left, 0.0)
    if gouge > eps:
        rep.errors.append(f"La pièce est entamée de {gouge:.3f} mm (au rayon).")
    else:
        rep.checks.append(f"Contour fini non entamé (écart max {max(gouge, 0):.3f} mm).")
    if leftover > eps:
        rep.errors.append(f"Matière restante sur le contour : {leftover:.3f} mm (au rayon).")
    else:
        what = "gorges comprises" if part.grooves else "matière restante"
        rep.checks.append(f"Contour atteint partout ({what}, écart max {max(leftover, 0):.3f} mm).")
    if hole:
        if in_gouge > eps:
            rep.errors.append(f"Perçage trop grand ou trop profond de {in_gouge:.3f} mm.")
        elif in_left > eps:
            rep.errors.append(f"Perçage incomplet : il manque {in_left:.3f} mm.")
        else:
            rep.checks.append(f"Perçage Ø{hole.diameter:g} conforme (profondeur et pointe).")
        beyond = Rin[(zs < -hole.total_depth - 2 * dz) & (zs >= -L)]
        if beyond.size and float(beyond.max()) > eps:
            rep.errors.append("Le foret est allé au-delà de la profondeur prévue.")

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
