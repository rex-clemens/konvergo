"""Reconstruction d'une pièce : on rejoue les fonctions dans l'ordre.

Une fonction en erreur est signalée et ignorée ; les suivantes s'appliquent au
dernier corps valide (comme dans les modeleurs du commerce).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from konvergo.model.document import ParamError, PartModel
from konvergo.model.features import FEATURE_TYPES, BuildContext, FeatureError, bounding_box, resolve_params


@dataclass
class FeatureStatus:
    index: int
    name: str
    ok: bool
    message: str = ""
    suppressed: bool = False


@dataclass
class ModelResult:
    shape: Any = None
    params: dict[str, float] = field(default_factory=dict)
    log: list[FeatureStatus] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    volume_mm3: float = 0.0
    bbox: tuple | None = None

    @property
    def ok(self) -> bool:
        return self.shape is not None and not self.errors and all(s.ok for s in self.log)


def build_model(model: PartModel, base_dir: Path | None = None) -> ModelResult:
    from konvergo.cad import is_valid, volume

    res = ModelResult()
    try:
        res.params = model.evaluate_params()
    except ParamError as exc:
        res.errors.append(str(exc))
        return res
    ctx = BuildContext(res.params, base_dir)
    body = None
    for i, feat in enumerate(model.features):
        if feat.suppressed:
            res.log.append(FeatureStatus(i, feat.name, True, "supprimée temporairement", suppressed=True))
            continue
        ftype = FEATURE_TYPES.get(feat.type)
        if ftype is None:
            res.log.append(FeatureStatus(i, feat.name, False, f"type inconnu « {feat.type} »"))
            continue
        try:
            values = resolve_params(ftype, feat.params, res.params)
            new_body = ftype.build(ctx, body, values)
            if new_body is None or not is_valid(new_body):
                raise FeatureError("le résultat n'est pas un solide valide")
            body = new_body
            res.log.append(FeatureStatus(i, feat.name, True))
        except FeatureError as exc:
            res.log.append(FeatureStatus(i, feat.name, False, str(exc)))
        except Exception as exc:  # erreur du noyau : on la signale sans tout arrêter
            res.log.append(FeatureStatus(i, feat.name, False, f"{type(exc).__name__}: {exc}"))
    res.shape = body
    if body is not None:
        res.volume_mm3 = volume(body)
        res.bbox = bounding_box(body)
    return res
