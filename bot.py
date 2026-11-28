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
    # 🇯🇵 JAPANESE BUYERS (JPY)
    {"category": "🎨 Japan Art (絵師募集)", "query": "絵師募集 -受付中 -お仕事募集中 -無償企画 -無償依頼 -依頼募集中 -filter:replies", "lang": "ja"},
    {"category": "💼 Japan Commission (イラスト依頼)", "query": "イラスト 依頼 募集 -受付中 -お仕事募集中 -無償企画 -依頼募集中 -filter:replies", "lang": "ja"},
    {"category": "🎬 Japan MV & Video (動画師・MV制作)", "query": "動画師 募集 OR MV制作 募集 -受付中 -お仕事募集中 -依頼募集中 -filter:replies", "lang": "ja"},
    {"category": "🌟 Japan VTuber (立ち絵依頼)", "query": "VTuber 立ち絵 募集 -受付中 -お仕事募集中 -無償企画 -依頼募集中 -filter:replies", "lang": "ja"},
    {"category": "🎭 Japan Live2D (Live2D依頼)", "query": "Live2D 依頼 募集 -受付中 -お仕事募集中 -依頼募集中 -filter:replies", "lang": "ja"},
    
    # 🇺🇸 US / WESTERN BUYERS (USD $)
    {"category": "🇺🇸 US VTuber Commission", "query": "looking for vtuber artist commission", "lang": "en"},
    {"category": "🇺🇸 US Art Commission (WTB)", "query": "looking to commission artist anime", "lang": "en"},
    {"category": "🇺🇸 US MV & Video Commission", "query": "looking for mv artist commission OR looking for video editor", "lang": "en"}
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
    # Reject artist promos, showcase posts, replies, and price lists
    banned_keywords = [
        # Competitor replies
        "返信先:", "返信先：", "絵師募集ツイートから連絡失礼します",
        # Artists selling services
        "受付中", "ご依頼受付", "お仕事募集中", "お仕事募集", "依頼募集中", "#依頼募集中",
        "依頼を募集", "依頼募集します", "依頼募集させて", "ご依頼dm", "ご依頼はdm", "dmからお願いします",
        # Artists showcasing completed work or price tables (NOT buyers)
        "描かせていただきました", "制作させていただきました", "お手伝いさせていただきました",
        "ご依頼ありがとうございました", "ありがとうございました！", "実績公開", "料金表", "お品書き",
        "skeb募集中", "作成しました",
        # Free art spammers
        "無償企画", "無償イラスト", "無償で", "参加方法：", "当選人数",
        # Outside links
        "リットリンク", "lit.link", "skeb.jp", "coconala.com/services",
        # English selling bans
        "commission open", "commissions open", "emergency commission", "[for hire]",
        "for hire", "opening commission", "portfolio showcase", "dm for prices"
    ]
    if any(b in tweet_text.lower() for b in banned_keywords):
        return False, "", ""

    # Set language-specific defaults
    if lang == "ja":
        default_pitch = (
            "初めまして、イラスト・映像制作を行っております。\n"
            "ご提示の条件・世界観に合わせて高品質な作品を迅速に対応可能です。\n"
            "詳細やお見積もりについて、ぜひDMにてお気軽にご相談いただけますと幸いです。"
        )
        default_reason = "Japan client ko creative artwork ya video production chahiye."
        buyer_phrases = ["描いてくださる方", "作ってくださる方", "描いていただける", "探しています", "探してます", "お願いしたい", "依頼したい", "【急募】", "依頼先募集"]
    else:
        default_pitch = (
            "Hello! I'd love to help you with this project.\n"
            "I specialize in high-quality anime illustration with fast delivery.\n"
            "Feel free to check my portfolio or DM me to discuss details!"
        )
        default_reason = "US/Global Client needs artwork or video creative production."
        buyer_phrases = ["looking for", "hiring", "looking to commission", "wtb", "need an artist", "budget"]

    if not GEMINI_KEY:
        is_buyer = any(k in tweet_text.lower() for k in buyer_phrases)
        return is_buyer, default_reason, default_pitch

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_KEY}"
    
    if lang == "ja":
        prompt = (
            "Evaluate this Japanese tweet:\n"
            f"{tweet_text}\n\n"
            "Is this written by a PAYING BUYER/CLIENT looking to hire an artist, MV editor, or Live2D creator?\n"
            "Strictly REJECT if it is an artist advertising services or showcasing completed work.\n"
            "Generate a polite 3-to-4 line Japanese Studio Keigo outreach reply.\n"
            "CRITICAL: The reply MUST BE IN JAPANESE. Do NOT include any artist name or studio name (neutral Keigo). Max 4 lines.\n"
            "Return JSON:\n"
            "{\n"
            '  "is_buyer": true/false,\n'
            '  "reason": "1 line explanation in Roman Urdu of what client needs",\n'
            '  "pitch": "A polite 3-to-4 line neutral Japanese Keigo reply in JAPANESE. Max 4 lines. No names."\n'
            "}"
        )
    else:
        prompt = (
            "Evaluate this English tweet:\n"
            f"{tweet_text}\n\n"
            "Is this written by a PAYING BUYER looking to hire/commission an artist or video editor?\n"
            "Strictly REJECT if it is an artist promoting their own commissions or selling art.\n"
            "Generate a punchy, professional 3-line English outreach reply.\n"
            "CRITICAL: The reply MUST BE IN ENGLISH. Do NOT include any personal or studio name. Max 3 lines.\n"
            "Return JSON:\n"
            "{\n"
            '  "is_buyer": true/false,\n'
            '  "reason": "1 line explanation in Roman Urdu of what client needs and budget if mentioned",\n'
            '  "pitch": "A punchy 3-line neutral English pitch in ENGLISH. Max 3 lines. No names."\n'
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

    is_buyer = any(k in tweet_text.lower() for k in buyer_phrases)
    return is_buyer, default_reason, default_pitch

def run_hunter():
    print("Starting Precision Lead Hunter...")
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
            
            search_url = f"https://search.yahoo.co.jp/realtime/search?p={encoded_q}&ei=UTF-8"

            print(f"Scanning [{idx+1}/{len(SEARCH_QUERIES)}]: {cat_name}")
            items_found = 0

            try:
                page.goto(search_url, timeout=30000, wait_until="networkidle")
                time.sleep(3)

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

                    if cleaned_text.startswith("返信先") or "絵師募集ツイートから" in cleaned_text:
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
                "text": "24/7 Precision Lead Hunter"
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
