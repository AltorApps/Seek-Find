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


def _image_vers_part(img: Image.Image | str) -> dict:
    if isinstance(img, str):
        img = Image.open(img)
    img = img.convert("RGB")
    # Limite la taille des références pour alléger la requête.
    img.thumbnail((1536, 1536))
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
               images: list | None = None, temperature: float = 0.9) -> dict | list:
    """Demande une réponse JSON structurée (texte ou vision)."""
    parts = [{"text": prompt}] + [_image_vers_part(i) for i in (images or [])]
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
