# -*- coding: utf-8 -*-
import asyncio
import json
import os
import urllib.parse
import requests
from playwright.async_api import async_playwright

DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK")
GEMINI_API_KEY = os.environ.get("GEMINI_KEY")
AUTH_TOKEN = os.environ.get("5bccd130f3249bf4994c8981cf96722d5ad11fcc")

SEARCH_QUERIES = [
    '#有償依頼 (イラスト OR MV OR 立ち絵 OR アイコン) -filter:replies',
    'イラスト依頼 探してます -filter:replies',
    'MVイラスト 募集 -filter:replies',
    '立ち絵 依頼 募集 -filter:replies',
    'looking for vtuber artist commission',
    'looking for mv artist commission'
]

SEEN_FILE = "seen_leads.json"

def load_seen():
    if os.path.exists(SEEN_FILE):
        try:
            with open(SEEN_FILE, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except:
            return set()
    return set()

def save_seen(seen_set):
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(list(seen_set), f)

def evaluate_and_generate_pitch(tweet_text):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_API_KEY}"
    prompt = f"""
    You are an elite art sales AI for:
    - Japanese Brand: 青凪レイ (Aonagi Rei) / @AonagiRei
    - Global Brand: Rei from Studio LumiAtelier / @LumiAtelier_

    Evaluate this tweet:
    "{tweet_text}"

    Criteria:
    1. Is this a REAL paying client looking to hire/commission an artist?
    (Reject artists promoting their work, giveaways, RT bots, and free requests).
    If NO, output strictly: {{"is_client": false}}

    2. If YES, generate:
    - "lead_type": Brief title (e.g. MV Illustration, VTuber Design, Chibi/SD, Character Tachi-e)
    - "outreach_script": EXACTLY 3 to 4 lines maximum polite pitch.
        - Japanese: Professional Studio Keigo, sign off with '青凪レイ (Aonagi Rei)'. Mention fast delivery / high quality.
        - English: Professional studio pitch, sign off with 'Rei / Studio LumiAtelier'.
    - "roman_urdu": 2-line simple Roman Urdu explanation of what the client wants and what our reply says.

    Output STRICTLY JSON:
    {{
        "is_client": true,
        "lead_type": "...",
        "outreach_script": "...",
        "roman_urdu": "..."
    }}
    """
    headers = {"Content-Type": "application/json"}
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=15)
        res_json = response.json()
        raw_text = res_json['candidates'][0]['content']['parts'][0]['text']
        cleaned = raw_text.replace('```json', '').replace('```', '').strip()
        return json.loads(cleaned)
    except:
        return {"is_client": False}

def send_discord_notification(tweet_url, tweet_text, lead_info):
    embed = {
        "title": f"🎯 NEW CLIENT LEAD: {lead_info.get('lead_type', 'Art Request')}",
        "url": tweet_url,
        "color": 3447003,
        "fields": [
            {
                "name": "📌 Original Tweet",
                "value": f"```{tweet_text[:300]}...```" if len(tweet_text) > 300 else f"```{tweet_text}```",
                "inline": False
            },
            {
                "name": "🇯🇵 / 🌐 READY-TO-USE REPLY SCRIPT (Copy-Paste)",
                "value": f"```\n{lead_info.get('outreach_script', '')}\n```",
                "inline": False
            },
            {
                "name": "🇵🇰 ROMAN URDU MEANING",
                "value": lead_info.get('roman_urdu', 'Client ko art chahiye.'),
                "inline": False
            },
            {
                "name": "🔗 Action Link",
                "value": f"[Click here to Open Tweet & Paste Script]({tweet_url})",
                "inline": False
            }
        ],
        "footer": {
            "text": "Aonagi Rei Hunter - Studio LumiAtelier"
        }
    }
    payload = {
        "username": "Art Lead Hunter",
        "avatar_url": "https://i.imgur.com/4M34hi2.png",
        "embeds": [embed]
    }
    try:
        requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=10)
    except:
        pass

async def main():
    seen_leads = load_seen()
    print("🚀 Cloud Hunter Active...")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )

        # Inject Twitter Login Cookie
        if AUTH_TOKEN:
            await context.add_cookies([{
                "name": "auth_token",
                "value": AUTH_TOKEN,
                "domain": ".x.com",
                "path": "/"
            }])

        page = await context.new_page()

        for query in SEARCH_QUERIES:
            encoded_query = urllib.parse.quote(query)
            search_url = f"https://x.com/search?q={encoded_query}&f=live"

            try:
                await page.goto(search_url, wait_until="domcontentloaded", timeout=25000)
                await asyncio.sleep(4)

                tweets = await page.locator('article[data-testid="tweet"]').all()

                for tweet in tweets[:6]:
                    tweet_text = await tweet.inner_text()
                    links = await tweet.locator('a[href*="/status/"]').all()
                    tweet_url = ""
                    for link in links:
                        href = await link.get_attribute('href')
                        if href and '/status/' in href and not '/photo/' in href and not '/analytics' in href:
                            tweet_id = href.split('/status/')[1].split('?')[0].split('/')[0]
                            tweet_url = f"https://x.com{href.split('?')[0]}"
                            break

                    if not tweet_url or tweet_id in seen_leads:
                        continue

                    lead_eval = evaluate_and_generate_pitch(tweet_text)
                    if lead_eval.get("is_client") is True:
                        print(f"Found Buyer: {tweet_url}")
                        send_discord_notification(tweet_url, tweet_text, lead_eval)
                        seen_leads.add(tweet_id)
                        save_seen(seen_leads)
                    else:
                        seen_leads.add(tweet_id)
                        save_seen(seen_leads)

            except Exception as e:
                print(f"Search error: {e}")

        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
