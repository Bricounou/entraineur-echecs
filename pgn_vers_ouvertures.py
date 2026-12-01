"""Convertit un export PGN d'étude Lichess en ouverture pondérée pour l'entraîneur.

Usage :
    python3 pgn_vers_ouvertures.py etude_slave.pgn --nom Slave --sortie ouvertures/slave.json

Principe :
- Chaque partie (et chacune de ses variantes imbriquées) est parcourue ; à chaque
  position, on compte combien de fois chaque coup apparaît (ligne principale et
  variantes confondues). Ce nombre devient le poids du coup.
- Aux nœuds où c'est au joueur de jouer (selon la couleur), tous les coups vus
  dans l'étude sont acceptés comme réponses ; aux nœuds de l'adversaire, les
  coups sont pondérés par leur nombre d'occurrences (la ligne principale,
  jouée plus souvent, ressort donc plus souvent).
- --profondeur limite la longueur des lignes (en demi-coups) pour que les
  parties de référence qui vont très loin ne gonflent pas l'arbre.
- La couleur du joueur est déduite de l'en-tête [Orientation] (majorité),
  ou forcée avec --couleur blancs|noirs.
"""
import argparse
import json
import sys

import chess
import chess.pgn


def construire_trie(chemin_pgn):
    racine = {"enfants": {}}
    orientations = []
    with open(chemin_pgn, encoding="utf-8-sig") as fichier:
        while True:
            partie = chess.pgn.read_game(fichier)
            if partie is None:
                break
            orientation = (partie.headers.get("Orientation") or "").strip().lower()
            orientations.append(orientation)
            parcourir(partie, partie.board(), racine)
    return racine, orientations


def parcourir(noeud, board, trie_noeud):
    for index, enfant in enumerate(noeud.variations):
        san = board.san(enfant.move)
        arete = trie_noeud["enfants"].get(san)
        if arete is None:
            arete = {"count": 0, "main": False, "enfants": {}}
            trie_noeud["enfants"][san] = arete
        arete["count"] += 1
        if index == 0:
            arete["main"] = True
        board.push(enfant.move)
        parcourir(enfant, board, arete)
        board.pop()


def hauteur(arete):
    if not arete["enfants"]:
        return 0
    return 1 + max(hauteur(e) for e in arete["enfants"].values())


def purger(trie_noeud, ply, profondeur_min):
    """Supprime les branches dont aucune ligne n'atteint profondeur_min demi-coups."""
    gardes = {}
    for san, arete in trie_noeud["enfants"].items():
        purger(arete, ply + 1, profondeur_min)
        if (ply + 1) + hauteur(arete) >= profondeur_min:
            gardes[san] = arete
    trie_noeud["enfants"] = gardes


def convertir(trie_noeud, ply, profondeur, joueur_noirs):
    enfants = trie_noeud["enfants"]
    if not enfants or ply >= profondeur:
        return {}
    tour_joueur = (ply % 2 == 1) if joueur_noirs else (ply % 2 == 0)
    sortie = {}
    if tour_joueur:
        sortie["toi"] = list(enfants.keys())
    else:
        sortie["ia"] = {san: arete["count"] for san, arete in enfants.items()}
    suite = {}
    for san, arete in enfants.items():
        sous_arbre = convertir(arete, ply + 1, profondeur, joueur_noirs)
        if sous_arbre:
            suite[san] = sous_arbre
    if suite:
        sortie["suite"] = suite
    return sortie


def main():
    parseur = argparse.ArgumentParser(description="PGN d'étude -> ouverture pondérée")
    parseur.add_argument("pgn", help="fichier PGN (export d'étude Lichess)")
    parseur.add_argument("--nom", required=True, help="nom de l'ouverture dans le menu")
    parseur.add_argument("--sortie", required=True, help="fichier JSON de sortie")
    parseur.add_argument("--profondeur", type=int, default=24,
                         help="profondeur maximale en demi-coups (défaut : 24)")
    parseur.add_argument("--profondeur-min", type=int, default=0,
                         help="supprime les lignes plus courtes que ce nombre de "
                              "demi-coups (défaut : 0, tout garder)")
    parseur.add_argument("--couleur", choices=("blancs", "noirs"),
                         help="force la couleur du joueur (défaut : en-tête Orientation)")
    arguments = parseur.parse_args()

    racine, orientations = construire_trie(arguments.pgn)
    if not racine["enfants"]:
        sys.exit("Aucune partie lisible dans ce PGN.")

    if arguments.couleur:
        joueur_noirs = arguments.couleur == "noirs"
    else:
        noirs = sum(1 for o in orientations if o == "black")
        blancs = sum(1 for o in orientations if o == "white")
        if noirs and blancs:
            print("Attention : Orientation mixte dans le PGN ; majorité retenue.")
        joueur_noirs = noirs >= blancs

    if arguments.profondeur_min > 0:
        purger(racine, 0, arguments.profondeur_min)
        if not racine["enfants"]:
            sys.exit("Aucune ligne n'atteint la profondeur minimale demandée.")

    arbre = convertir(racine, 0, arguments.profondeur, joueur_noirs)
    resultat = {
        "nom": arguments.nom,
        "couleur_joueur": "noirs" if joueur_noirs else "blancs",
        "arbre": arbre,
    }
    with open(arguments.sortie, "w", encoding="utf-8") as fichier:
        json.dump(resultat, fichier, ensure_ascii=False, indent=2)
        fichier.write("\n")

    total = sum(a["count"] for a in racine["enfants"].values())
    print(f"{arguments.sortie} : {len(racine['enfants'])} premier(s) coup(s), "
          f"{total} occurrences, profondeur max {arguments.profondeur} demi-coups.")


if __name__ == "__main__":
    main()
