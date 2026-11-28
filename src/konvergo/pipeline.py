"""Chaîne complète d'un projet : pièce → calculs → CAO → gamme → programme → contrôle.

Chaque calcul régénère entièrement le dossier out/ du projet : ce qui y est
écrit découle toujours de konvergo.json, jamais de modifications manuelles.
"""

from __future__ import annotations

import datetime as _dt
import json
from dataclasses import dataclass, field
from pathlib import Path

from konvergo import __version__
from konvergo.formulas import FormulaError
from konvergo.project import Project, ProjectError
from konvergo.session import Session
from konvergo.turning.planner import Plan, plan_turning
from konvergo.turning.simulate import SimReport, simulate


@dataclass
class CalcResult:
    label: str
    formula_id: str
    inputs: dict[str, float]
    value: float | None
    unit: str
    limit: float | None
    ok: bool
    message: str = ""


@dataclass
class BuildResult:
    plan: Plan
    program: str
    simulation: SimReport
    calculations: list[CalcResult] = field(default_factory=list)
    cad_volume_mm3: float | None = None
    cad_message: str = ""
    files: dict[str, Path] = field(default_factory=dict)
    overrides: list[str] = field(default_factory=list)  # données de base remplacées par l'utilisateur

    @property
    def ok(self) -> bool:
        return self.simulation.ok and all(c.ok for c in self.calculations)


def run_calculations(project: Project, session: Session) -> list[CalcResult]:
    results = []
    for calc in project.calculations:
        try:
            inputs = {k: project.resolve(v) for k, v in calc.inputs.items()}
            formula = session.formulas.get(calc.formula)
            value = formula.evaluate(**inputs)
            ok = calc.limit is None or value <= calc.limit
            msg = "" if ok else f"dépasse la limite {calc.limit:g}"
            results.append(CalcResult(calc.label, calc.formula, inputs, value, formula.result.unit, calc.limit, ok, msg))
        except (FormulaError, ProjectError) as exc:
            results.append(CalcResult(calc.label, calc.formula, {}, None, "", calc.limit, False, str(exc)))
    return results


def build(project: Project, session: Session, write: bool = True, with_cad: bool = True) -> BuildResult:
    plan = plan_turning(project.part, project.stock, project.material, project.machine,
                        session.library, session.formulas, project.quantity)
    post = session.registry.postprocessors.get(project.postprocessor)
    if post is None:
        raise ProjectError(f"Post-processeur inconnu : {project.postprocessor!r} "
                           f"(disponibles : {', '.join(session.registry.postprocessors)})")
    program = post.render(plan, project.program_number, project.name)
    sim = simulate(program, project.part, project.stock, plan.diameters,
                   session.tools_by_position(project.machine), plan.home)
    result = BuildResult(plan, program, sim, run_calculations(project, session))
    result.overrides = [f"formule {f}" for f in session.formulas.overrides] + list(session.library.overrides)
    if result.overrides:
        plan.warnings.append("Données de base remplacées par l'utilisateur : " + ", ".join(result.overrides))

    if not write:
        return result
    out = project.out_dir
    out.mkdir(parents=True, exist_ok=True)

    nc = out / f"O{project.program_number:04d}{post.extension}"
    nc.write_text(program, encoding="ascii", errors="replace")
    result.files["programme"] = nc

    if with_cad:
        from konvergo.cad import cad_available, export_step

        if cad_available():
            step = out / "piece.step"
            # Le modèle CAO porte les cotes nominales ; le programme vise les cotes moyennes.
            result.cad_volume_mm3 = export_step(project.part, step)
            ref = project.part.volume_mm3()
            err = abs(result.cad_volume_mm3 - ref) / ref
            result.cad_message = f"STEP écrit puis relu : volume {result.cad_volume_mm3:.1f} mm³, écart / calcul analytique {err:.1e}."
            result.files["step"] = step
        else:
            result.cad_message = "Export STEP indisponible : installer OCP (pip install konvergo[cad])."

    gamme = out / "gamme.md"
    gamme.write_text(render_gamme_markdown(project, result), encoding="utf-8")
    result.files["gamme"] = gamme

    report = out / "rapport.json"
    report.write_text(json.dumps(report_dict(project, result), indent=2, ensure_ascii=False), encoding="utf-8")
    result.files["rapport"] = report
    return result


