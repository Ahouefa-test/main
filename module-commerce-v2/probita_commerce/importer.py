# -*- coding: utf-8 -*-
"""Import des classeurs de test (un seul onglet, sections empilées)
et import CSV générique. Colonnes obligatoires : customer_id et unit_price_net
(absentes => rejet total du fichier, R-ENT-1, jamais de correction silencieuse)."""
import csv
import os
from typing import Optional

from openpyxl import load_workbook

from .model import Client, GridEntry, ImportReport, Product, SaleLine, parse_date

REQUIRED_COLUMNS = ("customer_id", "unit_price_net")

# en-têtes référentiels -> classe
SECTION_LABELS = {
    "Référentiel produits": "produits",
    "Référentiel clients": "clients",
    "Grille tarifaire": "grille",
    "Lignes de factures": "ventes",
}

# libellés de section -> clés d'en-tête admises
KEYS = {
    "produits": ["sku", "designation", "unit", "cout_cump_12m", "cout_6m_recent",
                 "cout_6m_ant", "grid_price", "remise_contractuelle", "cout_dispo"],
    "clients": ["customer_id", "customer_name", "segment", "actif"],
    "grille": ["customer_id", "sku", "grid_price", "remise_contractuelle",
               "date_effet", "contract_id"],
}


def _cell(v):
    return None if v is None or (isinstance(v, str) and v.strip() == "") else v


def _num(v):
    v = _cell(v)
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _read_tables(sheet):
    """Parcourt l'onglet unique et découpe en sections par libellé de titre."""
    sections = {}
    current = None
    headers, rows = [], []
    for row in sheet.iter_rows(values_only=True):
        b = row[1] if len(row) > 1 else None
        if isinstance(b, str):
            matched = next((k for label, k in SECTION_LABELS.items() if b.startswith(label)), None)
            if matched:
                if current:
                    sections[current] = (headers, rows)
                current, headers, rows = matched, [], []
                continue
        if current and not headers and b is not None:
            headers = [str(h).strip() if h is not None else "" for h in row[1:]]
            continue
        if current and (b is not None or any(_cell(v) is not None for v in row[2:6])):
            rows.append(row[1:])
        elif current and headers and b is None and all(_cell(v) is None for v in row[1:3]):
            if rows:  # fin de section sur ligne vide après des données
                sections[current] = (headers, rows)
                current, headers, rows = None, [], []
    if current:
        sections[current] = (headers, rows)
    return sections


def load_workbook_sections(path):
    wb = load_workbook(path, data_only=True)
    sheet = wb[wb.sheetnames[0]]  # tout est sur le même onglet
    return _read_tables(sheet)


def parse_products(headers, rows):
    out = {}
    for r in rows:
        d = dict(zip(headers, r))
        sku = _cell(d.get("sku"))
        if not sku:
            continue
        out[str(sku)] = Product(
            sku=str(sku), designation=str(_cell(d.get("designation")) or ""),
            unit=str(_cell(d.get("unit")) or ""),
            cout_cump_12m=_num(d.get("cout_cump_12m")),
            cout_6m_recent=_num(d.get("cout_6m_recent")),
            cout_6m_ant=_num(d.get("cout_6m_ant")),
            grid_price=_num(d.get("grid_price")),
            remise_contractuelle=_num(d.get("remise_contractuelle")),
            cout_dispo=str(_cell(d.get("cout_dispo")) or "oui").lower() != "non",
        )
    return out


def parse_clients(headers, rows):
    out = {}
    for r in rows:
        d = dict(zip(headers, r))
        cid = _cell(d.get("customer_id"))
        if not cid:
            continue
        seg = _cell(d.get("segment"))
        out[str(cid)] = Client(customer_id=str(cid),
                               customer_name=str(_cell(d.get("customer_name")) or ""),
                               segment=str(seg) if seg else "Tous",
                               actif=str(_cell(d.get("actif")) or "oui").lower() != "non")
    return out


