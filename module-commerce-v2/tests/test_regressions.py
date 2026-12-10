import csv
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import main
from probita_commerce import engine, importer, report
from probita_commerce.model import ImportReport, Product, SaleLine
from probita_commerce.rules import Context, _sig, sr010_vente_sous_cout


class RegressionTests(unittest.TestCase):
    def test_cli_returns_failure_if_a_file_cannot_be_analyzed(self):
        result = {
            "fichier": "bon.xlsx",
            "rejet": True,
            "motifs": [],
            "signaux": [],
            "exclusions": [],
        }
        with patch.object(main.os.path, "isdir", return_value=True), \
                patch.object(main.glob, "glob",
                             return_value=["mauvais.xlsx", "bon.xlsx"]), \
                patch.object(main, "run_file",
                             side_effect=[OSError("classeur illisible"), result]), \
                patch.object(main, "print_report") as print_report, \
                patch("builtins.print"):
            status = main.main(["dossier"])

        self.assertEqual(status, 1)
        print_report.assert_called_once_with(result, None)

    def test_non_integer_line_number_is_reported_instead_of_raising(self):
        headers = ["invoice_number", "line_number", "customer_id", "unit_price_net"]
        rows = [("F-1", "abc", "C-1", 10)]

        lines, report_result = importer.parse_sales(headers, rows, "ventes.xlsx")

        self.assertEqual(len(lines), 1)
        self.assertIsNone(lines[0].line_number)
        self.assertIn("Numéro de ligne invalide (entier attendu)", lines[0].errors)
        self.assertFalse(report_result.rejected)

    def test_summary_keeps_largest_individual_potential(self):
        report_result = ImportReport("ventes.xlsx")
        lines = []
        produit = {}
        clients = {}
        grille = []

        def first_rule(_context):
            return [{"regle": "SR001", "potentiel": 12.0}]

        def second_rule(_context):
            return [{"regle": "SR001", "potentiel": 9.0}]

        with patch.object(engine, "import_file",
                          return_value=(lines, produit, clients, grille, report_result)), \
                patch.object(engine, "run_quality"), \
                patch.object(engine, "ALL_RULES",
                             [("SR001", first_rule), ("SR001", second_rule)]):
            result = engine.run_file("ventes.xlsx")

        self.assertEqual(result["par_regle"]["SR001"]["potentiel_max"], 12.0)

    def test_signals_and_csv_include_source_line_references(self):
        source_ref = {"invoice_number": "F-42", "line_number": 7}
        signal = {
            "regle": "SR010",
            "perimetre": "Client C-1 / SKU A-1",
            "nb_lignes": 1,
            "potentiel": 2.5,
            "confiance": 90,
            "detail": "Test",
            "lignes_sources": [source_ref],
        }
        result = {
            "fichier": "ventes.xlsx",
            "signaux": [signal],
            "exclusions": [],
        }

        with tempfile.TemporaryDirectory() as output_dir, \
                redirect_stdout(io.StringIO()):
            report._out("", result, output_dir)
            path = os.path.join(output_dir, "ventes_signaux.csv")
            with open(path, newline="", encoding="utf-8-sig") as file:
                rows = list(csv.DictReader(file, delimiter=";"))

        self.assertEqual(rows[0]["lignes_sources_json"],
                         '[{"invoice_number": "F-42", "line_number": 7}]')

    def test_console_output_escapes_characters_unavailable_in_encoding(self):
        class AsciiStream(io.StringIO):
            encoding = "ascii"

        stream = AsciiStream()
        with patch.object(report.sys, "stdout", stream):
            report._print("Δ prix")

        self.assertIn(r"\u0394", stream.getvalue())

    def test_rule_signal_keeps_invoice_and_line_number(self):
        line = SaleLine(invoice_number="F-42", line_number=7, invoice_date=None,
                        customer_id="C-1", sku="A-1")

        signal = _sig("SR001", "SKU A-1", [line], 1.0, 50, "Test")

        self.assertEqual(signal["lignes_sources"], [
            {"invoice_number": "F-42", "line_number": 7}
        ])

    def test_grouped_signal_keeps_all_source_line_references(self):
        lines = [
            SaleLine(invoice_number="F-1", line_number=1, invoice_date=None,
                     customer_id="C-1", sku="A-1", unit_price_net=5, quantity=1),
            SaleLine(invoice_number="F-2", line_number=4, invoice_date=None,
                     customer_id="C-1", sku="A-1", unit_price_net=6, quantity=1),
        ]
        products = {"A-1": Product("A-1", cout_cump_12m=10)}

        signals = sr010_vente_sous_cout(Context(lines, products, {}, []))

        self.assertEqual(signals[0]["lignes_sources"], [
            {"invoice_number": "F-1", "line_number": 1},
            {"invoice_number": "F-2", "line_number": 4},
        ])


if __name__ == "__main__":
    unittest.main()
