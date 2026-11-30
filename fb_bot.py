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
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko)"
]

# Targeted Subreddits for Creative, Tech, and Video
SUBREDDITS = [
    ("CreatorServices", "🎬 Video Editing / YouTube Creators"),
    ("forhire", "💻 Web Dev / Tech / Design ($$$)"),
    ("freelance_forhire", "💼 General Freelance Jobs"),
    ("HungryArtists", "🎨 Art / Character / Illustration"),
    ("artcommissions", "🎨 Art Commissions (USD)")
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
    You are an elite freelance agent. Analyze this client hiring job post:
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

    # Fallback Pitch
    return {
        "category": "Freelance Hiring Lead",
        "budget": "Negotiable / See Post",
        "urdu_summary": "Client ko urgent freelancer chahiye. Foran English pitch bhej kar deal lock karein!",
        "pitch": f"Hello! I saw your request regarding '{title[:40]}' and would love to assist you.\nI have solid experience delivering fast, high-quality results tailored to your exact needs.\nLet me know your preferred timeline and budget so we can get started right away!"
    }

def send_discord(lead):
    if not FB_WEBHOOK:
        return

    color = 0xFF5722 if "Video" in lead['category'] else (0x00FF88 if "Web" in lead['category'] else 0x9B59B6)

    embed = {
        "title": f"🔥 NEW PAID CLIENT! [{lead['category']}]",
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

def scrape_reddit_via_edge(seen):
    found_count = 0

    for sub_name, display_tag in SUBREDDITS:
        try:
            print(f"[*] Scanning Reddit via Edge Gateway: {sub_name}")
            direct_url = f"https://www.reddit.com/r/{sub_name}/new.json?limit=25"
            # Cloudflare Edge Gateway to bypass Reddit's Azure IP Block
            gateway_url = f"https://api.allorigins.win/raw?url={quote_plus(direct_url)}"

            headers = {"User-Agent": random.choice(USER_AGENTS)}
            resp = requests.get(gateway_url, headers=headers, timeout=20)

            if resp.status_code != 200:
                print(f"[!] Gateway status {resp.status_code} for {sub_name}, trying direct...")
                resp = requests.get(direct_url, headers=headers, timeout=15)

            if resp.status_code != 200:
                continue

            posts = resp.json().get('data', {}).get('children', [])
            print(f"[+] Fetched {len(posts)} posts from r/{sub_name}")

            for post in posts:
                data = post.get('data', {})
                post_id = data.get('id')
                title = data.get('title', '')
                selftext = data.get('selftext', '')
                flair = data.get('link_flair_text', '') or ''
                permalink = f"https://reddit.com{data.get('permalink')}"

                # STRICT HIRING FILTER (Kill sellers / For hire)
                is_for_hire = re.search(r'\[For\s*Hire\]|\[Artist\]|\[Editor\s*for\s*hire\]|\[Selling\]', title, re.IGNORECASE)
                is_hiring = re.search(r'\[Hiring\]|\[Paid\]|\[Buying\]|Looking to hire|Need an editor|Need a website|Need a developer|Need an artist|Hiring editor|Looking for editor', f"{title} {flair}", re.IGNORECASE)

                if is_for_hire or not is_hiring:
                    continue

                if post_id in seen:
                    continue

                ai_data = generate_ai_analysis(title, selftext)
                lead = {
                    "title": title,
                    "budget": ai_data.get('budget', 'Negotiable / USD'),
                    "category": ai_data.get('category', display_tag),
                    "urdu_summary": ai_data.get('urdu_summary', 'Reddit par client ne hiring post lagayi hai. Link open karke direct DM karein.'),
                    "pitch": ai_data.get('pitch', ''),
                    "url": permalink,
                    "source": f"r/{sub_name}"
                }

                seen.add(post_id)
                send_discord(lead)
                found_count += 1
                time.sleep(1)

        except Exception as e:
            print(f"[!] Error in {sub_name}: {e}")

    return found_count

def scrape_global_remote_gigs(seen):
    found_count = 0
    try:
        print("[*] Scanning Global Remote Job Board (Jobicy API)...")
        # Direct Open Freelance API (Zero IP Blocks on GitHub Actions)
        url = "https://jobicy.com/api/v2/remote-jobs?count=20"
        resp = requests.get(url, headers={"User-Agent": random.choice(USER_AGENTS)}, timeout=15)

        if resp.status_code == 200:
            jobs = resp.json().get('jobs', [])
            for job in jobs:
                job_id = str(job.get('id'))
                title = job.get('jobTitle', '')
                category = job.get('jobCategory', '')
                url_link = job.get('url', '')
                desc = job.get('jobDescription', '')

                # Filter only Video, Web, Design, and Creative tasks
                is_relevant = any(k in f"{title} {category}".lower() for k in ["video", "editor", "web", "frontend", "wordpress", "designer", "ui/ux", "graphic"])
                if not is_relevant:
                    continue

                if job_id in seen:
                    continue

                clean_desc = re.sub(r'<[^>]+>', '', desc)[:400]
                ai_data = generate_ai_analysis(title, clean_desc)

                lead = {
                    "title": title,
                    "budget": f"{job.get('annualSalaryMin', 'Competitive')} USD" if job.get('annualSalaryMin') else "Contract / USD",
                    "category": f"💼 {category} (Remote Contract)",
                    "urdu_summary": "Remote company ko freelancer / contractor chahiye. Direct application link par apply karein.",
                    "pitch": ai_data.get('pitch', ''),
                    "url": url_link,
                    "source": "Global Jobicy Stream"
                }

                seen.add(job_id)
                send_discord(lead)
                found_count += 1
                time.sleep(1)

    except Exception as e:
        print(f"[!] Global job board error: {e}")

    return found_count

def main():
    seen = load_seen()
    total_found = 0

    print("🚀 Launching Edge Unblocked Hunter for Video, Web & Art...")
    total_found += scrape_reddit_via_edge(seen)
    total_found += scrape_global_remote_gigs(seen)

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
