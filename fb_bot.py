import os
import json
import time
import re
import urllib.parse
import requests
from bs4 import BeautifulSoup

# Webhook & Config
DISCORD_WEBHOOK = os.getenv("FB_DISCORD_WEBHOOK")
SEEN_FILE = "seen_fb_leads.json"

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
        json.dump(list(seen_set)[-1000:], f, ensure_ascii=False, indent=2)

def send_discord(lead):
    if not DISCORD_WEBHOOK:
        return
    
    embed = {
        "title": f"🔥 NEW PAYING CLIENT! [{lead['category']}]",
        "color": 3066993,
        "fields": [
            {"name": "📌 Requirement / Post", "value": lead["text"][:600], "inline": False},
            {"name": "💰 Budget / Platform", "value": f"`{lead.get('budget', 'Negotiable / Inquire')}` | {lead['platform']}", "inline": True},
            {"name": "💡 Client Needs (Roman Urdu)", "value": lead["urdu_summary"], "inline": False},
            {"name": "🎯 Ready-to-Send Outreach Pitch (English)", "value": f"```{lead['pitch']}```", "inline": False},
            {"name": "🔗 Direct Link to Message Client", "value": f"[Open Post / Profile to DM]({lead['url']})", "inline": False}
        ],
        "footer": {"text": "24/7 Global Creative Hunter • Art, VTuber & Video Leads"}
    }
    
    try:
        requests.post(DISCORD_WEBHOOK, json={"embeds": [embed]}, timeout=10)
    except Exception as e:
        print(f"Discord send error: {e}")

# 1. REDDIT CLIENT HUNTER (Top 7 Subreddits)
def hunt_reddit(seen_set):
    subreddits = [
        "HungryArtists", "artcommissions", "Live2D", 
        "CreatorServices", "hireanartist", "forhire", "DrawForMe"
    ]
    leads = []
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    
    for sub in subreddits:
        url = f"https://www.reddit.com/r/{sub}/new.json?limit=15"
        try:
            res = requests.get(url, headers=headers, timeout=10)
            if res.status_code != 200:
                continue
            data = res.json()
            posts = data.get("data", {}).get("children", [])
            for p in posts:
                d = p.get("data", {})
                pid = d.get("id")
                title = d.get("title", "")
                selftext = d.get("selftext", "")
                link_flair = str(d.get("link_flair_text", "")).lower()
                post_url = f"https://reddit.com{d.get('permalink')}"
                
                if pid in seen_set:
                    continue
                
                full_text = f"{title}\n{selftext}"
                
                # Check if Hiring
                is_hiring = False
                if any(x in title.lower() for x in ["[hiring]", "hiring", "looking for artist", "need an artist", "commissioning", "need editor", "looking for vtuber"]):
                    is_hiring = True
                if "hiring" in link_flair or "patron" in link_flair or "request" in link_flair:
                    is_hiring = True
                
                # Exclude self-promotion
                if any(x in title.lower() for x in ["[for hire]", "for hire", "open for commissions", "[portfolio]"]):
                    is_hiring = False
                
                if is_hiring:
                    seen_set.add(pid)
                    cat = "🎨 Character & Digital Art"
                    if "vtuber" in full_text.lower() or "live2d" in full_text.lower():
                        cat = "🎭 VTuber & Live2D"
                    elif "video" in full_text.lower() or "editor" in full_text.lower() or "mv" in full_text.lower():
                        cat = "🎬 Video Editing / MV"
                    elif "logo" in full_text.lower() or "overlay" in full_text.lower():
                        cat = "🖼️ Graphics / Stream Overlay"

                    budget_match = re.search(r"(\$\d+|\d+\s?USD|\d+\s?EUR|budget:?\s?\$?\d+)", full_text, re.I)
                    budget = budget_match.group(0) if budget_match else "Paid Commission"

                    short_title = title[:45].replace("\n", " ")
                    pitch = f"Hi there! I saw your request regarding '{short_title}...' and would love to assist.\nI deliver premium quality with fast turnarounds and flexible revisions.\nFeel free to DM me your references and timeline!"

                    leads.append({
                        "category": cat,
                        "text": f"**{title}**\n\n{selftext[:400]}...",
                        "budget": budget,
                        "platform": f"Reddit (r/{sub})",
                        "urdu_summary": "Client ko urgent creative kaam chahiye aur budget mojood hai. Direct post khol kar DM ya comment karein!",
                        "pitch": pitch,
                        "url": post_url
                    })
        except Exception as e:
            print(f"Error scraping r/{sub}: {e}")
        time.sleep(1)
    return leads

