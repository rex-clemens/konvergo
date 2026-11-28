"""Extension d'exemple : formules de clavettes et une commande.

Pour l'essayer, copie ce dossier dans %APPDATA%\\Konvergo\\plugins\\ puis :
    konvergo plugins
    konvergo formulas show clavettes.pression_matage
    konvergo run clavette 50000 20 6 20
"""

from pathlib import Path

PLUGIN = {
    "id": "exemple-clavettes",
    "name": "Exemple : calcul de clavettes",
    "version": "0.1.0",
    "requires_api": "0.1",
}


def verifier_clavette(session, couple_nmm="50000", d="20", h="6", l="20", p_adm="100"):
    """Pression de matage sur une clavette parallèle, comparée à une pression admissible."""
    p = session.formulas.evaluate(
        "clavettes.pression_matage", T=float(couple_nmm), d=float(d), h=float(h), l=float(l)
    )
    ok = p <= float(p_adm)
    print(f"Pression de matage : {p:.1f} MPa (admissible {p_adm} MPa) → {'OK' if ok else 'NON CONFORME'}")
    return 0 if ok else 1


def register(ctx):
    ctx.add_formulas(Path(__file__).parent / "clavettes.toml")
    ctx.add_command("clavette", verifier_clavette, "Vérifie une clavette au matage : couple(N·mm) d h l [p_adm]")
