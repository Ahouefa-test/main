# -*- coding: utf-8 -*-
"""Rapports : console lisible + exports CSV (signaux, rapport qualité)."""
import csv
import io
import json
import os
import sys


def _print(text):
    encoding = getattr(sys.stdout, "encoding", None)
    if encoding:
        text = text.encode(encoding, errors="backslashreplace").decode(encoding)
    print(text)


def print_report(res, out_dir=None):
    b = io.StringIO()

    def w(s=""):
        b.write(s + "\n")

    w("=" * 78)
    w("PROBITA — MODULE COMMERCE (Sales Decision Engine) V2")
    w("Fichier : %s" % res["fichier"])
    w("=" * 78)
    if res.get("rejet"):
        w("REJET TOTAL DU FICHIER (R-ENT-1) — aucun enregistrement créé.")
        for m in res["motifs"]:
            w("  × " + m)
        _out(b.getvalue(), res, out_dir)
        return
    w("Score qualité des données (DQ) : %s %%  (%d lignes valides / %d)"
      % (res["dq"], res["lignes_valides"], res["lignes"]))
    w("Confiance globale de l'analyse : %d / 100" % res["confiance_globale"])
    if res["exclusions"]:
        w("")
        w("Exclusions comptées (jamais corrigées en silence) : %d" % len(res["exclusions"]))
        for e in res["exclusions"][:20]:
            w("  - ligne %s : %s" % (e["ligne"], e["motif"]))
        if len(res["exclusions"]) > 20:
            w("  ... et %d autres" % (len(res["exclusions"]) - 20))
    w("")
    signaux = res["signaux"]
    w("SIGNAUX DÉTECTÉS : %d" % len(signaux))
    w("-" * 78)
    for s in sorted(signaux, key=lambda x: -(x.get("potentiel") or 0)):
        pot = ("%12.2f EUR" % s["potentiel"]) if s.get("potentiel") is not None else "        n/a"
        w("%s | %-8s | conf %3d | %s" % (pot, s["regle"], s["confiance"], s["perimetre"]))
        w("             %s" % s["detail"])
        w("             %d ligne(s) concernée(s)" % s["nb_lignes"])
    if not signaux:
        w("  Aucun signal détecté.")
    if res["non_analysables"]:
        w("")
        w("NON ANALYSABLE :")
        for s in res["non_analysables"]:
            w("  - %s : %s" % (s["regle"], s["analyse"]))
    w("")
    w("-" * 78)
    w("Synthèse par règle — potentiels = BORNES MAX, NON CUMULABLES :")
    for regle, r in sorted(res["par_regle"].items()):
        w("  %-6s : %d signal(s) | borne max %.2f EUR" % (regle, r["nb"], r["potentiel_max"]))
    w("")
    w("Rappel doctrine : un signal n'est pas un gain garanti ; l'humain décide.")
    _out(b.getvalue(), res, out_dir)


def _out(text, res, out_dir):
    _print(text)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        base = os.path.splitext(res["fichier"])[0]
        with open(os.path.join(out_dir, base + "_signaux.csv"), "w", newline="",
                  encoding="utf-8-sig") as f:
            wr = csv.writer(f, delimiter=";")
            wr.writerow(["regle", "perimetre", "nb_lignes", "potentiel_borne_max_EUR",
                         "confiance", "detail", "lignes_sources_json"])
            for s in res.get("signaux", []):
                wr.writerow([s["regle"], s["perimetre"], s["nb_lignes"],
                             s.get("potentiel"), s["confiance"], s["detail"],
                             json.dumps(s.get("lignes_sources", []), ensure_ascii=False)])
        with open(os.path.join(out_dir, base + "_rapport_qualite.csv"), "w", newline="",
                  encoding="utf-8-sig") as f:
            wr = csv.writer(f, delimiter=";")
            wr.writerow(["ligne", "motif"])
            for e in res.get("exclusions", []):
                wr.writerow([e["ligne"], e["motif"]])
        _print("CSV écrits dans : %s" % out_dir)