# 2. FACEBOOK PUBLIC GROUPS & CREATIVE HUNTER
def hunt_facebook_groups(seen_set):
    queries = [
        'site:facebook.com/groups ("looking for an artist" OR "need an anime artist") "commission"',
        'site:facebook.com/groups ("looking for vtuber" OR "need live2d rigger" OR "vtuber model commission")',
        'site:facebook.com/groups ("hiring video editor" OR "need music video editor" OR "looking for thumbnail artist")',
        'site:facebook.com/groups ("need a logo designer" OR "stream overlay commission")'
    ]
    
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    leads = []
    
    for q in queries:
        try:
            ddg_url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(q)}"
            res = requests.post(ddg_url, headers=headers, timeout=12)
            if res.status_code == 200:
                soup = BeautifulSoup(res.text, "html.parser")
                results = soup.find_all("div", class_="result__body")
                for r in results[:4]:
                    link_elem = r.find("a", class_="result__url")
                    snippet_elem = r.find("a", class_="result__snippet")
                    
                    if not link_elem or not snippet_elem:
                        continue
                    
                    url = link_elem.get("href", "")
                    if "duckduckgo.com/l/?uddg=" in url:
                        url = urllib.parse.unquote(url.split("uddg=")[1].split("&")[0])
                    
                    snippet = snippet_elem.get_text(strip=True)
                    lead_id = url
                    
                    if lead_id in seen_set or len(snippet) < 30:
                        continue
                    
                    # Filter self-promo
                    if any(x in snippet.lower() for x in ["open for commission", "my commission prices", "dm me for art services", "i am an artist"]):
                        continue
                    
                    seen_set.add(lead_id)
                    
                    cat = "👥 Facebook Group Request"
                    if "vtuber" in snippet.lower() or "live2d" in snippet.lower():
                        cat = "🎭 FB Group: VTuber / Live2D"
                    elif "video" in snippet.lower() or "edit" in snippet.lower():
                        cat = "🎬 FB Group: Video Editing / MV"
                    elif "artist" in snippet.lower() or "art" in snippet.lower():
                        cat = "🎨 FB Group: Art & Commission"

                    pitch = "Hello! I saw your post regarding this request and would love to assist you.\nI deliver premium-quality results with fast turnaround and close attention to detail.\nFeel free to message me your exact references and budget so we can discuss!"

                    leads.append({
                        "category": cat,
                        "text": snippet,
                        "budget": "Negotiable / See Post",
                        "platform": "Facebook Public Groups",
                        "urdu_summary": "Client ne Facebook group me kaam post kiya hai. Link khol kar direct inbox ya post par reply karein!",
                        "pitch": pitch,
                        "url": url
                    })
        except Exception as e:
            print(f"Error FB search: {e}")
        time.sleep(1.5)
    return leads

def main():
    print("🚀 Running Global USD Creative & Facebook Hunter V2...")
    seen = load_seen()
    all_leads = []
    
    reddit_leads = hunt_reddit(seen)
    all_leads.extend(reddit_leads)
    
    fb_leads = hunt_facebook_groups(seen)
    all_leads.extend(fb_leads)
    
    print(f"Found {len(all_leads)} new qualified leads.")
    for lead in all_leads[:8]:
        send_discord(lead)
        time.sleep(1)
        
    save_seen(seen)
    print("Done!")

if __name__ == "__main__":
    main()
