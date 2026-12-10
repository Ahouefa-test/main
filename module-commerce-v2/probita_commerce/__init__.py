# -*- coding: utf-8 -*-
"""Probita — Module Commerce (Sales Decision Engine) V2.

Paquet autonome : aucun lien avec le module Procurement.
Le pont coûts se fait uniquement via le référentiel produits (cout_*) importé.
"""
__version__ = "2.0"

from .model import SaleLine, Product, Client, GridEntry, ImportReport  # noqa
