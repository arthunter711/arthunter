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

# 10 High-Velocity Japan & US Buyer Streams
SEARCH_QUERIES = [
    # 🇯🇵 JAPANESE BUYER MAGNETS (JPY)
    {"category": "🎨 Japan Artist Search (絵師様探してます)", "query": "絵師様探してます OR 絵師探してます -受付中 -お仕事募集中 -無償 -filter:replies", "lang": "ja"},
    {"category": "🖼️ Japan Icon Commission (アイコン依頼)", "query": "アイコン 依頼 募集 -受付中 -お仕事募集中 -無償 -filter:replies", "lang": "ja"},
    {"category": "📺 Japan Thumbnail (サムネ依頼)", "query": "サムネ 依頼 募集 OR サムネイル 募集 -受付中 -お仕事募集中 -filter:replies", "lang": "ja"},
    {"category": "🌟 Japan Character / Tachi-e (立ち絵募集)", "query": "立ち絵 募集 OR キャラデザ 募集 -受付中 -お仕事募集中 -無償 -filter:replies", "lang": "ja"},
    {"category": "💼 Japan Full Art (一枚絵 依頼)", "query": "一枚絵 依頼 募集 -受付中 -お仕事募集中 -無償 -filter:replies", "lang": "ja"},
    {"category": "🎬 Japan MV & Video (動画師・MV制作)", "query": "動画師 募集 OR MV制作 募集 -受付中 -お仕事募集中 -filter:replies", "lang": "ja"},
    {"category": "🎭 Japan Live2D (Live2D依頼)", "query": "Live2D 依頼 募集 -受付中 -お仕事募集中 -filter:replies", "lang": "ja"},
    {"category": "🚨 Japan Urgent Commissions (急募 イラスト)", "query": "急募 イラスト OR 急募 絵師 -受付中 -お仕事募集中 -filter:replies", "lang": "ja"}
]

