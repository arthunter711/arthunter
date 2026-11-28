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

# High-Intent Facebook Commission Group Queries
FB_SEARCH_QUERIES = [
    {"category": "🎨 Anime Art Commission (FB Groups)", "query": 'site:facebook.com/groups "looking for artist" commission anime -selling'},
    {"category": "🌟 VTuber & Character Art (FB Groups)", "query": 'site:facebook.com/groups "looking for artist" vtuber commission budget'},
    {"category": "🎬 MV & Video Editor Hiring (FB Groups)", "query": 'site:facebook.com/groups "hiring" "video editor" OR "music video" commission'},
    {"category": "🎭 Live2D Model & Rigging (FB Groups)", "query": 'site:facebook.com/groups "looking for live2d" OR "hiring live2d" commission'},
    {"category": "💼 General Art Hiring / WTB (FB Groups)", "query": 'site:facebook.com/groups "[Hiring]" OR "WTB" anime art commission'}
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
        print("FB Discord Webhook missing in Secrets.")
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
    # Reject artist promos / selling posts
    banned = ["open for commission", "commission open", "emergency commission", "for hire", "portfolio showcase", "[for hire]", "dm for prices"]
    if any(b in post_text.lower() for b in banned):
        return False, "", ""

    if not GEMINI_KEY:
        is_buyer = any(k in post_text.lower() for k in ["looking for", "hiring", "wtb", "budget", "need an artist", "commission"])
        return is_buyer, "Client is looking to hire an artist or video creator.", "Hello! I'd love to help you with this project. I specialize in high-quality anime illustration and video production. Feel free to check my portfolio or DM me to discuss details!"

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_KEY}"
    
    prompt = (
        "Evaluate this Facebook group post:\n"
        f"{post_text}\n\n"
        "Is this written by a PAYING BUYER/CLIENT looking to hire an artist, MV editor, or Live2D creator?\n"
        "Strictly REJECT if it is an artist promoting their own commissions or selling art.\n"
        "Generate a punchy, professional 3-line English outreach reply suitable for Facebook comments or DMs.\n"
        "IMPORTANT: Do NOT include any personal or studio name so it can be sent from any account. Strictly max 3 lines.\n"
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
            return parsed.get("is_buyer", False), parsed.get("reason", ""), parsed.get("pitch", "")
    except Exception as e:
        print(f"Gemini API error: {e}")

    return True, "Client looking for creative services.", "Hello! I'd love to work on this for you. I offer high-quality anime art with fast turnaround. Feel free to DM me!"

def run_fb_hunter():
    print("Starting 24/7 Facebook Global Client Hunter...")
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
            locale="en-US"
        )
        page = context.new_page()

        for idx, item in enumerate(FB_SEARCH_QUERIES):
            cat_name = item["category"]
            q = item["query"]
            encoded_q = urllib.parse.quote(q)
            
            # Realtime Google Live Index for Fresh Facebook Group Posts (Past 24 Hours)
            search_url = f"https://www.google.com/search?q={encoded_q}&tbs=qdr:d"

            print(f"Scanning FB [{idx+1}/{len(FB_SEARCH_QUERIES)}]: {cat_name}")
            items_found = 0

            try:
                page.goto(search_url, timeout=30000, wait_until="domcontentloaded")
                time.sleep(3)

                extracted = page.evaluate("""
                    () => {
                        const results = [];
                        const links = Array.from(document.querySelectorAll('a[href*="facebook.com/groups/"]'));
                        for (const a of links) {
                            let text = '';
                            let container = a.closest('div.g') || a.closest('div[data-sokoban-container]') || a.parentElement.parentElement;
                            if (container) {
                                text = container.innerText;
                            }
                            if (text.length > 30) {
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

                for post_url, post_text in list(unique_posts.items())[:6]:
                    post_id = post_url
                    if post_id in seen:
                        continue

                    seen.add(post_id)

                    # Clean snippet
                    lines = [l.strip() for l in post_text.split("\n") if l.strip() and not l.startswith("http")]
                    clean_text = " ".join(lines[:3])

                    if len(clean_text) < 25:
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

            scanned_stats.append(f"• **FB-{idx+1} ({cat_name[:18]}...)**: `{items_found} posts`")

        browser.close()

    save_seen(seen)

    # Send alerts to dedicated Facebook Discord
    for lead in found_leads:
        embed = {
            "title": f"🌐 NEW FACEBOOK BUYER FOUND! [{lead['category']}]",
            "url": lead["link"],
            "color": 1752220,  # Aqua Blue for FB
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
                    "name": "💬 Ready-to-Send FB Pitch (Universal - Any Account)",
                    "value": f"```{lead['pitch']}```",
                    "inline": False
                },
                {
                    "name": "🔗 Facebook Post Link (Click to Open & Comment/DM)",
                    "value": f"[Click Here to Open Facebook Post]({lead['link']})",
                    "inline": False
                }
            ],
            "footer": {
                "text": "24/7 Global Facebook Client Hunter"
            }
        }
        send_discord(embed=embed)
        time.sleep(1)

    summary_embed = {
        "title": "⚡ FACEBOOK SCAN COMPLETE (24/7 Cloud Report)",
        "description": "FB Round Mukammal!\n\n**Categories Scanned:**\n" + "\n".join(scanned_stats) + f"\n\n**Total Qualified Global Buyers:** `{len(found_leads)}`",
        "color": 1752220,
        "footer": {
            "text": "Agla FB scan 15 minute baad khud hoga."
        }
    }
    send_discord(embed=summary_embed)
    print("Facebook scan round completed.")

if __name__ == "__main__":
    run_fb_hunter()
