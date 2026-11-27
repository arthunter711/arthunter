# -*- coding: utf-8 -*-
import asyncio
import json
import os
import urllib.parse
import random
import requests
from playwright.async_api import async_playwright

DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK") or "https://discord.com/api/webhooks/1575592184730746890/Z4aIK0N9Afj2fSthkNRkAXFYTgix-UuvPscLNvb2sn31EDIBsp_iwFrW_g1kzNJY_U4d"
GEMINI_API_KEY = os.environ.get("GEMINI_KEY")

AUTH_TOKEN = "6d3b8b1d7dbe1780c8e2aea9e1c7e8af502892b6"
CT0_TOKEN = "44cbb370ed7fa1c0376ffbbc5bf29854471f65f8c15ffe3f8cfe7da75dfc4b5e9724822af017ccafe9d753fc9c3dfac028236beece5d6abd697b434df19e9821c0f6fd9f6c294a3ad29fd066149846fe"

# High-converting real buyer keywords in Japan & Global
SEARCH_QUERIES = [
    # 1. Japan Illustrator Hiring (Universal #1 client tag)
    '絵師募集 OR 絵師様募集',
    
    # 2. General Art Commission Hiring
    'イラスト 依頼 募集',
    
    # 3. MV Illustration & Video Editing (動画師)
    'MV制作 募集 OR 動画師 募集',
    
    # 4. VTuber Design & Tachi-e
    'VTuber 立ち絵 依頼 募集',
    
    # 5. Live2D Model & Rigging
    'Live2D 依頼 募集',
    
    # 6. Global English Commission Leads
    'looking for artist commission vtuber',
    'looking for mv artist commission'
]

SEEN_FILE = "seen_leads.json"

def send_discord_msg(title, description, color=5763719, fields=None, url=None):
    if not DISCORD_WEBHOOK_URL:
        return
    embed = {
        "title": title,
        "description": description,
        "color": color,
        "footer": {"text": "Aonagi Rei Studio • 24/7 Cloud Hunter"}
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
    except:
        pass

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

async def main():
    print("🚀 Cloud Hunter Active with Full Session...", flush=True)

    seen_leads = load_seen()
    scan_summary = []
    screen_diagnostics = []
    total_qualified = 0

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
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            locale="ja-JP",
            timezone_id="Asia/Tokyo"
        )
        await context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

        # Set Cookies
        await context.add_cookies([
            {"name": "auth_token", "value": AUTH_TOKEN, "domain": ".x.com", "path": "/", "secure": True},
            {"name": "ct0", "value": CT0_TOKEN, "domain": ".x.com", "path": "/", "secure": True},
            {"name": "auth_token", "value": AUTH_TOKEN, "domain": ".twitter.com", "path": "/", "secure": True},
            {"name": "ct0", "value": CT0_TOKEN, "domain": ".twitter.com", "path": "/", "secure": True}
        ])

        page = await context.new_page()

        # Home handshake
        try:
            await page.goto("https://x.com/home", wait_until="domcontentloaded", timeout=20000)
            await asyncio.sleep(3)
        except Exception:
            pass

        for idx, query in enumerate(SEARCH_QUERIES, 1):
            encoded_query = urllib.parse.quote(query)
            search_url = f"https://x.com/search?q={encoded_query}&f=live"
            print(f"Scanning Q{idx}: {query}", flush=True)

            try:
                await page.goto(search_url, wait_until="domcontentloaded", timeout=25000)
                
                # Smart wait for tweets to render
                try:
                    await page.wait_for_selector('article[data-testid="tweet"]', timeout=8000)
                except:
                    pass

                # Scroll down to trigger GraphQL load
                await page.evaluate("window.scrollBy(0, 800)")
                await asyncio.sleep(2)

                tweets = await page.locator('article[data-testid="tweet"]').all()
                count = len(tweets)
                print(f"Q{idx} Result: {count} tweets found.", flush=True)
                scan_summary.append(f"• Q{idx}: {count} tweets")

                # Diagnostic capture if 0
                if count == 0 and len(screen_diagnostics) < 1:
                    try:
                        page_text = await page.locator("body").inner_text()
                        cleaned_snippet = " ".join(page_text.split()[:25])
                        screen_diagnostics.append(f"Q{idx} Screen: {cleaned_snippet}")
                    except:
                        pass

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
                            total_qualified += 1
                            print(f"✨ BUYER FOUND: {tweet_url}", flush=True)
                            fields = [
                                {"name": "Original Tweet", "value": f"```{tweet_text[:300]}...```" if len(tweet_text) > 300 else f"```{tweet_text}```", "inline": False},
                                {"name": "READY-TO-USE SCRIPT (Copy-Paste)", "value": f"```\n{lead_eval.get('outreach_script', '')}\n```", "inline": False},
                                {"name": "ROMAN URDU MEANING", "value": lead_eval.get('roman_urdu', 'Client ko kaam chahiye.'), "inline": False},
                                {"name": "Action Link", "value": f"[Click here to Open Tweet]({tweet_url})", "inline": False}
                            ]
                            send_discord_msg(
                                f"🎯 HIGH-VALUE BUYER: {lead_eval.get('lead_type', 'Art Request')}",
                                "Naya paying buyer mil gaya hai! Script copy karke Twitter par reply karein:",
                                color=3447003,
                                fields=fields,
                                url=tweet_url
                            )
                            seen_leads.add(tweet_id)
                            save_seen(seen_leads)
                        else:
                            seen_leads.add(tweet_id)
                            save_seen(seen_leads)

                    except Exception:
                        continue

            except Exception as qe:
                print(f"Error on Q{idx}: {qe}", flush=True)
                scan_summary.append(f"• Q{idx}: error")
                continue

            await asyncio.sleep(random.uniform(2, 4))

        await browser.close()

    summary_text = "\n".join(scan_summary)
    diag_text = f"\n\n🔍 Note: {screen_diagnostics[0]}" if screen_diagnostics and total_qualified == 0 else ""

    send_discord_msg(
        "📊 SCAN COMPLETE (24/7 Cloud Report)",
        f"Round Mukammal!\n\n**Categories Scanned:**\n{summary_text}\n\n**Total Qualified Buyers:** {total_qualified}{diag_text}\n*Agla scan 15 minute baad khud hoga.*",
        color=5763719 if total_qualified > 0 else 9807270
    )
    print("Scan finished successfully!", flush=True)

if __name__ == "__main__":
    asyncio.run(main())
