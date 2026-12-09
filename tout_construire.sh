#!/usr/bin/env bash
# Construit une ouverture de A a Z a partir de son etude PGN :
#   1. conversion PGN -> JSON (arbre de lignes)
#   2. filtrage des lignes defavorables + evaluations Stockfish
#   3. marquage de la faute adverse sur chaque ligne
#   4. nommage des lignes d'apres les chapitres du PGN
#   5. purge des lignes dont la faute arrive apres le coup-max
#   6. suppression des lignes doublons (memes coups du joueur)
#   7. re-nommage + injection des commentaires du PGN
#   8. verification de tous les JSON
#
# Usage :
#   ./tout_construire.sh etude_ecossaise.pgn ecossaise "Écossaise" blancs [coup-max]
#
#   - etude.pgn      : fichier PGN source (export d'etude Lichess)
#   - base           : nom du fichier JSON sans extension (ouvertures/<base>.json)
#   - nom            : nom affiche dans le menu de l'entraîneur
#   - blancs|noirs   : couleur du joueur
#   - coup-max       : (optionnel, defaut 11) garder les lignes dont la faute
#                      adverse arrive a ce coup ou avant ; 0 = pas de purge
#
# Le moteur Stockfish est recherche dans cet ordre :
#   variable d'environnement STOCKFISH, puis /tmp/sf/stockfish/stockfish-*
#   (installation locale du sandbox), puis "stockfish" dans le PATH.
#
set -e

if [ "$#" -lt 4 ]; then
    grep '^#' "$0" | sed 's/^# \{0,1\}//'
    exit 1
fi

PGN="$1"
BASE="$2"
NOM="$3"
COULEUR="$4"
COUP_MAX="${5:-11}"

if [ -n "$STOCKFISH" ] && [ -x "$STOCKFISH" ]; then
    MOTEUR="$STOCKFISH"
elif ls /tmp/sf/stockfish/stockfish-* >/dev/null 2>&1; then
    MOTEUR=$(ls /tmp/sf/stockfish/stockfish-* | head -1)
elif command -v stockfish >/dev/null 2>&1; then
    MOTEUR="stockfish"
else
    echo "ERREUR : Stockfish introuvable." >&2
    echo "Definis la variable STOCKFISH=chemin/vers/stockfish, ou installe-le dans le PATH." >&2
    exit 1
fi
echo "== Moteur : $MOTEUR"

cd "$(dirname "$0")"
JSON="ouvertures/$BASE.json"

echo "== 1/7 Conversion du PGN ($NOM, joueur aux $COULEUR)"
python3 pgn_vers_ouvertures.py "$PGN" --nom "$NOM" --sortie "$JSON" \
    --couleur "$COULEUR" --profondeur-min 10 --profondeur 60

echo "== 2/7 Filtrage des lignes + evaluations Stockfish"
python3 filtrer_eval.py "$JSON" --moteur "$MOTEUR" --sec

echo "== 3/7 Marquage des fautes adverses"
python3 marquer_erreurs.py "$JSON" --moteur "$MOTEUR" --depth 16

echo "== 4/7 Nommage des lignes"
python3 nommer_lignes.py

if [ "$COUP_MAX" -gt 0 ]; then
    echo "== 5/7 Purge (faute adverse apres le coup $COUP_MAX)"
    python3 purger_lignes.py "$JSON" --coup-max "$COUP_MAX"
else
    echo "== 5/7 Purge desactivee (coup-max = 0)"
fi
echo "== 6/7 Suppression des lignes doublons"
python3 purger_doublons.py "$JSON"
echo "== 7/7 Re-nommage + commentaires + verification"
python3 nommer_lignes.py
python3 ajouter_commentaires.py "$JSON" "$PGN"
python3 verifier_ouvertures.py

echo "== Termine : $JSON"
