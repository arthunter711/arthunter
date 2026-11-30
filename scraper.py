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
    # UK / London
    ("Locksmith London", "UK 🇬🇧", "£250 - £350"),
    ("Emergency Plumber London", "UK 🇬🇧", "£250 - £400"),
    ("Roofing Contractors London", "UK 🇬🇧", "£300 - £500"),
    ("Mobile Mechanic London", "UK 🇬🇧", "£200 - £300"),
    # Dubai
    ("AC Repair Dubai", "Dubai 🇦🇪", "$250 - $400"),
    ("Car Detailing Dubai", "Dubai 🇦🇪", "$250 - $350"),
    ("Movers and Packers Dubai", "Dubai 🇦🇪", "$300 - $450"),
    ("Painting Services Dubai", "Dubai 🇦🇪", "$200 - $350"),
    # USA
    ("Towing Service Miami", "USA 🇺🇸", "$300 - $500"),
    ("Roofing Contractor Houston", "USA 🇺🇸", "$400 - $600")
]

TWITTER_WEB_QUERIES = [
    ('https://search.yahoo.co.jp/realtime/search?p=%22need+a+website%22+-RT', 'Website Needed'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22need+a+web+developer%22+-RT', 'Web Dev Needed'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22looking+for+a+web+developer%22+-RT', 'Hiring Web Dev'),
    ('https://search.yahoo.co.jp/realtime/search?p=%22looking+for+website+designer%22+-RT', 'Web Designer Wanted')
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
    step1 = (
        f"Hello {biz_name} team! I found your business on Google in {city_tag} and noticed you don't have an official website linked.\n"
        f"At UMMEHIBA TECH, we build high-converting websites and 24/7 AI booking bots that help local services get 2x more daily customer calls.\n"
        f"Can I share a quick 1-minute free modern design mockup we prepared for your business?"
    )
    step2 = (
        f"Hi {biz_name} team, following up on my previous message!\n"
        f"Most customers in {city_tag} check an official mobile page before calling. A sleek booking site stops them from choosing competitors.\n"
        f"Would you like to take a look at the free preview layout?"
    )
    step3 = (
        f"Hey team, I assume you're fully booked with jobs right now and not looking to expand customer bookings.\n"
        f"No worries at all! If you ever need a modern website or AI booking system later, feel free to keep my contact. Wishing you continued success!"
    )
    email_sub = f"Quick question regarding {biz_name} online bookings ({city_tag})"
    return email_sub, step1, step2, step3

def send_maps_discord(lead):
    if not WEB_WEBHOOK:
        return

    wa_link = f"https://wa.me/{lead['wa_number']}" if lead['wa_number'] else None
    wa_display = f"[📲 Direct WhatsApp Chat]({wa_link})" if wa_link else "Check Maps for Phone"
    email_display = f"`{lead['email']}`" if lead['email'] else "Not on listing (Use WhatsApp / Call)"

    sub, p1, p2, p3 = generate_multi_step_pitches(lead['name'], lead['city_tag'])

    embed = {
        "title": f"🚨 NEW LOCAL BUSINESS CLIENT LEAD! [{lead['city_tag']}]",
        "color": 0x00FF88,
        "fields": [
            {"name": "🏢 Business Name", "value": f"**{lead['name']}**", "inline": True},
            {"name": "💰 Target Deal Price", "value": f"`{lead['price_target']}`", "inline": True},
            {"name": "📞 Contact Number", "value": lead['phone'] if lead['phone'] else "Check Maps link", "inline": True},
            {"name": "📧 Email Address", "value": email_display, "inline": True},
            {"name": "💬 Instant WhatsApp Link", "value": wa_display, "inline": False},
            {"name": "✉️ Cold Email Subject", "value": f"`{sub}`", "inline": False},
            {"name": "1️⃣ Step 1: Initial Hook (Copy & Send Today)", "value": f"```{p1}```", "inline": False},
            {"name": "2️⃣ Step 2: Follow-Up Pitch (Send Day 3)", "value": f"```{p2}```", "inline": False},
            {"name": "3️⃣ Step 3: Break-Up Close (Send Day 5)", "value": f"```{p3}```", "inline": False},
            {"name": "📍 Google Maps Listing Link", "value": f"[Open Business on Google Maps]({lead['link']})", "inline": False}
        ],
        "footer": {"text": "@UMMEHIBATECH • 24/7 Automated Web Hunter"}
    }

    try:
        requests.post(WEB_WEBHOOK, json={"embeds": [embed]}, timeout=15)
        print(f"[+] Sent Maps Lead: {lead['name']}")
    except Exception as e:
        print(f"[!] Discord error: {e}")

def send_twitter_web_discord(lead):
    if not WEB_WEBHOOK:
        return

    pitch = (
        f"Hi there! I saw your request regarding web development.\n"
        f"At UMMEHIBA TECH, we specialize in high-converting, modern, and ultra-fast websites tailored to your exact business needs.\n"
        f"Let me know your timeline and scope so we can share our portfolio and get started right away!"
    )

    embed = {
        "title": f"💻 NEW TWITTER WEB DEV LEAD! [@UMMEHIBATECH]",
        "url": lead['url'],
        "color": 0x3498DB,
        "fields": [
            {"name": "👤 Client Handle", "value": f"**@{lead['user']}**", "inline": True},
            {"name": "📌 Requirement", "value": lead['query_tag'], "inline": True},
            {"name": "📝 Client Tweet", "value": lead['text'][:300], "inline": False},
            {"name": "💡 Client Needs (Roman Urdu)", "value": "Twitter par is banday ko urgent website/developer chahiye. Link open karke direct DM karein!", "inline": False},
            {"name": "🎯 Ready-to-Send Outreach Pitch (English)", "value": f"```{pitch}```", "inline": False},
            {"name": "🔗 Tweet Link", "value": f"[Click Here to Open Tweet on X/Twitter]({lead['url']})", "inline": False}
        ],
        "footer": {"text": "@UMMEHIBATECH • Live Twitter Stream"}
    }

    try:
        requests.post(WEB_WEBHOOK, json={"embeds": [embed]}, timeout=15)
        print(f"[+] Sent Twitter Web Lead: @{lead['user']}")
    except Exception as e:
        print(f"[!] Discord error: {e}")

def scrape_google_maps(page, seen):
    found = 0
    selected_targets = random.sample(TARGET_NICHES, 2)

    for query, city_tag, price_target in selected_targets:
        try:
            print(f"[*] Maps Hunting: {query} ({city_tag})")
            url = f"https://www.google.com/maps/search/{query.replace(' ', '+')}"
            page.goto(url, timeout=45000, wait_until="domcontentloaded")
            time.sleep(5)

            try:
                accept_btn = page.query_selector('button:has-text("Accept all"), button:has-text("I agree"), form[action*="consent"] button')
                if accept_btn:
                    accept_btn.click()
                    time.sleep(2)
            except:
                pass

            # Scroll Sidebar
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

            for card in cards:
                try:
                    text_content = card.inner_text()
                    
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
                    
                    # Auto Email Extraction Regex
                    email_match = re.search(r'([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)', text_content)
                    email = email_match.group(1).strip() if email_match else None

                    wa_num = ""
                    if phone:
                        cleaned = clean_phone_for_wa(phone)
                        if len(cleaned) >= 8:
                            wa_num = cleaned

                    lead = {
                        "name": name,
                        "phone": phone,
                        "email": email,
                        "wa_number": wa_num,
                        "link": link,
                        "city_tag": city_tag,
                        "price_target": price_target
                    }

                    seen.add(name)
                    send_maps_discord(lead)
                    found += 1
                    time.sleep(1)

                except Exception as e:
                    continue

        except Exception as e:
            print(f"[!] Error in Maps: {e}")

    return found

def scrape_twitter_web(page, seen):
    found = 0
    query_url, query_tag = random.choice(TWITTER_WEB_QUERIES)

    try:
        print(f"[*] Hunting Twitter Web Clients: {query_tag}")
        page.goto(query_url, timeout=35000, wait_until="domcontentloaded")
        time.sleep(4)

        raw_leads = page.evaluate('''() => {
            const results = [];
            const links = document.querySelectorAll('a[href*="/status/"]');
            links.forEach(a => {
                const href = a.href || '';
                const m = href.match(/(?:twitter\.com|x\.com)\/([a-zA-Z0-9_]+)\/status\/(\d+)/);
                if (m) {
                    const card = a.closest('article') || a.closest('li') || a.parentElement.parentElement.parentElement;
                    const text = card ? card.innerText : '';
                    results.push({ user: m[1], tweet_id: m[2], url: href, text: text });
                }
            });
            return results;
        }''')

        for item in raw_leads:
            try:
                tweet_id = item['tweet_id']
                user = item['user']
                text = item['text']

                if tweet_id in seen or len(text) < 20:
                    continue

                # Filter out self-promo sellers
                if any(w in text.lower() for w in ["i am a web developer", "hire me", "portfolio:", "my services", "dm me for website"]):
                    continue

                clean_text = re.sub(r'https?://\S+', '', text).strip()

                lead = {
                    "user": user,
                    "tweet_id": tweet_id,
                    "url": f"https://x.com/{user}/status/{tweet_id}",
                    "text": clean_text,
                    "query_tag": query_tag
                }

                seen.add(tweet_id)
                send_twitter_web_discord(lead)
                found += 1
                time.sleep(1)

            except Exception as e:
                continue

    except Exception as e:
        print(f"[!] Error in Twitter Web Hunt: {e}")

    return found

def main():
    seen = load_seen()
    total_found = 0

    print("🚀 Launching Hybrid Web Agency Hunter (Google Maps + Twitter)...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
        context = browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36")
        page = context.new_page()

        total_found += scrape_google_maps(page, seen)
        total_found += scrape_twitter_web(page, seen)

        browser.close()

    save_seen(seen)

    if WEB_WEBHOOK:
        status_embed = {
            "title": "⚡ @UMMEHIBATECH DUAL-STREAM SCAN COMPLETE",
            "description": f"Round Mukammal!\n\n**Total Qualified Leads Found:** `{total_found}`\n\nGoogle Maps + Twitter Web Dev Streams Active.",
            "color": 0x3498DB
        }
        try:
            requests.post(WEB_WEBHOOK, json={"embeds": [status_embed]}, timeout=10)
        except:
            pass

if __name__ == "__main__":
    scrape_google_maps_and_twitter = main
    main()
