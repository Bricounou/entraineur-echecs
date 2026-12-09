#!/usr/bin/env python3
"""Supprime les lignes doublons d'un fichier d'ouverture.

Deux lignes sont des doublons du point de vue de l'entraînement quand le
JOUEUR doit jouer la même chose :
  - règle 1 (prefixe) : les coups du joueur d'une ligne sont un préfixe
    strict de ceux d'une autre ligne (la ligne courte n'apporte rien) ;
  - règle 2 (quasi-doublon) : deux lignes de MÊME LONGUEUR ont les mêmes
    coups du joueur, ou ne diffèrent qu'au tout dernier coup du joueur
    (seule la réponse de l'ordinateur change) ; on garde la plus longue.

Dans chaque groupe de doublons, une seule ligne survit (la plus longue).
Utilisation :
    python3 purger_doublons.py ouvertures/ecossaise.json
    python3 purger_doublons.py ouvertures/*.json        # tous les fichiers
"""

import argparse
import copy
import glob
import json
import sys

import chess  # noqa: F401  (cohérence avec les autres outils)


def lignes_arbre(racine):
    """Toutes les lignes ; meme convention que lister_lignes de main.py,
    purger_lignes.py et nommer_lignes.py : une ligne finit sur un coup du
    joueur sans suite, ou sur un noeud sans suite ni coups joueur."""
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


def coups_joueur(sig, joueur_noirs):
    demi = sig.split()
    return demi[1::2] if joueur_noirs else demi[0::2]


def prefixe_commun(a, b):
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def choisir_suppressions(donnees):
    """Renvoie la liste des signatures de lignes a supprimer (doublons)."""
    sigs = [" ".join(l) for l in lignes_arbre(donnees["arbre"])]
    joueur_noirs = donnees.get("couleur_joueur", "blancs") == "noirs"
    noms = donnees.get("lignes_noms", {})

    sigs_triees = sorted(sigs, key=lambda s: -len(s.split()))
    gardes = []
    suppressions = []
    for a in sigs_triees:
        ca = coups_joueur(a, joueur_noirs)
        raison = None
        for b in gardes:
            cb = coups_joueur(b, joueur_noirs)
            p = prefixe_commun(ca, cb)
            if p == len(ca) and len(cb) > len(ca):
                raison = f"prefixe de « {noms.get(b, b)} »"
                break
            if (len(ca) >= 4 and len(cb) == len(ca) and p >= len(ca) - 1):
                raison = f"quasi-doublon de « {noms.get(b, b)} »"
                break
        if raison:
            suppressions.append((a, raison))
        else:
            gardes.append(a)
    return suppressions, noms


def supprimer_ligne(racine, sig, joueur_noirs):
    """Retire la ligne correspondant a sig (chaine SAN), puis branches mortes.
    La ligne peut finir sur un coup du joueur (dans "toi") ou sur un coup de
    l'ordinateur (dans "ia", sans suite)."""
    coups = sig.split() if isinstance(sig, str) else list(sig)
    noeud = racine
    for san in coups[:-1]:
        noeud = noeud["suite"][san]
    dernier = coups[-1]
    if dernier in noeud.get("toi", []):
        noeud["toi"].remove(dernier)
        # la suite eventuelle de ce coup joueur n'appartient qu'a cette ligne
        suite = noeud.get("suite") or {}
        if dernier in suite:
            del suite[dernier]
            if not suite:
                del noeud["suite"]
    elif dernier in noeud.get("ia", {}) and dernier not in noeud.get("suite", {}):
        del noeud["ia"][dernier]
    fins = noeud.get("fins")
    if fins and dernier in fins:
        del fins[dernier]
        if not fins:
            del noeud["fins"]
    nettoyer(racine)


def nettoyer(noeud):
    """Supprime en place les branches mortes.
    Un noeud survit s'il a une suite, des coups joueur, ou des coups IA sans
    suite (fin de ligne sur un coup de l'ordinateur)."""
    suite = noeud.get("suite") or {}
    for san in list(suite):
        nettoyer(suite[san])
        enfant = suite[san]
        if (not enfant.get("suite") and not enfant.get("toi")
                and not enfant.get("ia")):
            del suite[san]
            if "ia" in noeud:
                noeud["ia"].pop(san, None)
            if san in noeud.get("toi", []):
                noeud["toi"].remove(san)
    if "suite" in noeud and not noeud["suite"]:
        del noeud["suite"]


def traiter(chemin_json, secours=False):
    with open(chemin_json, encoding="utf-8") as f:
        donnees = json.load(f)
    joueur_noirs = donnees.get("couleur_joueur", "blancs") == "noirs"
    suppressions, noms = choisir_suppressions(donnees)
    if not suppressions:
        print(f"{chemin_json} : aucun doublon.")
        return 0
    print(f"{chemin_json} : {len(suppressions)} doublon(s) supprime(s)")
    for sig, raison in suppressions:
        nom = noms.get(sig, "?")
        print(f"  - {nom} ({len(sig.split()) // 2} coups) : {raison}")
        supprimer_ligne(donnees["arbre"], sig.split(), joueur_noirs)
        noms.pop(sig, None)
    # nettoyage des noms orphelins (lignes qui n'existent plus dans l'arbre)
    sigs_existantes = {" ".join(l) for l in lignes_arbre(donnees["arbre"])}
    orphelins = [s for s in noms if s not in sigs_existantes]
    for s in orphelins:
        del noms[s]
    if orphelins:
        print(f"  - {len(orphelins)} nom(s) orphelin(s) retire(s) (lignes deja absentes de l'arbre)")
    # renumeroter les variantes pour eviter les trous (variante 2, 5, 7...)
    compteurs = {}
    nouveaux = {}
    for sig in sorted(noms, key=lambda s: list(noms).index(s)):
        nom = noms[sig]
        base = nom.split(" (variante")[0].strip()
        compteurs[base] = compteurs.get(base, 0) + 1
        nouveaux[sig] = (f"{base} (variante {compteurs[base]})"
                         if compteurs[base] > 1 else base)
    donnees["lignes_noms"] = nouveaux
    with open(chemin_json, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=1)
    restantes = len(sigs_existantes)
    print(f"  -> {restantes} ligne(s) restante(s)")
    return len(suppressions)


def main():
    parseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parseur.add_argument("json", help="fichier(s) d'ouverture (glob possible)")
    args = parseur.parse_args()
    chemins = sorted(glob.glob(args.json))
    if not chemins:
        sys.exit(f"Aucun fichier trouvé : {args.json}")
    total = 0
    for chemin in chemins:
        total += traiter(chemin)
    print(f"\nTotal : {total} ligne(s) doublon(s) supprimée(s).")


if __name__ == "__main__":
    main()
