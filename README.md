# Entraîneur d'ouvertures d'échecs

Jeu d'échecs en Python (pygame + python-chess) conçu pour **travailler les ouvertures** :
tu choisis ta couleur puis une ouverture, l'ordinateur joue des coups tirés au hasard
(poids pondérés) dans l'ouverture, et tu dois répondre à chaque fois par le meilleur coup.
En cas d'erreur, la pièce reste à sa place et un message t'invite à réessayer
(un indice s'affiche après 3 essais ratés).

## Installation

```bash
pip install pygame chess
python3 main.py
```

## Tester sans installer Python (GitHub Codespaces)

Le dépôt contient une configuration `.devcontainer/` avec un bureau virtuel :

1. Sur la page du dépôt : bouton vert **Code** → onglet **Codespaces** → **Create codespace on main**.
2. Laisse le codespace démarrer (1-2 min). Un onglet/panneau **Bureau (le jeu s'affiche ici)**
   s'ouvre automatiquement (port 6080) ; sinon, onglet **Ports** → clique sur le port 6080.
3. Dans le terminal du codespace : `python3 main.py` (pygame et chess sont préinstallés).
4. La fenêtre du jeu apparaît dans le panneau **Bureau** — jouable à la souris.

Offert jusqu'à ~60 h par mois avec un compte GitHub gratuit.

## Design

Le rendu reprend l'apparence de lichess : pièces « cburnett », couleurs de plateau
`#F0D9B5` / `#B58863`, surbrillance jaune-vert (calculée comme sur lichess :
mélange du vert `#9BC700` à 41 % sur la couleur de la case) à la fois pour la
case sélectionnée et pour les cases du dernier coup joué, coordonnées intégrées aux cases.

Les pièces (PNG dans `assets/pieces/`) sont l'ensemble « cburnett » de
Colin M.L. Burnett, licence GPL 2+, distribuées via Wikimedia Commons.

## Utilisation

1. Menu 1 : choisir **Blancs** ou **Noirs** (l'échiquier se retourne si tu prends les noirs).
2. Menu 2 : choisir l'ouverture.
   - Blancs : Écossaise, Espagnole, Italienne, Sicilienne Dxd4, Système de Londres.
   - Noirs : Française, Scandinave, Slave.
   - Quand une ouverture possède plusieurs études, le bouton ouvre
     automatiquement un sous-menu de variantes. (Le regroupement est
     automatique : tout ce qui précède « : » dans le nom du fichier JSON
     définit la famille ; une ouverture seule reste en accès direct.)
3. Entraînement : clique sur une pièce puis sur sa case d'arrivée.
   - Bon coup : l'ordinateur enchaîne avec un coup tiré au hasard pondéré.
   - Mauvais coup : message d'erreur, la pièce ne bouge pas, tu réessayes.
   - Après 3 erreurs sur la même position : la solution s'affiche en notation
     française (Cf3, Fxc4, petit roque…) ; rejoue-la pour continuer la ligne,
     ou relance la ligne depuis le début.
4. Bouton « Relancer la ligne » : reprend **la même ligne** depuis le premier
   coup (l'ordinateur rejoue exactement ses coups précédents) pour que tu
   répètes la ligne qui t'a posé problème. Si tu changes de réponse en cours de
   route, la suite s'adapte naturellement.
5. Les sept boutons du panneau sont disponibles à tout moment :
   - « Nouvelle ligne » (ou `Espace` en fin de ligne) : tirage pondéré d'une
     nouvelle ligne. Les **lignes déjà ratées** reviennent plus souvent :
     le programme te fait retravailler tes points faibles.
   - « Relancer la ligne » : refaire **la même ligne** depuis le début.
   - « Choisir une ligne » : liste défilante de toutes les lignes de
     l'ouverture (molette ou flèches pour défiler). Les lignes issues d'une
     étude Lichess portent le nom de leur chapitre (par ex. « Piège n°2 »).
     La ligne choisie est rejouée depuis le début : tes coups sont imposés
     (un écart est refusé, solution après 3 erreurs).
   - « Réviser les bases » : rejouer la **ligne principale des 8 premiers
     coups** (le coup le plus fréquent de l'ordinateur, le premier coup
     proposé pour toi). Un coup hors de cette ligne est refusé ; après 3
     erreurs, la solution s'affiche. « Relancer la ligne » redémarre la
     révision, « Nouvelle ligne » en sort.
   - « Indice » : la case de départ de la bonne pièce **clignote en vert**
     pendant 3 secondes, sans te donner le coup. Chaque indice utilisé est
     compté et apparaît dans la progression.
   - « Travailler un chapitre » : restreindre l'entraînement aux lignes d'un
     seul chapitre (par ex. « Cf6 hâtif »). La liste des chapitres est
     défilante (molette ou flèches) et commence par « Tous les chapitres » pour
     tout réactiver. Quand un chapitre est actif, « Nouvelle ligne » ne tire
     que parmi ses lignes (la pondération des lignes ratées s'applique à
     l'intérieur du chapitre), « Choisir une ligne » n'affiche que ses
     lignes, et le chapitre en cours est rappelé en vert dans le panneau.
   - « Menu » (ou `Échap`) : retour au menu.
6. En fin de ligne, l'**évaluation Stockfish** de la position finale est
   affichée (par ex. « Évaluation : avantage aux Noirs (0.6). »). Les
   évaluations sont précalculées par `filtrer_eval.py --sec` et stockées dans
   le JSON : aucune installation de Stockfish n'est nécessaire pour jouer.
7. La liste des coups joués s'affiche dans le panneau de droite, en notation
   française : les coups de l'ordinateur en blanc, les tiens en vert, et en
   **rouge** les coups où tu t'es trompé avant de trouver le bon. Elle
   reste visible en fin de ligne, pratique pour noter ou partager la ligne
   travaillée.
8. Dans les lignes favorables au joueur, quand l'ordinateur joue le coup
   fautif repéré par Stockfish (`marquer_erreurs.py`), la case d'arrivée
   de ce coup est surlignée **en rouge** et le message devient « À toi de
   jouer : les Blancs/les Noirs viennent de fauter (case en rouge). Punis-les ! ».
9. **Progression enregistrée** : chaque ligne terminée met à jour le fichier
   `progression.json` (créé automatiquement à côté de `main.py`) : lignes
   jouées, réussies, série en cours, coups ratés et lignes ratées. À la
   fermeture du programme, un **bilan de session** s'affiche (lignes,
   réussites, coups à revoir). Supprime ce fichier pour repartir de zéro.

## Format des fichiers d'ouvertures (`ouvertures/*.json`)

Chaque fichier décrit un arbre de variantes. Un nud contient soit
`ia` (coups de l'ordinateur avec poids), soit `toi` (coups considérés bons), et
éventuellement `suite` (les nuds enfants, indexés par le coup joué en SAN).
Les clés facultatives `eval` (feuilles) et `fins` (évaluation des coups
qui terminent une ligne) sont ajoutées par `filtrer_eval.py --sec`, la clé
facultative `erreur` (coup fautif de l'adversaire dans une ligne favorable
au joueur, avec
sa case d'arrivée) par `marquer_erreurs.py`, et la clé facultative
`lignes_noms` (nom des lignes issues d'une étude, utilisée par le bouton
« Choisir une ligne ») par `nommer_lignes.py` :

```json
{
  "nom": "Française",
  "couleur_joueur": "noirs",
  "arbre": {
    "ia": {"e4": 100},
    "suite": {
      "e4": {
        "toi": ["e6"],
        "suite": {
          "e6": { "ia": {"d4": 80, "Nc3": 20} }
        }
      }
    }
  }
}
```

Règles :
- `couleur_joueur` : `"blancs"` ou `"noirs"` — détermine dans quel menu l'ouverture apparaît
  et qui commence l'arbre (`ia` si l'ordinateur a l'initiative, `toi` si c'est toi).
- Coups en notation SAN anglaise : `Nf3`, `exd4`, `Bxc3+`, `O-O`, `O-O-O`.
- Poids : tout nombre positif ; un coup avec poids 80 sort en moyenne 4 fois plus
  souvent qu'un coup avec poids 20.
- Plusieurs coups dans `toi` = plusieurs réponses acceptées.
- Un nud sans `suite` (ou sans enfant pour le coup joué) termine la ligne.

Après avoir modifié ou ajouté un fichier, vérifie-le :

```bash
python3 verifier_ouvertures.py
```

Il signale les coups illégaux ou mal orthographiés, les poids invalides, les nuds
incohérents et les erreurs d'alternance (qui doit jouer à quel nud).

## Sons et écran « Mes progrès »

- **Sons** : « toc » à chaque coup, son d'erreur en cas de coup refusé,
  son de victoire en fin de ligne. Ce sont les **vrais sons de Lichess**
  (fichiers `sons_fichiers/Move.ogg`, `Error.ogg` et `Victory.ogg`, issus du
  projet libre [lila](https://github.com/lichess-org/lila)). S'ils manquent
  ou ne se chargent pas, le jeu retombe automatiquement sur des sons
  synthétisés. Coupés automatiquement si aucun matériel audio n'est
  disponible. Pour jouer sans son : variable d'environnement
  `CHESS_SANS_SON=1`.
- **« Mes progrès »** : bouton du menu principal. Résumé par ouverture :
  lignes jouées et réussies (avec taux), meilleure série, lignes à
  retravailler (ratées plus souvent que réussies), lignes jamais vues et
  ton coup fautif le plus fréquent. Les lignes à retravailler reviennent
  aussi 4 fois plus souvent via « Nouvelle ligne ». Le bouton **Effacer mes
  progrès** (en haut à droite de l'écran) remet tous les compteurs à zéro :
  il demande une confirmation — le bouton devient « Vraiment tout effacer ? »,
  un seul clic ne suffit pas. Chaque ligne d'ouverture a aussi son petit
  bouton **Effacer** pour ne réinitialiser qu'une seule ouverture (même
  protection : « Confirmer ? » au premier clic). Quand une ouverture a des
  lignes à retravailler, un bouton **Retravailler (n)** apparaît : il lance
  directement l'entraînement limité à ces lignes (badge rouge « Lignes à
  retravailler uniquement » dans le jeu, et une ligne réussie sort du pool
  dès le coup suivant).

## Tout construire d'un coup (`tout_construire.sh`)

Le pipeline complet (conversion → filtrage → marquage des fautes → nommage →
purge → dédoublonnage → vérification) est enchaîné par un script unique :

```bash
./tout_construire.sh etude_ecossaise.pgn ecossaise "Écossaise" blancs 11
```

Paramètres : fichier PGN, nom de base du JSON (sans extension), nom affiché
dans le menu, couleur du joueur, puis (optionnel) le coup-max de purge —
les lignes dont la faute adverse arrive après ce coup sont supprimées ;
mettre `0` pour désactiver la purge.

Après la purge, `purger_doublons.py` supprime les **lignes doublons** : deux
lignes où le joueur doit jouer exactement la même chose (l'une préfixe de
l'autre, ou ne différant qu'au tout dernier coup) n'ont aucun intérêt en
entraînement — une seule est conservée, la plus longue. Les noms de lignes
sont ensuite re-numérotés (« variante 2, 5, 7 » → « variante 2, 3, 4 »).
L'outil s'utilise aussi seul : `python3 purger_doublons.py ouvertures/*.json`.

Enfin, `ajouter_commentaires.py` réinjecte dans le JSON les **commentaires
pédagogiques du PGN** (sans relancer Stockfish) : le plan de chaque chapitre
s'affiche au début de la ligne, et la note d'un coup (« seul coup ! »,
« nulle forcée »…) apparaît en gris dans le panneau après le coup concerné.
Les commentaires inutiles sont écartés automatiquement (résultats « 1-0 »,
analyses automatiques Lichess, tags ECO).

## Trier les chapitres par popularité (`popularite_chapitres.py`)

Les menus « Travailler un chapitre » et « Choisir une ligne » listent les
chapitres **du plus joué au moins joué**, avec le nombre de parties en
parenthèses. Pour classer chaque chapitre, l'outil trouve le premier coup qui
lui est propre (le coup adverse qui le distingue des autres chapitres) et
interroge la base **masters de Lichess** (`explorer.lichess.ovh`) : le nombre
de parties de maîtres où ce coup a été joué. Nécessite Internet
(~1 requête par chapitre) et ne fait pas partie de `tout_construire.sh` :

```bash
python3 popularite_chapitres.py ouvertures/ecossaise.json
python3 popularite_chapitres.py ouvertures/*.json
```

Sans données de popularité dans le JSON, les menus reviennent à l'ordre
alphabétique.

Stockfish est recherché via la variable d'environnement `STOCKFISH`, puis
dans `/tmp/sf/stockfish/`, puis dans le `PATH`. Sur Windows (Git Bash),
définis par exemple `export STOCKFISH="C:/stockfish/stockfish-windows-x86-64.exe"`.

## Convertir une étude Lichess en ouverture (`pgn_vers_ouvertures.py`)

Tu peux transformer n'importe quel export PGN d'étude Lichess (bouton
*Partager → Exporter PGN* sur l'étude) en fichier d'ouverture pondéré :

```bash
python3 pgn_vers_ouvertures.py etude_slave.pgn --nom Slave --sortie ouvertures/slave.json
```

Options :
- `--profondeur N` : profondeur maximale des lignes en demi-coups (défaut 24,
  soit 12 coups) — coupe les longues parties de référence qui vont jusqu'au mat.
- `--profondeur-min N` : supprime les lignes plus courtes que N demi-coups
  (défaut 0 = tout garder). Utile pour éliminer les sondes très courtes d'une
  étude ; `slave.json` est générée avec `--profondeur-min 10` (5 coups joués
  minimum).
- `--couleur blancs|noirs` : force la couleur du joueur (sinon déduite de
  l'en-tête `[Orientation]` du PGN).
- `--sortie` : fichier JSON à écrire dans `ouvertures/`.

### Filtrer les lignes avec Stockfish (`filtrer_eval.py`)

Pour ne garder que les lignes favorables au joueur, ce script analyse chaque
ligne avec Stockfish et supprime celles où l'adversaire obtient plus d'un pion
d'avantage :

```bash
python3 filtrer_eval.py ouvertures/slave.json            # analyse seule
python3 filtrer_eval.py ouvertures/slave.json --sec      # applique et sauvegarde
```

Options : `--moteur CHEMIN` (binaire Stockfish ; sur Windows, télécharge-le
sur github.com/official-stockfish/Stockfish/releases puis passe son chemin),
`--seuil CP` (défaut 100 centi-pions), `--depth N` (défaut 18). À relancer
après chaque régénération depuis le PGN.

### Repérer les erreurs adverses (`marquer_erreurs.py`)

Pour les lignes favorables au joueur, ce script fait rejouer chaque ligne à
Stockfish et repère le coup de l'adversaire après lequel l'évaluation
s'effondre (son erreur). Il l'enregistre dans le JSON :

```json
"erreur": { "san": "Qd1", "case": "d1" }
```

`main.py` surligne alors la case en rouge quand l'ordinateur joue ce coup.
Une chute d'au moins 1,2 pion marque l'erreur ; à défaut, la plus grosse
chute d'au moins 0,6 pion est retenue.

```bash
python3 marquer_erreurs.py ouvertures/slave.json --moteur CHEMIN [--depth 16]
```

À relancer après `filtrer_eval.py --sec` (les évaluations doivent être
présentes).

Comment les poids sont calculés :
- L'étude est lue **avec toutes ses variantes imbriquées**. À chaque position,
  le poids d'un coup de l'ordinateur = nombre d'apparitions de ce coup
  (ligne principale + variantes). La ligne principale, jouée dans tous les
  chapitres, ressort donc bien plus souvent que les variantes rares.
- Côté joueur, **tous les coups vus dans l'étude sont acceptés** : tu peux
  t'entraîner sur les alternatives de l'étude. Si tu veux resserrer
  l'automatisme sur la ligne principale, supprime les coups superflus des
  listes `"toi"` dans le JSON généré.

Le fichier `etude_slave.pgn` (étude « La défense slave ») est fourni comme
exemple et a servi à générer `ouvertures/slave.json`. Pour utiliser ta version
complète de l'étude, exporte-la depuis Lichess, remplace le fichier et relance
la commande ci-dessus.
