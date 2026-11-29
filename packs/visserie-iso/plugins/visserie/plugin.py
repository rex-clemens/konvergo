"""Commande « vis » : vérifie une vis ISO en traction (pack Visserie ISO).

    konvergo run vis 10 8.8 20000      → M10 classe 8.8 sous 20 kN
"""

PLUGIN = {"id": "visserie-iso", "name": "Visserie ISO", "version": "1.0.0", "requires_api": "0.1"}


def check_screw(session, d="10", classe="8.8", F="10000"):
    tables = session.library.tables
    pas = tables.get("filetage_iso", {}).get("gros_pas", {})
    classes = tables.get("classes_qualite", {})
    key = f"{float(d):g}"
    if key not in pas:
        print(f"M{key} : pas gros inconnu (diamètres disponibles : {', '.join(pas)}).")
        return 2
    if classe not in classes:
        print(f"Classe {classe} inconnue ({', '.join(classes)}).")
        return 2
    P = pas[key]
    As = session.formulas.evaluate("visserie.section_resistante", d=float(d), P=P)
    sigma = session.formulas.evaluate("visserie.contrainte_vis", F=float(F), As=As)
    re = classes[classe]["Re"]
    s = re / sigma
    verdict = "OK" if s >= 1.5 else "INSUFFISANT (< 1,5)"
    print(f"M{key}x{P:g} classe {classe} : As = {As:.1f} mm², σ = {sigma:.0f} MPa, Re = {re} MPa, "
          f"coefficient de sécurité = {s:.2f} → {verdict}")
    return 0 if s >= 1.5 else 1


def register(ctx):
    ctx.add_command("vis", check_screw, "Vérifie une vis ISO en traction : d classe F(N)")
