from datetime import datetime
from zoneinfo import ZoneInfo
AT_TZ = ZoneInfo("Europe/Vienna")
import json
import os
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
    {
        "shop_name": "Polymaker (US→EUR)",
        "base_url": "https://shop.polymaker.com",
        "brand_label": "Polymaker",
        "default_ams": False,
        "is_usd": True,
    },
    {
        "shop_name": "eSUN (US→EUR)",
        "base_url": "https://esun3dstore-com.myshopify.com",
        "brand_label": "eSUN",
        "default_ams": False,
        "is_usd": True,
    },
    {
        "shop_name": "BIQU (US→EUR)",
        "base_url": "https://biqu.equipment",
        "brand_label": "BIQU",
        "default_ams": False,
        "is_usd": True,
        "skip_filaments": True,  # Nur Build Plates & Nozzles für P1S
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

NON_FILAMENT_KEYWORDS = [
    "printer", "dryer", "nozzle", "build plate", "sheet", "spare",
    "gift card", "hotend", "extruder", "board", "mainboard", "motherboard",
    "pcb", "screen", "display", "touch", "fan", "cooler", "motor", "stepper",
    "belt", "gear", "bearing", "sensor", "probe", "driver", "cable", "wire",
    "adapter", "heater", "thermistor", "toolhead", "screw", "bolt", "rail",
    "enclosure", "camera", "led", "light", "panda", "module", "upgrade"
]

KNOWN_SUB_BRANDS = [
    "3DJake", "Bambu Lab", "Polymaker", "PolyTerra", "PolyLite", "PolyMax",
    "eSUN", "Elegoo", "Sunlu", "Anycubic", "Eryone", "Prusament", "Extrudr",
    "Fiberlogy", "FormFutura", "Spectrum", "Creality", "ColorFabb", "Overture",
    "JayO", "Tinmorry", "Nobufil", "Bavaria Filaments", "Das Filament",
    "AzureFilm", "Raise3D", "PrimaValue", "PrimaSelect"
]

COLOR_KEYWORDS = [
    "Schwarz", "Black", "Weiß", "Weiss", "White", "Grau", "Grey", "Gray",
    "Silber", "Silver", "Rot", "Red", "Blau", "Blue", "Grün", "Gruen", "Green",
    "Olive", "Oliv", "Gelb", "Yellow", "Gold", "Orange", "Pink", "Rosa",
    "Magenta", "Lila", "Purple", "Violett", "Violet", "Braun", "Brown",
    "Beige", "Sand", "Transparent", "Clear", "Natur", "Natural", "Cyan",
    "Navy", "Mint", "Lime", "Bronze", "Kupfer", "Copper", "Neon", "Glitter",
    "Galaxy", "Marble", "Marmor", "Wood", "Holz", "Sakura", "Peach", "Coral",
    "Charcoal", "Ivory", "Lavender", "Turquoise", "Türkis", "Tuerkis"
]


def detect_material(title):
  """Erkennt Material nur als eigenständiges Wort (verhindert Treffer in 'PCB', 'Pack', 'Panda' usw.)."""
  upper = title.upper()
  for mat in ["PETG", "PLA+", "PLA", "ABS", "ASA", "TPU", "PA-CF", "PA", "PC"]:
    if mat == "PLA+":
      if re.search(r"\bPLA\+", upper):
        return "PLA"
    elif re.search(rf"\b{re.escape(mat)}\b", upper):
      return mat
  return None


def detect_sub_brand(title):
  low = title.lower()
  for sb in KNOWN_SUB_BRANDS:
    if sb.lower() in low:
      return sb
  return None


def extract_color_from_text(name, url=""):
  """Versucht die Farbe aus dem Produktnamen oder dem URL-Slug auszulesen."""
  slug = url.split("?")[0].rstrip("/").split("/")[-1].replace("-", " ")
  combined = f"{name} {slug}"
  for col in COLOR_KEYWORDS:
    if re.search(rf"\b{re.escape(col)}\b", combined, flags=re.IGNORECASE):
      return col.capitalize()
  return "Siehe Shop"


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


def detect_accessory(title, variant_title):
  """Erkennt P1S-kompatible Build Plates und Nozzles/Hotends."""
  text = f"{title} {variant_title}".lower()

  if any(
      bad in text
      for bad in [
          "a1 mini", "180x180", "180*180", "neptune", "kobra", "ender",
          "prusa", "voron", "centauri", "saturn", "mars", "resin",
      ]
  ):
    return None, None

  is_p1s_size = any(
      k in text
      for k in ["p1s", "p1p", "x1c", "x1e", "x1", "p1", "256", "257", "bambu"]
  )

  if any(
      k in text
      for k in [
          "build plate", "cryogrip", "pei plate", "pei sheet", "supertack",
          "cool plate", "effect plate", "peo", "pey", "pet sheet",
          "smooth plate", "textured plate", "druckplatte",
      ]
  ):
    if not is_p1s_size:
      return None, None
    subtype = "Sonstige"
    if "cryogrip" in text or "cool" in text or "supertack" in text:
      subtype = "Cool / CryoGrip"
    elif "textured" in text:
      subtype = "Textured PEI"
    elif "smooth" in text:
      subtype = "Smooth PEI"
    elif any(k in text for k in ["peo", "pey", "effect", "holographic"]):
      subtype = "Effektplatte"
    return "plate", subtype

  if any(k in text for k in ["nozzle", "hotend", "düse"]):
    if not is_p1s_size:
      return None, None
    size_match = re.search(r"(0\.\d)\s*mm", text)
    subtype = f"{size_match.group(1)} mm" if size_match else "Hotend / Düse"
    if "hardened" in text:
      subtype += " (Hardened)"
    return "nozzle", subtype

  return None, None


def clean_bambu_title(raw_text):
  cleaned = re.split(r"[€$]", raw_text)[0]
  for junk in [
      "Add to Cart", "In den Warenkorb", "Bulk Sale", "after bulk sale",
      "Sold out", "Ausverkauft", "New", "Neu", "Hot", "Sale",
  ]:
    cleaned = re.sub(re.escape(junk), "", cleaned, flags=re.IGNORECASE)
  cleaned = " ".join(cleaned.split()).strip(" -–|:")
  return cleaned


def is_single_spool(item):
  if item.get("is_bulk_price"):
    return False
  if item.get("weight_g", 0) > 1200:
    return False
  text = f"{item.get('name', '')} {item.get('color', '')}".lower()
  return not re.search(
      r"\b(\d+\s*pack|\d+\s*rolls?|\d+\s*spools?|\d+\s*spulen|\d+\s*x\s*\d+|bundle|bulk|multi|value\s*pack|combo|kit|set)\b",
      text,
  )


def fetch_shopify_products(
    shop_name,
    base_url,
    brand_label,
    default_ams=True,
    is_usd=False,
    skip_filaments=False,
):
  filaments = []
  accessories = []
  page = 1
  max_pages = 5
  now_str = datetime.now(AT_TZ).strftime("%d-%m-%Y %H:%M")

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
      handle = product.get("handle", "")
      low_title = title.lower()

      acc_cat, acc_sub = detect_accessory(title, "")
      if acc_cat:
        for variant in product.get("variants", []):
          price_str = variant.get("price")
          if not price_str:
            continue
          price = float(price_str)
          if price <= 1.0 or price > 250.0:
            continue

          compare_str = variant.get("compare_at_price")
          base_price = None
          if compare_str:
            try:
              cp = float(compare_str)
              if cp > price:
                base_price = cp
            except ValueError:
              pass

          if is_usd:
            price = round(price * USD_TO_EUR, 2)
            if base_price is not None:
              base_price = round(base_price * USD_TO_EUR, 2)

          variant_title = variant.get("title", "")
          v_cat, v_sub = detect_accessory(title, variant_title)
          if not v_cat:
            continue

          entry = {
              "id": f"ACC_{brand_label}_{variant.get('id', handle)}",
              "category": v_cat,
              "subtype": v_sub or acc_sub,
              "brand": brand_label,
              "name": title,
              "variant": (
                  variant_title
                  if variant_title != "Default Title"
                  else "Standard"
              ),
              "price": round(price, 2),
              "available": variant.get("available", True),
              "shop": shop_name,
              "url": f"{base_url.rstrip('/')}/products/{handle}",
              "updated_at": now_str,
          }
          if base_price is not None:
            entry["base_price"] = round(base_price, 2)
          accessories.append(entry)
        continue

      if skip_filaments:
        continue

      material = detect_material(title)
      if not material:
        continue

      if any(bad in low_title for bad in NON_FILAMENT_KEYWORDS):
        continue

      for variant in product.get("variants", []):
        price_str = variant.get("price")
        if not price_str:
          continue

        price = float(price_str)
        if price <= 0.5:
          continue

        compare_str = variant.get("compare_at_price")
        base_price = None
        if compare_str:
          try:
            cp = float(compare_str)
            if cp > price:
              base_price = cp
          except ValueError:
            pass

        if is_usd:
          price = round(price * USD_TO_EUR, 2)
          if base_price is not None:
            base_price = round(base_price * USD_TO_EUR, 2)

        variant_title = variant.get("title", "")
        available = variant.get("available", True)
        weight_g = detect_weight_grams(
            title, variant_title, variant.get("grams", 0)
        )
        price_per_kg = round((price / weight_g) * 1000, 2)
        base_price_per_kg = (
            round((base_price / weight_g) * 1000, 2)
            if base_price is not None
            else None
        )
        spool_type, ams_ok = detect_spool_type(
            title, variant_title, default_ams
        )

        if price_per_kg < 3.0 or price_per_kg > 150.0:
          continue

        entry = {
            "id": f"{brand_label}_{variant.get('id', handle)}",
            "brand": brand_label,
            "name": title,
            "material": material,
            "color": (
                variant_title if variant_title != "Default Title" else "Standard"
            ),
            "price": round(price, 2),
            "weight_g": weight_g,
            "price_per_kg": price_per_kg,
            "spool_type": spool_type,
            "ams_compatible": ams_ok,
            "available": available,
            "is_bulk_price": False,
            "shop": shop_name,
            "url": f"{base_url.rstrip('/')}/products/{handle}",
            "updated_at": now_str,
        }
        if base_price is not None:
          entry["base_price"] = round(base_price, 2)
          entry["base_price_per_kg"] = base_price_per_kg

        filaments.append(entry)

    if len(products) < 250:
      break
    page += 1

  print(
      f"[{shop_name}] {len(filaments)} Filamente | {len(accessories)}"
      " Plates/Nozzles geladen."
  )
  return filaments, accessories


def fetch_bambu_lab_playwright():
  results = []
  now_str = datetime.now(AT_TZ).strftime("%d-%m-%Y %H:%M")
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
      page.wait_for_timeout(6000)

      for _ in range(8):
        page.mouse.wheel(0, 2200)
        page.wait_for_timeout(900)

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

      is_bulk = "bulk" in text.lower()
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
          "is_bulk_price": is_bulk,
          "shop": shop_label,
          "url": card["href"],
          "updated_at": now_str,
      })

    print(f"[Bambu Lab] {len(results)} saubere Produkte geladen.")
  except Exception as e:
    print(f"[Bambu Lab] Fehler: {e}")

  return results


