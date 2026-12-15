"""Étape 4 : le PDF prêt à imprimer (intérieur + couverture), avec fond perdu."""
from __future__ import annotations

import io
import json
import os

from PIL import Image, ImageDraw
from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Frame, Paragraph

from . import planches as pl
from .config import Config

POLICES = {
    "normal": ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
    "gras": ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
}
CREME = HexColor("#FFF8EA")
ENCRE = HexColor("#2B2B2B")
ACCENT = HexColor("#E8572A")


def _polices() -> tuple[str, str]:
    noms = []
    for cle, nom in (("normal", "Livre"), ("gras", "LivreGras")):
        for chemin in POLICES[cle]:
            if os.path.exists(chemin):
                pdfmetrics.registerFont(TTFont(nom, chemin))
                noms.append(nom)
                break
        else:
            noms.append("Helvetica" if cle == "normal" else "Helvetica-Bold")
    return noms[0], noms[1]


def _jpeg(img: Image.Image, dpi: int, largeur_cm: float) -> ImageReader:
    """Redimensionne à la résolution cible et encode en JPEG pour un PDF léger."""
    cible = int(largeur_cm / 2.54 * dpi)
    if img.width != cible:
        img = img.resize((cible, int(img.height * cible / img.width)), Image.LANCZOS)
    tampon = io.BytesIO()
    img.convert("RGB").save(tampon, format="JPEG", quality=92, dpi=(dpi, dpi))
    tampon.seek(0)
    return ImageReader(tampon)


def _recadrer(img: Image.Image, ratio: float) -> Image.Image:
    """Recadre au ratio largeur/hauteur demandé, centré."""
    r = img.width / img.height
    if abs(r - ratio) < 1e-3:
        return img
    if r > ratio:
        nl = int(img.height * ratio)
        x = (img.width - nl) // 2
        return img.crop((x, 0, x + nl, img.height))
    nh = int(img.width / ratio)
    y = (img.height - nh) // 2
    return img.crop((0, y, img.width, y + nh))


