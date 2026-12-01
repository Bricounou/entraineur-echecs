"""Filtre un fichier d'ouverture avec Stockfish : supprime les lignes
defavorables au joueur (couleur du fichier), d'apres l'evaluation de la
position finale de chaque ligne.

Utilisation :
    python3 filtrer_eval.py ouvertures/slave.json            # analyse seule
    python3 filtrer_eval.py ouvertures/slave.json --sec      # applique et sauvegarde

Options :
    --moteur CHEMIN  binaire Stockfish (defaut : cherche "stockfish")
    --seuil CP       seuil en centi-pions du point de vue du joueur ;
                     une ligne est supprimee si l'evaluation finale donne
                     plus de --seuil a l'adversaire (defaut 100 = un pion)
    --depth N        profondeur d'analyse (defaut 18)
"""

import argparse
import json
import shutil
import sys

import chess
import chess.engine


def trouver_moteur(chemin):
    if chemin:
        return chemin
    trouve = shutil.which("stockfish")
    if trouve:
        return trouve
    sys.exit("Moteur Stockfish introuvable. Passe --moteur /chemin/vers/stockfish")


def evaluer_position(moteur, board, depth):
    info = moteur.analyse(board, chess.engine.Limit(depth=depth))
    score = info["score"].white()
    return score.score(mate_score=100000)


def evaluer_lignes(moteur, racine, depth):
    evals = {}

    def parcourir(noeud, coups, board):
        if not noeud.get("suite"):
            evals[tuple(coups)] = evaluer_position(moteur, board, depth)
            return
        for san, enfant in noeud["suite"].items():
            b = board.copy()
            b.push(b.parse_san(san))
            coups.append(san)
            parcourir(enfant, coups, b)
            coups.pop()

    parcourir(racine, [], chess.Board())
    return evals


def purger(noeud, evals, seuil, joueur_noirs, chemin):
    """Purge en place les options defavorables ; renvoie l'eval minimale
    (point de vue blancs) des lignes restantes. Ne vide jamais un noeud :
    si toutes les options sont mauvaises, garde la moins mauvaise."""
    if not noeud.get("suite"):
        return evals[tuple(chemin)]
    evals_options = {}
    for san, enfant in noeud["suite"].items():
        chemin.append(san)
        evals_options[san] = purger(enfant, evals, seuil, joueur_noirs, chemin)
        chemin.pop()

    def cote_joueur(ev):
        return ev if joueur_noirs else -ev

    gardes = {s: e for s, e in evals_options.items() if cote_joueur(e) <= seuil}
    if not gardes:
        meilleur = min(evals_options, key=lambda s: cote_joueur(evals_options[s]))
        gardes = {meilleur: evals_options[meilleur]}
        print(f"  garde la moins mauvaise : {' '.join(chemin)} {meilleur} "
              f"({evals_options[meilleur] / 100:+.2f})")
    for san, ev in evals_options.items():
        if san not in gardes:
            del noeud["suite"][san]
            if san in noeud.get("ia", {}):
                del noeud["ia"][san]
            if "toi" in noeud and san in noeud["toi"]:
                noeud["toi"].remove(san)
            print(f"  supprime : {' '.join(chemin)} {san} ({ev / 100:+.2f})")
    return min(gardes.values())


def compter_lignes(noeud):
    if not noeud.get("suite"):
        return 1
    return sum(compter_lignes(e) for e in noeud["suite"].values())


def main():
    parseur = argparse.ArgumentParser(description=__doc__)
    parseur.add_argument("fichier")
    parseur.add_argument("--moteur", default="")
    parseur.add_argument("--seuil", type=int, default=100)
    parseur.add_argument("--depth", type=int, default=18)
    parseur.add_argument("--sec", action="store_true",
                         help="applique la purge et sauvegarde le fichier")
    arguments = parseur.parse_args()

    with open(arguments.fichier, encoding="utf-8") as f:
        donnees = json.load(f)
    racine = donnees["arbre"]
    joueur_noirs = donnees.get("couleur_joueur", "blancs") == "noirs"

    moteur = chess.engine.SimpleEngine.popen_uci(trouver_moteur(arguments.moteur))
    moteur.configure({"Threads": 2, "Hash": 256})
    try:
        n = compter_lignes(racine)
        print(f"Analyse de {n} lignes (depth {arguments.depth}, "
              f"seuil {arguments.seuil} cp pour les "
              f"{'noirs' if joueur_noirs else 'blancs'})...")
        evals = evaluer_lignes(moteur, racine, arguments.depth)
    finally:
        moteur.quit()

    print("Evaluations des lignes (du point de vue du joueur) :")
    cles = sorted(evals, key=lambda c: evals[c] if joueur_noirs else -evals[c])
    for coups in cles:
        ev = evals[coups] if joueur_noirs else -evals[coups]
        marque = "  <-- MAUVAIS" if ev > arguments.seuil else ""
        print(f"  {ev / 100:+6.2f}  {' '.join(coups)}{marque}")

    if not arguments.sec:
        print("Analyse seule (relance avec --sec pour appliquer).")
        return

    print("Purge des lignes defavorables...")
    purger(racine, evals, arguments.seuil, joueur_noirs, [])
    donnees["arbre"] = racine
    with open(arguments.fichier, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=1)
    print(f"Fichier sauvegarde : {compter_lignes(racine)} lignes restantes.")


if __name__ == "__main__":
    main()
