import os
import re
import json
import time
import random
import requests
from playwright.sync_api import sync_playwright

WEB_WEBHOOK = os.getenv("WEB_DISCORD_WEBHOOK")
SEEN_FILE = "seen_web_leads.json"

# High-Converting Local Niches (Jahan 60%+ businesses ki website nahi hoti)
TARGET_NICHES = [
    # DUBAI (High WhatsApp Usage)
    ("AC Repair Dubai", "Dubai 🇦🇪"),
    ("Movers and Packers Dubai", "Dubai 🇦🇪"),
    ("Car Detailing Dubai", "Dubai 🇦🇪"),
    ("Plumber in Dubai", "Dubai 🇦🇪"),
    ("Cleaning Services Dubai Marina", "Dubai 🇦🇪"),
    ("Painting Services Dubai", "Dubai 🇦🇪"),
    
    # UK / LONDON (High Paying Trade Clients)
    ("Emergency Plumber London", "UK 🇬🇧"),
    ("Roofing Contractors London", "UK 🇬🇧"),
    ("Mobile Mechanic London", "UK 🇬🇧"),
    ("Locksmith London", "UK 🇬🇧"),

    # USA (High Ticket USD)
    ("Towing Service Miami", "USA 🇺🇸"),
    ("Auto Detailing Los Angeles", "USA 🇺🇸"),
    ("Roofing Contractor Houston", "USA 🇺🇸")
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
        return

    wa_link = f"https://wa.me/{lead['wa_number']}" if lead['wa_number'] else None
    wa_display = f"[Direct 1-Click WhatsApp Chat]({wa_link})" if wa_link else "Check Google Maps for Direct Call"
    
    # 3-Line Punchy Pitch for WhatsApp / Call
    pitch = (
        f"Hello {lead['name']} team! I found your business on Google in {lead['city_tag']} and noticed you don't have an official website linked.\n"
        f"At UMMEHIBA TECH, we build high-converting websites and 24/7 AI WhatsApp booking bots for local businesses to double their daily bookings.\n"
        f"Can I share a quick 1-minute free mockup layout designed specifically for your business?"
    )

    embed = {
        "title": f"🚨 NEW WEB CLIENT LEAD! [{lead['city_tag']}]",
        "color": 0x00FF88,
        "fields": [
            {"name": "🏢 Business Name", "value": lead['name'], "inline": False},
            {"name": "📞 Contact / Phone", "value": lead['phone'] if lead['phone'] else "Click link to view phone", "inline": True},
            {"name": "💬 WhatsApp Link", "value": wa_display, "inline": True},
            {"name": "💡 Client Status (Roman Urdu)", "value": "Is business ka Google profile toh hai lekin official website nahi hai. Foran WhatsApp par message bhej kar $200-$400 ki website ya AI Bot offer karein!", "inline": False},
            {"name": "🎯 Ready-to-Send Outreach Pitch (@UMMEHIBATECH)", "value": f"```{pitch}```", "inline": False},
            {"name": "📍 Google Maps Listing", "value": f"[View on Google Maps]({lead['link']})", "inline": False}
        ],
        "footer": {"text": "@UMMEHIBATECH • 24/7 Precision Web Hunter"}
    }

    try:
        requests.post(WEB_WEBHOOK, json={"embeds": [embed]}, timeout=15)
        print(f"[+] Sent lead: {lead['name']}")
    except Exception as e:
        print(f"[!] Webhook error: {e}")

def scrape_google_maps():
    seen = load_seen()
    total_found = 0
    
    # Har run me 2 mukhtalif high-converting categories pick karo
    selected_targets = random.sample(TARGET_NICHES, 2)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True, 
            args=['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage', '--disable-gpu']
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
            locale="en-US"
        )
        page = context.new_page()

        for query, city_tag in selected_targets:
            print(f"\n[*] Hunting: {query} ({city_tag})")
            try:
                url = f"https://www.google.com/maps/search/{query.replace(' ', '+')}"
                page.goto(url, timeout=45000, wait_until="domcontentloaded")
                time.sleep(5)

                # Auto-Accept Google Consent Dialog if it pops up
                try:
                    accept_btn = page.query_selector('button:has-text("Accept all"), button:has-text("I agree"), form[action*="consent"] button')
                    if accept_btn:
                        accept_btn.click()
                        time.sleep(3)
                except:
                    pass

                # REAL SIDEBAR SCROLL (JS Inject inside feed container)
                for _ in range(5):
                    page.evaluate('''() => {
                        const feed = document.querySelector('div[role="feed"]');
                        if (feed) {
                            feed.scrollTop += 2500;
                        } else {
                            window.scrollBy(0, 2500);
                        }
                    }''')
                    time.sleep(2)

                # Extract Cards
                cards = page.query_selector_all('div[role="feed"] > div > div[role="article"]')
                if not cards:
                    cards = page.query_selector_all('div.Nv2PK')

                print(f"[+] Found {len(cards)} listings for {query}")

                for card in cards:
                    try:
                        text_content = card.inner_text()
                        
                        # AGAR WEBSITE KA BUTTON HAI TOH CHHOR DO (Hume sirf bina website wale chahiye!)
                        if "Website" in text_content or "🌐" in text_content:
                            continue

                        title_el = card.query_selector('div.fontHeadlineSmall') or card.query_selector('div[aria-label]')
                        name = title_el.inner_text().strip() if title_el else ""
                        
                        if not name or len(name) < 3 or name in seen:
                            continue

                        link_el = card.query_selector('a[href*="/maps/place/"]')
                        link = link_el.get_attribute('href') if link_el else page.url

                        # Phone Number Extract (Mobile / Landline)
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
            "title": "⚡ @UMMEHIBATECH PRECISION SCAN COMPLETE",
            "description": f"Round Mukammal!\n\n**Total High-Ticket Leads Found:** `{total_found}`\n\nNiche rotation active. Agla scan background me khud hoga.",
            "color": 0x3498DB
        }
        try:
            requests.post(WEB_WEBHOOK, json={"embeds": [status_embed]}, timeout=10)
        except:
            pass

if __name__ == "__main__":
    scrape_google_maps()
