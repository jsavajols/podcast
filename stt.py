"""
Reconnaissance vocale (parole vers texte).

Utilise la bibliothèque SpeechRecognition avec le service Google Speech Recognition,
qui offre une bonne qualité de transcription en français sans configuration supplémentaire.
"""
import os
import ctypes

# Supprime les messages d'erreur ALSA/JACK parasites (périphériques absents, serveur JACK
# non démarré…). Ces avertissements sont inoffensifs mais polluent la console.
os.environ.setdefault("JACK_NO_START_SERVER", "1")  # évite les tentatives de connexion JACK
try:
    _ERROR_HANDLER = ctypes.CFUNCTYPE(
        None, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p
    )(lambda *_: None)
    ctypes.cdll.LoadLibrary("libasound.so.2").snd_lib_error_set_handler(_ERROR_HANDLER)
except Exception:
    pass  # Silencieux si libasound n'est pas disponible

import speech_recognition as sr

# Instance globale réutilisée entre les appels (évite de recréer l'objet à chaque fois)
_recognizer = sr.Recognizer()

# Pause_threshold : durée de silence (en secondes) pour considérer qu'une phrase est terminée
# 2.0s = permet des pauses naturelles dans la parole sans couper prématurément
_recognizer.pause_threshold = 2.0

# energy_threshold : niveau sonore minimum pour détecter la parole
# 300 = valeur de départ, ajustée automatiquement par adjust_for_ambient_noise()
_recognizer.energy_threshold = 300

# dynamic_energy_threshold : ajustement automatique du seuil selon le bruit ambiant
_recognizer.dynamic_energy_threshold = True


def ecouter(timeout_silence: int = 15, duree_max_phrase: int = 120) -> str | None:
    """
    Écoute le microphone et transcrit la parole en français.

    Le microphone est ouvert jusqu'à ce que l'utilisateur parle ou que
    le timeout soit atteint.

    Args:
        timeout_silence: Secondes d'attente maximale avant qu'une parole commence.
                         Si l'utilisateur ne parle pas dans ce délai, retourne None.
        duree_max_phrase: Durée maximale d'une intervention en secondes.
                          Utile pour éviter un enregistrement infini.

    Returns:
        Le texte transcrit en français, ou None si rien n'a été capturé.
    """
    with sr.Microphone() as source:
        # Calibration au bruit ambiant : ajuste energy_threshold selon l'environnement
        # 0.5 secondes suffisent pour une pièce calme
        _recognizer.adjust_for_ambient_noise(source, duration=0.5)

        try:
            audio = _recognizer.listen(
                source,
                timeout=timeout_silence,
                phrase_time_limit=duree_max_phrase,
            )
        except sr.WaitTimeoutError:
            return None

    # Transcription via Google Web Speech API (gratuit, requiert internet)
    # language="fr-FR" pour le français de France
    try:
        texte = _recognizer.recognize_google(audio, language="fr-FR")
        print(f"  >> Vous : {texte}")
        return texte

    except sr.UnknownValueError:
        return None

    except sr.RequestError:
        return None
