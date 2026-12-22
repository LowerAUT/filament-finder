import json
import urllib.request
from datetime import date

# Add any Shopify-based EU/DACH store here.
# One line per store - no duplicate scraper code needed!
SHOPIFY_STORES = [
    {
        "shop_name": "Bambu Lab EU",
        "base_url": "https://eu.store.bambulab.com",
        "brand_label": "Bambu Lab",
        "default_ams": True,
    },
    {
        "shop_name": "Elegoo EU",
        "base_url": "https://eu.elegoo.com",
        "brand_label": "Elegoo",
        "default_ams": False,  # Many Elegoo spools are cardboard
    },
    {
        "shop_name": "Sunlu",
        "base_url": "https://www.sunlu.com",
        "brand_label": "Sunlu",
        "default_ams": True,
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
        "shop_name": "Creality EU",
        "base_url": "https://store.creality.com/eu",
        "brand_label": "Creality",
        "default_ams": False,
    },
    {
        "shop_name": "Eryone",
        "base_url": "https://eryone3d.com",
        "brand_label": "Eryone",
        "default_ams": False,
    },
]

MATERIALS = ["PLA", "PETG", "ABS", "ASA", "TPU", "PA", "PC"]


def detect_material(title):
  upper = title.upper()
  for mat in MATERIALS:
    if mat in upper:
      return mat
  return None


def fetch_shopify_products(shop_name, base_url, brand_label, default_ams=True):
  results = []
  page = 1
  max_pages = 5  # Safety limit (up to 1,250 products per store)

  while page <= max_pages:
    url = f"{base_url.rstrip('/')}/products.json?limit=250&page={page}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})

    try:
      with urllib.request.urlopen(req, timeout=15) as response:
        data = json.loads(response.read().decode("utf-8"))
    except Exception as e:
      print(f"[{shop_name}] Stopped on page {page}: {e}")
      break

    products = data.get("products", [])
    if not products:
      break  # No more pages left

    for product in products:
      title = product.get("title", "")
      material = detect_material(title)
      if not material:
        continue

      handle = product.get("handle", "")
      for variant in product.get("variants", []):
        price_str = variant.get("price")
        if not price_str:
          continue

        price = float(price_str)
        if price <= 0:
          continue

        variant_title = variant.get("title", "")
        grams = variant.get("grams", 0)
        weight_g = grams if grams >= 250 else 1000
        price_per_kg = round((price / weight_g) * 1000, 2)

        is_refill = (
            "refill" in variant_title.lower() or "refill" in title.lower()
        )
        spool_type = "Refill" if is_refill else "Spool"

        results.append({
            "brand": brand_label,
            "name": title,
            "material": material,
            "color": variant_title,
            "price": price,
            "weight_g": weight_g,
            "price_per_kg": price_per_kg,
            "spool_type": spool_type,
            "ams_compatible": default_ams,
            "shop": shop_name,
            "url": f"{base_url.rstrip('/')}/products/{handle}",
            "updated_at": str(date.today()),
        })

    if len(products) < 250:
      break  # Last page reached
    page += 1

  print(f"[{shop_name}] Collected {len(results)} filament variants.")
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

  # Sort cheapest per kg first
  all_filaments.sort(key=lambda x: x["price_per_kg"])

  with open("filaments.json", "w", encoding="utf-8") as f:
    json.dump(all_filaments, f, ensure_ascii=False, indent=2)

  print(
      f"Done! Saved {len(all_filaments)} total entries to filaments.json."
  )
