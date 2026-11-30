import os
import re
import json
import time
import random
import requests
from playwright.sync_api import sync_playwright

WEB_WEBHOOK = os.getenv("WEB_DISCORD_WEBHOOK")
GEMINI_KEY = os.getenv("GEMINI_KEY")
SEEN_FILE = "seen_web_leads.json"

TARGET_NICHES = [
    # UK / London High-Ticket Services
    ("Locksmith London", "UK 🇬🇧", "£250 - £350"),
    ("Emergency Plumber London", "UK 🇬🇧", "£250 - £400"),
    ("Roofing Contractors London", "UK 🇬🇧", "£300 - £500"),
    ("Mobile Mechanic London", "UK 🇬🇧", "£200 - £300"),
    
    # Dubai High-Conversion Services
    ("AC Repair Dubai", "Dubai 🇦🇪", "$250 - $400"),
    ("Movers and Packers Dubai", "Dubai 🇦🇪", "$300 - $450"),
    ("Car Detailing Dubai", "Dubai 🇦🇪", "$250 - $350"),
    ("Painting Services Dubai", "Dubai 🇦🇪", "$200 - $350"),

    # USA High-Ticket
    ("Towing Service Miami", "USA 🇺🇸", "$300 - $500"),
    ("Roofing Contractor Houston", "USA 🇺🇸", "$400 - $600")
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

def generate_multi_step_pitches(biz_name, city_tag):
    # Step 1: Initial Hook
    step1 = (
        f"Hello {biz_name} team! I found your business on Google in {city_tag} and noticed you don't have an official website linked.\n"
        f"At UMMEHIBA TECH, we build high-converting websites and 24/7 AI booking bots that help local services get 2x more daily customer calls.\n"
        f"Can I share a quick 1-minute free modern design mockup we prepared for your business?"
    )

    # Step 2: Follow-up (Day 3)
    step2 = (
        f"Hi {biz_name} team, following up on my previous message!\n"
        f"Most customers in {city_tag} check an official mobile page before calling. A sleek booking site stops them from choosing your competitors.\n"
        f"Would you like to take a look at the free preview layout?"
    )

    # Step 3: Break-up Close (Day 5 - Highest reply rate)
    step3 = (
        f"Hey team, I assume you're fully booked with jobs right now and not looking to expand customer bookings.\n"
        f"No worries at all! If you ever need a modern website or AI booking system later, feel free to keep my contact. Wishing you continued success!"
    )

    # Email Subject
    email_subject = f"Quick question regarding {biz_name} online bookings ({city_tag})"

    return email_subject, step1, step2, step3

def send_discord(lead):
    if not WEB_WEBHOOK:
        return

    wa_link = f"https://wa.me/{lead['wa_number']}" if lead['wa_number'] else None
    wa_display = f"[📲 Direct 1-Click WhatsApp Chat]({wa_link})" if wa_link else "Check Maps for Phone"
    
    sub, p1, p2, p3 = generate_multi_step_pitches(lead['name'], lead['city_tag'])

    embed = {
        "title": f"🚨 NEW HIGH-TICKET CLIENT LEAD! [{lead['city_tag']}]",
        "color": 0x00FF88,
        "fields": [
            {"name": "🏢 Business Name", "value": f"**{lead['name']}**", "inline": True},
            {"name": "💰 Target Deal Price", "value": f"`{lead['price_target']}`", "inline": True},
            {"name": "📞 Contact Number", "value": lead['phone'] if lead['phone'] else "Click link below", "inline": True},
            {"name": "💬 Instant WhatsApp Link", "value": wa_display, "inline": False},
            {"name": "✉️ Cold Email Subject", "value": f"`{sub}`", "inline": False},
            {"name": "1️⃣ Step 1: Initial Hook (Copy & Send Today)", "value": f"```{p1}```", "inline": False},
            {"name": "2️⃣ Step 2: Follow-Up Pitch (Send after 2-3 Days)", "value": f"```{p2}```", "inline": False},
            {"name": "3️⃣ Step 3: Final Break-Up Message (Send on Day 5)", "value": f"```{p3}```", "inline": False},
            {"name": "📍 Google Maps Listing Link", "value": f"[Open Business on Google Maps]({lead['link']})", "inline": False}
        ],
        "footer": {"text": "@UMMEHIBATECH • 24/7 Automated Deal Closer"}
    }

    try:
        requests.post(WEB_WEBHOOK, json={"embeds": [embed]}, timeout=15)
        print(f"[+] Sent full-campaign lead: {lead['name']}")
    except Exception as e:
        print(f"[!] Discord error: {e}")

def scrape_google_maps():
    seen = load_seen()
    total_found = 0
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

        for query, city_tag, price_target in selected_targets:
            print(f"\n[*] Hunting: {query} ({city_tag})")
            try:
                url = f"https://www.google.com/maps/search/{query.replace(' ', '+')}"
                page.goto(url, timeout=45000, wait_until="domcontentloaded")
                time.sleep(5)

                try:
                    accept_btn = page.query_selector('button:has-text("Accept all"), button:has-text("I agree"), form[action*="consent"] button')
                    if accept_btn:
                        accept_btn.click()
                        time.sleep(3)
                except:
                    pass

                # Scroll Sidebar to load results
                for _ in range(5):
                    page.evaluate('''() => {
                        const feed = document.querySelector('div[role="feed"]');
                        if (feed) feed.scrollTop += 2500;
                        else window.scrollBy(0, 2500);
                    }''')
                    time.sleep(2)

                cards = page.query_selector_all('div[role="feed"] > div > div[role="article"]')
                if not cards:
                    cards = page.query_selector_all('div.Nv2PK')

                print(f"[+] Found {len(cards)} listings for {query}")

                for card in cards:
                    try:
                        text_content = card.inner_text()
                        
                        # Website button check (Skip if already has website)
                        if "Website" in text_content or "🌐" in text_content:
                            continue

                        title_el = card.query_selector('div.fontHeadlineSmall') or card.query_selector('div[aria-label]')
                        name = title_el.inner_text().strip() if title_el else ""
                        
                        if not name or len(name) < 3 or name in seen:
                            continue

                        link_el = card.query_selector('a[href*="/maps/place/"]')
                        link = link_el.get_attribute('href') if link_el else page.url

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
                            "city_tag": city_tag,
                            "price_target": price_target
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
    
    if WEB_WEBHOOK:
        status_embed = {
            "title": "⚡ @UMMEHIBATECH MULTI-STEP ENGINE COMPLETE",
            "description": f"Round Mukammal!\n\n**Total Qualified Leads Found:** `{total_found}`\n\nDirect WhatsApp + Multi-step pitch sequence ready in Discord.",
            "color": 0x3498DB
        }
        try:
            requests.post(WEB_WEBHOOK, json={"embeds": [status_embed]}, timeout=10)
        except:
            pass

if __name__ == "__main__":
    scrape_google_maps()
