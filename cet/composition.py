"""Planches composées : décor + autocollants (scénettes, objets) + héros détourés, assemblés par le code.

Pourquoi : demandé d'un bloc, le modèle image plafonne vers 40 à 60 personnages, les copie-colle et
dessine parfois les héros deux fois. Ici chaque élément est généré séparément sur fond uni, détouré,
puis posé par le code : les héros sont uniques et petits par construction, la foule est dense et
variée, les solutions sont exactes. Aucune vérification ni relance : chaque image n'est payée qu'une fois.
"""
from __future__ import annotations

import json
import os
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import gemini, personnages, planches
from .config import Config

FOND = (255, 0, 255)  # magenta : rare dans les personnages, facile à détourer

POSES = [
    "marche vers la gauche", "court vers la droite", "accroupi en train de ramasser quelque chose",
    "debout, montre quelque chose du doigt", "saute les bras en l'air", "assis par terre",
    "de dos, regarde au loin", "debout de trois quarts, mains sur les hanches",
]


# ---------------------------------------------------------------- chemins

def chemin_sprites(cfg: Config, identifiant: str) -> str:
    return cfg.chemin("sprites", f"{identifiant}.png")


def chemin_decor(cfg: Config, n: int) -> str:
    return cfg.chemin("decors", f"{n:02d}.png")


def chemin_feuille(cfg: Config, n: int, k: int) -> str:
    return cfg.chemin("feuilles", f"{n:02d}-{k}.png")


def chemin_objets(cfg: Config, n: int) -> str:
    return cfg.chemin("feuilles", f"{n:02d}-objets.png")


# ---------------------------------------------------------------- prompts

def _tenues(cfg: Config) -> str:
    return " ; ".join(f"{e.nom} : {e.tenue}" for e in cfg.enfants if e.tenue)


def _fond_txt() -> str:
    return ("Fond MAGENTA vif (#FF00FF) parfaitement uni et plat sur toute l'image, sans dégradé, sans "
            "texture, sans ombre portée ni reflet magenta sur les sujets, sans contour blanc autour d'eux.")


def prompt_sprites(cfg: Config, e) -> str:
    poses = "\n".join(f"{i + 1}. {p}" for i, p in enumerate(POSES))
    return (
        f"Feuille de poses (sprite sheet) du personnage de la fiche jointe, prénommé {e.nom}. Style : {cfg.style}\n"
        f"Reproduis FIDÈLEMENT son visage, ses cheveux et sa tenue ({e.tenue}). Dessine-le {len(POSES)} fois, "
        f"en pied, dans ces poses, alignées sur UNE SEULE rangée horizontale, dans cet ordre :\n{poses}\n"
        f"Même échelle pour toutes les poses, personnages bien séparés par un large espace, aucun ne se touche, "
        f"vus en légère plongée (comme depuis un balcon). Uniquement ces {len(POSES)} personnages en pied : pas de "
        f"gros plan de visage, pas de vignette, rien d'autre. {_fond_txt()} Aucun texte, aucun chiffre, aucun cadre."
    )


def prompt_decor(cfg: Config, planche: dict) -> str:
    return (
        f"Décor pour une planche de « cherche et trouve » (type Où est Charlie). Style : {cfg.style}\n"
        f"LIEU : {planche['lieu']}.\nAMBIANCE : {planche['scene']}\n"
        f"Vue en forte plongée (environ 45 degrés, comme depuis le toit d'un immeuble), image très large "
        f"(double page). ÉCHELLE : c'est un GRAND espace vu de LOIN, qui pourra accueillir une centaine de "
        f"personnes ; un adulte debout y ferait environ 1/{round(1 / cfg.composition.taille_figurant)} de la "
        f"hauteur de l'image, donc une table, un banc, une voiture ou un stand font au plus 1/12 de la LARGEUR "
        f"de l'image, et il y en a beaucoup. Jamais de mobilier ou d'objet en gros plan.\n"
        f"Le décor est RICHE et rempli de bord à bord : des dizaines de petits éléments (stands, meubles, "
        f"véhicules, végétation, jouets, bâtiments, allées, bassins, clôtures…) avec beaucoup de détails. "
        f"Le sol doit rester visible et praticable sur de grandes zones (allées, pelouses, places, sable), car "
        f"des personnages y seront ajoutés ensuite. Pas de ciel ou seulement une fine bande tout en haut.\n"
        f"IMPORTANT : STRICTEMENT AUCUN personnage, AUCUN animal, AUCUNE silhouette, AUCUN visage, nulle part. "
        f"Pas de légende, pas de titre, pas de cadre, aucun texte lisible (pictogrammes seulement si indispensable)."
    )


