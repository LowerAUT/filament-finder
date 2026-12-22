from datetime import datetime
import json
import re
import urllib.request

SHOPIFY_STORES = [
    {
        "shop_name": "Filamentor",
        "base_url": "https://filamentor.at",
        "brand_label": "Filamentor",
        "default_ams": True,
    },
    {
        "shop_name": "Sunlu Store",
        "base_url": "https://store.sunlu.com",
        "brand_label": "Sunlu",
        "default_ams": True,
    },
    {
        "shop_name": "Elegoo EU",
        "base_url": "https://eu.elegoo.com",
        "brand_label": "Elegoo",
        "default_ams": False,
    },
    {
        "shop_name": "Anycubic EU",
        "base_url": "https://eu.anycubic.com",
        "brand_label": "Anycubic",
        "default_ams": False,
    },
    {
        "shop_name": "Eryone",
        "base_url": "https://eryone3d.com",
        "brand_label": "Eryone",
        "default_ams": False,
    },
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "de-AT,de;q=0.9,en;q=0.8",
}

USD_TO_EUR = 0.92

KNOWN_BRANDS = [
    "Polymaker",
    "eSUN",
    "Extrudr",
    "Fiberlogy",
    "Spectrum",
    "Prusament",
    "FormFutura",
    "Das Filament",
    "Bambu Lab",
    "Elegoo",
    "Sunlu",
    "Jayo",
    "Anycubic",
    "Creality",
    "Eryone",
    "Geeetech",
    "3DJake",
    "Fillamentum",
    "ColorFabb",
]


def detect_brand(title, fallback="3DJake"):
    low = title.lower()
    for b in KNOWN_BRANDS:
        if b.lower() in low:
            return b
    return fallback


def detect_material(title):
    upper = title.upper()
    for mat in ["PETG", "PLA+", "PLA", "ABS", "ASA", "TPU", "PA-CF", "PA", "PC"]:
        if mat in upper:
            return mat.replace("PLA+", "PLA")
    return None


def detect_weight_grams(title, variant_title, shopify_grams):
    text = f"{title} {variant_title}".lower()

    multi_kg = re.search(r"(\d+)\s*[x\*]\s*(\d+(?:[\.,]\d+)?)\s*kg", text)
    if multi_kg:
        count = int(multi_kg.group(1))
        kg = float(multi_kg.group(2).replace(",", "."))
        return int(count * kg * 1000)

    multi_g = re.search(r"(\d+)\s*[x\*]\s*(\d+)\s*g\b", text)
    if multi_g:
        return int(multi_g.group(1)) * int(multi_g.group(2))

    kg_match = re.search(r"\b(\d+(?:[\.,]\d+)?)\s*kg\b", text)
    if kg_match:
        kg = float(kg_match.group(1).replace(",", "."))
        if 0.2 <= kg <= 25:
            return int(kg * 1000)

    g_match = re.search(r"\b(\d{3,4})\s*g\b", text)
    if g_match:
        g = int(g_match.group(1))
        if 200 <= g <= 10000:
            return g

    if shopify_grams and 200 <= shopify_grams <= 12000:
        return int(shopify_grams)

    return 1000


def detect_spool_type(title, variant_title, default_ams):
    text = f"{title} {variant_title}".lower()
    if "refill" in text or "spoolless" in text:
        return "Refill", True
    if "cardboard" in text or "paper" in text or "pappe" in text:
        return "Pappspule", False
    return "Spule", default_ams


def clean_bambu_title(raw_text):
    cleaned = re.split(r"[€$]", raw_text)[0]
    for junk in [
        "Add to Cart",
        "In den Warenkorb",
        "Bulk Sale",
        "after bulk sale",
        "Sold out",
        "Ausverkauft",
        "New",
        "Neu",
        "Hot",
        "Sale",
    ]:
        cleaned = re.sub(re.escape(junk), "", cleaned, flags=re.IGNORECASE)
    cleaned = " ".join(cleaned.split()).strip(" -–|:")
    return cleaned


