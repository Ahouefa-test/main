# -*- coding: utf-8 -*-
"""Structures de données du module Commerce. Aucune valeur inventée :
un champ manquant reste None et se traduit par « Non analysable »."""
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional, List


def parse_date(v):
    """Parse une date JJ/MM/AAAA (ou date déjà typée). Retourne None si illisible."""
    if v is None or v == "" or v == "N/A":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None  # date ambiguë ou illisible -> jamais devinée


@dataclass
class Product:
    sku: str
    designation: str = ""
    unit: str = ""
    cout_cump_12m: Optional[float] = None
    cout_6m_recent: Optional[float] = None
    cout_6m_ant: Optional[float] = None
    grid_price: Optional[float] = None
    remise_contractuelle: Optional[float] = None
    cout_dispo: bool = True


@dataclass
class Client:
    customer_id: str
    customer_name: str = ""
    segment: str = "Tous"  # jamais inventé : « Tous » si non déclaré (R-PREP-2)
    actif: bool = True


@dataclass
class GridEntry:
    customer_id: str
    sku: str
    grid_price: Optional[float] = None
    remise_contractuelle: Optional[float] = None
    date_effet: Optional[date] = None
    contract_id: Optional[str] = None


@dataclass
class SaleLine:
    invoice_number: str
    line_number: Optional[int]
    invoice_date: Optional[date]
    customer_id: Optional[str]
    sku: str
    description: str = ""
    quantity: Optional[float] = None
    unit: str = ""
    unit_price_list: Optional[float] = None
    discount_pct: Optional[float] = None
    unit_price_net: Optional[float] = None
    line_amount: Optional[float] = None
    currency: str = "EUR"
    credit_note: str = "non"
    segment: str = "Tous"
    contract_id: Optional[str] = None
    # contrôle qualité
    valid: bool = True
    errors: List[str] = field(default_factory=list)


@dataclass
class ImportReport:
    file_name: str
    total_lines: int = 0
    valid_lines: int = 0
    rejected: bool = False           # rejet total du fichier (R-ENT-1)
    rejection_reasons: List[str] = field(default_factory=list)
    exclusions: List[dict] = field(default_factory=list)

    @property
    def dq(self) -> Optional[float]:
        """Score qualité des données, sur lignes exploitables."""
        if self.total_lines == 0:
            return None
        return round(100.0 * self.valid_lines / self.total_lines, 1)
