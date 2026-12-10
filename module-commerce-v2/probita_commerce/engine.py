# -*- coding: utf-8 -*-
"""Orchestration : import -> contrôle qualité -> moteurs SR -> synthèse.
Le score de confiance global n'est pas une moyenne inventée : il reflète
le volume de données et la couverture des référentiels, borné par règle."""
from .importer import import_file
from .quality import run_quality
from .rules import ALL_RULES, Context


def run_file(path):
    """Analyse un classeur. Retourne un dictionnaire de synthèse complet."""
    lines, produits, clients, grille, report = import_file(path)
    if report.rejected:
        return {"fichier": report.file_name, "rejet": True,
                "motifs": report.rejection_reasons, "dq": None,
                "signaux": [], "resume": {}}

    run_quality(lines, produits, clients, grille, report)
    valid = [l for l in lines if l.valid]
    ctx = Context(valid, produits, clients, grille)

    signaux, non_analysables = [], []
    for code, fn in ALL_RULES:
        try:
            res = fn(ctx) or []
        except Exception as e:  # une règle ne doit jamais bloquer l'analyse
            res = [{"regle": code, "perimetre": "erreur", "lignes": [], "nb_lignes": 0,
                    "potentiel": None, "confiance": 0,
                    "analyse": "Non analysable — erreur moteur : %s" % e, "detail": ""}]
        for s in res:
            s["regle"] = s.get("regle", code)
            if s.get("analyse", "OK").startswith("Non analysable"):
                non_analysables.append(s)
            else:
                signaux.append(s)

    # résumé : potentiels affichés règle par règle, JAMAIS cumulés (doctrine)
    par_regle = {}
    for s in signaux:
        r = par_regle.setdefault(s["regle"], {"nb": 0, "potentiel_max": 0.0})
        r["nb"] += 1
        if s.get("potentiel") is not None:
            r["potentiel_max"] = round(max(r["potentiel_max"], s["potentiel"]), 2)
    # confiance globale : couverture référentiels × volume
    n = len(valid)
    conf = 0
    if n:
        skus = {l.sku for l in valid}
        couts_ok = sum(1 for s in skus if s in produits and produits[s].cout_dispo)
        rem_ok = sum(1 for l in valid if l.discount_pct is not None)
        conf = min(100, int(100 * (0.5 * n / max(n, 30) + 0.3 * couts_ok / max(len(skus), 1)
                                    + 0.2 * rem_ok / n)))

    return {
        "fichier": report.file_name,
        "rejet": False,
        "motifs": report.rejection_reasons,
        "dq": report.dq,
        "lignes": report.total_lines,
        "lignes_valides": report.valid_lines,
        "exclusions": report.exclusions,
        "signaux": signaux,
        "non_analysables": non_analysables,
        "par_regle": par_regle,
        "confiance_globale": conf,
        "report": report,
        "lines": lines,
        "produits": produits,
        "clients": clients,
        "grille": grille,
    }
