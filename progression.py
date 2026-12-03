"""Suivi de la progression du joueur.

Les statistiques sont conservees dans progression.json, a cote de main.py.
Structure par ouverture :
    jouees, reussies, serie, serie_max  -- compteurs globaux
    erreurs  {san: nb}                  -- coups rates (notation anglaise)
    lignes   {signature: {ratees, reussies, indices}}
ou signature = la sequence de coups (SAN separes par des espaces) de la
ligne jouee. Les lignes ratees reviennent plus souvent via "Nouvelle ligne".
"""

import json
import os

CHEMIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "progression.json")


def charger():
    try:
        with open(CHEMIN, encoding="utf-8") as f:
            donnees = json.load(f)
        if isinstance(donnees, dict):
            return donnees
    except (json.JSONDecodeError, OSError):
        pass
    return {}


def sauvegarder(progression):
    try:
        with open(CHEMIN, "w", encoding="utf-8") as f:
            json.dump(progression, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


def enregistrer_ligne(progression, nom_ouverture, evenement):
    """evenement = {"reussie": bool, "erreurs": [san...], "indices": n,
    "sig": "e4 e5 ..."} ; met a jour les compteurs en place."""
    e = progression.setdefault(nom_ouverture, {
        "jouees": 0, "reussies": 0, "serie": 0, "serie_max": 0,
        "erreurs": {}, "lignes": {}})
    e["jouees"] += 1
    if evenement["reussie"]:
        e["reussies"] += 1
        e["serie"] += 1
        e["serie_max"] = max(e["serie_max"], e["serie"])
    else:
        e["serie"] = 0
    for san in evenement["erreurs"]:
        e["erreurs"][san] = e["erreurs"].get(san, 0) + 1
    info = e["lignes"].setdefault(evenement["sig"],
                                  {"ratees": 0, "reussies": 0, "indices": 0})
    if evenement["reussie"]:
        info["reussies"] += 1
    else:
        info["ratees"] += 1
    if evenement["indices"]:
        info["indices"] += 1


def poids_lignes(progression, nom_ouverture, signatures):
    """Poids de tirage par ligne : les lignes deja ratees plus souvent que
    reussies reviennent 4 fois plus. signatures = liste de signatures
    d'arbres (sans le coup d'adversaire final eventuel)."""
    infos = progression.get(nom_ouverture, {}).get("lignes", {})
    poids = []
    for sig in signatures:
        ratees = reussies = 0
        for s, v in infos.items():
            if s.startswith(sig) or sig.startswith(s):
                ratees += v.get("ratees", 0)
                reussies += v.get("reussies", 0)
        poids.append(4 if ratees > reussies else 1)
    return poids
