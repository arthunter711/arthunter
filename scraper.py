# -*- coding: utf-8 -*-
import os
import json
import time
import urllib.parse
import requests
from playwright.sync_api import sync_playwright

WEB_DISCORD_WEBHOOK = os.environ.get("WEB_DISCORD_WEBHOOK", "")

# High-Ticket Business Niches (Dubai, London, New York)
SEARCH_QUERIES = [
    {"city": "Dubai 🇦🇪", "query": "dental clinic in dubai"},
    {"city": "Dubai 🇦🇪", "query": "gym in dubai"},
    {"city": "Dubai 🇦🇪", "query": "car repair in dubai"},
    {"city": "London 🇬🇧", "query": "roofing contractors london"},
    {"city": "London 🇬🇧", "query": "plumbers in london"},
    {"city": "New York 🇺🇸", "query": "cleaning services new york"}
]

SEEN_FILE = "seen_businesses.json"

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

def run_scraper():
    print("Starting Google Maps Web Lead Scraper for @UMMEHIBATECH...")
    seen = load_seen()
    found_leads = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-setuid-sandbox"])
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="en-US"
        )
        page = context.new_page()

        for target in SEARCH_QUERIES:
            city = target["city"]
            q = target["query"]
            encoded = urllib.parse.quote(q)
            maps_url = f"https://www.google.com/maps/search/{encoded}"

            print(f"Scanning: {q} ({city})")

            try:
                page.goto(maps_url, timeout=30000, wait_until="domcontentloaded")
                time.sleep(4)

                # Dismiss Google Consent if shown
                try:
                    agree_btn = page.locator('button[aria-label="Accept all"], button[aria-label="Reject all"]')
                    if agree_btn.count() > 0:
                        agree_btn.first.click()
                        time.sleep(2)
                except Exception:
                    pass

                # Scroll results panel
                results_pane = page.locator('div[role="feed"]')
                if results_pane.count() > 0:
                    for _ in range(3):
                        results_pane.evaluate("el => el.scrollTop += 1200")
                        time.sleep(2)

                # Extract business cards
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

                        # Check if Website exists on this card
                        has_website = False
                        website_btn = card.locator('a[aria-label*="website"], a[data-value="Website"]')
                        if website_btn.count() > 0:
                            has_website = True

                        # If no website button, this is a GOLDEN LEAD!
                        if not has_website:
                            seen.add(name)
                            card_link = card.locator("a").first.get_attribute("href") or ""
                            
                            # Find phone number if available in text
                            phone = "Not listed directly (Check Maps link)"
                            for line in lines:
                                if line.startswith("+") or any(char.isdigit() for char in line) and len(line) > 8 and ("-" in line or " " in line):
                                    phone = line
                                    break

                            clean_phone = "".join(filter(str.isdigit, phone))
                            wa_link = f"https://wa.me/{clean_phone}" if len(clean_phone) > 8 else "No Direct WhatsApp Number"

                            found_leads.append({
                                "name": name,
                                "city": city,
                                "phone": phone,
                                "wa_link": wa_link,
                                "maps_link": card_link
                            })
                    except Exception as ce:
                        print(f"Card error: {ce}")
                        continue

            except Exception as se:
                print(f"Search error on {q}: {se}")

        browser.close()

    save_seen(seen)

    # Send Golden Leads to Discord
    for lead in found_leads:
        pitch = (
            f"Hello {lead['name']} team! I came across your Google profile in {lead['city']} and noticed you don't have an official website listed.\n"
            "We help businesses establish high-converting, modern websites that attract 3x more local clients.\n"
            "Would you be open to seeing a free modern concept layout we made for your business?"
        )

        embed = {
            "title": f"🚨 NO WEBSITE FOUND! [{lead['city']}]",
            "url": lead["maps_link"] if lead["maps_link"].startswith("http") else "https://maps.google.com",
            "color": 15158332,  # Red/Orange for hot alert
            "fields": [
                {
                    "name": "🏢 Business Name",
                    "value": f"**{lead['name']}**",
                    "inline": True
                },
                {
                    "name": "📞 Phone / WhatsApp",
                    "value": f"`{lead['phone']}`",
                    "inline": True
                },
                {
                    "name": "📲 1-Click WhatsApp Direct Chat",
                    "value": f"[Open WhatsApp Chat]({lead['wa_link']})" if "wa.me" in lead["wa_link"] else "Number not formatted for WA",
                    "inline": False
                },
                {
                    "name": "🇵🇰 Client Ki Wajah (Roman Urdu)",
                    "value": "Is business ka Google profile toh hai lekin official website nahi hai. Inhe website ki foran zaroorat hai!",
                    "inline": False
                },
                {
                    "name": "💬 Ready-to-Send Outreach Pitch (@UMMEHIBATECH)",
                    "value": f"```{pitch}```",
                    "inline": False
                },
                {
                    "name": "📍 Google Maps Location",
                    "value": f"[View on Google Maps]({lead['maps_link']})" if lead["maps_link"] else "N/A",
                    "inline": False
                }
            ],
            "footer": {
                "text": "@UMMEHIBATECH • 24/7 Web Client Hunter"
            }
        }
        send_discord(embed)
        time.sleep(1)

    print(f"Scraper finished. Found {len(found_leads)} businesses without websites.")

if __name__ == "__main__":
    run_scraper()
