"""Bibliothèque de formules métier, éditable et extensible.

Une formule est décrite dans un fichier TOML (voir data/formulas/*.toml) :
symboles d'entrée avec unités, expression, référence bibliographique et cas
de test. L'expression est évaluée par un interpréteur restreint : seuls les
nombres, les variables déclarées, les opérateurs arithmétiques et une liste
blanche de fonctions mathématiques sont acceptés. Aucun accès aux attributs,
aux imports ou aux fichiers n'est possible depuis une formule.

Les unités sont déclarées et affichées, mais pas encore converties
automatiquement : chaque formule précise les unités qu'elle attend.
"""

from __future__ import annotations

import ast
import math
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class FormulaError(Exception):
    pass


def _cbrt(x: float) -> float:
    return math.copysign(abs(x) ** (1.0 / 3.0), x)


FUNCTIONS: dict[str, Any] = {
    "sqrt": math.sqrt,
    "cbrt": _cbrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "atan2": math.atan2,
    "exp": math.exp,
    "log": math.log,
    "log10": math.log10,
    "radians": math.radians,
    "degrees": math.degrees,
    "ceil": math.ceil,
    "floor": math.floor,
    "abs": abs,
    "min": min,
    "max": max,
}
CONSTANTS: dict[str, float] = {"pi": math.pi, "e": math.e}

_ALLOWED_NODES = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Constant,
    ast.Name,
    ast.Load,
    ast.Call,
    ast.IfExp,
    ast.Compare,
    ast.BoolOp,
    ast.operator,
    ast.unaryop,
    ast.cmpop,
    ast.boolop,
)


