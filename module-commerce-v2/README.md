# Probita — Module Commerce (Sales Decision Engine) V2

Module autonome d'analyse des ventes. Aucun lien de code avec le module
Procurement : le pont coûts passe uniquement par le référentiel produits
(colonnes `cout_cump_12m`, `cout_6m_recent`, `cout_6m_ant`).

## Démarrage

```bash
cd Projet_V2
python -m venv venv
# Windows :
venv\Scripts\activate
# macOS / Linux :
source venv/bin/activate

pip install -r requirements.txt
python main.py chemin\vers\un\jeu.xlsx
```

Exemples :
```bash
python main.py jeu-test-vente-1-modele.xlsx          # un classeur
python main.py jeux\ --out rapports                  # tous les .xlsx d'un dossier + exports CSV
python test_recette.py                              # recette sur les 5 jeux de test
python -m unittest discover -s tests -v             # tests unitaires et régressions
```

## Format d'entrée

Un classeur `.xlsx` avec **tout sur un seul onglet**, sections empilées :
1. « Référentiel produits (coûts issus du module Procurement) »
2. « Référentiel clients (pseudonymisés) »
3. « Grille tarifaire contractuelle »
4. « Lignes de factures de vente »

Le module lit le premier onglet et découpe les sections par leur libellé.

## Règles implémentées

SR001 dispersion prix, SR002 inter-segments, SR003 dérive client,
SR004 baisse anormale PV, SR005 baisse volume, SR006 remise hors seuil,
SR007 hors grille, SR008 dérive remises, SR009 dérogation récurrente,
SR010 vente sous coût, SR011 coût non répercuté (fenêtres 6+6 m),
SR012 érosion marge, SR013 client marge négative, SR014 concentration CA,
SR015 décroissance, SR016 écart grille. SR018 « mix » : DIFFÉRÉ.

Contrôles d'entrée : R-ENT-1 (colonnes obligatoires `customer_id` et
`unit_price_net` sinon rejet total), R-ENT-2 (lignes invalides exclues et
comptées), R-ENT-3 (doublons ignorés et journalisés), R-REM-1 (remise
inconnue = « Non analysable »), R-PREP-1 (SKU hors référentiel signalé),
R-PREP-2 (segment « Tous », jamais inventé).

## Doctrine (respectée par le code)

- Un signal n'est pas une garantie de gain.
- Les potentiels sont des BORNES MAX, jamais cumulées entre règles.
- Aucune valeur n'est inventée ; donnée manquante => « Non analysable ».
- Montants, pourcentages et confiance sont toujours séparés.
- Calcul 100 % déterministe ; l'humain décide.

## Sorties

- Console : DQ, confiance globale, exclusions, signaux (règle, périmètre,
  borne max en EUR, confiance, détail), synthèse par règle.
- CSV (`--out`) : `*_signaux.csv` et `*_rapport_qualite.csv`.
  Le CSV des signaux inclut les factures et numéros de ligne sources au format JSON.

## Points métier à confirmer

Sur le Jeu 1, SR002, SR009 et SR013 sont détectées en plus des signaux explicitement
attendus par la recette. Elles ne sont ni supprimées ni modifiées : leur usage doit
être confirmé par le commanditaire avant toute évolution de leurs règles.

## Structure

```
probita_commerce/
  model.py      structures (SaleLine, Product, Client, GridEntry, ImportReport)
  importer.py   lecture classeur un-onglet / CSV
  quality.py    contrôle qualité, DQ, exclusions
  rules.py      moteurs SR001-SR016 (+ paramètres P)
  engine.py     orchestration
  report.py    console + CSV
main.py         point d'entrée CLI
test_recette.py recette sur les 5 jeux
requirements.txt
```
