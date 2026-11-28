"""Pièce de révolution : tronçons, gorges, perçage axial, filetages.

Convention des tours CN :
- Z est l'axe de la broche ; Z0 est la face finie à droite ; la pièce
  s'étend vers les Z négatifs (vers le mandrin) ;
- X est exprimé en diamètre.

Les tronçons sont listés de droite (Z0) à gauche, avec des diamètres
croissants vers le mandrin (profil « enveloppe » monotone, usinable de droite
à gauche par un outil extérieur). Les formes rentrantes passent par des
fonctions dédiées, chacune avec son outil :
- gorge (outil à gorge, plongées successives) ;
- perçage axial (foret, débourrages) ;
- filetage (outil à fileter, cycle G76).
Les distances des gorges sont mesurées depuis la face Z0, en positif.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from konvergo.tolerances import Tolerance, ToleranceError, shaft_tolerance

Point = tuple[float, float]  # (z, diamètre)


@dataclass
class Section:
    diameter: float
    length: float
    chamfer: float = 0.0  # chanfrein à 45° sur l'arête droite du tronçon
    tolerance: str | None = None  # ex. "h7"

    @classmethod
    def from_dict(cls, d: dict) -> "Section":
        return cls(float(d["diameter"]), float(d["length"]), float(d.get("chamfer", 0.0)), d.get("tolerance") or None)

    def to_dict(self) -> dict:
        out = {"diameter": self.diameter, "length": self.length, "chamfer": self.chamfer}
        if self.tolerance:
            out["tolerance"] = self.tolerance
        return out


@dataclass
class Groove:
    z: float  # distance de la face Z0 au flanc droit de la gorge (mm)
    width: float
    diameter: float  # diamètre de fond

    @classmethod
    def from_dict(cls, d: dict) -> "Groove":
        return cls(float(d["z"]), float(d["width"]), float(d["diameter"]))

    def to_dict(self) -> dict:
        return {"z": self.z, "width": self.width, "diameter": self.diameter}


@dataclass
class AxialHole:
    diameter: float
    depth: float  # profondeur de la partie cylindrique
    tip_angle: float = 118.0  # angle de pointe du foret

    @property
    def tip_length(self) -> float:
        return (self.diameter / 2) / math.tan(math.radians(self.tip_angle / 2))

    @property
    def total_depth(self) -> float:
        return self.depth + self.tip_length

    @classmethod
    def from_dict(cls, d: dict) -> "AxialHole":
        return cls(float(d["diameter"]), float(d["depth"]), float(d.get("tip_angle", 118.0)))

    def to_dict(self) -> dict:
        return {"diameter": self.diameter, "depth": self.depth, "tip_angle": self.tip_angle}

    def radius_at(self, z: float) -> float:
        """Rayon du trou à l'abscisse z (0 hors du trou)."""
        if z > 0 or z < -self.total_depth:
            return 0.0
        if z >= -self.depth:
            return self.diameter / 2
        return (z + self.total_depth) / self.tip_length * self.diameter / 2


@dataclass
class Thread:
    section: int  # numéro du tronçon, à partir de 1 (comme dans le tableau)
    pitch: float  # pas ISO (mm)
    length: float  # longueur filetée depuis l'arête droite du tronçon

    @classmethod
    def from_dict(cls, d: dict) -> "Thread":
        return cls(int(d["section"]), float(d["pitch"]), float(d["length"]))

    def to_dict(self) -> dict:
        return {"section": self.section, "pitch": self.pitch, "length": self.length}

    @property
    def height(self) -> float:
        """Hauteur de filet extérieur ISO métrique : 0,6134·P."""
        return 0.6134 * self.pitch


@dataclass
class Stock:
    diameter: float
    length: float
    face_allowance: float = 1.0  # surépaisseur sur la face droite

    @classmethod
    def from_dict(cls, d: dict) -> "Stock":
        return cls(float(d["diameter"]), float(d["length"]), float(d.get("face_allowance", 1.0)))

    def to_dict(self) -> dict:
        return {"diameter": self.diameter, "length": self.length, "face_allowance": self.face_allowance}


