import os
import json
import re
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

prompt = f"""Du bist die Redaktion von 'Maschinenraum 4.04' – einem scharfzüngigen, pragmatischen, zynisch-nüchternen Tech- & Organisations-Blog für die Generation X (45–60 Jahre).
Schreibe einen neuen, tiefgründigen Essay über digitale Transformation, Systemtheorie (Luhmann/Baecker), KI-Hype im Mittelstand oder organisatorische Selbsttäuschung.
Vermeide zwingend diese bereits behandelten Slugs: {existing_titles}.
Kein 'Digital Native'-Bullshit, keine LinkedIn-Phrasen, keine 'In einer Welt, in der...'-Einleitungen.

Antworte AUSSCHLIESSLICH mit einem validen JSON-Objekt (ohne Markdown-Codeblock drumherum) mit genau diesen Feldern:
{{
  "title": "Prägnanter, leicht sarkastischer Titel",
  "slug": "url-freundlicher-slug-ohne-umlaute",
  "summary": "Zwei trockene, treffende Sätze als Teaser.",
  "tags": ["Systemtheorie", "KI-Realität"],
  "article_markdown": "Der vollständige Artikel in Markdown (ca. 700-900 Wörter, klar gegliedert mit ## Zwischenüberschriften).",
  "podcast_script": [
    {{"speaker": "Frank", "text": "Skeptischer Senior-Architekt, trocken, direkt."}},
    {{"speaker": "Elena", "text": "Pragmatische Organisationsentwicklerin, analytisch, kontert scharf."}}
  ]
}}
Das podcast_script soll ein pointiertes 2-3-minütiges Streitgespräch (ca. 10-12 kurze Wechsel) zwischen Frank und Elena zum Artikel sein."""

print("Generiere Artikel und Podcast-Skript über Claude...")
response = client.messages.create(
    model="claude-3-7-sonnet-latest",
    max_tokens=4000,
    messages=[{"role": "user", "content": prompt}]
)

raw_text = response.content[0].text.strip()
raw_text = re.sub(r"^```json\s*|\s*```$", "", raw_text)
data = json.loads(raw_text)

slug = re.sub(r"[^a-z0-9-]", "", data["slug"].lower())
today = datetime.utcnow().strftime("%Y-%m-%d")

# Audio über ElevenLabs synthetisieren
VOICE_FRANK = "pNInz6obpgDQGcFmaJgB"  # Adam (tief, ruhig)
VOICE_ELENA = "21m00Tcm4TlvDq8ikWAM"  # Rachel (klar, sachlich)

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

# Markdown-Datei mit Frontmatter speichern
md_path = os.path.join(ARTICLES_DIR, f"{slug}.md")
tags_yaml = json.dumps(data.get("tags", ["Maschinenraum"]), ensure_ascii=False)
audio_field = f'/audio/{audio_filename}' if has_audio else ''

md_content = f"""---
title: "{data['title'].replace('"', '\\"')}"
date: "{today}"
summary: "{data['summary'].replace('"', '\\"')}"
tags: {tags_yaml}
audio: "{audio_field}"
---

{data['article_markdown']}
"""

with open(md_path, "w", encoding="utf-8") as f:
    f.write(md_content)

print(f"Artikel gespeichert: {md_path}")

# Änderungen zurück ins Repository committen
subprocess.run(["git", "add", ARTICLES_DIR, AUDIO_DIR], check=True)
subprocess.run(["git", "commit", "-m", f"Auto-Publish: {slug}"], check=True)
subprocess.run(["git", "push"], check=True)
print("Erfolgreich gepusht!")