def fetch_shopify_products(shop_name, base_url, brand_label, default_ams=True):
    results = []
    page = 1
    max_pages = 5
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    while page <= max_pages:
        url = f"{base_url.rstrip('/')}/products.json?limit=250&page={page}"
        req = urllib.request.Request(url, headers=HEADERS)

        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                data = json.loads(response.read().decode("utf-8"))
        except Exception as e:
            print(f"[{shop_name}] Gestoppt auf Seite {page}: {e}")
            break

        products = data.get("products", [])
        if not products:
            break

        for product in products:
            title = product.get("title", "")
            material = detect_material(title)
            if not material:
                continue

            low_title = title.lower()
            if any(
                bad in low_title
                for bad in [
                    "printer",
                    "dryer",
                    "nozzle",
                    "build plate",
                    "sheet",
                    "spare",
                    "gift card",
                ]
            ):
                continue

            handle = product.get("handle", "")
            for variant in product.get("variants", []):
                price_str = variant.get("price")
                if not price_str:
                    continue

                price = float(price_str)
                if price <= 0.5:
                    continue

                variant_title = variant.get("title", "")
                available = variant.get("available", True)
                weight_g = detect_weight_grams(
                    title, variant_title, variant.get("grams", 0)
                )
                price_per_kg = round((price / weight_g) * 1000, 2)
                spool_type, ams_ok = detect_spool_type(
                    title, variant_title, default_ams
                )

                if price_per_kg < 3.0 or price_per_kg > 150.0:
                    continue

                results.append({
                    "id": f"{brand_label}_{variant.get('id', handle)}",
                    "brand": brand_label,
                    "name": title,
                    "material": material,
                    "color": (
                        variant_title
                        if variant_title != "Default Title"
                        else "Standard"
                    ),
                    "price": round(price, 2),
                    "weight_g": weight_g,
                    "price_per_kg": price_per_kg,
                    "spool_type": spool_type,
                    "ams_compatible": ams_ok,
                    "available": available,
                    "shop": shop_name,
                    "url": f"{base_url.rstrip('/')}/products/{handle}",
                    "updated_at": now_str,
                })

        if len(products) < 250:
            break
        page += 1

    print(f"[{shop_name}] {len(results)} saubere Filament-Varianten geladen.")
    return results


def fetch_bambu_lab_playwright():
    results = []
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    url = "https://eu.store.bambulab.com/de/collections/bambu-lab-3d-printer-filament"

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("[Bambu Lab] Playwright nicht installiert – übersprungen.")
        return results

    js_script = (
        "() => {"
        "  const links = Array.from(document.querySelectorAll('a[href*=\"/products/\"]'));"
        "  const seen = new Set();"
        "  const items = [];"
        "  for (const a of links) {"
        "    const href = a.href;"
        "    if (seen.has(href)) continue;"
        "    seen.add(href);"
        "    let el = a;"
        "    let foundText = '';"
        "    for (let i = 0; i < 4 && el; i++) {"
        "      const t = (el.innerText || '').trim();"
        "      if (t.includes('€') || t.includes('$')) {"
        "        foundText = t;"
        "        break;"
        "      }"
        "      el = el.parentElement;"
        "    }"
        "    if (foundText) items.push({ href, text: foundText });"
        "  }"
        "  return { totalLinks: seen.size, items };"
        "}"
    )

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=HEADERS["User-Agent"],
                locale="de-DE",
                timezone_id="Europe/Vienna",
                viewport={"width": 1280, "height": 900},
            )
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(4000)

            for _ in range(8):
                page.mouse.wheel(0, 2200)
                page.wait_for_timeout(900)
                for btn_text in ["Load More", "Show More", "Mehr anzeigen"]:
                    btn = page.locator(f"button:has-text('{btn_text}')")
                    if btn.count() > 0 and btn.first.is_visible():
                        try:
                            btn.first.click(timeout=2000)
                            page.wait_for_timeout(1500)
                        except Exception:
                            pass

            print(f"[Bambu Lab] Seitentitel: {page.title()}")
            cards = page.evaluate(js_script)
            print(
                f"[Bambu Lab] Gefundene /products/-Links: {cards['totalLinks']} |"
                f" Mit Preis: {len(cards['items'])}"
            )
            browser.close()

        for card in cards["items"]:
            text = card["text"]
            title = clean_bambu_title(text)
            if not title:
                continue

            material = detect_material(title) or detect_material(text)
            if not material:
                continue

            price_match = re.search(
                r"(\d+[.,]\d{2})\s*[€$]|[€$]\s*(\d+[.,]\d{2})", text
            )
            if not price_match:
                continue
            price_str = (price_match.group(1) or price_match.group(2)).replace(
                ",", "."
            )
            price = float(price_str)
            if price < 5.0 or price > 150.0:
                continue

            is_usd = "$" in text and "€" not in text
            if is_usd:
                price = round(price * USD_TO_EUR, 2)
                shop_label = "Bambu Lab (US→EUR)"
            else:
                shop_label = "Bambu Lab EU"

            weight_g = detect_weight_grams(title, text, 1000)
            price_per_kg = round((price / weight_g) * 1000, 2)
            if price_per_kg < 3.0 or price_per_kg > 150.0:
                continue

            spool_type, ams_ok = detect_spool_type(title, text, True)

            results.append({
                "id": f"BambuLab_{abs(hash(card['href']))}",
                "brand": "Bambu Lab",
                "name": title,
                "material": material,
                "color": "Siehe Shop",
                "price": round(price, 2),
                "weight_g": weight_g,
                "price_per_kg": price_per_kg,
                "spool_type": spool_type,
                "ams_compatible": ams_ok,
                "available": True,
                "shop": shop_label,
                "url": card["href"],
                "updated_at": now_str,
            })

        print(f"[Bambu Lab] {len(results)} saubere Produkte geladen.")
    except Exception as e:
        print(f"[Bambu Lab] Fehler: {e}")

    return results


