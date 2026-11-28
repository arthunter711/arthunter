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

# 1. Bing Live Facebook Group Queries
FB_SEARCH_QUERIES = [
    {"category": "🌐 Facebook Anime Art Commission", "query": 'site:facebook.com/groups "looking for artist" commission anime'},
    {"category": "🌐 Facebook VTuber & Character Hiring", "query": 'site:facebook.com/groups "looking for artist" vtuber commission'},
    {"category": "🌐 Facebook Video & MV Editor Hiring", "query": 'site:facebook.com/groups "hiring" "video editor" commission'}
]

# 2. Top Global USD Paying Subreddits (Direct US/EU Buyers)
REDDIT_HUBS = [
    {"category": "🇺🇸 US Paying Buyers (r/HungryArtists)", "url": "https://www.reddit.com/r/HungryArtists/new.json?limit=20"},
    {"category": "🇺🇸 US Art Commissions (r/artcommissions)", "url": "https://www.reddit.com/r/artcommissions/new.json?limit=20"},
    {"category": "🇺🇸 US VTuber / Live2D (r/Live2D)", "url": "https://www.reddit.com/r/Live2D/new.json?limit=20"}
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
    # Reject artists selling or advertising open slots
    banned = ["open for commission", "commissions open", "for hire", "[for hire]", "portfolio showcase", "emergency commission", "dm for prices", "hire me"]
    if any(b in post_text.lower() for b in banned):
        return False, "", ""

    default_pitch = (
        "Hello! I'd love to help you with this project.\n"
        "I specialize in high-quality anime illustration, character design, and video production with fast turnaround.\n"
        "Feel free to check my portfolio or send me a DM to discuss details and budget!"
    )
    default_reason = "Client is looking to hire an artist/creator for their project."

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
        '  "reason": "1 line explanation in Roman Urdu of what client needs and their budget if mentioned",\n'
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
    print("Starting Global USD + Facebook Lead Hunter...")
    seen = load_seen()
    found_leads = []
    scanned_stats = []

    # 1. SCAN DIRECT US BUYER FEEDS (Reddit Hiring API - Instant Realtime)
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    for hub in REDDIT_HUBS:
        cat_name = hub["category"]
        url = hub["url"]
        hiring_count = 0
        try:
            res = requests.get(url, headers=headers, timeout=10)
            if res.status_code == 200:
                data = res.json()
                posts = data.get("data", {}).get("children", [])
                for p in posts:
                    pdata = p.get("data", {})
                    title = pdata.get("title", "")
                    body = pdata.get("selftext", "")
                    post_id = pdata.get("id", "")
                    permalink = f"https://www.reddit.com{pdata.get('permalink', '')}"
                    flair = (pdata.get("link_flair_text") or "").lower()

                    full_text = f"{title}\n{body}"

                    # Only capture actual Hiring / WTB posts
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
        except Exception as re:
            print(f"Feed error on {cat_name}: {re}")

        scanned_stats.append(f"• **{cat_name[:20]}**: `{hiring_count} buyers`")

    # 2. SCAN FACEBOOK PUBLIC GROUPS VIA BING ENGINE (No Bot Walls)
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

        for idx, item in enumerate(FB_SEARCH_QUERIES):
            cat_name = item["category"]
            q = item["query"]
            encoded_q = urllib.parse.quote(q)
            
            bing_url = f"https://www.bing.com/search?q={encoded_q}"
            print(f"Scanning FB [{idx+1}/{len(FB_SEARCH_QUERIES)}]: {cat_name}")
            items_found = 0

            try:
                page.goto(bing_url, timeout=25000, wait_until="domcontentloaded")
                time.sleep(2)

                extracted = page.evaluate("""
                    () => {
                        const results = [];
                        const links = Array.from(document.querySelectorAll('a[href*="facebook.com/groups/"]'));
                        for (const a of links) {
                            let container = a.closest('li.b_algo') || a.parentElement.parentElement;
                            let text = container ? container.innerText : '';
                            if (text.length > 25) {
                                results.push({ url: a.href, text: text });
                            }
                        }
                        return results;
                    }
                """)

                unique_posts = {}
                for post in extracted:
                    u = post["url"].split("&")[0].split("?")[0]
                    if "facebook.com/groups/" in u and u not in unique_posts:
                        unique_posts[u] = post["text"]

                items_found = len(unique_posts)

                for post_url, post_text in list(unique_posts.items())[:5]:
                    if post_url in seen:
                        continue
                    seen.add(post_url)

                    lines = [l.strip() for l in post_text.split("\n") if l.strip() and not l.startswith("http")]
                    clean_text = " ".join(lines[:3])

                    if len(clean_text) < 20:
                        continue

                    is_buyer, reason, pitch = evaluate_with_gemini(clean_text)
                    if is_buyer:
                        found_leads.append({
                            "category": cat_name,
                            "link": post_url,
                            "text": clean_text[:280],
                            "reason": reason,
                            "pitch": pitch
                        })

            except Exception as se:
                print(f"FB Scan error ({cat_name}): {se}")

            scanned_stats.append(f"• **{cat_name[:20]}**: `{items_found} posts`")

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
