"""Client minimal pour l'API Gemini (texte, image, vision) via requests.

La clé est lue dans la variable d'environnement GEMINI_API_KEY.
"""
from __future__ import annotations

import base64
import io
import json
import os
import time

import requests
from PIL import Image

BASE = "https://generativelanguage.googleapis.com/v1beta"


class ErreurGemini(RuntimeError):
    pass


def cle_api() -> str:
    cle = os.environ.get("GEMINI_API_KEY", "").strip()
    if not cle:
        raise ErreurGemini(
            "GEMINI_API_KEY manquante : export GEMINI_API_KEY=... (clé Google AI Studio)"
        )
    return cle


def _entetes() -> dict:
    return {"x-goog-api-key": cle_api(), "Content-Type": "application/json"}


def lister_modeles() -> list[str]:
    noms = []
    url = f"{BASE}/models?pageSize=200"
    while url:
        r = requests.get(url, headers=_entetes(), timeout=60)
        r.raise_for_status()
        d = r.json()
        noms += [m["name"].removeprefix("models/") for m in d.get("models", [])]
        jeton = d.get("nextPageToken")
        url = f"{BASE}/models?pageSize=200&pageToken={jeton}" if jeton else None
    return noms


def _image_vers_part(img: Image.Image | str, max_px: int = 1536) -> dict:
    if isinstance(img, str):
        img = Image.open(img)
    img = img.convert("RGB")
    # Limite la taille des images envoyées pour alléger la requête.
    img.thumbnail((max_px, max_px))
    tampon = io.BytesIO()
    img.save(tampon, format="JPEG", quality=90)
    return {
        "inlineData": {
            "mimeType": "image/jpeg",
            "data": base64.b64encode(tampon.getvalue()).decode(),
        }
    }


def _appel(modele: str, corps: dict, essais: int = 5) -> dict:
    url = f"{BASE}/models/{modele}:generateContent"
    attente = 5
    derniere = None
    for i in range(essais):
        r = requests.post(url, headers=_entetes(), json=corps, timeout=600)
        if r.status_code == 200:
            return r.json()
        derniere = f"HTTP {r.status_code} : {r.text[:800]}"
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(attente)
            attente = min(attente * 2, 60)
            continue
        break
    raise ErreurGemini(f"Appel {modele} échoué : {derniere}")


def _parts_reponse(rep: dict) -> list[dict]:
    cands = rep.get("candidates") or []
    if not cands:
        raise ErreurGemini(f"Réponse sans candidat : {json.dumps(rep)[:800]}")
    cand = cands[0]
    if cand.get("finishReason") not in (None, "STOP", "MAX_TOKENS"):
        raise ErreurGemini(
            f"Génération interrompue ({cand.get('finishReason')}) : "
            f"{json.dumps(cand.get('safetyRatings', ''))[:400]}"
        )
    return (cand.get("content") or {}).get("parts") or []


def texte_json(modele: str, prompt: str, schema: dict | None = None,
               images: list | None = None, temperature: float = 0.9, max_px: int = 1536) -> dict | list:
    """Demande une réponse JSON structurée (texte ou vision). `max_px` : taille max des images envoyées."""
    parts = [{"text": prompt}] + [_image_vers_part(i, max_px) for i in (images or [])]
    gen = {"responseMimeType": "application/json", "temperature": temperature}
    if schema:
        gen["responseSchema"] = schema
    rep = _appel(modele, {"contents": [{"parts": parts}], "generationConfig": gen})
    texte = "".join(p.get("text", "") for p in _parts_reponse(rep))
    try:
        return json.loads(texte)
    except json.JSONDecodeError as e:
        raise ErreurGemini(f"JSON invalide : {e}\n{texte[:800]}")


def image(modele: str, prompt: str, references: list | None = None,
          ratio: str = "1:1", taille: str | None = None) -> Image.Image:
    """Génère une image. `references` : chemins ou images PIL servant de modèle."""
    parts = [_image_vers_part(i) for i in (references or [])] + [{"text": prompt}]
    gen: dict = {"responseModalities": ["IMAGE", "TEXT"], "imageConfig": {"aspectRatio": ratio}}
    if taille:
        gen["imageConfig"]["imageSize"] = taille
    rep = _appel(modele, {"contents": [{"parts": parts}], "generationConfig": gen})
    for p in _parts_reponse(rep):
        if "inlineData" in p:
            return Image.open(io.BytesIO(base64.b64decode(p["inlineData"]["data"]))).convert("RGB")
    texte = "".join(p.get("text", "") for p in _parts_reponse(rep))
    raise ErreurGemini(f"Aucune image renvoyée. Texte : {texte[:500]}")


