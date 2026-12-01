#!/usr/bin/env python3
"""Marque le coup blanc fautif des lignes favorables aux Noirs.

Stockfish analyse chaque ligne dont l'evaluation finale est a l'avantage
des Noirs, repere le coup blanc apres lequel l'evaluation s'effondre
(l'erreur blanche) et l'enregistre dans le JSON :

    "erreur": {"san": "Qxb7", "case": "b7"}

main.py surligne ensuite la case en rouge quand l'ordinateur joue ce coup.

Usage :
    python marquer_erreurs.py ouvertures/slave.json [--moteur CHEMIN] [--depth 16]

Ne modifie que les ouvertures jouees par les Noirs ; necessite Stockfish
(telechargeable sur github.com/official-stockfish/Stockfish/releases).
"""
import argparse
import json
import os

import chess
import chess.engine

SEUIL_ERREUR = 120
SEUIL_SECOURS = 60
SEUIL_AVANTAGE_NOIRS = -50


def vers_cp(ev):
    if "mate" in ev:
        return 99999 if ev["mate"] > 0 else -99999
    return ev["cp"]


def evaluer_position(moteur, board, depth, memo):
    cle = board.fen()
    if cle in memo:
        return memo[cle]
    info = moteur.analyse(board, chess.engine.Limit(depth=depth))
    score = info["score"].white()
    cp = (99999 if score.moves > 0 else -99999) if score.is_mate() else score.score()
    memo[cle] = cp
    return cp


def trouver_erreur(moteur, coups, depth, memo):
    """Retourne (san, case) du premier coup blanc fautif de la ligne, ou None."""
    board = chess.Board()
    evals = [evaluer_position(moteur, board, depth, memo)]
    for san in coups:
        board.push_san(san)
        evals.append(evaluer_position(moteur, board, depth, memo))
    chutes = [(evals[i] - evals[i + 1], i) for i in range(0, len(coups), 2)]
    for chute, i in chutes:
        if chute >= SEUIL_ERREUR:
            return i
    chute, i = max(chutes)
    if chute >= SEUIL_SECOURS:
        return i
    return None


def marquer(racine, moteur, depth):
    stats = {"lignes": 0, "marquees": 0}
    memo = {}

    def marche(noeud, coups, noeuds_ia):
        if "eval" in noeud:
            stats["lignes"] += 1
            if vers_cp(noeud["eval"]) <= SEUIL_AVANTAGE_NOIRS:
                idx = trouver_erreur(moteur, coups, depth, memo)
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
    if donnees.get("couleur_joueur") != "noirs":
        print("Ce script ne marque que les ouvertures jouees par les Noirs.")
        return

    with chess.engine.SimpleEngine.popen_uci(args.moteur) as moteur:
        moteur.configure({"Threads": 4, "Hash": 512})
        stats = marquer(donnees["arbre"], moteur, args.depth)

    with open(args.fichier, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=2)
    print(f"Lignes a avantage noir : {stats['lignes']}, "
          f"erreurs blanches marquees : {stats['marquees']}")


if __name__ == "__main__":
    main()