def compile_expression(expression: str, symbols: set[str]):
    """Vérifie l'expression puis la compile. Lève FormulaError si refusée."""
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError as exc:
        raise FormulaError(f"Syntaxe invalide : {expression!r} ({exc.msg})") from exc
    known = symbols | FUNCTIONS.keys() | CONSTANTS.keys()
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_NODES):
            raise FormulaError(
                f"Élément non autorisé dans une formule : {type(node).__name__}"
            )
        if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float)):
            raise FormulaError("Seules les constantes numériques sont autorisées.")
        if isinstance(node, ast.Name) and node.id not in known:
            raise FormulaError(f"Symbole inconnu : {node.id!r}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS:
                raise FormulaError("Appel de fonction non autorisé.")
            if node.keywords:
                raise FormulaError("Arguments nommés non autorisés.")
    return compile(tree, "<formule>", "eval")


@dataclass
class Variable:
    symbol: str
    unit: str = ""
    description: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> "Variable":
        return cls(
            symbol=str(data["symbol"]),
            unit=str(data.get("unit", "")),
            description=str(data.get("description", "")),
        )


@dataclass
class Formula:
    id: str
    name: str
    expression: str
    result: Variable
    inputs: list[Variable]
    domain: str = ""
    description: str = ""
    reference: str = ""
    source: str = ""
    builtin: bool = False
    tests: list[dict] = field(default_factory=list)
    _code: Any = field(default=None, repr=False)

    def __post_init__(self) -> None:
        self._code = compile_expression(self.expression, {v.symbol for v in self.inputs})

    @property
    def symbols(self) -> list[str]:
        return [v.symbol for v in self.inputs]

    def evaluate(self, **values: float) -> float:
        missing = [s for s in self.symbols if s not in values]
        if missing:
            raise FormulaError(f"{self.id} : valeur(s) manquante(s) : {', '.join(missing)}")
        extra = [k for k in values if k not in self.symbols]
        if extra:
            raise FormulaError(f"{self.id} : symbole(s) inattendu(s) : {', '.join(extra)}")
        env = {**CONSTANTS, **FUNCTIONS, **{k: float(v) for k, v in values.items()}}
        try:
            result = eval(self._code, {"__builtins__": {}}, env)  # noqa: S307 (AST vérifié)
        except ZeroDivisionError as exc:
            raise FormulaError(f"{self.id} : division par zéro") from exc
        except (ValueError, OverflowError) as exc:
            raise FormulaError(f"{self.id} : calcul impossible ({exc})") from exc
        return float(result)

    @classmethod
    def from_dict(cls, data: dict, domain: str, source: str, builtin: bool) -> "Formula":
        try:
            return cls(
                id=str(data["id"]),
                name=str(data.get("name", data["id"])),
                expression=str(data["expression"]),
                result=Variable.from_dict(data["result"]),
                inputs=[Variable.from_dict(v) for v in data.get("inputs", [])],
                domain=str(data.get("domain", domain)),
                description=str(data.get("description", "")),
                reference=str(data.get("reference", "")),
                source=source,
                builtin=builtin,
                tests=list(data.get("test", [])),
            )
        except KeyError as exc:
            raise FormulaError(f"{source} : champ obligatoire absent {exc}") from exc


@dataclass
class CheckResult:
    formula_id: str
    inputs: dict
    expected: float
    obtained: float | None
    ok: bool
    message: str = ""


class FormulaLibrary:
    """Ensemble des formules disponibles (intégrées + utilisateur + extensions)."""

    def __init__(self) -> None:
        self._formulas: dict[str, Formula] = {}
        self.overrides: list[str] = []
        self.load_errors: list[str] = []

    # --- chargement -----------------------------------------------------
    def load_file(self, path: Path, builtin: bool = False) -> int:
        path = Path(path)
        with path.open("rb") as fh:
            data = tomllib.load(fh)
        domain = str(data.get("domain", path.stem))
        count = 0
        for raw in data.get("formula", []):
            formula = Formula.from_dict(raw, domain, str(path), builtin)
            self.add(formula, override=bool(raw.get("override", False)))
            count += 1
        return count

    def load_dir(self, directory: Path, builtin: bool = False, strict: bool = True) -> int:
        directory = Path(directory)
        if not directory.is_dir():
            return 0
        total = 0
        for path in sorted(directory.glob("*.toml")):
            try:
                total += self.load_file(path, builtin=builtin)
            except (FormulaError, tomllib.TOMLDecodeError, OSError) as exc:
                if strict:
                    raise
                self.load_errors.append(f"{path} : {exc}")
        return total

    def add(self, formula: Formula, override: bool = False) -> None:
        existing = self._formulas.get(formula.id)
        if existing is not None:
            if not override:
                raise FormulaError(
                    f"La formule {formula.id!r} existe déjà ({existing.source}). "
                    "Ajoute override = true pour la remplacer volontairement."
                )
            self.overrides.append(formula.id)
        self._formulas[formula.id] = formula

    @classmethod
    def default(cls, include_user: bool = True) -> "FormulaLibrary":
        from konvergo.paths import data_dir, user_dir

        lib = cls()
        lib.load_dir(data_dir() / "formulas", builtin=True)
        if include_user:
            from konvergo.packs import content_dirs

            for folder in content_dirs("formulas"):  # formules apportées par les packs
                lib.load_dir(folder, builtin=False, strict=False)
            # Une formule utilisateur cassée ne doit pas empêcher l'application de démarrer.
            lib.load_dir(user_dir() / "formulas", builtin=False, strict=False)
        return lib

    # --- accès ----------------------------------------------------------
    def __contains__(self, formula_id: str) -> bool:
        return formula_id in self._formulas

    def __len__(self) -> int:
        return len(self._formulas)

    def get(self, formula_id: str) -> Formula:
        try:
            return self._formulas[formula_id]
        except KeyError as exc:
            raise FormulaError(f"Formule inconnue : {formula_id!r}") from exc

    def all(self) -> list[Formula]:
        return sorted(self._formulas.values(), key=lambda f: f.id)

    def domains(self) -> list[str]:
        return sorted({f.domain for f in self._formulas.values()})

    def evaluate(self, formula_id: str, **values: float) -> float:
        return self.get(formula_id).evaluate(**values)

    # --- validation -----------------------------------------------------
    def check(self) -> list[CheckResult]:
        """Exécute les cas de test déclarés dans chaque formule."""
        results: list[CheckResult] = []
        for formula in self.all():
            for case in formula.tests:
                inputs = dict(case.get("inputs", {}))
                expected = float(case["expected"])
                rel_tol = float(case.get("tolerance", 1e-3))
                try:
                    obtained = formula.evaluate(**inputs)
                    ok = math.isclose(obtained, expected, rel_tol=rel_tol, abs_tol=1e-12)
                    msg = "" if ok else f"attendu {expected}, obtenu {obtained:.6g}"
                except FormulaError as exc:
                    obtained, ok, msg = None, False, str(exc)
                results.append(CheckResult(formula.id, inputs, expected, obtained, ok, msg))
        return results
