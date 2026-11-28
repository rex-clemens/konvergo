import pytest

from konvergo.library import Library
from konvergo.tolerances import ToleranceError, shaft_tolerance

ISO = Library.load(include_user=False).iso286


# Valeurs relevées dans les tables ISO 286-2 (arbres), en mm.
@pytest.mark.parametrize("code, nominal, es, ei", [
    ("h7", 20, 0.0, -0.021),
    ("h6", 25, 0.0, -0.013),
    ("g6", 38, -0.009, -0.025),
    ("f7", 40, -0.025, -0.050),
    ("h7", 30, 0.0, -0.021),      # 30 appartient à la plage 18-30
    ("h7", 30.001, 0.0, -0.025),  # au-dessus de 30 : plage 30-50
    ("js6", 50, 0.008, -0.008),
    ("h11", 100, 0.0, -0.220),
    ("g6", 10, -0.005, -0.014),
])
def test_iso286_reference_values(code, nominal, es, ei):
    t = shaft_tolerance(code, nominal, ISO)
    assert t.es == pytest.approx(es, abs=1e-9)
    assert t.ei == pytest.approx(ei, abs=1e-9)


def test_mean_dimension():
    assert shaft_tolerance("h7", 20, ISO).mean == pytest.approx(19.9895)


@pytest.mark.parametrize("code, nominal", [("k6", 20), ("h4", 20), ("h7", 600), ("h7", 0)])
def test_unsupported_tolerances_are_explicit(code, nominal):
    with pytest.raises(ToleranceError):
        shaft_tolerance(code, nominal, ISO)


def test_it_formula_matches_table_for_18_30():
    """Le facteur i de la bibliothèque de formules redonne IT7 = 21 µm sur 18-30."""
    from konvergo.formulas import FormulaLibrary

    i = FormulaLibrary.default(include_user=False).evaluate("tolerances.facteur_tolerance", D=(18 * 30) ** 0.5)
    assert round(16 * i) == ISO["IT"]["IT7"][4] == 21