def prompt_feuille(cfg: Config, planche: dict, k: int, nb: int, rangees: int) -> str:
    par_rangee = nb // rangees
    exemples = [
        "quelqu'un qui tombe", "une dispute amusante", "un pique-nique", "un chien qui vole une saucisse",
        "un musicien", "un livreur débordé", "un enfant qui pleure pour une glace", "un vieux monsieur endormi",
        "une partie de ballon", "un photographe", "une poussette qui s'échappe", "un chat sur une tête",
        "un couple qui danse", "un jongleur", "une mamie qui tricote", "des enfants qui jouent à cache-cache",
    ]
    rng = random.Random(1000 * planche["numero"] + k)
    rng.shuffle(exemples)
    return (
        f"Planche de personnages pour un livre « cherche et trouve ». Style : {cfg.style}\n"
        f"Dessine {nb} petites SCÉNETTES indépendantes, disposées en {rangees} rangées de {par_rangee}, bien "
        f"espacées, aucune ne touche une autre. Chaque scénette montre 1 à 3 personnages (adultes, enfants, "
        f"personnes âgées, parfois un animal) occupés à une action drôle ou étonnante en rapport avec ce lieu : "
        f"{planche['lieu']} ({planche['scene'][:200]}). Idées, à varier librement : {', '.join(exemples[:8])}.\n"
        f"Tous les personnages de la feuille sont DIFFÉRENTS les uns des autres : âges, corpulences, couleurs "
        f"de peau, coiffures et couleurs de cheveux, lunettes, chapeaux, barbes, vêtements de couleurs et de "
        f"motifs variés. Aucun visage ni tenue répétés. Tous en pied, à la même échelle, vus en légère plongée "
        f"(comme depuis un balcon), avec seulement l'accessoire qu'ils tiennent ou sur lequel ils sont assis, "
        f"sans décor autour.\n"
        f"INTERDIT : toute tenue ressemblant à celles-ci ({_tenues(cfg)}).\n"
        f"{_fond_txt()} Les personnages sont posés directement sur le fond : AUCUN contour blanc, aucun bord "
        f"de découpe, aucun halo, aucune vignette. Aucun texte, aucun chiffre, aucun cadre."
    )


def prompt_objets(cfg: Config, planche: dict) -> str:
    objets = "\n".join(f"{i + 1}. {o['nom']} : {o['visuel']}" for i, o in enumerate(planche["objets"]))
    n = len(planche["objets"])
    return (
        f"Dessine ces {n} objets, dans ce style : {cfg.style}\n{objets}\n"
        f"Mise en page : les {n} objets alignés sur UNE seule ligne horizontale, dans cet ordre de gauche à "
        f"droite, chacun de même hauteur, bien séparés par un large espace blanc, aucun ne se touche, tous "
        f"centrés verticalement, sur un fond BLANC PUR uniforme. Chaque objet est vu de trois quarts en légère "
        f"plongée, entier, sans ombre portée, sans socle. Les objets eux-mêmes ne contiennent aucune zone "
        f"blanche (remplace le blanc par du crème ou du gris clair). Aucun texte, aucun chiffre, aucun cadre."
    )


