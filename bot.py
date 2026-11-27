# -*- coding: utf-8 -*-
import asyncio
import json
import os
import urllib.parse
import traceback
import requests
from playwright.async_api import async_playwright

DISCORD_WEBHOOK_URL = os.environ.get("https://discord.com/api/webhooks/1575592184730746890/Z4aIK0N9Afj2fSthkNRkAXFYTgix-UuvPscLNvb2sn31EDIBsp_iwFrW_g1kzNJY_U4d")
GEMINI_API_KEY = os.environ.get("GEMINI_KEY")
AUTH_TOKEN = os.environ.get("5bccd130f3249bf4994c8981cf96722d5ad11fcc")

SEARCH_QUERIES = [
    # 1. Anime Art & General Illustrations
    '#有償依頼 (イラスト OR 絵師様) 探してます -filter:replies',
    
    # 2. VTuber Design & Tachi-e
    '立ち絵 依頼 募集 (VTuber OR 歌い手) -filter:replies',
    
    # 3. Live2D Model & Rigging
    'Live2D (依頼 OR 募集 OR モデラー) -filter:replies',
    
    # 4. MV Illustration & Video Editing / MV Clips
    '(MVイラスト OR 動画師 OR MV制作) 依頼 募集 -filter:replies',
    
    # 5. SD Chibi & Icons
    '(SDキャラ OR ミニキャラ OR アイコン) 有償依頼 探してます -filter:replies',
    
    # 6. Global English VTuber, MV & Video Editor Leads
    'looking for vtuber artist commission -filter:replies',
    'looking for mv artist OR video editor commission -filter:replies'
]

SEEN_FILE = "seen_leads.json"

def send_discord_msg(title, description, color=5763719, fields=None, url=None):
    if not DISCORD_WEBHOOK_URL:
        print("Webhook URL missing!")
        return
    embed = {
        "title": title,
        "description": description,
        "color": color,
        "footer": {"text": "Aonagi Rei Studio • Cloud Hunter"}
    }
    if url:
        embed["url"] = url
    if fields:
        embed["fields"] = fields
        
    payload = {
        "username": "Art Lead Hunter",
        "avatar_url": "https://i.imgur.com/4M34hi2.png",
        "embeds": [embed]
    }
    try:
        requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=10)
    except Exception as e:
        print(f"Discord Send Error: {e}")

def load_seen():
    if os.path.exists(SEEN_FILE):
        try:
            with open(SEEN_FILE, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except:
            return set()
    return set()

def save_seen(seen_set):
    try:
        with open(SEEN_FILE, "w", encoding="utf-8") as f:
            json.dump(list(seen_set), f)
    except:
        pass

def evaluate_and_generate_pitch(tweet_text):
    if not GEMINI_API_KEY:
        return {"is_client": False}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_API_KEY}"
    prompt = f"""
    You are an elite art sales AI for:
    - Japanese Brand: 青凪レイ (Aonagi Rei) / @AonagiRei
    - Global Brand: Rei from Studio LumiAtelier / @LumiAtelier_

    Evaluate this tweet:
    "{tweet_text}"

    Criteria:
    1. Is this a REAL paying client looking to hire/commission an artist, Live2D rigger, or video editor?
    (Reject artists promoting their work, portfolio RTs, giveaways, and free requests).
    If NO, output strictly: {{"is_client": false}}

    2. If YES, generate:
    - "lead_type": Exact Category (e.g. VTuber Live2D, MV Illustration, Video Editing / 動画師, Chibi/SD, Character Tachi-e)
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

async def run_bot():
    print("🚀 Cloud Hunter Starting...", flush=True)

    # Initial start ping
    send_discord_msg(
        "🟢 CLOUD HUNTER ONLINE & HUNTING!",
        "Bot is now scanning Twitter for paying clients across VTuber, MV Art, Video Editing, Live2D, and Anime Illustrations!"
    )

    seen_leads = load_seen()

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu"
            ]
        )
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )

        if AUTH_TOKEN and len(AUTH_TOKEN.strip()) > 5:
            token_clean = AUTH_TOKEN.strip().replace('"', '').replace("'", "")
            try:
                await context.add_cookies([
                    {"name": "auth_token", "value": token_clean, "domain": ".x.com", "path": "/"}
                ])
                print("Cookie added successfully.", flush=True)
            except Exception as ce:
                print(f"Cookie warning: {ce}", flush=True)

        page = await context.new_page()

        for query in SEARCH_QUERIES:
            encoded_query = urllib.parse.quote(query)
            search_url = f"https://x.com/search?q={encoded_query}&f=live"
            print(f"Searching: {query}", flush=True)

            try:
                await page.goto(search_url, wait_until="domcontentloaded", timeout=20000)
                await asyncio.sleep(4)

                tweets = await page.locator('article[data-testid="tweet"]').all()
                print(f"Found {len(tweets)} tweets.", flush=True)

                for tweet in tweets[:6]:
                    try:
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
                            print(f"✨ BUYER FOUND: {tweet_url}", flush=True)
                            fields = [
                                {"name": "Original Tweet", "value": f"```{tweet_text[:300]}...```" if len(tweet_text) > 300 else f"```{tweet_text}```", "inline": False},
                                {"name": "READY-TO-USE SCRIPT (Copy-Paste)", "value": f"```\n{lead_eval.get('outreach_script', '')}\n```", "inline": False},
                                {"name": "ROMAN URDU MEANING", "value": lead_eval.get('roman_urdu', 'Client ko kaam chahiye.'), "inline": False},
                                {"name": "Action Link", "value": f"[Click here to Open Tweet]({tweet_url})", "inline": False}
                            ]
                            send_discord_msg(
                                f"🎯 NEW LEAD: {lead_eval.get('lead_type', 'Art Request')}",
                                "Naya paying buyer mil gaya hai! Script copy karke reply karein:",
                                color=3447003,
                                fields=fields,
                                url=tweet_url
                            )
                            seen_leads.add(tweet_id)
                            save_seen(seen_leads)
                        else:
                            seen_leads.add(tweet_id)
                            save_seen(seen_leads)

                    except Exception as te:
                        # Individual tweet detachment ignore
                        continue

            except Exception as qe:
                print(f"Search query error: {qe}", flush=True)
                continue

        await browser.close()
        print("Scan finished successfully!", flush=True)

async def main():
    try:
        await run_bot()
    except Exception as e:
        err_msg = traceback.format_exc()
        print(f"FATAL ERROR: {err_msg}", flush=True)
        send_discord_msg("⚠️ BOT DIAGNOSTIC ALERT", f"Bot encountered an error:\n```{err_msg[:1000]}```", color=15158332)

if __name__ == "__main__":
    asyncio.run(main())
