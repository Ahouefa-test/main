# -*- coding: utf-8 -*-
"""Moteurs de règles SR001 à SR017 (SR018 « mix » : DIFFÉRÉ, non implémenté).

Doctrine :
- un signal n'est pas une garantie de gain ;
- le potentiel est une BORNE MAX, les potentiels ne sont jamais cumulés ;
- aucune valeur n'est inventée : donnée manquante => « Non analysable » ;
- calcul 100 % déterministe ; l'humain décide."""
from collections import defaultdict
from datetime import date
from statistics import median

from .model import SaleLine

P = {  # paramètres (P1-P13 du cahier des charges)
    "SR001_CV_PRIX": 0.15,      # dispersion prix : coeff. de variation seuil
    "SR002_ECART_SEG": 0.15,    # écart de prix net moyen inter-segments
    "SR003_DERIVE_REMISE": 0.15,  # dérive remise client vs médiane du segment
    "SR004_BAISSE_PV": 0.08,    # baisse anormale du prix net moyen (fenêtre 12/12)
    "SR005_BAISSE_VOL": 0.25,   # baisse de volume (fenêtre 12/12)
    "SR006_HORS_SEUIL": 0.05,   # remise > contractuelle + 5 pts
    "SR007_HORS_GRILLE": 0.0,   # remise > 0 sans grille contractuelle
    "SR008_DERIVE_TRIM": 0.10,  # dérive des remises sur 3 mois glissants
    "SR009_DEROG_REP": 3,       # dérogations récurrentes : nb de lignes
    "SR010_SEUIL_COUT": 1.00,   # vente sous coût : net < seuil × coût
    "SR011_DELTA_COUT": 0.05,   # hausse coût non répercutée (fenêtres 6+6 m)
    "SR011_PV_MIN_RETARD": 0.02,  # PV doit suivre à Δcoût − 2 pts près
    "SR012_EROSION_MARGE": 0.03,  # érosion de marge % (6+6 m)
    "SR013_MARGE_NEG": 0.0,
    "SR014_CONC_CA": 0.35,      # concentration CA sur un client
    "SR015_DECROISS": 0.10,     # décroissance CA 12/12
    "SR016_ECART_GRILLE": 0.02,  # écart au prix de grille contractuel
}


class Context:
    """Vue d'ensemble des lignes valides + référentiels, pour les règles."""

    def __init__(self, lines, produits, clients, grille):
        self.lines = lines
        self.produits = produits
        self.clients = clients
        self.grille = grille
        self.grid_map = {(g.customer_id, g.sku): g for g in grille}

    def cout(self, sku, recent=False):
        p = self.produits.get(sku)
        if not p or not p.cout_dispo:
            return None
        return p.cout_6m_recent if recent else p.cout_cump_12m


def _marge_pct(net, cout):
    if cout is None or cout == 0 or net is None:
        return None
    return (net - cout) / cout


def _split_6m(lines, ref=date(2026, 6, 1)):
    """Fenêtres coût/PV 6+6 mois : antérieure < ref <= récente (SR011/SR012)."""
    ant = [l for l in lines if l.invoice_date and l.invoice_date < ref]
    rec = [l for l in lines if l.invoice_date and l.invoice_date >= ref]
    return ant, rec


def _split_12m(lines, ref=date(2026, 1, 1)):
    ant = [l for l in lines if l.invoice_date and l.invoice_date < ref]
    rec = [l for l in lines if l.invoice_date and l.invoice_date >= ref]
    return ant, rec


def _sig(rule, scope, lines, potentiel, confiance, detail, analyse="OK",
         source_refs=None):
    inv = [l.invoice_number if hasattr(l, "invoice_number") else str(l) for l in lines]
    if source_refs is None:
        source_refs = [{"invoice_number": l.invoice_number, "line_number": l.line_number}
                       for l in lines if hasattr(l, "invoice_number")]
    return {"regle": rule, "perimetre": scope, "lignes": inv,
            "lignes_sources": source_refs,
            "nb_lignes": len(lines), "potentiel": potentiel,
            "confiance": confiance, "analyse": analyse, "detail": detail}


