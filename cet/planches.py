"""Étape 3 : les planches illustrées, les icônes des objets, et la vérification."""
from __future__ import annotations

import json
import os
import random

from PIL import Image, ImageDraw

from . import gemini, personnages
from .config import Config

RATIO_PLANCHE = "21:9"   # double page large ; "4:3" en mode simple page


def ratio_planche(cfg: Config) -> str:
    return RATIO_PLANCHE if cfg.format.double_page else "4:3"


def chemin_planche(cfg: Config, n: int) -> str:
    return cfg.chemin("planches", f"{n:02d}.png")


def chemin_icones(cfg: Config, n: int) -> str:
    return cfg.chemin("icones", f"{n:02d}.png")


def chemin_verif(cfg: Config, n: int) -> str:
    return cfg.chemin("verifications", f"{n:02d}.json")


# ---------------------------------------------------------------- planches

def prompt_planche(cfg: Config, planche: dict) -> str:
    refs = ", ".join(
        f"image {i + 1} = fiche de {e.nom}" for i, e in enumerate(cfg.enfants)
    )
    cachettes = "\n".join(
        f"- {c['enfant']} : {c['ou']} ; {c['action']}." for c in planche["cachettes"]
    )
    objets = "\n".join(f"- {o['nom']} : {o['visuel']}" for o in planche["objets"])
    orientation = (
        "Image très large (double page de livre) : la composition doit rester lisible si on la "
        "coupe en deux moitiés gauche/droite ; ne place rien d'important exactement au milieu."
        if cfg.format.double_page else "Image en format paysage."
    )
    return (
        f"Illustration pour un livre « cherche et trouve » pour enfants. Style : {cfg.style}\n"
        f"Les images de référence jointes sont les fiches des héros ({refs}). Reproduis-les "
        f"FIDÈLEMENT : même visage, cheveux, tenue, proportions.\n\n"
        f"LIEU : {planche['lieu']}.\nSCÈNE : {planche['scene']}\n\n"
        f"La scène est FOISONNANTE, vue en plongée, remplie de bord à bord par AU MOINS 60 personnages "
        f"secondaires variés (adultes, enfants, animaux) tous occupés, avec des détails drôles partout, "
        f"sans zone vide, sans ciel vide ni grand aplat. Tous les personnages sont dessinés PETITS (environ "
        f"un dixième de la hauteur de l'image), à la même échelle, aucun n'est en gros plan.\n\n"
        f"HÉROS À CACHER : ils sont AUSSI PETITS que les autres personnages, perdus dans la foule, jamais au "
        f"premier plan, jamais au centre de l'attention, partiellement masqués par le décor ou d'autres "
        f"personnages, mais visage entier visible et tenue reconnaissable. Il faut vraiment les chercher :\n"
        f"{cachettes}\n\n"
        f"OBJETS À CACHER (chacun UNE seule fois, entier, petit mais net, intégré naturellement) :\n{objets}\n\n"
        f"{orientation}\nPas de légende, pas de titre, pas de cadre ni bordure, pas de vignette : uniquement la "
        f"scène. Évite les enseignes et panneaux avec du texte ; si c'en est indispensable, des pictogrammes."
    )


def generer_planche(cfg: Config, planche: dict, fiches: list[str]) -> Image.Image:
    return gemini.image(
        cfg.modeles.image, prompt_planche(cfg, planche), references=fiches,
        ratio=ratio_planche(cfg), taille=cfg.modeles.taille_image,
    )


# ---------------------------------------------------------------- icônes

def prompt_icones(cfg: Config, planche: dict) -> str:
    objets = "\n".join(f"{i + 1}. {o['nom']} : {o['visuel']}" for i, o in enumerate(planche["objets"]))
    n = len(planche["objets"])
    return (
        f"Dessine ces {n} objets, dans ce style : {cfg.style}\n{objets}\n"
        f"Mise en page : les {n} objets alignés sur UNE seule ligne horizontale, dans cet ordre de gauche "
        f"à droite, chacun de même hauteur, bien séparés par un large espace blanc, aucun ne se touche, "
        f"tous centrés verticalement, sur un fond BLANC PUR uniforme. Chaque objet est vu de trois quarts, "
        f"entier, sans ombre portée, sans socle. Aucun texte, aucun chiffre, aucun cadre."
    )


def generer_icones(cfg: Config, planche: dict) -> Image.Image:
    return gemini.image(cfg.modeles.image, prompt_icones(cfg, planche), ratio="21:9")


