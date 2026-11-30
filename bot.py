import os
import re
import json
import time
import requests
from playwright.sync_api import sync_playwright

DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK")
GEMINI_KEY = os.getenv("GEMINI_KEY")
SEEN_FILE = "seen_leads.json"

# High-Intent Japanese Buyer Searches on Yahoo Realtime
JP_QUERIES = [
    ('https://search.yahoo.co.jp/realtime/search?p=%22%E7%B5%B5%E5%B8%AB%E3%81%95%E3%82%93%E5%8B%9F%E9%9B%86%22', '絵師さん募集 (Looking for Artist)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22%E3%82%A4%E3%83%A9%E3%82%B9%E3%83%88%E4%BE%9D%E9%A0%BC%22+%E6%9C%89%E5%84%9F', 'イラスト依頼 有償 (Paid Art Commission)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22%E3%82%A2%E3%82%A4%E3%82%B3%E3%83%B3%E4%BE%9D%E9%A0%BC%22', 'アイコン依頼 (Icon Commission)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22%E5%8B%95%E7%94%BB%E5%B8%AB%E3%81%95%E3%82%93%E5%8B%9F%E9%9B%86%22+OR+%22%E5%8B%95%E7%94%BB%E4%BE%9D%E9%A0%BC%22', '動画師募集 (Video/MV Creator Wanted)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22%E3%82%B5%E3%83%A0%E3%83%8D%E4%BE%9D%E9%A0%BC%22', 'サムネ依頼 (Thumbnail Commission)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22MV%E5%88%B6%E4%BD%9C%22+%E4%BE%9D%E9%A0%BC', 'MV制作依頼 (Music Video Hiring)')
]

# Strict Seller-Only Blacklist (Sirf jo artist apna bech rahe hain)
STRICT_SELLER_PATTERNS = [
    r"描かせていただきました",
    r"無償企画",
    r"プレゼント企画",
    r"RTした人の中から",
    r"skeb\.jp/@",
    r"coconala\.com",
    r"lit\.link",
    r"ポートフォリオ公開",
    r"実績紹介"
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

def is_seller_post(text):
    for pattern in STRICT_SELLER_PATTERNS:
        if re.search(pattern, text):
            return True
    return False

def generate_jp_pitch_and_urdu(tweet_text):
    prompt = f"""
    You are an elite Japanese creative agent. A client posted this hiring tweet:
    "{tweet_text}"

    Analyze the tweet and respond in STRICT JSON format (no markdown):
    {{
        "category": "Icon / MV / Character / Thumbnail / Video / Art",
        "urdu_summary": "1-2 lines in Roman Urdu explaining exactly what the client wants.",
        "japanese_pitch": "3-line polite Keigo pitch in Japanese. MUST start neutrally with '初めまして、イラスト・映像制作を行っております。' Mention high quality, fast delivery, and ask them to discuss details in DM."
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

    # Fallback Neutral Pitch
    return {
        "category": "Creative Request",
        "urdu_summary": "Client ko urgent creative kaam chahiye. Foran pitch bhej kar DM me baat karein.",
        "japanese_pitch": "初めまして、イラスト・映像制作を行っております。\nご提示のイメージに寄り添い、クオリティの高い作品を迅速にお届け可能です。\nぜひ詳細やご希望についてDMにてお聞かせいただけますと幸いです。"
    }

def send_discord(lead):
    if not DISCORD_WEBHOOK:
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
        "footer": {"text": "24/7 Japan Lead Hunter • 100% Advance JPY Hunter"}
    }

    try:
        requests.post(DISCORD_WEBHOOK, json={"embeds": [embed]}, timeout=15)
        print(f"[+] Sent lead: @{lead['user']}")
    except Exception as e:
        print(f"[!] Webhook error: {e}")

def scrape_yahoo_japan(seen):
    found_count = 0

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage']
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
            locale="ja-JP"
        )
        page = context.new_page()

        for url, tag in JP_QUERIES:
            try:
                print(f"[*] Scanning {tag}...")
                page.goto(url, timeout=35000, wait_until="domcontentloaded")
                time.sleep(4)

                # JS INJECTION: Har tweet ka direct link aur container text nikaalo bina kisi failure ke
                raw_leads = page.evaluate('''() => {
                    const results = [];
                    const links = document.querySelectorAll('a[href*="/status/"]');
                    links.forEach(a => {
                        const href = a.href || '';
                        const m = href.match(/(?:twitter\.com|x\.com)\/([a-zA-Z0-9_]+)\/status\/(\d+)/);
                        if (m) {
                            const user = m[1];
                            const tweetId = m[2];
                            // Ancestor card dhoondo jo poore tweet ka text rakhta ho
                            const card = a.closest('article') || a.closest('li') || a.closest('div[class*="Tweet_tweet"]') || a.parentElement.parentElement.parentElement;
                            const text = card ? card.innerText : '';
                            results.push({ user: user, tweet_id: tweetId, url: href, text: text });
                        }
                    });
                    return results;
                }''')

                print(f"[+] Found {len(raw_leads)} raw items in {tag}")

                for item in raw_leads:
                    try:
                        tweet_id = item['tweet_id']
                        user = item['user']
                        text = item['text']

                        if tweet_id in seen or len(text) < 15:
                            continue

                        # Agar artist apna bech raha hai toh skip karo
                        if is_seller_post(text):
                            continue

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
    print("🚀 Running 24/7 Japan Lead Hunter V4...")

    total = scrape_yahoo_japan(seen)
    save_seen(seen)

    if DISCORD_WEBHOOK:
        status_embed = {
            "title": "⚡ JAPAN SCAN COMPLETE (V4 Bulletproof)",
            "description": f"Round Mukammal!\n\n**Total Qualified Japanese Buyers Found:** `{total}`\n\nAgla scan 15 minute baad khud hoga.",
            "color": 0x3498DB
        }
        try:
            requests.post(DISCORD_WEBHOOK, json={"embeds": [status_embed]}, timeout=10)
        except:
            pass

if __name__ == "__main__":
    main()
