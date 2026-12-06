"""Ajoute les noms des lignes (chapitres des etudes Lichess) dans les JSON.

Ne modifie pas les arbres : ajoute seulement une cle "lignes_noms" a la
racine, de la forme {signature_de_ligne: nom}. Les lignes qui ne
correspondent a aucun chapitre de l'etude gardent leur nom par defaut
("Ligne N") dans main.py.

Une ligne est attribuee a un chapitre seulement si elle suit ENTIEREMENT
l'arbre du chapitre (ligne principale + toutes les variantes), pas
seulement sa ligne principale. Sinon, un chapitre court dont la ligne
principale est un prefixe commun (ex. 1.e4 e5 2.Cf3 Cc6 3.d4 exd4
4.Cxd4 Fc5 5.Cb3 Fb6 6.Cc3) capturait toutes les lignes qui passent par
ces coups. Entre plusieurs chapitres candidats, on prefere celui ou la
ligne est un chemin complet du chapitre, puis celui qui continue le plus
profondement apres la ligne.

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
    "ecossaise.json": "etude_ecossaise.pgn",
    "slave.json": "etude_slave.pgn",
    "sicilienne_dxd4.json": "etude_sicilienne_dxd4.pgn",
    "londres.json": "etude_londres.pgn",
}


def chapitres_pgn(chemin):
    """Renvoie [(nom, trie_des_coups)...] pour chaque chapitre.

    Le trie contient TOUS les chemins de l'arbre du chapitre (principale
    et variantes) ; la cle "#" marque les fins de chemins.
    """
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
            trie = {}

            def remplir(noeuds, noeud_trie):
                if any(not n.variations for n in noeuds):
                    noeud_trie["#"] = True
                enfants = {}
                for n in noeuds:
                    for v in n.variations:
                        enfants.setdefault(v.san(), []).append(v)
                for san, v in enfants.items():
                    enfant_trie = noeud_trie.setdefault(san, {})
                    remplir(v, enfant_trie)

            remplir([partie], trie)
            resultats.append((nom, trie))
    return resultats


def ligne_arbre(racine):
    """Toutes les lignes de l'arbre ; un coup final du joueur fait partie
    du chemin (meme convention que lister_lignes de main.py)."""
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


def marche(trie, coups):
    """Suit coups dans le trie. Renvoie (noeud atteint, nb coups suivis)."""
    noeud = trie
    suivis = 0
    for san in coups:
        if san not in noeud:
            break
        noeud = noeud[san]
        suivis += 1
    return noeud, suivis


def profondeur(noeud):
    """Profondeur maximale de l'arbre sous ce noeud (0 si fin de chemin)."""
    enfants = [k for k in noeud if k != "#"]
    if not enfants:
        return 0
    return 1 + max(profondeur(noeud[k]) for k in enfants)


def nommer(fichier_json, fichier_pgn):
    with open(fichier_json, encoding="utf-8") as f:
        donnees = json.load(f)
    chapitres = chapitres_pgn(fichier_pgn)
    noms = {}
    prises = {}
    for coups in ligne_arbre(donnees["arbre"]):
        candidats = []
        for idx, (nom, trie) in enumerate(chapitres):
            if nom is None:
                continue
            noeud, suivis = marche(trie, coups)
            if suivis != len(coups):
                continue  # la ligne ne suit pas entierement ce chapitre
            terminal = bool(noeud.get("#"))
            candidats.append((terminal, profondeur(noeud), -idx, nom))
        if not candidats:
            continue
        meilleure = max(candidats)[3]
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
