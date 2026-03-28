"""
Podcast IA - Programme principal

Enregistre une conversation podcast interactif avec une IA en français.
L'IA joue le rôle d'un animateur qui pose des questions, réagit aux réponses
et conclut l'émission quand le temps est écoulé.

Usage :
    python podcast.py
    python podcast.py --sujet "La cuisine française" --duree 15
    python podcast.py --sujet "L'IA dans notre vie" --duree 5 --voix fr-FR-HenriNeural
    python podcast.py --liste-voix
    python podcast.py --tester-voix
"""
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from config import OPENROUTER_API_KEY, DUREE_DEFAUT, TTS_VOICE, LECTEUR_MOTEUR
import llm
import tts
import tts_moteurs
import stt

# Instructions vocales pour OpenAI TTS — style Alex animateur podcast
INSTRUCTIONS_ALEX = (
    "Tu es Alex, animateur d'un podcast en français. "
    "Voix chaleureuse, naturelle, engagée. Parle comme en direct devant des auditeurs. "
    "Varie le rythme, laisse respirer les questions, marque les moments forts."
)


# ──────────────────────────────────────────────────────────────────────────────
# Vérifications au démarrage
# ──────────────────────────────────────────────────────────────────────────────

def verifier_configuration() -> None:
    """Vérifie que les prérequis sont réunis avant de lancer le podcast."""
    if not OPENROUTER_API_KEY:
        sys.exit(1)


# ──────────────────────────────────────────────────────────────────────────────
# Sauvegarde / reprise de session
# ──────────────────────────────────────────────────────────────────────────────

CHEMIN_SESSION = Path("session_en_cours.json")


def sauvegarder_session(
    historique: list[dict],
    sujet: str,
    duree_minutes: int,
    voix: str,
    moteur: str,
    contexte: str,
    temps_ecoule: float,
) -> None:
    """Persiste l'état courant de la session pour permettre une reprise."""
    donnees = {
        "sujet": sujet,
        "duree_minutes": duree_minutes,
        "voix": voix,
        "moteur": moteur,
        "contexte": contexte,
        "temps_ecoule": temps_ecoule,
        "historique": historique,
    }
    CHEMIN_SESSION.write_text(json.dumps(donnees, ensure_ascii=False, indent=2), encoding="utf-8")


def charger_session() -> dict | None:
    """Charge une session interrompue, ou retourne None si aucune n'existe."""
    if not CHEMIN_SESSION.exists():
        return None
    try:
        return json.loads(CHEMIN_SESSION.read_text(encoding="utf-8"))
    except Exception:
        return None


# ──────────────────────────────────────────────────────────────────────────────
# Sauvegarde de la transcription
# ──────────────────────────────────────────────────────────────────────────────

def sauvegarder_transcription(historique: list[dict], sujet: str, duree_minutes: int) -> None:
    """
    Sauvegarde la transcription du podcast dans deux formats :
    - JSON : structure complète pour traitement ultérieur
    - TXT  : format lisible pour relecture humaine

    Args:
        historique: Liste des messages {role, content} de la conversation
        sujet: Thème du podcast
        duree_minutes: Durée planifiée de l'enregistrement
    """
    horodatage = datetime.now().strftime("%Y%m%d_%H%M%S")
    nom_base = f"podcast_{horodatage}"

    # --- Fichier JSON ---
    chemin_json = Path(f"{nom_base}.json")
    donnees = {
        "sujet": sujet,
        "duree_minutes": duree_minutes,
        "date": datetime.now().isoformat(),
        "historique": historique,
    }
    chemin_json.write_text(json.dumps(donnees, ensure_ascii=False, indent=2), encoding="utf-8")

    # --- Fichier TXT lisible ---
    chemin_txt = Path(f"{nom_base}.txt")
    lignes = [
        f"PODCAST : {sujet}",
        f"Date    : {datetime.now().strftime('%d/%m/%Y a %H:%M')}",
        f"Duree   : {duree_minutes} minutes",
        "=" * 60,
        "",
    ]
    for message in historique:
        if message["role"] == "assistant":
            lignes.append("ANIMATEUR :")
        else:
            lignes.append("INVITE :")
        lignes.append(message["content"])
        lignes.append("")

    chemin_txt.write_text("\n".join(lignes), encoding="utf-8")

    print(f"\nTranscription sauvegardee : {chemin_txt}")
    print(f"Format JSON              : {chemin_json}")


# ──────────────────────────────────────────────────────────────────────────────
# Boucle principale du podcast
# ──────────────────────────────────────────────────────────────────────────────

def charger_breef(chemin: str = "breef.md") -> str:
    """
    Charge le fichier de contexte de session (breef.md) s'il existe.

    Returns:
        Le contenu du fichier, ou une chaîne vide si le fichier est absent.
    """
    p = Path(chemin)
    if p.exists():
        contenu = p.read_text(encoding="utf-8").strip()
        return contenu
    return ""


