import os
from dotenv import load_dotenv
import requests
import pandas as pd
import csv
import time
import re
from datetime import datetime
from sqlalchemy import text
from db_utils import engine

load_dotenv()  

CLIENT_ID = os.getenv("KROGER_CLIENT_ID")
CLIENT_SECRET = os.getenv("KROGER_CLIENT_SECRET")
LOCATION_ID = "01400943"
OUTPUT_FILE = "kroger_products_test.csv"

if not CLIENT_ID or not CLIENT_SECRET:
    raise EnvironmentError("❌ Missing Kroger CLIENT_ID or CLIENT_SECRET in .env file")

# For now, these terms need to be added manually
SEARCH_TERMS = [
    "tortilla wraps",
    "hummus",
    "salsa",
    "granulated garlic",
    "tofu",
    "seaweed snacks",
    "kimchi",
    "miso paste",
]

def get_access_token():
    token_url = "https://api-ce.kroger.com/v1/connect/oauth2/token"
    payload = {"grant_type": "client_credentials", "scope": "product.compact"}
    auth = (CLIENT_ID, CLIENT_SECRET)
    resp = requests.post(token_url, data=payload, auth=auth)
    resp.raise_for_status()
    token_data = resp.json()
    token = token_data.get("access_token")
    if not token:
        raise ValueError(f"Failed to obtain token: {token_data}")
    print("✅ Kroger access token acquired")
    return token

def fetch_kroger_data(access_token, search_terms):
    all_data = []

    with open(OUTPUT_FILE, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["search_term", "brand", "description", "UPC", "regular_price", "promo_price"])

        for term in search_terms:
            print(f"\n🔍 Searching '{term}'...")
            url = "https://api-ce.kroger.com/v1/products"
            params = {
                "filter.term": term,
                "filter.locationId": LOCATION_ID,
                "filter.limit": 5
            }
            headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/json"}

            resp = requests.get(url, headers=headers, params=params)
            if resp.status_code != 200:
                print(f"⚠️ Skipping {term}: {resp.status_code} {resp.text}")
                continue

            data = resp.json()
            for item in data.get("data", []):
                desc = item.get("description", "")
                brand = item.get("brand", "")
                upc = item.get("upc", "")
                price_info = item.get("items", [{}])[0].get("price", {})
                reg_price = price_info.get("regular", "")
                promo_price = price_info.get("promo", "")

                writer.writerow([term, brand, desc, upc, reg_price, promo_price])

                all_data.append({
                    "search_term": term,
                    "brand": brand,
                    "product_name": desc,
                    "upc": upc,
                    "price_retail": reg_price,
                    "price_current": promo_price
                })

            time.sleep(0.5) 

    print(f"\n✅ Saved results to {OUTPUT_FILE}")
    return pd.DataFrame(all_data)

def clean_product_name(name, brand):
    if pd.isna(name) or pd.isna(brand):
        return name
    pattern = re.compile(rf'^{re.escape(str(brand))}\s+', flags=re.IGNORECASE)
    return re.sub(pattern, '', str(name)).strip()


def insert_kroger_data(df):
    df['product_name'] = df.apply(lambda x: clean_product_name(x['product_name'], x['brand']), axis=1)
    df['retailer'] = 'Kroger'
    df['run_date'] = datetime.now()

    df = df.replace("", None)

    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO Retailer (retailer_name)
            VALUES ('Kroger')
            ON CONFLICT (retailer_name) DO NOTHING;
        """))
        retailer_id = conn.execute(text("SELECT retailer_id FROM Retailer WHERE retailer_name='Kroger';")).scalar()

        for _, row in df.iterrows():
            brand = row.get('brand')
            if brand:
                conn.execute(text("""
                    INSERT INTO Brand (brand_name)
                    VALUES (:brand)
                    ON CONFLICT (brand_name) DO NOTHING;
                """), {"brand": brand})
                brand_id = conn.execute(text("SELECT brand_id FROM Brand WHERE brand_name=:b;"), {"b": brand}).scalar()
            else:
                brand_id = None

            existing_pid = conn.execute(text("""
                SELECT product_id FROM Product
                WHERE retailer_id=:r AND product_name=:name AND upc=:upc;
            """), {
                "r": retailer_id,
                "name": row['product_name'],
                "upc": row.get('upc')
            }).scalar()

            if not existing_pid:
                conn.execute(text("""
                    INSERT INTO Product (brand_id, retailer_id, product_name, upc)
                    VALUES (:b, :r, :name, :upc);
                """), {
                    "b": brand_id,
                    "r": retailer_id,
                    "name": row['product_name'],
                    "upc": row.get('upc')
                })
                product_id = conn.execute(text("SELECT lastval();")).scalar()
            else:
                product_id = existing_pid

            conn.execute(text("""
                INSERT INTO Price (product_id, run_date, price_retail, price_current)
                VALUES (:pid, :run, :retail, :current);
            """), {
                "pid": product_id,
                "run": row['run_date'],
                "retail": row['price_retail'] if pd.notna(row['price_retail']) else None,
                "current": row['price_current'] if pd.notna(row['price_current']) else None
            })


if __name__ == "__main__":
    print("🔹 Getting Kroger access token...")
    token = get_access_token()

    print("🔹 Fetching Kroger data from API...")
    kroger_df = fetch_kroger_data(token, SEARCH_TERMS)

    print("🔹 Inserting data into PostgreSQL...")
    insert_kroger_data(kroger_df)

    print("✅ Kroger daily ETL completed successfully.")