def parse_grille(headers, rows):
    out = []
    for r in rows:
        d = dict(zip(headers, r))
        cid, sku = _cell(d.get("customer_id")), _cell(d.get("sku"))
        if not (cid and sku):
            continue
        out.append(GridEntry(customer_id=str(cid), sku=str(sku),
                             grid_price=_num(d.get("grid_price")),
                             remise_contractuelle=_num(d.get("remise_contractuelle")),
                             date_effet=parse_date(d.get("date_effet")),
                             contract_id=_cell(d.get("contract_id"))))
    return out


def parse_sales(headers, rows, file_name):
    """Construit les lignes de vente + le rapport d'import (R-ENT-1/2/3)."""
    report = ImportReport(file_name=os.path.basename(file_name))
    norm = {str(h).strip().lower(): str(h).strip() for h in headers if h}
    missing = [c for c in REQUIRED_COLUMNS if c not in norm]
    if missing:
        report.rejected = True
        report.rejection_reasons.append(
            "Colonnes obligatoires absentes : %s (R-ENT-1) — rejet total, "
            "aucun enregistrement créé." % ", ".join(missing))
        return [], report

    seen, lines = set(), []
    for r in rows:
        d = dict(zip(headers, r))
        inv = _cell(d.get("invoice_number"))
        if inv is None:
            inv = "(sans numéro)"
        num = _cell(d.get("line_number"))
        key = (str(inv), str(num))
        line_number = None
        line_errors = []
        if num is not None:
            try:
                line_number = int(num)
                if isinstance(num, float) and not num.is_integer():
                    raise ValueError
            except (TypeError, ValueError):
                line_errors.append("Numéro de ligne invalide (entier attendu)")
        line = SaleLine(
            invoice_number=str(inv),
            line_number=line_number,
            invoice_date=parse_date(d.get("invoice_date")),
            customer_id=_cell(d.get("customer_id")),
            sku=str(_cell(d.get("sku")) or ""),
            description=str(_cell(d.get("description")) or ""),
            quantity=_num(d.get("quantity")),
            unit=str(_cell(d.get("unit")) or ""),
            unit_price_list=_num(d.get("unit_price_list")),
            discount_pct=_num(d.get("discount_pct")),
            unit_price_net=_num(d.get("unit_price_net")),
            line_amount=_num(d.get("line_amount")),
            currency=str(_cell(d.get("currency")) or "EUR"),
            credit_note=str(_cell(d.get("credit_note")) or "non").lower(),
            segment=str(_cell(d.get("segment")) or "Tous"),
            contract_id=_cell(d.get("contract_id")),
        )
        line.errors.extend(line_errors)
        # ligne entièrement vide
        if line.invoice_number == "(sans numéro)" and line.sku == "" and line.quantity is None:
            report.total_lines += 1
            line.valid = False
            line.errors.append("Ligne vide")
            report.exclusions.append({"ligne": report.total_lines, "motif": "Ligne vide"})
            lines.append(line)
            continue
        report.total_lines += 1
        if key in seen:
            line.valid = False
            line.errors.append("Doublon exact (R-ENT-3)")
            report.exclusions.append({"ligne": report.total_lines,
                                      "motif": "Doublon exact ignoré et journalisé (R-ENT-3)"})
        seen.add(key)
        lines.append(line)
    return lines, report


def import_file(path):
    """Importe un classeur un-onglet. Retourne (lignes, produits, clients, grille, rapport)."""
    sections = load_workbook_sections(path)
    produits, clients, grille = {}, {}, []
    if "produits" in sections:
        produits = parse_products(*sections["produits"])
    if "clients" in sections:
        clients = parse_clients(*sections["clients"])
    if "grille" in sections:
        grille = parse_grille(*sections["grille"])
    lines, report = [], ImportReport(file_name=os.path.basename(path))
    if "ventes" in sections:
        lines, report = parse_sales(*sections["ventes"], path)
    return lines, produits, clients, grille, report


def import_csv(path, produits=None, clients=None, grille=None):
    """Import CSV alternatif (mêmes colonnes que la section ventes)."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    return parse_sales(rows[0], [tuple(r) for r in rows[1:]], path)