def fetch_3djake_playwright():
  """Ruft 3DJake AT (1,75 mm, nach Preis aufsteigend, bis zu 5 Seiten pro Material) mit vollem Produktnamen & Farbe ab."""
  results = []
  seen_urls = set()
  now_str = datetime.now(AT_TZ).strftime("%d-%m-%dY %H:%M")
  max_pages = 5

  searches = [
      ("PLA", "https://www.3djake.at/suche?keyword=PLA+Filament+1.75&sort=price-asc"),
      ("PETG", "https://www.3djake.at/suche?keyword=PETG+Filament+1.75&sort=price-asc"),
      ("ABS", "https://www.3djake.at/suche?keyword=ABS+Filament+1.75&sort=price-asc"),
      ("ASA", "https://www.3djake.at/suche?keyword=ASA+Filament+1.75&sort=price-asc"),
      ("TPU", "https://www.3djake.at/suche?keyword=TPU+Filament+1.75&sort=price-asc"),
  ]

  try:
    from playwright.sync_api import sync_playwright
  except ImportError:
    print("[3DJake AT] Playwright nicht installiert – übersprungen.")
    return results

  js_dismiss_modals = """
  () => {
    const selectors = ['#gbChangeCountryModal', '.js-modalWrap', '.modal-backdrop', '.modal--loaded'];
    for (const sel of selectors) {
      document.querySelectorAll(sel).forEach(el => el.remove());
    }
    document.body.classList.remove('modal-open', 'no-scroll');
    document.body.style.overflow = 'auto';
  }
  """

  js_extract = """
  () => {
    const out = [];
    const seen = new Set();

    const euroCount = (document.body.innerText.match(/€/g) || []).length;

    // 1. JSON-LD auswerten
    const scripts = Array.from(document.querySelectorAll('script[type="application/ld+json"]'));
    for (const s of scripts) {
      try {
        const data = JSON.parse(s.textContent || '{}');
        const list = data['@type'] === 'ItemList' && Array.isArray(data.itemListElement)
          ? data.itemListElement
          : [];
        for (const el of list) {
          const item = el.item || el;
          if (!item || !item.name) continue;
          const offers = item.offers || {};
          const price = parseFloat(String(offers.price || offers.lowPrice || '').replace(',', '.'));
          if (!price || isNaN(price)) continue;
          const url = String(item.url || '').trim();
          if (url) seen.add(url);
          out.push({
            name: String(item.name).trim(),
            url: url,
            price: price,
            sub_brand: item.brand && item.brand.name ? String(item.brand.name).trim() : '',
            available: !String(offers.availability || '').toLowerCase().includes('outofstock')
          });
        }
      } catch (e) {}
    }

    // 2. Direkte Produktkarten-Selektoren (alle Textzeilen vor dem €-Preis zusammensetzen!)
    const cards = Array.from(document.querySelectorAll('article, [data-product-id], .productBox, .product-box, .js-product-list-item, li[class*="product"]'));
    for (const card of cards) {
      const a = card.querySelector('a[href]');
      if (!a) continue;
      const href = a.href || '';
      if (!href.includes('3djake.at/') || seen.has(href)) continue;
      if (href.includes('/suche') || href.includes('/search') || href.includes('/konto') || href.includes('/warenkorb') || href.includes('/info/')) continue;

      const txt = (card.innerText || '').trim();
      const priceMatches = [...txt.matchAll(/(\\d{1,3}[.,]\\d{2})\\s*€|€\\s*(\\d{1,3}[.,]\\d{2})/g)];
      if (priceMatches.length === 0) continue;

      let price = null;
      for (const m of priceMatches) {
        const val = parseFloat((m[1] || m[2]).replace(',', '.'));
        if (val >= 5 && val <= 150) {
          if (price === null || val < price) price = val;
        }
      }
      if (!price) continue;

      // Alle sinnvollen Textzeilen vor dem Preis zusammenfügen (damit nicht nur "Elegoo" übrig bleibt)
      const beforePrice = txt.split(/\\d{1,3}[.,]\\d{2}\\s*€|€\\s*\\d{1,3}[.,]\\d{2}/)[0] || '';
      const lines = beforePrice.split('\\n')
        .map(l => l.trim())
        .filter(l => l.length > 1 && !/^(neu|new|sale|top|bestseller|aktion|rabatt|ab|statt|\\d+[.,]?\\d*%?)$/i.test(l));

      let title = lines.slice(0, 3).join(' · ').trim();
      if (!title || title.length < 5) {
        title = (a.getAttribute('title') || a.innerText || '').trim().split('\\n')[0].trim();
      }
      if (title.length < 5 || title.includes('€')) continue;

      seen.add(href);
      out.push({
        name: title,
        url: href,
        price: price,
        sub_brand: '',
        available: !txt.toLowerCase().includes('ausverkauft')
      });
    }

    // 3. Fallback über alle Links
    if (out.length < 15) {
      const links = Array.from(document.querySelectorAll('a[href]'));
      for (const a of links) {
        const href = a.href || '';
        if (!href.includes('3djake.at/') || seen.has(href)) continue;
        if (href.includes('/suche') || href.includes('/search') || href.includes('/konto') || href.includes('/warenkorb') || href.includes('/info/') || href.endsWith('/')) continue;

        let el = a;
        let price = null;
        let containerText = '';
        for (let i = 0; i < 6 && el; i++) {
          const txt = (el.innerText || '').trim();
          const m = txt.match(/(\\d{1,3}[.,]\\d{2})\\s*€|€\\s*(\\d{1,3}[.,]\\d{2})/);
          if (m && txt.length < 1200) {
            price = parseFloat((m[1] || m[2]).replace(',', '.'));
            containerText = txt;
            break;
          }
          el = el.parentElement;
        }

        if (!price || price < 5 || price > 150) continue;

        const beforePrice = containerText.split(/\\d{1,3}[.,]\\d{2}\\s*€|€\\s*\\d{1,3}[.,]\\d{2}/)[0] || '';
        const lines = beforePrice.split('\\n')
          .map(l => l.trim())
          .filter(l => l.length > 1 && !/^(neu|new|sale|top|bestseller|aktion|rabatt|ab|statt)$/i.test(l));
        const title = (lines.slice(0, 3).join(' · ') || a.getAttribute('title') || a.innerText || '').trim();
        if (title.length < 5 || title.includes('€')) continue;

        seen.add(href);
        out.push({
          name: title,
          url: href,
          price: price,
          sub_brand: '',
          available: !containerText.toLowerCase().includes('ausverkauft')
        });
      }
    }

    return { euroCount, cardCount: cards.length, items: out };
  }
  """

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

      for default_mat, base_url in searches:
        cat_count = 0
        for page_num in range(1, max_pages + 1):
          url = f"{base_url}&page={page_num}" if page_num > 1 else base_url
          try:
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(3000)
            page.evaluate(js_dismiss_modals)

            for _ in range(5):
              page.mouse.wheel(0, 2000)
              page.wait_for_timeout(450)

            data = page.evaluate(js_extract)
            items = data["items"]
            page_added = 0

            for item in items:
              href = item["url"]
              if not href or href in seen_urls:
                continue
              name = item["name"]
              low_name = name.lower()

              if "2,85" in low_name or "2.85" in low_name:
                continue
              if any(bad in low_name for bad in NON_FILAMENT_KEYWORDS):
                continue

              price = float(item["price"])
              if price < 5.0 or price > 150.0:
                continue

              weight_g = detect_weight_grams(name, "", 1000)
              price_per_kg = round((price / weight_g) * 1000, 2)
              if price_per_kg < 3.0 or price_per_kg > 150.0:
                continue

              material = detect_material(name) or default_mat
              sub_brand = item.get("sub_brand") or detect_sub_brand(name) or ""
              color = extract_color_from_text(name, href)
              spool_type, ams_ok = detect_spool_type(name, "", False)

              seen_urls.add(href)
              cat_count += 1
              page_added += 1
              results.append({
                  "id": f"3DJake_{abs(hash(href))}",
                  "brand": "3DJake",
                  "sub_brand": sub_brand,
                  "name": name,
                  "material": material,
                  "color": color,
                  "price": round(price, 2),
                  "weight_g": weight_g,
                  "price_per_kg": price_per_kg,
                  "spool_type": spool_type,
                  "ams_compatible": ams_ok,
                  "available": item.get("available", True),
                  "is_bulk_price": False,
                  "shop": "3DJake AT",
                  "url": href,
                  "updated_at": now_str,
              })

            print(
                f"[3DJake AT - {default_mat} S.{page_num}] €:"
                f" {data['euroCount']} | Karten: {data['cardCount']} | Roh:"
                f" {len(items)} | Neu: {page_added}"
            )

            if page_added == 0 and page_num > 1:
              break

          except Exception as e:
            print(f"[3DJake AT - {default_mat} S.{page_num}] Fehler: {e}")

        print(f"[3DJake AT - {default_mat}] -> {cat_count} übernommen.")

      browser.close()

    print(f"[3DJake AT] Gesamt: {len(results)} saubere Filamente geladen.")
  except Exception as e:
    print(f"[3DJake AT] Allgemeiner Fehler: {e}")

  return results


