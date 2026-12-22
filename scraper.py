import json
import urllib.request
from datetime import date


def fetch_shopify_products(shop_name, base_url, brand_label, default_ams=True):
  url = f"{base_url.rstrip('/')}/products.json?limit=250"
  req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
  results = []

  try:
    with urllib.request.urlopen(req, timeout=15) as response:
      data = json.loads(response.read().decode("utf-8"))
  except Exception as e:
    print(f"Fehler bei {shop_name}: {e}")
    return results

  for product in data.get("products", []):
    title = product.get("title", "")
    # Grober Filter: nur Produkte, die nach Filament aussehen
    material = None
    for mat in ["PLA", "PETG", "ABS", "ASA", "TPU", "PA", "PC"]:
      if mat in title.upper():
        material = mat
        break
    if not material:
      continue

    handle = product.get("handle", "")
    for variant in product.get("variants", []):
      price_str = variant.get("price")
      if not price_str:
        continue
      price = float(price_str)
      variant_title = variant.get("title", "")

      # Gewicht grob schätzen (Standard: 1000g, falls nicht angegeben)
      grams = variant.get("grams", 0)
      weight_g = grams if grams >= 250 else 1000
      price_per_kg = round((price / weight_g) * 1000, 2)

      is_refill = (
          "refill" in variant_title.lower() or "refill" in title.lower()
      )
      spool_type = "Refill" if is_refill else "Spule"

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
  return results


if __name__ == "__main__":
  all_filaments = []

  # Beispiel-Shops (Shopify-URLs können je nach Shop variieren)
  all_filaments.extend(
      fetch_shopify_products(
          "Bambu Lab EU",
          "https://eu.store.bambulab.com",
          "Bambu Lab",
          default_ams=True,
      )
  )
  all_filaments.extend(
      fetch_shopify_products(
          "Elegoo EU", "https://eu.elegoo.com", "Elegoo", default_ams=False
      )
  )

  # Nach Preis pro kg sortieren
  all_filaments.sort(key=lambda x: x["price_per_kg"])

  with open("filaments.json", "w", encoding="utf-8") as f:
    json.dump(all_filaments, f, ensure_ascii=False, indent=2)

  print(f"Fertig! {len(all_filaments)} Einträge in filaments.json gespeichert.")
