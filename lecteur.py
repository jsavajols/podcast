"""
Clavisse — journaliste virtuelle.
Lit à voix haute des documents PDF, Markdown ou des pages web.

Moteurs TTS disponibles :
  edge        Microsoft Edge TTS, gratuit (défaut)
  openai      OpenAI gpt-4o-mini-tts, très naturel (clé OPENAI_API_KEY requise)
  google      Google Cloud TTS, voix Journey/Chirp HD (clé GOOGLE_TTS_API_KEY requise)

Usage :
    python lecteur.py article.md
    python lecteur.py rapport.pdf --moteur openai
    python lecteur.py https://example.com/article --moteur google
    python lecteur.py --tester-voix --moteur google
    python lecteur.py --liste-voix --moteur google
"""

import argparse
import os
import re
import sys

from openai import OpenAI

from config import LLM_MODEL, OPENROUTER_API_KEY, OPENROUTER_BASE_URL, LECTEUR_MOTEUR
import tts_moteurs


# Client LLM — OpenRouter (pour la reformulation, pas pour le TTS)
_llm = OpenAI(api_key=OPENROUTER_API_KEY, base_url=OPENROUTER_BASE_URL)

TAILLE_BLOC = 2500

PHRASE_TEST = (
    "Voici ce que j'ai retenu de ce document. "
    "Le coefficient d'adaptation — c'est, eh bien, la capacité à transformer "
    "chaque obstacle en tremplin. Une idée simple... mais profondément exigeante."
)

# Instructions vocales pour OpenAI TTS — style Clavisse
INSTRUCTIONS_CLAVISSE = (
    "Tu es Clavisse, journaliste de radio française. "
    "Voix naturelle, chaleureuse, engagée. Parle comme en direct devant des auditeurs. "
    "Varie le rythme, marque les hésitations et les pauses importantes."
)


# ──────────────────────────────────────────────────────────────────────────────
# Persona Clavisse (reformulation LLM)
# ──────────────────────────────────────────────────────────────────────────────

PROMPT_CLAVISSE = """Tu es Clavisse, journaliste de radio francophone, curieuse et précise.
On te donne un extrait de document. Tu le reformules à voix haute, comme si tu le présentais en direct à tes auditeurs.

Ton style :
- Tu parles naturellement, comme à des amis intelligents — pas comme un manuel
- Tu reformules les phrases écrites longues en phrases courtes et fluides
- Tu ajoutes 2 à 3 hésitations naturelles par extrait : "euh...", "eh bien...", "bon...", "alors...", "voilà..."
  Elles arrivent aux moments de réflexion, jamais au hasard
- Tu varies le rythme : une phrase courte qui frappe, puis une plus développée, puis une courte à nouveau
- Tu utilises les tirets longs — comme ça — pour les apartés, ils créent une pause naturelle
- Tu utilises les points de suspension... pour les effets de suspense ou de réflexion
- Tu transformes les listes à puces en récit fluide
- Tu reformules les chiffres pour l'oral : "trois virgule cinq millions" et non "3,5M"
- Si une idée est abstraite, tu l'ancres avec une image concrète ou une analogie
- Tu ne salues pas, tu ne te présentes pas, tu ne conclus pas — tu lis, c'est tout
- Uniquement en français

Règles absolues :
- JAMAIS de didascalies entre parenthèses, crochets ou astérisques — le texte est lu directement
- Ne commence jamais par "Bonjour", "Bienvenue", "Chers auditeurs" ou toute salutation
- Ne rajoute aucun méta-commentaire sur le document
- Réponds uniquement avec le texte reformulé, rien d'autre"""


# ──────────────────────────────────────────────────────────────────────────────
# Extraction de texte
# ──────────────────────────────────────────────────────────────────────────────

def extraire_depuis_pdf(chemin: str) -> str:
    try:
        import fitz
    except ImportError:
        sys.exit("PyMuPDF manquant. Installe : pip install pymupdf")
    doc = fitz.open(chemin)
    pages = [page.get_text() for page in doc]
    doc.close()
    return "\n\n".join(pages).strip()


def extraire_depuis_markdown(chemin: str) -> str:
    with open(chemin, encoding="utf-8") as f:
        contenu = f.read()
    contenu = re.sub(r"```[\s\S]*?```", "", contenu)
    contenu = re.sub(r"`[^`]+`", "", contenu)
    contenu = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", contenu)
    contenu = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", contenu)
    contenu = re.sub(r"<[^>]+>", "", contenu)
    contenu = re.sub(r"\*{1,2}([^*\n]+)\*{1,2}", r"\1", contenu)
    contenu = re.sub(r"_{1,2}([^_\n]+)_{1,2}", r"\1", contenu)
    contenu = re.sub(r"^#{1,6}\s+", "", contenu, flags=re.MULTILINE)
    contenu = re.sub(r"^[-*_]{3,}$", "", contenu, flags=re.MULTILINE)
    contenu = re.sub(r"^\|.*\|$", "", contenu, flags=re.MULTILINE)
    contenu = re.sub(r"\n{3,}", "\n\n", contenu)
    return contenu.strip()


def extraire_depuis_url(url: str) -> str:
    try:
        import requests
        from bs4 import BeautifulSoup
    except ImportError:
        sys.exit("Dépendances manquantes. Installe : pip install requests beautifulsoup4")
    headers = {"User-Agent": "Mozilla/5.0 (compatible; Clavisse/1.0)"}
    r = requests.get(url, headers=headers, timeout=20)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer",
                     "aside", "form", "button", "noscript", "iframe"]):
        tag.decompose()
    for selector in ["article", "main", "[role='main']", ".article-body",
                     ".post-content", ".entry-content", ".content", "#content", "#main"]:
        contenu = soup.select_one(selector)
        if contenu:
            return contenu.get_text(separator="\n", strip=True)
    body = soup.find("body")
    return body.get_text(separator="\n", strip=True) if body else soup.get_text(separator="\n", strip=True)


