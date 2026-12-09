"""Sons du jeu.

Trois sons : "coup" (toc de piece), "erreur" (coup refuse),
"fin" (fin de ligne). On utilise les vrais sons de Lichess
(sons_fichiers/Move.ogg, Error.ogg, Victory.ogg — projet libre lila).
Si un fichier manque ou ne se charge pas, on retombe sur une version
synthetisee a la volee. Tout est inoffensif : si le materiel audio est
absent, muet ou bloque, le jeu reste utilisable sans son.
La variable d'environnement CHESS_SANS_SON desactive les sons.
"""

import array
import math
import os
import random

TAUX = 22050  # echantillons / seconde
VOLUME = 0.35

_actif = False
_sons = {}


def _echantillons(duree, fonction, attaque=0.004, chute=4.0):
    """Echantillons 16 bits mono : fonction(t) -> frequence instantanee.
    chute = rapidite de l'extinction (grand = son court et sec)."""
    n = int(TAUX * duree)
    donnees = array.array("h")
    phase = 0.0
    for i in range(n):
        t = i / TAUX
        env = math.exp(-t * chute / duree) if duree > 0 else 0.0
        env = min(1.0, t / attaque) * env if attaque else env
        phase += 2 * math.pi * fonction(t) / TAUX
        v = int(VOLUME * 32767 * env * math.sin(phase))
        donnees.append(max(-32767, min(32767, v)))
    return bytes(donnees)


def _fusion(*morceaux):
    """Concatene des echantillons (chacun (duree, frequence, attaque))."""
    out = b""
    for duree, freq, attaque in morceaux:
        out += _echantillons(duree, freq, attaque)
    return out


def _coup():
    """Toc de bois : claquement initial (bruit filtre) + corps grave amorti
    (deux resonances qui glissent vers le bas), extinction rapide."""
    rnd = random.Random(11)          # graine fixe : son identique a chaque partie
    n = int(TAUX * 0.12)
    out = array.array("h")
    p1 = p2 = 0.0
    lp = 0.0                         # memoire du passe-bas du bruit
    for i in range(n):
        t = i / TAUX
        f1 = 185 - 400 * t           # corps principal : 185 -> ~135 Hz
        p1 += 2 * math.pi * f1 / TAUX
        f2 = 2.9 * f1                # harmonique de bois
        p2 += 2 * math.pi * f2 / TAUX
        corps = (0.9 * math.exp(-t / 0.020) * math.sin(p1)
                 + 0.35 * math.exp(-t / 0.009) * math.sin(p2))
        brut = rnd.random() * 2 - 1
        lp += 0.25 * (brut - lp)     # passe-bas : le "toc" mat du bois
        clac = 2.2 * lp * math.exp(-t / 0.004)
        v = int(VOLUME * 32767 * (corps + clac) * min(1.0, t / 0.0006))
        out.append(max(-32767, min(32767, v)))
    return bytes(out)


def _erreur():
    """Double bip grave pour un coup refuse."""
    bip = lambda t: 190 - 60 * t
    return _fusion((0.09, bip, 0.003), (0.05, lambda t: 0, 0.003),
                   (0.09, bip, 0.003))


def _fin():
    """Carillon montant de fin de ligne (la, puis aigue)."""
    return _fusion((0.12, lambda t: 880, 0.004),
                   (0.30, lambda t: 1109 + 60 * t, 0.004))


_CHEMIN_SONS = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "sons_fichiers")
FICHIERS = {"coup": "Move.ogg", "erreur": "Error.ogg", "fin": "Victory.ogg"}
GENERATEURS = {"coup": _coup, "erreur": _erreur, "fin": _fin}


def init():
    """Prepare le mixeur et pre-charge les sons. Ne leve jamais d'exception :
    en cas de probleme audio, le jeu continue silencieusement."""
    global _actif, _sons
    if os.environ.get("CHESS_SANS_SON"):
        return
    try:
        import pygame
        # Les sons synthetises de secours sont fabriques pour TAUX : si le
        # mixeur tourne a une autre frequence (44100 Hz par defaut), on la
        # corrige, quitte a le reinitialiser.
        init_actuel = pygame.mixer.get_init()
        if init_actuel and init_actuel[0] != TAUX:
            pygame.mixer.quit()
            init_actuel = None
        if not init_actuel:
            pygame.mixer.init(frequency=TAUX, size=-16, channels=1, buffer=512)
        _sons = {}
        for nom, fichier in FICHIERS.items():
            chemin = os.path.join(_CHEMIN_SONS, fichier)
            try:
                _sons[nom] = pygame.mixer.Sound(chemin)   # vrai son de Lichess
            except Exception:
                _sons[nom] = pygame.mixer.Sound(buffer=GENERATEURS[nom]())
        _actif = True
    except Exception:
        _actif = False


def jouer(nom):
    """Joue un son pre-charge ("coup", "erreur" ou "fin") s'il est pret."""
    if _actif:
        try:
            _sons[nom].play()
        except Exception:
            pass
