import json
import os
import random
import sys
import unicodedata
from collections import Counter

import pygame
import chess

import progression
import sons

# --- CONFIGURATION ---
LARGEUR, HAUTEUR = 1000, 780
TAILLE_CASE = 76
PLATEAU_X, PLATEAU_Y = 40, 40
PANNEAU_X = PLATEAU_X + 8 * TAILLE_CASE + 24
PANNEAU_LARGEUR = LARGEUR - PANNEAU_X - 24
FPS = 60
DELAI_COUP_IA = 900  # ms avant que l'ordinateur ne joue son coup
NB_COUPS_BASES = 16  # 8 coups pleins
LIGNES_VISIBLES = 11  # lignes affichees a l'ecran dans le menu deroulant

DOSSIER_OUVERTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ouvertures")
DOSSIER_PIECES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "pieces")

# Couleurs (plateau et surbrillance identiques à lichess)
FOND = (39, 43, 54)
CLAIRE = (240, 217, 181)
FONCEE = (181, 136, 99)
SURLIGNAGE = (155, 199, 0)
SURLIGNAGE_ROUGE = (214, 79, 64)
ALPHA_SURLIGNAGE = 0.41
TEXTE = (235, 235, 235)
BOUTON = (72, 78, 96)
BOUTON_SURVOL = (94, 102, 124)
ERREUR = (240, 110, 100)
SUCCES = (130, 200, 120)

GLYPHES = {'P': '♟', 'N': '♞', 'B': '♝', 'R': '♜', 'Q': '♛', 'K': '♚'}

# Notation française des pièces pour l'affichage des solutions
PIECES_FR = {"N": "C", "B": "F", "R": "T", "Q": "D", "K": "R"}
POLICES_GLYPHES = ["segoeuisymbol", "applesymbols", "dejavusans", "freesans", "arial"]


def teinte_surlignage(couleur_case):
    return tuple(int((1 - ALPHA_SURLIGNAGE) * c + ALPHA_SURLIGNAGE * s)
                 for c, s in zip(couleur_case, SURLIGNAGE))


def teinte_erreur(couleur_case):
    return tuple(int((1 - ALPHA_SURLIGNAGE) * c + ALPHA_SURLIGNAGE * s)
                 for c, s in zip(couleur_case, SURLIGNAGE_ROUGE))


def charger_pieces(taille):
    images = {}
    for blanc, prefixe in ((True, 'w'), (False, 'b')):
        for lettre in GLYPHES:
            chemin = os.path.join(DOSSIER_PIECES, f"{prefixe}{lettre}.png")
            if os.path.isfile(chemin):
                image = pygame.image.load(chemin).convert_alpha()
                images[(blanc, lettre)] = pygame.transform.smoothscale(image, (taille, taille))
    return images


def obtenir_police(taille):
    for nom in POLICES_GLYPHES:
        chemin = pygame.font.match_font(nom)
        if chemin:
            return pygame.font.Font(chemin, taille)
    return pygame.font.SysFont(None, taille)


def charger_ouvertures():
    ouvertures = []
    if not os.path.isdir(DOSSIER_OUVERTURES):
        return ouvertures
    for fichier in sorted(os.listdir(DOSSIER_OUVERTURES)):
        if not fichier.endswith(".json"):
            continue
        try:
            with open(os.path.join(DOSSIER_OUVERTURES, fichier), encoding="utf-8") as f:
                donnees = json.load(f)
        except (json.JSONDecodeError, OSError):
            continue
        if "nom" in donnees and "arbre" in donnees:
            donnees.setdefault("couleur_joueur", "blancs")
            ouvertures.append(donnees)
    return ouvertures


def san_fr(san):
    """Traduit un coup SAN anglais en notation française (Cf3, Fxc4, e8=D...)."""
    if san.startswith("O-O-O"):
        return "grand roque"
    if san.startswith("O-O"):
        return "petit roque"
    if san and san[0] in PIECES_FR:
        san = PIECES_FR[san[0]] + san[1:]
    if "=" in san:
        i = san.index("=") + 1
        if i < len(san) and san[i] in PIECES_FR:
            san = san[:i] + PIECES_FR[san[i]] + san[i + 1:]
    return san


def poids_total(noeud):
    return sum(max(1, int(v)) for v in noeud.get("ia", {}).values())


def lister_lignes(noeud):
    """Toutes les lignes de l'arbre : chemins racine -> feuille (SAN).
    Un coup du joueur qui termine une ligne fait partie du chemin."""
    lignes = []

    def rec(n, coups):
        suite = n.get("suite") or {}
        for san in n.get("toi", []):
            if san not in suite:
                lignes.append(coups + [san])
        if suite:
            for san, enfant in suite.items():
                rec(enfant, coups + [san])
        elif not n.get("toi") and coups:
            lignes.append(list(coups))

    rec(noeud, [])
    return lignes