def update_price_history(filaments, history_file="price_history.json"):
  today = datetime.now(AT_TZ).strftime("%Y-%m-%d")
  tracked_mats = ["PLA", "PETG", "ABS", "ASA", "TPU"]

  history = []
  if os.path.exists(history_file):
    try:
      with open(history_file, "r", encoding="utf-8") as f:
        history = json.load(f)
      if not isinstance(history, list):
        history = []
    except Exception:
      history = []

  entry = {"date": today}
  for mat in tracked_mats:
    prices = [
        item["price_per_kg"]
        for item in filaments
        if item.get("material") == mat
        and item.get("available", True)
        and is_single_spool(item)
    ]
    entry[mat] = round(min(prices), 2) if prices else None

  history = [h for h in history if h.get("date") != today]
  history.append(entry)
  history = history[-90:]

  with open(history_file, "w", encoding="utf-8") as f:
    json.dump(history, f, ensure_ascii=False, indent=2)

  print(f"[Historie] Preisverlauf aktualisiert ({len(history)} Tage gespeichert).")


if __name__ == "__main__":
  all_filaments = []
  all_accessories = []

  for store in SHOPIFY_STORES:
    fils, accs = fetch_shopify_products(
        store["shop_name"],
        store["base_url"],
        store["brand_label"],
        store["default_ams"],
        store.get("is_usd", False),
        store.get("skip_filaments", False),
    )
    all_filaments.extend(fils)
    all_accessories.extend(accs)

  all_filaments.extend(fetch_bambu_lab_playwright())
  all_filaments.extend(fetch_3djake_playwright())

  all_filaments.sort(key=lambda x: x["price_per_kg"])
  all_accessories.sort(key=lambda x: x["price"])

  with open("filaments.json", "w", encoding="utf-8") as f:
    json.dump(all_filaments, f, ensure_ascii=False)

  with open("accessories.json", "w", encoding="utf-8") as f:
    json.dump(all_accessories, f, ensure_ascii=False)

  update_price_history(all_filaments)

  print(
      f"Fertig! {len(all_filaments)} Filamente in filaments.json und"
      f" {len(all_accessories)} Plates/Nozzles in accessories.json gespeichert."
  )
