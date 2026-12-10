# -*- coding: utf-8 -*-
"""Tests du module Commerce sur les 5 jeux de recette.
Vérifie : rejet total du Jeu 5, DQ attendus par jeu, détection des signaux
volontaires du Jeu 1. Lancé par :  python test_recette.py"""
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from probita_commerce.engine import run_file  # noqa: E402

JEUX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jeux_test")

EXPECTED = {
    "Jeu_1": {"rejet": False, "dq_min": 99, "regles": ["SR001", "SR003", "SR006", "SR010", "SR011", "SR016"]},
    "Jeu_2": {"rejet": False, "dq_min": 90},
    "Jeu_3": {"rejet": False, "dq_max": 85},  # 11 lignes exclues / 60 -> DQ 81.7 %
    "Jeu_4": {"rejet": False, "dq_max": 60},
    "Jeu_5": {"rejet": True},
}


def run_tests():
    files = {}
    for f in glob.glob(os.path.join(JEUX, "*.xlsx")):
        files[os.path.basename(f)] = f
    ok, ko = 0, []
    present = set()
    for name, path in sorted(files.items()):
        res = run_file(path)
        key = name.split("-")[0] if "vente" in name else None
        print("\n### %s (%s) — DQ=%s rejet=%s signaux=%d"
              % (name, os.path.basename(path), res.get("dq"), res.get("rejet"),
                 len(res.get("signaux", []))))
        regles = sorted({s["regle"] for s in res.get("signaux", [])})
        print("    règles détectées : %s" % regles)
        import re as _re
        m = _re.search(r"jeu[_-]([1-5])", name)
        if m:
            jeu = "Jeu_" + m.group(1)
            present.add(jeu)
            exp = EXPECTED.get(jeu, {})
            try:
                if exp.get("rejet"):
                    assert res["rejet"], "Jeu 5 devait être rejeté !"
                else:
                    assert not res["rejet"]
                    if "dq_min" in exp:
                        assert res["dq"] >= exp["dq_min"], "DQ %s < %s" % (res["dq"], exp["dq_min"])
                    if "dq_max" in exp:
                        assert res["dq"] <= exp["dq_max"], "DQ %s > %s" % (res["dq"], exp["dq_max"])
                for r in exp.get("regles", []):
                    assert r in regles, "Signal attendu manquant : %s" % r
                if jeu == "Jeu_1":
                    pending = sorted(set(regles) & {"SR002", "SR009", "SR013"})
                    if pending:
                        print("    À valider avec le métier : %s" % pending)
                print("    => CONFORME aux attendus de recette")
                ok += 1
            except AssertionError as e:
                print("    => ÉCHEC : %s" % e)
                ko.append((name, str(e)))
    for jeu in sorted(set(EXPECTED) - present):
        message = "Jeu de recette manquant : %s" % jeu
        print("    => ÉCHEC : %s" % message)
        ko.append((jeu, message))
    print("\n%d jeu(x) conforme(s), %d échec(s)" % (ok, len(ko)))
    return 0 if not ko else 1


if __name__ == "__main__":
    sys.exit(run_tests())