def boucle_podcast(
    sujet: str,
    duree_minutes: int,
    voix: str,
    moteur: str = "edge",
    contexte: str = "",
    historique_initial: list[dict] | None = None,
    temps_deja_ecoule: float = 0.0,
) -> list[dict]:
    """
    Orchestre la conversation entre l'animateur IA et l'utilisateur.

    Flux de chaque tour :
      1. L'animateur génère une réaction + question (LLM)
      2. L'animateur prononce son texte (TTS)
      3. L'utilisateur répond à voix haute
      4. La réponse est transcrite (STT)
      5. Retour à l'étape 1 jusqu'à expiration du temps
      6. L'animateur donne une conclusion finale

    Args:
        sujet: Thème du podcast
        duree_minutes: Durée totale souhaitée en minutes
        voix: Identifiant de la voix TTS
        moteur: Moteur TTS ("edge" | "openai" | "google")
        contexte: Contenu du fichier breef.md
        historique_initial: Historique chargé depuis une session interrompue (reprise)
        temps_deja_ecoule: Secondes déjà écoulées lors d'une reprise

    Returns:
        L'historique complet de la conversation
    """
    en_reprise = historique_initial is not None
    historique: list[dict] = list(historique_initial) if en_reprise else []
    # debut est reculé dans le passé pour que le temps restant soit correct
    debut = time.time() - temps_deja_ecoule
    duree_secondes = duree_minutes * 60

    minutes_restantes_affichage = (duree_secondes - temps_deja_ecoule) / 60
    print(f"\n{'=' * 60}")
    print(f"  PODCAST : {sujet}")
    if en_reprise:
        print(f"  Reprise - temps restant : {minutes_restantes_affichage:.0f} minutes")
    else:
        print(f"  Duree   : {duree_minutes} minutes")
    print(f"{'=' * 60}\n")

    if not en_reprise:
        # ── Tour initial : l'animateur ouvre le podcast ────────────────────────
        amorce = [
            {
                "role": "user",
                "content": (
                    f"Lance l'interview sur le sujet '{sujet}'. "
                    "Commence par une courte introduction du podcast et de l'invité, "
                    "puis pose ta première question."
                ),
            }
        ]
        minutes_restantes = float(duree_minutes)
        introduction = llm.obtenir_reaction(amorce, sujet, minutes_restantes, contexte)
        print(f"\nAnimateur : {introduction}\n")
        tts_moteurs.parler(introduction, moteur, INSTRUCTIONS_ALEX)
        historique.append({"role": "assistant", "content": introduction})
        sauvegarder_session(historique, sujet, duree_minutes, voix, moteur, contexte, time.time() - debut)
    # En reprise, on entre directement dans la boucle sans intervention initiale

    # ── Boucle principale ──────────────────────────────────────────────────────
    while True:
        temps_ecoule = time.time() - debut
        secondes_restantes = duree_secondes - temps_ecoule
        minutes_restantes = secondes_restantes / 60

        # ── Vérification fin de temps ──────────────────────────────────────────
        if secondes_restantes <= 0:
            conclusion = llm.obtenir_conclusion(historique, sujet, contexte)
            print(f"\nAnimateur (conclusion) : {conclusion}\n")
            tts_moteurs.parler(conclusion, moteur, INSTRUCTIONS_ALEX)
            historique.append({"role": "assistant", "content": conclusion})
            break

        # ── Capture de la réponse de l'utilisateur ─────────────────────────────
        texte_utilisateur = stt.ecouter()

        if texte_utilisateur:
            historique.append({"role": "user", "content": texte_utilisateur})
        else:
            historique.append(
                {
                    "role": "user",
                    "content": "[L'invite n'a pas repondu. Continue l'interview en relancant la conversation.]",
                }
            )

        # ── Recalcul du temps après la réponse de l'utilisateur ───────────────
        temps_ecoule = time.time() - debut
        secondes_restantes = duree_secondes - temps_ecoule
        minutes_restantes = secondes_restantes / 60

        if secondes_restantes <= 0:
            print("\n[Temps ecoule - generation de la conclusion...]")
            conclusion = llm.obtenir_conclusion(historique, sujet, contexte)
            print(f"\nAnimateur (conclusion) : {conclusion}\n")
            tts_moteurs.parler(conclusion, moteur, INSTRUCTIONS_ALEX)
            historique.append({"role": "assistant", "content": conclusion})
            break

        # ── Génération de la prochaine intervention de l'animateur ────────────
        reaction = llm.obtenir_reaction(historique, sujet, minutes_restantes, contexte)
        print(f"\nAnimateur : {reaction}\n")
        tts_moteurs.parler(reaction, moteur, INSTRUCTIONS_ALEX)
        historique.append({"role": "assistant", "content": reaction})

        # Sauvegarde après chaque échange complet
        sauvegarder_session(historique, sujet, duree_minutes, voix, moteur, contexte, time.time() - debut)

    # Fin normale : on supprime le fichier de session
    if CHEMIN_SESSION.exists():
        CHEMIN_SESSION.unlink()

    return historique