def sr001_dispersion_prix(ctx):
    """SR001 : dispersion des prix nets pour un même SKU (CV > seuil)."""
    out = []
    by_sku = defaultdict(list)
    for l in ctx.lines:
        if l.unit_price_net is not None:
            by_sku[l.sku].append(l)
    for sku, ls in by_sku.items():
        if len(ls) < 5:
            continue
        px = [l.unit_price_net for l in ls]
        med = median(px)
        if med == 0:
            continue
        cv = (max(px) - min(px)) / med
        if cv > P["SR001_CV_PRIX"]:
            low = [l for l in ls if l.unit_price_net < med]
            pot = sum((med - l.unit_price_net) * abs(l.quantity or 0) for l in low)
            out.append(_sig("SR001", "SKU %s" % sku, low, round(pot, 2), 70,
                            "Dispersion : min %.2f / médiane %.2f / max %.2f (CV %.0f %%)"
                            % (min(px), med, max(px), cv * 100)))
    return out


def sr002_inter_segments(ctx):
    """SR002 : écart de prix net moyen inter-segments sur un même SKU."""
    out = []
    by = defaultdict(lambda: defaultdict(list))
    for l in ctx.lines:
        if l.unit_price_net is not None:
            by[l.sku][l.segment].append(l.unit_price_net)
    for sku, segs in by.items():
        if len(segs) < 2:
            continue
        moy = {s: sum(v) / len(v) for s, v in segs.items()}
        hi, lo = max(moy, key=moy.get), min(moy, key=moy.get)
        ecart = (moy[hi] - moy[lo]) / moy[lo] if moy[lo] else 0
        if ecart > P["SR002_ECART_SEG"]:
            ls = [l for l in ctx.lines if l.sku == sku and l.segment == lo]
            pot = sum((moy[hi] - l.unit_price_net) * abs(l.quantity or 0) for l in ls)
            out.append(_sig("SR002", "SKU %s (segment %s)" % (sku, lo), ls, round(pot, 2),
                            55, "Prix moyen %s = %.2f vs %s = %.2f (écart %.0f %%)"
                            % (hi, moy[hi], lo, moy[lo], ecart * 100)))
    return out


def sr003_derive_client(ctx):
    """SR003 : remise d'un client très au-dessus de la médiane du segment."""
    out = []
    rem_by = defaultdict(list)
    for l in ctx.lines:
        if l.discount_pct is not None:
            rem_by[l.sku].append(l)
    for sku, ls in rem_by.items():
        clients = defaultdict(list)
        for l in ls:
            clients[l.customer_id].append(l)
        meds = {cid: median([l.discount_pct for l in ls]) for cid, ls in clients.items()}
        if len(meds) < 3:
            continue
        med_all = median(list(meds.values()))
        for cid, med in meds.items():
            if med - med_all > P["SR003_DERIVE_REMISE"]:
                ls = clients[cid]
                pot = sum((med - med_all) * l.unit_price_list * abs(l.quantity or 0)
                          for l in ls if l.unit_price_list)
                out.append(_sig("SR003", "Client %s / SKU %s" % (cid, sku), ls, round(pot, 2),                                75, "Remise médiane %.0f %% vs médiane SKU %.0f %% (+%.0f pts)"
                                % (med * 100, med_all * 100, (med - med_all) * 100)))
    return out


def sr004_baisse_pv(ctx):
    """SR004 : baisse anormale du prix net moyen d'un SKU (12/12)."""
    out = []
    by_sku = defaultdict(list)
    for l in ctx.lines:
        if l.unit_price_net is not None and l.invoice_date:
            by_sku[l.sku].append(l)
    for sku, ls in by_sku.items():
        ant, rec = _split_12m(ls)
        if len(ant) < 3 or len(rec) < 3:
            continue
        ma = median([l.unit_price_net for l in ant])
        mr = median([l.unit_price_net for l in rec])
        if ma and (ma - mr) / ma > P["SR004_BAISSE_PV"]:
            pot = sum((ma - mr) * abs(l.quantity or 0) for l in rec)
            out.append(_sig("SR004", "SKU %s" % sku, rec, round(pot, 2), 60,
                            "Prix moyen 12 m ant. %.2f -> 12 m récent %.2f" % (ma, mr)))
    return out


