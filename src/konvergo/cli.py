"""Ligne de commande de Konvergo.

    konvergo                       lance l'interface graphique
    konvergo gui [projet]          idem, en ouvrant un projet
    konvergo build <projet>        calcule tout et écrit le dossier out/
    konvergo new <dossier>         crée un projet à partir de l'exemple
    konvergo formulas list|show|eval|check
    konvergo plugins               liste les extensions chargées
    konvergo info                  versions et emplacements
    konvergo run <commande> …      exécute une commande fournie par une extension
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from konvergo import API_VERSION, __version__
from konvergo.paths import data_dir, user_dir


def _utf8_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except (ValueError, OSError):
                pass


def _session():
    from konvergo.session import Session

    return Session.create()


def cmd_build(args) -> int:
    from konvergo.pipeline import build
    from konvergo.project import Project
    from konvergo.turning.planner import PlanError

    project = Project.load(args.project)
    if project.kind == "part":
        from konvergo.pipeline import build_part

        r = build_part(project, _session(), write=not args.no_cad)
        print(f"Pièce : {project.name}")
        for st in r.model.log:
            state = "supprimée" if st.suppressed else ("OK" if st.ok else f"ERREUR : {st.message}")
            print(f"  {st.index + 1:>2}. {st.name:<28} {state}")
        for err in r.model.errors:
            print(f"  ! {err}")
        if r.model.shape is not None:
            print(f"  Volume {r.model.volume_mm3:.1f} mm³ ; masse {r.mass_kg:.3f} kg ; brut estimé "
                  f"{' × '.join(f'{v:g}' for v in r.stock_dims)} mm ({r.material_cost:.2f} € de matière)")
        for calc in r.calculations:
            val = "—" if calc.value is None else f"{calc.value:.4g} {calc.unit}"
            print(f"  Preuve : {calc.label} = {val} {'OK' if calc.ok else 'NON CONFORME ' + calc.message}")
        for kind, path in r.files.items():
            print(f"  → {kind} : {path}")
        return 0 if r.ok else 1
    try:
        result = build(project, _session(), with_cad=not args.no_cad)
    except PlanError as exc:
        print("Le projet n'est pas usinable tel quel :")
        for e in exc.errors:
            print(f"  - {e}")
        return 2
    c = result.plan.costs
    print(f"Projet : {project.name}")
    for op in result.plan.operations:
        print(f"  {op.phase:>3} {op.name:<26} {op.tool_id}  N={op.rpm:>5} f={op.feed:<5g} t={op.time_min:6.2f} min")
    print(f"  Cycle {c['cycle_min']:.2f} min ; coût unitaire {c['unit_cost']:.2f} € (série de {project.quantity})")
    for w in result.plan.warnings:
        print(f"  ! {w}")
    for calc in result.calculations:
        val = "—" if calc.value is None else f"{calc.value:.4g} {calc.unit}"
        print(f"  Calcul : {calc.label} = {val} {'OK' if calc.ok else 'NON CONFORME ' + calc.message}")
    print(f"  CAO : {result.cad_message}")
    print("  Simulation : " + ("OK" if result.simulation.ok else "ÉCHEC"))
    for line in result.simulation.checks:
        print(f"    ✓ {line}")
    for line in result.simulation.errors:
        print(f"    ✗ {line}")
    for kind, path in result.files.items():
        print(f"  → {kind} : {path}")
    return 0 if result.ok else 1


def cmd_new(args) -> int:
    src = data_dir() / "examples" / args.example
    if not src.is_dir():
        print(f"Exemple inconnu : {args.example}")
        return 2
    dest = Path(args.folder)
    if dest.exists() and any(dest.iterdir()):
        print(f"{dest} existe déjà et n'est pas vide.")
        return 2
    shutil.copytree(src, dest, dirs_exist_ok=True)
    print(f"Projet créé : {dest}. Lance « konvergo build {dest} ».")
    return 0


def cmd_formulas(args) -> int:
    from konvergo.formulas import FormulaError

    lib = _session().formulas
    if args.action == "list":
        for f in lib.all():
            ins = ", ".join(f"{v.symbol} [{v.unit}]" for v in f.inputs)
            print(f"{f.id:<40} {f.result.symbol} [{f.result.unit}] ← {ins}")
        print(f"{len(lib)} formules ; domaines : {', '.join(lib.domains())}")
        return 0
    if args.action == "check":
        results = lib.check()
        bad = [r for r in results if not r.ok]
        for r in bad:
            print(f"✗ {r.formula_id} {r.inputs} : {r.message}")
        print(f"{len(results) - len(bad)}/{len(results)} cas de test réussis.")
        for err in lib.load_errors:
            print(f"! {err}")
        return 1 if bad else 0
    if not args.id:
        print("Indique l'identifiant de la formule.")
        return 2
    try:
        f = lib.get(args.id)
        if args.action == "show":
            print(f"{f.name} ({f.id})\n  {f.result.symbol} = {f.expression}  [{f.result.unit}]")
            for v in f.inputs:
                print(f"  {v.symbol:<8} {v.unit:<10} {v.description}")
            if f.description:
                print(f"  {f.description}")
            print(f"  Référence : {f.reference}\n  Source : {f.source}")
            return 0
        values = {}
        for pair in args.values:
            key, _, val = pair.partition("=")
            values[key.strip()] = float(val.replace(",", "."))
        print(f"{f.result.symbol} = {f.evaluate(**values):.6g} {f.result.unit}")
        return 0
    except (FormulaError, ValueError) as exc:
        print(f"Erreur : {exc}")
        return 2


def cmd_plugins(args) -> int:
    session = _session()
    for p in session.registry.plugins:
        state = "chargée" if p.loaded else f"DÉSACTIVÉE ({p.error})"
        print(f"{p.id:<24} {p.version:<8} {state}  [{p.source}]")
    print("Post-processeurs : " + ", ".join(session.registry.postprocessors))
    if session.registry.commands:
        print("Commandes : " + ", ".join(session.registry.commands))
    return 0


def cmd_run(args) -> int:
    session = _session()
    cmd = session.registry.commands.get(args.name)
    if cmd is None:
        print(f"Commande inconnue : {args.name}. Disponibles : {', '.join(session.registry.commands) or 'aucune'}")
        return 2
    result = cmd.func(session, *args.args)
    return int(result or 0)


def cmd_info(args) -> int:
    from konvergo.cad import cad_available

    print(f"Konvergo {__version__} (API d'extensions {API_VERSION})")
    print(f"Python {sys.version.split()[0]} ; CAO (OpenCASCADE) : {'oui' if cad_available() else 'non'}")
    try:
        import PySide6

        print(f"Interface Qt : PySide6 {PySide6.__version__}")
    except ImportError:
        print("Interface Qt : non installée")
    print(f"Données intégrées : {data_dir()}")
    print(f"Dossier utilisateur : {user_dir()}")
    return 0


def cmd_sim(args) -> int:
    from konvergo.pipeline import run_project_study
    from konvergo.project import Project
    from konvergo.sim.study import StudyError, save_result

    project = Project.load(args.project)
    if not project.studies:
        print("Aucune étude dans ce projet (atelier Simulation de l'interface).")
        return 2
    session = _session()
    code = 0
    for i, st in enumerate(project.studies):
        print(f"Étude : {st.get('name', i + 1)} ({st.get('type')})")
        try:
            res = run_project_study(project, session, i, lambda m: print(f"  {m}"))
        except (StudyError, ValueError) as exc:
            print(f"  ERREUR : {exc}")
            code = 1
            continue
        if isinstance(res, dict):  # étude fluide ou salle
            from konvergo.cfd import save_cfd
            from konvergo.room import save_room

            for key, val in res["summary"].items():
                print(f"  {key} = {val}")
            for w in res.get("warnings", []):
                print(f"  ! {w}")
            if project.path is not None:
                saver = save_room if st.get("type") == "salle" else save_cfd
                saver(res, project.out_dir / "simulation" / f"etude-{i + 1}")
            continue
        for key, val in res.summary.items():
            if key not in ("convergence", "maillage"):
                print(f"  {key} = {val}")
        for w in res.warnings:
            print(f"  ! {w}")
        if project.path is not None:
            out = save_result(res, project.out_dir / "simulation" / f"etude-{i + 1}")
            print(f"  → {out}")
    return code


def cmd_sim_worker(args) -> int:
    from konvergo.sim.worker import run_job

    return run_job(Path(args.job))


def cmd_packs(args) -> int:
    from konvergo import packs

    try:
        if args.action == "list":
            items = packs.installed()
            for p in items:
                state = "activé" if p.enabled else "désactivé"
                print(f"{p.id:<22} {p.version:<8} {state:<10} {p.name} — {', '.join(p.provides)}")
            if not items:
                print("Aucun pack installé.")
            print(f"Dossier : {packs.packs_dir()}")
        elif args.action == "available":
            installed = {p.id: p.version for p in packs.installed()}
            for p in packs.catalog():
                mark = f"installé ({installed[p.id]})" if p.id in installed else "disponible"
                print(f"{p.id:<22} {p.version:<8} {p.size_mb:>6.1f} Mo  {mark:<16} {p.name}")
        elif args.action == "install":
            src = Path(args.target)
            if src.exists():
                info = packs.install_file(src, args.sha256)
            else:
                entry = next((p for p in packs.catalog() if p.id == args.target), None)
                if entry is None:
                    print(f"« {args.target} » n'est ni un fichier .kvpack ni un pack du catalogue.")
                    return 2
                info = packs.download(entry, lambda n: print(f"\r  {n / 1e6:.1f} Mo", end="", flush=True))
                print()
            print(f"Pack installé : {info.name} {info.version}")
        elif args.action == "remove":
            packs.uninstall(args.target)
            print(f"Pack « {args.target} » désinstallé.")
        elif args.action in ("enable", "disable"):
            packs.set_enabled(args.target, args.action == "enable")
            print(f"Pack « {args.target} » {'activé' if args.action == 'enable' else 'désactivé'}.")
        elif args.action == "build":
            out, sha = packs.build(Path(args.target), Path(args.out))
            print(f"{out}\nSHA-256 : {sha}\nTaille : {out.stat().st_size / 1e6:.2f} Mo")
        return 0
    except packs.PackError as exc:
        print(f"Erreur : {exc}")
        return 2


def cmd_archive(args) -> int:
    from konvergo import archive

    try:
        if args.action == "pack":
            out = archive.pack_project(Path(args.target), Path(args.out) if args.out else None, args.results)
            print(f"Archive écrite : {out} ({out.stat().st_size / 1024:.0f} Ko)")
        elif args.action == "inspect":
            c = archive.inspect(Path(args.target))
            if c.kind == "projet":
                print(f"Projet « {c.project_name} »" + (f" (dans {c.root})" if c.root else ""))
            else:
                print(f"{len(c.cad_files)} fichier(s) CAO")
                for n in c.cad_files:
                    print(f"  {n}")
        else:  # open
            dest = Path(args.out or Path(args.target).stem)
            c = archive.inspect(Path(args.target))
            if c.kind == "projet":
                print(f"Projet extrait dans {archive.extract_project(Path(args.target), dest)}")
            else:
                for f in archive.extract_cad(Path(args.target), dest):
                    print(f"  {f}")
    except archive.ArchiveError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1
    return 0


def cmd_gui(args) -> int:
    from konvergo.gui.app import main as gui_main

    return gui_main([args.project] if getattr(args, "project", None) else [])


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="konvergo", description="Konvergo : de l'idée à la fabrication.")
    p.add_argument("--version", action="version", version=f"Konvergo {__version__}")
    sub = p.add_subparsers(dest="command")

    g = sub.add_parser("gui", help="interface graphique")
    g.add_argument("project", nargs="?")
    g.set_defaults(func=cmd_gui)

    b = sub.add_parser("build", help="calcule un projet")
    b.add_argument("project")
    b.add_argument("--no-cad", action="store_true", help="ne pas générer le STEP")
    b.set_defaults(func=cmd_build)

    n = sub.add_parser("new", help="nouveau projet à partir d'un exemple")
    n.add_argument("folder")
    n.add_argument("--example", default="arbre-etage")
    n.set_defaults(func=cmd_new)

    f = sub.add_parser("formulas", help="bibliothèque de formules")
    f.add_argument("action", choices=["list", "show", "eval", "check"])
    f.add_argument("id", nargs="?")
    f.add_argument("values", nargs="*", help="valeurs : Vc=200 D=40")
    f.set_defaults(func=cmd_formulas)

    sub.add_parser("plugins", help="extensions chargées").set_defaults(func=cmd_plugins)
    sub.add_parser("info", help="versions et emplacements").set_defaults(func=cmd_info)

    pk = sub.add_parser("packs", help="packs optionnels : list, available, install, remove, enable, disable, build")
    pk.add_argument("action", choices=["list", "available", "install", "remove", "enable", "disable", "build"])
    pk.add_argument("target", nargs="?", default="")
    pk.add_argument("--sha256", default=None, help="empreinte attendue (installation depuis un fichier)")
    pk.add_argument("--out", default="dist/packs", help="dossier de sortie (build)")
    pk.set_defaults(func=cmd_packs)

    ar = sub.add_parser("archive", help="archives : pack (projet -> .kvz), inspect, open (extraire)")
    ar.add_argument("action", choices=["pack", "inspect", "open"])
    ar.add_argument("target", help="dossier de projet (pack) ou archive (inspect, open)")
    ar.add_argument("-o", "--out", help="archive à écrire (pack) ou dossier de destination (open)")
    ar.add_argument("--results", action="store_true", help="inclure le dossier out/ (pack)")
    ar.set_defaults(func=cmd_archive)

    sm = sub.add_parser("sim", help="calcule les études de simulation d'un projet")
    sm.add_argument("project")
    sm.set_defaults(func=cmd_sim)
    sw = sub.add_parser("sim-worker", help=argparse.SUPPRESS)
    sw.add_argument("job")
    sw.set_defaults(func=cmd_sim_worker)

    r = sub.add_parser("run", help="commande fournie par une extension")
    r.add_argument("name")
    r.add_argument("args", nargs="*")
    r.set_defaults(func=cmd_run)
    return p


def main(argv: list[str] | None = None) -> int:
    _utf8_console()
    args = build_parser().parse_args(argv)
    if not getattr(args, "command", None):
        return cmd_gui(argparse.Namespace(project=None))
    try:
        return args.func(args)
    except Exception as exc:  # message lisible plutôt qu'une trace brute
        from konvergo.library import LibraryError
        from konvergo.project import ProjectError

        if isinstance(exc, (ProjectError, LibraryError)):
            print(f"Erreur : {exc}")
            return 2
        raise
