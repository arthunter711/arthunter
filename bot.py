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

SEARCH_QUERIES = [
    {"category": "🎨 General Art (絵師募集)", "query": "絵師募集", "lang": "ja"},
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
        return True, "Client ko creative production/artwork chahiye.", "ご依頼受け付けております。お気軽にご相談ください。"

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_KEY}"
    
    if lang == "ja":
        prompt = (
            "You are an assistant for 青凪レイ (Aonagi Rei), a Japanese professional illustration and MV studio (@AonagiRei).\n"
            "Evaluate this tweet:\n\n"
            f"TWEET: {tweet_text}\n\n"
            "Is this tweet written by a BUYER/CLIENT looking to hire or commission an artist/video editor/Live2D creator?\n"
            "Strictly REJECT if it is an artist advertising their own open commissions (受付中, 有償依頼受付, portfolio showcase, bot promo).\n"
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
            "Strictly REJECT if it is an artist selling services.\n"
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

    # Fallback keyword filter
    keywords = ["募集", "お願いしたい", "依頼したい", "探しています", "looking for", "commission"]
    is_b = any(k in tweet_text.lower() for k in keywords) and "受付中" not in tweet_text
    return is_b, "Client seeking creative services.", "ご連絡ありがとうございます。制作可能です。"

def run_hunter():
    print("Starting Cloud Lead Hunter via Realtime Stream...")
    seen = load_seen()
    found_leads = []
    scanned_stats = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"]
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="ja-JP"
        )
        page = context.new_page()

        for idx, item in enumerate(SEARCH_QUERIES):
            cat_name = item["category"]
            q = item["query"]
            lang = item["lang"]
            encoded_q = urllib.parse.quote(q)
            
            # Official Live Twitter Stream Index
            stream_url = f"https://search.yahoo.co.jp/realtime/search?p={encoded_q}&ei=UTF-8"

            print(f"Scanning [{idx+1}/{len(SEARCH_QUERIES)}]: {cat_name}")
            tweets_found_in_cat = 0

            try:
                page.goto(stream_url, timeout=25000, wait_until="domcontentloaded")
                time.sleep(3)

                # Extract live tweets and direct X/Twitter status URLs
                extracted_data = page.evaluate("""
                    () => {
                        const items = [];
                        const links = Array.from(document.querySelectorAll('a[href*="twitter.com/"], a[href*="x.com/"]'));
                        for (const link of links) {
                            const href = link.href;
                            if (!href.includes('/status/')) continue;
                            
                            // Find parent tweet container
                            let parent = link.closest('li') || link.closest('article') || link.closest('div[class*="Tweet"]') || link.parentElement.parentElement;
                            const text = parent ? parent.innerText : '';
                            if (text.length > 25) {
                                items.push({ href: href, text: text });
                            }
                        }
                        return items;
                    }
                """)

                # Deduplicate within current query
                unique_tweets = {}
                for item_data in extracted_data:
                    tweet_url = item_data["href"]
                    # Clean URL to standard x.com
                    clean_url = tweet_url.replace("twitter.com", "x.com").split("?")[0]
                    t_id = clean_url.split("/")[-1]
                    if t_id and t_id not in unique_tweets:
                        unique_tweets[t_id] = {"url": clean_url, "text": item_data["text"]}

                tweets_found_in_cat = len(unique_tweets)

                for t_id, t_info in list(unique_tweets.items())[:6]:
                    if t_id in seen:
                        continue

                    seen.add(t_id)
                    raw_text = t_info["text"]

                    # Filter out Yahoo header noise if any
                    lines = [l.strip() for l in raw_text.split("\n") if l.strip() and not l.startswith("ID:") and not l.startswith("http")]
                    cleaned_text = " ".join(lines[:4])

                    if len(cleaned_text) < 15:
                        continue

                    # AI Evaluation
                    is_buyer, reason, pitch = evaluate_with_gemini(cleaned_text, lang)

                    if is_buyer:
                        found_leads.append({
                            "category": cat_name,
                            "link": t_info["url"],
                            "text": cleaned_text[:280],
                            "reason": reason,
                            "pitch": pitch,
                            "lang": lang
                        })

            except Exception as se:
                print(f"Scan error on {cat_name}: {se}")

            scanned_stats.append(f"• **Q{idx+1} ({cat_name[:15]}...)**: `{tweets_found_in_cat} tweets`")

        browser.close()

    save_seen(seen)

    # 1. Send High-Intent Qualified Buyer Alerts to Discord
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
    send_discord(embed=summary_embed)
    print("Scan round completed.")

if __name__ == "__main__":
    run_hunter()