def sr005_baisse_volume(ctx):
    """SR005 : baisse de volume sur un SKU (12/12)."""
    out = []
    by_cli = defaultdict(list)
    for l in ctx.lines:
        if l.quantity is not None and l.invoice_date:
            by_cli[(l.customer_id, l.sku)].append(l)
    for key, ls in by_cli.items():
        ant, rec = _split_12m(ls)
        if len(ant) < 3 or len(rec) < 3:
            continue
        qa = sum(l.quantity for l in ant)
        qr = sum(l.quantity for l in rec)
        if qa and (qa - qr) / qa > P["SR005_BAISSE_VOL"]:
            out.append(_sig("SR005", "Client %s / SKU %s" % key, rec, None, 50,
                            "Volume 12 m ant. %.0f -> 12 m récent %.0f (−%.0f %%)"
                            % (qa, qr, (qa - qr) / qa * 100),
                            analyse="Alerte volume (pas de potentiel chiffré : perte de CA)"))
    return out


def _contract_remise(ctx, line):
    """Remise contractuelle applicable : grille client+SKU, sinon grille SKU,
    sinon remise contractuelle produit. None = inconnue."""
    g = ctx.grid_map.get((line.customer_id, line.sku))
    if g is None:
        cands = [x for x in ctx.grille if x.sku == line.sku]
        if cands:
            g = cands[0]
    if g is not None and g.remise_contractuelle is not None:
        return g.remise_contractuelle, (g.grid_price, g.customer_id)
    p = ctx.produits.get(line.sku)
    if p is not None and p.remise_contractuelle is not None:
        return p.remise_contractuelle, (p.grid_price, None)
    return None, (None, None)


def sr006_remise_hors_seuil(ctx):
    """SR006 : remise au-delà du seuil contractuel (contractuelle + 5 pts)."""
    out = []
    for l in ctx.lines:
        if l.discount_pct is None:
            continue
        rem, _ = _contract_remise(ctx, l)
        if rem is None:
            continue  # remise inconnue -> Non analysable (R-REM-1), exclu des règles remises
        if l.discount_pct - rem > P["SR006_HORS_SEUIL"]:
            pot = (l.discount_pct - rem) * (l.unit_price_list or 0) * abs(l.quantity or 0)
            out.append(_sig("SR006", "Client %s / SKU %s" % (l.customer_id, l.sku), [l],
                            round(pot, 2), 80,
                            "Remise %.0f %% vs contractuelle %.0f %% (+%.0f pts)"
                            % (l.discount_pct * 100, rem * 100,
                               (l.discount_pct - rem) * 100)))
    # regroupe par client+SKU
    merged = defaultdict(list)
    for s in out:
        merged[s["perimetre"]].append(s)
    return [_sig("SR006", k, sum((s["lignes"] for s in ss), []),
                 round(sum(s["potentiel"] for s in ss), 2), 80,
                 "%d lignes hors seuil contractuel" % len(ss),
                 source_refs=[ref for s in ss for ref in s["lignes_sources"]])
            for k, ss in merged.items()]


def sr007_hors_grille(ctx):
    """SR007 : remise sans grille contractuelle pour ce couple client/SKU."""
    out = []
    for l in ctx.lines:
        if l.discount_pct is None:
            continue
        g = ctx.grid_map.get((l.customer_id, l.sku))
        if g is None and l.discount_pct > P["SR007_HORS_GRILLE"]:
            out.append(l)
    if out:
        pot = sum((l.discount_pct or 0) * (l.unit_price_list or 0) * abs(l.quantity or 0)
                  for l in out)
        return [_sig("SR007", "%d lignes sans grille contractuelle" % len(out), out,
                     round(pot, 2), 45,
                     "Remises sans contrat/grille : à régulariser (jamais de piste inventée)")]
    return []


def sr008_derive_remises(ctx):
    """SR008 : dérive des remises sur 3 mois glissants."""
    out = []
    by_cli = defaultdict(list)
    for l in ctx.lines:
        if l.discount_pct is not None and l.invoice_date:
            by_cli[(l.customer_id, l.sku)].append(l)
    for key, ls in by_cli.items():
        ls.sort(key=lambda l: l.invoice_date)
        if len(ls) < 6:
            continue
        half = len(ls) // 2
        m1 = median([l.discount_pct for l in ls[:half]])
        m2 = median([l.discount_pct for l in ls[half:]])
        if m2 - m1 > P["SR008_DERIVE_TRIM"]:
            pot = sum((m2 - m1) * (l.unit_price_list or 0) * abs(l.quantity or 0)
                      for l in ls[half:])
            out.append(_sig("SR008", "Client %s / SKU %s" % key, ls[half:], round(pot, 2),
                            55, "Remise médiane %.0f %% -> %.0f %%"
                            % (m1 * 100, m2 * 100)))
    return out


