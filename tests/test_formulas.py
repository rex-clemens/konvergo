import pytest

from konvergo.formulas import FormulaError, FormulaLibrary
from konvergo.formulas.engine import compile_expression


def test_builtin_formulas_pass_their_own_test_cases():
    lib = FormulaLibrary.default(include_user=False)
    results = lib.check()
    assert len(lib) >= 15
    assert results, "chaque formule doit déclarer au moins un cas de test"
    failed = [r for r in results if not r.ok]
    assert not failed, failed


def test_every_builtin_formula_has_a_test_and_reference():
    for f in FormulaLibrary.default(include_user=False).all():
        assert f.tests, f"{f.id} sans cas de test"
        assert f.reference, f"{f.id} sans référence"


@pytest.mark.parametrize("expr", [
    "__import__('os')", "D.real", "(1).__class__", "open('x')", "'texte'", "[D]", "D[0]",
    "lambda: 1", "sqrt(x=D)", "inconnu * 2",
])
def test_dangerous_or_invalid_expressions_are_refused(expr):
    with pytest.raises(FormulaError):
        compile_expression(expr, {"D"})


def test_missing_and_extra_inputs_are_reported():
    lib = FormulaLibrary.default(include_user=False)
    with pytest.raises(FormulaError, match="manquante"):
        lib.evaluate("usinage.vitesse_rotation", Vc=200)
    with pytest.raises(FormulaError, match="inattendu"):
        lib.evaluate("usinage.vitesse_rotation", Vc=200, D=40, X=1)
    with pytest.raises(FormulaError, match="division"):
        lib.evaluate("usinage.vitesse_rotation", Vc=200, D=0)


def test_user_formulas_extend_and_override_explicitly(isolated_home):
    folder = isolated_home / "formulas"
    folder.mkdir(parents=True)
    (folder / "perso.toml").write_text(
        'domain = "perso"\n'
        '[[formula]]\nid = "perso.double"\nname = "Double"\nexpression = "2 * a"\n'
        'result = { symbol = "y" }\ninputs = [{ symbol = "a" }]\n'
        '[[formula]]\nid = "usinage.vitesse_avance"\noverride = true\nname = "Avance corrigée"\n'
        'expression = "f * N * 1"\nresult = { symbol = "Vf", unit = "mm/min" }\n'
        'inputs = [{ symbol = "f" }, { symbol = "N" }]\n',
        encoding="utf-8",
    )
    lib = FormulaLibrary.default()
    assert lib.evaluate("perso.double", a=3) == 6
    assert lib.overrides == ["usinage.vitesse_avance"]


def test_silent_override_is_refused(tmp_path):
    lib = FormulaLibrary.default(include_user=False)
    f = tmp_path / "dup.toml"
    f.write_text('[[formula]]\nid = "usinage.vitesse_avance"\nexpression = "1"\nresult = { symbol = "y" }\n',
                 encoding="utf-8")
    with pytest.raises(FormulaError, match="override"):
        lib.load_file(f)


def test_broken_user_file_does_not_prevent_startup(isolated_home):
    folder = isolated_home / "formulas"
    folder.mkdir(parents=True)
    (folder / "casse.toml").write_text("ceci n'est pas du TOML [[[", encoding="utf-8")
    lib = FormulaLibrary.default()
    assert len(lib) > 0
    assert lib.load_errors
