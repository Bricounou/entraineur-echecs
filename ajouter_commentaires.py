#!/usr/bin/env python3
"""Injecte les commentaires d'une etude PGN dans le JSON d'ouverture.

Les etudes Lichess contiennent des commentaires pedagogiques (plans de
chapitre, remarques sur les coups). Le convertisseur les ignore ; ce script
les re-injecte dans un JSON deja construit et evalue, sans avoir a relancer
Stockfish :

- commentaire d'un coup  -> cle "commentaires" : {san: texte} sur le noeud
  d'OU le coup est joue ;
- commentaire d'entete d'un chapitre (le plan) -> cle "plans_chapitres" :
  {nom de chapitre: texte}, affiche au debut de chaque ligne du chapitre.

Les commentaires inutiles sont ecartes : resultats (« 1-0 Black resigns. »),
analyses automatiques Lichess (« (0.00 -> 0.65) Inaccuracy... »), tags ECO,
et annotations graphiques [%cal]/[%csl].

Utilisation :
    python3 ajouter_commentaires.py                    # toutes les etudes connues
    python3 ajouter_commentaires.py ouvertures/ecossaise.json etude_ecossaise.pgn
"""
import argparse
import glob
import json
import os
import re
import sys

import chess.pgn

# memes correspondances que nommer_lignes.py
CORRESPONDANCES = {
    "ecossaise.json": "etude_ecossaise.pgn",
    "slave.json": "etude_slave.pgn",
    "sicilienne_dxd4.json": "etude_sicilienne_dxd4.pgn",
    "londres.json": "etude_londres.pgn",
}


def nettoyer(texte):
    """Rend un commentaire lisible, ou chaine vide s'il est a jeter."""
    t = re.sub(r"\s*\[%\w+[^\]]*\]", "", texte)   # annotations graphiques Lichess
    t = re.sub(r"\s+", " ", t).strip()
    if not t:
        return ""
    if re.match(r"^[01]-[01]\b", t):              # resultat : 1-0 / 0-1 / 1/2-1/2
        return ""
    if re.match(r"^(Black|White) resigns\.?$", t, re.I):
        return ""
    if re.match(r"^\((?:Mate in \d+|[\d.]+)\s*→", t):  # analyse auto Lichess
        return ""
    if re.match(r"^[A-E]\d{2}\s+[A-Z]", t):       # tag ECO : "C45 Scotch Game..."
        return ""
    return t


def extraire(chemin_pgn):
    """Commentaires de coups (par chemin SAN complet) + plans de chapitres."""
    commentaires = {}
    plans = {}
    with open(chemin_pgn, encoding="utf-8-sig") as fichier:
        while True:
            partie = chess.pgn.read_game(fichier)
            if partie is None:
                break
            titre = (partie.headers.get("ChapterName") or "").strip()
            entete = nettoyer(partie.comment)
            if entete and titre:
                plans[titre] = entete

            def rec(noeud, chemin):
                for e in noeud.variations:
                    texte = nettoyer(e.comment)
                    if texte:
                        commentaires[" ".join(chemin + [e.san()])] = texte
                    rec(e, chemin + [e.san()])

            rec(partie, [])
    return commentaires, plans


def injecter(donnees, commentaires, plans):
    """Attache les commentaires aux noeuds du JSON. Renvoie le nb attaches."""
    attaches = 0

    def rec(noeud, chemin):
        nonlocal attaches
        suite = noeud.get("suite") or {}
        coups = list(suite.keys())
        for san in noeud.get("toi", []):
            if san not in coups:
                coups.append(san)
        for san in noeud.get("ia", {}):
            # coups de l'ordinateur qui terminent une ligne (sans suite)
            if san not in coups:
                coups.append(san)
        for san in coups:
            texte = commentaires.get(" ".join(chemin + [san]))
            if texte:
                noeud.setdefault("commentaires", {})[san] = texte
                attaches += 1
            if san in suite:
                rec(suite[san], chemin + [san])

    rec(donnees["arbre"], [])
    if plans:
        donnees["plans_chapitres"] = plans
    return attaches


def traiter(chemin_json, chemin_pgn):
    commentaires, plans = extraire(chemin_pgn)
    if not commentaires and not plans:
        print(f"{chemin_json} : aucun commentaire exploitable dans {chemin_pgn}")
        return
    with open(chemin_json, encoding="utf-8") as f:
        donnees = json.load(f)
    attaches = injecter(donnees, commentaires, plans)
    with open(chemin_json, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=1)
    print(f"{chemin_json} : {attaches} commentaire(s) de coup attache(s), "
          f"{len(plans)} plan(s) de chapitre "
          f"({len(commentaires)} disponibles dans le PGN).")


def main():
    parseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parseur.add_argument("json", nargs="?", help="fichier d'ouverture")
    parseur.add_argument("pgn", nargs="?", help="etude PGN correspondante")
    args = parseur.parse_args()
    if bool(args.json) != bool(args.pgn):
        sys.exit("Donne les deux fichiers (json et pgn), ou aucun.")
    if args.json:
        traiter(args.json, args.pgn)
        return
    for json_nom, pgn_nom in CORRESPONDANCES.items():
        chemin_json = os.path.join("ouvertures", json_nom)
        if os.path.exists(chemin_json) and os.path.exists(pgn_nom):
            traiter(chemin_json, pgn_nom)


if __name__ == "__main__":
    main()
