# -*- coding: utf-8 -*-
"""Probita — Module Commerce V2. Point d'entrée.

Usage :
    python main.py Classeur.xlsx              # analyse un classeur de test
    python main.py dossier/                   # analyse tous les .xlsx du dossier
    python main.py Classeur.xlsx --out rapports/

Le classeur doit contenir tout sur un seul onglet : sections
« Référentiel produits », « Référentiel clients », « Grille tarifaire »
et « Lignes de factures de vente » (format des 5 jeux de test).
"""
import argparse
import glob
import os
import sys

from probita_commerce.engine import run_file
from probita_commerce.report import print_report


def main(argv=None):
    ap = argparse.ArgumentParser(description="Probita — Module Commerce V2")
    ap.add_argument("chemin", help="Fichier .xlsx ou dossier contenant les .xlsx")
    ap.add_argument("--out", default=None, help="Dossier d'export des rapports CSV")
    args = ap.parse_args(argv)

    if os.path.isdir(args.chemin):
        files = sorted(glob.glob(os.path.join(args.chemin, "*.xlsx")))
        if not files:
            print("Aucun fichier .xlsx trouvé dans : %s" % args.chemin)
            return 1
    else:
        files = [args.chemin]

    failed = False
    for f in files:
        try:
            res = run_file(f)
        except Exception as e:
            print("Erreur à l'analyse de %s : %s" % (f, e))
            failed = True
            continue
        print_report(res, args.out)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
