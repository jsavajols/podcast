"""
Moteurs TTS — module partagé pour lecteur.py et podcast.py.

Fournit un dispatch unifié vers :
  edge        Microsoft Edge TTS (gratuit, défaut)
  openai      OpenAI gpt-4o-mini-tts
  google      Google Cloud TTS (voix Journey/Chirp HD)
"""

import base64
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import pygame

import tts as _edge  # initialise pygame, fournit le moteur Edge

from config import (
    TTS_VOICE,
    OPENAI_API_KEY, OPENAI_TTS_VOICE,
    GOOGLE_TTS_API_KEY, GOOGLE_TTS_VOICE, GOOGLE_TTS_QUOTA_MAX,
)

# ── Voix actives (modifiables par les programmes appelants) ───────────────────
VOIX_EDGE = TTS_VOICE
VOIX_OPENAI = OPENAI_TTS_VOICE
VOIX_GOOGLE = GOOGLE_TTS_VOICE

# ── Voix OpenAI disponibles ───────────────────────────────────────────────────
VOIX_OPENAI_LISTE = [
    ("nova",    "Female", "Chaleureuse, naturelle — recommandée pour le français"),
    ("shimmer", "Female", "Douce, posée"),
    ("coral",   "Female", "Énergique, claire"),
    ("alloy",   "Female", "Neutre, professionnelle"),
    ("sage",    "Female", "Sobre, analytique"),
    ("ash",     "Male",   "Chaleureux, détendu"),
    ("onyx",    "Male",   "Grave, percutant"),
    ("echo",    "Male",   "Dynamique"),
    ("fable",   "Male",   "Expressif, narratif"),
]


# ── Lecture audio ─────────────────────────────────────────────────────────────

def _jouer_mp3(chemin: str) -> None:
    """Joue un fichier MP3 via pygame (déjà initialisé par tts)."""
    try:
        pygame.mixer.music.load(chemin)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            pygame.time.wait(50)
    finally:
        pygame.mixer.music.unload()
        os.unlink(chemin)


# ── Moteurs ───────────────────────────────────────────────────────────────────

def _parler_openai(texte: str, instructions: str) -> None:
    from openai import OpenAI
    if not OPENAI_API_KEY:
        sys.exit("OPENAI_API_KEY manquante dans .env (distincte de OPENROUTER_API_KEY).")
    client = OpenAI(api_key=OPENAI_API_KEY)
    response = client.audio.speech.create(
        model="gpt-4o-mini-tts",
        voice=VOIX_OPENAI,
        input=texte,
        instructions=instructions,
    )
    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as f:
        f.write(response.content)
        chemin = f.name
    _jouer_mp3(chemin)



# ── Quota Google TTS ──────────────────────────────────────────────────────────

_QUOTA_FICHIER = Path(__file__).parent / ".tts_quota_google.json"


def _lire_quota() -> dict:
    """Charge le compteur mensuel depuis le fichier JSON, réinitialise si nouveau mois."""
    mois_actuel = datetime.now().strftime("%Y-%m")
    if _QUOTA_FICHIER.exists():
        try:
            data = json.loads(_QUOTA_FICHIER.read_text(encoding="utf-8"))
            if data.get("mois") == mois_actuel:
                return data
        except (json.JSONDecodeError, KeyError):
            pass
    # Nouveau mois ou fichier corrompu : on repart à zéro
    return {"mois": mois_actuel, "caracteres": 0}


def _sauvegarder_quota(data: dict) -> None:
    _QUOTA_FICHIER.write_text(json.dumps(data), encoding="utf-8")


def _verifier_et_incrementer_quota(nb_chars: int) -> None:
    """
    Vérifie que l'ajout de nb_chars ne dépasse pas la limite mensuelle.
    Met à jour le compteur si la limite est respectée.
    Lève une RuntimeError si le quota est dépassé.
    """
    if GOOGLE_TTS_QUOTA_MAX <= 0:
        return  # limite désactivée
    data = _lire_quota()
    total_apres = data["caracteres"] + nb_chars
    if total_apres > GOOGLE_TTS_QUOTA_MAX:
        restant = max(0, GOOGLE_TTS_QUOTA_MAX - data["caracteres"])
        raise RuntimeError(
            f"Quota Google TTS dépassé : {data['caracteres']:,} / {GOOGLE_TTS_QUOTA_MAX:,} caractères utilisés ce mois-ci. "
            f"Il reste {restant:,} caractères disponibles (texte demandé : {nb_chars:,} caractères)."
        )
    data["caracteres"] = total_apres
    _sauvegarder_quota(data)


