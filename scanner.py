import os
import json
import time
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
SCAN_INTERVAL = 300  # Sekunden zwischen Scans (5 Minuten)

seen_listings = set()

session = requests.Session()
session.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "de-DE,de;q=0.9",
    "Referer": "https://www.ebay.de/",
})


def init_session():
    print("[INIT] Verbinde mit eBay...")
    session.get("https://www.ebay.de/", timeout=10)


def send_telegram(message: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"}, timeout=10)


def parse_price(price_str: str) -> float | None:
    try:
        cleaned = price_str.replace("EUR", "").replace("€", "").replace(".", "").replace(",", ".").strip()
        return float(cleaned)
    except ValueError:
        return None


def is_excluded(title: str, exclude_keywords: list[str]) -> bool:
    title_lower = title.lower()
    return any(kw.lower() in title_lower for kw in exclude_keywords)


def scan_ebay(card: dict) -> list[dict]:
    query = card["search_query"].replace(" ", "+")
    url = f"https://www.ebay.de/sch/i.html?_nkw={query}&LH_BIN=1&_sop=10"

    try:
        response = session.get(url, timeout=15)
        response.raise_for_status()
    except requests.RequestException as e:
        print(f"[FEHLER] {card['name']}: {e}")
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    results = []

    for item in soup.select(".srp-results li.s-card"):
        title_el = item.select_one(".s-card__title")
        price_el = item.select_one(".s-card__price")
        link_el = item.select_one("a.s-card__link")

        if not title_el or not price_el or not link_el:
            continue

        title = title_el.get_text(strip=True)
        price = parse_price(price_el.get_text(strip=True))
        link = link_el["href"].split("?")[0]

        if price is None:
            continue

        results.append({"title": title, "price": price, "link": link})

    return results


def check_cards(cards: list[dict]):
    for card in cards:
        print(f"[SCAN] {card['name']} (max. {card['max_price']}€)")
        listings = scan_ebay(card)
        exclude = card.get("exclude_keywords", [])

        for listing in listings:
            if listing["link"] in seen_listings:
                continue

            if is_excluded(listing["title"], exclude):
                print(f"[FILTER] {listing['title'][:60]}")
                continue

            if listing["price"] <= card["max_price"]:
                seen_listings.add(listing["link"])
                message = (
                    f"🔥 <b>Günstiges Angebot gefunden!</b>\n\n"
                    f"🃏 <b>Karte:</b> {card['name']}\n"
                    f"📋 <b>Titel:</b> {listing['title']}\n"
                    f"💰 <b>Preis:</b> {listing['price']:.2f}€ (max. {card['max_price']:.0f}€)\n"
                    f"🔗 <a href=\"{listing['link']}\">Zum Angebot</a>"
                )
                send_telegram(message)
                print(f"[TREFFER] {listing['title'][:60]} — {listing['price']:.2f}€")
            else:
                print(f"[SKIP] {listing['title'][:60]} — {listing['price']:.2f}€")


def main():
    print("Pokemon eBay Scanner gestartet.")
    init_session()
    send_telegram("✅ <b>Pokemon Scanner gestartet!</b>\nIch benachrichtige dich bei günstigen Angeboten.")

    with open("cards.json", encoding="utf-8") as f:
        cards = json.load(f)

    while True:
        check_cards(cards)
        print(f"[WARTE] Nächster Scan in {SCAN_INTERVAL // 60} Minuten...\n")
        time.sleep(SCAN_INTERVAL)


if __name__ == "__main__":
    main()
