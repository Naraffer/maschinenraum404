import os
import json
import re
import time
import subprocess
from datetime import datetime
import anthropic
import requests

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
ELEVENLABS_API_KEY = os.environ.get("ELEVENLABS_API_KEY")

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

ARTICLES_DIR = "src/content/articles"
AUDIO_DIR = "public/audio"
os.makedirs(ARTICLES_DIR, exist_ok=True)
os.makedirs(AUDIO_DIR, exist_ok=True)

existing_files = [f for f in os.listdir(ARTICLES_DIR) if f.endswith(".md")]
existing_titles = ", ".join(existing_files) if existing_files else "Keine bisherigen Artikel"

prompt = f"""Du bist die Redaktion von 'Maschinenraum 4.04' – einem scharfzüngigen, pragmatischen, zynisch-nüchternen Tech- & Organisations-Blog aus der Schweiz für den gesamten DACH-Raum (Schweiz, Deutschland, Österreich), Zielgruppe Generation X (45–60 Jahre).
Schreibe einen neuen, tiefgründigen Essay über digitale Transformation, Systemtheorie (Luhmann/Baecker), KI-Hype in KMU und Konzernen oder organisatorische Selbsttäuschung.
Vermeide zwingend diese bereits behandelten Slugs: {existing_titles}.
Kein 'Digital Native'-Bullshit, keine LinkedIn-Phrasen, keine 'In einer Welt, in der...'-Einleitungen.

SPRACHE, RECHTSCHREIBUNG & DACH-PERSPEKTIVE:
- Schreibe konsequent in Schweizer Rechtschreibung mit 'ss' statt 'ß' (verwende niemals das Zeichen 'ß').
- Schreibe für den gesamten DACH-Raum, nicht aus rein deutscher Perspektive: Vermeide spezifisch bundesdeutsche Institutionen, Rechtsformen oder Gremienbegriffe als alleinigen Standard (schreibe z. B. statt nur 'Aufsichtsrat' oder 'Betriebsrat' eher 'Verwaltungs- oder Aufsichtsrat', 'Leitungsgremium', 'Geschäftsleitung', 'KMU' oder 'Unternehmen im DACH-Raum').
- Keine aufgesetzten Helvetismen oder Dialektwörter – der Ton bleibt hochdeutsch, trocken, präzise und im gesamten DACH-Raum sofort anschlussfähig.

Nutze zwingend das Tool 'publish_editorial_package', um den fertigen Artikel und das Podcast-Skript zu übergeben."""

EDITORIAL_TOOL = {
    "name": "publish_editorial_package",
    "description": "Speichert den generierten Essay samt Metadaten und Podcast-Streitgespräch.",
    "input_schema": {
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "Prägnanter, leicht sarkastischer Titel."
            },
            "slug": {
                "type": "string",
                "description": "URL-freundlicher Slug in Kleinbuchstaben mit Bindestrichen, ohne Umlaute."
            },
            "summary": {
                "type": "string",
                "description": "Zwei trockene, treffende Sätze als Teaser."
            },
            "tags": {
                "type": "array",
                "items": {"type": "string"},
                "description": "2 bis 3 passende Themen-Tags, z. B. Systemtheorie, KI-Realität."
            },
            "article_markdown": {
                "type": "string",
                "description": "Der vollständige Artikel in Markdown (ca. 700-900 Wörter, klar gegliedert mit ## Zwischenüberschriften)."
            },
            "podcast_script": {
                "type": "array",
                "description": "Ein pointiertes 2-3-minütiges Streitgespräch (ca. 10-12 kurze Wechsel) zwischen Frank und Elena zum Artikel.",
                "items": {
                    "type": "object",
                    "properties": {
                        "speaker": {
                            "type": "string",
                            "enum": ["Frank", "Elena"],
                            "description": "Frank (skeptischer Senior-Architekt) oder Elena (pragmatische Organisationsentwicklerin)."
                        },
                        "text": {
                            "type": "string",
                            "description": "Gesprochener Redebeitrag ohne Regieanweisungen."
                        }
                    },
                    "required": ["speaker", "text"]
                }
            }
        },
        "required": ["title", "slug", "summary", "tags", "article_markdown", "podcast_script"]
    }
}


