#!/usr/bin/env python3
"""Générateur de livre « cherche et trouve » personnalisé.

Étapes (chacune reprend là où elle s'est arrêtée, rien n'est régénéré sans --forcer) :
  personnages   fiches des héros à partir de leurs photos
  scenario      scénario du livre (sortie/scenario.json, éditable)
  planches      planches illustrées + icônes des objets, avec vérification automatique
  verifier      re-vérifie des planches existantes
  pdf           PDF intérieur + couverture, et aperçu HTML
  tout          enchaîne toutes les étapes
  modeles       liste les modèles Gemini disponibles avec ta clé
"""
from __future__ import annotations

import argparse
import sys

from cet import apercu, composition, config, pdf, personnages, planches, scenario


def _numeros(s: str | None) -> list[int] | None:
    if not s:
        return None
    out = []
    for part in s.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("etape", choices=["personnages", "scenario", "planches", "verifier", "pdf", "tout", "modeles"])
    p.add_argument("-c", "--config", default="livre.yaml", help="fichier de configuration (défaut : livre.yaml)")
    p.add_argument("--forcer", action="store_true", help="régénère même si le résultat existe déjà")
    p.add_argument("--numeros", help="planches concernées, ex. 3,5,8-10")
    p.add_argument("--sans-verif", action="store_true", help="ne vérifie pas les planches générées")
    p.add_argument("--essais", type=int, default=2, help="essais par planche si la vérification échoue (défaut 2)")
    p.add_argument("--lot", action="store_true", help="images via l'API Batch : moitié prix, résultat différé")
    p.add_argument("--sans-api", action="store_true",
                   help="mode test : planches factices, pour contrôler la mise en page sans clé API")
    a = p.parse_args(argv)

    if a.etape == "modeles":
        from cet import gemini
        for m in gemini.lister_modeles():
            print(m)
        return

    cfg = config.charger(a.config)
    print(f"Livre : {cfg.titre} — {len(cfg.enfants)} héros, {cfg.nb_planches} planches, sortie : {cfg.chemin()}")

    if a.sans_api:
        sc = scenario.scenario_factice(cfg)
        planches.planches_factices(cfg, sc)
        interieur, couverture, nb = pdf.generer(cfg, sc)
        print(f"PDF factices : {interieur} ({nb} pages), {couverture}")
        print("Aperçu :", apercu.generer(cfg, interieur, couverture))
        return

    if a.etape in ("personnages", "tout"):
        print("== Personnages")
        personnages.generer(cfg, forcer=a.forcer)
    if a.etape in ("scenario", "tout"):
        print("== Scénario")
        scenario.generer(cfg, forcer=a.forcer)
    if a.etape in ("planches", "tout"):
        print("== Planches")
        if cfg.insertion == "composition":
            composition.generer(cfg, scenario.charger(cfg), numeros=_numeros(a.numeros), forcer=a.forcer, lot=a.lot)
        else:
            fonction = planches.generer_en_lot if a.lot else planches.generer
            fonction(cfg, scenario.charger(cfg), numeros=_numeros(a.numeros), forcer=a.forcer,
                     verifier=not a.sans_verif, essais=a.essais)
    if a.etape == "verifier":
        print("== Vérification")
        planches.verifier_tout(cfg, scenario.charger(cfg), numeros=_numeros(a.numeros))
    if a.etape in ("pdf", "tout"):
        print("== PDF")
        interieur, couverture, nb = pdf.generer(cfg, scenario.charger(cfg))
        print(f"  {interieur} ({nb} pages)\n  {couverture}")
        print("  aperçu :", apercu.generer(cfg, interieur, couverture))


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, ValueError, RuntimeError) as e:
        print(f"Erreur : {e}", file=sys.stderr)
        sys.exit(1)
