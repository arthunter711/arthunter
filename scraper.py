# -*- coding: utf-8 -*-
import os
import json
import time
import urllib.parse
import requests
from playwright.sync_api import sync_playwright

WEB_DISCORD_WEBHOOK = os.environ.get("WEB_DISCORD_WEBHOOK", "")
GEMINI_KEY = os.environ.get("GEMINI_KEY", "")

# 1. Google Maps Hot Cities & Niches
MAPS_QUERIES = [
    {"city": "Dubai 🇦🇪", "query": "dental clinic in dubai"},
    {"city": "Dubai 🇦🇪", "query": "car repair in dubai"},
    {"city": "London 🇬🇧", "query": "roofing contractors london"},
    {"city": "New York 🇺🇸", "query": "cleaning services new york"}
]

# 2. Twitter Realtime Web Client Search
TWITTER_WEB_QUERIES = [
    {"category": "🐦 Twitter Web Client", "query": '"need a website" OR "looking for web developer" -selling'},
    {"category": "🐦 Twitter Shopify/WP Client", "query": '"need a shopify developer" OR "need a wordpress website"'}
]

# 3. Global Remote Tech Hubs (Direct Hiring Posts)
GLOBAL_HUBS = [
    {"category": "💼 Global Hiring Hub (r/forhire)", "url": "https://www.reddit.com/r/forhire/new.json?limit=25"},
    {"category": "💼 Global Web Client Hub", "url": "https://www.reddit.com/r/freelance_forhire/new.json?limit=25"}
]

SEEN_FILE = "seen_web_leads.json"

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

def send_discord(embed):
    if not WEB_DISCORD_WEBHOOK or not WEB_DISCORD_WEBHOOK.startswith("http"):
        print("WEB_DISCORD_WEBHOOK missing in Secrets.")
        return
    try:
        requests.post(WEB_DISCORD_WEBHOOK, json={"embeds": [embed]}, timeout=10)
    except Exception as e:
        print(f"Discord error: {e}")

