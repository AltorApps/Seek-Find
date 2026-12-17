# Cherche et trouve personnalisé

Génère un livre « cherche et trouve » dont les héros sont tes enfants : une vingtaine de planches
foisonnantes (style film d'animation 3D), une histoire ou des thèmes, des objets cachés, les
solutions, et un PDF prêt à envoyer à un site d'impression de livres.

Les illustrations sont produites par l'API Gemini de Google (modèles image « Nano Banana ») à partir
de quelques photos de chaque enfant. L'outil, lui, orchestre : fiches de personnage, scénario,
planches, vérification automatique, icônes des objets, mise en page avec fond perdu.

## Installation

```bash
pip install -r requirements.txt
sudo apt install poppler-utils      # facultatif : aperçu HTML des pages (pdftoppm)
export GEMINI_API_KEY=...            # clé Google AI Studio : https://aistudio.google.com/apikey
```

## Utilisation

1. Mets 2 ou 3 photos nettes de chaque enfant (visage bien visible) dans `photos/`.
2. Édite `livre.yaml` : prénoms, âges, photos, tenue de chaque héros, mode (`histoire` ou `themes`),
   nombre de planches, format de page.
3. Lance les étapes, dans l'ordre (chaque étape reprend où elle s'est arrêtée) :

```bash
python3 cet.py personnages   # sortie/personnages/<enfant>.png  → regarde si la ressemblance te va
python3 cet.py scenario      # sortie/scenario.json             → relis, corrige, réordonne à ta guise
python3 cet.py planches      # sortie/planches/NN.png + icônes + vérifications
python3 cet.py pdf           # sortie/livre-interieur.pdf, sortie/livre-couverture.pdf, sortie/apercu/index.html
```

ou tout d'un coup : `python3 cet.py tout`.

Options utiles :

- `--forcer` régénère ce qui existe déjà (une fiche qui ne ressemble pas, une planche ratée).
- `--numeros 3,7-9` limite `planches`/`verifier` à certaines planches.
- `--essais 3` : nombre de tentatives par planche quand la vérification la rejette (héros absent,
  trop d'objets manquants, texte parasite).
- `--sans-verif` saute la vérification (moins cher, moins sûr).
- `--lot` envoie les images par l'API Batch de Gemini : environ moitié prix, mais le résultat arrive
  en différé (quelques minutes à quelques heures) ; la commande attend et affiche l'état du lot.
- `--sans-api tout` fabrique un livre factice pour contrôler la mise en page sans clé.
- `python3 cet.py modeles` liste les modèles disponibles avec ta clé.

## Planches composées (méthode par défaut)

Demandée d'un bloc au modèle, une planche plafonne vers 40 à 60 personnages, les copie-colle et dessine
parfois les héros en double. La méthode `insertion: composition` fabrique donc la planche par morceaux :

1. une **feuille de poses** par héros (8 poses sur fond magenta, à partir de sa fiche), générée une fois
   pour tout le livre, détourée et découpée ;
2. un **décor** du lieu sans aucun personnage (modèle pro, 4K) ;
3. des **feuilles de scénettes** (12 par feuille, 5 feuilles par planche, modèle bon marché), détourées
   et découpées en autocollants ; les **objets** à trouver sur une feuille blanche, réutilisée pour la bande ;
4. le modèle vision repère les **zones de sol** du décor, et le code pose tout le monde les pieds dedans,
   plus petit en haut (loin) et plus grand en bas (près), avec une ombre au sol : héros uniques et petits par
   construction, foule dense et variée, solutions exactes, aucune vérification ni relance.

Coût par planche : 1 décor pro + 6 feuilles flash + 1 appel texte, soit environ 0,35 € en direct et la
moitié avec `--lot`. Réglages dans `livre.yaml`, section `composition`.

## Ce qu'il faut savoir

- **Ressemblance.** Commence par `personnages` seul et juge les fiches. Relance avec `--forcer`,
  ajoute une photo ou précise `description:` tant que ce n'est pas bon : toutes les planches
  partent de ces fiches. Une tenue fixe et très colorée aide beaucoup à retrouver les enfants.
- **Vérification.** Après chaque planche, le modèle texte relit l'image avec les fiches et dit si
  chaque héros est présent et reconnaissable, quels objets manquent, et s'il y a du texte parasite.
  Il donne aussi la position des héros, utilisée pour entourer les solutions en fin de livre.
  C'est un garde-fou, pas une garantie : regarde chaque planche avant d'imprimer.
- **Modèle image.** Testé en décembre 2025 : `gemini-3.1-flash-image` donne un rendu plutôt « dessin »
  et met les héros en vedette ; `gemini-3-pro-image` donne le rendu 3D attendu. Dans les deux cas, les
  héros ressortent souvent trop grands : la vérification rejette la planche (hauteur > 18 % de l'image)
  et relance, jusqu'à `--essais`. Si ça persiste, essaie `insertion: deux_etapes` : la foule est générée sans les
  héros, puis ils sont insérés en retouche (un seul essai fait : la retouche n'avait inséré personne,
  la vérification a bien rejeté ; à retravailler avant de s'y fier).
- **Résolution.** En `taille_image: "2K"`, une planche fait 3168 × 1344 px, soit environ 190 dpi sur
  une double page de 42 cm : correct. `"4K"` donne la vraie qualité d'impression (300 dpi), plus cher.
- **Coût.** Par planche : 1 image pro + 1 bande d'icônes (modèle flash, réglable avec `modeles.icones`)
  + 1 vérification (texte, négligeable), plus les reprises (`--essais`, 2 par défaut). Ordre de grandeur
  pour 20 planches en pro 2K : 8 à 12 € en direct, environ la moitié avec `--lot`. La 4K coûte à peu
  près le double de la 2K. Tarifs : https://ai.google.dev/pricing.
- **Fichiers pour l'imprimeur.** `livre-interieur.pdf` (pages avec fond perdu de 3 mm, nombre de pages
  multiple de 4) et `livre-couverture.pdf` (première et quatrième de couverture, sans dos : la plupart
  des sites calculent le dos eux-mêmes ou fournissent un gabarit). Règle `format:` sur les consignes
  du site choisi (taille, fond perdu, dpi, couverture).
- **Photos des enfants.** Elles sont envoyées à l'API Google pour créer les fiches. Vérifie les
  conditions d'utilisation des données de ton compte (l'API payante n'entraîne pas les modèles sur
  tes données, contrairement à l'offre gratuite d'AI Studio : lis les conditions en vigueur).

## Structure

```
cet.py              ligne de commande
cet/config.py       lecture de livre.yaml
cet/gemini.py       appels à l'API (texte JSON, image, vision)
cet/personnages.py  fiches de personnage
cet/scenario.py     scénario (histoire ou thèmes), JSON éditable
cet/planches.py     planches d'un bloc, icônes, vérification, mode factice
cet/composition.py  planches composées : sprites, décor, scénettes, zones de sol, assemblage
cet/pdf.py          mise en page (reportlab), couverture, solutions
cet/apercu.py       aperçu HTML des pages
```
