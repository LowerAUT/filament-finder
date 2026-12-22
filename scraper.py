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
        "shop_name": "Jayo",
        "base_url": "https://jayo3d.com",
        "brand_label": "Jayo",
        "default_ams": True,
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

WOOCOMMERCE_STORES = []

MATERIALS = ["PLA", "PETG", "ABS", "ASA", "TPU", "PA", "PC"]


def detect_material(title):
  upper = title.upper()
  # Spezifischere zuerst prüfen
  for mat in ["PETG", "PLA+", "PLA", "ABS", "ASA", "TPU", "PA-CF", "PA", "PC"]:
    if mat in upper:
      return mat.replace("PLA+", "PLA")
  return None


def detect_weight_grams(title, variant_title, shopify_grams):
  text = f"{title} {variant_title}".lower()

  # Bundles erkennen: z.B. "4 x 1kg", "5x1kg", "10 rolls", "4 pack"
  multi_kg = re.search(r"(\d+)\s*[x\*]\s*(\d+(?:[\.,]\d+)?)\s*kg", text)
  if multi_kg:
    count = int(multi_kg.group(1))
    kg = float(multi_kg.group(2).replace(",", "."))
    return int(count * kg * 1000)

  multi_g = re.search(r"(\d+)\s*[x\*]\s*(\d+)\s*g\b", text)
  if multi_g:
    return int(multi_g.group(1)) * int(multi_g.group(2))

  # Einzelgewicht in kg erkennen: z.B. "1.1kg", "3 kg", "0.5kg"
  kg_match = re.search(r"\b(\d+(?:[\.,]\d+)?)\s*kg\b", text)
  if kg_match:
    kg = float(kg_match.group(1).replace(",", "."))
    if 0.2 <= kg <= 25:
      return int(kg * 1000)

  # Einzelgewicht in g erkennen: z.B. "250g", "500g", "750g", "1000g"
  g_match = re.search(r"\b(\d{3,4})\s*g\b", text)
  if g_match:
    g = int(g_match.group(1))
    if 200 <= g <= 10000:
      return g

  # Fallback: Shopify-Grammangabe (nur wenn plausibel für eine Spule)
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


def fetch_shopify_products(shop_name, base_url, brand_label, default_ams=True):
  results = []
  page = 1
  max_pages = 5
  now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

  while page <= max_pages:
    url = f"{base_url.rstrip('/')}/products.json?limit=250&page={page}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})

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

      # Drucker/Zubehör grob ausschließen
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

        # Unplausible Ausreißer (z. B. Ersatzteile oder 100€/kg-Testartikel) filtern
        if price_per_kg < 3.0 or price_per_kg > 150.0:
          continue

        results.append({
            "id": f"{brand_label}_{variant.get('id', handle)}",
            "brand": brand_label,
            "name": title,
            "material": material,
            "color": variant_title if variant_title != "Default Title" else "Standard",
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

  all_filaments.sort(key=lambda x: x["price_per_kg"])

  with open("filaments.json", "w", encoding="utf-8") as f:
    json.dump(all_filaments, f, ensure_ascii=False)

  print(
      f"Fertig! {len(all_filaments)} Einträge insgesamt in filaments.json"
      " gespeichert."
  )
