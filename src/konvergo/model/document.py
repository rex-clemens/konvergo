"""Document de pièce : table de paramètres + suite ordonnée de fonctions.

    {
      "params": {"L": "120", "l": "80", "e": "L / 10"},
      "features": [
        {"type": "box", "name": "Semelle", "params": {"length": "L", "width": "l", "height": "e"}},
        {"type": "hole", "name": "Trous de fixation", "params": {...}}
      ]
    }

Chaque valeur numérique d'une fonction peut être un nombre ou une expression
qui utilise les paramètres (évaluée par le moteur de formules sécurisé).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from konvergo.formulas.engine import CONSTANTS, FUNCTIONS, FormulaError, compile_expression


class ParamError(Exception):
    pass


@dataclass
class Feature:
    type: str
    name: str
    params: dict[str, Any] = field(default_factory=dict)
    suppressed: bool = False

    @classmethod
    def from_dict(cls, d: dict) -> "Feature":
        return cls(d["type"], d.get("name", d["type"]), dict(d.get("params", {})), bool(d.get("suppressed", False)))

    def to_dict(self) -> dict:
        out = {"type": self.type, "name": self.name, "params": self.params}
        if self.suppressed:
            out["suppressed"] = True
        return out


@dataclass
class PartModel:
    params: dict[str, str] = field(default_factory=dict)
    features: list[Feature] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "PartModel":
        return cls({str(k): str(v) for k, v in d.get("params", {}).items()},
                   [Feature.from_dict(f) for f in d.get("features", [])])

    def to_dict(self) -> dict:
        return {"params": dict(self.params), "features": [f.to_dict() for f in self.features]}

    def evaluate_params(self) -> dict[str, float]:
        """Évalue les paramètres dans l'ordre : un paramètre peut utiliser les précédents."""
        values: dict[str, float] = {}
        for name, expr in self.params.items():
            if not name.isidentifier():
                raise ParamError(f"Paramètre « {name} » : nom invalide (lettres, chiffres, _).")
            try:
                values[name] = evaluate(expr, values)
            except (FormulaError, ParamError) as exc:
                raise ParamError(f"Paramètre « {name} » : {exc}") from exc
        return values


def evaluate(value: Any, env: dict[str, float]) -> float:
    """Nombre, ou expression utilisant les paramètres (ex. « L/2 + 5 »)."""
    if isinstance(value, bool):
        raise ParamError("valeur booléenne inattendue")
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", ".") if _looks_numeric(str(value)) else str(value).strip()
    if not text:
        raise ParamError("valeur vide")
    try:
        return float(text)
    except ValueError:
        pass
    code = compile_expression(text, set(env))
    try:
        return float(eval(code, {"__builtins__": {}}, {**CONSTANTS, **FUNCTIONS, **env}))  # noqa: S307 (AST vérifié)
    except ZeroDivisionError as exc:
        raise ParamError(f"division par zéro dans « {text} »") from exc


def _looks_numeric(text: str) -> bool:
    t = text.strip()
    return t.count(",") == 1 and t.replace(",", "").replace("-", "").replace(".", "").isdigit()
