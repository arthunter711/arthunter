# -*- coding: utf-8 -*-
import os
import json
import time
import urllib.parse
import requests
from playwright.sync_api import sync_playwright

# ================= CONFIGURATION =================
DISCORD_WEBHOOK = os.environ.get("DISCORD_WEBHOOK", "https://discord.com/api/webhooks/1575592184730746890/Z4aIK0N9Afj2fSthkNRkAXFYTgix-UuvPscLNvb2sn31EDIBsp_iwFrW_g1kzNJY_U4d")
GEMINI_KEY = os.environ.get("GEMINI_KEY", "")

# Active Twitter Session Cookies
AUTH_TOKEN = "6d3b8b1d7dbe1780c8e2aea9e1c7e8af502892b6"
CT0_TOKEN = "44cbb370ed7fa1c0376ffbbc5bf29854471f65f8c15ffe3f8cfe7da75dfc4b5e9724822af017ccafe9d753fc9c3dfac028236beece5d6abd697b434df19e9821c0f6fd9f6c294a3ad29fd066149846fe"

SEARCH_QUERIES = [
    {"category": "🎨 General Art (絵師募集)", "query": "絵師募集 OR 絵師様募集", "lang": "ja"},
    {"category": "💼 Art Commission (イラスト依頼)", "query": "イラスト 依頼 募集", "lang": "ja"},
    {"category": "🎬 MV & Video (動画師・MV制作)", "query": "MV制作 募集 OR 動画師 募集", "lang": "ja"},
    {"category": "🌟 VTuber Character (立ち絵依頼)", "query": "VTuber 立ち絵 依頼 募集", "lang": "ja"},
    {"category": "🎭 Live2D Model (Live2D依頼)", "query": "Live2D 依頼 募集", "lang": "ja"},
    {"category": "🌍 Global VTuber Commission", "query": "looking for artist commission vtuber", "lang": "en"},
    {"category": "🌍 Global MV Commission", "query": "looking for mv artist commission", "lang": "en"}
]

SEEN_FILE = "seen_leads.json"

def load_seen():
    if os.path.exists(SEEN_FILE):
        try:
            with open(SEEN_FILE, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except Exception:
            return set()
    return set()

def save_seen(seen_set):
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(list(seen_set), f, ensure_ascii=False, indent=2)

def send_discord(content=None, embed=None):
    if not DISCORD_WEBHOOK or not DISCORD_WEBHOOK.startswith("http"):
        return
    payload = {}
    if content:
        payload["content"] = content
    if embed:
        payload["embeds"] = [embed]
    try:
        requests.post(DISCORD_WEBHOOK, json=payload, timeout=10)
    except Exception as e:
        print(f"Discord error: {e}")

def evaluate_with_gemini(tweet_text, lang):
    if not GEMINI_KEY:
        # Fallback quick rule
        return True, "Looking for commissions/creators.", "Direct inquiry pitch."

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_KEY}"
    
    if lang == "ja":
        prompt = (
            "You are an assistant for 青凪レイ (Aonagi Rei), a Japanese professional illustration and MV studio (@AonagiRei).\n"
            "Evaluate this tweet:\n\n"
            f"TWEET: {tweet_text}\n\n"
            "Is this tweet written by a BUYER/CLIENT looking to hire or commission an artist/video editor/Live2D creator?\n"
            "Reject if it is an artist advertising their own open commissions (受付中, 有償依頼受付, portfolio showcase, bot).\n"
            "Return JSON in this exact structure:\n"
            "{\n"
            '  "is_buyer": true/false,\n'
            '  "reason": "1 line reason in Roman Urdu explaining what they need",\n'
            '  "pitch": "A polite 3-to-4 line Japanese Studio Keigo outreach reply from 青凪レイ (@AonagiRei). Strictly maximum 4 lines. No markdown quotes."\n'
            "}"
        )
    else:
        prompt = (
            "You are an assistant for Rei / Studio LumiAtelier (@LumiAtelier_).\n"
            "Evaluate this tweet:\n\n"
            f"TWEET: {tweet_text}\n\n"
            "Is this tweet written by a BUYER looking to hire an artist or MV creator?\n"
            "Reject if it is an artist selling services.\n"
            "Return JSON in this exact structure:\n"
            "{\n"
            '  "is_buyer": true/false,\n'
            '  "reason": "1 line reason in Roman Urdu explaining what they need",\n'
            '  "pitch": "A punchy, professional 3-line English outreach reply from Studio LumiAtelier (@LumiAtelier_). Strictly maximum 3-4 lines."\n'
            "}"
        )

    try:
        res = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=12)
        if res.status_code == 200:
            data = res.json()
            raw = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            clean = raw.replace("```json", "").replace("```", "").strip()
            parsed = json.loads(clean)
            return parsed.get("is_buyer", False), parsed.get("reason", ""), parsed.get("pitch", "")
    except Exception as e:
        print(f"Gemini API error: {e}")

    # Fallback keyword filter if Gemini fails or quota limit
    keywords = ["募集", "お願いしたい", "依頼したい", "探しています", "looking for", "commission"]
    is_b = any(k in tweet_text.lower() for k in keywords) and "受付中" not in tweet_text
    return is_b, "Client seeking creative services.", "ご連絡ありがとうございます。制作可能です。"

