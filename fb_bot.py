# -*- coding: utf-8 -*-
import os
import json
import time
import urllib.parse
import requests
from playwright.sync_api import sync_playwright

# ================= CONFIGURATION =================
FB_DISCORD_WEBHOOK = os.environ.get("FB_DISCORD_WEBHOOK", "")
GEMINI_KEY = os.environ.get("GEMINI_KEY", "")

# 1. Global USD Twitter Realtime Stream (Guaranteed No-Block)
GLOBAL_TWITTER_QUERIES = [
    {"category": "🌐 Global VTuber / Anime Commission", "query": '"looking for an artist" commission vtuber'},
    {"category": "🌐 Global Art Commission (WTB)", "query": '"looking to commission" artist anime budget'},
    {"category": "🌐 Global Video / MV Editor Hiring", "query": '"looking for a video editor" OR "hiring mv artist"'}
]

# 2. Reddit Top US Paying Buyer Hubs
REDDIT_HUBS = [
    {"category": "🇺🇸 US Paying Buyers (r/HungryArtists)", "sub": "HungryArtists"},
    {"category": "🇺🇸 US Art Commissions (r/artcommissions)", "sub": "artcommissions"},
    {"category": "🇺🇸 US Live2D / VTuber (r/Live2D)", "sub": "Live2D"}
]

SEEN_FILE = "seen_fb_leads.json"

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
    if not FB_DISCORD_WEBHOOK or not FB_DISCORD_WEBHOOK.startswith("http"):
        print("FB Discord Webhook missing in GitHub Secrets.")
        return
    payload = {}
    if content:
        payload["content"] = content
    if embed:
        payload["embeds"] = [embed]
    try:
        requests.post(FB_DISCORD_WEBHOOK, json=payload, timeout=10)
    except Exception as e:
        print(f"Discord error: {e}")

def evaluate_with_gemini(post_text):
    # Strictly reject sellers and artist promos
    banned = ["open for commission", "commissions open", "for hire", "[for hire]", "portfolio showcase", "emergency commission", "dm for prices", "hire me", "my commissions are open"]
    if any(b in post_text.lower() for b in banned):
        return False, "", ""

    default_pitch = (
        "Hello! I'd love to help you with this project.\n"
        "I specialize in high-quality anime illustration, character design, and MV production with fast delivery.\n"
        "Feel free to check my portfolio or DM me to discuss your ideas and budget!"
    )
    default_reason = "Client is actively looking to hire/commission an artist or video creator."

    if not GEMINI_KEY:
        is_buyer = any(k in post_text.lower() for k in ["looking for", "hiring", "[hiring]", "wtb", "budget", "need an artist", "commission"])
        return is_buyer, default_reason, default_pitch

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_KEY}"
    prompt = (
        "Evaluate this English client post:\n"
        f"{post_text}\n\n"
        "Is this written by a PAYING BUYER/CLIENT looking to hire an artist, MV editor, or Live2D creator?\n"
        "Strictly REJECT if it is an artist advertising their own services.\n"
        "Generate a punchy, professional 3-line English outreach reply.\n"
        "IMPORTANT: Do NOT include any personal or studio name. Strictly max 3 lines.\n"
        "Return JSON:\n"
        "{\n"
        '  "is_buyer": true/false,\n'
        '  "reason": "1 line explanation in Roman Urdu of what client needs and budget if mentioned",\n'
        '  "pitch": "A punchy 3-line neutral English pitch. Max 3 lines. No names."\n'
        "}"
    )

    try:
        res = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=12)
        if res.status_code == 200:
            data = res.json()
            raw = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            clean = raw.replace("```json", "").replace("```", "").strip()
            parsed = json.loads(clean)
            return parsed.get("is_buyer", False), parsed.get("reason", default_reason), parsed.get("pitch", default_pitch)
    except Exception as e:
        print(f"Gemini API error: {e}")

    return True, default_reason, default_pitch

