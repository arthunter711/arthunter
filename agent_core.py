import os
import re
import json
import asyncio
import argparse
import requests
import edge_tts

DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK")
GEMINI_KEY = os.getenv("GEMINI_KEY")

# Ultra-realistic neural voice (Deep, engaging story-teller voice)
VOICE = "en-US-ChristopherNeural"

def generate_viral_content(custom_topic=None):
    if custom_topic and custom_topic.strip():
        user_prompt = f'The user specifically requested a video on this topic: "{custom_topic}".'
    else:
        user_prompt = 'Pick a highly viral, mind-blowing trending topic in Tech, AI, Money, Psychology, or Future Science that gets millions of views on TikTok/Shorts.'

    prompt = f"""
    You are an elite viral content director and scriptwriter for YouTube Shorts, Instagram Reels, and TikTok.
    {user_prompt}

    Create an ultra-high retention 30-45 second video blueprint.
    Rules:
    - First 3 seconds MUST have a shocking curiosity hook (stop the scroll).
    - Fast-paced, punchy sentences (maximum 8-12 words per sentence for high retention).
    - Provide exact visual B-Roll search keywords for the video editor.

    Respond STRICTLY in JSON format (no markdown, no backticks):
    {{
        "title": "Viral Catchy Video Title (Under 60 chars)",
        "hook": "Shocking 3-second opening hook",
        "story": "The core fascinating story or breakdown",
        "cta": "Engaging call to action (e.g. Subscribe for more, Comment your thoughts)",
        "full_spoken_script": "The exact full text that will be spoken word-for-word by the voiceover. No brackets, no stage directions.",
        "b_roll_keywords": ["keyword1", "keyword2", "keyword3", "keyword4"],
        "hashtags": ["#shorts", "#viral", "#tech", "#mindblown"]
    }}
    """

    if not GEMINI_KEY:
        print("[!] No GEMINI_KEY found.")
        return None

    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_KEY}"
        resp = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=15)
        if resp.status_code == 200:
            raw = resp.json()['candidates'][0]['content']['parts'][0]['text']
            clean = re.sub(r'```json\s*|\s*```', '', raw).strip()
            return json.loads(clean)
    except Exception as e:
        print(f"[!] Gemini generation error: {e}")
    return None

async def create_voiceover(text, output_file="voiceover.mp3"):
    communicate = edge_tts.Communicate(text, VOICE, rate="+6%", pitch="+0Hz")
    await communicate.save(output_file)
    print(f"[+] Neural voiceover generated: {output_file}")

def send_to_discord_creator(data, audio_path="voiceover.mp3"):
    if not DISCORD_WEBHOOK:
        return

    tags_formatted = " ".join(data.get('hashtags', []))
    keywords_formatted = ", ".join(data.get('b_roll_keywords', []))

    payload = {
        "embeds": [{
            "title": f"🎬 {data['title']}",
            "description": f"**🔥 Hook (0-3s):**\n> {data['hook']}\n\n"
                           f"**📖 Core Storyline:**\n{data['story']}\n\n"
                           f"**🎯 Call to Action:**\n*{data['cta']}*\n\n"
                           f"**🏷️ Suggested Tags:** `{tags_formatted}`\n"
                           f"**🎥 Visual B-Roll Tags:** `{keywords_formatted}`",
            "color": 0xFF0055, # TikTok/Reels vibrant color
            "fields": [
                {"name": "🎙️ Spoken Voiceover Script", "value": f"```{data['full_spoken_script']}```", "inline": False},
                {"name": "⚡ Pipeline Status", "value": "✅ Voiceover Generated! Listen to the attached audio below.", "inline": False}
            ],
            "footer": {"text": "Autonomous Content OS • Creator Engine v2.0"}
        }]
    }

    try:
        with open(audio_path, "rb") as f:
            files = {
                "payload_json": (None, json.dumps(payload), "application/json"),
                "file": (audio_path, f, "audio/mpeg")
            }
            resp = requests.post(DISCORD_WEBHOOK, files=files, timeout=30)
            if resp.status_code in [200, 204]:
                print("[+] Creator package sent to Discord!")
            else:
                print(f"[!] Discord error: {resp.status_code}")
    except Exception as e:
        print(f"[!] Discord upload failed: {e}")

async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--topic", type=str, default="", help="Custom user topic for video")
    args = parser.parse_args()

    topic = args.topic if args.topic.strip() else None
    print(f"🚀 Content OS Active! Mode: {'Director (Custom Topic)' if topic else 'Auto-Pilot (Viral Hunter)'}")

    data = generate_viral_content(topic)
    if not data:
        print("[!] Script creation failed.")
        return

    print(f"[+] Selected Title: {data['title']}")
    await create_voiceover(data['full_spoken_script'], "voiceover.mp3")
    send_to_discord_creator(data, "voiceover.mp3")

if __name__ == "__main__":
    asyncio.run(main())
