import os
import re
import json
import requests
from bs4 import BeautifulSoup

ASIN = "B0DK3XQFLW"
URL = f"https://www.amazon.fr/dp/{ASIN}"

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

STATE_FILE = "stock_state.json"

def notify(message):
    requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": message},
        timeout=20
    ).raise_for_status()

def check_stock():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
        "Accept-Language": "fr-FR,fr;q=0.9"
    }

    response = requests.get(URL, headers=headers, timeout=30)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    merchant = soup.select_one("#merchant-info")
    availability = soup.select_one("#availability")
    condition = soup.select_one("#condition")

    if not merchant or not availability or not condition:
        print("Informations Amazon insuffisantes : aucune alerte.")
        return

    merchant_text = merchant.get_text(" ", strip=True)
    availability_text = availability.get_text(" ", strip=True)
    condition_text = condition.get_text(" ", strip=True)

    sold_by_amazon = bool(re.search(
        r"Vendu par\s+Amazon(?:\b|[,.])",
        merchant_text,
        re.IGNORECASE
    ))

    shipped_by_amazon = bool(re.search(
        r"Expédié par\s+Amazon(?:\b|[,.])",
        merchant_text,
        re.IGNORECASE
    ))

    is_new = "neuf" in condition_text.lower()

    in_stock = (
        "en stock" in availability_text.lower()
        and "actuellement indisponible" not in availability_text.lower()
    )

    available = (
        sold_by_amazon
        and shipped_by_amazon
        and is_new
        and in_stock
    )

    previous_state = False

    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            previous_state = json.load(f).get("available", False)

    if available and not previous_state:
        notify(
            "🎉 LE LG ULTRAGEAR EST DISPONIBLE !\n\n"
            "Vendu par Amazon\n"
            "Expédié par Amazon\n"
            "État : Neuf\n\n"
            + URL
        )
        print("Alerte Telegram envoyée !")

    elif available:
        print("Toujours disponible : aucune nouvelle alerte.")

    else:
        print("Produit indisponible ou critères non vérifiés.")

    with open(STATE_FILE, "w") as f:
        json.dump({"available": available}, f)

if __name__ == "__main__":
    check_stock()