# --- ENTRAÎNEMENT ---
class Entrainement:
    def __init__(self, ouverture, progression_donnees=None, sur_ligne=None,
                 exclue=None, chapitre=None, a_retravailler=False):
        self.ouverture = ouverture
        self.progression = progression_donnees
        self.sur_ligne = sur_ligne
        self.board = chess.Board()
        self.noeud = ouverture["arbre"]
        self.vue_inversee = ouverture.get("couleur_joueur", "blancs") == "noirs"
        self.selection = None
        self.coups_possibles = []
        self.message = ""
        self.message_couleur = TEXTE
        self.essais = 0
        self.terminee = False
        self.dernier_coup = None
        self.animation = None   # glissement de piece : dict(piece, de, vers,
                                # debut, duree, capturee) ou None
        self.heure_coup_ia = None
        self.historique = []
        self.reprise = None
        self.case_erreur = None
        self.erreur_vive = False
        self.coups_erreur = set()
        self.mode_bases = False
        self.base_coups = []
        self.base_finie = False
        self.mode_ligne = False
        self.ligne_finie = False
        self.nom_ligne = ""
        self.commentaire = ""   # note du PGN (plan du chapitre ou coup joue)
        self.plans = ouverture.get("plans_chapitres") or {}
        self.indices_utilises = 0
        self.indice_case = None
        self.indice_expiration = 0
        self.erreurs_ligne = []
        self.solution_montree = False
        self.lignes = lister_lignes(ouverture["arbre"])
        self.chapitre = chapitre
        self.a_retravailler = a_retravailler
        self.ligne_cible = self.choisir_ligne(exclue)
        if self.ligne_cible:
            noms = ouverture.get("lignes_noms", {})
            self.nom_ligne = noms.get(" ".join(self.ligne_cible), "")
        self.commentaire = self.commentaire_depart()
        self.preparer_tour()

    def commentaire_depart(self):
        """Plan du chapitre (commentaire d'entete du PGN) de la ligne courante."""
        if not self.plans or not self.nom_ligne:
            return ""
        return self.plans.get(base_nom_ligne(self.nom_ligne), "")

    def meme_ligne(self, a, b):
        sa, sb = " ".join(a), " ".join(b)
        return sa.startswith(sb) or sb.startswith(sa)

    def choisir_ligne(self, exclue=None):
        """Ligne que l'ordinateur cherchera a suivre : les lignes deja ratees
        reviennent plus souvent que les autres."""
        if not self.lignes:
            return None
        noms = self.ouverture.get("lignes_noms", {})
        indices = list(range(len(self.lignes)))
        if self.chapitre is not None:
            gardes = [i for i in indices
                      if base_nom_ligne(noms.get(" ".join(self.lignes[i]), ""))
                      == self.chapitre]
            if gardes:
                indices = gardes
        if self.a_retravailler:
            # seulement les lignes ratees plus souvent que reussies ; le filtre
            # est dynamique : une ligne reussie sort du pool au prochain tirage
            gardes = [i for i in indices
                      if progression.poids_lignes(
                          self.progression or {}, self.ouverture["nom"],
                          [" ".join(self.lignes[i])])[0] == 4]
            if gardes:
                indices = gardes
        if exclue is not None and len(indices) > 1:
            gardes = [i for i in indices if not self.meme_ligne(self.lignes[i], exclue)]
            if gardes:
                indices = gardes
        signatures = [" ".join(self.lignes[i]) for i in indices]
        poids = progression.poids_lignes(self.progression or {},
                                         self.ouverture["nom"], signatures)
        choix = random.choices(indices, weights=poids, k=1)[0]
        return self.lignes[choix]

    def demarrer_animation(self, move):
        """Prepare le glissement d'une piece vers sa case d'arrivee.
        A appeler AVANT board.push (il faut lire la position d'avant)."""
        piece = self.board.piece_at(move.from_square)
        if piece is None:
            return
        self.animation = {"piece": piece, "de": move.from_square,
                          "vers": move.to_square,
                          "debut": pygame.time.get_ticks(), "duree": 220,
                          "capturee": self.board.piece_at(move.to_square)}

    def coup_cible(self):
        """Coup que la ligne visee donne a ce tour-ci, ou None."""
        if not self.ligne_cible:
            return None
        i = len(self.historique)
        return self.ligne_cible[i] if i < len(self.ligne_cible) else None

    def construire_bases(self, nb=NB_COUPS_BASES):
        """Ligne de base : coup le plus frequent de l'ordinateur, premier coup
        propose au joueur, sur les nb premiers demi-coups."""
        noeud = self.ouverture["arbre"]
        coups = []
        while len(coups) < nb:
            if "ia" in noeud:
                if not noeud["ia"]:
                    break
                san = max(noeud["ia"], key=noeud["ia"].get)
            elif noeud.get("toi"):
                san = noeud["toi"][0]
            else:
                break
            coups.append(san)
            suivant = noeud.get("suite", {}).get(san)
            if suivant is None:
                break
            noeud = suivant
        return coups

    def reviser_bases(self):
        self.__init__(self.ouverture, self.progression, self.sur_ligne,
                      chapitre=self.chapitre,
                      a_retravailler=self.a_retravailler)
        self.base_coups = self.construire_bases()
        if len(self.base_coups) < 2:
            return
        self.mode_bases = True
        self.historique = list(self.base_coups)
        self.reprise = 0
        self.preparer_tour()

    def jouer_ligne(self, cible, nom):
        """Mode ligne choisie : rejouer une ligne precise depuis le debut,
        coups du joueur imposes (deviations refusees)."""
        self.__init__(self.ouverture, self.progression, self.sur_ligne,
                      chapitre=self.chapitre,
                      a_retravailler=self.a_retravailler)
        if not cible:
            return
        self.mode_ligne = True
        self.nom_ligne = nom
        self.commentaire = self.commentaire_depart()
        self.historique = list(cible)
        self.reprise = 0
        self.preparer_tour()

    def donner_indice(self):
        """Fait clignoter la case de depart du coup attendu du joueur."""
        if self.terminee or self.heure_coup_ia is not None:
            return
        attendu = None
        if self.reprise is not None and self.reprise < len(self.historique):
            attendu = self.historique[self.reprise]
        elif "toi" in self.noeud:
            options = self.noeud["toi"]
            cible = self.coup_cible()
            attendu = cible if cible in options else (options[0] if options else None)
        if attendu is None:
            return
        try:
            move = self.board.parse_san(attendu)
        except ValueError:
            return
        self.indice_case = move.from_square
        self.indice_expiration = pygame.time.get_ticks() + 3000
        self.indices_utilises += 1
        self.message = "Indice : la pièce à bouger clignote en vert."
        self.message_couleur = TEXTE

    def marquer_bases_terminees(self):
        self.terminee = True
        self.heure_coup_ia = None
        self.selection = None
        self.coups_possibles = []
        self.message = (f"Bases révisées ! Tu as rejoué les "
                        f"{len(self.base_coups) // 2} premiers coups de la ligne "
                        f"principale. Espace ou « Nouvelle ligne » pour une vraie "
                        f"ligne, « Réviser les bases » pour recommencer.")
        self.message_couleur = SUCCES

    def preparer_tour(self):
        self.selection = None
        self.coups_possibles = []
        self.essais = 0
        self.indice_case = None
        self.indice_expiration = 0
        if self.terminee:
            return
        if self.mode_bases and self.base_finie:
            self.marquer_bases_terminees()
            return
        if self.mode_ligne and self.ligne_finie:
            self.marquer_terminee(self.historique[-1] if self.historique else None)
            return
        if "ia" in self.noeud:
            self.message = "L'ordinateur réfléchit..."
            self.message_couleur = TEXTE
            self.heure_coup_ia = pygame.time.get_ticks() + DELAI_COUP_IA
        elif "toi" in self.noeud:
            if self.mode_bases:
                numero = (max(0, self.reprise or 0)) // 2 + 1
                self.message = (f"Révision des bases : coup {numero} sur "
                                f"{len(self.base_coups) // 2}. Trouve le coup de "
                                f"la ligne principale.")
            elif self.mode_ligne:
                self.message = (f"{self.nom_ligne} : à toi de jouer, "
                                f"retrouve le coup de la ligne.")
            elif self.erreur_vive:
                self.erreur_vive = False
                adversaire = ("Noirs" if self.ouverture.get("couleur_joueur", "blancs") == "blancs"
                              else "Blancs")
                self.message = f"À toi de jouer : les {adversaire} viennent de fauter " \
                               f"(case en rouge). Punis-les !"
            else:
                self.message = "À toi de jouer : trouve le meilleur coup."
            self.message_couleur = TEXTE
        else:
            self.marquer_terminee()

    def marquer_terminee(self, san=None):
        self.terminee = True
        self.heure_coup_ia = None
        self.selection = None
        self.coups_possibles = []
        self.message = "Ligne terminée ! Bien joué." + self.texte_evaluation(san)
        self.message_couleur = SUCCES
        sons.jouer("fin")
        self.enregistrer_ligne()

    def enregistrer_ligne(self):
        """Compte la ligne jouée dans la progression et la session."""
        if self.mode_bases or not self.historique or self.sur_ligne is None:
            return
        self.sur_ligne({
            "nom": self.ouverture["nom"],
            "ligne": self.nom_ligne or None,
            "reussie": not self.solution_montree,
            "erreurs": list(self.erreurs_ligne),
            "indices": self.indices_utilises,
            "sig": " ".join(self.historique),
        })

    def texte_evaluation(self, san):
        if san is None:
            return ""
        ev = (self.noeud.get("fins") or {}).get(san)
        if not ev:
            ev = self.noeud.get("eval")
        if not ev:
            return ""
        if "mate" in ev:
            return f" Évaluation : mat pour les " \
                   f"{'Blancs' if ev['mate'] > 0 else 'Noirs'}."
        cp = ev["cp"]
        if abs(cp) < 50:
            return " Évaluation : position équilibrée."
        cote = "Blancs" if cp > 0 else "Noirs"
        return f" Évaluation : avantage aux {cote} ({abs(cp) / 100:.1f})."

    def avancer(self, san):
        suivant = self.noeud.get("suite", {}).get(san)
        if suivant is None:
            self.marquer_terminee(san)
        else:
            self.noeud = suivant
            self.preparer_tour()

    def jouer_ia(self):
        if (self.reprise is not None and self.reprise < len(self.historique)
                and self.historique[self.reprise] in self.noeud["ia"]):
            san = self.historique[self.reprise]
            self.reprise += 1
            if self.reprise >= len(self.historique):
                self.reprise = None
                if self.mode_bases:
                    self.base_finie = True
                elif self.mode_ligne:
                    self.ligne_finie = True
        else:
            coups = list(self.noeud["ia"].keys())
            san_cible = self.coup_cible()
            if san_cible is not None and san_cible in coups:
                san = san_cible
            else:
                poids = [max(1, int(self.noeud["ia"][c])) for c in coups]
                san = random.choices(coups, weights=poids, k=1)[0]
            self.historique.append(san)
        err = self.noeud.get("erreur") or {}
        if not self.mode_bases and err.get("san") == san and "case" in err:
            self.case_erreur = chess.parse_square(err["case"])
            self.erreur_vive = True
        move = self.board.parse_san(san)
        self.dernier_coup = move
        self.demarrer_animation(move)
        self.board.push(move)
        sons.jouer("coup")
        self.commentaire = (self.noeud.get("commentaires") or {}).get(san, "")
        self.avancer(san)

    def coup_utilisateur(self, move):
        acceptes = {}
        for san in self.noeud.get("toi", []):
            try:
                m = self.board.parse_san(san)
            except ValueError:
                continue
            acceptes[m.uci()] = san
        choisi = acceptes.get(move.uci())
        if choisi is None:
            self.essais += 1
            self.coups_erreur.add(len(self.board.move_stack))
            try:
                self.erreurs_ligne.append(self.board.san(move))
            except ValueError:
                pass
            if self.essais >= 3 and self.noeud.get("toi"):
                self.solution_montree = True
                solutions = " ou ".join(san_fr(s) for s in self.noeud["toi"])
                self.message = ("Solution : " + solutions +
                                " — rejoue ce coup, ou clique sur « Relancer la ligne ».")
            else:
                self.message = "Coup incorrect ! La pièce reste à sa place. Réessaie."
            self.message_couleur = ERREUR
            self.selection = None
            self.coups_possibles = []
            sons.jouer("erreur")
            return
        if (self.mode_bases or self.mode_ligne) and self.reprise is not None \
                and choisi != self.historique[self.reprise]:
            attendu = self.historique[self.reprise]
            self.essais += 1
            self.coups_erreur.add(len(self.board.move_stack))
            self.erreurs_ligne.append(choisi)
            if self.essais >= 3:
                self.solution_montree = True
                contexte = "la révision" if self.mode_bases else "la ligne"
                self.message = ("Solution : " + san_fr(attendu) +
                                " — rejoue ce coup pour continuer " + contexte + ".")
            else:
                cible = "la ligne principale" if self.mode_bases else "la ligne choisie"
                self.message = (f"Ce n'est pas le coup de {cible} ! "
                                "Réessaie.")
            self.message_couleur = ERREUR
            self.selection = None
            self.coups_possibles = []
            sons.jouer("erreur")
            return
        if self.reprise is not None and self.reprise < len(self.historique):
            if choisi == self.historique[self.reprise]:
                self.reprise += 1
                if self.reprise >= len(self.historique):
                    self.reprise = None
                    if self.mode_bases:
                        self.base_finie = True
                    elif self.mode_ligne:
                        self.ligne_finie = True
            else:
                self.historique = self.historique[:self.reprise] + [choisi]
                self.reprise = None
        else:
            self.historique.append(choisi)
        self.dernier_coup = move
        self.demarrer_animation(move)
        self.board.push(move)
        self.case_erreur = None
        self.commentaire = (self.noeud.get("commentaires") or {}).get(choisi, "")
        sons.jouer("coup")
        self.avancer(choisi)

    def relancer_ligne(self):
        """Reprend la même ligne depuis le début : l'ordinateur rejoue ses coups,
        l'utilisateur rejoue les siens."""
        self.board = chess.Board()
        self.noeud = self.ouverture["arbre"]
        self.terminee = False
        self.commentaire = self.commentaire_depart()
        self.dernier_coup = None
        self.selection = None
        self.coups_possibles = []
        self.essais = 0
        self.message = ""
        self.message_couleur = TEXTE
        self.reprise = None
        self.case_erreur = None
        self.erreur_vive = False
        self.coups_erreur = set()
        self.base_finie = False
        self.ligne_finie = False
        for i, san in enumerate(self.historique):
            if "ia" in self.noeud:
                if san not in self.noeud["ia"]:
                    self.historique = []
                    break
                move = self.board.parse_san(san)
                self.dernier_coup = move
                self.board.push(move)
                self.noeud = self.noeud["suite"][san]
            else:
                self.reprise = i
                self.preparer_tour()
                return
        self.preparer_tour()

    def rejouer(self):
        self.__init__(self.ouverture, self.progression, self.sur_ligne,
                      exclue=self.ligne_cible, chapitre=self.chapitre,
                      a_retravailler=self.a_retravailler)

    def update(self, maintenant):
        if self.indice_expiration and maintenant >= self.indice_expiration:
            self.indice_case = None
            self.indice_expiration = 0
        if self.animation and maintenant >= self.animation["debut"] + self.animation["duree"]:
            self.animation = None
        if self.heure_coup_ia is not None and maintenant >= self.heure_coup_ia and not self.terminee:
            self.heure_coup_ia = None
            self.jouer_ia()

    def case_depuis_pix(self, x, y):
        col = (x - PLATEAU_X) // TAILLE_CASE
        lig = (y - PLATEAU_Y) // TAILLE_CASE
        if not (0 <= col < 8 and 0 <= lig < 8):
            return None
        if self.vue_inversee:
            return chess.square(7 - col, lig)
        return chess.square(col, 7 - lig)

    def clic(self, pos):
        if self.terminee or "toi" not in self.noeud:
            return
        case = self.case_depuis_pix(*pos)
        if case is None:
            self.selection = None
            self.coups_possibles = []
            return
        if self.selection is not None and case in self.coups_possibles:
            move = chess.Move(self.selection, case)
            piece = self.board.piece_at(self.selection)
            if piece and piece.piece_type == chess.PAWN and chess.square_rank(case) in (0, 7):
                move = chess.Move(self.selection, case, promotion=chess.QUEEN)
            if move in self.board.legal_moves:
                self.coup_utilisateur(move)
            return
        piece = self.board.piece_at(case)
        if piece and piece.color == self.board.turn:
            self.selection = case
            self.coups_possibles = [m.to_square for m in self.board.legal_moves if m.from_square == case]
        else:
            self.selection = None
            self.coups_possibles = []


