"""
Synthèse vocale avec Microsoft Edge TTS.

Edge TTS utilise les voix neurales de Microsoft, disponibles gratuitement.
Qualité très naturelle, indistinguable d'une voix humaine pour la plupart des usages.
"""
import asyncio
import os
import re
import tempfile

import ctypes

# Supprime les messages d'erreur ALSA/JACK parasites avant l'init pygame/audio
os.environ.setdefault("JACK_NO_START_SERVER", "1")  # évite les tentatives de connexion JACK
try:
    _ERROR_HANDLER = ctypes.CFUNCTYPE(
        None, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p
    )(lambda *_: None)
    ctypes.cdll.LoadLibrary("libasound.so.2").snd_lib_error_set_handler(_ERROR_HANDLER)
except Exception:
    pass

import edge_tts
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import pygame

from config import TTS_VOICE

# Variable module-level modifiable par podcast.py pour changer la voix au démarrage
VOIX_ACTIVE = TTS_VOICE

# Initialisation du lecteur audio pygame (une seule fois au chargement du module)
pygame.mixer.pre_init(frequency=44100, size=-16, channels=2, buffer=2048)
pygame.mixer.init()


def _nettoyer_texte(texte: str) -> str:
    """
    Supprime les annotations d'intonation que le LLM peut glisser dans son texte.

    Exemples filtrés : (rires), [enthousiaste], *souriant*, emojis, etc.
    Ces annotations ne doivent pas être lues à voix haute.
    """
    # Parenthèses et crochets contenant des didascalies (ex: (rires), [pause])
    texte = re.sub(r"\([^)]{1,40}\)", "", texte)
    texte = re.sub(r"\[[^\]]{1,40}\]", "", texte)
    # Astérisques d'action (ex: *souriant*, *enthousiaste*)
    texte = re.sub(r"\*[^*]{1,40}\*", "", texte)
    # Emojis (plage Unicode principale)
    texte = re.sub(r"[\U00010000-\U0010ffff]", "", texte)
    texte = re.sub(r"[\U00002600-\U000027BF]", "", texte)
    # Espaces multiples laissés par les suppressions
    texte = re.sub(r"  +", " ", texte).strip()
    return texte


async def _generer_fichier_audio(texte: str, voix: str) -> str:
    """
    Génère un fichier MP3 temporaire à partir du texte via Edge TTS.

    Args:
        texte: Le texte à synthétiser
        voix: L'identifiant de la voix Edge TTS (ex: fr-FR-DeniseNeural)

    Returns:
        Le chemin du fichier temporaire MP3 créé
    """
    # rate="-10%" : légèrement plus lent pour plus de naturel dans un podcast
    # pitch="+5Hz" : très légère hausse pour une voix plus vive et engagée
    communicate = edge_tts.Communicate(texte, voix, rate="-10%", pitch="+5Hz")
    # Création d'un fichier temporaire (sera supprimé après lecture)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as f:
        chemin_tmp = f.name
    await communicate.save(chemin_tmp)
    return chemin_tmp


def parler(texte: str) -> None:
    """
    Synthétise le texte en parole et le joue en temps réel.

    Bloque jusqu'à la fin de la lecture audio.

    Args:
        texte: Le texte à prononcer (ignoré s'il est vide)
    """
    if not texte or not texte.strip():
        return

    texte = _nettoyer_texte(texte)
    if not texte:
        return

    # Génération asynchrone du fichier audio
    chemin_audio = asyncio.run(_generer_fichier_audio(texte, VOIX_ACTIVE))

    try:
        # Chargement et lecture du fichier MP3
        pygame.mixer.music.load(chemin_audio)
        pygame.mixer.music.play()

        # Attente active jusqu'à la fin de la lecture
        while pygame.mixer.music.get_busy():
            pygame.time.wait(50)

    finally:
        # Libération et suppression du fichier temporaire dans tous les cas
        pygame.mixer.music.unload()
        os.unlink(chemin_audio)


async def _lister_voix_francaises() -> list[dict]:
    """Récupère la liste des voix françaises disponibles."""
    toutes_voix = await edge_tts.list_voices()
    return [v for v in toutes_voix if v["Locale"].startswith("fr-")]


def lister_voix_francaises() -> list[dict]:
    """Retourne la liste des voix françaises Edge TTS disponibles."""
    return asyncio.run(_lister_voix_francaises())
