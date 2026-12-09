#!/usr/bin/env python3
"""Classe les chapitres d'une ouverture par popularite reelle.

Pour chaque chapitre, le script trouve le PREMIER COUP qui lui est propre
(le plus court prefixe de ses lignes qui n'appartient a aucun autre chapitre),
puis interroge la base « masters » de Lichess (explorer.lichess.ovh) pour
connaitre la part des parties qui choisissent ce coup. Le resultat est stocke
dans le JSON sous "popularite_chapitres" et sert a trier les menus :
chapitres les plus joues en premier.

Necessite Internet (API Lichess, ~1 requete par chapitre).

Utilisation :
    python3 popularite_chapitres.py ouvertures/ecossaise.json
    python3 popularite_chapitres.py ouvertures/*.json
"""
import argparse
import glob
import json
import sys
import time
import urllib.parse
import urllib.request

import chess

URL_EXPLORER = "https://explorer.lichess.ovh/masters"


def base_nom(nom):
    return nom.split(" (variante")[0].strip()


def prefixes_autres(lignes_par_chapitre, chapitre):
    """Tous les prefixes (tuples SAN) des lignes des AUTRES chapitres."""
    autres = set()
    for base, lst in lignes_par_chapitre.items():
        if base == chapitre:
            continue
        for ligne in lst:
            for k in range(1, len(ligne) + 1):
                autres.add(tuple(ligne[:k]))
    return autres


def prefixe_definant(lignes, autres, joueur_noirs):
    """Plus court prefixe (liste SAN) present dans ces lignes et pas dans
    autres. On privilegie un prefixe qui se termine par un coup de
    l'ADVERSAIRE : c'est son choix qui definit le chapitre (les chapitres
    d'une ouverture blancs diffèrent par les reponses noires, et inversement).
    """
    meilleur = None
    meilleur_parity = None
    for ligne in lignes:
        for k in range(1, len(ligne) + 1):
            p = tuple(ligne[:k])
            if p in autres:
                continue
            if meilleur is None or k < len(meilleur):
                meilleur = list(p)
                meilleur_parity = k % 2  # 1 = coup adverse si joueur blancs
            break
    # meme longueur mais finissant sur un coup adverse si possible
    if meilleur is not None:
        parity_adverse = 1 if not joueur_noirs else 0
        if meilleur_parity != parity_adverse:
            for ligne in lignes:
                for k in range(1, len(ligne) + 1):
                    p = tuple(ligne[:k])
                    if p in autres:
                        continue
                    if k % 2 == parity_adverse and k <= len(meilleur) + 2:
                        return list(p)
                    break
    return meilleur


def part_lichess(prefixe):
    """Part (%) du dernier coup de prefixe dans la base masters de Lichess."""
    board = chess.Board()
    for san in prefixe[:-1]:
        board.push_san(san)
    fen = urllib.parse.quote(board.fen())
    url = f"{URL_EXPLORER}?fen={fen}&topGames=0"
    requete = urllib.request.Request(url, headers={"User-Agent": "entraineur-echecs/1.0"})
    with urllib.request.urlopen(requete, timeout=20) as reponse:
        donnees = json.load(reponse)
    total = donnees["white"] + donnees["draws"] + donnees["black"]
    san = prefixe[-1]
    for coup in donnees.get("moves", []):
        if coup["san"] == san:
            n = coup["white"] + coup["draws"] + coup["black"]
            return (100.0 * n / total if total else 0.0), n, total
    return 0.0, 0, total


def traiter(chemin_json):
    with open(chemin_json, encoding="utf-8") as f:
        donnees = json.load(f)
    noms = donnees.get("lignes_noms", {})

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

    rec(donnees["arbre"], [])

    par_chapitre = {}
    for ligne in lignes:
        par_chapitre.setdefault(base_nom(noms.get(" ".join(ligne), "")), []).append(ligne)

    print(f"{chemin_json} : {len(par_chapitre)} chapitre(s)")
    joueur_noirs = donnees.get("couleur_joueur", "blancs") == "noirs"
    popularite = {}
    for chapitre, lst in sorted(par_chapitre.items(), key=lambda x: x[0]):
        if not chapitre:
            continue
        definant = prefixe_definant(lst, prefixes_autres(par_chapitre, chapitre),
                                    joueur_noirs)
        if not definant:
            print(f"  {chapitre}: pas de coup propre (lignes prefixees ailleurs) -> en fin de liste")
            continue
        try:
            part, n, total = part_lichess(definant)
        except Exception as e:
            print(f"  {chapitre}: ERREUR API ({e})")
            time.sleep(2)
            continue
        popularite[chapitre] = {"part": round(part, 2), "parties": n,
                                "debut": " ".join(definant)}
        print(f"  {chapitre}: {part:5.1f} %  ({n} / {total} parties apres "
              f"« {' '.join(definant)} »)")
        time.sleep(0.5)

    if popularite:
        donnees["popularite_chapitres"] = popularite
        with open(chemin_json, "w", encoding="utf-8") as f:
            json.dump(donnees, f, ensure_ascii=False, indent=1)
        print(f"  -> enregistre dans {chemin_json}")


def main():
    parseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parseur.add_argument("json", help="fichier(s) d'ouverture (glob possible)")
    args = parseur.parse_args()
    chemins = sorted(glob.glob(args.json))
    if not chemins:
        sys.exit(f"Aucun fichier trouve : {args.json}")
    for chemin in chemins:
        traiter(chemin)


if __name__ == "__main__":
    main()
