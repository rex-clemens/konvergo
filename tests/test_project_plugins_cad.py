import json
import shutil
from pathlib import Path

import pytest

from konvergo.cad import cad_available
from konvergo.cli import main as cli_main
from konvergo.paths import data_dir
from konvergo.pipeline import build
from konvergo.plugins import api_compatible
from konvergo.project import Project, ProjectError
from konvergo.session import Session

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = data_dir() / "examples" / "arbre-etage"


@pytest.fixture
def project(tmp_path):
    dest = tmp_path / "projet"
    shutil.copytree(EXAMPLE, dest)
    return Project.load(dest)


def test_project_roundtrip(project, tmp_path):
    project.save(tmp_path / "copie")
    again = Project.load(tmp_path / "copie")
    assert again.to_dict() == project.to_dict()


def test_parametric_reference_follows_the_part(project, session):
    r1 = build(project, session, write=False)
    project.part.sections[0].diameter = 18
    project.part.sections[0].tolerance = None
    r2 = build(project, session, write=False)
    assert r1.calculations[0].inputs["d"] == 20
    assert r2.calculations[0].inputs["d"] == 18
    assert r2.calculations[0].value > r1.calculations[0].value


def test_bad_reference_is_reported_not_crashing(project, session):
    project.calculations[0].inputs["d"] = "part.sections[9].diameter"
    r = build(project, session, write=False)
    assert not r.calculations[0].ok
    assert "n'existe pas" in r.calculations[0].message


def test_newer_format_is_refused(tmp_path):
    (tmp_path / "konvergo.json").write_text(json.dumps({"format_version": 99}), encoding="utf-8")
    with pytest.raises(ProjectError, match="plus récente"):
        Project.load(tmp_path)


@pytest.mark.skipif(not cad_available(), reason="OCP non installé")
def test_full_build_writes_step_with_exact_volume(project, session):
    r = build(project, session)
    assert r.ok
    for key in ("programme", "step", "gamme", "rapport"):
        assert r.files[key].exists()
    assert r.cad_volume_mm3 == pytest.approx(project.part.volume_mm3(), rel=1e-9)
    report = json.loads(r.files["rapport"].read_text(encoding="utf-8"))
    assert report["simulation"]["ok"] is True
    assert r.files["programme"].read_text(encoding="ascii").isascii()


def test_example_plugin_loads_and_runs(session, capsys):
    s = Session.create(include_user=False, extra_plugin_dirs=[ROOT / "examples" / "plugins"])
    loaded = {p.id: p for p in s.registry.plugins}
    assert loaded["exemple-clavettes"].loaded
    assert s.formulas.evaluate("clavettes.pression_matage", T=50000, d=20, h=6, l=20) == pytest.approx(83.3333, rel=1e-4)
    assert s.registry.commands["clavette"].func(s, "50000", "20", "6", "20") == 0


def test_broken_or_incompatible_plugins_are_isolated(tmp_path):
    (tmp_path / "casse").mkdir()
    (tmp_path / "casse" / "plugin.py").write_text("raise RuntimeError('boum')", encoding="utf-8")
    (tmp_path / "vieux").mkdir()
    (tmp_path / "vieux" / "plugin.py").write_text(
        "PLUGIN = {'id': 'vieux', 'requires_api': '9.0'}\ndef register(ctx): pass\n", encoding="utf-8")
    (tmp_path / "plante").mkdir()
    (tmp_path / "plante" / "plugin.py").write_text(
        "PLUGIN = {'id': 'plante'}\ndef register(ctx): 1/0\n", encoding="utf-8")
    s = Session.create(include_user=False, extra_plugin_dirs=[tmp_path])
    status = {p.source.split("\\")[-2] if "plugin.py" in p.source else p.id: p for p in s.registry.plugins}
    assert status["konvergo-core"].loaded
    assert not any(p.loaded for p in s.registry.plugins if p.id != "konvergo-core")
    assert "iso-fanuc" in s.registry.postprocessors


def test_api_compatibility_rules():
    assert api_compatible("0.1", "0.1")
    assert not api_compatible("0.1", "0.2")
    assert api_compatible("1.0", "1.3")
    assert not api_compatible("1.4", "1.3")
    assert not api_compatible("2.0", "1.9")


def test_cli_build_and_formula_check(project, capsys):
    assert cli_main(["formulas", "check"]) == 0
    assert cli_main(["build", str(project.path), "--no-cad"]) == 0
    out = capsys.readouterr().out
    assert "Simulation : OK" in out


@pytest.mark.skipif(not cad_available(), reason="OCP non installé")
def test_display_mesh_is_closed_outward_and_close_to_exact_volume(project):
    import numpy as np

    from konvergo.cad import tessellate, turned_solid

    verts, tris, edges = tessellate(turned_solid(project.part), deflection=0.03)
    a, b, c = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
    vol = np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6  # > 0 si les faces regardent vers l'extérieur
    assert vol == pytest.approx(project.part.volume_mm3(), rel=0.01)
    assert len(edges) > 0
