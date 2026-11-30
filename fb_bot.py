import os
import re
import json
import time
import random
import requests
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus, unquote
from html import unescape

FB_WEBHOOK = os.getenv("FB_DISCORD_WEBHOOK")
GEMINI_KEY = os.getenv("GEMINI_KEY")
SEEN_FILE = "seen_fb_leads.json"

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko)",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko)"
]

# Targeted Public Facebook Groups Queries (High Buyer Activity)
FB_GROUP_QUERIES = [
    # 🎬 VIDEO EDITING & CREATORS
    'site:facebook.com/groups "looking for a video editor" OR "need a video editor"',
    'site:facebook.com/groups "hiring video editor" OR "looking for reels editor"',
    'site:facebook.com/groups "looking for youtube editor" "budget"',
    # 🖼️ THUMBNAILS & GRAPHICS
    'site:facebook.com/groups "need a thumbnail designer" OR "looking for thumbnail artist"',
    'site:facebook.com/groups "looking for graphic designer" "budget" OR "paid"',
    # 💻 WEB DEV & SHOPIFY
    'site:facebook.com/groups "need a website" OR "looking for web developer"',
    'site:facebook.com/groups "need a shopify expert" OR "need wordpress developer"',
    # 🎨 ART & ILLUSTRATION
    'site:facebook.com/groups "looking for an artist" "commission" OR "budget"',
    'site:facebook.com/groups "hiring illustrator" OR "need 2d artist"'
]

# Reddit High-Ticket Hiring Streams (RSS Feeds)
REDDIT_STREAMS = [
    ("https://www.reddit.com/r/CreatorServices/new/.rss", "🎬 Video Editing / YouTube Creators"),
    ("https://www.reddit.com/r/HungryArtists/new/.rss", "🎨 Art / Character Commissions"),
    ("https://www.reddit.com/r/artcommissions/new/.rss", "🎨 Anime / Digital Art (USD)"),
    ("https://www.reddit.com/r/forhire/new/.rss", "💻 Web Dev / Creative ForHire")
]