def report_dict(project: Project, r: BuildResult) -> dict:
    p = r.plan
    return {
        "konvergo_version": __version__,
        "generated": _dt.datetime.now().isoformat(timespec="seconds"),
        "project": project.name,
        "operations": [
            {"phase": op.phase, "name": op.name, "tool": op.tool_id, "rpm": op.rpm, "feed_mm_rev": op.feed,
             "vc_m_min": round(op.vc, 1), "cut_length_mm": round(op.cut_length, 1),
             "time_min": round(op.time_min, 3), "power_kw": None if op.power_kw is None else round(op.power_kw, 2)}
            for op in p.operations
        ],
        "programmed_diameters": p.diameters,
        "costs": {k: (round(v, 3) if isinstance(v, float) else v) for k, v in p.costs.items()},
        "finish_roughness_rt_um": p.finish_roughness_um,
        "warnings": p.warnings,
        "simulation": {"ok": r.simulation.ok, "errors": r.simulation.errors, "checks": r.simulation.checks},
        "calculations": [c.__dict__ for c in r.calculations],
        "cad": r.cad_message,
        "overrides": r.overrides,
    }


def render_gamme_markdown(project: Project, r: BuildResult) -> str:
    p = r.plan
    c = p.costs
    lines = [
        f"# Gamme d'usinage : {project.name}",
        "",
        f"- Matière : {p.material.get('name', p.material_id)}",
        f"- Brut : Ø{p.stock.diameter:g} × {p.stock.length:g} mm (surépaisseur de face {p.stock.face_allowance:g} mm)",
        f"- Machine : {p.machine.get('name', p.machine_id)}",
        f"- Quantité : {p.quantity}",
        "",
        "| Phase | Opération | Outil | N (tr/min) | f (mm/tr) | Vc (m/min) | Temps (min) |",
        "|---|---|---|---|---|---|---|",
    ]
    for op in p.operations:
        lines.append(f"| {op.phase} | {op.name} | {op.tool_id} | {op.rpm} | {op.feed:g} | {op.vc:.0f} | {op.time_min:.2f} |")
    lines += ["", "## Détails", ""]
    for op in p.operations:
        for note in op.notes:
            lines.append(f"- {op.phase} : {note}")
    lines += [
        "",
        "## Temps et coûts (estimation)",
        "",
        f"- Temps de cycle : {c['cycle_min']:.2f} min (dont {p.tool_changes} changement(s) d'outil)",
        f"- Part de réglage : {c['setup_share_min']:.2f} min par pièce",
        f"- Coût machine : {c['machine_cost']:.2f} € / pièce",
        f"- Matière : {c['stock_mass_kg']:.3f} kg de brut → {c['material_cost']:.2f} € / pièce (pièce finie {c['part_mass_kg']:.3f} kg)",
        f"- **Coût unitaire : {c['unit_cost']:.2f} €** ; série : {c['batch_cost']:.2f} €",
    ]
    if p.warnings:
        lines += ["", "## Points d'attention", ""] + [f"- {w}" for w in p.warnings]
    lines += ["", "## Contrôle du programme (simulation)", ""]
    lines += [f"- OK : {x}" for x in r.simulation.checks] + [f"- **ERREUR** : {x}" for x in r.simulation.errors]
    if r.calculations:
        lines += ["", "## Calculs de bureau d'études", ""]
        for calc in r.calculations:
            val = "—" if calc.value is None else f"{calc.value:.4g} {calc.unit}"
            status = "OK" if calc.ok else f"**NON CONFORME** ({calc.message})"
            lines.append(f"- {calc.label} : {val} → {status}")
    if r.cad_message:
        lines += ["", f"CAO : {r.cad_message}"]
    lines += ["", "_Estimation générée par Konvergo. Les conditions de coupe et le programme doivent être "
              "validés par une personne qualifiée et simulés avant toute mise en machine._", ""]
    return "\n".join(lines)
