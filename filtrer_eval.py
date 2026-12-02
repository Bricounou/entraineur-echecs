"""Filtre et annote un fichier d'ouverture avec Stockfish.

1. Analyse la position finale de chaque ligne et de chaque coup de fin de
   ligne, du point de vue du joueur (couleur du fichier).
2. Avec --sec : supprime les lignes defavorables au joueur (au-dela de
   --seuil) puis enregistre les evaluations dans le JSON (cles "eval" et
   "fins"), que main.py affiche en fin de ligne.

Utilisation :
    python3 filtrer_eval.py ouvertures/slave.json            # analyse seule
    python3 filtrer_eval.py ouvertures/slave.json --sec      # purge + annotations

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
    if board.is_checkmate():
        return {"mate": 1 if board.turn == chess.BLACK else -1}
    info = moteur.analyse(board, chess.engine.Limit(depth=depth))
    score = info["score"].white()
    if score.is_mate():
        return {"mate": 1 if score.moves > 0 else -1}
    return {"cp": score.score()}


def vers_cp(ev):
    if "mate" in ev:
        return 99999 * ev["mate"]
    return ev["cp"]


def vers_texte(ev):
    if "mate" in ev:
        return "#"
    return f"{ev['cp'] / 100:+.2f}"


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


def evaluer_fins(moteur, racine, depth):
    """Evalue les coups du joueur qui terminent une ligne (pas de suite)."""
    fins = {}

    def parcourir(noeud, coups, board):
        suite = noeud.get("suite") or {}
        for san in noeud.get("toi", []):
            if san not in suite:
                b = board.copy()
                b.push(b.parse_san(san))
                fins[(tuple(coups), san)] = evaluer_position(moteur, b, depth)
        for san, enfant in suite.items():
            b = board.copy()
            b.push(b.parse_san(san))
            coups.append(san)
            parcourir(enfant, coups, b)
            coups.pop()

    parcourir(racine, [], chess.Board())
    return fins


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
        cp = vers_cp(ev)
        return cp if joueur_noirs else -cp

    gardes = {s: e for s, e in evals_options.items() if cote_joueur(e) <= seuil}
    if not gardes:
        meilleur = min(evals_options, key=lambda s: cote_joueur(evals_options[s]))
        gardes = {meilleur: evals_options[meilleur]}
        print(f"  garde la moins mauvaise : {' '.join(chemin)} {meilleur} "
              f"({vers_texte(evals_options[meilleur])})")
    for san, ev in evals_options.items():
        if san not in gardes:
            del noeud["suite"][san]
            if san in noeud.get("ia", {}):
                del noeud["ia"][san]
            if "toi" in noeud and san in noeud["toi"]:
                noeud["toi"].remove(san)
            print(f"  supprime : {' '.join(chemin)} {san} ({vers_texte(ev)})")
    return min(gardes.values(), key=vers_cp)


def annoter(noeud, evals, fins, chemin):
    """Ecrit les evaluations dans le JSON : "eval" sur les feuilles,
    "fins" {coup: eval} sur les noeuds ou un coup termine la ligne."""
    suite = noeud.get("suite") or {}
    if not suite and tuple(chemin) in evals:
        noeud["eval"] = evals[tuple(chemin)]
    fins_noeud = {san: fins[(tuple(chemin), san)]
                  for san in noeud.get("toi", [])
                  if (tuple(chemin), san) in fins}
    if fins_noeud:
        noeud["fins"] = fins_noeud
    for san, enfant in suite.items():
        chemin.append(san)
        annoter(enfant, evals, fins, chemin)
        chemin.pop()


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
                         help="applique la purge, annote les evaluations "
                              "et sauvegarde le fichier")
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
        fins = evaluer_fins(moteur, racine, arguments.depth)
    finally:
        moteur.quit()

    print("Evaluations des lignes (du point de vue du joueur) :")
    cles = sorted(evals, key=lambda c: (vers_cp(evals[c]) if joueur_noirs
                                        else -vers_cp(evals[c])))
    for coups in cles:
        ev = vers_cp(evals[coups]) if joueur_noirs else -vers_cp(evals[coups])
        marque = "  <-- MAUVAIS" if ev > arguments.seuil else ""
        print(f"  {ev / 100:+6.2f}  {' '.join(coups)}{marque}")

    if not arguments.sec:
        print("Analyse seule (relance avec --sec pour appliquer).")
        return

    print("Purge des lignes defavorables...")
    purger(racine, evals, arguments.seuil, joueur_noirs, [])
    annoter(racine, evals, fins, [])
    donnees["arbre"] = racine
    with open(arguments.fichier, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=1)
    print(f"Fichier sauvegarde : {compter_lignes(racine)} lignes restantes, "
          "evaluations enregistrees.")


if __name__ == "__main__":
    main()