def run_hunter():
    print("Starting Cloud Lead Hunter with Stealth Anti-Bot...")
    seen = load_seen()
    found_leads = []
    scanned_stats = []
    diagnostic_note = ""

    with sync_playwright() as p:
        # Launch browser with complete anti-detection flags
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-infobars",
                "--disable-dev-shm-usage",
                "--disable-extensions",
                "--window-size=1920,1080",
                "--lang=ja-JP,ja,en-US,en"
            ]
        )

        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080},
            locale="ja-JP",
            timezone_id="Asia/Tokyo"
        )

        # Inject stealth scripts to bypass Cloudflare Turnstile / Bot detection
        context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
            window.navigator.chrome = {
                runtime: {},
            };
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3, 4, 5],
            });
            Object.defineProperty(navigator, 'languages', {
                get: () => ['ja-JP', 'ja', 'en-US', 'en'],
            });
        """)

        # Inject Twitter Session Cookies
        context.add_cookies([
            {"name": "auth_token", "value": AUTH_TOKEN, "domain": ".x.com", "path": "/", "secure": True, "httpOnly": True},
            {"name": "ct0", "value": CT0_TOKEN, "domain": ".x.com", "path": "/", "secure": True, "httpOnly": False},
            {"name": "auth_token", "value": AUTH_TOKEN, "domain": ".twitter.com", "path": "/", "secure": True, "httpOnly": True},
            {"name": "ct0", "value": CT0_TOKEN, "domain": ".twitter.com", "path": "/", "secure": True, "httpOnly": False}
        ])

        page = context.new_page()

        # Warm up session on home page
        try:
            page.goto("https://x.com/home", timeout=25000, wait_until="domcontentloaded")
            time.sleep(3)
        except Exception as e:
            print(f"Warmup warning: {e}")

        for idx, item in enumerate(SEARCH_QUERIES):
            cat_name = item["category"]
            q = item["query"]
            lang = item["lang"]
            encoded_q = urllib.parse.quote(q)
            search_url = f"https://x.com/search?q={encoded_q}&f=live"

            print(f"Scanning [{idx+1}/{len(SEARCH_QUERIES)}]: {cat_name}")
            tweets_found_in_cat = 0

            try:
                page.goto(search_url, timeout=30000, wait_until="domcontentloaded")
                time.sleep(4)

                # Smooth human-like scroll to trigger React GraphQL rendering
                page.mouse.wheel(0, 800)
                time.sleep(2)
                page.mouse.wheel(0, 1200)
                time.sleep(2)

                # Check if Cloudflare is still challenging or page loaded
                body_text = page.locator("body").inner_text()
                if "セキュリティ検証" in body_text or "Cloudflare" in body_text:
                    diagnostic_note = "Cloudflare verification page detected."
                    print("Cloudflare challenged page.")
                
                tweet_elements = page.locator('article[data-testid="tweet"]').all()
                tweets_found_in_cat = len(tweet_elements)

                if tweets_found_in_cat == 0 and not diagnostic_note:
                    # Capture first 100 chars for diagnostic check
                    first_text = body_text.replace("\n", " ")[:120]
                    diagnostic_note = f"Q1 Screen preview: {first_text}"

                for tweet in tweet_elements[:5]:  # Process top 5 newest tweets
                    try:
                        text = tweet.locator('div[data-testid="tweetText"]').inner_text()
                        time_el = tweet.locator('time')
                        if time_el.count() == 0:
                            continue
                        link_el = time_el.locator('xpath=..')
                        href = link_el.get_attribute("href")
                        if not href:
                            continue
                        
                        full_link = f"https://x.com{href}" if href.startswith("/") else href
                        tweet_id = full_link.split("/")[-1].split("?")[0]

                        if tweet_id in seen:
                            continue

                        seen.add(tweet_id)

                        # AI evaluation
                        is_buyer, reason, pitch = evaluate_with_gemini(text, lang)

                        if is_buyer:
                            found_leads.append({
                                "category": cat_name,
                                "link": full_link,
                                "text": text[:250],
                                "reason": reason,
                                "pitch": pitch,
                                "lang": lang
                            })
                    except Exception as te:
                        print(f"Tweet parse error: {te}")
                        continue

            except Exception as se:
                print(f"Category scan error ({cat_name}): {se}")

            scanned_stats.append(f"• **Q{idx+1} ({cat_name[:15]}...)**: {tweets_found_in_cat} tweets")

        browser.close()

    save_seen(seen)

    # 1. Send Qualified Lead Alerts to Discord
    for lead in found_leads:
        brand = "青凪レイ (@AonagiRei)" if lead["lang"] == "ja" else "Studio LumiAtelier (@LumiAtelier_)"
        embed = {
            "title": f"🎯 NEW HIGH-INTENT BUYER FOUND! [{lead['category']}]",
            "url": lead["link"],
            "color": 3066993,  # Green
            "fields": [
                {
                    "name": "📝 Client Requirement (Tweet Summary)",
                    "value": lead["text"] + "...",
                    "inline": False
                },
                {
                    "name": "🇵🇰 Client Kya Maang Raha Hai? (Roman Urdu)",
                    "value": lead["reason"] or "Client ko foran artwork ya creative production chahiye.",
                    "inline": False
                },
                {
                    "name": f"💬 Ready-to-Send Reply Pitch ({brand})",
                    "value": f"```{lead['pitch']}```",
                    "inline": False
                },
                {
                    "name": "🔗 Tweet Link (Click to Open & Reply)",
                    "value": f"[Click Here to Open Client Tweet]({lead['link']})",
                    "inline": False
                }
            ],
            "footer": {
                "text": "Aonagi Rei Studio • 24/7 Cloud Hunter"
            }
        }
        send_discord(embed=embed)
        time.sleep(1)

    # 2. Send Scan Summary Report to Discord
    summary_embed = {
        "title": "⚡ SCAN COMPLETE (24/7 Cloud Report)",
        "description": "Round Mukammal!\n\n**Categories Scanned:**\n" + "\n".join(scanned_stats) + f"\n\n**Total Qualified Buyers:** `{len(found_leads)}`",
        "color": 3447003 if len(found_leads) > 0 else 10070732,
        "footer": {
            "text": "Agla scan 15 minute baad khud hoga. Laptop band rakh sakte hain."
        }
    }
    if diagnostic_note and len(found_leads) == 0:
        summary_embed["fields"] = [{"name": "🔍 Status Note", "value": diagnostic_note[:250], "inline": False}]

    send_discord(embed=summary_embed)
    print("Scan round completed.")

if __name__ == "__main__":
    run_hunter()
