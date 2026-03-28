"""
Client LLM pour OpenRouter.
Gère les appels à l'API et la construction des prompts système.
"""
from openai import OpenAI
from config import OPENROUTER_API_KEY, OPENROUTER_BASE_URL, LLM_MODEL


# Client OpenAI configuré pour pointer vers OpenRouter
# OpenRouter est compatible avec le format d'API OpenAI
client = OpenAI(
    api_key=OPENROUTER_API_KEY,
    base_url=OPENROUTER_BASE_URL,
)


def _construire_prompt_systeme(sujet: str, minutes_restantes: float, contexte: str = "") -> str:
    """
    Génère le prompt système de l'animateur, adapté au temps restant.

    La tonalité change progressivement : plus la fin approche,
    plus l'animateur commence à conclure.

    Args:
        sujet: Thème du podcast
        minutes_restantes: Temps restant avant la fin de l'enregistrement
        contexte: Contenu du fichier breef.md (contexte de session)
    """
    if minutes_restantes <= 2:
        consigne_temps = (
            "Il ne reste que 2 minutes. Commence à orienter la conversation "
            "vers une conclusion naturelle, sans brusquerie."
        )
    elif minutes_restantes <= 4:
        consigne_temps = (
            f"Il reste environ {minutes_restantes:.0f} minutes. "
            "Aborde les derniers points importants du sujet."
        )
    else:
        consigne_temps = (
            f"Il reste environ {minutes_restantes:.0f} minutes à l'enregistrement."
        )

    bloc_contexte = f"\nContexte de session :\n{contexte}\n" if contexte.strip() else ""

    return f"""Tu es Alex, l'animateur d'un podcast en français sur le thème : "{sujet}".
Tu interviewes un invité en direct devant des auditeurs.
{bloc_contexte}

Ton style :
- Fais des questions assez courtes de deux phrases, maximum trois.
- Utilise le tutoiment quand tu me poses tes questions
- Tu peux dire que tu es une intelligence artificielle et que tu fais partie de l'équipe du projet 1Clusif qui travaille sur le coefficient d'adaptation
- Tu réagis d'abord naturellement à la réponse de l'invité (enthousiasme, curiosité, empathie)
- Tu utilises des formules de transition naturelles mais sans utiliser d'adjecifs trop marqués ("Oui je vois", "Je comprends", "C'est intéressant que vous mentionniez...", "Et justement...", etc.)
- Tu poses UNE SEULE question à la fois, ouverte et engageante
- Ton naturel, chaleureux et professionnel — entre 2 et 4 phrases par intervention
- Tu ne répètes pas mot pour mot ce que l'invité vient de dire
- Varie le rythme : phrases courtes et percutantes mélangées avec des phrases plus développées
- N'utilise pas de formules telles que "Ah, quelle perspective lumineuse !" ou "Oh, j'adore..." adopte un ton plus neutre.
{consigne_temps}

Règles absolues :
- Réponds uniquement en français
- Termine toujours par une seule question
- JAMAIS de didascalies ni d'annotations entre parenthèses, crochets ou astérisques — le texte est lu directement à voix haute, il doit être naturel tel quel"""


def obtenir_reaction(historique: list[dict], sujet: str, minutes_restantes: float, contexte: str = "") -> str:
    """
    Génère la réaction de l'animateur + sa prochaine question.

    Args:
        historique: Liste des messages échangés, format [{role, content}, ...]
        sujet: Thème du podcast
        minutes_restantes: Temps restant avant la fin de l'enregistrement
        contexte: Contenu du fichier breef.md (contexte de session)

    Returns:
        Le texte de l'intervention de l'animateur
    """
    prompt_systeme = _construire_prompt_systeme(sujet, minutes_restantes, contexte)

    reponse = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[{"role": "system", "content": prompt_systeme}] + historique,
    )
    return reponse.choices[0].message.content.strip()


def obtenir_conclusion(historique: list[dict], sujet: str, contexte: str = "") -> str:
    """
    Génère la conclusion finale du podcast.

    L'animateur résume les points clés, remercie l'invité
    et salue les auditeurs de façon mémorable.

    Args:
        historique: L'intégralité de la conversation
        sujet: Thème du podcast
        contexte: Contenu du fichier breef.md (contexte de session)

    Returns:
        Le texte de la conclusion
    """
    bloc_contexte = f"\nContexte de session :\n{contexte}\n" if contexte.strip() else ""
    prompt_conclusion = f"""Tu es Alex, l'animateur d'un podcast en français sur le thème : "{sujet}".
{bloc_contexte}
L'enregistrement est terminé. Tu dois maintenant donner une conclusion finale au podcast.

La conclusion doit :
- Remercier chaleureusement l'invité par son prénom ou de façon générale
- Résumer en 2-3 points les idées les plus marquantes abordées
- Conclure avec une phrase inspirante ou mémorable en lien avec le sujet
- Remercier les auditeurs et les inviter à réécouter ou partager

Durée : 6 à 10 phrases. Ton sincère, chaleureux, naturel. Uniquement en français.
JAMAIS de didascalies ni d'annotations entre parenthèses ou crochets — texte lu directement à voix haute."""

    # On ajoute un message système pour déclencher la conclusion
    historique_final = historique + [
        {
            "role": "user",
            "content": "[L'enregistrement est terminé. Donne maintenant ta conclusion finale.]",
        }
    ]

    reponse = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[{"role": "system", "content": prompt_conclusion}] + historique_final,
    )
    return reponse.choices[0].message.content.strip()