def decouper_icones(bande: Image.Image, n: int, seuil: int = 235) -> list[Image.Image]:
    """Découpe une bande d'objets sur fond blanc en n vignettes (profil de colonnes)."""
    g = bande.convert("L")
    larg, haut = g.size
    px = g.load()
    colonnes = [any(px[x, y] < seuil for y in range(0, haut, 2)) for x in range(larg)]
    segments, debut = [], None
    for x, plein in enumerate(colonnes + [False]):
        if plein and debut is None:
            debut = x
        elif not plein and debut is not None:
            if x - debut > larg * 0.02:
                segments.append((debut, x))
            debut = None
    # Fusionne les petits segments voisins (un objet coupé en deux par un trou blanc).
    while len(segments) > n:
        ecarts = [(segments[i + 1][0] - segments[i][1], i) for i in range(len(segments) - 1)]
        _, i = min(ecarts)
        segments[i:i + 2] = [(segments[i][0], segments[i + 1][1])]
    if len(segments) != n:
        pas = larg / n
        segments = [(int(i * pas), int((i + 1) * pas)) for i in range(n)]
    vignettes = []
    for a, b in segments:
        v = bande.crop((a, 0, b, haut))
        boite = _boite_non_blanche(v, seuil)
        if boite:
            v = v.crop(boite)
        vignettes.append(v)
    return vignettes


def _boite_non_blanche(img: Image.Image, seuil: int):
    g = img.convert("L").point(lambda v: 255 if v < seuil else 0)
    boite = g.getbbox()
    if not boite:
        return None
    marge = max(4, int(0.03 * max(img.size)))
    return (max(0, boite[0] - marge), max(0, boite[1] - marge),
            min(img.width, boite[2] + marge), min(img.height, boite[3] + marge))


# ---------------------------------------------------------------- vérification

SCHEMA_VERIF = {
    "type": "object",
    "properties": {
        "heros": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "nom": {"type": "string"},
                    "present": {"type": "boolean"},
                    "ressemblance": {"type": "integer"},
                    "box_2d": {"type": "array", "items": {"type": "integer"}},
                    "commentaire": {"type": "string"},
                },
                "required": ["nom", "present", "ressemblance", "box_2d", "commentaire"],
            },
        },
        "objets": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "nom": {"type": "string"},
                    "present": {"type": "boolean"},
                    "box_2d": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["nom", "present", "box_2d"],
            },
        },
        "texte_parasite": {"type": "boolean"},
        "remarque": {"type": "string"},
    },
    "required": ["heros", "objets", "texte_parasite", "remarque"],
}


def verifier_planche(cfg: Config, planche: dict, image: Image.Image, fiches: list[str]) -> dict:
    noms = ", ".join(e.nom for e in cfg.enfants)
    objets = ", ".join(o["nom"] for o in planche["objets"])
    prompt = (
        f"La première image est une planche de « cherche et trouve ». Les images suivantes sont les fiches "
        f"des héros, dans l'ordre : {noms}.\n"
        f"1. Pour chaque héros, dis s'il est présent dans la planche (même visage, cheveux et tenue que sa "
        f"fiche), note la ressemblance de 0 à 10, et donne sa boîte englobante `box_2d` = [ymin, xmin, ymax, "
        f"xmax] en coordonnées normalisées de 0 à 1000 (ou [] s'il est absent). S'il apparaît plusieurs "
        f"fois, signale-le dans `commentaire`.\n"
        f"2. Pour chacun de ces objets : {objets}, dis s'il est présent et donne sa `box_2d`.\n"
        f"3. `texte_parasite` : y a-t-il du texte, des lettres ou des chiffres lisibles dans l'image ?\n"
        f"Sois strict : un héros ne compte comme présent que s'il est clairement reconnaissable."
    )
    return gemini.texte_json(cfg.modeles.texte, prompt, SCHEMA_VERIF,
                             images=[image] + fiches, temperature=0.1)


TAILLE_MAX_HEROS = 0.20  # hauteur maximale d'un héros, en fraction de la hauteur de l'image


