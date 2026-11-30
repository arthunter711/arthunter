import os
import re
import json
import time
import random
import requests
import xml.etree.ElementTree as ET
from playwright.sync_api import sync_playwright

FB_WEBHOOK = os.getenv("FB_DISCORD_WEBHOOK")
GEMINI_KEY = os.getenv("GEMINI_KEY")
SEEN_FILE = "seen_fb_leads.json"

# Direct Reddit RSS Feeds (Zero Blocks, 100% Uptime on Cloud)
REDDIT_RSS_FEEDS = [
    ("https://www.reddit.com/r/CreatorServices/new/.rss", "🎬 Video Editing / YouTube Creators"),
    ("https://www.reddit.com/r/HungryArtists/new/.rss", "🎨 Art / Character Commissions"),
    ("https://www.reddit.com/r/artcommissions/new/.rss", "🎨 Anime / Digital Art (USD)"),
    ("https://www.reddit.com/r/forhire/new/.rss", "💻 Web Dev / Creative ForHire"),
    ("https://www.reddit.com/r/freelance_forhire/new/.rss", "💼 Freelance Hiring")
]

# Twitter English Live Searches for Content Creators & Buyers
TWITTER_CREATIVE_QUERIES = [
    ('https://search.yahoo.co.jp/realtime/search?p=%22need+a+video+editor%22+-RT', '🎬 Video Editor Hiring (Twitter)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22looking+for+a+video+editor%22+-RT', '🎬 Video Editor Needed (Twitter)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22looking+for+thumbnail+designer%22+-RT', '🖼️ Thumbnail Designer (Twitter)'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22looking+for+an+artist%22+commission+-RT', '🎨 Art Buyer (Twitter)')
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

def generate_ai_analysis(title, text):
    prompt = f"""
    You are an elite freelance dealmaker. Analyze this client hiring job post:
    Title: {title}
    Details: {text[:500]}

    Respond in EXACTLY this JSON format (no backticks):
    {{
        "category": "Video Editing / Web Design / Art / Thumbnail Design",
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

    # Fallback Pitch
    return {
        "category": "Creative Freelance Lead",
        "budget": "Negotiable / See Post",
        "urdu_summary": "Client ko urgent freelance creative kaam chahiye. Link open karke direct DM karein!",
        "pitch": f"Hello! I saw your post regarding '{title[:40]}' and would love to assist you.\nI have solid experience delivering fast, high-quality results tailored to your exact needs.\nLet me know your preferred timeline and budget so we can get started right away!"
    }

def send_discord(lead):
    if not FB_WEBHOOK:
        return

    color = 0xFF5722 if "Video" in lead['category'] else (0x00FF88 if "Web" in lead['category'] else 0x9B59B6)

    embed = {
        "title": f"🔥 NEW PAID CLIENT LEAD! [{lead['category']}]",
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

def scrape_reddit_rss(seen):
    found = 0
    # Custom App User Agent (Reddit never blocks this)
    headers = {"User-Agent": "android:com.freelancehunter.app:v2.1.0 (by /u/app_hunter)"}

    for rss_url, source_tag in REDDIT_RSS_FEEDS:
        try:
            print(f"[*] Fetching RSS: {source_tag}")
            resp = requests.get(rss_url, headers=headers, timeout=12)
            if resp.status_code != 200:
                continue

            root = ET.fromstring(resp.content)
            # Atom XML namespace
            ns = {'atom': 'http://www.w3.org/2005/Atom'}

            for entry in root.findall('atom:entry', ns):
                title_el = entry.find('atom:title', ns)
                link_el = entry.find('atom:link', ns)
                id_el = entry.find('atom:id', ns)
                content_el = entry.find('atom:content', ns)

                if title_el is None or link_el is None:
                    continue

                title = title_el.text or ""
                url = link_el.attrib.get('href', '')
                post_id = id_el.text if id_el is not None else url
                content_text = content_el.text if content_el is not None else ""

                # STRICT HIRING FILTER (Kill sellers & For Hire)
                is_for_hire = re.search(r'\[For\s*Hire\]|\[Artist\]|\[Editor\s*for\s*hire\]|\[Selling\]', title, re.IGNORECASE)
                is_hiring = re.search(r'\[Hiring\]|\[Paid\]|\[Buying\]|Looking to hire|Need an editor|Need a website|Need a developer|Need an artist|Hiring editor|Looking for editor|Need thumbnail', title, re.IGNORECASE)

                if is_for_hire or not is_hiring:
                    continue

                if post_id in seen:
                    continue

                clean_desc = re.sub(r'<[^>]+>', '', content_text)[:500]
                ai_data = generate_ai_analysis(title, clean_desc)

                lead = {
                    "title": title,
                    "budget": ai_data.get('budget', 'Negotiable / USD'),
                    "category": ai_data.get('category', source_tag),
                    "urdu_summary": ai_data.get('urdu_summary', 'Reddit par client ne hiring post lagayi hai.'),
                    "pitch": ai_data.get('pitch', ''),
                    "url": url,
                    "source": source_tag
                }

                seen.add(post_id)
                send_discord(lead)
                found += 1
                time.sleep(1)

        except Exception as e:
            print(f"[!] Error in {source_tag}: {e}")

    return found

def scrape_twitter_creative(seen):
    found = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
        context = browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36")
        page = context.new_page()

        for url, tag in TWITTER_CREATIVE_QUERIES:
            try:
                print(f"[*] Scanning Twitter English: {tag}")
                page.goto(url, timeout=35000, wait_until="domcontentloaded")
                time.sleep(3)

                raw_leads = page.evaluate('''() => {
                    const results = [];
                    const links = document.querySelectorAll('a[href*="/status/"]');
                    links.forEach(a => {
                        const href = a.href || '';
                        const m = href.match(/(?:twitter\.com|x\.com)\/([a-zA-Z0-9_]+)\/status\/(\d+)/);
                        if (m) {
                            const card = a.closest('article') || a.closest('li') || a.parentElement.parentElement.parentElement;
                            const text = card ? card.innerText : '';
                            results.push({ user: m[1], tweet_id: m[2], url: href, text: text });
                        }
                    });
                    return results;
                }''')

                for item in raw_leads:
                    try:
                        tweet_id = item['tweet_id']
                        user = item['user']
                        text = item['text']

                        if tweet_id in seen or len(text) < 20:
                            continue

                        # Filter self promo
                        if any(w in text.lower() for w in ["i am a video editor", "open for commissions", "hire me", "my rates", "portfolio"]):
                            continue

                        clean_text = re.sub(r'https?://\S+', '', text).strip()
                        ai_data = generate_ai_analysis(clean_text[:100], clean_text)

                        lead = {
                            "title": clean_text[:200],
                            "budget": ai_data.get('budget', 'Negotiable / USD'),
                            "category": ai_data.get('category', tag),
                            "urdu_summary": ai_data.get('urdu_summary', 'Twitter par creator ko freelancer chahiye.'),
                            "pitch": ai_data.get('pitch', ''),
                            "url": f"https://x.com/{user}/status/{tweet_id}",
                            "source": tag
                        }

                        seen.add(tweet_id)
                        send_discord(lead)
                        found += 1
                        time.sleep(1)

                    except Exception as e:
                        continue

            except Exception as e:
                print(f"[!] Error in Twitter Hunt: {e}")

        browser.close()
    return found

def main():
    seen = load_seen()
    total_found = 0

    print("🚀 Running Bulletproof Creative Lead Hunter (Reddit RSS + Twitter)...")
    total_found += scrape_reddit_rss(seen)
    total_found += scrape_twitter_creative(seen)

    save_seen(seen)

    if FB_WEBHOOK:
        status_embed = {
            "title": "⚡ GLOBAL CREATIVE SCAN COMPLETE",
            "description": f"Round Mukammal!\n\n**Total Qualified Paying Clients Found:** `{total_found}`\n\n🎬 Video Editors + 🖼️ Thumbnails + 🎨 Art Streams Active.",
            "color": 0x3498DB
        }
        try:
            requests.post(FB_WEBHOOK, json={"embeds": [status_embed]}, timeout=10)
        except:
            pass

if __name__ == "__main__":
    main()