def sr009_derog_recurente(ctx):
    """SR009 : dérogations récurrentes (lignes hors seuil réelles répétées)."""
    base = sr006_remise_hors_seuil(ctx)
    out = []
    for s in base:
        if s["nb_lignes"] >= P["SR009_DEROG_REP"]:
            s = dict(s)
            s["regle"] = "SR009"
            s["detail"] = "Dérivée de SR006 : %d lignes => dérogation récurrente" % s["nb_lignes"]
            out.append(s)
    return out


def sr010_vente_sous_cout(ctx):
    """SR010 : vente sous coût d'achat (pont coûts Procurement)."""
    out = []
    for l in ctx.lines:
        cout = ctx.cout(l.sku)
        if cout is None or l.unit_price_net is None:
            continue
        if l.unit_price_net < cout * P["SR010_SEUIL_COUT"]:
            pot = (cout - l.unit_price_net) * abs(l.quantity or 0)
            out.append(_sig("SR010", "Client %s / SKU %s" % (l.customer_id, l.sku), [l],
                            round(pot, 2), 90,
                            "Prix net %.2f < coût CUMP %.2f" % (l.unit_price_net, cout)))
    merged = defaultdict(list)
    for s in out:
        merged[s["perimetre"]].append(s)
    return [_sig("SR010", k, sum((s["lignes"] for s in ss), []),
                 round(sum(s["potentiel"] for s in ss), 2), 90,
                 "%d lignes sous le coût d'achat" % len(ss),
                 source_refs=[ref for s in ss for ref in s["lignes_sources"]])
            for k, ss in merged.items()]


def sr011_cout_non_repercute(ctx):
    """SR011 : hausse de coût (6+6 m) non répercutée sur le prix de vente."""
    out = []
    for sku, p in ctx.produits.items():
        if not p.cout_dispo or p.cout_6m_ant is None or p.cout_6m_recent is None:
            continue
        dcout = (p.cout_6m_recent - p.cout_6m_ant) / p.cout_6m_ant
        if dcout <= P["SR011_DELTA_COUT"]:
            continue
        ls = [l for l in ctx.lines if l.sku == sku and l.unit_price_net is not None]
        ant, rec = _split_6m(ls)
        if len(ant) < 3 or len(rec) < 3:
            out.append(_sig("SR011", "SKU %s" % sku, [], None, 0,
                            "Coût +%.1f %% mais volume insuffisant pour mesurer ΔPV"
                            % (dcout * 100), analyse="Non analysable — données insuffisantes"))
            continue
        dpv = (median([l.unit_price_net for l in rec])
               - median([l.unit_price_net for l in ant])) / median([l.unit_price_net for l in ant])
        if dpv < dcout - P["SR011_PV_MIN_RETARD"]:
            manque = (dcout - dpv) * p.cout_6m_recent
            pot = sum(manque * abs(l.quantity or 0) for l in rec)
            out.append(_sig("SR011", "SKU %s" % sku, rec, round(pot, 2), 82,
                            "ΔCoût +%.1f %% (fenêtres 6+6 m) vs ΔPV +%.1f %% : écart %.1f pts"
                            % (dcout * 100, dpv * 100, (dcout - dpv) * 100)))
    return out


def sr012_erosion_marge(ctx):
    """SR012 : érosion de la marge % d'un SKU (fenêtres 6+6 m)."""
    out = []
    for sku in ctx.produits:
        cout = ctx.cout(sku, recent=True)
        ls = [l for l in ctx.lines if l.sku == sku and l.unit_price_net is not None]
        ant, rec = _split_6m(ls)
        if cout is None or len(ant) < 3 or len(rec) < 3:
            continue
        ma = median([_marge_pct(l.unit_price_net, cout) for l in ant])
        mr = median([_marge_pct(l.unit_price_net, cout) for l in rec])
        if ma is not None and mr is not None and ma - mr > P["SR012_EROSION_MARGE"]:
            pot = sum((ma - mr) * cout * abs(l.quantity or 0) for l in rec)
            out.append(_sig("SR012", "SKU %s" % sku, rec, round(pot, 2), 65,
                            "Marge %.0f %% -> %.0f %% (−%.0f pts)"
                            % (ma * 100, mr * 100, (ma - mr) * 100)))
    return out