# --- RENDU ---
def dessiner_piece(ecran, police, symbole, blanc, rect, image=None):
    if image is not None:
        ecran.blit(image, image.get_rect(center=rect.center))
        return
    if blanc:
        for dx, dy in ((2, 2), (-2, 2), (2, -2), (-2, -2)):
            ombre = police.render(symbole, True, (20, 20, 20))
            ecran.blit(ombre, ombre.get_rect(center=(rect.centerx + dx, rect.centery + dy)))
        texte = police.render(symbole, True, (255, 255, 255))
    else:
        for dx, dy in ((2, 2), (-2, 2), (2, -2), (-2, -2)):
            contour = police.render(symbole, True, (220, 220, 220))
            ecran.blit(contour, contour.get_rect(center=(rect.centerx + dx, rect.centery + dy)))
        texte = police.render(symbole, True, (20, 20, 20))
    ecran.blit(texte, texte.get_rect(center=rect.center))


def dessiner_plateau(ecran, board, police, police_coords, entrainement, pieces):
    for ligne in range(8):
        for col in range(8):
            if entrainement.vue_inversee:
                case = chess.square(7 - col, ligne)
            else:
                case = chess.square(col, 7 - ligne)
            rect = pygame.Rect(PLATEAU_X + col * TAILLE_CASE, PLATEAU_Y + ligne * TAILLE_CASE,
                               TAILLE_CASE, TAILLE_CASE)
            couleur_base = CLAIRE if (ligne + col) % 2 == 0 else FONCEE
            if entrainement.case_erreur is not None and case == entrainement.case_erreur:
                couleur = teinte_erreur(couleur_base)
            elif case == entrainement.selection or (
                    entrainement.dernier_coup and case in (entrainement.dernier_coup.from_square,
                                                           entrainement.dernier_coup.to_square)):
                couleur = teinte_surlignage(couleur_base)
            elif case == entrainement.indice_case \
                    and pygame.time.get_ticks() % 600 < 330:
                couleur = teinte_surlignage(couleur_base)
            else:
                couleur = couleur_base
            pygame.draw.rect(ecran, couleur, rect)

            couleur_coords = FONCEE if couleur_base == CLAIRE else CLAIRE
            if ligne == 7:
                lettre = chr(ord('a') + (7 - col if entrainement.vue_inversee else col))
                surf = police_coords.render(lettre, True, couleur_coords)
                ecran.blit(surf, surf.get_rect(bottomright=(rect.right - 4, rect.bottom - 3)))
            if col == 0:
                numero = str(ligne + 1 if entrainement.vue_inversee else 8 - ligne)
                surf = police_coords.render(numero, True, couleur_coords)
                ecran.blit(surf, surf.get_rect(topleft=(rect.left + 4, rect.top + 3)))

            piece = board.piece_at(case)
            if piece and not (entrainement.animation
                              and case == entrainement.animation["vers"]):
                # pendant le glissement, la piece arrivee n'est pas encore dessinee
                dessiner_piece(ecran, police, GLYPHES[piece.symbol().upper()],
                               piece.color == chess.WHITE, rect,
                               pieces.get((piece.color == chess.WHITE, piece.symbol().upper())))

    anim = entrainement.animation
    if anim:
        # glissement a la Lichess : la piece vole de sa case de depart a sa
        # case d'arrivee (la piece capturee reste visible dessous)
        t = min(1.0, (pygame.time.get_ticks() - anim["debut"]) / anim["duree"])
        t = 1 - (1 - t) * (1 - t)   # freinage doux en fin de course
        def pixel(case):
            f, r = chess.square_file(case), chess.square_rank(case)
            if entrainement.vue_inversee:
                f, r = 7 - f, 7 - r
            else:
                r = 7 - r   # rang 1 = rangee du BAS a l'ecran
            return (PLATEAU_X + f * TAILLE_CASE, PLATEAU_Y + r * TAILLE_CASE)
        xd, yd = pixel(anim["de"])
        xa, ya = pixel(anim["vers"])
        x = round(xd + (xa - xd) * t)
        y = round(yd + (ya - yd) * t)
        rect_arrivee = pygame.Rect(xa, ya, TAILLE_CASE, TAILLE_CASE)
        if anim["capturee"]:
            dessiner_piece(ecran, police, GLYPHES[anim["capturee"].symbol().upper()],
                           anim["capturee"].color == chess.WHITE, rect_arrivee,
                           pieces.get((anim["capturee"].color == chess.WHITE,
                                       anim["capturee"].symbol().upper())))
        dessiner_piece(ecran, police, GLYPHES[anim["piece"].symbol().upper()],
                       anim["piece"].color == chess.WHITE,
                       pygame.Rect(x, y, TAILLE_CASE, TAILLE_CASE),
                       pieces.get((anim["piece"].color == chess.WHITE,
                                   anim["piece"].symbol().upper())))


