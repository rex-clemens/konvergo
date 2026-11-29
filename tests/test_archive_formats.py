"""Import multi-format (STEP, IGES, BREP, STL) et archives (.kvz, .zip de fichiers CAO)."""

import zipfile
from pathlib import Path

import pytest

pytest.importorskip("OCP")

from konvergo import archive  # noqa: E402
from konvergo.cad import read_cad, volume  # noqa: E402
from konvergo.cli import main  # noqa: E402
from konvergo.project import Project  # noqa: E402

BOX = (40.0, 30.0, 20.0)
V_BOX = 40 * 30 * 20


def _box():
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox

    return BRepPrimAPI_MakeBox(*BOX).Shape()


def _write(shape, path: Path) -> Path:
    suffix = path.suffix.lower()
    if suffix in (".step", ".stp"):
        from konvergo.cad import write_step

        write_step(shape, path)
    elif suffix in (".iges", ".igs"):
        from OCP.IGESControl import IGESControl_Writer

        w = IGESControl_Writer("MM", 1)
        w.AddShape(shape)
        w.ComputeModel()
        assert w.Write(str(path))
    elif suffix == ".brep":
        from OCP.BRepTools import BRepTools

        assert BRepTools.Write_s(shape, str(path))
    elif suffix == ".stl":
        from OCP.BRepMesh import BRepMesh_IncrementalMesh
        from OCP.StlAPI import StlAPI_Writer

        BRepMesh_IncrementalMesh(shape, 0.1)
        w = StlAPI_Writer()
        w.ASCIIMode = False
        assert w.Write(shape, str(path))
    return path


@pytest.mark.parametrize("suffix", [".step", ".iges", ".brep", ".stl"])
def test_read_cad_formats_give_the_same_solid(tmp_path, suffix):
    shape = read_cad(_write(_box(), tmp_path / f"bloc{suffix}"))
    assert volume(shape) == pytest.approx(V_BOX, rel=1e-3)


def test_read_cad_rejects_unknown_format(tmp_path):
    f = tmp_path / "piece.dwg"
    f.write_bytes(b"x")
    with pytest.raises(OSError, match="non pris en charge"):
        read_cad(f)


def _part_project(tmp_path: Path, cad: Path) -> Path:
    d = tmp_path / "projet"
    (d / "imports").mkdir(parents=True)
    (d / "imports" / cad.name).write_bytes(cad.read_bytes())
    import json

    (d / "konvergo.json").write_text(json.dumps({
        "format_version": 1, "kind": "part", "name": "Bloc importé", "material": "S235",
        "machine": "tour-2axes-generique", "model": {"params": {}, "features": [
            {"type": "import_step", "name": "Import", "params": {"file": f"imports/{cad.name}"}}]}}),
        encoding="utf-8")
    (d / "out").mkdir()
    (d / "out" / "resultat.txt").write_text("calcul", encoding="utf-8")
    return d


def test_project_archive_roundtrip_is_deterministic(tmp_path, session):
    from konvergo.pipeline import build_part

    d = _part_project(tmp_path, _write(_box(), tmp_path / "bloc.igs"))
    a1 = archive.pack_project(d, tmp_path / "a1.kvz")
    a2 = archive.pack_project(d, tmp_path / "a2.kvz")
    assert a1.read_bytes() == a2.read_bytes()
    names = zipfile.ZipFile(a1).namelist()
    assert "konvergo.json" in names and "imports/bloc.igs" in names
    assert not any(n.startswith("out/") for n in names)  # résultats exclus par défaut
    assert "out/resultat.txt" in zipfile.ZipFile(archive.pack_project(d, tmp_path / "r.kvz", True)).namelist()

    content = archive.inspect(a1)
    assert content.kind == "projet" and content.project_name == "Bloc importé"
    dest = archive.extract_project(a1, tmp_path / "recu")
    res = build_part(Project.load(dest), session)
    assert res.model.volume_mm3 == pytest.approx(V_BOX, rel=1e-3)
    with pytest.raises(archive.ArchiveError, match="pas vide"):
        archive.extract_project(a1, dest)


def test_project_in_subfolder_of_zip(tmp_path):
    d = _part_project(tmp_path, _write(_box(), tmp_path / "bloc.step"))
    z = tmp_path / "envoi.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for f in d.rglob("*"):
            if f.is_file():
                zf.write(f, "dossier/projet/" + f.relative_to(d).as_posix())
    assert archive.inspect(z).root == "dossier/projet/"
    dest = archive.extract_project(z, tmp_path / "x")
    assert (dest / "konvergo.json").exists() and (dest / "imports" / "bloc.step").exists()


def test_cad_zip_extracts_only_cad_files(tmp_path):
    z = tmp_path / "fournisseur.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.write(_write(_box(), tmp_path / "a.stp"), "pieces/a.stp")
        zf.write(_write(_box(), tmp_path / "b.stl"), "pieces/b.stl")
        zf.writestr("lisezmoi.txt", "bonjour")
        zf.writestr("__MACOSX/pieces/._a.stp", "meta")
    c = archive.inspect(z)
    assert c.kind == "cao" and sorted(c.cad_files) == ["pieces/a.stp", "pieces/b.stl"]
    files = archive.extract_cad(z, tmp_path / "ext")
    assert len(files) == 2 and all(volume(read_cad(f)) == pytest.approx(V_BOX, rel=1e-3) for f in files)


@pytest.mark.parametrize("evil", ["../evil.step", "/abs/evil.step", "C:/evil.step", "a/../../evil.step"])
def test_dangerous_paths_are_refused(tmp_path, evil):
    z = tmp_path / "piege.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr(evil, "x")
    with pytest.raises(archive.ArchiveError, match="dangereux"):
        archive.extract_cad(z, tmp_path / "ext")
    assert not (tmp_path / "evil.step").exists()


def test_not_a_zip(tmp_path):
    f = tmp_path / "faux.kvz"
    f.write_text("pas un zip")
    with pytest.raises(archive.ArchiveError, match="zip valide"):
        archive.inspect(f)


def test_cli_archive(tmp_path, capsys):
    d = _part_project(tmp_path, _write(_box(), tmp_path / "bloc.brep"))
    out = tmp_path / "p.kvz"
    assert main(["archive", "pack", str(d), "-o", str(out)]) == 0
    assert main(["archive", "inspect", str(out)]) == 0
    assert "Bloc importé" in capsys.readouterr().out
    assert main(["archive", "open", str(out), "-o", str(tmp_path / "ouvert")]) == 0
    assert (tmp_path / "ouvert" / "konvergo.json").exists()
