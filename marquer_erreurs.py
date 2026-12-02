#!/usr/bin/env python3
"""Marque le coup fautif de l'adversaire dans les lignes favorables au joueur.

Stockfish analyse chaque ligne dont l'evaluation finale est a l'avantage
du joueur, repere le coup de l'adversaire apres lequel l'evaluation
s'effondre (son erreur) et l'enregistre dans le JSON :

    "erreur": {"san": "Qxb7", "case": "b7"}

main.py surligne ensuite la case en rouge quand l'ordinateur joue ce coup.

Usage :
    python marquer_erreurs.py ouvertures/slave.json [--moteur CHEMIN] [--depth 16]

Necessite Stockfish (telechargeable sur
github.com/official-stockfish/Stockfish/releases) et les evaluations
de filtrer_eval.py --sec.
"""
import argparse
import json
import os

import chess
import chess.engine

SEUIL_ERREUR = 120
SEUIL_SECOURS = 60
SEUIL_AVANTAGE_JOUEUR = 50


def vers_cp(ev):
    if "mate" in ev:
        return 99999 if ev["mate"] > 0 else -99999
    return ev["cp"]


def evaluer_position(moteur, board, depth, memo):
    cle = board.fen()
    if cle in memo:
        return memo[cle]
    if board.is_checkmate():
        cp = 99999 if board.turn == chess.BLACK else -99999
        memo[cle] = cp
        return cp
    info = moteur.analyse(board, chess.engine.Limit(depth=depth))
    score = info["score"].white()
    cp = (99999 if score.moves > 0 else -99999) if score.is_mate() else score.score()
    memo[cle] = cp
    return cp


def trouver_erreur(moteur, coups, depth, memo, adversaire_blancs):
    """Retourne l'index du premier coup fautif de l'adversaire, ou None."""
    board = chess.Board()
    evals = [evaluer_position(moteur, board, depth, memo)]
    for san in coups:
        board.push_san(san)
        evals.append(evaluer_position(moteur, board, depth, memo))
    chutes = []
    premier = 0 if adversaire_blancs else 1
    for i in range(premier, len(coups), 2):
        perte = evals[i] - evals[i + 1] if adversaire_blancs else evals[i + 1] - evals[i]
        chutes.append((perte, i))
    for perte, i in chutes:
        if perte >= SEUIL_ERREUR:
            return i
    perte, i = max(chutes)
    if perte >= SEUIL_SECOURS:
        return i
    return None


def marquer(racine, moteur, depth, joueur_noirs):
    stats = {"lignes": 0, "marquees": 0}
    memo = {}

    def marche(noeud, coups, noeuds_ia):
        if "eval" in noeud:
            cp = vers_cp(noeud["eval"])
            cote_joueur = -cp if joueur_noirs else cp
            if cote_joueur >= SEUIL_AVANTAGE_JOUEUR:
                stats["lignes"] += 1
                idx = trouver_erreur(moteur, coups, depth, memo, joueur_noirs)
                if idx is not None:
                    board = chess.Board()
                    for san in coups[:idx + 1]:
                        board.push_san(san)
                    noeud_ia = noeuds_ia[idx // 2]
                    noeud_ia["erreur"] = {
                        "san": coups[idx],
                        "case": chess.square_name(board.peek().to_square),
                    }
                    stats["marquees"] += 1
        for san, suivant in noeud.get("suite", {}).items():
            marche(suivant, coups + [san],
                   noeuds_ia + ([noeud] if "ia" in noeud else []))

    marche(racine, [], [])
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fichier", help="JSON d'ouverture a annoter")
    parser.add_argument("--moteur", default=os.environ.get("STOCKFISH", "stockfish"),
                        help="chemin du binaire Stockfish")
    parser.add_argument("--depth", type=int, default=16, help="profondeur d'analyse")
    args = parser.parse_args()

    with open(args.fichier, encoding="utf-8") as f:
        donnees = json.load(f)
    joueur_noirs = donnees.get("couleur_joueur", "blancs") == "noirs"

    with chess.engine.SimpleEngine.popen_uci(args.moteur) as moteur:
        moteur.configure({"Threads": 4, "Hash": 512})
        stats = marquer(donnees["arbre"], moteur, args.depth, joueur_noirs)

    with open(args.fichier, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=2)
    print(f"Lignes a avantage joueur : {stats['lignes']}, "
          f"erreurs adverses marquees : {stats['marquees']}")


if __name__ == "__main__":
    main()
