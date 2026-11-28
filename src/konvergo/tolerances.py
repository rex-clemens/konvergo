"""Tolérances ISO 286 sur les arbres (f, g, h, js ; IT5 à IT11 ; D ≤ 500 mm)."""

from __future__ import annotations

import re
from dataclasses import dataclass

_PATTERN = re.compile(r"^(js|f|g|h)(\d{1,2})$")


class ToleranceError(ValueError):
    pass


@dataclass(frozen=True)
class Tolerance:
    code: str
    nominal: float
    es: float  # écart supérieur, mm
    ei: float  # écart inférieur, mm

    @property
    def max(self) -> float:
        return self.nominal + self.es

    @property
    def min(self) -> float:
        return self.nominal + self.ei

    @property
    def mean(self) -> float:
        """Cote moyenne : c'est elle qu'on programme."""
        return self.nominal + (self.es + self.ei) / 2

    def label(self) -> str:
        def fmt(v: float) -> str:
            return "0" if abs(v) < 1e-9 else f"{v:+.3f}"

        return f"Ø{self.nominal:g} {self.code} ({fmt(self.es)} / {fmt(self.ei)})"


def _range_index(nominal: float, upper: list[float]) -> int:
    if nominal <= 0:
        raise ToleranceError("Le diamètre nominal doit être positif.")
    for i, bound in enumerate(upper):
        if nominal <= bound:
            return i
    raise ToleranceError(f"Diamètre {nominal} mm hors du domaine couvert (≤ {upper[-1]} mm).")


def shaft_tolerance(code: str, nominal: float, iso286: dict) -> Tolerance:
    m = _PATTERN.match(code.strip())
    if not m:
        raise ToleranceError(
            f"Tolérance {code!r} non reconnue. Formats acceptés : f, g, h ou js suivis de 5 à 11 (ex. h7)."
        )
    letter, grade = m.group(1), int(m.group(2))
    it_key = f"IT{grade}"
    if it_key not in iso286.get("IT", {}):
        raise ToleranceError(f"Qualité {it_key} non disponible (IT5 à IT11).")
    idx = _range_index(nominal, iso286["upper"])
    it = iso286["IT"][it_key][idx] / 1000.0
    if letter == "js":
        es, ei = it / 2, -it / 2
    else:
        es = iso286["shaft_es"][letter][idx] / 1000.0
        ei = es - it
    return Tolerance(code=code.strip(), nominal=nominal, es=es, ei=ei)