def run_all_hunters():
    print("Starting Omni-Channel Web Client Hunter for @UMMEHIBATECH...")
    seen = load_seen()
    found_leads = []

    # ================= 1. GLOBAL TECH HUBS (REDDIT / FORHIRE) =================
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    for hub in GLOBAL_HUBS:
        cat_name = hub["category"]
        url = hub["url"]
        try:
            res = requests.get(url, headers=headers, timeout=10)
            if res.status_code == 200:
                posts = res.json().get("data", {}).get("children", [])
                for p in posts:
                    pdata = p.get("data", {})
                    title = pdata.get("title", "")
                    body = pdata.get("selftext", "")
                    post_id = pdata.get("id", "")
                    permalink = f"https://www.reddit.com{pdata.get('permalink', '')}"

                    full_text = f"{title}\n{body}".lower()

                    if "[hiring]" in title.lower() and any(k in full_text for k in ["website", "web design", "developer", "shopify", "wordpress", "landing page"]):
                        if post_id in seen:
                            continue
                        seen.add(post_id)

                        found_leads.append({
                            "type": "GLOBAL_CLIENT",
                            "source": cat_name,
                            "title": title,
                            "link": permalink,
                            "text": (title + "\n" + body)[:280],
                            "reason": "Gora client direct website ya developer hire kar raha hai.",
                            "pitch": (
                                "Hello! I saw your post looking for a web development expert.\n"
                                "At UMMEHIBA TECH, we build fast, high-converting, responsive websites (Custom, WordPress, Shopify) with clean UI/UX.\n"
                                "Let's connect via DM to review our portfolio and get your project live smoothly!"
                            )
                        })
        except Exception as e:
            print(f"Hub error: {e}")

    # ================= 2. BROWSER BASED HUNTER (MAPS & TWITTER) =================
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-setuid-sandbox"])
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="en-US"
        )
        page = context.new_page()

        # A) GOOGLE MAPS (NO WEBSITE BUSINESSES)
        for target in MAPS_QUERIES:
            city = target["city"]
            q = target["query"]
            maps_url = f"https://www.google.com/maps/search/{urllib.parse.quote(q)}"
            print(f"Maps Scan: {q}")

            try:
                page.goto(maps_url, timeout=25000, wait_until="domcontentloaded")
                time.sleep(3)

                results_pane = page.locator('div[role="feed"]')
                if results_pane.count() > 0:
                    for _ in range(2):
                        results_pane.evaluate("el => el.scrollTop += 1200")
                        time.sleep(1.5)

                cards = page.locator('div[role="article"]').all()
                for card in cards[:8]:
                    try:
                        raw_text = card.inner_text()
                        lines = [l.strip() for l in raw_text.split("\n") if l.strip()]
                        if not lines:
                            continue
                        name = lines[0]
                        if name in seen:
                            continue

                        website_btn = card.locator('a[aria-label*="website"], a[data-value="Website"]')
                        if website_btn.count() == 0:
                            seen.add(name)
                            card_link = card.locator("a").first.get_attribute("href") or ""
                            
                            phone = "Check Maps Listing"
                            for line in lines:
                                if line.startswith("+") or (any(c.isdigit() for c in line) and len(line) > 8 and "-" in line):
                                    phone = line
                                    break

                            clean_digits = "".join(filter(str.isdigit, phone))
                            wa_link = f"https://wa.me/{clean_digits}" if len(clean_digits) > 8 else "N/A"

                            pitch = (
                                f"Hello {name} team! I noticed your Google business profile in {city} does not have an official website attached.\n"
                                "At UMMEHIBA TECH, we build modern high-converting websites for local businesses that attract 3x more customers.\n"
                                "Can I share a free custom mockup layout for your business?"
                            )

                            found_leads.append({
                                "type": "MAPS_LEAD",
                                "source": f"📍 Google Maps ({city})",
                                "title": name,
                                "phone": phone,
                                "wa_link": wa_link,
                                "link": card_link,
                                "reason": "Is business ka Google profile toh hai lekin website nahi hai. Inhe website bechna bohot asaan hai!",
                                "pitch": pitch
                            })
                    except Exception:
                        continue
            except Exception as se:
                print(f"Maps error: {se}")

        # B) TWITTER / X LIVE WEB LEADS
        for item in TWITTER_WEB_QUERIES:
            cat_name = item["category"]
            stream_url = f"https://search.yahoo.co.jp/realtime/search?p={urllib.parse.quote(item['query'])}&ei=UTF-8"
            print(f"Twitter Web Scan: {cat_name}")

            try:
                page.goto(stream_url, timeout=25000, wait_until="networkidle")
                time.sleep(2)

                extracted = page.evaluate("""
                    () => {
                        const res = [];
                        const cards = document.querySelectorAll('div[class*="Tweet_tweet"], div[class*="Tweet_body"], section article');
                        for (const c of cards) {
                            const a = c.querySelector('a[href*="/status/"]');
                            if (a && c.innerText.length > 25) {
                                res.push({ url: a.href, text: c.innerText });
                            }
                        }
                        return res;
                    }
                """)

                for t in extracted[:4]:
                    clean_url = t["url"].replace("twitter.com", "x.com").split("?")[0]
                    t_id = clean_url.split("/")[-1]
                    if t_id in seen:
                        continue
                    seen.add(t_id)

                    text_snippet = t["text"].replace("\n", " ")[:200]
                    pitch = (
                        "Hello! I saw your post regarding website development.\n"
                        "At UMMEHIBA TECH, we deliver premium, responsive websites and web applications tailored to your exact needs.\n"
                        "Feel free to DM me to review our recent portfolio and discuss details!"
                    )

                    found_leads.append({
                        "type": "TWITTER_LEAD",
                        "source": cat_name,
                        "title": text_snippet[:60] + "...",
                        "link": clean_url,
                        "text": text_snippet,
                        "reason": "Client Twitter par website development ke liye banda dhoond raha hai.",
                        "pitch": pitch
                    })
            except Exception as te:
                print(f"Twitter Web error: {te}")

        browser.close()

    save_seen(seen)

    # ================= 3. SEND TO DISCORD =================
    for lead in found_leads:
        color = 15158332 if lead["type"] == "MAPS_LEAD" else 3066993
        fields = [
            {"name": "🇵🇰 Client Status (Roman Urdu)", "value": lead["reason"], "inline": False},
            {"name": "💬 Ready-to-Send Outreach Pitch (@UMMEHIBATECH)", "value": f"```{lead['pitch']}```", "inline": False}
        ]

        if lead["type"] == "MAPS_LEAD":
            fields.insert(0, {"name": "🏢 Business Name", "value": f"**{lead['title']}**", "inline": True})
            fields.insert(1, {"name": "📞 Contact / Phone", "value": f"`{lead['phone']}`", "inline": True})
            fields.insert(2, {"name": "📲 1-Click WhatsApp Direct Chat", "value": f"[Open WhatsApp Chat]({lead['wa_link']})" if "wa.me" in lead["wa_link"] else "N/A", "inline": False})
            fields.append({"name": "📍 Google Maps Listing", "value": f"[View on Google Maps]({lead['link']})" if lead["link"] else "N/A", "inline": False})
        else:
            fields.insert(0, {"name": "📝 Client Post", "value": lead.get("text", "")[:250] + "...", "inline": False})
            fields.append({"name": "🔗 Direct Post Link (Click to Reply/DM)", "value": f"[Open Post]({lead['link']})", "inline": False})

        embed = {
            "title": f"🚀 NEW WEB CLIENT LEAD! [{lead['source']}]",
            "url": lead["link"] if lead["link"].startswith("http") else "https://google.com",
            "color": color,
            "fields": fields,
            "footer": {"text": "@UMMEHIBATECH • 24/7 Omni-Channel Web Hunter"}
        }
        send_discord(embed)
        time.sleep(1)

    # Summary report
    summary = {
        "title": "⚡ @UMMEHIBATECH WEB SCAN COMPLETE",
        "description": f"Round Mukammal!\n\n**Total Qualified Web Leads Found:** `{len(found_leads)}`\n(Google Maps + Twitter + Global Hubs)\n\nAgla scan background me khud hoga.",
        "color": 3447003
    }
    send_discord(summary)
    print("Omni-channel scan round completed.")

if __name__ == "__main__":
    run_all_hunters()