# US Reddit Hubs (Bypass headers)
REDDIT_HUBS = [
    {"category": "🇺🇸 US Paying Buyers (r/HungryArtists)", "sub": "HungryArtists"},
    {"category": "🇺🇸 US Art Commissions (r/artcommissions)", "sub": "artcommissions"}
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
    banned = [
        "返信先:", "返信先：", "受付中", "ご依頼受付", "お仕事募集中", "お仕事募集",
        "依頼募集中", "#依頼募集中", "依頼を募集", "依頼募集します", "ご依頼dm",
        "描かせていただきました", "制作させていただきました", "お手伝いさせていただきました",
        "ご依頼ありがとうございました", "料金表", "無償企画", "無償イラスト",
        "リットリンク", "lit.link", "skeb.jp", "coconala.com/services",
        "open for commission", "commissions open", "for hire", "[for hire]"
    ]
    if any(b in tweet_text.lower() for b in banned):
        return False, "", ""

    # Tailored Fallbacks
    if lang == "ja":
        default_pitch = (
            "初めまして、イラスト・映像制作を行っております。\n"
            "ご提示の条件や世界観に合わせて高品質な作品を迅速に対応可能です。\n"
            "詳細やお見積もりについて、ぜひDMにてお気軽にご相談いただけますと幸いです。"
        )
        default_reason = "Japan client ko creative artwork ya video production chahiye."
        buyer_phrases = ["探してます", "探しています", "描いてくださる方", "作ってくださる方", "お願いしたい", "依頼したい", "急募", "募集"]
    else:
        default_pitch = (
            "Hello! I saw your post looking for an artist/creator.\n"
            "I specialize in high-quality anime illustration, character art, and video production with fast delivery.\n"
            "Feel free to check my portfolio or DM me to discuss your ideas and budget!"
        )
        default_reason = "US Client actively seeking creative artist or video creator."
        buyer_phrases = ["looking for", "hiring", "[hiring]", "wtb", "commission", "need an artist"]

    if not GEMINI_KEY:
        is_buyer = any(k in tweet_text.lower() for k in buyer_phrases)
        return is_buyer, default_reason, default_pitch

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_KEY}"
    
    if lang == "ja":
        prompt = (
            f"TWEET:\n{tweet_text}\n\n"
            "Is this a BUYER wanting to hire an artist/video editor? Reject if artist selling.\n"
            "Write a SPECIFIC 3-to-4 line Japanese Studio Keigo outreach reply that references the exact item they need (e.g. icon, thumbnail, budget, character).\n"
            "CRITICAL: Keep it neutral (no personal/studio names, start with 初めまして). Max 4 lines.\n"
            "Return JSON: {\"is_buyer\": true/false, \"reason\": \"1 line Roman Urdu meaning & budget\", \"pitch\": \"3-4 lines in Japanese\"}"
        )
    else:
        prompt = (
            f"POST:\n{tweet_text}\n\n"
            "Is this a BUYER wanting to commission art/video? Reject if artist selling.\n"
            "Write a punchy 3-line English outreach reply tailored to their project.\n"
            "CRITICAL: No personal names. Max 3 lines.\n"
            "Return JSON: {\"is_buyer\": true/false, \"reason\": \"1 line Roman Urdu meaning & budget\", \"pitch\": \"3 lines in English\"}"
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

    is_buyer = any(k in tweet_text.lower() for k in buyer_phrases)
    return is_buyer, default_reason, default_pitch

def run_hunter():
    print("Starting Flood Lead Hunter...")
    seen = load_seen()
    found_leads = []
    scanned_stats = []

    # 1. SCAN DIRECT US BUYER FEEDS (Reddit Hiring)
    reddit_headers = {"User-Agent": "android:com.artlead.hunter:v2.0 (by /u/CreativeLeadBot)"}
    for hub in REDDIT_HUBS:
        cat_name = hub["category"]
        sub = hub["sub"]
        url = f"https://www.reddit.com/r/{sub}/new.json?limit=25"
        hiring_count = 0
        try:
            res = requests.get(url, headers=reddit_headers, timeout=10)
            if res.status_code == 200:
                posts = res.json().get("data", {}).get("children", [])
                for p in posts:
                    pdata = p.get("data", {})
                    title = pdata.get("title", "")
                    body = pdata.get("selftext", "")
                    post_id = pdata.get("id", "")
                    permalink = f"https://www.reddit.com{pdata.get('permalink', '')}"
                    full_text = f"{title}\n{body}"

                    if "[hiring]" in title.lower() or "[wtb]" in title.lower() or "looking for artist" in title.lower():
                        if post_id in seen:
                            continue
                        seen.add(post_id)
                        hiring_count += 1

                        is_buyer, reason, pitch = evaluate_with_gemini(full_text, "en")
                        if is_buyer:
                            found_leads.append({
                                "category": cat_name,
                                "link": permalink,
                                "text": full_text[:280],
                                "reason": reason,
                                "pitch": pitch,
                                "lang": "en"
                            })
        except Exception as re:
            print(f"Reddit error on {sub}: {re}")

        scanned_stats.append(f"• **{cat_name[:18]}**: `{hiring_count} buyers`")

    # 2. SCAN HIGH-VOLUME JAPANESE YAHOO REALTIME FEEDS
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
            
            search_url = f"https://search.yahoo.co.jp/realtime/search?p={encoded_q}&ei=UTF-8"
            print(f"Scanning [{idx+1}/{len(SEARCH_QUERIES)}]: {cat_name}")
            items_found = 0

            try:
                page.goto(search_url, timeout=30000, wait_until="networkidle")
                time.sleep(2.5)

                extracted = page.evaluate("""
                    () => {
                        const results = [];
                        const cards = document.querySelectorAll('div[class*="Tweet_tweet"], div[class*="Tweet_body"], section article, ul li');
                        for (const card of cards) {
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

                unique_items = {}
                for t in extracted:
                    raw_url = t["url"]
                    clean_url = raw_url.replace("twitter.com", "x.com").split("?")[0]
                    item_id = clean_url.split("/")[-1]
                    if item_id and item_id not in unique_items and len(t["text"]) > 20:
                        unique_items[item_id] = {"url": clean_url, "text": t["text"]}

                items_found = len(unique_items)

                for item_id, info in list(unique_items.items())[:10]:
                    if item_id in seen:
                        continue

                    seen.add(item_id)
                    raw_text = info["text"]

                    lines = [l.strip() for l in raw_text.split("\n") if l.strip() and not l.startswith("http") and not l.startswith("ID:")]
                    cleaned_text = " ".join(lines[:4])

                    if len(cleaned_text) < 18 or cleaned_text.startswith("返信先") or "絵師募集ツイートから" in cleaned_text:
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

    # 3. SEND ALERTS TO DISCORD
    for lead in found_leads:
        flag = "🇯🇵" if lead["lang"] == "ja" else "🇺🇸"
        pitch_header = "💬 Ready-to-Send Japanese Pitch (Copy-Paste)" if lead["lang"] == "ja" else "💬 Ready-to-Send English Pitch (Copy-Paste)"
        embed = {
            "title": f"{flag} NEW HIGH-INTENT BUYER FOUND! [{lead['category']}]",
            "url": lead["link"],
            "color": 3066993 if lead["lang"] == "ja" else 3447003,
            "fields": [
                {
                    "name": "📝 Client Requirement",
                    "value": lead["text"] + "...",
                    "inline": False
                },
                {
                    "name": "🇵🇰 Client Kya Maang Raha Hai? (Roman Urdu)",
                    "value": lead["reason"] or "Client ko foran artwork ya creative production chahiye.",
                    "inline": False
                },
                {
                    "name": pitch_header,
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
                "text": "24/7 Precision Flood Hunter"
            }
        }
        send_discord(embed=embed)
        time.sleep(1)

    summary_embed = {
        "title": "⚡ FLOOD SCAN COMPLETE (24/7 Report)",
        "description": "Round Mukammal!\n\n**Categories Scanned:**\n" + "\n".join(scanned_stats) + f"\n\n**Total Qualified Buyers:** `{len(found_leads)}`",
        "color": 3447003 if len(found_leads) > 0 else 10070732,
        "footer": {
            "text": "Agla scan 15 minute baad khud hoga."
        }
    }
    send_discord(embed=summary_embed)
    print("Scan round completed.")

if __name__ == "__main__":
    run_hunter()
