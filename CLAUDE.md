# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A Python program for recording an AI-hosted podcast in French. The AI asks questions, the user responds by voice, and the AI reacts and asks follow-ups. The conversation runs for a configurable duration (default ~10 minutes), after which the AI delivers a conclusion.

## Key Requirements

- **Language**: French (conversation and UI)
- **Voice I/O**: Speech-to-text for user input, high-quality TTS for AI output (must sound natural, not robotic)
- **LLM Backend**: OpenRouter API (`https://openrouter.ai/`) — use models best suited for natural conversation
- **Duration**: Configurable recording time; AI wraps up with a conclusion when time expires
- **Code style**: Readable and well-commented

## Development Setup (NixOS)

```bash
nix-shell        # installe portaudio/SDL2 et crée le venv automatiquement
python podcast.py   # lancer le podcast
```

Le `shell.nix` gère les dépendances système (portaudio, SDL2) et crée un venv `.venv` avec `pip install -r requirements.txt` au premier lancement.

## Architecture to Implement

The program needs these core components:

1. **Conversation manager** — tracks dialog history, elapsed time, and triggers the conclusion
2. **LLM client** — wraps OpenRouter API calls; selects appropriate model
3. **Speech-to-text** — captures microphone input and transcribes it
4. **Text-to-speech** — converts AI responses to high-quality audio output
5. **Audio pipeline** — coordinates recording, playback, and silence detection

## Configuration

The recording duration and any API keys should be configurable (e.g., via a `.env` file or CLI arguments). Keep `OPENROUTER_API_KEY` out of source code.
