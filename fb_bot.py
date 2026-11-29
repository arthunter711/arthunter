import os
import re
import json
import time
import requests
from playwright.sync_api import sync_playwright

FB_WEBHOOK = os.getenv("FB_DISCORD_WEBHOOK")
GEMINI_KEY = os.getenv("GEMINI_KEY")
SEEN_FILE = "seen_fb_leads.json"

# High-Intent Hiring Sources on Old Reddit (Zero Block Rate via Chromium)
REDDIT_TARGETS = [
    ("https://old.reddit.com/r/CreatorServices/new/", "🎬 Video Editing / Content Creator"),
    ("https://old.reddit.com/r/forhire/new/", "💻 Web Dev / Design / Tech"),
    ("https://old.reddit.com/r/HungryArtists/new/", "🎨 Art / Character / Illustration"),
    ("https://old.reddit.com/r/artcommissions/new/", "🎨 Art Commissions (Global USD)")
]

# Yahoo Realtime Twitter Search for English Creative/Web Jobs (No Login Wall)
TWITTER_GLOBAL_QUERIES = [
    ('https://search.yahoo.co.jp/realtime/search?p=%22looking+for+video+editor%22+-RT', '🎬 Video Editor Needed (X/Twitter)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22need+a+video+editor%22+-RT', '🎬 Video Editor Hiring (X/Twitter)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22need+a+website%22+OR+%22looking+for+web+developer%22+-RT', '💻 Web Client (X/Twitter)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22looking+to+commission%22+artist+-RT', '🎨 Art Buyer (X/Twitter)')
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

def generate_ai_pitch(title, text):
    prompt = f"""
    You are an elite freelance agent. A client posted this hiring job:
    Title: {title}
    Details: {text[:500]}

    Respond in EXACTLY this JSON format (no backticks):
    {{
        "category": "Video Editing / Web Dev / Art / Design",
        "budget": "Extracted budget or Negotiable",
        "urdu_summary": "1-2 lines in Roman Urdu explaining what the client wants and how to close them.",
        "pitch": "A professional 3-line pitch in English. Mention fast turnaround and high quality. Keep it neutral and ready to send."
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
            print(f"[!] Gemini Error: {e}")

    return {
        "category": "Freelance Client Request",
        "budget": "Negotiable / See Post",
        "urdu_summary": "Client ko urgent freelancer chahiye. Foran English pitch bhej kar deal lock karein!",
        "pitch": f"Hello! I saw your post regarding '{title[:45]}' and would love to help you.\nI have solid experience delivering fast, high-quality work tailored to your exact needs.\nLet me know your timeline and budget so we can get started right away!"
    }

def send_discord(lead):
    if not FB_WEBHOOK:
        return

    color = 0xFF5722 if "Video" in lead['category'] else (0x00FF88 if "Web" in lead['category'] else 0x9B59B6)

    embed = {
        "title": f"🔥 NEW GLOBAL CLIENT LEAD! [{lead['category']}]",
        "url": lead['url'],
        "color": color,
        "fields": [
            {"name": "📌 Requirement / Title", "value": lead['title'][:250], "inline": False},
            {"name": "💰 Estimated Budget / Source", "value": f"**{lead['budget']}** | `{lead['source']}`", "inline": True},
            {"name": "💡 Client Needs (Roman Urdu)", "value": lead['urdu_summary'], "inline": False},
            {"name": "🎯 Ready-to-Send Outreach Pitch (English)", "value": f"```{lead['pitch']}```", "inline": False},
            {"name": "🔗 Direct Link to Message Client", "value": f"[Click Here to Message Client]({lead['url']})", "inline": False}
        ],
        "footer": {"text": "24/7 Global Lead Hunter • High Ticket Stream"}
    }

    try:
        requests.post(FB_WEBHOOK, json={"embeds": [embed]}, timeout=15)
        print(f"[+] Sent lead: {lead['title'][:50]}")
    except Exception as e:
        print(f"[!] Discord Error: {e}")

def scrape_old_reddit(page, seen):
    found = 0
    for url, source_tag in REDDIT_TARGETS:
        try:
            print(f"[*] Scanning Reddit: {source_tag}")
            page.goto(url, timeout=35000, wait_until="domcontentloaded")
            time.sleep(3)

            posts = page.query_selector_all('div.thing')
            print(f"[+] Found {len(posts)} posts on {source_tag}")

            for post in posts:
                try:
                    title_el = post.query_selector('a.title')
                    if not title_el:
                        continue
                    
                    title = title_el.inner_text().strip()
                    post_id = post.get_attribute('data-fullname') or title
                    
                    # STRICT HIRING FILTER (Ignore Sellers)
                    is_for_hire = re.search(r'\[For\s*Hire\]|\[Artist\]|\[Editor\s*for\s*hire\]|\[Selling\]', title, re.IGNORECASE)
                    is_hiring = re.search(r'\[Hiring\]|\[Paid\]|\[Buying\]|Looking to hire|Need an editor|Need a website|Need a developer|Need an artist', title, re.IGNORECASE)

                    flair_el = post.query_selector('span.linkflairlabel')
                    flair = flair_el.inner_text().strip() if flair_el else ""

                    if is_for_hire or (not is_hiring and "hiring" not in flair.lower()):
                        continue

                    if post_id in seen:
                        continue

                    post_link = title_el.get_attribute('href')
                    if post_link.startswith('/r/'):
                        post_link = f"https://reddit.com{post_link}"

                    ai_data = generate_ai_pitch(title, title)
                    lead = {
                        "title": title,
                        "budget": ai_data.get('budget', 'Negotiable / USD'),
                        "category": ai_data.get('category', source_tag),
                        "urdu_summary": ai_data.get('urdu_summary', 'Client ko urgent kaam chahiye.'),
                        "pitch": ai_data.get('pitch', ''),
                        "url": post_link,
                        "source": source_tag
                    }

                    seen.add(post_id)
                    send_discord(lead)
                    found += 1
                    time.sleep(1)

                except Exception as e:
                    continue

        except Exception as e:
            print(f"[!] Error scanning {source_tag}: {e}")

    return found

def scrape_twitter_global(page, seen):
    found = 0
    for url, source_tag in TWITTER_GLOBAL_QUERIES:
        try:
            print(f"[*] Scanning Twitter English: {source_tag}")
            page.goto(url, timeout=35000, wait_until="domcontentloaded")
            time.sleep(3)

            tweets = page.query_selector_all('div[class*="Tweet_body"]') or page.query_selector_all('article')
            print(f"[+] Found {len(tweets)} tweets in {source_tag}")

            for item in tweets:
                try:
                    text = item.inner_text().strip()
                    if len(text) < 20:
                        continue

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

                    # Filter out self-promo
                    if any(w in text.lower() for w in ["i am a video editor", "dm for orders", "open for commissions", "portfolio"]):
                        continue

                    clean_text = re.sub(r'https?://\S+', '', text).strip()
                    ai_data = generate_ai_pitch(clean_text[:100], clean_text)

                    lead = {
                        "title": clean_text[:200],
                        "budget": ai_data.get('budget', 'Negotiable / USD'),
                        "category": ai_data.get('category', source_tag),
                        "urdu_summary": ai_data.get('urdu_summary', 'Twitter par client ne post lagai hai. DM karein.'),
                        "pitch": ai_data.get('pitch', ''),
                        "url": f"https://x.com/{user}/status/{tweet_id}",
                        "source": source_tag
                    }

                    seen.add(tweet_id)
                    send_discord(lead)
                    found += 1
                    time.sleep(1)

                except Exception as e:
                    continue

        except Exception as e:
            print(f"[!] Error scanning {source_tag}: {e}")

    return found

def main():
    seen = load_seen()
    total_found = 0

    print("🚀 Launching Chromium Headless for Global Clients...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-setuid-sandbox'])
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        total_found += scrape_old_reddit(page, seen)
        total_found += scrape_twitter_global(page, seen)

        browser.close()

    save_seen(seen)

    if FB_WEBHOOK:
        status_embed = {
            "title": "⚡ GLOBAL MULTI-SKILL SCAN COMPLETE",
            "description": f"Round Mukammal!\n\n**Total Qualified Paying Clients Found:** `{total_found}`\n\n🎬 Video Editing + 💻 Web Dev + 🎨 Art Streams Active.",
            "color": 0x3498DB
        }
        try:
            requests.post(FB_WEBHOOK, json={"embeds": [status_embed]}, timeout=10)
        except:
            pass

if __name__ == "__main__":
    main()
