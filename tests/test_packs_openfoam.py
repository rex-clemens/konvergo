"""Système de packs et connecteur OpenFOAM."""

import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pytest

from konvergo import packs

ROOT = Path(__file__).resolve().parents[1]


def _zip(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, text in files.items():
            zf.writestr(name, text)
    return buf.getvalue()


def test_build_is_reproducible_and_installs(tmp_path, isolated_home):
    out1, sha1 = packs.build(ROOT / "packs" / "visserie-iso", tmp_path / "a")
    out2, sha2 = packs.build(ROOT / "packs" / "visserie-iso", tmp_path / "b")
    assert sha1 == sha2  # même source → même empreinte (catalogue vérifiable)
    info = packs.install_file(out1, sha1)
    assert info.id == "visserie-iso" and [p.id for p in packs.installed()] == ["visserie-iso"]


def test_pack_content_is_loaded_by_konvergo(tmp_path, isolated_home):
    from konvergo.session import Session

    for pid in ("visserie-iso", "materiaux-en"):
        packs.install_file(packs.build(ROOT / "packs" / pid, tmp_path)[0])
    s = Session.create()
    assert s.formulas.evaluate("visserie.section_resistante", d=10, P=1.5) == pytest.approx(57.99, rel=1e-3)
    assert "42CrMo4" in s.library.materials and "S355" in s.library.materials
    assert s.library.tables["filetage_iso"]["gros_pas"]["10"] == 1.5
    assert "vis" in s.registry.commands
    assert all(r.ok for r in s.formulas.check())
    packs.set_enabled("visserie-iso", False)  # désactivé : plus chargé
    s2 = Session.create()
    assert "visserie.section_resistante" not in s2.formulas and "vis" not in s2.registry.commands
    packs.uninstall("materiaux-en")
    assert "42CrMo4" not in Session.create().library.materials


def test_bad_packs_are_refused(isolated_home):
    manifest = 'id = "x"\nname = "X"\nversion = "1"\n'
    with pytest.raises(packs.PackError, match="interdit"):
        packs.install_bytes(_zip({"pack.toml": manifest, "../../evil.txt": "x"}))
    with pytest.raises(packs.PackError, match="SHA-256"):
        packs.install_bytes(_zip({"pack.toml": manifest}), expected_sha256="0" * 64)
    with pytest.raises(packs.PackError, match="API"):
        packs.install_bytes(_zip({"pack.toml": manifest + 'requires_api = "9.0"\n'}))
    with pytest.raises(packs.PackError, match="pack.toml"):
        packs.install_bytes(_zip({"autre.txt": "x"}))
    with pytest.raises(packs.PackError, match="ZIP"):
        packs.install_bytes(b"pas un zip")
    with pytest.raises(packs.PackError, match="HTTPS"):
        packs.download(packs.PackInfo("x", "X", "1", url="http://exemple.org/x.kvpack", sha256="a"))


def test_catalog_entries_match_built_packs(tmp_path):
    cat = {p.id: p for p in packs.catalog()}
    assert {"materiaux-en", "visserie-iso", "openfoam"} <= set(cat)
    for pid, entry in cat.items():
        _, sha = packs.build(ROOT / "packs" / pid, tmp_path)
        assert entry.sha256 == sha, f"catalogue périmé pour {pid} : reconstruire et republier le pack"
        assert entry.url.startswith("https://")


# ---------------------------------------------------------------- OpenFOAM
@pytest.fixture(scope="module")
def shape():
    from konvergo.cad import cad_available

    if not cad_available():
        pytest.skip("OCP non installé")
    from konvergo.model import Feature, PartModel
    from konvergo.model.build import build_model

    return build_model(PartModel({}, [Feature("box", "B", {"length": "40", "width": "20", "height": "10"})])).shape


def test_openfoam_case_is_complete(shape, tmp_path):
    from konvergo.openfoam import write_case

    ref = write_case(shape, {"fluid": "air", "velocity": 3.0, "iterations": 200}, tmp_path / "cas")
    for rel in ("0/U", "0/p", "0/k", "0/omega", "0/nut", "system/blockMeshDict", "system/snappyHexMeshDict",
                "system/controlDict", "system/fvSchemes", "system/fvSolution", "system/surfaceFeaturesDict",
                "constant/momentumTransport", "constant/physicalProperties", "constant/geometry/part.stl", "Allrun"):
        assert (tmp_path / "cas" / rel).exists(), rel
    ctrl = (tmp_path / "cas/system/controlDict").read_text()
    assert "forceCoeffs" in ctrl and "endTime         200;" in ctrl
    assert ref["Aref"] == pytest.approx(0.020 * 0.010, rel=1e-3)  # section frontale 20 × 10 mm en m²
    stl = (tmp_path / "cas/constant/geometry/part.stl").read_text()
    assert stl.startswith("solid part")
    coords = np.array([[float(x) for x in l.split()[1:]] for l in stl.splitlines() if l.strip().startswith("vertex")])
    assert np.ptp(coords[:, 0]) == pytest.approx(0.040, rel=1e-6)  # STL en mètres
    assert b"\r\n" not in (tmp_path / "cas/Allrun").read_bytes()  # fins de ligne Unix pour bash


def test_openfoam_results_are_parsed(tmp_path):
    from konvergo.openfoam import read_force_coeffs, read_plane, summarize, wsl_path

    fc = tmp_path / "postProcessing/forceCoeffs/0"
    fc.mkdir(parents=True)
    (fc / "forceCoeffs.dat").write_text("# Force coefficients\n# Time Cm Cd Cl Cl(f) Cl(r)\n1 0.01 1.30 0.02 0 0\n"
                                        "2 0.01 1.21 0.01 0 0\n")
    assert read_force_coeffs(tmp_path)["Cd"] == pytest.approx(1.21)
    pl = tmp_path / "postProcessing/midPlane/200"
    pl.mkdir(parents=True)
    (pl / "U_midPlane.raw").write_text("# x y z U_x U_y U_z\n0.1 0 0.005 3 4 0\n0.2 0 0.005 1 0 0\n")
    pts, speed = read_plane(tmp_path)
    assert pts[0, 0] == pytest.approx(100.0) and speed.tolist() == pytest.approx([5.0, 1.0])
    s = summarize(tmp_path, {"rho": 1.2, "U": 2.0, "Aref": 0.01, "Re": 1e4, "fluid": "air"})
    assert s["trainee_N"] == pytest.approx(1.21 * 0.5 * 1.2 * 4 * 0.01)
    assert wsl_path(Path("C:/Users/x/cas")) == "/mnt/c/Users/x/cas"


def test_worker_writes_case_when_openfoam_is_missing(shape, tmp_path, monkeypatch):
    from konvergo import openfoam
    from konvergo.cad import write_step
    from konvergo.sim.worker import run_job

    monkeypatch.setattr(openfoam, "detect_runtime", lambda: None)
    write_step(shape, tmp_path / "p.step")
    job = {"step": str(tmp_path / "p.step"), "out": str(tmp_path / "out"), "material": {},
           "study": {"type": "openfoam", "fluid": "eau", "velocity": 0.5}}
    (tmp_path / "job.json").write_text(json.dumps(job), encoding="utf-8")
    assert run_job(tmp_path / "job.json") == 0
    meta = json.loads((tmp_path / "out/resultat.json").read_text(encoding="utf-8"))
    assert "OpenFOAM n'est pas installé" in meta["warnings"][0]
    assert (tmp_path / "out/cas-openfoam/Allrun").exists()