def verif_acceptable(v: dict, cfg: Config) -> tuple[bool, str]:
    manquants = [h["nom"] for h in v["heros"] if not h["present"] or h["ressemblance"] < 5]
    trop_gros = [h["nom"] for h in v["heros"] if h["present"] and len(h.get("box_2d") or []) == 4
                 and (h["box_2d"][2] - h["box_2d"][0]) / 1000 > TAILLE_MAX_HEROS]
    objets_absents = [o["nom"] for o in v["objets"] if not o["present"]]
    raisons = []
    if manquants:
        raisons.append("héros absents ou peu ressemblants : " + ", ".join(manquants))
    if trop_gros:
        raisons.append("héros trop grands, pas assez cachés : " + ", ".join(trop_gros))
    if len(objets_absents) > max(1, len(v["objets"]) // 3):
        raisons.append("objets absents : " + ", ".join(objets_absents))
    # Du texte (enseignes, panneaux) n'est pas rejeté seul : c'est signalé pour contrôle à l'œil.
    if v.get("texte_parasite"):
        print("      (texte visible dans l'image : vérifie qu'il est lisible et sans faute)")
    return (not raisons, " ; ".join(raisons))


# ---------------------------------------------------------------- pipeline

def generer(cfg: Config, scenario: dict, numeros: list[int] | None = None,
            forcer: bool = False, verifier: bool = True, essais: int = 3) -> None:
    for d in ("planches", "icones", "verifications"):
        os.makedirs(cfg.chemin(d), exist_ok=True)
    fiches = personnages.fiches_existantes(cfg)
    for planche in scenario["planches"]:
        n = planche["numero"]
        if numeros and n not in numeros:
            continue
        dest = chemin_planche(cfg, n)
        if os.path.exists(dest) and not forcer:
            print(f"  [{n:02d}] déjà générée")
        else:
            for essai in range(1, essais + 1):
                print(f"  [{n:02d}] {planche['titre']} — génération (essai {essai})…")
                img = generer_planche(cfg, planche, fiches)
                if not verifier:
                    img.save(dest)
                    break
                v = verifier_planche(cfg, planche, img, fiches)
                ok, raison = verif_acceptable(v, cfg)
                with open(chemin_verif(cfg, n), "w", encoding="utf-8") as f:
                    json.dump(v, f, ensure_ascii=False, indent=2)
                if ok or essai == essais:
                    img.save(dest)
                    if not ok:
                        print(f"  [{n:02d}] conservée malgré : {raison} (à vérifier à l'œil)")
                    else:
                        print(f"  [{n:02d}] vérifiée ✔")
                    break
                print(f"  [{n:02d}] rejetée : {raison} → nouvel essai")
        dest_ic = chemin_icones(cfg, n)
        if os.path.exists(dest_ic) and not forcer:
            continue
        print(f"  [{n:02d}] icônes des objets…")
        generer_icones(cfg, planche).save(dest_ic)


def verifier_tout(cfg: Config, scenario: dict, numeros: list[int] | None = None) -> None:
    """Re-vérifie des planches existantes (après une retouche manuelle, par exemple)."""
    os.makedirs(cfg.chemin("verifications"), exist_ok=True)
    fiches = personnages.fiches_existantes(cfg)
    for planche in scenario["planches"]:
        n = planche["numero"]
        if numeros and n not in numeros:
            continue
        p = chemin_planche(cfg, n)
        if not os.path.exists(p):
            print(f"  [{n:02d}] pas de planche")
            continue
        v = verifier_planche(cfg, planche, Image.open(p), fiches)
        with open(chemin_verif(cfg, n), "w", encoding="utf-8") as f:
            json.dump(v, f, ensure_ascii=False, indent=2)
        ok, raison = verif_acceptable(v, cfg)
        print(f"  [{n:02d}] {'✔' if ok else '✘ ' + raison}")


def planches_factices(cfg: Config, scenario: dict) -> None:
    """Mode sans API : des planches de remplacement pour tester la mise en page."""
    for d in ("planches", "icones", "verifications", "personnages"):
        os.makedirs(cfg.chemin(d), exist_ok=True)
    for e in cfg.enfants:
        p = personnages.chemin_fiche(cfg, e)
        if not os.path.exists(p):
            personnages.fiche_factice(cfg, e).save(p)
    rng = random.Random(1)
    for planche in scenario["planches"]:
        n = planche["numero"]
        larg, haut = (2100, 900) if cfg.format.double_page else (1600, 1200)
        img = Image.new("RGB", (larg, haut), (rng.randint(60, 200), rng.randint(60, 200), rng.randint(60, 200)))
        d = ImageDraw.Draw(img)
        for _ in range(400):
            x, y = rng.randint(0, larg), rng.randint(0, haut)
            d.ellipse((x, y, x + 30, y + 30), fill=(rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255)))
        d.text((40, 40), f"Planche {n} — {planche['lieu']}", fill="white")
        img.save(chemin_planche(cfg, n))
        k = len(planche["objets"])
        bande = Image.new("RGB", (2100, 900), "white")
        d = ImageDraw.Draw(bande)
        for i in range(k):
            cx = int((i + 0.5) * 2100 / k)
            d.ellipse((cx - 120, 330, cx + 120, 570), fill=(rng.randint(0, 200), rng.randint(0, 200), rng.randint(0, 200)))
        bande.save(chemin_icones(cfg, n))
        verif = {
            "heros": [{"nom": e.nom, "present": True, "ressemblance": 8,
                       "box_2d": [rng.randint(100, 800), rng.randint(100, 800), 0, 0], "commentaire": ""}
                      for e in cfg.enfants],
            "objets": [], "texte_parasite": False, "remarque": "factice",
        }
        for h in verif["heros"]:
            h["box_2d"][2] = h["box_2d"][0] + 80
            h["box_2d"][3] = h["box_2d"][1] + 40
        with open(chemin_verif(cfg, n), "w", encoding="utf-8") as f:
            json.dump(verif, f, ensure_ascii=False, indent=2)
