import unittest
from datetime import date

from probita_commerce.model import GridEntry, Product, SaleLine
from probita_commerce.rules import (
    Context,
    sr001_dispersion_prix,
    sr002_inter_segments,
    sr003_derive_client,
    sr004_baisse_pv,
    sr005_baisse_volume,
    sr006_remise_hors_seuil,
    sr007_hors_grille,
    sr008_derive_remises,
    sr009_derog_recurente,
    sr010_vente_sous_cout,
    sr011_cout_non_repercute,
    sr012_erosion_marge,
    sr013_client_marge_negative,
    sr014_concentration_ca,
    sr015_decroissance,
    sr016_ecart_grille,
)


def sale(index, **overrides):
    values = {
        "invoice_number": "F-%d" % index,
        "line_number": index,
        "invoice_date": date(2026, 2, 1),
        "customer_id": "C-1",
        "sku": "A-1",
        "quantity": 1.0,
        "unit_price_list": 10.0,
        "discount_pct": 0.0,
        "unit_price_net": 10.0,
        "line_amount": 10.0,
        "segment": "A",
    }
    values.update(overrides)
    return SaleLine(**values)


def context(lines, products=None, clients=None, grid=None):
    return Context(lines, products or {}, clients or {}, grid or [])


class RuleTests(unittest.TestCase):
    def test_sr001_detects_price_dispersion(self):
        lines = [sale(i, unit_price_net=price)
                 for i, price in enumerate([10, 10, 10, 10, 20], 1)]
        self.assertTrue(sr001_dispersion_prix(context(lines)))

    def test_sr002_detects_inter_segment_gap(self):
        lines = [sale(1, segment="A", unit_price_net=20),
                 sale(2, segment="B", unit_price_net=10)]
        self.assertTrue(sr002_inter_segments(context(lines)))

    def test_sr003_detects_customer_discount_deviation(self):
        lines = [
            sale(1, customer_id="C-1", discount_pct=0.5),
            sale(2, customer_id="C-2", discount_pct=0.1),
            sale(3, customer_id="C-3", discount_pct=0.1),
        ]
        self.assertTrue(sr003_derive_client(context(lines)))

    def test_sr004_detects_price_decline(self):
        lines = [sale(i, invoice_date=date(2025, 6, i), unit_price_net=10)
                 for i in range(1, 4)]
        lines += [sale(i + 3, invoice_date=date(2026, 2, i), unit_price_net=8)
                  for i in range(1, 4)]
        self.assertTrue(sr004_baisse_pv(context(lines)))

    def test_sr005_detects_volume_decline(self):
        lines = [sale(i, invoice_date=date(2025, 6, i), quantity=4)
                 for i in range(1, 4)]
        lines += [sale(i + 3, invoice_date=date(2026, 2, i), quantity=2)
                  for i in range(1, 4)]
        self.assertTrue(sr005_baisse_volume(context(lines)))

    def test_sr006_detects_discount_above_contract(self):
        line = sale(1, discount_pct=0.1)
        grid = [GridEntry("C-1", "A-1", grid_price=10, remise_contractuelle=0)]
        self.assertTrue(sr006_remise_hors_seuil(context([line], grid=grid)))

    def test_sr007_detects_discount_without_grid(self):
        self.assertTrue(sr007_hors_grille(context([sale(1, discount_pct=0.1)])))

    def test_sr008_detects_increasing_discount_trend(self):
        lines = [sale(i, invoice_date=date(2026, 1, i),
                      discount_pct=0.05 if i <= 3 else 0.3)
                 for i in range(1, 7)]
        self.assertTrue(sr008_derive_remises(context(lines)))

    def test_sr009_detects_repeated_contract_deviations(self):
        lines = [sale(i, discount_pct=0.1) for i in range(1, 4)]
        grid = [GridEntry("C-1", "A-1", grid_price=10, remise_contractuelle=0)]
        self.assertTrue(sr009_derog_recurente(context(lines, grid=grid)))

    def test_sr010_detects_sale_below_cost(self):
        line = sale(1, unit_price_net=5)
        products = {"A-1": Product("A-1", cout_cump_12m=10)}
        self.assertTrue(sr010_vente_sous_cout(context([line], products=products)))

    def test_sr011_detects_cost_increase_not_reflected_in_price(self):
        lines = [sale(i, invoice_date=date(2025, 12, i), unit_price_net=10)
                 for i in range(1, 4)]
        lines += [sale(i + 3, invoice_date=date(2026, 7, i), unit_price_net=10)
                  for i in range(1, 4)]
        products = {"A-1": Product("A-1", cout_cump_12m=10, cout_dispo=True,
                                   cout_6m_ant=10, cout_6m_recent=12)}
        self.assertTrue(sr011_cout_non_repercute(context(lines, products=products)))

    def test_sr012_detects_margin_erosion(self):
        lines = [sale(i, invoice_date=date(2025, 12, i), unit_price_net=20)
                 for i in range(1, 4)]
        lines += [sale(i + 3, invoice_date=date(2026, 7, i), unit_price_net=19)
                  for i in range(1, 4)]
        products = {"A-1": Product("A-1", cout_cump_12m=10, cout_dispo=True,
                                   cout_6m_recent=10)}
        self.assertTrue(sr012_erosion_marge(context(lines, products=products)))

    def test_sr013_detects_persistent_negative_margin(self):
        lines = [sale(i, unit_price_net=5) for i in range(1, 4)]
        products = {"A-1": Product("A-1", cout_cump_12m=10)}
        self.assertTrue(sr013_client_marge_negative(context(lines, products=products)))

    def test_sr014_detects_customer_revenue_concentration(self):
        lines = [sale(1, customer_id="C-1", line_amount=60),
                 sale(2, customer_id="C-2", line_amount=40)]
        self.assertTrue(sr014_concentration_ca(context(lines)))

    def test_sr015_detects_revenue_decline(self):
        lines = [sale(i, invoice_date=date(2025, 6, i), line_amount=100)
                 for i in range(1, 8)]
        lines += [sale(i + 7, invoice_date=date(2026, 2, i), line_amount=80)
                  for i in range(1, 8)]
        self.assertTrue(sr015_decroissance(context(lines)))

    def test_sr016_detects_grid_price_deviation(self):
        line = sale(1, unit_price_net=9)
        grid = [GridEntry("C-1", "A-1", grid_price=10, remise_contractuelle=0)]
        self.assertTrue(sr016_ecart_grille(context([line], grid=grid)))


if __name__ == "__main__":
    unittest.main()