def afficher_quota_google() -> None:
    """Affiche la consommation Google TTS du mois en cours."""
    data = _lire_quota()
    utilises = data["caracteres"]
    if GOOGLE_TTS_QUOTA_MAX > 0:
        pct = utilises / GOOGLE_TTS_QUOTA_MAX * 100
        print(f"  Google TTS — {data['mois']} : {utilises:,} / {GOOGLE_TTS_QUOTA_MAX:,} caractères ({pct:.1f}%)")
    else:
        print(f"  Google TTS — {data['mois']} : {utilises:,} caractères (limite désactivée)")


def _parler_google(texte: str) -> None:
    import requests
    if not GOOGLE_TTS_API_KEY:
        sys.exit("GOOGLE_TTS_API_KEY manquante dans .env.")
    _verifier_et_incrementer_quota(len(texte))
    url = f"https://texttospeech.googleapis.com/v1/text:synthesize?key={GOOGLE_TTS_API_KEY}"
    payload = {
        "input": {"text": texte},
        "voice": {"languageCode": "fr-FR", "name": VOIX_GOOGLE},
        "audioConfig": {"audioEncoding": "MP3", "speakingRate": 0.95, "pitch": 0.0},
    }
    r = requests.post(url, json=payload, timeout=30)
    r.raise_for_status()
    audio_bytes = base64.b64decode(r.json()["audioContent"])
    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as f:
        f.write(audio_bytes)
        chemin = f.name
    _jouer_mp3(chemin)


def parler(texte: str, moteur: str, instructions: str = "") -> None:
    """
    Synthétise et joue le texte via le moteur choisi.

    Args:
        texte: Le texte à prononcer
        moteur: "edge" | "openai" | "google"
        instructions: Style vocal pour OpenAI (ignoré par les autres moteurs)
    """
    if moteur == "openai":
        _parler_openai(texte, instructions)
    elif moteur == "google":
        _parler_google(texte)
    else:
        _edge.VOIX_ACTIVE = VOIX_EDGE
        _edge.parler(texte)


# ── Liste des voix ────────────────────────────────────────────────────────────

def _lister_voix_google() -> list[dict]:
    import requests
    url = f"https://texttospeech.googleapis.com/v1/voices?languageCode=fr-FR&key={GOOGLE_TTS_API_KEY}"
    r = requests.get(url, timeout=15)
    r.raise_for_status()
    return sorted(r.json().get("voices", []), key=lambda v: v["name"])


def lister_voix_francaises() -> list[dict]:
    """Voix Edge TTS françaises (pour compatibilité avec podcast.py)."""
    return _edge.lister_voix_francaises()


def lister_voix(moteur: str) -> None:
    """Affiche les voix disponibles pour le moteur donné."""
    if moteur == "google":
        if not GOOGLE_TTS_API_KEY:
            sys.exit("GOOGLE_TTS_API_KEY manquante dans .env.")
        print("\nVoix françaises disponibles (Google Cloud TTS) :\n")
        print(f"  {'Nom':<35} {'Genre':<12} Type")
        print(f"  {'─' * 60}")
        for v in _lister_voix_google():
            nom = v["name"]
            type_voix = next((t for t in ("Journey", "Neural2", "Wavenet", "Studio") if t in nom), "Standard")
            actif = " ◀" if nom == VOIX_GOOGLE else ""
            print(f"  {nom:<35} {v['ssmlGender']:<12} {type_voix}{actif}")
        print("\nUtilisation : --voix fr-FR-Journey-F  ou  GOOGLE_TTS_VOICE=... dans .env")

    elif moteur == "openai":
        print("\nVoix disponibles pour OpenAI gpt-4o-mini-tts :\n")
        print(f"  {'#':<4} {'Nom':<12} {'Genre':<10} Description")
        print(f"  {'─' * 55}")
        for i, (nom, genre, desc) in enumerate(VOIX_OPENAI_LISTE, 1):
            actif = " ◀" if nom == VOIX_OPENAI else ""
            print(f"  {i:<4} {nom:<12} {genre:<10} {desc}{actif}")
        print("\nUtilisation : --voix nova  ou  OPENAI_TTS_VOICE=nova dans .env")

    else:  # edge
        print("\nVoix françaises disponibles (Microsoft Edge TTS) :\n")
        for v in _edge.lister_voix_francaises():
            actif = " ◀" if v["ShortName"] == VOIX_EDGE else ""
            print(f"  {v['ShortName']:<38} {v['Gender']:<10} ({v['Locale']}){actif}")
        print("\nUtilisation : --voix fr-FR-DeniseNeural  ou  TTS_VOICE=... dans .env")


# ── Test interactif des voix ──────────────────────────────────────────────────

