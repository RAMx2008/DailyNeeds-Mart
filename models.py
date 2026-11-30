import os
import sqlite3
from datetime import datetime, timedelta
from flask import current_app, g
from werkzeug.security import generate_password_hash


def get_db():
    if "db" not in g:
        db_path = current_app.config["DATABASE_PATH"]
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(app, seed=True):
    db_path = app.config["DATABASE_PATH"]
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    schema_path = os.path.join(os.path.dirname(__file__), "database", "schema.sql")

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    with open(schema_path, "r", encoding="utf-8") as f:
        conn.executescript(f.read())

    if seed:
        existing_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if existing_users == 0:
            _seed_data(conn)

    conn.commit()
    conn.close()


def _seed_data(conn):
    # Users: admin & cashier
    conn.execute(
        "INSERT INTO users (name, username, password_hash, role) VALUES (?, ?, ?, ?)",
        ("Shop Owner", "admin", generate_password_hash("admin123"), "admin"),
    )
    conn.execute(
        "INSERT INTO users (name, username, password_hash, role) VALUES (?, ?, ?, ?)",
        ("Raju Cashier", "cashier", generate_password_hash("cashier123"), "cashier"),
    )

    # Categories
    categories = [
        "Grocery & Staples",
        "Beverages & Snacks",
        "Dairy & Bakery",
        "Personal Care & Medical",
        "Stationery",
        "Hardware & Electrical",
    ]
    cat_ids = {}
    for cat in categories:
        cur = conn.execute("INSERT INTO categories (name) VALUES (?)", (cat,))
        cat_ids[cat] = cur.lastrowid

    # 32 realistic products
    today = datetime.now()
    exp_near = (today + timedelta(days=20)).strftime("%Y-%m-%d")
    exp_far = (today + timedelta(days=180)).strftime("%Y-%m-%d")
    exp_long = (today + timedelta(days=365)).strftime("%Y-%m-%d")

    products = [
        ("Basmati Rice 1kg", "Grocery & Staples", 95.0, 120.0, 45, 10, "8901001001", exp_long),
        ("Toor Dal 1kg", "Grocery & Staples", 130.0, 155.0, 30, 8, "8901001002", exp_long),
        ("Wheat Flour (Atta) 5kg", "Grocery & Staples", 190.0, 225.0, 24, 6, "8901001003", exp_far),
        ("Sunflower Oil 1L", "Grocery & Staples", 125.0, 148.0, 4, 10, "8901001004", exp_far),
        ("Sugar 1kg", "Grocery & Staples", 40.0, 48.0, 60, 15, "8901001005", exp_long),
        ("Iodized Salt 1kg", "Grocery & Staples", 20.0, 28.0, 50, 10, "8901001006", exp_long),
        ("Turmeric Powder 200g", "Grocery & Staples", 45.0, 60.0, 25, 5, "8901001007", exp_far),
        ("Red Chilli Powder 200g", "Grocery & Staples", 55.0, 72.0, 22, 5, "8901001008", exp_far),
        ("Assam Tea 250g", "Beverages & Snacks", 110.0, 135.0, 18, 6, "8901002001", exp_far),
        ("Instant Coffee 50g", "Beverages & Snacks", 130.0, 160.0, 15, 5, "8901002002", exp_long),
        ("Masala Noodles 70g", "Beverages & Snacks", 11.0, 15.0, 80, 20, "8901002003", exp_far),
        ("Marie Biscuits 250g", "Beverages & Snacks", 28.0, 35.0, 3, 12, "8901002004", exp_near),
        ("Salted Potato Chips 50g", "Beverages & Snacks", 15.0, 20.0, 40, 10, "8901002005", exp_far),
        ("Mango Juice 1L", "Beverages & Snacks", 85.0, 110.0, 16, 5, "8901002006", exp_near),
        ("Full Cream Milk 500ml", "Dairy & Bakery", 28.0, 33.0, 25, 10, "8901003001", exp_near),
        ("Brown Bread 400g", "Dairy & Bakery", 36.0, 45.0, 12, 6, "8901003002", exp_near),
        ("Salted Butter 100g", "Dairy & Bakery", 48.0, 58.0, 20, 5, "8901003003", exp_far),
        ("Curd Cup 200g", "Dairy & Bakery", 22.0, 28.0, 18, 8, "8901003004", exp_near),
        ("Bath Soap 125g", "Personal Care & Medical", 32.0, 42.0, 35, 10, "8901004001", exp_long),
        ("Herbal Toothpaste 150g", "Personal Care & Medical", 75.0, 95.0, 22, 8, "8901004002", exp_long),
        ("Paracetamol 500mg (10s)", "Personal Care & Medical", 14.0, 22.0, 4, 15, "8901004003", exp_long),
        ("Antiseptic Liquid 100ml", "Personal Care & Medical", 52.0, 68.0, 14, 5, "8901004004", exp_long),
        ("Hand Sanitizer 100ml", "Personal Care & Medical", 38.0, 50.0, 20, 5, "8901004005", exp_long),
        ("A4 Spiral Notebook", "Stationery", 45.0, 65.0, 40, 10, "8901005001", None),
        ("Blue Ballpoint Pen (Pack of 5)", "Stationery", 35.0, 50.0, 30, 8, "8901005002", None),
        ("HB Pencil Box (10s)", "Stationery", 38.0, 55.0, 25, 6, "8901005003", None),
        ("Glue Stick 15g", "Stationery", 22.0, 35.0, 2, 8, "8901005004", None),
        ("Scientific Calculator", "Stationery", 380.0, 495.0, 8, 3, "8901005005", None),
        ("LED Bulb 9W", "Hardware & Electrical", 70.0, 99.0, 28, 8, "8901006001", None),
        ("AA Alkaline Battery (Pack of 4)", "Hardware & Electrical", 85.0, 115.0, 19, 6, "8901006002", None),
        ("Insulation Tape Roll", "Hardware & Electrical", 15.0, 25.0, 45, 10, "8901006003", None),
        ("Extension Board 4-Socket", "Hardware & Electrical", 240.0, 320.0, 10, 4, "8901006004", None),
    ]

    prod_ids = []
    for name, cat_name, p_price, s_price, qty, min_stk, barcode, exp in products:
        cur = conn.execute(
            """
            INSERT INTO products
            (name, category_id, purchase_price, selling_price, quantity, min_stock, barcode, expiry_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (name, cat_ids[cat_name], p_price, s_price, qty, min_stk, barcode, exp),
        )
        prod_ids.append((cur.lastrowid, name, p_price, s_price))

    # Sample Customers
    customers = [
        ("Walk-in Customer", "", ""),
        ("Amit Sharma", "9876501234", "14 Shanti Nagar"),
        ("Priya Verma", "9811122334", "22 Civil Lines"),
        ("Suresh Patel", "9922334455", "7 Patel Chowk"),
    ]
    cust_ids = []
    for c in customers:
        cur = conn.execute(
            "INSERT INTO customers (name, phone, address) VALUES (?, ?, ?)", c
        )
        cust_ids.append(cur.lastrowid)

    # Sample Suppliers
    suppliers = [
        ("Metro Wholesale Distributors", "9800112233", "Industrial Area Phase 1"),
        ("City Pharma & Care", "9800445566", "Medical Market"),
        ("National Stationery House", "9800778899", "Stationery Gali"),
    ]
    for s in suppliers:
        conn.execute(
            "INSERT INTO suppliers (name, phone, address) VALUES (?, ?, ?)", s
        )

    # Sample historical bills across the last 5 days so dashboard charts & reports look populated
    sample_bills = [
        (0, 1, [(0, 2), (4, 3), (8, 1)], "UPI", 4),
        (1, 2, [(1, 1), (10, 5), (14, 2)], "Cash", 3),
        (2, 3, [(23, 2), (24, 3), (28, 2)], "Card", 2),
        (3, 1, [(2, 1), (18, 4), (19, 2)], "UPI", 1),
        (4, 2, [(0, 1), (12, 3), (20, 2)], "Cash", 0),
    ]
    for idx, (days_ago_idx, cust_idx, items, pay_mode, days_ago) in enumerate(sample_bills, start=1):
        bill_dt = (today - timedelta(days=days_ago)).strftime("%Y-%m-%d %H:%M:%S")
        bill_no = f"INV-{(today - timedelta(days=days_ago)).strftime('%Y%m%d')}-{100 + idx}"
        subtotal = sum(prod_ids[p_idx][3] * qty for p_idx, qty in items)
        tax_rate = 5.0
        tax = round(subtotal * tax_rate / 100.0, 2)
        total = round(subtotal + tax, 2)

        cur = conn.execute(
            """
            INSERT INTO bills
            (bill_number, customer_id, date_time, subtotal, discount, tax_rate, tax, total, payment_mode, user_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (bill_no, cust_ids[cust_idx], bill_dt, subtotal, 0.0, tax_rate, tax, total, pay_mode, 1),
        )
        bill_id = cur.lastrowid
        for p_idx, qty in items:
            pid, pname, p_cost, s_price = prod_ids[p_idx]
            conn.execute(
                """
                INSERT INTO bill_items
                (bill_id, product_id, product_name, quantity, purchase_price, price, line_total)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (bill_id, pid, pname, qty, p_cost, s_price, round(s_price * qty, 2)),
            )

