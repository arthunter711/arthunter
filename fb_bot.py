import os
import re
import json
import time
import requests
from playwright.sync_api import sync_playwright

DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK")
GEMINI_KEY = os.getenv("GEMINI_KEY")
SEEN_FILE = "seen_leads.json"

# High-Intent Japanese Buyer Queries
JP_QUERIES = [
    ('https://search.yahoo.co.jp/realtime/search?p=%22%E7%B5%B5%E5%B8%AB%E3%81%95%E3%82%93%E5%8B%9F%E9%9B%86%22+-%22%E5%8F%97%E4%BB%98%22+-%22%E5%8B%9F%E9%9B%86%E4%B8%AD%22', '絵師さん募集 (General Artist)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22%E3%82%A4%E3%83%A9%E3%82%B9%E3%83%88%E4%BE%9D%E9%08%BC%E3%81%97%E3%81%9F%E3%81%84%22+-%22%E5%8F%97%E4%BB%98%22', 'イラスト依頼したい (Want Art)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22%E3%82%A2%E3%82%A4%E3%82%B3%E3%83%B3%22+%22%E6%8F%8F%E3%81%84%E3%81%A6%E3%81%8F%E3%82%8C%E3%82%8B%E4%BA%BA%22', 'アイコン 描いてくれる人 (Icon Request)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22%E5%8B%95%E7%94%BB%E5%B8%AB%E3%81%95%E3%82%93%E5%8B%9F%E9%9B%86%22+OR+%22MV%E5%88%B6%E4%BD%9C%22+%22%E4%BE%9D%E9%A0%BC%22', '動画師/MV募集 (Video/MV Hiring)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22%E3%82%B5%E3%83%A0%E3%83%8D%22+%22%E4%BE%9D%E9%A0%BC%E3%81%97%E3%81%9F%E3%81%84%22', 'サムネ 依頼したい (Thumbnail Request)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22%E7%AB%8B%E3%81%A1%E7%B5%B5%22+%22%E4%BE%9D%E9%A0%BC%22+%22%E6%9C%89%E5%84%9F%22', '立ち絵 有償依頼 (Tachie Character Art)')
]

# Strict Seller Blacklist (Sirf bechne walon ko roko)
SELLER_KEYWORDS = [
    "ご依頼受付中", "依頼受付中", "料金表", "実績公開", "無償企画", "skeb.jp", "coconala.com", 
    "lit.link", "描かせていただきました", "お仕事募集中", "サンプル", "ポートフォリオ", "RTした人"
]

def load_seen():
    if os.path.exists(SEEN_FILE):
        try:
            with open(SEEN_FILE, 'r', encoding='utf-8') as f:
                return set(json.load(f))
        except:
            return set()
    return set()

def save_seen(seen_set):
    with open(SEEN_FILE, 'w', encoding='utf-8') as f:
        json.dump(list(seen_set), f, ensure_ascii=False, indent=2)

def is_seller(text):
    for kw in SELLER_KEYWORDS:
        if kw in text:
            return True
    return False

def generate_jp_pitch_and_urdu(tweet_text):
    prompt = f"""
    You are an elite Japanese creative agent. A client posted this hiring tweet:
    "{tweet_text}"

    Analyze the tweet and respond in STRICT JSON format (no markdown):
    {{
        "category": "Icon / MV / Character / Thumbnail / General Art",
        "urdu_summary": "1-2 lines in Roman Urdu explaining exactly what the client wants.",
        "japanese_pitch": "3-line polite Keigo pitch in Japanese. MUST start neutrally with '初めまして、イラスト・映像制作を行っております。' Mention high quality, quick delivery, and invite to DM."
    }}
    """
    if GEMINI_KEY:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_KEY}"
            resp = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=12)
            if resp.status_code == 200:
                raw = resp.json()['candidates'][0]['content']['parts'][0]['text']
                clean = re.sub(r'```json\s*|\s*```', '', raw).strip()
                return json.loads(clean)
        except Exception as e:
            print(f"[!] Gemini error: {e}")

    # Fallback Pitch
    return {
        "category": "Illustration / Creative Request",
        "urdu_summary": "Client ko urgent art/creative kaam chahiye. Foran pitch bhej kar DM me baat karein.",
        "japanese_pitch": "初めまして、イラスト・映像制作を行っております。\nご提示のイメージに寄り添い、クオリティの高い作品を迅速にお届け可能です。\nぜひ詳細やご希望についてDMにてお聞かせいただけますと幸いです。"
    }

