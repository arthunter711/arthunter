import os
import re
import json
import time
import random
import requests
from urllib.parse import quote_plus

FB_WEBHOOK = os.getenv("FB_DISCORD_WEBHOOK")
GEMINI_KEY = os.getenv("GEMINI_KEY")
SEEN_FILE = "seen_fb_leads.json"

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1"
]

REDDIT_SOURCES = [
    # 🎬 VIDEO EDITING & CREATORS
    ("https://www.reddit.com/r/CreatorServices/new.json?limit=25", "Creator / Video Services"),
    # 💻 WEB DEV & TECH & FREELANCE
    ("https://www.reddit.com/r/forhire/new.json?limit=25", "ForHire (Web/Tech/Art)"),
    ("https://www.reddit.com/r/freelance_forhire/new.json?limit=25", "Freelance Jobs"),
    # 🎨 ART & VTUBER & GRAPHICS
    ("https://www.reddit.com/r/HungryArtists/new.json?limit=25", "HungryArtists (Art)"),
    ("https://www.reddit.com/r/artcommissions/new.json?limit=25", "Art Commissions"),
    ("https://www.reddit.com/r/HireAnArtist/new.json?limit=25", "HireAnArtist"),
    ("https://www.reddit.com/r/Live2D/new.json?limit=25", "Live2D / Rigging")
]