def tester_voix_interactif(moteur: str, phrase_test: str) -> None:
    """
    Mode interactif : écoute les voix une par une, 's' pour sauvegarder dans .env.

    Args:
        moteur: Le moteur TTS à tester
        phrase_test: La phrase jouée pour chaque voix
    """
    global VOIX_EDGE, VOIX_OPENAI, VOIX_GOOGLE

    def boucle(voix_list: list, afficher: callable, jouer: callable, cle_env: str) -> None:
        """Boucle de test commune à tous les moteurs."""
        print(f"\nPhrase de test : « {phrase_test} »")
        print("Entrez un numéro pour écouter, 's' pour sauvegarder, 'q' pour quitter.\n")
        voix_choisie = None
        while True:
            try:
                entree = input("Numéro (ou q/s) : ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print(); return
            if entree == "q":
                return
            if entree == "s":
                if not voix_choisie:
                    print("  Aucune voix sélectionnée."); continue
                sauvegarder_env(cle_env, voix_choisie); return
            if not entree.isdigit() or not (1 <= int(entree) <= len(voix_list)):
                print(f"  Numéro entre 1 et {len(voix_list)}."); continue
            voix_choisie = afficher(int(entree) - 1)
            jouer(voix_choisie)
            print(f"  (tapez 's' pour enregistrer)")

    if moteur == "google":
        if not GOOGLE_TTS_API_KEY:
            sys.exit("GOOGLE_TTS_API_KEY manquante dans .env.")
        print("\nChargement des voix Google Cloud TTS...")
        voix_list = _lister_voix_google()
        print(f"\n  {'#':<4} {'Nom':<35} {'Genre':<12} Type")
        print(f"  {'─' * 60}")
        for i, v in enumerate(voix_list, 1):
            nom = v["name"]
            type_voix = next((t for t in ("Journey", "Neural2", "Wavenet", "Studio") if t in nom), "Standard")
            print(f"  {i:<4} {nom:<35} {v['ssmlGender']:<12} {type_voix}")

        def afficher(idx):
            v = voix_list[idx]["name"]
            print(f"  Lecture de {v}...")
            return v

        def jouer(nom):
            global VOIX_GOOGLE
            VOIX_GOOGLE = nom
            _parler_google(phrase_test)

        boucle(voix_list, afficher, jouer, "GOOGLE_TTS_VOICE")

    elif moteur == "openai":
        print(f"\nTest des voix OpenAI gpt-4o-mini-tts")
        print(f"\n  {'#':<4} {'Nom':<12} {'Genre':<10} Description")
        print(f"  {'─' * 55}")
        for i, (nom, genre, desc) in enumerate(VOIX_OPENAI_LISTE, 1):
            print(f"  {i:<4} {nom:<12} {genre:<10} {desc}")

        def afficher(idx):
            nom = VOIX_OPENAI_LISTE[idx][0]
            print(f"  Lecture de {nom}...")
            return nom

        def jouer(nom):
            global VOIX_OPENAI
            VOIX_OPENAI = nom
            _parler_openai(phrase_test, instructions="Parle naturellement en français.")

        boucle(VOIX_OPENAI_LISTE, afficher, jouer, "OPENAI_TTS_VOICE")

    else:  # edge
        print("\nChargement des voix Edge TTS...")
        voix_list = _edge.lister_voix_francaises()
        print(f"\n  {'#':<4} {'Nom':<38} {'Genre':<10} Locale")
        print(f"  {'─' * 60}")
        for i, v in enumerate(voix_list, 1):
            print(f"  {i:<4} {v['ShortName']:<38} {v['Gender']:<10} {v['Locale']}")

        def afficher(idx):
            nom = voix_list[idx]["ShortName"]
            print(f"  Lecture de {nom}...")
            return nom

        def jouer(nom):
            global VOIX_EDGE
            VOIX_EDGE = nom
            _edge.VOIX_ACTIVE = nom
            _edge.parler(phrase_test)

        boucle(voix_list, afficher, jouer, "TTS_VOICE")


# ── Sauvegarde dans .env ──────────────────────────────────────────────────────

def sauvegarder_env(cle: str, valeur: str) -> None:
    """Met à jour ou crée une variable dans .env."""
    chemin_env = Path(".env")
    nouvelle_ligne = f"{cle}={valeur}"
    if chemin_env.exists():
        lignes = chemin_env.read_text(encoding="utf-8").splitlines()
        for i, ligne in enumerate(lignes):
            if ligne.startswith(f"{cle}="):
                lignes[i] = nouvelle_ligne
                chemin_env.write_text("\n".join(lignes) + "\n", encoding="utf-8")
                print(f"  Sauvegardé dans .env : {nouvelle_ligne}")
                return
        lignes.append(nouvelle_ligne)
        chemin_env.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    else:
        chemin_env.write_text(f"{nouvelle_ligne}\n", encoding="utf-8")
    print(f"  Sauvegardé dans .env : {nouvelle_ligne}")
