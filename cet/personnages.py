"""Étape 1 : une fiche de personnage par enfant, à partir de ses photos."""
from __future__ import annotations

import os

from PIL import Image

from . import gemini
from .config import Config, Enfant


def chemin_fiche(cfg: Config, e: Enfant) -> str:
    return cfg.chemin("personnages", f"{e.identifiant}.png")


def prompt_fiche(cfg: Config, e: Enfant) -> str:
    age = f", {e.age} ans" if e.age else ""
    desc = f" Traits à conserver : {e.description}." if e.description else ""
    tenue = e.tenue or "une tenue simple et très reconnaissable, aux couleurs vives"
    return (
        f"Les photos jointes montrent un enfant prénommé {e.nom}{age}. "
        f"Crée une FICHE DE PERSONNAGE (character sheet) de cet enfant dans ce style : {cfg.style}\n"
        f"Le personnage doit être immédiatement reconnaissable : même visage, même coupe et couleur "
        f"de cheveux, mêmes yeux, même teint, même sourire, mêmes lunettes ou signes particuliers "
        f"que sur les photos.{desc}\n"
        f"Il porte TOUJOURS la même tenue : {tenue}.\n"
        f"Mise en page de la fiche : fond blanc uni, le personnage en pied vu de face au centre, "
        f"vu de profil à gauche, de dos à droite, et en bas trois gros plans du visage avec des "
        f"expressions différentes (joyeux, surpris, concentré). Pas de texte, pas de légende, pas de décor."
    )


def generer(cfg: Config, forcer: bool = False) -> dict[str, str]:
    os.makedirs(cfg.chemin("personnages"), exist_ok=True)
    fiches = {}
    for e in cfg.enfants:
        dest = chemin_fiche(cfg, e)
        if os.path.exists(dest) and not forcer:
            print(f"  [{e.nom}] fiche déjà présente : {dest}")
            fiches[e.identifiant] = dest
            continue
        if not e.photos:
            raise ValueError(f"Aucune photo pour {e.nom} : renseigne `photos:` dans la configuration.")
        for p in e.photos:
            if not os.path.exists(p):
                raise FileNotFoundError(f"Photo introuvable pour {e.nom} : {p}")
        print(f"  [{e.nom}] génération de la fiche à partir de {len(e.photos)} photo(s)…")
        img = gemini.image(
            cfg.modeles.image, prompt_fiche(cfg, e), references=e.photos, ratio="1:1",
            taille=cfg.modeles.taille_image,
        )
        img.save(dest)
        fiches[e.identifiant] = dest
        print(f"  [{e.nom}] → {dest}")
    return fiches


def fiches_existantes(cfg: Config) -> list[str]:
    chemins = []
    for e in cfg.enfants:
        p = chemin_fiche(cfg, e)
        if not os.path.exists(p):
            raise FileNotFoundError(
                f"Fiche de {e.nom} absente ({p}) : lance d'abord `python3 cet.py personnages`."
            )
        chemins.append(p)
    return chemins


def fiche_factice(cfg: Config, e: Enfant) -> Image.Image:
    """Fiche de remplacement pour le mode sans API."""
    from PIL import ImageDraw
    img = Image.new("RGB", (1024, 1024), "white")
    d = ImageDraw.Draw(img)
    d.ellipse((312, 200, 712, 600), fill=(240, 180, 120))
    d.rectangle((412, 600, 612, 900), fill=(60, 120, 220))
    d.text((440, 940), e.nom, fill="black")
    return img