FB_SEARCH_QUERIES = [
    'site:facebook.com/groups "looking for video editor"',
    'site:facebook.com/groups "need a video editor"',
    'site:facebook.com/groups "hiring web developer" OR "need a website"',
    'site:facebook.com/groups "looking for graphic designer" OR "need thumbnail designer"',
    'site:facebook.com/groups "looking for artist" OR "hiring illustrator"'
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
    Details: {text[:600]}

    Respond in EXACTLY this JSON format (no backticks, no extra text):
    {{
        "category": "Video Editing / Web Dev / Art / Design",
        "budget": "Extracted budget or Negotiable",
        "urdu_summary": "1-2 lines in simple Roman Urdu explaining exactly what client needs and how to close them.",
        "english_pitch": "A professional, direct 3-line pitch in English. Mention quick turnaround and relevant expertise. DO NOT include fake studio names, keep it ready-to-send."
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
        "category": "Freelance Hiring Lead",
        "budget": "Check post for details",
        "urdu_summary": "Client ko urgent freelancer chahiye. Foran English pitch bhej kar deal lock karein!",
        "english_pitch": f"Hello! I saw your request regarding {title[:40]} and would love to assist you.\nI have extensive experience delivering high-quality results with fast turnaround.\nLet me know your preferred timeline and budget so we can get started right away!"
    }

def send_discord(lead):
    if not FB_WEBHOOK:
        print("[!] No FB_DISCORD_WEBHOOK found.")
        return

    color = 0x00FF88 if "Web" in lead['category'] else (0xFF5722 if "Video" in lead['category'] else 0x9B59B6)

    embed = {
        "title": f"🔥 NEW PAID CLIENT! [{lead['category']}]",
        "url": lead['url'],
        "color": color,
        "fields": [
            {"name": "📌 Requirement / Title", "value": lead['title'][:250], "inline": False},
            {"name": "💰 Estimated Budget / Source", "value": f"**{lead['budget']}** | `{lead['source']}`", "inline": True},
            {"name": "💡 Client Needs (Roman Urdu)", "value": lead['urdu_summary'], "inline": False},
            {"name": "🎯 Ready-to-Send Outreach Pitch", "value": f"```{lead['pitch']}```", "inline": False},
            {"name": "🔗 Direct Link to Apply / Message", "value": f"[Click Here to Message Client]({lead['url']})", "inline": False}
        ],
        "footer": {"text": "24/7 Global Lead Hunter • High Ticket Stream"}
    }

    try:
        requests.post(FB_WEBHOOK, json={"embeds": [embed]}, timeout=15)
        print(f"[+] Sent lead: {lead['title'][:50]}")
    except Exception as e:
        print(f"[!] Discord Error: {e}")

def scrape_reddit(seen):
    found_count = 0
    headers = {"User-Agent": random.choice(USER_AGENTS)}

    for url, source_name in REDDIT_SOURCES:
        try:
            print(f"[*] Scanning Reddit: {source_name}")
            resp = requests.get(url, headers=headers, timeout=12)
            if resp.status_code != 200:
                print(f"[!] Reddit status {resp.status_code} for {source_name}")
                continue

            posts = resp.json().get('data', {}).get('children', [])
            for post in posts:
                data = post.get('data', {})
                post_id = data.get('id')
                title = data.get('title', '')
                selftext = data.get('selftext', '')
                link_flair = data.get('link_flair_text', '') or ''
                permalink = f"https://reddit.com{data.get('permalink')}"

                # STRICT HIRING FILTER (Reject sellers / For Hire posts)
                is_for_hire = re.search(r'\[For\s*Hire\]|\[Artist\]|\[Editor\s*for\s*hire\]|\[Selling\]', title, re.IGNORECASE)
                is_hiring = re.search(r'\[Hiring\]|\[Paid\]|\[Buying\]|\[Commission\]|Looking to hire|Need an editor|Need a website|Need a developer|Need an artist', f"{title} {link_flair}", re.IGNORECASE)

                if is_for_hire or not is_hiring:
                    continue

                if post_id in seen:
                    continue

                ai_data = generate_ai_analysis(title, selftext)
                lead = {
                    "title": title,
                    "budget": ai_data.get('budget', 'Negotiable'),
                    "category": ai_data.get('category', 'Freelance Project'),
                    "urdu_summary": ai_data.get('urdu_summary', ''),
                    "pitch": ai_data.get('english_pitch', ''),
                    "url": permalink,
                    "source": source_name
                }

                seen.add(post_id)
                send_discord(lead)
                found_count += 1
                time.sleep(1)

        except Exception as e:
            print(f"[!] Error in {source_name}: {e}")

    return found_count

def scrape_facebook_groups(seen):
    found_count = 0
    query = random.choice(FB_SEARCH_QUERIES)
    print(f"[*] Hunting Facebook via Engine: {query}")
    
    try:
        search_url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
        headers = {"User-Agent": random.choice(USER_AGENTS)}
        resp = requests.get(search_url, headers=headers, timeout=15)

        if resp.status_code == 200:
            from html import unescape
            snippets = re.findall(r'<a class="result__url" href="([^"]+)".*?<a class="result__snippet[^>]*>(.*?)</a>', resp.text, re.DOTALL)
            
            for raw_url, raw_text in snippets:
                clean_url = unescape(raw_url).strip()
                if "uddg=" in clean_url:
                    clean_url = re.search(r'uddg=([^&]+)', clean_url).group(1)
                    from urllib.parse import unquote
                    clean_url = unquote(clean_url)

                clean_text = re.sub(r'<[^>]+>', '', raw_text).strip()
                post_hash = str(hash(clean_url))

                if post_hash in seen or len(clean_text) < 30:
                    continue

                ai_data = generate_ai_analysis("Facebook Group Client Request", clean_text)
                lead = {
                    "title": clean_text[:200],
                    "budget": ai_data.get('budget', 'Negotiable / USD'),
                    "category": ai_data.get('category', 'Facebook Hiring'),
                    "urdu_summary": ai_data.get('urdu_summary', 'Facebook Group me client ne post lagai hai. Link open karke DM karein.'),
                    "pitch": ai_data.get('english_pitch', ''),
                    "url": clean_url,
                    "source": "Facebook Public Groups"
                }

                seen.add(post_hash)
                send_discord(lead)
                found_count += 1
                time.sleep(1)
    except Exception as e:
        print(f"[!] Facebook search error: {e}")

    return found_count

def main():
    seen = load_seen()
    total_found = 0

    print("🚀 Starting 24/7 Global Multi-Skill Hunter...")
    total_found += scrape_reddit(seen)
    total_found += scrape_facebook_groups(seen)

    save_seen(seen)

    if FB_WEBHOOK:
        status_embed = {
            "title": "⚡ GLOBAL MULTI-SKILL SCAN COMPLETE",
            "description": f"Round Mukammal!\n\n**Total Paying Clients Found:** `{total_found}`\n\nVideo Editing + Web Dev + Graphics + Art hunting active.",
            "color": 0x3498DB
        }
        try:
            requests.post(FB_WEBHOOK, json={"embeds": [status_embed]}, timeout=10)
        except:
            pass

if __name__ == "__main__":
    main()