def run_fb_hunter():
    print("Starting Global USD Lead Hunter...")
    seen = load_seen()
    found_leads = []
    scanned_stats = []

    # ================= 1. SCAN REDDIT USD HUBS (BYPASS USER-AGENT) =================
    reddit_headers = {
        "User-Agent": "android:com.artlead.hunter.app:v1.0.5 (by /u/ArtClientSeeker)"
    }
    for hub in REDDIT_HUBS:
        cat_name = hub["category"]
        sub = hub["sub"]
        url = f"https://www.reddit.com/r/{sub}/new.json?limit=25"
        hiring_count = 0
        try:
            res = requests.get(url, headers=reddit_headers, timeout=12)
            if res.status_code == 200:
                posts = res.json().get("data", {}).get("children", [])
                for p in posts:
                    pdata = p.get("data", {})
                    title = pdata.get("title", "")
                    body = pdata.get("selftext", "")
                    post_id = pdata.get("id", "")
                    permalink = f"https://www.reddit.com{pdata.get('permalink', '')}"
                    flair = (pdata.get("link_flair_text") or "").lower()

                    full_text = f"{title}\n{body}"

                    # Filter for real buyers
                    if "[hiring]" in title.lower() or "hiring" in flair or "[wtb]" in title.lower() or "looking for artist" in title.lower():
                        if post_id in seen:
                            continue
                        seen.add(post_id)
                        hiring_count += 1

                        is_buyer, reason, pitch = evaluate_with_gemini(full_text)
                        if is_buyer:
                            found_leads.append({
                                "category": cat_name,
                                "link": permalink,
                                "text": full_text[:280],
                                "reason": reason,
                                "pitch": pitch
                            })
            else:
                print(f"Reddit {sub} HTTP status: {res.status_code}")
        except Exception as re:
            print(f"Reddit error on {sub}: {re}")

        scanned_stats.append(f"• **{cat_name[:20]}**: `{hiring_count} buyers`")

    # ================= 2. SCAN GLOBAL USD TWEETS & FACEBOOK VIA BROWSER =================
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"]
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="en-US"
        )
        page = context.new_page()

        # A) Global English Twitter Stream via Yahoo Realtime (100% Reliable)
        for item in GLOBAL_TWITTER_QUERIES:
            cat_name = item["category"]
            q = item["query"]
            stream_url = f"https://search.yahoo.co.jp/realtime/search?p={urllib.parse.quote(q)}&ei=UTF-8"
            print(f"Scanning Global Stream: {cat_name}")
            t_count = 0

            try:
                page.goto(stream_url, timeout=25000, wait_until="networkidle")
                time.sleep(2)

                extracted = page.evaluate("""
                    () => {
                        const results = [];
                        const cards = document.querySelectorAll('div[class*="Tweet_tweet"], div[class*="Tweet_body"], section article');
                        for (const c of cards) {
                            const a = c.querySelector('a[href*="/status/"]');
                            if (a && c.innerText.length > 25) {
                                results.push({ url: a.href, text: c.innerText });
                            }
                        }
                        return results;
                    }
                """)

                for t in extracted[:6]:
                    clean_url = t["url"].replace("twitter.com", "x.com").split("?")[0]
                    t_id = clean_url.split("/")[-1]
                    if t_id in seen:
                        continue
                    seen.add(t_id)

                    text_snippet = t["text"].replace("\n", " ")[:280]
                    is_buyer, reason, pitch = evaluate_with_gemini(text_snippet)
                    if is_buyer:
                        t_count += 1
                        found_leads.append({
                            "category": cat_name,
                            "link": clean_url,
                            "text": text_snippet,
                            "reason": reason,
                            "pitch": pitch
                        })
            except Exception as e:
                print(f"Global Stream error ({cat_name}): {e}")

            scanned_stats.append(f"• **{cat_name[:20]}**: `{t_count} buyers`")

        # B) Facebook Groups via DuckDuckGo (Zero Bot Block)
        fb_queries = [
            'site:facebook.com/groups "looking for artist" commission anime',
            'site:facebook.com/groups "looking for artist" vtuber commission'
        ]
        for fq in fb_queries:
            cat_name = "🌐 Facebook Groups Lead"
            ddg_url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(fq)}"
            fb_count = 0
            try:
                page.goto(ddg_url, timeout=25000, wait_until="domcontentloaded")
                time.sleep(2)

                results = page.evaluate("""
                    () => {
                        const items = [];
                        const links = document.querySelectorAll('a.result__url');
                        for (const a of links) {
                            if (a.href.includes('facebook.com/groups/')) {
                                let snippet = a.closest('.result__body') ? a.closest('.result__body').innerText : '';
                                items.push({ url: a.href, text: snippet });
                            }
                        }
                        return items;
                    }
                """)

                for r in results[:4]:
                    clean_fb = r["url"].split("&")[0].split("?")[0]
                    if clean_fb in seen:
                        continue
                    seen.add(clean_fb)

                    is_buyer, reason, pitch = evaluate_with_gemini(r["text"])
                    if is_buyer:
                        fb_count += 1
                        found_leads.append({
                            "category": cat_name,
                            "link": clean_fb,
                            "text": r["text"][:280],
                            "reason": reason,
                            "pitch": pitch
                        })
            except Exception as fe:
                print(f"DuckDuckGo FB error: {fe}")

            scanned_stats.append(f"• **FB ({fq[:18]}...)**: `{fb_count} posts`")

        browser.close()

    save_seen(seen)

    # 3. Send Qualified Global Leads to Discord
    for lead in found_leads:
        embed = {
            "title": f"🌐 NEW GLOBAL BUYER FOUND! [{lead['category']}]",
            "url": lead["link"],
            "color": 1752220,  # Aqua Blue
            "fields": [
                {
                    "name": "📝 Client Requirement (Post Summary)",
                    "value": lead["text"] + "...",
                    "inline": False
                },
                {
                    "name": "🇵🇰 Client Kya Maang Raha Hai? (Roman Urdu)",
                    "value": lead["reason"] or "Client ko artwork ya creative project ke liye artist chahiye.",
                    "inline": False
                },
                {
                    "name": "💬 Ready-to-Send English Pitch (Universal - Any Account)",
                    "value": f"```{lead['pitch']}```",
                    "inline": False
                },
                {
                    "name": "🔗 Client Post Link (Click to Open & DM/Comment)",
                    "value": f"[Click Here to Open Client Post]({lead['link']})",
                    "inline": False
                }
            ],
            "footer": {
                "text": "24/7 Global USD Client Hunter"
            }
        }
        send_discord(embed=embed)
        time.sleep(1)

    summary_embed = {
        "title": "⚡ GLOBAL USD SCAN COMPLETE (24/7 Report)",
        "description": "Global Round Mukammal!\n\n**Sources Scanned:**\n" + "\n".join(scanned_stats) + f"\n\n**Total Qualified Global Buyers:** `{len(found_leads)}`",
        "color": 1752220,
        "footer": {
            "text": "Agla scan 15 minute baad khud hoga."
        }
    }
    send_discord(embed=summary_embed)
    print("Global scan round completed.")

if __name__ == "__main__":
    run_fb_hunter()
