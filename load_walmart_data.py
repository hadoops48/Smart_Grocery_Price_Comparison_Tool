# load_walmart_data.py
import pandas as pd
import re
from sqlalchemy import text
from db_utils import engine, create_schema

def clean_product_name(name, brand):
    if pd.isna(name) or pd.isna(brand):
        return name
    pattern = re.compile(rf'^{re.escape(str(brand))}\s+', flags=re.IGNORECASE)
    return re.sub(pattern, '', str(name)).strip()

def clean_walmart_data(path):
    df = pd.read_csv(path, sep=None, engine="python")
    df.drop(columns=['BREADCRUMBS', 'tid', 'PROMOTION', 'RunDate'], inplace=True, errors='ignore')
    df.rename(columns={
        'SHIPPING_LOCATION': 'shipping_location',
        'DEPARTMENT': 'department',
        'CATEGORY': 'category',
        'SUBCATEGORY': 'subcategory',
        'SKU': 'sku',
        'PRODUCT_URL': 'product_url',
        'PRODUCT_NAME': 'product_name',
        'BRAND': 'brand',
        'PRICE_RETAIL': 'price_retail',
        'PRICE_CURRENT': 'price_current',
        'PRODUCT_SIZE': 'product_size'
    }, inplace=True)
    df['product_name'] = df.apply(lambda x: clean_product_name(x['product_name'], x['brand']), axis=1)
    df['retailer'] = 'Walmart'
    return df

def insert_walmart_data(df):
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO Retailer (retailer_name)
            VALUES ('Walmart')
            ON CONFLICT (retailer_name) DO NOTHING;
        """))
        retailer_id = conn.execute(text("""
            SELECT retailer_id FROM Retailer WHERE retailer_name='Walmart';
        """)).scalar()

        for i, row in df.iterrows():
            # Insert brand
            if pd.notna(row['brand']):
                conn.execute(text("""
                    INSERT INTO Brand (brand_name)
                    VALUES (:brand)
                    ON CONFLICT (brand_name) DO NOTHING;
                """), {"brand": row['brand']})
                brand_id = conn.execute(text("SELECT brand_id FROM Brand WHERE brand_name=:b;"), {"b": row['brand']}).scalar()
            else:
                brand_id = None

            # Insert category
            if pd.notna(row['department']):
                conn.execute(text("""
                    INSERT INTO Category (department, category, subcategory)
                    VALUES (:d, :c, :s)
                    ON CONFLICT DO NOTHING;
                """), {
                    "d": row['department'],
                    "c": row['category'],
                    "s": row['subcategory']
                })
                category_id = conn.execute(text("""
                    SELECT category_id FROM Category WHERE department=:d AND category=:c AND subcategory=:s;
                """), {
                    "d": row['department'],
                    "c": row['category'],
                    "s": row['subcategory']
                }).scalar()
            else:
                category_id = None

            # Insert product
            conn.execute(text("""
                INSERT INTO Product (brand_id, category_id, retailer_id, sku, product_name, product_url, product_size)
                VALUES (:b, :cat, :r, :sku, :name, :url, :size);
            """), {
                "b": brand_id,
                "cat": category_id,
                "r": retailer_id,
                "sku": row['sku'],
                "name": row['product_name'],
                "url": row['product_url'],
                "size": row['product_size']
            })
            product_id = conn.execute(text("SELECT lastval();")).scalar()

            # Insert price
            conn.execute(text("""
                INSERT INTO Price (product_id, price_retail, price_current)
                VALUES (:pid, :retail, :current);
            """), {
                "pid": product_id,
                "retail": row['price_retail'],
                "current": row['price_current']
            })

            if (i + 1) % 500 == 0:
                print(f"🔸 Inserted {i + 1} rows...")

        print(f"✅ Finished inserting {len(df)} rows.")

if __name__ == "__main__":
    print("🔹 Creating schema (if not exists)...")
    create_schema()
    print("🔹 Cleaning Walmart CSV...")
    walmart_df = clean_walmart_data("WMT_Grocery_202209.csv")
    print("🔹 Inserting Walmart data...")
    walmart_df = walmart_df.where(pd.notna(walmart_df), None)
    insert_walmart_data(walmart_df)
    print("✅ Walmart data successfully loaded.")