def fetch_3djake_playwright():
    results = []
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    urls = [
        "https://www.3djake.at/filamente?f%5B0%5D=b%3A101&f%5B1%5D=b%3A138",
        "https://www.3djake.at/filamente",
    ]

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("[3DJake] Playwright nicht installiert – übersprungen.")
        return results

    js_script = (
        "() => {"
        "  const items = [];"
        "  const seen = new Set();"
        "  const links = Array.from(document.querySelectorAll('a[href]'));"
        "  for (const a of links) {"
        "    const href = a.href;"
        "    if (!href.includes('3djake.at/') || seen.has(href)) continue;"
        "    if (href.includes('?') || href.includes('#')) continue;"
        "    let el = a;"
        "    let foundText = '';"
        "    for (let i = 0; i < 4 && el; i++) {"
        "      const t = (el.innerText || '').trim();"
        "      if (t.includes('€') && t.length > 15 && t.length < 250) {"
        "        foundText = t;"
        "        break;"
        "      }"
        "      el = el.parentElement;"
        "    }"
        "    if (foundText) {"
        "      seen.add(href);"
        "      items.push({ href, text: foundText });"
        "    }"
        "  }"
        "  return items;"
        "}"
    )

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=HEADERS["User-Agent"],
                locale="de-AT",
                timezone_id="Europe/Vienna",
                viewport={"width": 1280, "height": 900},
            )
            page = context.new_page()

            for page_url in urls:
                page.goto(page_url, wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(3500)
                for _ in range(4):
                    page.mouse.wheel(0, 2000)
                    page.wait_for_timeout(800)

                print(f"[3DJake] Seitentitel: {page.title()}")
                items = page.evaluate(js_script)
                print(f"[3DJake] Gefundene Preis-Einträge auf Seite: {len(items)}")

                if items:
                    for card in items:
                        text = card["text"]
                        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
                        if not lines:
                            continue

                        title = next(
                            (ln for ln in lines if detect_material(ln)), lines[0]
                        )
                        material = detect_material(title) or detect_material(text)
                        if not material:
                            continue

                        price_match = re.search(
                            r"(\d+[.,]\d{2})\s*€|€\s*(\d+[.,]\d{2})", text
                        )
                        if not price_match:
                            continue
                        price_str = (
                            price_match.group(1) or price_match.group(2)
                        ).replace(",", ".")
                        price = float(price_str)
                        if price < 5.0 or price > 200.0:
                            continue

                        brand = detect_brand(f"{title} {text}", fallback="3DJake")
                        weight_g = detect_weight_grams(title, text, 1000)
                        price_per_kg = round((price / weight_g) * 1000, 2)
                        if price_per_kg < 3.0 or price_per_kg > 150.0:
                            continue

                        spool_type, ams_ok = detect_spool_type(title, text, False)
                        results.append({
                            "id": f"3DJake_{abs(hash(card['href']))}",
                            "brand": brand,
                            "name": title[:90],
                            "material": material,
                            "color": "Siehe Shop",
                            "price": round(price, 2),
                            "weight_g": weight_g,
                            "price_per_kg": price_per_kg,
                            "spool_type": spool_type,
                            "ams_compatible": ams_ok,
                            "available": True,
                            "shop": "3DJake AT",
                            "url": card["href"],
                            "updated_at": now_str,
                        })
                    break

            browser.close()

        print(f"[3DJake] {len(results)} saubere Produkte geladen.")
    except Exception as e:
        print(f"[3DJake] Fehler: {e}")

    return results


if __name__ == "__main__":
    all_filaments = []

    for store in SHOPIFY_STORES:
        all_filaments.extend(
            fetch_shopify_products(
                store["shop_name"],
                store["base_url"],
                store["brand_label"],
                store["default_ams"],
            )
        )

    all_filaments.extend(fetch_bambu_lab_playwright())
    all_filaments.extend(fetch_3djake_playwright())

    all_filaments.sort(key=lambda x: x["price_per_kg"])

    with open("filaments.json", "w", encoding="utf-8") as f:
        json.dump(all_filaments, f, ensure_ascii=False)

    print(
        f"Fertig! {len(all_filaments)} Einträge insgesamt in filaments.json"
        " gespeichert."
    )