# ──────────────────────────────────────────────────────────────────────────────
# Test interactif des voix
# ──────────────────────────────────────────────────────────────────────────────

PHRASE_TEST = "Bonjour, je suis votre animateur pour ce podcast. Bienvenue dans cette émission !"


# ──────────────────────────────────────────────────────────────────────────────
# Point d'entrée
# ──────────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Enregistre un podcast interactif avec une IA en francais.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Exemples :
  python podcast.py
  python podcast.py --sujet "La gastronomie francaise" --duree 15
  python podcast.py --sujet "L'intelligence artificielle" --duree 5 --voix fr-FR-HenriNeural
  python podcast.py --liste-voix
  python podcast.py --tester-voix
        """,
    )
    parser.add_argument(
        "--sujet", "-s",
        default=None,
        help="Theme du podcast (demande interactivement si absent)",
    )
    parser.add_argument(
        "--duree", "-d",
        type=int,
        default=DUREE_DEFAUT,
        help=f"Duree de l'enregistrement en minutes (defaut : {DUREE_DEFAUT})",
    )
    parser.add_argument(
        "--moteur", "-m",
        choices=["edge", "openai", "google"],
        default=LECTEUR_MOTEUR,
        help=f"Moteur TTS (defaut : {LECTEUR_MOTEUR})",
    )
    parser.add_argument(
        "--voix", "-v",
        default=None,
        help="Voix TTS (nom Edge, preset OpenAI, nom Google)",
    )
    parser.add_argument(
        "--liste-voix",
        action="store_true",
        help="Affiche les voix disponibles pour le moteur choisi et quitte",
    )
    parser.add_argument(
        "--tester-voix",
        action="store_true",
        help="Mode interactif pour ecouter et choisir une voix",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Ne pas sauvegarder la transcription apres l'enregistrement",
    )

    args = parser.parse_args()

    # ── Liste des voix disponibles ─────────────────────────────────────────────
    if args.liste_voix:
        tts_moteurs.lister_voix(args.moteur)
        return

    # ── Test interactif des voix ───────────────────────────────────────────────
    if args.tester_voix:
        tts_moteurs.tester_voix_interactif(args.moteur, PHRASE_TEST)
        return

    # ── Vérifications préalables ───────────────────────────────────────────────
    verifier_configuration()

    # ── Détection d'une session interrompue ───────────────────────────────────
    session = charger_session()
    historique_initial = None
    temps_deja_ecoule = 0.0

    if session:
        duree_rest = session["duree_minutes"] * 60 - session["temps_ecoule"]
        print(f"\nSession interrompue detectee :")
        print(f"  Sujet          : {session['sujet']}")
        print(f"  Temps restant  : {duree_rest / 60:.0f} minutes")
        print(f"  Echanges       : {len(session['historique'])} messages")
        choix = input("\nReprendre cette session ? [O/n] : ").strip().lower()
        if choix in ("", "o", "oui", "y", "yes"):
            args.sujet = session["sujet"]
            args.duree = session["duree_minutes"]
            args.moteur = session.get("moteur", "edge")
            historique_initial = session["historique"]
            temps_deja_ecoule = session["temps_ecoule"]
            contexte = session["contexte"]
            print(f"\nReprise en cours...")
        else:
            # L'utilisateur refuse la reprise : on efface la session
            CHEMIN_SESSION.unlink()
            session = None

    if session is None:
        # ── Nouvelle session ───────────────────────────────────────────────────
        # Configuration de la voix active
        if args.voix:
            if args.moteur == "edge":
                tts_moteurs.VOIX_EDGE = args.voix
                tts.VOIX_ACTIVE = args.voix
            elif args.moteur == "openai":
                tts_moteurs.VOIX_OPENAI = args.voix
            elif args.moteur == "google":
                tts_moteurs.VOIX_GOOGLE = args.voix

        if not args.sujet:
            args.sujet = input("Sujet du podcast : ").strip()
            if not args.sujet:
                args.sujet = "Les passions et les projets de l'invite"

        print(f"\nPret a enregistrer !")
        print(f"  Sujet  : {args.sujet}")
        print(f"  Duree  : {args.duree} minutes")
        print(f"  Moteur : {args.moteur.upper()}")
        print(f"\nAppuyez sur Entree pour commencer...")
        input()

        contexte = charger_breef()

    # ── Lancement du podcast ───────────────────────────────────────────────────
    try:
        historique = boucle_podcast(
            args.sujet, args.duree, args.voix or TTS_VOICE, args.moteur, contexte,
            historique_initial=historique_initial,
            temps_deja_ecoule=temps_deja_ecoule,
        )
    except KeyboardInterrupt:
        print("\n\n[Enregistrement interrompu - session sauvegardee]")
        print(f"Relancez le programme pour reprendre.")
        sys.exit(0)

    # ── Sauvegarde de la transcription ────────────────────────────────────────
    if not args.no_save:
        sauvegarder_transcription(historique, args.sujet, args.duree)

    print("\nEnregistrement termine. Merci !")


if __name__ == "__main__":
    main()