def sr013_client_marge_negative(ctx):
    """SR013 : client + SKU systématiquement vendu à perte."""
    out = []
    by = defaultdict(list)
    for l in ctx.lines:
        if l.unit_price_net is not None:
            by[(l.customer_id, l.sku)].append(l)
    for key, ls in by.items():
        cout = ctx.cout(key[1])
        if cout is None or len(ls) < 3:
            continue
        if all(_marge_pct(l.unit_price_net, cout) is not None
               and _marge_pct(l.unit_price_net, cout) < P["SR013_MARGE_NEG"] for l in ls):
            pot = sum((cout - l.unit_price_net) * abs(l.quantity or 0) for l in ls)
            out.append(_sig("SR013", "Client %s / SKU %s" % key, ls, round(pot, 2), 85,
                            "Marge négative sur %d lignes (coût %.2f)"
                            % (len(ls), cout)))
    return out


def sr014_concentration_ca(ctx):
    """SR014 : concentration du CA sur un client (risque)."""
    out = []
    ca_by = defaultdict(float)
    for l in ctx.lines:
        if l.line_amount:
            ca_by[l.customer_id] += abs(l.line_amount)
    total = sum(ca_by.values())
    if total <= 0 or len(ca_by) < 2:
        return out
    top = max(ca_by, key=ca_by.get)
    part = ca_by[top] / total
    if part > P["SR014_CONC_CA"]:
        out.append(_sig("SR014", "Client %s" % top, [], None, 60,
                        "Client %s = %.0f %% du CA (risque de concentration)"
                        % (top, part * 100),
                        analyse="Alerte risque (pas de potentiel chiffré)"))
    return out


def sr015_decroissance(ctx):
    """SR015 : décroissance du CA total (12/12)."""
    out = []
    ant, rec = _split_12m([l for l in ctx.lines if l.invoice_date and l.line_amount])
    ca_a = sum(abs(l.line_amount) for l in ant)
    ca_r = sum(abs(l.line_amount) for l in rec)
    if ca_a and len(ant) > 6 and len(rec) > 6 and (ca_a - ca_r) / ca_a > P["SR015_DECROISS"]:
        out.append(_sig("SR015", "CA global", rec, None, 50,
                        "CA 12 m ant. %.0f -> 12 m récent %.0f (−%.0f %%)"
                        % (ca_a, ca_r, (ca_a - ca_r) / ca_a * 100),
                        analyse="Alerte décroissance (pas de potentiel chiffré)"))
    return out


def sr016_ecart_grille(ctx):
    """SR016 : écart au prix de grille contractuel au-delà de la tolérance."""
    out = []
    for l in ctx.lines:
        if l.unit_price_net is None:
            continue
        rem, (grid, grid_cli) = _contract_remise(ctx, l)
        if grid is None:
            continue
        cible = grid * (1 - (rem or 0))
        if cible and abs(l.unit_price_net - cible) / cible > P["SR016_ECART_GRILLE"]:
            pot = abs(cible - l.unit_price_net) * abs(l.quantity or 0)
            out.append(_sig("SR016", "Client %s / SKU %s" % (l.customer_id, l.sku), [l],
                            round(pot, 2), 75,
                            "Prix facturé %.2f vs grille %.2f (cible %.2f)"
                            % (l.unit_price_net, grid, cible)))
    merged = defaultdict(list)
    for s in out:
        merged[s["perimetre"]].append(s)
    return [_sig("SR016", k, sum((s["lignes"] for s in ss), []),
                 round(sum(s["potentiel"] for s in ss), 2), 75,
                 "%d lignes en écart de grille" % len(ss),
                 source_refs=[ref for s in ss for ref in s["lignes_sources"]])
            for k, ss in merged.items()]


ALL_RULES = [
    ("SR001", sr001_dispersion_prix), ("SR002", sr002_inter_segments),
    ("SR003", sr003_derive_client), ("SR004", sr004_baisse_pv),
    ("SR005", sr005_baisse_volume), ("SR006", sr006_remise_hors_seuil),
    ("SR007", sr007_hors_grille), ("SR008", sr008_derive_remises),
    ("SR009", sr009_derog_recurente), ("SR010", sr010_vente_sous_cout),
    ("SR011", sr011_cout_non_repercute), ("SR012", sr012_erosion_marge),
    ("SR013", sr013_client_marge_negative), ("SR014", sr014_concentration_ca),
    ("SR015", sr015_decroissance), ("SR016", sr016_ecart_grille),
]
# SR018 « mix » : DIFFÉRÉ — non implémenté volontairement (cadrage V2).
