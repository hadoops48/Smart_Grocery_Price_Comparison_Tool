# db_utils.py
import os
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()

DB_TYPE = os.getenv("DB_TYPE", "postgresql")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME")

engine_url = f"{DB_TYPE}://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(engine_url)

def create_schema():
    with engine.begin() as conn:
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS Retailer (
            retailer_id SERIAL PRIMARY KEY,
            retailer_name VARCHAR(100) UNIQUE
        );
        """))
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS Brand (
            brand_id SERIAL PRIMARY KEY,
            brand_name VARCHAR(100) UNIQUE
        );
        """))
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS Category (
            category_id SERIAL PRIMARY KEY,
            department VARCHAR(100),
            category VARCHAR(100),
            subcategory VARCHAR(100)
        );
        """))
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS Product (
            product_id SERIAL PRIMARY KEY,
            brand_id INT REFERENCES Brand(brand_id),
            category_id INT REFERENCES Category(category_id),
            retailer_id INT REFERENCES Retailer(retailer_id),
            sku VARCHAR(50),
            upc VARCHAR(20),
            product_name VARCHAR(255),
            product_url VARCHAR(500),
            product_size VARCHAR(50)
        );
        """))
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS Price (
            price_id SERIAL PRIMARY KEY,
            product_id INT REFERENCES Product(product_id),
            run_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            price_retail DECIMAL(10,2),
            price_current DECIMAL(10,2)
        );
        """))