SCHEMA_SOL = {
    "type": "object",
    "properties": {
        "horizon": {"type": "integer"},
        "sol": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
    },
    "required": ["horizon", "sol"],
}


def zones_sol(cfg: Config, decor: Image.Image) -> list[tuple[float, float, float, float]]:
    """Rectangles (fractions ymin, xmin, ymax, xmax) du sol où des personnages debout peuvent se tenir,
    repérés sur le décor par le modèle vision. Un seul appel texte par planche, quasi gratuit."""
    prompt = (
        "Cette image est le décor d'une planche de « cherche et trouve », vu en plongée, sans personnages. "
        "Des personnages debout vont y être posés : indique où ils peuvent avoir les pieds.\n"
        "`sol` : liste de 25 à 45 rectangles `[ymin, xmin, ymax, xmax]` en coordonnées normalisées de 0 à 1000, "
        "couvrant le SOL PRATICABLE : pelouse, allées, sable, terrasses, places, ponts, plages, planchers. "
        "Préfère beaucoup de rectangles petits ou moyens qui épousent les zones de sol, plutôt que quelques "
        "grands. EXCLUS : ciel, eau, toits, dessus des tables et des meubles, arbres, massifs de fleurs, murs, "
        "clôtures, véhicules, bâtiments.\n"
        "`horizon` : ordonnée (0 à 1000) au-dessus de laquelle il n'y a plus de sol (ciel, fond lointain)."
    )
    try:
        rep = gemini.texte_json(cfg.modeles.texte, prompt, SCHEMA_SOL, images=[decor], temperature=0.1, max_px=2048)
        boites = [tuple(v / 1000 for v in b) for b in rep.get("sol", []) if len(b) == 4]
        boites = [(y0, x0, y1, x1) for y0, x0, y1, x1 in boites if y1 > y0 + 0.01 and x1 > x0 + 0.01]
        horizon = max(0.0, min(0.6, rep.get("horizon", 0) / 1000))
    except gemini.ErreurGemini as e:
        print(f"  (zones de sol non obtenues : {e}) → toute la moitié basse")
        boites, horizon = [], 0.25
    if len(boites) < 5:
        boites = [(max(horizon, 0.3), 0.0, 1.0, 1.0)]
    return boites


# ---------------------------------------------------------------- détourage et découpe

def couleur_fond(img: Image.Image) -> tuple[int, int, int]:
    """Couleur réelle du fond : médiane des pixels du bord (le modèle ne rend pas un magenta exact)."""
    a = np.asarray(img.convert("RGB"))
    bord = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    return tuple(int(v) for v in np.median(bord, axis=0))


def detourer(img: Image.Image, fond: tuple[int, int, int] | None = None) -> Image.Image:
    """Rend le fond uni transparent (clé chromatique douce) et corrige la teinte des bords."""
    fond = fond or couleur_fond(img)
    rgb = np.asarray(img.convert("RGB")).astype(np.float32)
    f = np.array(fond, dtype=np.float32)
    dist = np.abs(rgb - f).sum(axis=2)
    alpha = np.clip((dist - 70) / 110, 0, 1)
    # Un pixel de bord est un mélange personnage/fond : on retire la part de fond.
    a3 = alpha[..., None]
    sans_fond = np.where(a3 > 0.02, (rgb - (1 - a3) * f) / np.maximum(a3, 0.02), rgb)
    sans_fond = np.clip(sans_fond, 0, 255)
    out = np.dstack([sans_fond, alpha * 255]).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def _composantes(masque: np.ndarray) -> list[np.ndarray]:
    """Composantes connexes (8-connexité) d'un masque booléen, par remplissage itératif avec numpy."""
    restant = masque.copy()
    composantes = []
    while True:
        graines = np.argwhere(restant)
        if not len(graines):
            break
        comp = np.zeros_like(restant)
        comp[tuple(graines[0])] = True
        while True:
            # Dilatation d'un pixel dans les 8 directions, limitée au masque restant.
            d = comp.copy()
            d[1:, :] |= comp[:-1, :]
            d[:-1, :] |= comp[1:, :]
            d[:, 1:] |= comp[:, :-1]
            d[:, :-1] |= comp[:, 1:]
            d[1:, 1:] |= comp[:-1, :-1]
            d[1:, :-1] |= comp[:-1, 1:]
            d[:-1, 1:] |= comp[1:, :-1]
            d[:-1, :-1] |= comp[1:, 1:]
            d &= restant
            if d.sum() == comp.sum():
                break
            comp = d
        composantes.append(comp)
        restant &= ~comp
    return composantes