def enforce_swiss_ss(obj):
    if isinstance(obj, str):
        return obj.replace("ß", "ss").replace("ẞ", "SS")
    if isinstance(obj, list):
        return [enforce_swiss_ss(item) for item in obj]
    if isinstance(obj, dict):
        return {k: enforce_swiss_ss(v) for k, v in obj.items()}
    return obj


def generate_valid_article(max_retries: int = 3) -> dict:
    last_error = None
    for attempt in range(1, max_retries + 1):
        print(f"Generiere Artikel und Podcast-Skript über Claude Tool-Use (Versuch {attempt}/{max_retries})...")
        try:
            response = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=4096,
                tools=[EDITORIAL_TOOL],
                tool_choice={"type": "tool", "name": "publish_editorial_package"},
                messages=[{"role": "user", "content": prompt}]
            )

            for block in response.content:
                if block.type == "tool_use" and block.name == "publish_editorial_package":
                    if isinstance(block.input, dict) and "article_markdown" in block.input:
                        return enforce_swiss_ss(block.input)

            last_error = RuntimeError("Kein vollständiger Tool-Use-Block in der Claude-Antwort gefunden.")
        except Exception as e:
            last_error = e
            print(f"Warnung in Versuch {attempt}: {e}. Wiederhole...")
            time.sleep(2)

    raise RuntimeError(f"Konnte nach {max_retries} Versuchen keinen Artikel von Claude erzeugen: {last_error}")


data = generate_valid_article()

slug = re.sub(r"[^a-z0-9-]", "", data["slug"].lower())
today = datetime.utcnow().strftime("%Y-%m-%d")

VOICE_FRANK = "pNInz6obpgDQGcFmaJgB"
VOICE_ELENA = "21m00Tcm4TlvDq8ikWAM"

audio_segments = []
print("Synthetisiere Audio-Spuren über ElevenLabs...")
for turn in data.get("podcast_script", []):
    voice_id = VOICE_FRANK if turn["speaker"].lower() == "frank" else VOICE_ELENA
    tts_url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": ELEVENLABS_API_KEY,
        "Content-Type": "application/json"
    }
    payload = {
        "text": turn["text"],
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {"stability": 0.55, "similarity_boost": 0.75}
    }
    r = requests.post(tts_url, headers=headers, json=payload, timeout=60)
    if r.status_code == 200:
        audio_segments.append(r.content)
    else:
        print(f"Warnung ElevenLabs Status {r.status_code}: {r.text}")

audio_filename = f"{slug}.mp3"
audio_path = os.path.join(AUDIO_DIR, audio_filename)
has_audio = False
if audio_segments:
    with open(audio_path, "wb") as f:
        for seg in audio_segments:
            f.write(seg)
    has_audio = True

md_path = os.path.join(ARTICLES_DIR, f"{slug}.md")
tags_yaml = json.dumps(data.get("tags", ["Maschinenraum"]), ensure_ascii=False)
audio_field = f"/audio/{audio_filename}" if has_audio else ""
safe_title = data["title"].replace('"', '\\"')
safe_summary = data["summary"].replace('"', '\\"')

md_content = f"""---
title: "{safe_title}"
date: "{today}"
summary: "{safe_summary}"
tags: {tags_yaml}
audio: "{audio_field}"
---

{data['article_markdown']}
"""

with open(md_path, "w", encoding="utf-8") as f:
    f.write(md_content)

print(f"Artikel gespeichert: {md_path}")

subprocess.run(["git", "add", ARTICLES_DIR, AUDIO_DIR], check=True)
subprocess.run(["git", "commit", "-m", f"Auto-Publish: {slug}"], check=True)
subprocess.run(["git", "push"], check=True)
print("Erfolgreich gepusht!")