class Livre:
    def __init__(self, cfg: Config, scenario: dict):
        self.cfg = cfg
        self.sc = scenario
        self.W, self.H = cfg.format.page_cm
        self.b = cfg.format.fond_perdu_mm / 10
        self.pw, self.ph = (self.W + 2 * self.b) * cm, (self.H + 2 * self.b) * cm
        self.normal, self.gras = _polices()
        self.bande = cfg.format.bande_cm

    # ---------------------------------------------------------- utilitaires
    def _para(self, c, texte, x, y, w, h, taille=11, gras=False, couleur=ENCRE, align=0, interligne=1.35):
        st = ParagraphStyle("p", fontName=self.gras if gras else self.normal, fontSize=taille,
                            leading=taille * interligne, textColor=couleur, alignment=align)
        f = Frame(x, y, w, h, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, showBoundary=0)
        f.addFromList([Paragraph(texte, st)], c)

    def _fond(self, c, couleur):
        c.setFillColor(couleur)
        c.rect(0, 0, self.pw, self.ph, stroke=0, fill=1)

    def _icones(self, c, planche, x, y, w, h):
        """Dessine la rangée des objets à trouver (icône + nom) dans la zone donnée."""
        objets = planche["objets"]
        n = len(objets)
        if not n:
            return
        chemin = pl.chemin_icones(self.cfg, planche["numero"])
        vignettes = pl.decouper_icones(Image.open(chemin), n) if os.path.exists(chemin) else [None] * n
        case = w / n
        h_img = h * 0.68
        for i, (o, v) in enumerate(zip(objets, vignettes)):
            cx = x + case * (i + 0.5)
            if v is not None:
                r = v.width / v.height
                lw, lh = (case * 0.8, case * 0.8 / r) if r > 1 else (h_img * r, h_img)
                if lh > h_img:
                    lw, lh = h_img * r, h_img
                c.drawImage(_jpeg(v, 200, lw / cm), cx - lw / 2, y + h - h_img + (h_img - lh) / 2,
                            lw, lh, mask=None)
            self._para(c, o["nom"], cx - case / 2 + 2, y, case - 4, h - h_img - 2,
                       taille=max(6.5, min(9, 60 / n)), align=1)

    # ---------------------------------------------------------- pages
    def page_titre(self, c):
        self._fond(c, CREME)
        from . import personnages
        noms = " et ".join(e.nom for e in self.cfg.enfants)
        b, W = self.b, self.W
        # Les héros en haut, extraits de leurs fiches (zone centrale de la fiche).
        k = len(self.cfg.enfants)
        lh_max = self.ph * 0.26
        y_heros = self.ph * 0.68
        for i, e in enumerate(self.cfg.enfants):
            p = personnages.chemin_fiche(self.cfg, e)
            if not os.path.exists(p):
                continue
            img = Image.open(p)
            img = img.crop((int(img.width * 0.3), 0, int(img.width * 0.7), int(img.height * 0.66)))
            lh = lh_max
            lw = lh * img.width / img.height
            if lw > W * cm / (k + 0.5):
                lw = W * cm / (k + 0.5)
                lh = lw * img.height / img.width
            cx = b * cm + W * cm * (i + 1) / (k + 1)
            c.drawImage(_jpeg(img, 200, lw / cm), cx - lw / 2, y_heros, lw, lh)
            self._para(c, e.nom, cx - 3 * cm, y_heros - 0.8 * cm, 6 * cm, 0.7 * cm, taille=12, gras=True, align=1)
        self._para(c, self.sc["titre"], (b + 1.5) * cm, self.ph * 0.44, W * cm - 3 * cm, self.ph * 0.18,
                   taille=28, gras=True, couleur=ACCENT, align=1)
        intro = (
            f"Dans chaque page de ce livre, {noms} se cachent au milieu de la foule. "
            f"Retrouve-les, puis cherche les objets dessinés en bas de la page. Bonne chasse !"
        )
        self._para(c, intro, (b + 2) * cm, self.ph * 0.24, W * cm - 4 * cm, self.ph * 0.18, taille=13, align=1)
        if self.cfg.dedicace:
            self._para(c, self.cfg.dedicace, (b + 2) * cm, self.ph * 0.1, W * cm - 4 * cm, self.ph * 0.1,
                       taille=11, align=1, couleur=HexColor("#777777"))
        c.showPage()

    def pages_planche(self, c, planche):
        n = planche["numero"]
        img = Image.open(pl.chemin_planche(self.cfg, n))
        b, W, H, bande = self.b, self.W, self.H, self.bande
        if self.cfg.format.double_page:
            # Toile de la double page : largeur 2W+2b, image au-dessus de la bande.
            larg_cm, haut_cm = 2 * W + 2 * b, H + b - bande
            img = _recadrer(img, larg_cm / haut_cm)
            moitie = int(img.width * (W + 2 * b) / larg_cm)
            decal = int(img.width * W / larg_cm)
            for cote, (x0, x1) in enumerate(((0, moitie), (decal, img.width))):
                self._fond(c, CREME)
                part = img.crop((x0, 0, x1, img.height))
                c.drawImage(_jpeg(part, self.cfg.format.dpi, self.pw / cm), 0, (bande + b) * cm,
                            self.pw, haut_cm * cm)
                self._bande(c, planche, cote)
                c.showPage()
        else:
            larg_cm = W + 2 * b
            haut_cm = larg_cm * 3 / 4
            img = _recadrer(img, 4 / 3)
            self._fond(c, CREME)
            c.drawImage(_jpeg(img, self.cfg.format.dpi, larg_cm), 0, self.ph - haut_cm * cm, self.pw, haut_cm * cm)
            zone_h = self.ph - haut_cm * cm - b * cm
            self._para(c, f"<b>{planche['titre']}</b> — {planche['texte']}", (b + 0.8) * cm, zone_h * 0.5,
                       W * cm - 1.6 * cm, zone_h * 0.5 - 0.3 * cm, taille=10)
            self._icones(c, planche, (b + 0.5) * cm, b * cm + 0.2 * cm, W * cm - 1 * cm, zone_h * 0.5 - 0.3 * cm)
            c.showPage()

    def _bande(self, c, planche, cote):
        """Bande du bas : texte à gauche (page de gauche), objets à droite (page de droite)."""
        b, W, bande = self.b, self.W, self.bande
        y, h = b * cm, bande * cm
        c.setFillColor(CREME)
        c.rect(0, 0, self.pw, (bande + b) * cm, stroke=0, fill=1)
        c.setFillColor(ACCENT)
        c.rect(0, (bande + b) * cm - 1.5, self.pw, 1.5, stroke=0, fill=1)
        if cote == 0:
            self._para(c, f"<font color='#E8572A'><b>{planche['numero']}. {planche['titre']}</b></font>",
                       (b + 0.8) * cm, y + h - 0.85 * cm, W * cm - 1.3 * cm, 0.7 * cm, taille=11)
            self._para(c, planche["texte"], (b + 0.8) * cm, y + 0.3 * cm, W * cm - 1.3 * cm, h - 1.2 * cm,
                       taille=9.5)
        else:
            self._para(c, "<b>À trouver :</b>", (b + 0.5) * cm, y + h - 0.75 * cm, 3 * cm, 0.6 * cm,
                       taille=9, couleur=ACCENT)
            self._icones(c, planche, (b + 0.5) * cm, y + 0.15 * cm, W * cm - 0.8 * cm, h - 0.9 * cm)

    def pages_solutions(self, c):
        """Solutions : chaque planche en vignette, les héros entourés (d'après la vérification)."""
        b, W, H = self.b, self.W, self.H
        marge = (b + 1) * cm
        self._fond(c, CREME)
        self._para(c, "Solutions", marge, self.ph - marge - 1 * cm, W * cm - 2 * cm, 1 * cm,
                   taille=18, gras=True, couleur=ACCENT)
        colonnes = 2
        lw = (W * cm - 2 * cm - (colonnes - 1) * 0.4 * cm) / colonnes
        y = self.ph - marge - 1.4 * cm
        col = 0
        for planche in self.sc["planches"]:
            n = planche["numero"]
            chemin = pl.chemin_planche(self.cfg, n)
            if not os.path.exists(chemin):
                continue
            img = Image.open(chemin)
            verif = pl.chemin_verif(self.cfg, n)
            if os.path.exists(verif):
                with open(verif, encoding="utf-8") as f:
                    v = json.load(f)
                img = _entourer(img, v)
            lh = lw * img.height / img.width + 0.5 * cm
            if y - lh < marge:
                c.showPage()
                self._fond(c, CREME)
                y, col = self.ph - marge, 0
            x = marge + col * (lw + 0.4 * cm)
            c.drawImage(_jpeg(img, 150, lw / cm), x, y - lh + 0.5 * cm, lw, lh - 0.5 * cm)
            self._para(c, f"{n}. {planche['titre']}", x, y - lh, lw, 0.45 * cm, taille=8)
            col += 1
            if col == colonnes:
                col, y = 0, y - lh - 0.3 * cm
        c.showPage()

    def page_blanche(self, c):
        self._fond(c, CREME)
        c.showPage()

    # ---------------------------------------------------------- couverture
    def couverture(self, chemin):
        c = canvas.Canvas(chemin, pagesize=(self.pw, self.ph))
        c.setTitle(self.sc["titre"])
        b, W, H = self.b, self.W, self.H
        premiere = pl.chemin_planche(self.cfg, 1)
        # Première de couverture.
        self._fond(c, ACCENT)
        if os.path.exists(premiere):
            img = _recadrer(Image.open(premiere), self.pw / self.ph)
            c.drawImage(_jpeg(img, self.cfg.format.dpi, self.pw / cm), 0, 0, self.pw, self.ph)
        c.setFillColor(Color(1, 1, 1, alpha=0.88))
        c.roundRect((b + 1.2) * cm, self.ph - (b + 5.4) * cm, W * cm - 2.4 * cm, 4.2 * cm, 0.5 * cm, stroke=0, fill=1)
        self._para(c, self.sc["titre"], (b + 1.8) * cm, self.ph - (b + 5.2) * cm, W * cm - 3.6 * cm, 3.4 * cm,
                   taille=26, gras=True, couleur=ACCENT, align=1)
        c.showPage()
        # Quatrième de couverture.
        self._fond(c, ACCENT)
        noms = " et ".join(e.nom for e in self.cfg.enfants)
        self._para(c, f"Où sont {noms} ?", (b + 2) * cm, self.ph * 0.5, W * cm - 4 * cm, self.ph * 0.3,
                   taille=22, gras=True, couleur=white, align=1)
        self._para(c, f"{len(self.sc['planches'])} scènes foisonnantes, des héros à retrouver et des "
                      f"dizaines d'objets cachés.", (b + 2) * cm, self.ph * 0.35, W * cm - 4 * cm,
                   self.ph * 0.15, taille=12, couleur=white, align=1)
        c.showPage()
        c.save()

    # ---------------------------------------------------------- assemblage
    def interieur(self, chemin):
        c = canvas.Canvas(chemin, pagesize=(self.pw, self.ph))
        c.setTitle(self.sc["titre"])
        self.page_titre(c)
        if self.cfg.format.double_page:
            self.page_blanche(c)  # la première double page commence sur une page de gauche
        for planche in self.sc["planches"]:
            if os.path.exists(pl.chemin_planche(self.cfg, planche["numero"])):
                self.pages_planche(c, planche)
        self.pages_solutions(c)
        # Nombre de pages multiple de 4 (brochage), au moins 2 de plus.
        while c.getPageNumber() % 4 != 1:
            self.page_blanche(c)
        nb = c.getPageNumber() - 1
        c.save()
        return nb


def _entourer(img: Image.Image, verif: dict) -> Image.Image:
    img = img.copy()
    d = ImageDraw.Draw(img)
    ep = max(3, img.width // 300)
    for h in verif.get("heros", []):
        bx = h.get("box_2d") or []
        if len(bx) == 4 and h.get("present"):
            y0, x0, y1, x1 = [v / 1000 for v in bx]
            cx, cy = (x0 + x1) / 2 * img.width, (y0 + y1) / 2 * img.height
            r = max((x1 - x0) * img.width, (y1 - y0) * img.height) * 0.75 + ep * 3
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(232, 50, 30), width=ep)
    return img


def generer(cfg: Config, scenario: dict) -> tuple[str, str, int]:
    os.makedirs(cfg.chemin(), exist_ok=True)
    livre = Livre(cfg, scenario)
    interieur = cfg.chemin("livre-interieur.pdf")
    couverture = cfg.chemin("livre-couverture.pdf")
    nb = livre.interieur(interieur)
    livre.couverture(couverture)
    return interieur, couverture, nb