def decouper_autocollants(img: Image.Image, mini_frac: float = 0.03, erosion: float = 0.012,
                        debris: float = 0.0) -> list[Image.Image]:
    """Découpe une feuille détourée (RGBA) en autocollants, un par composante connexe.
    Le masque est d'abord légèrement érodé pour séparer des figures qui se frôlent (main, pied) ;
    chaque autocollant est masqué par sa propre composante (dilatée) pour ne pas emporter le voisin."""
    alpha_img = img.getchannel("A")
    w, h = img.size
    echelle = max(1, round(max(w, h) / 800))          # travail en réduit pour aller vite
    petit = alpha_img.resize((w // echelle, h // echelle), Image.BOX)
    rayon = max(1, round(h * erosion / echelle))      # érosion : sépare des figures qui se frôlent
    erode = petit.point(lambda v: 255 if v > 128 else 0).filter(ImageFilter.MinFilter(2 * rayon + 1))
    masque = np.asarray(erode) > 0
    autocollants = []
    for comp in _composantes(masque):
        ys, xs = np.where(comp)
        if (ys.max() - ys.min() + 1) * echelle < h * mini_frac:
            continue
        # Masque de la composante, dilaté pour récupérer la bordure érodée, remis à l'échelle.
        m = Image.fromarray((comp * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * rayon + 3))
        m = m.resize((w, h), Image.BILINEAR)
        morceau = img.copy()
        morceau.putalpha(Image.fromarray(np.minimum(np.asarray(alpha_img), np.asarray(m)).astype(np.uint8)))
        boite = morceau.getbbox()
        if boite and (boite[3] - boite[1]) >= h * mini_frac and (boite[2] - boite[0]) >= 8:
            morceau = morceau.crop(boite)
            morceau.info["x"] = boite[0]  # position d'origine, pour garder l'ordre gauche → droite
            autocollants.append(morceau)
    autocollants.sort(key=lambda a: -a.height)
    if autocollants and debris:
        plus_grand = autocollants[0].height
        autocollants = [a for a in autocollants if a.height >= debris * plus_grand]
    return autocollants


def avec_hauteur_relative(autocollants: list[Image.Image], plancher: float = 0.3) -> list[tuple[Image.Image, float]]:
    """(image, hauteur relative au plus grand de la feuille) : le plus grand est un adulte debout,
    un enfant ou un personnage assis reste plus petit, un accessoire isolé plus petit encore."""
    if not autocollants:
        return []
    h_max = max(a.height for a in autocollants)
    return [(a, max(plancher, a.height / h_max)) for a in autocollants]


# ---------------------------------------------------------------- génération des images

def _images(demandes: dict[str, tuple[str, dict]], lot: bool) -> dict[str, Image.Image]:
    """{clé: (modèle, corps de requête)} → {clé: image}, en direct ou par lots (un lot par modèle)."""
    resultat: dict[str, Image.Image] = {}
    if not lot:
        for cle, (modele, corps) in demandes.items():
            print(f"    {cle} ({modele})…", flush=True)
            resultat[cle] = gemini.image_depuis_reponse(gemini._appel(modele, corps))
        return resultat
    par_modele: dict[str, dict[str, dict]] = {}
    for cle, (modele, corps) in demandes.items():
        par_modele.setdefault(modele, {})[cle] = corps
    operations = {m: gemini.lot_soumettre(m, reqs, f"composition-{m}") for m, reqs in par_modele.items()}
    for m, op in operations.items():
        print(f"    lot {m} : {len(par_modele[m])} image(s), {op}", flush=True)
    for m, op in operations.items():
        for cle, rep in gemini.lot_attendre(op).items():
            try:
                resultat[cle] = gemini.image_depuis_reponse(rep)
            except gemini.ErreurGemini as e:
                print(f"    {cle} : échec dans le lot ({e}) → génération directe")
                resultat[cle] = gemini.image_depuis_reponse(gemini._appel(m, par_modele[m][cle]))
    return resultat


def _taille_flash(cfg: Config) -> str | None:
    """Taille demandée aux modèles bon marché : la même que la planche, plafonnée à 2K."""
    return "2K" if cfg.modeles.taille_image in ("2K", "4K") else cfg.modeles.taille_image


def sprites_heros(cfg: Config, lot: bool = False) -> dict[str, list[Image.Image]]:
    """Une feuille de poses par héros (générée une seule fois pour tout le livre), détourée et découpée."""
    os.makedirs(cfg.chemin("sprites"), exist_ok=True)
    fiches = {e.identifiant: p for e, p in zip(cfg.enfants, personnages.fiches_existantes(cfg))}
    demandes = {}
    for e in cfg.enfants:
        if not os.path.exists(chemin_sprites(cfg, e.identifiant)):
            demandes[e.identifiant] = (cfg.modeles.image, gemini.requete_image(
                prompt_sprites(cfg, e), references=[fiches[e.identifiant]], ratio="21:9",
                taille=_taille_flash(cfg)))
    if demandes:
        print(f"  sprites des héros : {', '.join(demandes)}")
        for ident, img in _images(demandes, lot).items():
            img.save(chemin_sprites(cfg, ident))
    poses = {}
    for e in cfg.enfants:
        feuille = detourer(Image.open(chemin_sprites(cfg, e.identifiant)))
        morceaux = decouper_autocollants(feuille, mini_frac=0.25)
        if not morceaux:
            raise gemini.ErreurGemini(f"Aucune pose détourée pour {e.nom} : regarde {chemin_sprites(cfg, e.identifiant)}")
        poses[e.identifiant] = avec_hauteur_relative(morceaux, plancher=0.6)
        print(f"  [{e.nom}] {len(morceaux)} pose(s) détourée(s)")
    return poses


# ---------------------------------------------------------------- composition

class _Placeur:
    """Pose des autocollants les pieds sur le sol praticable, sans trop se chevaucher, en couvrant
    toutes les zones de sol (tirage pondéré vers les cases encore peu occupées)."""

    def __init__(self, largeur: int, hauteur: int, sol: list[tuple[float, float, float, float]],
                 rng: random.Random):
        self.w, self.h = largeur, hauteur
        self.rng = rng
        self.sol = [(int(x0 * largeur), int(y0 * hauteur), int(x1 * largeur), int(y1 * hauteur))
                    for y0, x0, y1, x1 in sol]
        self.aires = [max(1, (b[2] - b[0]) * (b[3] - b[1])) for b in self.sol]
        self.boites: list[tuple[int, int, int, int]] = []
        self.protegees: list[tuple[int, int, int, int]] = []  # têtes des héros : jamais recouvertes
        self.cases = (10, 20)
        self.occupation = np.zeros(self.cases)

    @staticmethod
    def _inter(a, b) -> float:
        x0, y0 = max(a[0], b[0]), max(a[1], b[1])
        x1, y1 = min(a[2], b[2]), min(a[3], b[3])
        return max(0, x1 - x0) * max(0, y1 - y0)

    def _case(self, x: float, y: float) -> tuple[int, int]:
        return (min(self.cases[0] - 1, max(0, int(y * self.cases[0] / self.h))),
                min(self.cases[1] - 1, max(0, int(x * self.cases[1] / self.w))))

    def pieds(self) -> tuple[int, int]:
        """Un point du sol, en privilégiant les cases peu occupées."""
        for _ in range(30):
            b = self.rng.choices(self.sol, weights=self.aires)[0]
            fx = self.rng.randint(b[0], max(b[0], b[2]))
            fy = self.rng.randint(b[1], max(b[1], b[3]))
            occ = self.occupation[self._case(fx, fy)]
            if self.rng.random() < 1 / (1 + occ) ** 2:
                return fx, fy
        return fx, fy

    def placer(self, lw: int, lh: int, recouvrement_max: float = 0.18, protege: bool = False,
               eviter_centre: bool = False, essais: int = 60) -> tuple[int, int] | None:
        aire = lw * lh
        for essai in range(essais):
            fx, fy = self.pieds()
            if eviter_centre and abs(fx - self.w / 2) < self.w * 0.06:
                continue
            x, y = fx - lw // 2, fy - lh
            x = max(-lw // 5, min(self.w - lw + lw // 5, x))
            y = max(-lh // 10, y)
            boite = (x, y, x + lw, y + lh)
            tolerance = recouvrement_max * (1 + essai / essais)
            if any(self._inter(boite, b) / aire > tolerance for b in self.boites):
                continue
            if any(self._inter(boite, p) > 0 for p in self.protegees):
                continue
            self.boites.append(boite)
            if protege:
                self.protegees.append((x, y, x + lw, y + int(lh * 0.55)))
            self.occupation[self._case(fx, fy)] += 1
            return x, y
        return None


def perspective(fy: float, hauteur: int) -> float:
    """Facteur d'échelle selon la profondeur : plus petit en haut (loin), plus grand en bas (près)."""
    return 0.72 + 0.56 * (fy / hauteur)


def _redimensionner(img: Image.Image, hauteur: int) -> Image.Image:
    return img.resize((max(1, int(img.width * hauteur / img.height)), hauteur), Image.LANCZOS)


def _ombre(toile: Image.Image, x: int, y: int, lw: int, lh: int) -> None:
    ombre = Image.new("RGBA", (lw + lw // 2, lh // 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(ombre)
    d.ellipse((lw // 4, 0, lw // 4 + lw, lh // 4), fill=(0, 0, 0, 80))
    ombre = ombre.filter(ImageFilter.GaussianBlur(max(2, lh // 40)))
    toile.alpha_composite(ombre, (x - lw // 4, y + lh - lh // 6))


def composer(cfg: Config, planche: dict, decor: Image.Image, autocollants: list[tuple[Image.Image, float]],
             objets: list[Image.Image], poses: dict[str, list[tuple[Image.Image, float]]],
             sol: list[tuple[float, float, float, float]]) -> tuple[Image.Image, dict]:
    """Assemble la planche ; renvoie l'image et la « vérification » exacte (positions des héros et objets)."""
    comp = cfg.composition
    rng = random.Random(planche["numero"] * 7919)
    toile = decor.convert("RGBA")
    W, H = toile.size
    base = int(H * comp.taille_figurant)  # hauteur d'un adulte debout, au milieu de l'image
    placeur = _Placeur(W, H, sol, rng)

    def poser(img: Image.Image, hauteur_rel: float, **options) -> tuple[Image.Image, int, int] | None:
        """Choisit un point du sol, met à l'échelle selon la profondeur, place ; renvoie (image, x, y)."""
        for _ in range(3):
            fx, fy = placeur.pieds()
            lh = max(8, int(base * hauteur_rel * perspective(fy, H)))
            im = _redimensionner(img, lh)
            if im.width > W * 0.2:
                im = im.resize((int(W * 0.2), int(im.height * W * 0.2 / im.width)), Image.LANCZOS)
            pos = placeur.placer(im.width, im.height, **options)
            if pos:
                return im, pos[0], pos[1]
        return None
    elements = []  # (y_bas, image, x, y, ombre)
    verif = {"heros": [], "objets": [], "texte_parasite": False, "personnages_identiques": False,
             "remarque": "planche composée : positions exactes"}

    # 1. Les héros d'abord : petits, loin du centre, tête protégée.
    for e in cfg.enfants:
        age = e.age or 6
        sprite, rel = rng.choice(poses[e.identifiant])
        res = poser(sprite, comp.taille_heros * (0.85 + 0.03 * min(age, 10)) * rel,
                    recouvrement_max=0.0, protege=True, eviter_centre=True, essais=200)
        if res is None:
            lh = int(base * comp.taille_heros)
            res = (_redimensionner(sprite, lh), rng.randint(0, W - 200), rng.randint(H // 3, H - lh))
        sprite, x, y = res
        lh = sprite.height
        elements.append((y + lh, sprite, x, y, True))
        verif["heros"].append({
            "nom": e.nom, "present": True, "ressemblance": 10, "nombre": 1, "commentaire": "placé par composition",
            "box_2d": [int(1000 * y / H), int(1000 * x / W), int(1000 * (y + lh) / H), int(1000 * (x + sprite.width) / W)],
        })

    # 2. Les objets à trouver : petits, chacun une fois.
    for o, img in zip(planche["objets"], objets):
        res = poser(img, comp.taille_objet * rng.uniform(0.85, 1.15), recouvrement_max=0.05, essais=120)
        if res is None:
            continue
        img, x, y = res
        lh = img.height
        elements.append((y + lh, img, x, y, False))
        verif["objets"].append({"nom": o["nom"], "present": True,
                                "box_2d": [int(1000 * y / H), int(1000 * x / W), int(1000 * (y + lh) / H),
                                           int(1000 * (x + img.width) / W)]})

    # 3. La foule : tous les autocollants, en remplissant d'abord les zones vides.
    rng.shuffle(autocollants)
    poses_count = 0
    for a, rel in autocollants:
        res = poser(a, rel * rng.uniform(0.92, 1.08), recouvrement_max=comp.recouvrement, essais=40)
        if res is None:
            continue
        img, x, y = res
        elements.append((y + img.height, img, x, y, True))
        poses_count += 1
    print(f"  [{planche['numero']:02d}] {poses_count}/{len(autocollants)} scénettes posées, "
          f"{len(verif['objets'])}/{len(objets)} objets, {len(cfg.enfants)} héros")

    # 4. Dessin du plus lointain (haut) au plus proche (bas), avec une ombre au sol.
    for _, img, x, y, ombre in sorted(elements, key=lambda t: t[0]):
        if ombre:
            _ombre(toile, x, y, img.width, img.height)
        toile.alpha_composite(img, (x, y))
    return toile.convert("RGB"), verif


# ---------------------------------------------------------------- pipeline

def generer(cfg: Config, scenario: dict, numeros: list[int] | None = None, forcer: bool = False,
            lot: bool = False, **_ignore) -> None:
    """Planches composées pour toutes les planches demandées. Les images (décor, feuilles, objets) de toutes
    les planches sont générées d'abord, en direct ou en lots, puis chaque planche est assemblée."""
    for d in ("planches", "icones", "verifications", "decors", "feuilles"):
        os.makedirs(cfg.chemin(d), exist_ok=True)
    comp = cfg.composition
    poses = sprites_heros(cfg, lot=lot)
    a_faire = [p for p in scenario["planches"] if (not numeros or p["numero"] in numeros)
               and (forcer or not os.path.exists(planches.chemin_planche(cfg, p["numero"])))]
    if not a_faire:
        print("  rien à faire")
        return

    demandes: dict[str, tuple[str, dict]] = {}
    for p in a_faire:
        n = p["numero"]
        if forcer or not os.path.exists(chemin_decor(cfg, n)):
            demandes[f"decor-{n:02d}"] = (cfg.modeles.image, gemini.requete_image(
                prompt_decor(cfg, p), ratio=planches.ratio_planche(cfg), taille=cfg.modeles.taille_image))
        for k in range(comp.feuilles):
            if forcer or not os.path.exists(chemin_feuille(cfg, n, k)):
                demandes[f"feuille-{n:02d}-{k}"] = (cfg.modeles.icones, gemini.requete_image(
                    prompt_feuille(cfg, p, k, comp.scenettes_par_feuille, comp.rangees), ratio="21:9",
                    taille=_taille_flash(cfg)))
        if forcer or not os.path.exists(chemin_objets(cfg, n)):
            demandes[f"objets-{n:02d}"] = (cfg.modeles.icones, gemini.requete_image(
                prompt_objets(cfg, p), ratio="21:9", taille=_taille_flash(cfg)))
    if demandes:
        print(f"  {len(demandes)} image(s) à générer pour {len(a_faire)} planche(s)"
              + (" (par lots)" if lot else ""))
        for cle, img in _images(demandes, lot).items():
            genre, n, *reste = cle.split("-")
            n = int(n)
            if genre == "decor":
                img.save(chemin_decor(cfg, n))
            elif genre == "feuille":
                img.save(chemin_feuille(cfg, n, int(reste[0])))
            else:
                img.save(chemin_objets(cfg, n))

    for p in a_faire:
        n = p["numero"]
        decor = Image.open(chemin_decor(cfg, n))
        autocollants = []
        for k in range(comp.feuilles):
            autocollants += avec_hauteur_relative(decouper_autocollants(
                detourer(Image.open(chemin_feuille(cfg, n, k))), erosion=0.003, debris=0.12))
        blanc = detourer(Image.open(chemin_objets(cfg, n)), fond=(255, 255, 255))
        objets_img = decouper_autocollants(blanc, mini_frac=0.15, erosion=0.003)
        nb = len(p["objets"])
        if len(objets_img) != nb:
            print(f"  [{n:02d}] {len(objets_img)} objets détourés pour {nb} attendus : découpe en colonnes égales")
            objets_img = _colonnes_egales(blanc, nb)
        else:
            objets_img.sort(key=lambda o: o.info.get("x", 0))
        chemin_sol = cfg.chemin("decors", f"{n:02d}-sol.json")
        if os.path.exists(chemin_sol) and not forcer:
            sol = [tuple(b) for b in json.load(open(chemin_sol, encoding="utf-8"))]
        else:
            sol = zones_sol(cfg, decor)
            json.dump(sol, open(chemin_sol, "w", encoding="utf-8"))
        print(f"  [{n:02d}] {len(sol)} zone(s) de sol")
        image, verif = composer(cfg, p, decor, autocollants, objets_img, poses, sol)
        image.save(planches.chemin_planche(cfg, n))
        _bande_icones(objets_img).save(planches.chemin_icones(cfg, n))
        with open(planches.chemin_verif(cfg, n), "w", encoding="utf-8") as f:
            json.dump(verif, f, ensure_ascii=False, indent=2)
        print(f"  [{n:02d}] {p['titre']} → {planches.chemin_planche(cfg, n)}")


def _colonnes_egales(img: Image.Image, n: int) -> list[Image.Image]:
    pas = img.width / n
    out = []
    for i in range(n):
        m = img.crop((int(i * pas), 0, int((i + 1) * pas), img.height))
        b = m.getbbox()
        out.append(m.crop(b) if b else m)
    return out


def _bande_icones(objets: list[Image.Image]) -> Image.Image:
    """Les objets détourés, reposés sur une bande blanche : même dessin dans la planche et dans la bande."""
    h = 600
    case = 700
    bande = Image.new("RGB", (case * max(1, len(objets)), h), "white")
    for i, o in enumerate(objets):
        o = o.copy()
        o.thumbnail((case - 120, h - 80))
        bande.paste(o, (i * case + (case - o.width) // 2, (h - o.height) // 2), o)
    return bande
