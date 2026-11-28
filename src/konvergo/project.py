"""Projet Konvergo : un dossier qui contient tout, de la pièce au programme.

    mon-projet/
      konvergo.json     définition (texte, lisible, versionnable avec Git)
      out/              résultats régénérés à chaque calcul (STEP, gamme, programme, rapport)

Le format est volontairement du JSON texte : il se compare ligne à ligne,
se versionne avec Git et reste lisible sans Konvergo. Le champ
"format_version" permet de migrer les anciens projets.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from konvergo.model.document import PartModel
from konvergo.turning.part import Stock, TurnedPart

PROJECT_FILE = "konvergo.json"
FORMAT_VERSION = 1
KINDS = {"turning": "Pièce de tournage", "part": "Pièce prismatique (modeleur 3D)"}


class ProjectError(Exception):
    pass


@dataclass
class Calculation:
    """Calcul de bureau d'études relié aux paramètres de la pièce.

    Une entrée peut être un nombre ou une référence, par exemple
    "part.sections[0].diameter" : si la pièce change, le calcul suit.
    """

    label: str
    formula: str
    inputs: dict[str, float | str]
    limit: float | None = None  # valeur à ne pas dépasser (ex. contrainte admissible)

    @classmethod
    def from_dict(cls, d: dict) -> "Calculation":
        return cls(d.get("label", d["formula"]), d["formula"], dict(d["inputs"]), d.get("limit"))

    def to_dict(self) -> dict:
        out = {"label": self.label, "formula": self.formula, "inputs": self.inputs}
        if self.limit is not None:
            out["limit"] = self.limit
        return out


@dataclass
class Project:
    name: str
    material: str
    machine: str
    stock: Stock
    part: TurnedPart
    quantity: int = 1
    postprocessor: str = "iso-fanuc"
    program_number: int = 1
    calculations: list[Calculation] = field(default_factory=list)
    notes: str = ""
    path: Path | None = None
    kind: str = "turning"  # "turning" (pièce de révolution) ou "part" (modeleur par fonctions)
    model: PartModel | None = None
    studies: list[dict] = field(default_factory=list)  # études de simulation (voir konvergo.sim.study)
    mechanisms: list[dict] = field(default_factory=list)  # mécanismes (voir konvergo.motion)

    @property
    def out_dir(self) -> Path:
        if self.path is None:
            raise ProjectError("Projet non enregistré.")
        return self.path / "out"

    @classmethod
    def from_dict(cls, d: dict, path: Path | None = None) -> "Project":
        version = int(d.get("format_version", 1))
        if version > FORMAT_VERSION:
            raise ProjectError(
                f"Ce projet a été créé avec une version plus récente de Konvergo (format {version})."
            )
        kind = d.get("kind", "turning")
        if kind not in KINDS:
            raise ProjectError(f"Type de projet inconnu : {kind!r}")
        try:
            return cls(
                name=d["name"],
                material=d["material"],
                machine=d.get("machine", "tour-2axes-generique"),
                stock=Stock.from_dict(d["stock"]) if "stock" in d else Stock(0.0, 0.0, 0.0),
                part=TurnedPart.from_dict(d.get("part", {"sections": []})),
                quantity=int(d.get("quantity", 1)),
                postprocessor=d.get("postprocessor", "iso-fanuc"),
                program_number=int(d.get("program_number", 1)),
                calculations=[Calculation.from_dict(c) for c in d.get("calculations", [])],
                notes=d.get("notes", ""),
                path=path,
                kind=kind,
                model=PartModel.from_dict(d.get("model", {})) if kind == "part" else None,
                studies=list(d.get("studies", [])),
                mechanisms=list(d.get("mechanisms", [])),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ProjectError(f"Projet invalide : {exc}") from exc

    def to_dict(self) -> dict:
        out = {
            "format_version": FORMAT_VERSION,
            "kind": self.kind,
            "name": self.name,
            "notes": self.notes,
            "material": self.material,
            "machine": self.machine,
            "postprocessor": self.postprocessor,
            "program_number": self.program_number,
            "quantity": self.quantity,
            "stock": self.stock.to_dict(),
            "part": self.part.to_dict(),
            "calculations": [c.to_dict() for c in self.calculations],
        }
        if self.studies:
            out["studies"] = self.studies
        if self.mechanisms:
            out["mechanisms"] = self.mechanisms
        if self.kind == "part":
            out["model"] = (self.model or PartModel()).to_dict()
            del out["part"], out["stock"]
        return out

    @classmethod
    def load(cls, path: Path | str) -> "Project":
        path = Path(path)
        file = path / PROJECT_FILE if path.is_dir() else path
        if not file.exists():
            raise ProjectError(f"Aucun projet trouvé : {file}")
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ProjectError(f"{file} : JSON invalide ({exc})") from exc
        return cls.from_dict(data, file.parent)

    def save(self, path: Path | str | None = None) -> Path:
        if path is not None:
            self.path = Path(path)
        if self.path is None:
            raise ProjectError("Indique un dossier pour enregistrer le projet.")
        self.path.mkdir(parents=True, exist_ok=True)
        file = self.path / PROJECT_FILE
        file.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return file

    # --- références paramétriques -------------------------------------------
    _REF = re.compile(r"^part\.sections\[(\d+)\]\.(diameter|length|chamfer)$|^stock\.(diameter|length)$|^quantity$")

    def resolve(self, value: float | str, context: dict[str, float] | None = None) -> float:
        """Nombre, référence à la pièce, ou grandeur calculée (params.X, volume, masse…)."""
        if isinstance(value, (int, float)):
            return float(value)
        key = str(value).strip()
        if context and key in context:
            return float(context[key])
        if key.startswith("params.") or key in ("volume", "mass"):
            known = ", ".join(sorted(context or {})) or "aucune"
            raise ProjectError(f"Référence {key!r} inconnue (disponibles : {known}).")
        m = self._REF.match(key)
        if not m:
            raise ProjectError(f"Référence non reconnue : {value!r}")
        if m.group(1) is not None:
            idx = int(m.group(1))
            if idx >= len(self.part.sections):
                raise ProjectError(f"{value} : le tronçon {idx} n'existe pas.")
            return float(getattr(self.part.sections[idx], m.group(2)))
        if m.group(3) is not None:
            return float(getattr(self.stock, m.group(3)))
        return float(self.quantity)
