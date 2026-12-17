from __future__ import annotations

import os
from dataclasses import dataclass, field

import yaml

STYLE_DEFAUT = (
    "Rendu 3D de film d'animation (type Pixar/DreamWorks), image de synthèse et non dessin : "
    "personnages aux grosses têtes et grands yeux expressifs, volumes doux et lisses, matières "
    "réalistes (tissu, plastique, bois), couleurs vives et saturées, éclairage chaleureux, "
    "netteté partout sans flou de profondeur."
)


@dataclass
class Enfant:
    nom: str
    photos: list[str] = field(default_factory=list)
    age: int | None = None
    description: str = ""
    tenue: str = ""
    identifiant: str = ""

    def __post_init__(self):
        if not self.identifiant:
            self.identifiant = "".join(
                c for c in self.nom.lower().replace("é", "e").replace("è", "e")
                .replace("ë", "e").replace("ï", "i").replace("ô", "o").replace("ç", "c")
                if c.isalnum()
            )


@dataclass
class Format:
    page_cm: tuple[float, float] = (21.0, 21.0)
    fond_perdu_mm: float = 3.0
    dpi: int = 300
    double_page: bool = True
    bande_cm: float = 3.6


@dataclass
class Modeles:
    texte: str = "gemini-3.1-flash-lite"  # texte et vision (vérification) ; gemini-2.5-flash n'est plus proposé
    image: str = "gemini-3-pro-image"
    taille_image: str | None = "2K"  # "1K", "2K", "4K" selon le modèle
    icones: str = "gemini-3.1-flash-image"  # modèle bon marché pour les bandes d'icônes


@dataclass
class Composition:
    """Réglages des planches composées (insertion: composition)."""
    feuilles: int = 5                 # feuilles de scénettes par planche (modèle bon marché)
    scenettes_par_feuille: int = 12   # scénettes par feuille, en `rangees` rangées
    rangees: int = 2
    taille_figurant: float = 1 / 12   # hauteur d'un adulte debout, en fraction de la hauteur de l'image
    taille_heros: float = 0.7         # hauteur des héros par rapport à un adulte (enfants)
    taille_objet: float = 0.35        # hauteur des objets à trouver par rapport à un adulte
    recouvrement: float = 0.18        # part d'un autocollant qui peut être recouverte par un autre


@dataclass
class Config:
    titre: str
    enfants: list[Enfant]
    mode: str = "histoire"  # "histoire" ou "themes"
    histoire: str = ""
    themes: list[str] = field(default_factory=list)
    nb_planches: int = 20
    objets_par_planche: int = 6
    style: str = STYLE_DEFAUT
    dedicace: str = ""
    insertion: str = "composition"  # "composition" (recommandé) ; "une_etape" : planche d'un bloc ; "deux_etapes" : foule puis retouche
    composition: Composition = field(default_factory=Composition)
    sortie: str = "sortie"
    format: Format = field(default_factory=Format)
    modeles: Modeles = field(default_factory=Modeles)
    racine: str = "."

    def chemin(self, *parties: str) -> str:
        return os.path.join(self.racine, self.sortie, *parties)


def charger(chemin: str) -> Config:
    with open(chemin, encoding="utf-8") as f:
        d = yaml.safe_load(f) or {}
    racine = os.path.dirname(os.path.abspath(chemin))
    enfants = [Enfant(**e) for e in d.get("enfants", [])]
    if not enfants:
        raise ValueError("Le fichier de configuration doit lister au moins un enfant.")
    for e in enfants:
        e.photos = [p if os.path.isabs(p) else os.path.join(racine, p) for p in e.photos]
    fmt = d.get("format", {}) or {}
    if "page_cm" in fmt:
        fmt["page_cm"] = tuple(fmt["page_cm"])
    mod = d.get("modeles", {}) or {}
    return Config(
        titre=d.get("titre") or "Cherche et trouve",
        enfants=enfants,
        mode=d.get("mode", "histoire"),
        histoire=d.get("histoire", "") or "",
        themes=d.get("themes", []) or [],
        nb_planches=int(d.get("nb_planches", 20)),
        objets_par_planche=int(d.get("objets_par_planche", 6)),
        style=d.get("style") or STYLE_DEFAUT,
        dedicace=d.get("dedicace", "") or "",
        insertion=d.get("insertion", "composition"),
        composition=Composition(**(d.get("composition", {}) or {})),
        sortie=d.get("sortie", "sortie"),
        format=Format(**fmt),
        modeles=Modeles(**mod),
        racine=racine,
    )