# Junk & Tool Spam Filter (No AI tool promos, no bot showcases)
JUNK_FILTER = [
    r"grok bot", r"chatgpt made", r"ai generated", r"my portfolio", r"i am a video editor", 
    r"dm for orders", r"open for commission", r"hire me", r"my rates", r"selling", r"check out my reel"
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

def is_junk_post(text):
    lower = text.lower()
    for pattern in JUNK_FILTER:
        if re.search(pattern, lower):
            return True
    return False

def generate_ai_analysis(title, text):
    prompt = f"""
    You are an elite freelance dealmaker. Analyze this client hiring job post:
    Title: {title}
    Details: {text[:500]}

    Respond in EXACTLY this JSON format (no markdown):
    {{
        "category": "Video Editing / Web Dev / Art / Thumbnail Design",
        "budget": "Extracted budget or Negotiable",
        "urdu_summary": "1-2 lines in Roman Urdu explaining what the client wants and how to message them.",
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
        "category": "Creative Freelance Lead",
        "budget": "Negotiable / See Post",
        "urdu_summary": "Client ko urgent creative/freelance kaam chahiye. Link open karke direct DM karein!",
        "pitch": f"Hello! I saw your post regarding '{title[:40]}' and would love to assist you.\nI have solid experience delivering fast, high-quality results tailored to your exact needs.\nLet me know your preferred timeline and budget so we can get started right away!"
    }

def send_discord(lead):
    if not FB_WEBHOOK:
        return

    # Color codes for visual clarity
    color = 0x1877F2 if "Facebook" in lead['source'] else (0xFF5722 if "Video" in lead['category'] else 0x00FF88)

    embed = {
        "title": f"🔥 NEW CLIENT LEAD! [{lead['category']}]",
        "url": lead['url'],
        "color": color,
        "fields": [
            {"name": "📌 Requirement / Post", "value": lead['title'][:250], "inline": False},
            {"name": "💰 Budget / Platform", "value": f"**{lead['budget']}** | `{lead['source']}`", "inline": True},
            {"name": "💡 Client Needs (Roman Urdu)", "value": lead['urdu_summary'], "inline": False},
            {"name": "🎯 Ready-to-Send Outreach Pitch (English)", "value": f"```{lead['pitch']}```", "inline": False},
            {"name": "🔗 Direct Link to Message Client", "value": f"[Open Post / Group to DM Client]({lead['url']})", "inline": False}
        ],
        "footer": {"text": "24/7 Facebook Groups & Global Lead Hunter"}
    }

    try:
        requests.post(FB_WEBHOOK, json={"embeds": [embed]}, timeout=15)
        print(f"[+] Sent lead: {lead['title'][:50]}")
    except Exception as e:
        print(f"[!] Discord Error: {e}")

def scrape_facebook_groups(seen):
    found = 0
    # Har round me 2 alag Facebook queries search karein
    queries = random.sample(FB_GROUP_QUERIES, 2)

    for q in queries:
        try:
            print(f"[*] Hunting Facebook Groups: {q[:45]}...")
            url = f"https://html.duckduckgo.com/html/?q={quote_plus(q)}"
            headers = {"User-Agent": random.choice(USER_AGENTS)}
            resp = requests.get(url, headers=headers, timeout=15)

            if resp.status_code != 200:
                continue

            matches = re.findall(r'<a class="result__url" href="([^"]+)".*?<a class="result__snippet[^>]*>(.*?)</a>', resp.text, re.DOTALL)
            print(f"[+] Found {len(matches)} FB Group candidates")

            for raw_link, raw_snippet in matches:
                clean_link = unescape(raw_link).strip()
                if "uddg=" in clean_link:
                    clean_link = re.search(r'uddg=([^&]+)', clean_link).group(1)
                    clean_link = unquote(clean_link)

                # Sirf Facebook Groups ke direct links accept karo
                if "facebook.com/groups/" not in clean_link:
                    continue

                snippet_text = re.sub(r'<[^>]+>', '', raw_snippet).strip()
                if len(snippet_text) < 30 or is_junk_post(snippet_text):
                    continue

                post_hash = str(hash(clean_link + snippet_text[:30]))
                if post_hash in seen:
                    continue

                # Category determine karo
                cat = "Video Editing" if any(w in snippet_text.lower() for w in ["video", "editor", "reels", "shorts"]) else (
                    "Web Development" if any(w in snippet_text.lower() for w in ["website", "developer", "shopify", "wordpress"]) else (
                        "Thumbnail Design" if "thumbnail" in snippet_text.lower() else "Art & Commission"
                    )
                )

                ai_data = generate_ai_analysis(f"Facebook Group: {cat} Request", snippet_text)

                lead = {
                    "title": snippet_text[:200],
                    "budget": ai_data.get('budget', 'Negotiable / USD'),
                    "category": f"👥 Facebook Group: {cat}",
                    "urdu_summary": ai_data.get('urdu_summary', 'Facebook Group me client ne hiring post daali hai. Link open karke client ko foran DM ya comment karein.'),
                    "pitch": ai_data.get('pitch', ''),
                    "url": clean_link,
                    "source": "Facebook Public Groups"
                }

                seen.add(post_hash)
                send_discord(lead)
                found += 1
                time.sleep(1)

        except Exception as e:
            print(f"[!] Error in Facebook scraping: {e}")

    return found

def scrape_reddit_rss(seen):
    found = 0
    headers = {"User-Agent": "android:com.freelancehunter.app:v2.1.0 (by /u/app_hunter)"}

    for rss_url, source_tag in REDDIT_STREAMS:
        try:
            resp = requests.get(rss_url, headers=headers, timeout=12)
            if resp.status_code != 200:
                continue

            root = ET.fromstring(resp.content)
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

                # Strict Buyer check
                is_for_hire = re.search(r'\[For\s*Hire\]|\[Artist\]|\[Editor\s*for\s*hire\]|\[Selling\]', title, re.IGNORECASE)
                is_hiring = re.search(r'\[Hiring\]|\[Paid\]|\[Buying\]|Looking to hire|Need an editor|Need a website|Need a developer|Need an artist|Hiring editor|Looking for editor|Need thumbnail', title, re.IGNORECASE)

                if is_for_hire or not is_hiring or is_junk_post(title):
                    continue

                if post_id in seen:
                    continue

                clean_desc = re.sub(r'<[^>]+>', '', content_text)[:500]
                ai_data = generate_ai_analysis(title, clean_desc)

                lead = {
                    "title": title,
                    "budget": ai_data.get('budget', 'Negotiable / USD'),
                    "category": ai_data.get('category', source_tag),
                    "urdu_summary": ai_data.get('urdu_summary', 'Reddit par client ne hiring post lagayi hai. Direct DM karein.'),
                    "pitch": ai_data.get('pitch', ''),
                    "url": url,
                    "source": source_tag
                }

                seen.add(post_id)
                send_discord(lead)
                found += 1
                time.sleep(1)

        except Exception as e:
            print(f"[!] Error in Reddit stream: {e}")

    return found

def main():
    seen = load_seen()
    total_found = 0

    print("🚀 Running Facebook Groups + Global Creative Hunter...")
    total_found += scrape_facebook_groups(seen)
    total_found += scrape_reddit_rss(seen)

    save_seen(seen)

    if FB_WEBHOOK:
        status_embed = {
            "title": "⚡ FACEBOOK GROUPS & CREATIVE SCAN COMPLETE",
            "description": f"Round Mukammal!\n\n**Total Qualified Paying Clients Found:** `{total_found}`\n\n👥 Facebook Groups + 🎬 Video/Reels + 🖼️ Thumbnails + 🎨 Art Streams Active.",
            "color": 0x1877F2
        }
        try:
            requests.post(FB_WEBHOOK, json={"embeds": [status_embed]}, timeout=10)
        except:
            pass

if __name__ == "__main__":
    main()