def send_discord(lead):
    if not DISCORD_WEBHOOK:
        print("[!] No DISCORD_WEBHOOK found.")
        return

    embed = {
        "title": f"🇯🇵 NEW JAPAN CLIENT LEAD! [{lead['category']}]",
        "url": lead['url'],
        "color": 0xFF1493,
        "fields": [
            {"name": "👤 Client Handle", "value": f"**@{lead['user']}**", "inline": True},
            {"name": "📌 Category", "value": lead['category'], "inline": True},
            {"name": "📝 Original Tweet", "value": lead['text'][:300], "inline": False},
            {"name": "💡 Client Requirement (Roman Urdu)", "value": lead['urdu_summary'], "inline": False},
            {"name": "🎯 Ready-to-Send Outreach Pitch (Japanese)", "value": f"```{lead['japanese_pitch']}```", "inline": False},
            {"name": "🔗 Direct Link", "value": f"[Open Tweet on X/Twitter]({lead['url']})", "inline": False}
        ],
        "footer": {"text": "24/7 Japan Art Hunter • 100% Advance JPY Hunter"}
    }

    try:
        requests.post(DISCORD_WEBHOOK, json={"embeds": [embed]}, timeout=15)
        print(f"[+] Sent lead: @{lead['user']}")
    except Exception as e:
        print(f"[!] Webhook error: {e}")

def scrape_yahoo_japan(seen):
    found_count = 0

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-setuid-sandbox'])
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            locale="ja-JP"
        )
        page = context.new_page()

        for url, tag in JP_QUERIES:
            try:
                print(f"[*] Scanning {tag}...")
                page.goto(url, timeout=35000, wait_until="domcontentloaded")
                time.sleep(3)

                tweets = page.query_selector_all('div[class*="Tweet_body"]') or page.query_selector_all('article')
                if not tweets:
                    tweets = page.query_selector_all('section')

                print(f"[+] Found {len(tweets)} raw items in {tag}")

                for item in tweets:
                    try:
                        text = item.inner_text().strip()
                        if len(text) < 15 or is_seller(text):
                            continue

                        # Extract Twitter handle or Link
                        link_el = item.query_selector('a[href*="twitter.com"], a[href*="x.com"]')
                        if not link_el:
                            continue
                        
                        href = link_el.get_attribute('href')
                        match = re.search(r'(?:twitter\.com|x\.com)/([a-zA-Z0-9_]+)/status/(\d+)', href)
                        
                        if not match:
                            continue

                        user = match.group(1)
                        tweet_id = match.group(2)

                        if tweet_id in seen:
                            continue

                        # Clean Text (remove handle and date)
                        clean_text = re.sub(r'https?://\S+', '', text).strip()

                        ai_data = generate_jp_pitch_and_urdu(clean_text)
                        
                        lead = {
                            "user": user,
                            "tweet_id": tweet_id,
                            "text": clean_text,
                            "url": f"https://x.com/{user}/status/{tweet_id}",
                            "category": ai_data.get("category", tag),
                            "urdu_summary": ai_data.get("urdu_summary", "Client ko creative kaam chahiye."),
                            "japanese_pitch": ai_data.get("japanese_pitch", "")
                        }

                        seen.add(tweet_id)
                        send_discord(lead)
                        found_count += 1
                        time.sleep(1)

                    except Exception as e:
                        continue

            except Exception as e:
                print(f"[!] Error scanning {tag}: {e}")

        browser.close()

    return found_count

def main():
    seen = load_seen()
    print("🚀 Running 24/7 Japan Lead Hunter...")
    
    total = scrape_yahoo_japan(seen)
    save_seen(seen)

    if DISCORD_WEBHOOK:
        status_embed = {
            "title": "⚡ JAPAN SCAN COMPLETE (High Precision)",
            "description": f"Round Mukammal!\n\n**Total Qualified Japanese Buyers Found:** `{total}`\n\nAgla scan 15 minute baad khud hoga.",
            "color": 0x3498DB
        }
        try:
            requests.post(DISCORD_WEBHOOK, json={"embeds": [status_embed]}, timeout=10)
        except:
            pass

if __name__ == "__main__":
    main()