def extraire_texte(source: str) -> str:
    if source.startswith("http://") or source.startswith("https://"):
        print("Source : URL")
        return extraire_depuis_url(source)
    if source.lower().endswith(".pdf"):
        print("Source : PDF")
        return extraire_depuis_pdf(source)
    if os.path.exists(source):
        with open(source, "rb") as f:
            if f.read(4) == b"%PDF":
                print("Source : PDF")
                return extraire_depuis_pdf(source)
    print("Source : Markdown / texte")
    return extraire_depuis_markdown(source)


# ──────────────────────────────────────────────────────────────────────────────
# Découpage en blocs
# ──────────────────────────────────────────────────────────────────────────────

def decouper_en_blocs(texte: str, taille_max: int = TAILLE_BLOC) -> list[str]:
    paragraphes = [p.strip() for p in re.split(r"\n{2,}", texte) if p.strip()]
    blocs: list[str] = []
    courant = ""
    for para in paragraphes:
        if len(courant) + len(para) + 2 <= taille_max:
            courant += ("\n\n" if courant else "") + para
        else:
            if courant:
                blocs.append(courant)
            if len(para) > taille_max:
                phrases = re.split(r"(?<=[.!?…])\s+", para)
                courant = ""
                for phrase in phrases:
                    if len(courant) + len(phrase) + 1 <= taille_max:
                        courant += (" " if courant else "") + phrase
                    else:
                        if courant:
                            blocs.append(courant)
                        courant = phrase
            else:
                courant = para
    if courant:
        blocs.append(courant)
    return blocs


# ──────────────────────────────────────────────────────────────────────────────
# Adaptation LLM — Clavisse reformule pour l'oral
# ──────────────────────────────────────────────────────────────────────────────

def reformuler(bloc: str, numero: int, total: int) -> str:
    print(f"  Clavisse prépare {numero}/{total}...", end=" ", flush=True)
    reponse = _llm.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": PROMPT_CLAVISSE},
            {"role": "user", "content": bloc},
        ],
        temperature=0.75,
    )
    print("✓")
    return reponse.choices[0].message.content.strip()


# ──────────────────────────────────────────────────────────────────────────────
# Pipeline principal
# ──────────────────────────────────────────────────────────────────────────────

def lire_document(source: str, moteur: str, sans_adaptation: bool = False) -> None:
    texte_brut = extraire_texte(source)
    if not texte_brut.strip():
        print("Aucun texte trouvé dans la source.")
        return

    nb_mots = len(texte_brut.split())
    print(f"Texte extrait : {nb_mots} mots")

    taille = 600 if sans_adaptation else TAILLE_BLOC
    blocs = decouper_en_blocs(texte_brut, taille_max=taille)
    mode = "lecture directe" if sans_adaptation else "Clavisse prépare la lecture"
    print(f"{mode} — {len(blocs)} bloc(s)\n")

    blocs_prets: list[str] = []
    for i, bloc in enumerate(blocs, start=1):
        blocs_prets.append(bloc if sans_adaptation else reformuler(bloc, i, len(blocs)))

    input("\nAppuie sur Entrée pour démarrer la lecture...")
    print()

    for texte in blocs_prets:
        tts_moteurs.parler(texte, moteur, INSTRUCTIONS_CLAVISSE)

    print("\nLecture terminée.")


# ──────────────────────────────────────────────────────────────────────────────
# Point d'entrée
# ──────────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Clavisse lit un document PDF, Markdown ou une URL à voix haute.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemples :
  python lecteur.py article.md
  python lecteur.py rapport.pdf --moteur openai
  python lecteur.py https://example.com/article --moteur google
  python lecteur.py --tester-voix --moteur google
  python lecteur.py --sans-adaptation notes.md
""",
    )
    parser.add_argument("source", nargs="?", help="Fichier PDF/Markdown ou URL à lire")
    parser.add_argument(
        "--moteur", "-m",
        choices=["edge", "openai", "google"],
        default=LECTEUR_MOTEUR,
        help=f"Moteur TTS (défaut : {LECTEUR_MOTEUR})",
    )
    parser.add_argument(
        "--voix", "-v",
        default=None,
        help="Voix à utiliser (nom Edge, preset OpenAI, nom Google)",
    )
    parser.add_argument(
        "--sans-adaptation",
        action="store_true",
        help="Lit le texte brut sans passer par le LLM",
    )
    parser.add_argument(
        "--liste-voix",
        action="store_true",
        help="Affiche les voix disponibles pour le moteur sélectionné",
    )
    parser.add_argument(
        "--tester-voix",
        action="store_true",
        help="Mode interactif pour écouter et choisir une voix",
    )

    args = parser.parse_args()

    # Appliquer la voix spécifiée en CLI
    if args.voix:
        if args.moteur == "edge":
            tts_moteurs.VOIX_EDGE = args.voix
        elif args.moteur == "openai":
            tts_moteurs.VOIX_OPENAI = args.voix
        elif args.moteur == "google":
            tts_moteurs.VOIX_GOOGLE = args.voix

    if args.liste_voix:
        tts_moteurs.lister_voix(args.moteur)
        return

    if args.tester_voix:
        tts_moteurs.tester_voix_interactif(args.moteur, PHRASE_TEST)
        return

    if not args.source:
        parser.print_help()
        return

    print(f"\n{'=' * 60}")
    print(f"  Clavisse — moteur : {args.moteur.upper()}")
    print(f"{'=' * 60}\n")

    lire_document(args.source, moteur=args.moteur, sans_adaptation=args.sans_adaptation)


if __name__ == "__main__":
    main()