@dataclass
class TurnedPart:
    sections: list[Section] = field(default_factory=list)
    parting_off: bool = True
    grooves: list[Groove] = field(default_factory=list)
    holes: list[AxialHole] = field(default_factory=list)
    threads: list[Thread] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "TurnedPart":
        return cls(
            [Section.from_dict(s) for s in d.get("sections", [])],
            bool(d.get("parting_off", True)),
            [Groove.from_dict(g) for g in d.get("grooves", [])],
            [AxialHole.from_dict(h) for h in d.get("holes", [])],
            [Thread.from_dict(t) for t in d.get("threads", [])],
        )

    def to_dict(self) -> dict:
        out = {"sections": [s.to_dict() for s in self.sections], "parting_off": self.parting_off}
        if self.grooves:
            out["grooves"] = [g.to_dict() for g in self.grooves]
        if self.holes:
            out["holes"] = [h.to_dict() for h in self.holes]
        if self.threads:
            out["threads"] = [t.to_dict() for t in self.threads]
        return out

    @property
    def total_length(self) -> float:
        return sum(s.length for s in self.sections)

    @property
    def max_diameter(self) -> float:
        return max(s.diameter for s in self.sections)

    def section_span(self, index: int) -> tuple[float, float]:
        """(début, fin) du tronçon d'indice 0.. en distance depuis Z0."""
        start = sum(s.length for s in self.sections[:index])
        return start, start + self.sections[index].length

    def section_index_at(self, dist: float) -> int | None:
        for i, s in enumerate(self.sections):
            a, b = self.section_span(i)
            if a <= dist < b:
                return i
        return None

    # --- tolérances ---------------------------------------------------------
    def tolerances(self, iso286: dict) -> list[Tolerance | None]:
        return [shaft_tolerance(s.tolerance, s.diameter, iso286) if s.tolerance else None for s in self.sections]

    def programmed_diameters(self, iso286: dict | None) -> list[float]:
        """Diamètres à programmer : cote moyenne si une tolérance est donnée."""
        if iso286 is None:
            return [s.diameter for s in self.sections]
        return [t.mean if t else s.diameter for s, t in zip(self.sections, self.tolerances(iso286))]

    # --- validation ---------------------------------------------------------
    def validate(self, stock: Stock, min_grip: float = 0.0, parting_width: float = 0.0,
                 iso286: dict | None = None, groove_tool_width: float | None = None) -> list[str]:
        errors: list[str] = []
        if not self.sections:
            return ["La pièce doit avoir au moins un tronçon."]
        prev_d = 0.0
        for i, s in enumerate(self.sections, start=1):
            if s.diameter <= 0 or s.length <= 0:
                errors.append(f"Tronçon {i} : diamètre et longueur doivent être positifs.")
                continue
            if s.chamfer < 0:
                errors.append(f"Tronçon {i} : chanfrein négatif.")
            if s.chamfer >= s.length:
                errors.append(f"Tronçon {i} : le chanfrein ({s.chamfer}) doit être plus court que le tronçon ({s.length}).")
            if s.diameter < prev_d:
                errors.append(
                    f"Tronçon {i} : Ø{s.diameter} est plus petit que le tronçon précédent (Ø{prev_d}). "
                    "Les diamètres doivent croître vers le mandrin ; pour une forme rentrante, utilise une gorge."
                )
            elif s.diameter - 2 * s.chamfer < prev_d - 1e-9:
                errors.append(f"Tronçon {i} : chanfrein {s.chamfer} trop grand pour la hauteur d'épaulement.")
            if s.tolerance and iso286 is not None:
                try:
                    shaft_tolerance(s.tolerance, s.diameter, iso286)
                except ToleranceError as exc:
                    errors.append(f"Tronçon {i} : {exc}")
            prev_d = s.diameter
        if errors:
            return errors

        hole = self.holes[0] if self.holes else None
        if len(self.holes) > 1:
            errors.append("Un seul perçage axial est géré pour l'instant.")
        if hole is not None:
            first = self.sections[0]
            if hole.diameter <= 0 or hole.depth <= 0:
                errors.append("Perçage : diamètre et profondeur doivent être positifs.")
            elif hole.total_depth >= self.total_length - 1:
                errors.append(f"Perçage : profondeur totale {hole.total_depth:.1f} mm (pointe comprise) trop grande pour la pièce.")
            elif first.diameter - 2 * first.chamfer < hole.diameter + 2:
                errors.append("Perçage : il faut au moins 1 mm de paroi sous le chanfrein du premier tronçon.")
            if not 60 <= hole.tip_angle <= 180:
                errors.append("Perçage : angle de pointe entre 60° et 180°.")

        spans: list[tuple[float, float]] = []
        for k, g in enumerate(sorted(self.grooves, key=lambda g: g.z), start=1):
            idx = self.section_index_at(g.z)
            if idx is None or g.width <= 0:
                errors.append(f"Gorge {k} : position {g.z} mm hors de la pièce ou largeur nulle.")
                continue
            a, b = self.section_span(idx)
            s = self.sections[idx]
            if g.z < a + s.chamfer or g.z + g.width > b:
                errors.append(f"Gorge {k} : doit tenir entièrement dans la partie cylindrique du tronçon {idx + 1} "
                              f"(de {a + s.chamfer:g} à {b:g} mm depuis la face).")
            if not 0 < g.diameter < s.diameter:
                errors.append(f"Gorge {k} : le diamètre de fond doit être inférieur à Ø{s.diameter:g}.")
            if hole is not None and g.z < hole.total_depth and g.diameter < hole.diameter + 2:
                errors.append(f"Gorge {k} : paroi trop fine au-dessus du perçage.")
            if groove_tool_width is not None and g.width < groove_tool_width - 1e-9:
                errors.append(f"Gorge {k} : largeur {g.width:g} mm < largeur de l'outil à gorge ({groove_tool_width:g} mm).")
            if spans and g.z <= spans[-1][1]:
                errors.append(f"Gorge {k} : chevauche la gorge précédente.")
            spans.append((g.z, g.z + g.width))

        for k, t in enumerate(self.threads, start=1):
            if not 1 <= t.section <= len(self.sections):
                errors.append(f"Filetage {k} : le tronçon {t.section} n'existe pas.")
                continue
            s = self.sections[t.section - 1]
            if t.pitch <= 0 or t.length <= 0:
                errors.append(f"Filetage {k} : pas et longueur doivent être positifs.")
            elif t.length > s.length - s.chamfer + 1e-9:
                errors.append(f"Filetage {k} : longueur {t.length:g} > partie cylindrique du tronçon ({s.length - s.chamfer:g} mm).")
            elif s.diameter - 2 * t.height <= (hole.diameter + 2 if hole else 0):
                errors.append(f"Filetage {k} : fond de filet trop proche de l'axe ou du perçage.")
            a, _ = self.section_span(t.section - 1)
            for g in self.grooves:
                if a + s.chamfer <= g.z < a + t.length:
                    errors.append(f"Filetage {k} : une gorge coupe la partie filetée.")

        if self.max_diameter > stock.diameter + 1e-9:
            errors.append(f"Le brut (Ø{stock.diameter}) est plus petit que la pièce (Ø{self.max_diameter}).")
        needed = stock.face_allowance + self.total_length + (parting_width if self.parting_off else 0) + min_grip
        if needed > stock.length + 1e-9:
            errors.append(
                f"Brut trop court : il faut {needed:.1f} mm (surépaisseur {stock.face_allowance} + pièce "
                f"{self.total_length:g} + tronçonnage {parting_width if self.parting_off else 0:g} + prise mandrin {min_grip:g})."
            )
        return errors

    # --- géométrie ----------------------------------------------------------
    def outer_profile(self, diameters: list[float] | None = None, grooves: bool = True) -> list[Point]:
        """Contour extérieur de Z0 à -L. Sans les gorges, c'est l'enveloppe usinée en chariotage."""
        ds = diameters or [s.diameter for s in self.sections]
        gs = sorted(self.grooves, key=lambda g: g.z) if grooves else []
        pts: list[Point] = []
        dist = 0.0
        for s, d in zip(self.sections, ds):
            c = s.chamfer
            if c > 0:
                pts.append((-dist, d - 2 * c))
                pts.append((-(dist + c), d))
            else:
                pts.append((-dist, d))
            end = dist + s.length
            for g in gs:
                if dist <= g.z < end:
                    pts += [(-g.z, d), (-g.z, g.diameter), (-(g.z + g.width), g.diameter), (-(g.z + g.width), d)]
            dist = end
            pts.append((-dist, d))
        return pts

    def closed_profile(self, diameters: list[float] | None = None) -> list[Point]:
        """Demi-section fermée (z, diamètre) : sert à la CAO (révolution)."""
        outer = self.outer_profile(diameters)
        L = self.total_length
        if self.holes:
            h = self.holes[0]
            return [(0.0, h.diameter), *outer, (-L, 0.0), (-h.total_depth, 0.0), (-h.depth, h.diameter)]
        return [(0.0, 0.0), *outer, (-L, 0.0)]

    def diameter_at(self, z: float, diameters: list[float] | None = None, grooves: bool = True) -> float:
        """Diamètre du contour à l'abscisse z (le plus petit aux épaulements)."""
        pts = self.outer_profile(diameters, grooves)
        best = math.inf
        for (za, da), (zb, db) in zip(pts, pts[1:]):
            lo, hi = min(za, zb), max(za, zb)
            if lo - 1e-12 <= z <= hi + 1e-12:
                if abs(za - zb) < 1e-12:
                    best = min(best, da, db)
                else:
                    t = (z - za) / (zb - za)
                    best = min(best, da + t * (db - da))
        return best

    def volume_mm3(self) -> float:
        """Volume exact : troncs de cône du contour, moins le perçage (cylindre + cône)."""
        pts = self.outer_profile()
        v = 0.0
        for (za, da), (zb, db) in zip(pts, pts[1:]):
            h = abs(za - zb)
            if h > 0:
                r1, r2 = da / 2, db / 2
                v += math.pi * h * (r1 * r1 + r1 * r2 + r2 * r2) / 3
        for hole in self.holes:
            r = hole.diameter / 2
            v -= math.pi * r * r * hole.depth + math.pi * r * r * hole.tip_length / 3
        return v
