"""
Configuration du Podcast IA.
Les valeurs sont lues depuis le fichier .env (voir .env.example).
"""
import os
from dotenv import load_dotenv

# Chargement des variables d'environnement depuis .env
load_dotenv()

# --- OpenRouter ---
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# Modèle LLM : Claude 3.5 Haiku = rapide, naturel en français, coût faible
LLM_MODEL = os.getenv("LLM_MODEL", "anthropic/claude-3.5-haiku")

# --- Synthèse vocale ---
# Denise Neural = meilleure voix française féminine de Microsoft Edge TTS
TTS_VOICE = os.getenv("TTS_VOICE", "fr-FR-DeniseNeural")

# --- Podcast ---
# Durée par défaut en minutes
DUREE_DEFAUT = int(os.getenv("DUREE_DEFAUT", "10"))

# --- Moteurs TTS supplémentaires (lecteur.py) ---
# Moteur actif : "edge" | "openai" | "elevenlabs"
LECTEUR_MOTEUR = os.getenv("LECTEUR_MOTEUR", "edge")

# OpenAI TTS (clé OpenAI directe, distincte d'OpenRouter)
# Voix disponibles : alloy, ash, coral, echo, fable, nova, onyx, sage, shimmer
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_TTS_VOICE = os.getenv("OPENAI_TTS_VOICE", "nova")

# Google Cloud TTS
# Voix françaises recommandées : fr-FR-Journey-F (féminine), fr-FR-Journey-D (masculine)
# Autres : fr-FR-Neural2-A..E, fr-FR-Wavenet-A..E
# Lister toutes les voix : python lecteur.py --liste-voix --moteur google
GOOGLE_TTS_API_KEY = os.getenv("GOOGLE_TTS_API_KEY", "")
GOOGLE_TTS_VOICE = os.getenv("GOOGLE_TTS_VOICE", "fr-FR-Journey-F")

# Limite mensuelle de caractères Google TTS (900 000 = 90% du quota gratuit de 1 000 000)
# Mettre à 0 pour désactiver la limite.
GOOGLE_TTS_QUOTA_MAX = int(os.getenv("GOOGLE_TTS_QUOTA_MAX", "900000"))