def texte_multi_lignes(ecran, texte, police, couleur, x, y, largeur_max):
    lignes = []
    courant = ""
    for mot in texte.split(" "):
        essai = (courant + " " + mot).strip()
        if police.size(essai)[0] <= largeur_max:
            courant = essai
        else:
            if courant:
                lignes.append(courant)
            courant = mot
    if courant:
        lignes.append(courant)
    for i, ligne in enumerate(lignes):
        ecran.blit(police.render(ligne, True, couleur), (x, y + i * (police.get_height() + 6)))
    return y + len(lignes) * (police.get_height() + 6)


def dessiner_historique(ecran, historique, joueur_blanc, police, x, y_haut, y_bas,
                        coups_erreur=()):
    if not historique:
        return
    ecran.blit(police.render("Coups joués :", True, TEXTE), (x, y_haut))
    y = y_haut + 26
    hauteur_ligne = police.get_height() + 4
    paires = list(range(0, len(historique), 2))
    max_lignes = max(1, (y_bas - y) // hauteur_ligne)
    if len(paires) > max_lignes:
        paires = paires[len(paires) - max_lignes:]
    for i in paires:
        surf = police.render(f"{i // 2 + 1}.", True, (150, 154, 170))
        ecran.blit(surf, (x, y))
        x_cur = x + surf.get_width() + 7
        for k in range(i, min(i + 2, len(historique))):
            if k in coups_erreur:
                couleur = ERREUR
            elif (k % 2 == 0) == joueur_blanc:
                couleur = SUCCES
            else:
                couleur = TEXTE
            surf = police.render(san_fr(historique[k]), True, couleur)
            ecran.blit(surf, (x_cur, y))
            x_cur += surf.get_width() + 9
        y += hauteur_ligne


def dessiner_boutons(ecran, boutons, police, souris):
    for label, rect, _action in boutons:
        couleur = BOUTON_SURVOL if rect.collidepoint(souris) else BOUTON
        pygame.draw.rect(ecran, couleur, rect, border_radius=8)
        surf = police.render(label, True, TEXTE)
        taille = police.get_height()
        while surf.get_width() > rect.width - 12 and taille > 12:
            taille -= 2
            surf = pygame.font.SysFont(None, taille).render(label, True, TEXTE)
        ecran.blit(surf, surf.get_rect(center=rect.center))


def base_nom_ligne(nom):
    """Nom de chapitre d'une ligne : nom complet sans le suffixe ' (variante N)'."""
    if not nom:
        return None
    i = nom.find(" (variante ")
    return nom[:i].strip() if i != -1 else nom.strip()


def chapitres_disponibles(lignes, noms, popularite=None):
    """Liste des chapitres presents dans les lignes, du plus joue au moins
    joue (popularite = base masters de Lichess, voir popularite_chapitres.py) ;
    sans donnees, ordre alphabetique."""
    chapitres = set()
    for ligne in lignes:
        base = base_nom_ligne(noms.get(" ".join(ligne), ""))
        if base:
            chapitres.add(base)

    def cle(chapitre):
        p = (popularite or {}).get(chapitre)
        return (-(p["parties"] if p else -1), cle_tri(chapitre))

    return sorted(chapitres, key=cle)


def lignes_du_chapitre(lignes, noms, chapitre):
    """Lignes du chapitre donne (toutes les lignes si chapitre est None)."""
    if chapitre is None:
        return list(lignes)
    gardees = [l for l in lignes
               if base_nom_ligne(noms.get(" ".join(l), "")) == chapitre]
    return gardees or list(lignes)


def construire_menu_lignes(lignes, noms, popularite=None):
    """Entrees du menu : (label, nom, chemin). Les lignes sont groupees par
    chapitre, chapitres les plus joues en premier (ordre de l'arbre sinon)."""
    entrees = []
    for i, ligne in enumerate(lignes):
        nom = noms.get(" ".join(ligne))
        if not nom:
            nom = f"Ligne {i + 1}"
        ap = " ".join(san_fr(s) for s in ligne[:5])
        if len(ligne) > 5:
            ap += "…"
        entrees.append((f"{nom} — {ap}", nom, ligne))
    if popularite:
        def cle(item):
            p = popularite.get(item[1])
            return (-(p["parties"] if p else -1),)
        entrees.sort(key=cle)
    return entrees


def boutons_menu_lignes(entrees, offset, police):
    """Boutons visibles de la liste deroulante des lignes."""
    boutons = [("← Retour", pygame.Rect(20, 20, 140, 44), ("retour_lignes", None))]
    visibles = entrees[offset:offset + LIGNES_VISIBLES]
    y = 90
    for label, nom, chemin in visibles:
        boutons.append((label, pygame.Rect(120, y, LARGEUR - 240, 42),
                        ("ligne", (nom, chemin))))
        y += 50
    return boutons


def boutons_menu_chapitres(entrees, offset, police):
    """Boutons de l'ecran de choix du chapitre a travailler.
    entrees : liste de (label, valeur) ; valeur None = tous les chapitres."""
    boutons = [("← Retour", pygame.Rect(20, 20, 140, 44),
                ("retour_chapitres", None))]
    visibles = entrees[offset:offset + LIGNES_VISIBLES]
    y = 90
    for label, valeur in visibles:
        boutons.append((label, pygame.Rect(120, y, LARGEUR - 240, 42),
                        ("choix_chapitre", valeur)))
        y += 50
    return boutons


def dessiner_progres(ecran, ouvertures, progression, police_titre, police_texte,
                     police_petite):
    """Ecran Mes progres : resume par ouverture (lignes jouees, reussies,
    a retravailler, jamais vues, faute la plus frequente)."""
    titre = police_titre.render("Mes progrès", True, TEXTE)
    ecran.blit(titre, titre.get_rect(center=(LARGEUR // 2, 50)))

    stats = lignes_progres(ouvertures, progression)
    tot_jouees = sum(s["jouees"] for _, s in stats)
    tot_reussies = sum(s["reussies"] for _, s in stats)
    if tot_jouees:
        resume = police_texte.render(
            f"Total : {tot_jouees} ligne(s) jouée(s), {tot_reussies} réussie(s) "
            f"({round(100 * tot_reussies / tot_jouees)} %).", True, TEXTE)
    else:
        resume = police_texte.render(
            "Aucune ligne jouée pour l'instant — lance-toi !", True, TEXTE)
    ecran.blit(resume, (80, 104))

    y = 148
    for ouverture, s in stats:
        if s["jouees"]:
            ligne1 = police_texte.render(
                f"{ouverture['nom']} — {s['jouees']} jouée(s), "
                f"{s['reussies']} réussie(s) "
                f"({round(100 * s['reussies'] / s['jouees'])} %), "
                f"meilleure série {s['serie_max']}", True, TEXTE)
        else:
            ligne1 = police_texte.render(
                f"{ouverture['nom']} — jamais jouée", True, (150, 154, 170))
        ecran.blit(ligne1, (80, y))
        suite = (f"{s['total']} lignes · "
                 f"{s['a_revoir']} à retravailler · "
                 f"{s['jamais']} jamais vues")
        if s["pire_erreur"]:
            suite += f" · faute fréquente : {s['pire_erreur']} (×{s['pire_nb']})"
        couleur_suite = SUCCES if not s["a_revoir"] else ERREUR
        ligne2 = police_petite.render(suite, True, couleur_suite)
        ecran.blit(ligne2, (80, y + 30))
        y += 60
    note = police_petite.render(
        "Échap ou Retour pour revenir au menu", True, (150, 154, 170))
    ecran.blit(note, (80, min(y + 8, HAUTEUR - 36)))


def lignes_progres(ouvertures, progression):
    """Liste [(ouverture, stats)] triee, dans l'ordre affiche sur l'ecran
    Mes progres (chaque ouverture occupe 60 px a partir de y = 148)."""
    tri = sorted(ouvertures, key=lambda o: cle_tri(o["nom"]))
    return [(o, stats_ouverture(o, progression)) for o in tri]


def dessiner_bilan(ecran, evenements, police_titre, police_texte, police_petite):
    """Ecran de bilan affiche a la fermeture apres une session de jeu."""
    titre = police_titre.render("Bilan de la session", True, TEXTE)
    ecran.blit(titre, titre.get_rect(center=(LARGEUR // 2, 70)))
    total = len(evenements)
    reussies = sum(1 for e in evenements if e["reussie"])
    y = 150
    if total:
        surf = police_texte.render(
            f"{total} ligne(s) jouée(s), {reussies} réussie(s).", True, TEXTE)
        ecran.blit(surf, (80, y))
        y += 44
        fautes = Counter()
        for e in evenements:
            for san in e["erreurs"]:
                fautes[san] += 1
        if fautes:
            pires = ", ".join(f"{san_fr(s)} (×{n})" for s, n in fautes.most_common(5))
            surf = police_texte.render("Coups à revoir : " + pires, True, ERREUR)
            ecran.blit(surf, (80, y))
            y += 44
        surf = police_petite.render("Dernières lignes :", True, (150, 154, 170))
        ecran.blit(surf, (80, y))
        y += 30
        for e in reversed(evenements[-10:]):
            statut = "réussie" if e["reussie"] else "ratée"
            couleur = SUCCES if e["reussie"] else ERREUR
            details = []
            if e["erreurs"]:
                details.append(f"{len(e['erreurs'])} erreur(s)")
            if e["indices"]:
                details.append(f"{e['indices']} indice(s)")
            detail = (" (" + ", ".join(details) + ")") if details else ""
            ligne = f"{e['nom']} — {e['ligne'] or 'ligne libre'} : {statut}{detail}"
            ecran.blit(police_texte.render(ligne, True, couleur), (100, y))
            y += 30
    else:
        surf = police_texte.render("Aucune ligne jouée pendant cette session.",
                                   True, TEXTE)
        ecran.blit(surf, (80, y))
    aide = police_petite.render(
        "Appuie sur une touche ou ferme la fenêtre pour quitter. "
        "Ta progression est enregistrée dans progression.json.", True, TEXTE)
    ecran.blit(aide, aide.get_rect(center=(LARGEUR // 2, HAUTEUR - 40)))


def boutons_menu_couleur(police):
    Largeur, H = 260, 70
    cx = LARGEUR // 2 - Largeur // 2
    return [
        ("Jouer les Blancs", pygame.Rect(cx, 210, Largeur, H), ("couleur", "blancs")),
        ("Jouer les Noirs", pygame.Rect(cx, 310, Largeur, H), ("couleur", "noirs")),
        ("Mes progrès", pygame.Rect(cx, 410, Largeur, H), ("progres", None)),
    ]


def cle_tri(texte):
    """Cle de tri insensible aux accents (E avant F, etc.)."""
    return unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()


def familles_ouvertures(ouvertures, couleur):
    """Regroupe les ouvertures d'une couleur par famille : tout ce qui precede
    ' : ' dans le nom (par ex. 'Slave' et 'Slave : pieges' -> famille 'Slave').
    Renvoie [(famille, [ouvertures...]), ...] trie par nom de famille."""
    groupes = {}
    for ouverture in ouvertures:
        if ouverture.get("couleur_joueur", "blancs") != couleur:
            continue
        famille = ouverture["nom"].split(" : ")[0].strip()
        groupes.setdefault(famille, []).append(ouverture)
    return [(f, groupes[f]) for f in sorted(groupes, key=cle_tri)]


def stats_ouverture(ouverture, progression):
    """Statistiques d'une ouverture pour l'ecran Mes progres :
    dict(jouees, reussies, serie_max, total, a_revoir, jamais, pire_erreur,
    pire_nb)."""
    lignes = lister_lignes(ouverture["arbre"])
    donnees = progression.get(ouverture["nom"], {})
    infos = donnees.get("lignes", {})
    total = len(lignes)
    a_revoir = jamais = 0
    for ligne in lignes:
        sig = " ".join(ligne)
        ratees = reussies = 0
        for s, v in infos.items():
            if s.startswith(sig) or sig.startswith(s):
                ratees += v.get("ratees", 0)
                reussies += v.get("reussies", 0)
        if ratees > reussies:
            a_revoir += 1
        if not ratees and not reussies:
            jamais += 1
    erreurs = donnees.get("erreurs", {})
    if erreurs:
        san, nb = max(erreurs.items(), key=lambda kv: kv[1])
        pire_erreur, pire_nb = san_fr(san), nb
    else:
        pire_erreur, pire_nb = None, 0
    return {"jouees": donnees.get("jouees", 0),
            "reussies": donnees.get("reussies", 0),
            "serie_max": donnees.get("serie_max", 0),
            "total": total, "a_revoir": a_revoir, "jamais": jamais,
            "pire_erreur": pire_erreur, "pire_nb": pire_nb}


def boutons_menu_ouvertures(ouvertures, couleur, police):
    familles = familles_ouvertures(ouvertures, couleur)
    boutons = [("← Retour", pygame.Rect(20, 20, 140, 44), ("retour", None))]
    y = 200
    for famille, liste in familles:
        if len(liste) == 1:
            boutons.append((famille, pygame.Rect(LARGEUR // 2 - 200, y, 400, 62),
                            ("ouverture", liste[0])))
        else:
            boutons.append((famille + "  ▸", pygame.Rect(LARGEUR // 2 - 200, y, 400, 62),
                            ("famille", (famille, liste))))
        y += 80
    return boutons, familles


def boutons_menu_variantes(famille, liste, police):
    boutons = [("← Retour", pygame.Rect(20, 20, 140, 44), ("retour_famille", None))]
    y = 200
    for ouverture in liste:
        boutons.append((ouverture["nom"], pygame.Rect(LARGEUR // 2 - 200, y, 400, 62),
                        ("ouverture", ouverture)))
        y += 80
    return boutons


def main():
    pygame.init()
    sons.init()
    ecran = pygame.display.set_mode((LARGEUR, HAUTEUR))
    pygame.display.set_caption("Entraîneur d'ouvertures")
    horloge = pygame.time.Clock()
    police_titre = pygame.font.SysFont(None, 52, bold=True)
    police_bouton = pygame.font.SysFont(None, 32)
    police_texte = pygame.font.SysFont(None, 26)
    police_petite = pygame.font.SysFont(None, 20)
    police_pieces = obtenir_police(int(TAILLE_CASE * 0.78))
    police_coords = pygame.font.SysFont(None, int(TAILLE_CASE * 0.22))
    pieces = charger_pieces(TAILLE_CASE)

    ouvertures = charger_ouvertures()
    progression_donnees = progression.charger()
    session_evenements = []

    def traiter_ligne(evenement):
        progression.enregistrer_ligne(progression_donnees,
                                      evenement["nom"], evenement)
        progression.sauvegarder(progression_donnees)
        session_evenements.append(evenement)

    etat = "couleur"
    couleur_choisie = "blancs"
    famille_choisie = None  # (nom de famille, [ouvertures]) pour le sous-menu
    entrainement = None
    familles = []
    menu_lignes = []
    defilement_lignes = 0
    menu_chapitres = []
    defilement_chapitres = 0
    confirmation_progres = None
    autoquit_ms = int(os.environ.get("CHESS_AUTOQUIT_MS", "0"))
    debut = pygame.time.get_ticks()

    while True:
        souris = pygame.mouse.get_pos()
        if etat == "couleur":
            boutons = boutons_menu_couleur(police_bouton)
        elif etat == "ouverture":
            boutons, familles = boutons_menu_ouvertures(ouvertures, couleur_choisie, police_bouton)
        elif etat == "variantes":
            boutons = boutons_menu_variantes(famille_choisie[0], famille_choisie[1],
                                             police_bouton)
        elif etat == "progres":
            boutons = [("← Retour", pygame.Rect(20, 20, 140, 44),
                        ("retour", None)),
                       ("Vraiment tout effacer ?" if confirmation_progres == "tout"
                        else "Effacer mes progrès",
                        pygame.Rect(LARGEUR - 264, 20, 244, 44),
                        ("effacer_progres", None))]
            # Un petit bouton Retravailler (si des lignes sont ratees) et un
            # bouton Effacer, alignes sur la ligne de chaque ouverture
            for i, (ouv, s) in enumerate(lignes_progres(ouvertures,
                                                        progression_donnees)):
                if s["a_revoir"]:
                    boutons.append(
                        (f"Retravailler ({s['a_revoir']})",
                         pygame.Rect(LARGEUR - 274, 148 + 60 * i, 124, 32),
                         ("retravailler", ouv)))
                boutons.append(
                    ("Confirmer ?" if confirmation_progres == ouv["nom"]
                     else "Effacer",
                     pygame.Rect(LARGEUR - 140, 148 + 60 * i, 110, 32),
                     ("effacer_ouverture", ouv["nom"])))
        elif etat == "lignes":
            boutons = boutons_menu_lignes(menu_lignes, defilement_lignes, police_texte)
        elif etat == "chapitres":
            boutons = boutons_menu_chapitres(menu_chapitres, defilement_chapitres,
                                             police_texte)
        else:
            Largeur, H = PANNEAU_LARGEUR, 48
            demi = (Largeur - 12) // 2
            x2 = PANNEAU_X + demi + 12
            boutons = [("Menu", pygame.Rect(PANNEAU_X, PLATEAU_Y, Largeur, H), ("menu", None)),
                       ("Relancer la ligne",
                        pygame.Rect(PANNEAU_X, PLATEAU_Y + 56, demi, H),
                        ("relancer", None)),
                       ("Nouvelle ligne",
                        pygame.Rect(x2, PLATEAU_Y + 56, demi, H),
                        ("rejouer", None)),
                       ("Choisir une ligne",
                        pygame.Rect(PANNEAU_X, PLATEAU_Y + 112, demi, H),
                        ("lignes", None)),
                       ("Travailler un chapitre",
                        pygame.Rect(x2, PLATEAU_Y + 112, demi, H),
                        ("chapitres", None)),
                       ("Réviser les bases",
                        pygame.Rect(PANNEAU_X, PLATEAU_Y + 168, demi, H),
                        ("bases", None)),
                       ("Indice",
                        pygame.Rect(x2, PLATEAU_Y + 168, demi, H),
                        ("indice", None))]

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                if autoquit_ms or etat == "bilan" or not session_evenements:
                    pygame.quit()
                    sys.exit()
                etat = "bilan"
            if event.type == pygame.KEYDOWN:
                if etat == "bilan":
                    pygame.quit()
                    sys.exit()
                if event.key == pygame.K_ESCAPE:
                    if etat == "jeu":
                        etat = "couleur"
                    elif etat == "lignes" or etat == "chapitres":
                        etat = "jeu"
                    elif etat == "variantes":
                        etat = "ouverture"
                    elif etat == "ouverture" or etat == "progres":
                        etat = "couleur"
                        confirmation_progres = None
                elif event.key == pygame.K_SPACE and etat == "jeu" and entrainement.terminee:
                    entrainement.rejouer()
                elif etat == "lignes" and event.key == pygame.K_DOWN:
                    defilement_lignes = min(defilement_lignes + 1,
                                            max(0, len(menu_lignes) - LIGNES_VISIBLES))
                elif etat == "lignes" and event.key == pygame.K_UP:
                    defilement_lignes = max(0, defilement_lignes - 1)
                elif etat == "chapitres" and event.key == pygame.K_DOWN:
                    defilement_chapitres = min(defilement_chapitres + 1,
                                               max(0, len(menu_chapitres) - LIGNES_VISIBLES))
                elif etat == "chapitres" and event.key == pygame.K_UP:
                    defilement_chapitres = max(0, defilement_chapitres - 1)
            if event.type == pygame.MOUSEWHEEL and etat == "lignes":
                defilement_lignes = max(0, min(defilement_lignes - event.y,
                                               max(0, len(menu_lignes) - LIGNES_VISIBLES)))
            if event.type == pygame.MOUSEWHEEL and etat == "chapitres":
                defilement_chapitres = max(0, min(defilement_chapitres - event.y,
                                                  max(0, len(menu_chapitres) - LIGNES_VISIBLES)))
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if etat == "bilan":
                    pygame.quit()
                    sys.exit()
                for label, rect, action in boutons:
                    if rect.collidepoint(event.pos):
                        genre, valeur = action
                        if genre == "couleur":
                            couleur_choisie = valeur
                            etat = "ouverture"
                        elif genre == "retour":
                            etat = "couleur"
                            confirmation_progres = None
                        elif genre == "progres":
                            etat = "progres"
                        elif genre == "retravailler":
                            confirmation_progres = None
                            entrainement = Entrainement(valeur, progression_donnees,
                                                        traiter_ligne,
                                                        a_retravailler=True)
                            etat = "jeu"
                        elif genre == "effacer_progres":
                            if confirmation_progres == "tout":
                                progression_donnees.clear()
                                progression.sauvegarder(progression_donnees)
                                confirmation_progres = None
                            else:
                                confirmation_progres = "tout"
                        elif genre == "effacer_ouverture":
                            if confirmation_progres == valeur:
                                progression_donnees.pop(valeur, None)
                                progression.sauvegarder(progression_donnees)
                                confirmation_progres = None
                            else:
                                confirmation_progres = valeur
                        elif genre == "famille":
                            famille_choisie = valeur
                            etat = "variantes"
                        elif genre == "retour_famille":
                            etat = "ouverture"
                        elif genre == "menu":
                            etat = "couleur"
                        elif genre == "rejouer":
                            entrainement.rejouer()
                        elif genre == "relancer":
                            entrainement.relancer_ligne()
                        elif genre == "bases":
                            entrainement.reviser_bases()
                        elif genre == "lignes":
                            noms = entrainement.ouverture.get("lignes_noms", {})
                            menu_lignes = construire_menu_lignes(
                                lignes_du_chapitre(entrainement.lignes, noms,
                                                   entrainement.chapitre),
                                noms,
                                entrainement.ouverture.get("popularite_chapitres"))
                            defilement_lignes = 0
                            etat = "lignes"
                        elif genre == "retour_lignes":
                            etat = "jeu"
                        elif genre == "chapitres":
                            noms = entrainement.ouverture.get("lignes_noms", {})
                            pop = entrainement.ouverture.get("popularite_chapitres")
                            lst = chapitres_disponibles(
                                entrainement.lignes, noms, pop)
                            menu_chapitres = [("Tous les chapitres", None)]
                            for c in lst:
                                p = (pop or {}).get(c)
                                if p and p.get("parties") is not None:
                                    n = p["parties"]
                                    label = f"{c}  ({n} partie{'s' if n != 1 else ''})"
                                else:
                                    label = c
                                menu_chapitres.append((label, c))
                            defilement_chapitres = 0
                            etat = "chapitres"
                        elif genre == "retour_chapitres":
                            etat = "jeu"
                        elif genre == "choix_chapitre":
                            entrainement.chapitre = valeur
                            entrainement.rejouer()
                            etat = "jeu"
                        elif genre == "ligne":
                            nom, chemin = valeur
                            entrainement.jouer_ligne(chemin, nom)
                            etat = "jeu"
                        elif genre == "indice":
                            entrainement.donner_indice()
                        elif genre == "ouverture":
                            entrainement = Entrainement(valeur, progression_donnees,
                                                        traiter_ligne)
                            etat = "jeu"
                        break
                else:
                    if etat == "jeu":
                        entrainement.clic(event.pos)

        if etat == "jeu":
            entrainement.update(pygame.time.get_ticks())

        # --- Dessin ---
        ecran.fill(FOND)
        if etat == "couleur":
            titre = police_titre.render("Entraîneur d'ouvertures", True, TEXTE)
            ecran.blit(titre, titre.get_rect(center=(LARGEUR // 2, 120)))
            sous = police_texte.render("Choisis ta couleur :", True, TEXTE)
            ecran.blit(sous, sous.get_rect(center=(LARGEUR // 2, 190)))
            dessiner_boutons(ecran, boutons, police_bouton, souris)
        elif etat == "progres":
            dessiner_progres(ecran, ouvertures, progression_donnees,
                             police_titre, police_texte, police_petite)
            dessiner_boutons(ecran, boutons, police_bouton, souris)
        elif etat == "ouverture":
            titre = police_titre.render("Choisis l'ouverture à travailler", True, TEXTE)
            ecran.blit(titre, titre.get_rect(center=(LARGEUR // 2, 120)))
            dessiner_boutons(ecran, boutons, police_bouton, souris)
            if not familles:
                msg = police_texte.render(
                    "Aucun fichier d'ouverture trouvé pour les " + couleur_choisie +
                    " dans le dossier ouvertures/", True, ERREUR)
                ecran.blit(msg, msg.get_rect(center=(LARGEUR // 2, 420)))
        elif etat == "variantes":
            titre = police_titre.render("Choisis la variante", True, TEXTE)
            ecran.blit(titre, titre.get_rect(center=(LARGEUR // 2, 120)))
            sous = police_texte.render(famille_choisie[0], True, (150, 154, 170))
            ecran.blit(sous, sous.get_rect(center=(LARGEUR // 2, 165)))
            dessiner_boutons(ecran, boutons, police_bouton, souris)
        elif etat == "lignes":
            titre = police_titre.render("Choisis la ligne à travailler", True, TEXTE)
            ecran.blit(titre, titre.get_rect(center=(LARGEUR // 2, 55)))
            dessiner_boutons(ecran, boutons, police_texte, souris)
            if len(menu_lignes) > LIGNES_VISIBLES:
                info = police_petite.render(
                    f"{defilement_lignes + 1}–{min(len(menu_lignes), defilement_lignes + LIGNES_VISIBLES)} "
                    f"sur {len(menu_lignes)} — molette ou flèches pour défiler",
                    True, (150, 154, 170))
                ecran.blit(info, info.get_rect(center=(LARGEUR // 2, HAUTEUR - 20)))
        elif etat == "chapitres":
            titre = police_titre.render("Choisis le chapitre à travailler", True, TEXTE)
            ecran.blit(titre, titre.get_rect(center=(LARGEUR // 2, 55)))
            dessiner_boutons(ecran, boutons, police_texte, souris)
            if len(menu_chapitres) > LIGNES_VISIBLES:
                info = police_petite.render(
                    f"{defilement_chapitres + 1}–{min(len(menu_chapitres), defilement_chapitres + LIGNES_VISIBLES)} "
                    f"sur {len(menu_chapitres)} — molette ou flèches pour défiler",
                    True, (150, 154, 170))
                ecran.blit(info, info.get_rect(center=(LARGEUR // 2, HAUTEUR - 20)))
        elif etat == "bilan":
            dessiner_bilan(ecran, session_evenements, police_titre, police_texte,
                           police_petite)
        else:
            dessiner_plateau(ecran, entrainement.board, police_pieces, police_coords,
                             entrainement, pieces)
            dessiner_boutons(ecran, boutons, police_bouton, souris)
            y_message = PLATEAU_Y + 224
            if entrainement.chapitre:
                badge = police_petite.render(
                    "Chapitre : " + entrainement.chapitre, True, SUCCES)
                ecran.blit(badge, (PANNEAU_X, PLATEAU_Y + 224))
                y_message = PLATEAU_Y + 244
            elif entrainement.a_retravailler:
                badge = police_petite.render(
                    "Lignes à retravailler uniquement", True, ERREUR)
                ecran.blit(badge, (PANNEAU_X, PLATEAU_Y + 224))
                y_message = PLATEAU_Y + 244
            y = texte_multi_lignes(ecran, entrainement.message, police_texte,
                                   entrainement.message_couleur,
                                   PANNEAU_X, y_message, PANNEAU_LARGEUR)
            y_infos = y + (54 if not entrainement.terminee else 26)
            if not entrainement.terminee:
                if "ia" in entrainement.noeud:
                    sous = police_petite.render(
                        f"Coups possibles de l'ordinateur ici : {poids_total(entrainement.noeud)} pts de poids",
                        True, TEXTE)
                    ecran.blit(sous, (PANNEAU_X, y + 20))
                else:
                    sous = police_petite.render(
                        f"Essais sur cette position : {entrainement.essais} — "
                        f"indices utilisés : {entrainement.indices_utilises}",
                        True, TEXTE)
                    ecran.blit(sous, (PANNEAU_X, y + 20))
                aide = police_petite.render("Échap : menu", True, TEXTE)
                ecran.blit(aide, (PANNEAU_X, HAUTEUR - 50))
            if entrainement.commentaire:
                y_infos = texte_multi_lignes(
                    ecran, "« " + entrainement.commentaire + " »",
                    police_petite, (150, 154, 170), PANNEAU_X, y_infos,
                    PANNEAU_LARGEUR) + 8
            dessiner_historique(ecran, entrainement.historique,
                                entrainement.ouverture.get("couleur_joueur", "blancs") == "blancs",
                                police_petite, PANNEAU_X, y_infos,
                                HAUTEUR - 60, entrainement.coups_erreur)

        pygame.display.flip()
        horloge.tick(FPS)

        if autoquit_ms and pygame.time.get_ticks() - debut > autoquit_ms:
            pygame.event.post(pygame.event.Event(pygame.QUIT))


if __name__ == "__main__":
    main()
