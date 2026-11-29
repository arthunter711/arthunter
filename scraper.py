import os
import re
import json
import time
import random
import requests
from playwright.sync_api import sync_playwright

WEB_WEBHOOK = os.getenv("WEB_DISCORD_WEBHOOK")
SEEN_FILE = "seen_web_leads.json"

TARGET_QUERIES = [
    # DUBAI HIGH TICKET
    "Dental Clinic in Dubai",
    "Aesthetic Clinic Dubai",
    "Luxury Car Rental Dubai",
    "Yacht Rental Dubai",
    "Interior Design Studio Dubai",
    "Real Estate Agency Business Bay Dubai",
    "Cleaning Services Dubai Marina",
    # UK HIGH TICKET
    "Emergency Plumber London",
    "Roofing Contractors London",
    "Chauffeur Service London",
    "Aesthetic Clinic Manchester",
    # USA HIGH TICKET
    "Med Spa Miami",
    "Auto Detailing Los Angeles",
    "Roofing Company Houston"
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

def clean_phone_for_wa(phone_str):
    digits = re.sub(r'[^\d+]', '', phone_str)
    if digits.startswith('+'):
        return digits.replace('+', '')
    if digits.startswith('00'):
        return digits[2:]
    return digits

def send_discord(lead):
    if not WEB_WEBHOOK:
        print("[!] No WEB_DISCORD_WEBHOOK found.")
        return

    wa_block = f"[Direct WhatsApp Chat](https://wa.me/{lead['wa_number']})" if lead['wa_number'] else "Check Maps Link for Direct Call"
    
    pitch = (
        f"Hello {lead['name']} team! I noticed your Google business profile does not have an official website attached.\n"
        f"At UMMEHIBA TECH, we build high-converting websites and 24/7 AI booking agents for local businesses that attract 3x more paying customers.\n"
        f"Can I share a free custom mockup layout designed specifically for your brand?"
    )

    embed = {
        "title": f"🚨 NEW WEB CLIENT LEAD! [{lead['city_tag']}]",
        "color": 0x00FF88,
        "fields": [
            {"name": "🏢 Business Name", "value": lead['name'], "inline": False},
            {"name": "📞 Contact / Phone", "value": lead['phone'] if lead['phone'] else "View on Google Maps listing", "inline": True},
            {"name": "💬 1-Click WhatsApp Direct Chat", "value": wa_block, "inline": True},
            {"name": "💡 Client Status (Roman Urdu)", "value": "Is business ka Google profile toh hai lekin official website nahi hai. Direct call ya WhatsApp par client close karein!", "inline": False},
            {"name": "🎯 Ready-to-Send Outreach Pitch (@UMMEHIBATECH)", "value": f"```{pitch}```", "inline": False},
            {"name": "📍 Google Maps Listing", "value": f"[View on Google Maps]({lead['link']})", "inline": False}
        ],
        "footer": {"text": "@UMMEHIBATECH • 24/7 Turbo Client Hunter"}
    }

    try:
        requests.post(WEB_WEBHOOK, json={"embeds": [embed]}, timeout=15)
        print(f"[+] Sent lead to Discord: {lead['name']}")
    except Exception as e:
        print(f"[!] Webhook error: {e}")

def scrape_google_maps():
    seen = load_seen()
    total_found = 0
    
    # Har run me randomly 3 mukhtalif lucrative categories chuno
    selected_queries = random.sample(TARGET_QUERIES, 3)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-setuid-sandbox'])
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            locale="en-US"
        )
        page = context.new_page()

        for query in selected_queries:
            print(f"\n[*] Hunting niche: {query}")
            try:
                city_tag = "Dubai 🇦🇪" if "Dubai" in query else ("UK 🇬🇧" if any(u in query for u in ["London", "Manchester"]) else "USA 🇺🇸")
                url = f"https://www.google.com/maps/search/{query.replace(' ', '+')}"
                page.goto(url, timeout=45000, wait_until="domcontentloaded")
                time.sleep(5)

                # Scroll down to load 15-20 results
                for _ in range(4):
                    page.mouse.wheel(0, 3000)
                    time.sleep(2)

                cards = page.query_selector_all('div[role="feed"] > div > div[role="article"]')
                if not cards:
                    cards = page.query_selector_all('a[href*="/maps/place/"]')

                print(f"[+] Found {len(cards)} raw listings for {query}")

                for card in cards:
                    try:
                        text_content = card.inner_text()
                        
                        # Website wale ko filter karo (Hame sirf bina website wale chahiye)
                        if "Website" in text_content or "Directions" not in text_content:
                            continue

                        title_el = card.query_selector('div.fontHeadlineSmall') or card.query_selector('div[aria-label]')
                        name = title_el.inner_text().strip() if title_el else ""
                        
                        if not name or len(name) < 3 or name in seen:
                            continue

                        link_el = card.query_selector('a[href*="/maps/place/"]')
                        link = link_el.get_attribute('href') if link_el else page.url

                        # Phone Number dhoondo
                        phone_match = re.search(r'(\+?\d{1,4}?[-.\s]?\(?\d{1,4}?\)?[-.\s]?\d{3,4}[-.\s]?\d{3,4})', text_content)
                        phone = phone_match.group(0).strip() if phone_match else None
                        
                        wa_num = ""
                        if phone:
                            cleaned = clean_phone_for_wa(phone)
                            if len(cleaned) >= 8:
                                wa_num = cleaned

                        lead = {
                            "name": name,
                            "phone": phone,
                            "wa_number": wa_num,
                            "link": link,
                            "city_tag": city_tag
                        }

                        seen.add(name)
                        send_discord(lead)
                        total_found += 1
                        time.sleep(1)

                    except Exception as e:
                        continue

            except Exception as e:
                print(f"[!] Error scanning {query}: {e}")

        browser.close()

    save_seen(seen)
    
    # Status notification
    if WEB_WEBHOOK:
        status_embed = {
            "title": "⚡ @UMMEHIBATECH TURBO SCAN COMPLETE",
            "description": f"Round Mukammal!\n\n**Total High-Ticket Leads Found:** `{total_found}`\n\nNiche rotation active. Agla scan background me khud hoga.",
            "color": 0x3498DB
        }
        try:
            requests.post(WEB_WEBHOOK, json={"embeds": [status_embed]}, timeout=10)
        except:
            pass

if __name__ == "__main__":
    scrape_google_maps()
