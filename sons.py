"""Sons du jeu, generes a la volee (aucun fichier audio requis).

Trois sons : "coup" (petit toc de piece), "erreur" (double bip grave),
"fin" (carillon de fin de ligne). Tout est inoffensif : si le materiel
audio est absent, muet ou bloque, le jeu reste utilisable sans son.
La variable d'environnement CHESS_SANS_SON desactive les sons.
"""

import array
import math
import os

TAUX = 22050  # echantillons / seconde
VOLUME = 0.35

_actif = False
_sons = {}


def _echantillons(duree, fonction, attaque=0.004):
    """Echantillons 16 bits mono : fonction(t) -> frequence instantanee."""
    n = int(TAUX * duree)
    donnees = array.array("h")
    phase = 0.0
    for i in range(n):
        t = i / TAUX
        env = math.exp(-t / (duree / 4)) if duree > 0 else 0.0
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
    """Toc de bois : descente rapide de hauteur, chute tres courte."""
    return _echantillons(0.10, lambda t: 950 - 4500 * t)


def _erreur():
    """Double bip grave pour un coup refuse."""
    bip = lambda t: 190 - 60 * t
    return _fusion((0.09, bip, 0.003), (0.05, lambda t: 0, 0.003),
                   (0.09, bip, 0.003))


def _fin():
    """Carillon montant de fin de ligne (la, puis aigue)."""
    return _fusion((0.12, lambda t: 880, 0.004),
                   (0.30, lambda t: 1109 + 60 * t, 0.004))


def init():
    """Prepare le mixeur et pre-charge les sons. Ne leve jamais d'exception :
    en cas de probleme audio, le jeu continue silencieusement."""
    global _actif, _sons
    if os.environ.get("CHESS_SANS_SON"):
        return
    try:
        import pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init(frequency=TAUX, size=-16, channels=1, buffer=512)
        _sons = {
            "coup": pygame.mixer.Sound(buffer=_coup()),
            "erreur": pygame.mixer.Sound(buffer=_erreur()),
            "fin": pygame.mixer.Sound(buffer=_fin()),
        }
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
