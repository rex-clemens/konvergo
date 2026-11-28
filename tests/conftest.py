import pytest

from konvergo.session import Session


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Chaque test a son propre dossier utilisateur vide."""
    monkeypatch.setenv("KONVERGO_HOME", str(tmp_path / "home"))
    return tmp_path / "home"


@pytest.fixture
def session():
    return Session.create(include_user=False)
