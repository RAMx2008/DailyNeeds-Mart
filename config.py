import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-shop-billing-secret-key-change-me")
    DATABASE_PATH = os.environ.get(
        "DATABASE_PATH", os.path.join(BASE_DIR, "database", "shop.db")
    )
    SHOP_NAME = os.environ.get("SHOP_NAME", "DailyNeeds Mart")
    SHOP_ADDRESS = os.environ.get("SHOP_ADDRESS", "12 Market Road, Main Chowk")
    SHOP_PHONE = os.environ.get("SHOP_PHONE", "+91 98765 43210")
    SHOP_GSTIN = os.environ.get("SHOP_GSTIN", "27AABCU9603R1ZM")
    DEFAULT_TAX_RATE = 5.0