# ---------------------------------------------------------------- mode Batch (≈ 50 % moins cher)

def requete_image(prompt: str, references: list | None = None, ratio: str = "1:1",
                  taille: str | None = None) -> dict:
    """Corps d'une requête image, pour un lot (batch)."""
    parts = [_image_vers_part(i) for i in (references or [])] + [{"text": prompt}]
    gen: dict = {"responseModalities": ["IMAGE", "TEXT"], "imageConfig": {"aspectRatio": ratio}}
    if taille:
        gen["imageConfig"]["imageSize"] = taille
    return {"contents": [{"parts": parts}], "generationConfig": gen}


def lot_soumettre(modele: str, requetes: dict[str, dict], nom: str = "cherche-et-trouve") -> str:
    """Soumet un lot de requêtes {clé: corps} et renvoie le nom de l'opération (batches/…)."""
    corps = {
        "batch": {
            "display_name": nom,
            "input_config": {"requests": {"requests": [
                {"request": r, "metadata": {"key": k}} for k, r in requetes.items()
            ]}},
        }
    }
    taille = len(json.dumps(corps))
    if taille > 19_000_000:
        raise ErreurGemini(f"Lot trop volumineux ({taille // 1_000_000} Mo > 19 Mo) : soumets moins de planches à la fois.")
    r = requests.post(f"{BASE}/models/{modele}:batchGenerateContent", headers=_entetes(), json=corps, timeout=300)
    if r.status_code != 200:
        raise ErreurGemini(f"Soumission du lot refusée : HTTP {r.status_code} : {r.text[:800]}")
    nom_op = r.json().get("name")
    if not nom_op:
        raise ErreurGemini(f"Réponse inattendue à la soumission : {r.text[:800]}")
    return nom_op


def lot_etat(nom_op: str) -> dict:
    r = requests.get(f"{BASE}/{nom_op}", headers=_entetes(), timeout=120)
    if r.status_code != 200:
        raise ErreurGemini(f"Lecture du lot {nom_op} : HTTP {r.status_code} : {r.text[:500]}")
    return r.json()


def lot_attendre(nom_op: str, intervalle: int = 30, max_heures: float = 24) -> dict[str, dict]:
    """Attend la fin du lot ; renvoie {clé: réponse generateContent} (les erreurs sous la clé 'error')."""
    debut = time.time()
    dernier = None
    while True:
        op = lot_etat(nom_op)
        etat = (op.get("metadata") or {}).get("state", "?")
        if etat != dernier:
            print(f"    lot {nom_op} : {etat}", flush=True)
            dernier = etat
        if etat in ("BATCH_STATE_SUCCEEDED", "BATCH_STATE_FAILED", "BATCH_STATE_CANCELLED", "BATCH_STATE_EXPIRED") \
                or op.get("done"):
            break
        if time.time() - debut > max_heures * 3600:
            raise ErreurGemini(f"Lot {nom_op} toujours en cours après {max_heures} h.")
        time.sleep(intervalle)
    if etat != "BATCH_STATE_SUCCEEDED":
        raise ErreurGemini(f"Lot {nom_op} terminé en état {etat} : {json.dumps(op.get('error', ''))[:500]}")
    reponses = ((op.get("response") or {}).get("inlinedResponses") or {}).get("inlinedResponses") or []
    if not reponses:
        raise ErreurGemini(f"Lot {nom_op} sans réponses en ligne : {json.dumps(op)[:800]}")
    resultat = {}
    for rep in reponses:
        cle = (rep.get("metadata") or {}).get("key")
        resultat[cle] = rep.get("response") or {"error": rep.get("error")}
    return resultat


def image_depuis_reponse(rep: dict) -> Image.Image:
    if "error" in rep and "candidates" not in rep:
        raise ErreurGemini(f"Requête du lot en erreur : {json.dumps(rep['error'])[:500]}")
    for p in _parts_reponse(rep):
        if "inlineData" in p:
            return Image.open(io.BytesIO(base64.b64decode(p["inlineData"]["data"]))).convert("RGB")
    raise ErreurGemini("Réponse du lot sans image.")
