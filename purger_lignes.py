"""Purge les lignes dont la faute adverse arrive trop tard.

Critere : une ligne est gardee si la faute adverse marquee ("erreur")
arrive avant le coup limite (par defaut : au plus tard au 11e coup,
c'est-a-dire avant le 12e). Les lignes sans faute marquee (parties
modeles) sont purgees aussi, SAUF la plus longue de chaque chapitre
(d'apres "lignes_noms"), qui sert de ligne principale a memoriser.

Le script modifie l'arbre du JSON : les coups menant uniquement a des
lignes purgees sont supprimes, ainsi que les entrees "ia", "fins" et
"erreur" devenues caduques.

Utilisation :
    python3 purger_lignes.py ouvertures/ecossaise.json --coup-max 11
"""

import argparse
import json
import os


def lignes_arbre(racine):
    """Toutes les lignes ; un coup final du joueur fait partie du chemin
    (meme convention que lister_lignes de main.py et nommer_lignes.py)."""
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


def position_faute(arbre, coups):
    """Numero du coup de la faute adverse sur cette ligne, ou None."""
    noeud = arbre
    for i, san in enumerate(coups):
        if "erreur" in noeud and noeud["erreur"].get("san") == san:
            return (i + 2) // 2  # la faute est le demi-coup i+1 (coup des noirs)
        suite = noeud.get("suite") or {}
        if san not in suite:
            return None
        noeud = suite[san]
    return None


def purger_noeud(noeud, chemin, gardees, prefixes):
    """Purge recursivement. Renvoie True si le noeud reste utile."""
    suite = noeud.get("suite")
    if suite:
        for san in list(suite.keys()):
            sous_chemin = chemin + [san]
            if tuple(sous_chemin) not in prefixes:
                del suite[san]
                if "ia" in noeud and san in noeud["ia"]:
                    del noeud["ia"][san]
                if "fins" in noeud and san in noeud["fins"]:
                    del noeud["fins"][san]
                if "erreur" in noeud and noeud["erreur"].get("san") == san:
                    del noeud["erreur"]
            else:
                purger_noeud(suite[san], sous_chemin, gardees, prefixes)
        if not suite:
            del noeud["suite"]
    toi = noeud.get("toi")
    if toi:
        gardes = [san for san in toi
                  if san in noeud.get("suite", {})
                  or tuple(chemin + [san]) in gardees]
        if gardes:
            noeud["toi"] = gardes
        else:
            del noeud["toi"]
    return bool(noeud.get("toi") or noeud.get("suite"))


def main():
    parseur = argparse.ArgumentParser()
    parseur.add_argument("json")
    parseur.add_argument("--coup-max", type=int, default=11,
                         help="faute au plus tard a ce coup (defaut : 11, "
                              "c'est-a-dire avant le 12e coup)")
    args = parseur.parse_args()

    with open(args.json, encoding="utf-8") as f:
        donnees = json.load(f)
    arbre = donnees["arbre"]
    noms = donnees.get("lignes_noms", {})

    toutes = lignes_arbre(arbre)
    gardees = set()
    principale_sans_faute = {}
    for coups in toutes:
        coup_faute = position_faute(arbre, coups)
        if coup_faute is not None and coup_faute <= args.coup_max:
            gardees.add(tuple(coups))
        elif coup_faute is None:
            base = noms.get(" ".join(coups), "(sans nom)").split(" (variante")[0]
            actuelle = principale_sans_faute.get(base)
            if actuelle is None or len(coups) > len(actuelle):
                principale_sans_faute[base] = tuple(coups)
    gardees.update(principale_sans_faute.values())

    prefixes = set()
    for ligne in gardees:
        for i in range(len(ligne) + 1):
            prefixes.add(ligne[:i])

    avant = len(toutes)
    purger_noeud(arbre, [], gardees, prefixes)
    apres = len(lignes_arbre(arbre))
    print(f"{os.path.basename(args.json)} : {avant} -> {apres} lignes "
          f"({avant - apres} purgees, faute <= coup {args.coup_max} + "
          f"{len(principale_sans_faute)} ligne(s) principale(s) par chapitre)")

    with open(args.json, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
