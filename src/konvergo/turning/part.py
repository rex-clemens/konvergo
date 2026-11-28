"""Pièce de révolution définie par tronçons (arbre étagé).

Convention des tours CN :
- Z est l'axe de la broche ; Z0 est la face finie à droite ; la pièce
  s'étend vers les Z négatifs (vers le mandrin) ;
- X est exprimé en diamètre.

Les tronçons sont listés de droite (Z0) à gauche. Dans cette première
version, les diamètres doivent être croissants vers le mandrin (profil
« monotone ») : c'est le cas d'une première opération d'arbre étagé, usinable
par un outil extérieur qui travaille de droite à gauche. Les gorges, les
profils rentrants et la reprise en seconde phase viendront plus tard.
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
        return cls(
            diameter=float(d["diameter"]),
            length=float(d["length"]),
            chamfer=float(d.get("chamfer", 0.0)),
            tolerance=(d.get("tolerance") or None),
        )

    def to_dict(self) -> dict:
        out = {"diameter": self.diameter, "length": self.length, "chamfer": self.chamfer}
        if self.tolerance:
            out["tolerance"] = self.tolerance
        return out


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

    @classmethod
    def from_dict(cls, d: dict) -> "TurnedPart":
        return cls([Section.from_dict(s) for s in d["sections"]], bool(d.get("parting_off", True)))

    def to_dict(self) -> dict:
        return {"sections": [s.to_dict() for s in self.sections], "parting_off": self.parting_off}

    @property
    def total_length(self) -> float:
        return sum(s.length for s in self.sections)

    @property
    def max_diameter(self) -> float:
        return max(s.diameter for s in self.sections)

    # --- tolérances ---------------------------------------------------------
    def tolerances(self, iso286: dict) -> list[Tolerance | None]:
        out: list[Tolerance | None] = []
        for s in self.sections:
            out.append(shaft_tolerance(s.tolerance, s.diameter, iso286) if s.tolerance else None)
        return out

    def programmed_diameters(self, iso286: dict | None) -> list[float]:
        """Diamètres à programmer : cote moyenne si une tolérance est donnée."""
        if iso286 is None:
            return [s.diameter for s in self.sections]
        return [t.mean if t else s.diameter for s, t in zip(self.sections, self.tolerances(iso286))]

    # --- validation ---------------------------------------------------------
    def validate(self, stock: Stock, min_grip: float = 0.0, parting_width: float = 0.0,
                 iso286: dict | None = None) -> list[str]:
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
                    "Cette version n'usine que des diamètres croissants vers le mandrin."
                )
            elif s.diameter - 2 * s.chamfer < prev_d - 1e-9:
                errors.append(f"Tronçon {i} : chanfrein {s.chamfer} trop grand pour la hauteur d'épaulement.")
            if s.tolerance and iso286 is not None:
                try:
                    shaft_tolerance(s.tolerance, s.diameter, iso286)
                except ToleranceError as exc:
                    errors.append(f"Tronçon {i} : {exc}")
            prev_d = s.diameter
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
    def outer_profile(self, diameters: list[float] | None = None) -> list[Point]:
        """Contour extérieur de Z0 à -L, sans les portions sur l'axe."""
        ds = diameters or [s.diameter for s in self.sections]
        pts: list[Point] = []
        z = 0.0
        for s, d in zip(self.sections, ds):
            c = s.chamfer
            if c > 0:
                pts.append((z, d - 2 * c))
                pts.append((z - c, d))
            else:
                pts.append((z, d))
            z -= s.length
            pts.append((z, d))
        return pts

    def closed_profile(self, diameters: list[float] | None = None) -> list[Point]:
        """Profil fermé (demi-section) : axe → contour → axe. Sert à la CAO."""
        outer = self.outer_profile(diameters)
        return [(0.0, 0.0), *outer, (outer[-1][0], 0.0)]

    def diameter_at(self, z: float, diameters: list[float] | None = None) -> float:
        """Diamètre du contour à l'abscisse z (le plus petit aux épaulements)."""
        pts = self.outer_profile(diameters)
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
        """Volume exact par somme de troncs de cône (contrôle de la CAO)."""
        pts = self.outer_profile()
        v = 0.0
        for (za, da), (zb, db) in zip(pts, pts[1:]):
            h = abs(za - zb)
            if h > 0:
                r1, r2 = da / 2, db / 2
                v += math.pi * h * (r1 * r1 + r1 * r2 + r2 * r2) / 3
        return v
