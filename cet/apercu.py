"""Aperçu HTML : les pages du PDF en images, pour contrôler le livre dans un navigateur."""
from __future__ import annotations

import glob
import os
import shutil
import subprocess

from .config import Config


def generer(cfg: Config, interieur: str, couverture: str) -> str:
    dossier = cfg.chemin("apercu")
    shutil.rmtree(dossier, ignore_errors=True)
    os.makedirs(dossier)
    if not shutil.which("pdftoppm"):
        raise RuntimeError("pdftoppm (poppler) est nécessaire pour l'aperçu : apt install poppler-utils")
    subprocess.run(["pdftoppm", "-r", "60", "-png", couverture, os.path.join(dossier, "couv")], check=True)
    subprocess.run(["pdftoppm", "-r", "60", "-png", interieur, os.path.join(dossier, "page")], check=True)
    couv = sorted(glob.glob(os.path.join(dossier, "couv-*.png")))
    pages = sorted(glob.glob(os.path.join(dossier, "page-*.png")))
    double = cfg.format.double_page
    html = ["<!doctype html><meta charset='utf-8'><title>Aperçu du livre</title>",
            "<style>body{font-family:sans-serif;background:#444;color:#eee;padding:20px}"
            ".rangee{display:flex;gap:4px;margin:14px 0;align-items:flex-start}"
            "img{box-shadow:0 2px 8px #0008;max-width:48vw} .seule img{max-width:40vw}"
            "p{margin:4px 0 0;font-size:12px;color:#bbb}</style>",
            f"<h1>{cfg.titre}</h1><p>Couverture</p><div class='rangee'>"]
    html += [f"<img src='{os.path.basename(p)}'>" for p in couv]
    html.append("</div><p>Intérieur (les pages sont montrées par double page : gauche, droite)</p>")
    # Page 1 (titre) seule à droite, puis doubles pages.
    if pages:
        html.append(f"<div class='rangee seule'><div style='width:40vw'></div><img src='{os.path.basename(pages[0])}'></div>")
    reste = pages[1:]
    for i in range(0, len(reste), 2):
        html.append("<div class='rangee'>" + "".join(
            f"<img src='{os.path.basename(p)}'>" for p in reste[i:i + 2]) + "</div>")
    chemin = os.path.join(dossier, "index.html")
    with open(chemin, "w", encoding="utf-8") as f:
        f.write("\n".join(html))
    return chemin
