"""Ajoute les noms des lignes (chapitres des etudes Lichess) dans les JSON.

Ne modifie pas les arbres : ajoute seulement une cle "lignes_noms" a la
racine, de la forme {signature_de_ligne: nom}. Les lignes qui ne
correspondent a aucun chapitre de l'etude gardent leur nom par defaut
("Ligne N") dans main.py.

Utilisation :
    python3 nommer_lignes.py
"""

import json
import os
import re

import chess
import chess.pgn

DOSSIER = os.path.dirname(os.path.abspath(__file__))

CORRESPONDANCES = {
    "slave.json": "etude_slave.pgn",
    "sicilienne_dxd4.json": "etude_sicilienne_dxd4.pgn",
    "londres.json": "etude_londres.pgn",
    "slave_pieges.json": "etude_pieges_slave.pgn",
}


def chapitres_pgn(chemin):
    """Renvoie [(nom, [san de la ligne principale])...] pour chaque chapitre."""
    resultats = []
    with open(chemin, encoding="utf-8") as f:
        while True:
            partie = chess.pgn.read_game(f)
            if partie is None:
                break
            nom = partie.headers.get("ChapterName")
            if not nom:
                event = partie.headers.get("Event", "")
                nom = event.split(": ", 1)[1] if ": " in event else event
            if re.fullmatch(r"Chapitre \d+", nom or ""):
                nom = None  # nom generique sans valeur pedagogique
            coups = []
            plateau = partie.board()
            for move in partie.mainline_moves():
                coups.append(plateau.san(move))
                plateau.push(move)
            resultats.append((nom, coups))
    return resultats


def lignes_arbre(racine):
    """Toutes les lignes de l'arbre ; un coup final du joueur fait partie
    du chemin (mem convention que lister_lignes de main.py)."""
    lignes = []

    def rec(noeud, coups):
        suite = noeud.get("suite") or {}
        for san in noeud.get("toi", []):
            if san not in suite:
                lignes.append(coups + [san])
        if suite:
            for san, enfant in suite.items():
                rec(enfant, coups + [san])
        elif not noeud.get("toi") and coups:
            lignes.append(list(coups))

    rec(racine, [])
    return lignes


def nommer(fichier_json, fichier_pgn):
    with open(fichier_json, encoding="utf-8") as f:
        donnees = json.load(f)
    chapitres = chapitres_pgn(fichier_pgn)
    noms = {}
    prises = {}
    for coups in lignes_arbre(donnees["arbre"]):
        meilleure, longueur = None, 0
        for nom, principale in chapitres:
            if nom is None:
                continue
            commun = 0
            for a, b in zip(coups, principale):
                if a != b:
                    break
                commun += 1
            if commun == min(len(coups), len(principale)) and commun > longueur:
                meilleure, longueur = nom, commun
        if meilleure is None:
            continue
        prises[meilleure] = prises.get(meilleure, 0) + 1
        nom_final = meilleure if prises[meilleure] == 1 else \
            f"{meilleure} (variante {prises[meilleure]})"
        noms[" ".join(coups)] = nom_final
    if noms:
        donnees["lignes_noms"] = noms
    with open(fichier_json, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=1)
    print(f"{os.path.basename(fichier_json)} : {len(noms)} lignes nommees "
          f"sur {len(chapitres)} chapitres")


def main():
    for json_nom, pgn_nom in CORRESPONDANCES.items():
        chemin_json = os.path.join(DOSSIER, "ouvertures", json_nom)
        chemin_pgn = os.path.join(DOSSIER, pgn_nom)
        if os.path.isfile(chemin_json) and os.path.isfile(chemin_pgn):
            nommer(chemin_json, chemin_pgn)


if __name__ == "__main__":
    main()
