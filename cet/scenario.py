"""Étape 2 : le scénario du livre (une entrée par planche), généré puis éditable."""
from __future__ import annotations

import json
import os

from . import gemini
from .config import Config

SCHEMA = {
    "type": "object",
    "properties": {
        "titre": {"type": "string"},
        "planches": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "numero": {"type": "integer"},
                    "titre": {"type": "string"},
                    "lieu": {"type": "string"},
                    "scene": {"type": "string"},
                    "texte": {"type": "string"},
                    "cachettes": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"enfant": {"type": "string"}, "ou": {"type": "string"},
                                           "action": {"type": "string"}},
                            "required": ["enfant", "ou", "action"],
                        },
                    },
                    "objets": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"nom": {"type": "string"}, "visuel": {"type": "string"}},
                            "required": ["nom", "visuel"],
                        },
                    },
                },
                "required": ["numero", "titre", "lieu", "scene", "texte", "cachettes", "objets"],
            },
        },
    },
    "required": ["titre", "planches"],
}


def chemin(cfg: Config) -> str:
    return cfg.chemin("scenario.json")


def prompt_scenario(cfg: Config) -> str:
    noms = [e.nom for e in cfg.enfants]
    ages = ", ".join(f"{e.nom} ({e.age} ans)" if e.age else e.nom for e in cfg.enfants)
    n = cfg.nb_planches
    k = cfg.objets_par_planche
    if cfg.mode == "themes":
        trame = (
            "Chaque planche est un lieu indépendant, très différent des autres (par exemple : plage, "
            "marché, chantier, aquarium, gare, fête foraine, ferme, piscine, musée, montagne, bibliothèque, "
            "cuisine de restaurant, port, cirque, parc d'attractions, jungle, Pôle Nord, château, vaisseau "
            "spatial, fond marin). Le champ `texte` est une phrase ou deux qui présente le lieu avec humour "
            "et invite à chercher les enfants."
        )
        if cfg.themes:
            trame += " Utilise en priorité ces thèmes : " + ", ".join(cfg.themes) + "."
    else:
        pitch = cfg.histoire or (
            f"{' et '.join(noms)} partent pour une grande aventure et traversent des lieux "
            "foisonnants, chacun plus étonnant que le précédent."
        )
        trame = (
            f"Le livre raconte une histoire suivie de planche en planche : {pitch}\n"
            "Le champ `texte` est le texte de l'histoire pour cette planche : 2 à 4 phrases, au présent, "
            "adressées à un enfant de 4 à 8 ans, avec un rebondissement qui amène au lieu suivant. "
            "La dernière planche conclut l'histoire."
        )
        if cfg.themes:
            trame += " Lieux à inclure si possible : " + ", ".join(cfg.themes) + "."
    return (
        f"Tu écris le scénario d'un livre « cherche et trouve » personnalisé, en français, "
        f"dont les héros sont {ages}. Le livre a exactement {n} planches (double pages).\n{trame}\n\n"
        f"Pour chaque planche, donne :\n"
        f"- `titre` : court titre de la planche.\n"
        f"- `lieu` : le lieu en quelques mots. Toujours un lieu VASTE et ouvert, capable d'accueillir une "
        f"centaine de personnes (parc, plage, marché, gare, fête foraine, port, place de village, zoo, stade, "
        f"chantier, station de ski…) : jamais une pièce, un jardin de maison ou un petit intérieur. Si "
        f"l'histoire commence à la maison, situe la planche dans la rue ou le parc devant la maison.\n"
        f"- `scene` : description visuelle détaillée (5 à 8 phrases) pour l'illustrateur : une scène "
        f"FOISONNANTE vue légèrement en plongée, avec des dizaines de personnages secondaires (adultes, "
        f"enfants, animaux) occupés à des activités variées et amusantes, des détails partout, premier "
        f"plan et arrière-plan remplis. Décris les zones de la scène (gauche, centre, droite, haut, bas).\n"
        f"- `cachettes` : pour chacun des héros ({', '.join(noms)}), où il se cache précisément dans la "
        f"scène et ce qu'il fait : une cachette DISCRÈTE au milieu de la foule ou du décor (derrière un étal, "
        f"dans une file d'attente, à une fenêtre, sous un parasol), jamais en vedette ni en premier plan, jamais "
        f"en train de voler ou de dominer la scène, même si l'histoire parle d'eux. Varie les positions et les "
        f"zones d'une planche à l'autre.\n"
        f"- `objets` : exactement {k} objets à trouver, cohérents avec le lieu, chacun avec `nom` (2 ou 3 "
        f"mots, avec son article : « un ballon rouge ») et `visuel` (description précise pour le dessiner, "
        f"couleur et forme). Objets tous différents d'une planche à l'autre.\n"
        f"- `numero` de 1 à {n}.\n"
        f"Donne aussi un `titre` pour le livre, inspiré de : « {cfg.titre} »."
    )


def generer(cfg: Config, forcer: bool = False) -> dict:
    dest = chemin(cfg)
    if os.path.exists(dest) and not forcer:
        print(f"  scénario déjà présent : {dest} (utilise --forcer pour le régénérer)")
        return charger(cfg)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    print(f"  écriture du scénario ({cfg.nb_planches} planches, mode {cfg.mode})…")
    sc = gemini.texte_json(cfg.modeles.texte, prompt_scenario(cfg), SCHEMA)
    sc["planches"] = sorted(sc["planches"], key=lambda p: p["numero"])[: cfg.nb_planches]
    for i, p in enumerate(sc["planches"], 1):
        p["numero"] = i
        p["objets"] = p["objets"][: cfg.objets_par_planche]
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(sc, f, ensure_ascii=False, indent=2)
    print(f"  → {dest} ({len(sc['planches'])} planches). Tu peux l'éditer avant l'étape suivante.")
    return sc


def charger(cfg: Config) -> dict:
    p = chemin(cfg)
    if not os.path.exists(p):
        raise FileNotFoundError(f"Scénario absent ({p}) : lance d'abord `python3 cet.py scenario`.")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def scenario_factice(cfg: Config) -> dict:
    noms = [e.nom for e in cfg.enfants]
    lieux = ["la plage", "le marché", "la gare", "la fête foraine", "la ferme", "le musée",
             "la piscine", "le chantier", "le port", "le cirque"]
    planches = []
    for i in range(1, cfg.nb_planches + 1):
        lieu = lieux[(i - 1) % len(lieux)]
        planches.append({
            "numero": i, "titre": f"Planche {i}", "lieu": lieu,
            "scene": f"Scène foisonnante à {lieu}.",
            "texte": f"Aujourd'hui, {' et '.join(noms)} explorent {lieu}. Sauras-tu les retrouver ?",
            "cachettes": [{"enfant": n, "ou": "quelque part", "action": "se cache"} for n in noms],
            "objets": [{"nom": f"un objet {j}", "visuel": f"objet {j}"} for j in range(1, cfg.objets_par_planche + 1)],
        })
    return {"titre": cfg.titre, "planches": planches}
