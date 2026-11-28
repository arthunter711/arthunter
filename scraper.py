# -*- coding: utf-8 -*-
import os
import json
import time
import re
import urllib.parse
import requests
from playwright.sync_api import sync_playwright

WEB_DISCORD_WEBHOOK = os.environ.get("WEB_DISCORD_WEBHOOK", "")

# High-Ticket Business Niches (Dubai, London, New York)
MAPS_QUERIES = [
    {"city": "Dubai 🇦🇪", "query": "dental clinic in dubai"},
    {"city": "Dubai 🇦🇪", "query": "car repair in dubai"},
    {"city": "Dubai 🇦🇪", "query": "luxury salon dubai"},
    {"city": "London 🇬🇧", "query": "roofing contractors london"},
    {"city": "New York 🇺🇸", "query": "cleaning services new york"}
]

TWITTER_WEB_QUERIES = [
    {"category": "🐦 Twitter Web Client", "query": '"need a website" OR "looking for web developer" -selling'},
    {"category": "🐦 Twitter Shopify/WP Client", "query": '"need a shopify developer" OR "need a wordpress website"'}
]

GLOBAL_HUBS = [
    {"category": "💼 Global Hiring Hub (r/forhire)", "url": "https://www.reddit.com/r/forhire/new.json?limit=25"}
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
        return
    try:
        requests.post(WEB_DISCORD_WEBHOOK, json={"embeds": [embed]}, timeout=10)
    except Exception as e:
        print(f"Discord error: {e}")

def run_all_hunters():
    print("Starting Precision Omni-Channel Web Hunter for @UMMEHIBATECH...")
    seen = load_seen()
    found_leads = []

    # ================= 1. GOOGLE MAPS PRECISION EXTRACTOR =================
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-setuid-sandbox"])
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="en-US"
        )
        page = context.new_page()

        for target in MAPS_QUERIES:
            city = target["city"]
            q = target["query"]
            maps_url = f"https://www.google.com/maps/search/{urllib.parse.quote(q)}"
            print(f"Maps Scan: {q}")

            try:
                page.goto(maps_url, timeout=30000, wait_until="domcontentloaded")
                time.sleep(3)

                results_pane = page.locator('div[role="feed"]')
                if results_pane.count() > 0:
                    for _ in range(3):
                        results_pane.evaluate("el => el.scrollTop += 1200")
                        time.sleep(1.5)

                cards = page.locator('div[role="article"]').all()
                for card in cards[:10]:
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
                            
                            # Clean Phone Number with Regex
                            phone = "View on Google Maps listing"
                            clean_phone = ""
                            phone_matches = re.findall(r'(\+?\d[\d\s\-]{7,}\d)', raw_text)
                            for pm in phone_matches:
                                digits = "".join(filter(str.isdigit, pm))
                                if len(digits) >= 8 and not digits.startswith("202") and not digits.startswith("201"):
                                    phone = pm.strip()
                                    clean_phone = digits
                                    break

                            if clean_phone.startswith("0") and "Dubai" in city:
                                clean_phone = "971" + clean_phone[1:]
                            elif not clean_phone.startswith("971") and "Dubai" in city and len(clean_phone) == 9:
                                clean_phone = "971" + clean_phone

                            wa_link = f"https://wa.me/{clean_phone}" if len(clean_phone) >= 9 else "N/A"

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

        browser.close()

    save_seen(seen)

    # ================= 2. SEND TO DISCORD =================
    for lead in found_leads:
        fields = [
            {"name": "🏢 Business Name", "value": f"**{lead['title']}**", "inline": True},
            {"name": "📞 Contact / Phone", "value": f"`{lead['phone']}`", "inline": True},
            {"name": "📲 1-Click WhatsApp Direct Chat", "value": f"[Open WhatsApp Chat]({lead['wa_link']})" if "wa.me" in lead["wa_link"] else "Check Maps Link for Direct Call", "inline": False},
            {"name": "🇵🇰 Client Status (Roman Urdu)", "value": lead["reason"], "inline": False},
            {"name": "💬 Ready-to-Send Outreach Pitch (@UMMEHIBATECH)", "value": f"```{lead['pitch']}```", "inline": False},
            {"name": "📍 Google Maps Listing", "value": f"[View on Google Maps]({lead['link']})" if lead["link"] else "N/A", "inline": False}
        ]

        embed = {
            "title": f"🚨 NEW WEB CLIENT LEAD! [{lead['source']}]",
            "url": lead["link"] if lead["link"].startswith("http") else "https://google.com",
            "color": 15158332,
            "fields": fields,
            "footer": {"text": "@UMMEHIBATECH • 24/7 Precision Web Hunter"}
        }
        send_discord(embed)
        time.sleep(1)

    summary = {
        "title": "⚡ @UMMEHIBATECH WEB SCAN COMPLETE",
        "description": f"Round Mukammal!\n\n**Total High-Ticket Leads Found:** `{len(found_leads)}`\n\nAgla scan background me khud hoga.",
        "color": 3447003
    }
    send_discord(summary)
    print("Web scan round completed.")

if __name__ == "__main__":
    run_all_hunters()
