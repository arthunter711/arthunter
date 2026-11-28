# -*- coding: utf-8 -*-
import os
import json
import time
import urllib.parse
import requests
from playwright.sync_api import sync_playwright

# ================= CONFIGURATION =================
DISCORD_WEBHOOK = os.environ.get("DISCORD_WEBHOOK", "")
GEMINI_KEY = os.environ.get("GEMINI_KEY", "")

SEARCH_QUERIES = [
    {"category": "🎨 General Art (絵師募集)", "query": "絵師募集 -受付中 -お仕事募集中 -無償企画 -無償依頼", "lang": "ja", "source": "yahoo"},
    {"category": "💼 Art Commission (イラスト依頼)", "query": "イラスト 依頼 募集 -受付中 -お仕事募集中 -無償企画", "lang": "ja", "source": "yahoo"},
    {"category": "🎬 MV & Video (動画師・MV制作)", "query": "動画師 募集 OR MV制作 募集 -受付中 -お仕事募集中", "lang": "ja", "source": "yahoo"},
    {"category": "🌟 VTuber Character (立ち絵依頼)", "query": "VTuber 立ち絵 募集 -受付中 -お仕事募集中 -無償企画", "lang": "ja", "source": "yahoo"},
    {"category": "🎭 Live2D Model (Live2D依頼)", "query": "Live2D 依頼 募集 -受付中 -お仕事募集中", "lang": "ja", "source": "yahoo"},
    {"category": "🌐 Facebook Global Art Commission", "query": 'site:facebook.com/groups "looking for artist" commission vtuber', "lang": "en", "source": "google"},
    {"category": "🌐 Facebook Global MV Commission", "query": 'site:facebook.com/groups "hiring" video editor mv commission', "lang": "en", "source": "google"}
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
    # Reject artist promos or free requests
    banned = ["受付中", "ご依頼受付", "お仕事募集中", "無償企画", "無償イラスト", "無償で", "参加方法：", "当選人数"]
    if any(b in tweet_text for b in banned):
        return False, "", ""

    if not GEMINI_KEY:
        is_buyer = any(k in tweet_text for k in ["募集", "探して", "お願いしたい", "依頼したい", "looking for", "hiring"])
        return is_buyer, "Client ko creative artwork ya video production chahiye.", "初めまして、イラスト・MV制作を行っております。制作可能ですのでぜひDMにてお気軽にご相談ください。"

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_KEY}"
    
    if lang == "ja":
        prompt = (
            "Evaluate this post:\n"
            f"{tweet_text}\n\n"
            "Is this written by a PAYING BUYER/CLIENT looking to hire an artist, MV editor, or Live2D creator?\n"
            "REJECT if it is an artist promoting their open slots or requesting free art (無償).\n"
            "Generate a polite 3-to-4 line Japanese Studio Keigo outreach reply.\n"
            "IMPORTANT: Do NOT mention any specific artist name or studio name (start with 初めまして、イラスト・MV制作を行っております or similar neutral studio opening so it can be sent from any account). Strictly maximum 4 lines.\n"
            "Return JSON in this exact structure:\n"
            "{\n"
            '  "is_buyer": true/false,\n'
            '  "reason": "1 line explanation in Roman Urdu of what client needs",\n'
            '  "pitch": "A polite 3-to-4 line neutral Japanese Keigo reply. Max 4 lines. No names."\n'
            "}"
        )
    else:
        prompt = (
            "Evaluate this post:\n"
            f"{tweet_text}\n\n"
            "Is this written by a BUYER looking to hire an artist or video editor?\n"
            "Generate a punchy 3-line English outreach reply.\n"
            "IMPORTANT: Do NOT mention any specific studio name or personal name so it can be sent from any account. Strictly maximum 3 lines.\n"
            "Return JSON in this exact structure:\n"
            "{\n"
            '  "is_buyer": true/false,\n'
            '  "reason": "1 line explanation in Roman Urdu of what client needs",\n'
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

    return True, "Client looking for creative services.", "初めまして、制作可能ですのでぜひDMにてお気軽にご相談ください。"

def run_hunter():
    print("Starting Cloud Lead Hunter...")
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
            src = item["source"]
            encoded_q = urllib.parse.quote(q)
            
            if src == "yahoo":
                search_url = f"https://search.yahoo.co.jp/realtime/search?p={encoded_q}&ei=UTF-8"
            else:
                search_url = f"https://www.google.com/search?q={encoded_q}&tbs=qdr:d"

            print(f"Scanning [{idx+1}/{len(SEARCH_QUERIES)}]: {cat_name}")
            items_found = 0

            try:
                page.goto(search_url, timeout=30000, wait_until="networkidle")
                time.sleep(3)

                if src == "yahoo":
                    extracted = page.evaluate("""
                        () => {
                            const results = [];
                            const tweetCards = document.querySelectorAll('div[class*="Tweet_tweet"], div[class*="Tweet_body"], section article, ul li');
                            for (const card of tweetCards) {
                                const links = Array.from(card.querySelectorAll('a'));
                                for (const a of links) {
                                    const href = a.href || '';
                                    if ((href.includes('twitter.com/') || href.includes('x.com/')) && href.includes('/status/')) {
                                        results.push({ url: href, text: card.innerText || '' });
                                        break;
                                    }
                                }
                            }
                            return results;
                        }
                    """)
                else:
                    extracted = page.evaluate("""
                        () => {
                            const results = [];
                            const anchors = document.querySelectorAll('a[href*="facebook.com/groups/"]');
                            for (const a of anchors) {
                                let p = a.parentElement;
                                for (let i = 0; i < 4; i++) {
                                    if (p && p.innerText && p.innerText.length > 40) {
                                        results.push({ url: a.href, text: p.innerText });
                                        break;
                                    }
                                    if (p) p = p.parentElement;
                                }
                            }
                            return results;
                        }
                    """)

                unique_items = {}
                for t in extracted:
                    raw_url = t["url"]
                    clean_url = raw_url.replace("twitter.com", "x.com").split("?")[0]
                    item_id = clean_url.split("/")[-1]
                    if item_id and item_id not in unique_items and len(t["text"]) > 25:
                        unique_items[item_id] = {"url": clean_url, "text": t["text"]}

                items_found = len(unique_items)

                for item_id, info in list(unique_items.items())[:8]:
                    if item_id in seen:
                        continue

                    seen.add(item_id)
                    raw_text = info["text"]

                    lines = [l.strip() for l in raw_text.split("\n") if l.strip() and not l.startswith("http") and not l.startswith("ID:")]
                    cleaned_text = " ".join(lines[:4])

                    if len(cleaned_text) < 20:
                        continue

                    is_buyer, reason, pitch = evaluate_with_gemini(cleaned_text, lang)

                    if is_buyer:
                        found_leads.append({
                            "category": cat_name,
                            "link": info["url"],
                            "text": cleaned_text[:280],
                            "reason": reason,
                            "pitch": pitch,
                            "lang": lang
                        })

            except Exception as se:
                print(f"Scan error on {cat_name}: {se}")

            scanned_stats.append(f"• **Q{idx+1} ({cat_name[:15]}...)**: `{items_found} posts`")

        browser.close()

    save_seen(seen)

    for lead in found_leads:
        embed = {
            "title": f"🎯 NEW HIGH-INTENT BUYER FOUND! [{lead['category']}]",
            "url": lead["link"],
            "color": 3066993,
            "fields": [
                {
                    "name": "📝 Client Requirement",
                    "value": lead["text"] + "...",
                    "inline": False
                },
                {
                    "name": "🇵🇰 Client Requirement (Roman Urdu)",
                    "value": lead["reason"] or "Client ko foran artwork ya creative production chahiye.",
                    "inline": False
                },
                {
                    "name": "💬 Ready-to-Send Reply Pitch (Universal - Any Account)",
                    "value": f"```{lead['pitch']}```",
                    "inline": False
                },
                {
                    "name": "🔗 Post Link (Click to Open & Reply)",
                    "value": f"[Click Here to Open Client Post]({lead['link']})",
                    "inline": False
                }
            ],
            "footer": {
                "text": "24/7 Universal Lead Hunter"
            }
        }
        send_discord(embed=embed)
        time.sleep(1)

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
