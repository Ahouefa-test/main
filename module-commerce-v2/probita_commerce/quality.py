# -*- coding: utf-8 -*-
"""Contrôle qualité des données (R-ENT / R-REM / R-PREP).
Principe : jamais de correction silencieuse. Une ligne invalide est exclue,
comptée dans le rapport ; une donnée manquante rend la ligne « Non analysable »
pour les règles concernées, elle n'est jamais estimée."""
from .model import SaleLine

TOL = 0.01  # tolérance montant : 1 centime + 0,5 % du montant


def check_line(line: SaleLine, produits, clients, grille) -> None:
    """Marque line.valid / line.errors selon les règles d'entrée."""
    errs = line.errors  # conserve doublon éventuel

    # R-ENT-2 : champs obligatoires présents et lisibles
    if not line.invoice_number or line.invoice_number == "(sans numéro)":
        errs.append("Numéro de facture manquant")
    if line.invoice_date is None:
        errs.append("Date illisible ou ambiguë (R-ENT-2)")
    if not line.customer_id:
        errs.append("customer_id manquant")
    if not line.sku:
        errs.append("sku manquant")

    # cohérence des valeurs
    if line.quantity is None:
        errs.append("Quantité manquante")
    elif line.quantity == 0:
        errs.append("Quantité nulle")
    elif line.quantity < 0 and line.credit_note != "oui":
        errs.append("Quantité négative sans flag avoir")
    if line.unit_price_net is None:
        errs.append("Prix net manquant")
    if line.line_amount is None:
        errs.append("Montant manquant")
    elif (line.quantity is not None and line.unit_price_net is not None
          and abs(line.line_amount - line.quantity * line.unit_price_net)
          > max(TOL, 0.005 * abs(line.line_amount))):
        errs.append("Incohérence qté × prix ≠ montant")

    # R-PREP-1 : référentiels (signalé, la ligne reste analysable sur le reste)
    if line.sku and line.sku not in produits:
        errs.append("SKU hors référentiel (R-PREP-1)")
    if line.customer_id and line.customer_id not in clients:
        line.segment = "Tous"  # R-PREP-2 : jamais inventé

    # devise : agrégation non convertie interdite
    if line.currency and line.currency.upper() != "EUR":
        errs.append("Devise non EUR (aucune conversion automatique)")

    # montants négatifs sans flag avoir
    if line.line_amount is not None and line.line_amount < 0 and line.credit_note != "oui":
        errs.append("Montant négatif sans flag avoir")

    line.valid = len([e for e in errs if "hors référentiel" not in e]) == 0


def run_quality(lines, produits, clients, grille, report):
    """Contrôle toutes les lignes ; met à jour le rapport d'import."""
    for i, line in enumerate(lines, start=1):
        was_dup = bool(line.errors)
        check_line(line, produits, clients, grille)
        if not line.valid:
            new = [e for e in line.errors
                   if e not in [x["motif"] for x in report.exclusions
                                if x.get("ligne") == i]]
            if not was_dup or new:
                report.exclusions.append({"ligne": i, "motif": "; ".join(line.errors)})
    report.valid_lines = sum(1 for l in lines if l.valid)
    if report.total_lines and report.valid_lines == 0 and not report.rejected:
        # fichier structuré mais aucune ligne exploitable
        pass  # ce n'est pas un rejet d'entrée : DQ = 0 %, signalé
    return report
