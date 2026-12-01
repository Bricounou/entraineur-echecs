"""Vérifie que les fichiers du dossier ouvertures/ sont valides.

Usage : python3 verifier_ouvertures.py [dossier]

Contrôles effectués pour chaque ouverture :
- JSON syntaxiquement correct, avec "nom", "couleur_joueur" (blancs|noirs) et "arbre".
- Chaque nud a soit "ia" (dict coup -> poids), soit "toi" (liste de coups), jamais les deux.
- Tous les coups sont jouables dans l'ordre (notation SAN, roque O-O / O-O-O inclus).
- Les poids sont des nombres positifs.
- Les clés de "suite" correspondent aux coups réellement joués.

Code retour 1 si au moins une erreur est détectée.
"""
import json
import os
import sys

import chess


def verifier_noeud(board, noeud, chemin, couleur_joueur, erreurs):
    tour_blancs = board.turn == chess.WHITE
    a_ia = "ia" in noeud
    a_toi = "toi" in noeud

    if a_ia and a_toi:
        erreurs.append(f"{chemin} : un nud ne peut pas avoir 'ia' et 'toi' en même temps")
        return
    if not a_ia and not a_toi:
        if noeud.get("suite"):
            erreurs.append(f"{chemin} : 'suite' présent mais le nud n'a ni 'ia' ni 'toi'")
        return

    if a_ia and not isinstance(noeud["ia"], dict):
        erreurs.append(f"{chemin} : 'ia' doit être un objet {{\"coup\": poids}}")
        return
    if a_toi and not isinstance(noeud["toi"], list):
        erreurs.append(f"{chemin} : 'toi' doit être une liste de coups")
        return

    attente_ia = a_ia
    if attente_ia and couleur_joueur == "blancs" and tour_blancs:
        erreurs.append(f"{chemin} : c'est aux blancs de jouer mais 'ia' est défini (et tu joues les blancs)")
    if attente_ia and couleur_joueur == "noirs" and not tour_blancs:
        erreurs.append(f"{chemin} : c'est aux noirs de jouer mais 'ia' est défini (et tu joues les noirs)")
    if not attente_ia and couleur_joueur == "blancs" and not tour_blancs:
        erreurs.append(f"{chemin} : c'est aux noirs de jouer mais 'toi' est défini (et tu joues les blancs)")
    if not attente_ia and couleur_joueur == "noirs" and tour_blancs:
        erreurs.append(f"{chemin} : c'est aux blancs de jouer mais 'toi' est défini (et tu joues les noirs)")

    joues = set()
    coups_declares = list(noeud.get("ia", {}).keys()) + list(noeud.get("toi", []))
    for san in coups_declares:
        try:
            move = board.parse_san(san)
        except ValueError as exc:
            erreurs.append(f"{chemin} : coup illégal ou mal écrit '{san}' ({exc})")
            continue
        joues.add(move.uci())
        if a_ia:
            poids = noeud["ia"][san]
            if not isinstance(poids, (int, float)) or poids <= 0:
                erreurs.append(f"{chemin} : poids invalide pour '{san}' : {poids!r} (doit être > 0)")
        board.push(move)
        verifier_noeud(board, noeud.get("suite", {}).get(san, {}), chemin + " " + san,
                       couleur_joueur, erreurs)
        board.pop()

    suite = noeud.get("suite", {})
    if not isinstance(suite, dict):
        erreurs.append(f"{chemin} : 'suite' doit être un objet indexé par les coups joués")
        return
    for san in suite:
        if san not in coups_declares:
            erreurs.append(f"{chemin} : 'suite' contient la clé '{san}' qui n'est pas un coup déclaré dans ce nud")


def verifier_fichier(chemin):
    erreurs = []
    try:
        with open(chemin, encoding="utf-8") as f:
            donnees = json.load(f)
    except (json.JSONDecodeError, OSError) as exc:
        return [f"{chemin} : JSON illisible ({exc})"]

    if "nom" not in donnees:
        erreurs.append(f"{chemin} : champ 'nom' manquant")
    couleur = donnees.get("couleur_joueur")
    if couleur not in ("blancs", "noirs"):
        erreurs.append(f"{chemin} : 'couleur_joueur' doit valoir 'blancs' ou 'noirs' (trouvé : {couleur!r})")
        couleur = "blancs"
    if "arbre" not in donnees:
        erreurs.append(f"{chemin} : champ 'arbre' manquant")
        return erreurs

    verifier_noeud(chess.Board(), donnees["arbre"], donnees.get("nom", chemin), couleur, erreurs)
    return erreurs


def main():
    dossier = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "ouvertures")
    if not os.path.isdir(dossier):
        print(f"Dossier introuvable : {dossier}")
        sys.exit(1)

    fichiers = sorted(f for f in os.listdir(dossier) if f.endswith(".json"))
    if not fichiers:
        print(f"Aucun fichier .json dans {dossier}")
        sys.exit(1)

    total_erreurs = 0
    for fichier in fichiers:
        erreurs = verifier_fichier(os.path.join(dossier, fichier))
        if erreurs:
            total_erreurs += len(erreurs)
            print(f"✗ {fichier}")
            for erreur in erreurs:
                print(f"    - {erreur}")
        else:
            print(f"✓ {fichier}")

    if total_erreurs:
        print(f"\n{total_erreurs} erreur(s) détectée(s).")
        sys.exit(1)
    print("\nToutes les ouvertures sont valides.")


if __name__ == "__main__":
    main()
