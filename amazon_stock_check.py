import argparse
import json
import os
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ASIN = "B0DK3XQFLW"
URL = f"https://www.amazon.fr/dp/{ASIN}"
STATE_FILE = Path("stock_state.json")

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")


def notify(message: str) -> None:
    if not BOT_TOKEN or not CHAT_ID:
        raise RuntimeError(
            "Secrets TELEGRAM_BOT_TOKEN et/ou TELEGRAM_CHAT_ID manquants."
        )

    response = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": message, "disable_web_page_preview": False},
        timeout=20,
    )
    response.raise_for_status()


def read_previous_state() -> bool:
    if not STATE_FILE.exists():
        return False

    try:
        with STATE_FILE.open("r", encoding="utf-8") as file:
            return bool(json.load(file).get("available", False))
    except (OSError, json.JSONDecodeError, AttributeError):
        return False


def check_stock() -> None:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
    }

    response = requests.get(URL, headers=headers, timeout=30)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    page_text = soup.get_text(" ", strip=True).lower()

    # En cas de CAPTCHA ou de page anti-robot, ne jamais envoyer d'alerte.
    blocked_markers = (
        "saisissez les caractères que vous voyez ci-dessous",
        "entrez les caractères",
        "robot check",
        "captcha",
    )
    if any(marker in page_text for marker in blocked_markers):
        print("Amazon a affiché une vérification anti-robot : contrôle ignoré.")
        return

    # Les informations vendeur doivent provenir du bloc d'achat, pas d'une
    # autre offre ou d'une recommandation présente ailleurs sur la page.
    merchant_parts = []
    for selector in (
        "#merchant-info",
        "#tabular-buybox",
        "#desktop_qualifiedBuybox",
        "#buybox",
        "#buybox_feature_div",
    ):
        for node in soup.select(selector):
            text = node.get_text(" ", strip=True)
            if text:
                merchant_parts.append(text)

    if not merchant_parts:
        print("Informations vendeur absentes : aucune alerte.")
        return

    merchant_text = " ".join(merchant_parts).lower()

    # Validation stricte : Amazon doit être explicitement identifié comme
    # vendeur ET comme expéditeur. Une offre Marketplace ne passe pas.
    sold_by_amazon = bool(
        re.search(r"vendu\s+par\s+amazon\b", merchant_text)
        or re.search(r"vendu\s+et\s+expédié\s+par\s+amazon\b", merchant_text)
    )
    shipped_by_amazon = bool(
        re.search(r"expédié\s+par\s+amazon\b", merchant_text)
        or re.search(r"vendu\s+et\s+expédié\s+par\s+amazon\b", merchant_text)
    )

    availability_parts = []
    for selector in (
        "#availability",
        "#availabilityInsideBuyBox_feature_div",
    ):
        for node in soup.select(selector):
            text = node.get_text(" ", strip=True)
            if text:
                availability_parts.append(text)

    if not availability_parts:
        print("Disponibilité non vérifiable : aucune alerte.")
        return

    availability_text = " ".join(availability_parts).lower()
    in_stock = (
        "en stock" in availability_text
        and "actuellement indisponible" not in availability_text
        and "indisponible" not in availability_text
    )

    available = sold_by_amazon and shipped_by_amazon and in_stock

    previous_state = read_previous_state()

    if available and not previous_state:
        price_node = soup.select_one("span.a-price span.a-offscreen")
        price = price_node.get_text(strip=True) if price_node else "Prix à vérifier sur Amazon"

        notify(
            "LG ULTRAGEAR OLED 32GS95UV-B DISPONIBLE !\n\n"
            f"Prix : {price}\n"
            "Vendu par : Amazon\n"
            "Expédié par : Amazon\n"
            "État : offre Amazon correspondant aux critères\n\n"
            f"{URL}"
        )
        print("Alerte Telegram envoyée.")

    elif available:
        print("Produit toujours disponible chez Amazon : aucune nouvelle alerte.")
    else:
        print(
            "Pas d'alerte : stock absent ou vendeur/expéditeur différent d'Amazon."
        )

    # Ne sauvegarder l'état qu'après une page correctement analysée.
    with STATE_FILE.open("w", encoding="utf-8") as file:
        json.dump({"available": available}, file)


def send_test_telegram() -> None:
    """Envoie un message de test sans consulter Amazon ni modifier l’état du stock."""
    notify(
        "TEST DE L’ALERTE AMAZON\n\n"
        "La connexion Telegram fonctionne.\n"
        "Ce message est un test : aucune disponibilité réelle n’est confirmée.\n\n"
        f"Produit surveillé : {URL}"
    )
    print("Message de test Telegram envoyé.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--test-telegram",
        action="store_true",
        help="Envoie un message de test Telegram sans vérifier Amazon.",
    )
    args = parser.parse_args()

    if args.test_telegram:
        send_test_telegram()
    else:
        check_stock()
