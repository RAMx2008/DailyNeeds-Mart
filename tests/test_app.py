import pytest
from werkzeug.security import generate_password_hash
from app import create_app
from models import get_db


@pytest.fixture
def app(tmp_path):
    db_file = tmp_path / "test_shop.db"
    application = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
            "SECRET_KEY": "test-secret",
        }
    )
    with application.app_context():
        db = get_db()
        db.execute(
            "INSERT INTO users (name, username, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Owner", "admin", generate_password_hash("admin123"), "admin"),
        )
        db.execute(
            "INSERT INTO users (name, username, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Cashier", "cashier", generate_password_hash("cashier123"), "cashier"),
        )
        db.execute("INSERT INTO categories (name) VALUES (?)", ("Grocery",))
        db.execute(
            """
            INSERT INTO products (name, category_id, purchase_price, selling_price, quantity, min_stock, barcode)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("Test Rice", 1, 80.0, 100.0, 10, 3, "111222"),
        )
        db.execute(
            "INSERT INTO customers (name, phone, address) VALUES (?, ?, ?)",
            ("Ramesh", "9999988888", "Main St"),
        )
        db.commit()
    return application


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, username, password):
    return client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=True,
    )


def test_login_and_role_access(client):
    # Unauthenticated redirects to login
    res = client.get("/")
    assert res.status_code == 302
    assert "/login" in res.headers["Location"]

    # Wrong password
    res = login(client, "admin", "wrong")
    assert b"Invalid username or password" in res.data

    # Cashier login & restricted route check
    res = login(client, "cashier", "cashier123")
    assert b"Welcome back, Cashier" in res.data
    res = client.get("/users", follow_redirects=True)
    assert b"Admin access required" in res.data


def test_product_validation_and_soft_delete(client, app):
    login(client, "admin", "admin123")

    # Negative price blocked
    res = client.post(
        "/products/add",
        data={
            "name": "Bad Item",
            "purchase_price": "-5",
            "selling_price": "10",
            "quantity": "5",
            "min_stock": "2",
        },
        follow_redirects=True,
    )
    assert b"cannot be negative" in res.data

    # Valid add
    res = client.post(
        "/products/add",
        data={
            "name": "Sugar 1kg",
            "category_id": "1",
            "purchase_price": "40",
            "selling_price": "50",
            "quantity": "20",
            "min_stock": "5",
            "barcode": "333444",
        },
        follow_redirects=True,
    )
    assert b"Sugar 1kg" in res.data

    # Soft delete keeps row in DB with is_active = 0
    res = client.post("/products/2/delete", follow_redirects=True)
    assert b"Product removed" in res.data
    with app.app_context():
        row = get_db().execute("SELECT is_active FROM products WHERE id = 2").fetchone()
        assert row["is_active"] == 0


def test_billing_transaction_and_oversell_blocked(client, app):
    login(client, "admin", "admin123")

    # Oversell (stock is 10, request 15) -> blocked & rolled back
    res = client.post(
        "/billing/checkout",
        json={"customer_id": 1, "discount": 0, "tax_rate": 5, "items": [{"product_id": 1, "quantity": 15}]},
    )
    assert res.status_code == 400
    data = res.get_json()
    assert data["success"] is False
    assert "Insufficient stock" in data["error"]

    with app.app_context():
        qty = get_db().execute("SELECT quantity FROM products WHERE id = 1").fetchone()["quantity"]
        assert qty == 10

    # Valid bill: 4 * 100 = 400, discount 20 -> 380 taxable, 5% GST = 19 -> total 399
    res = client.post(
        "/billing/checkout",
        json={
            "customer_id": 1,
            "payment_mode": "UPI",
            "discount": 20,
            "tax_rate": 5,
            "items": [{"product_id": 1, "quantity": 4}],
        },
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    bill_id = data["bill_id"]

    with app.app_context():
        db = get_db()
        qty = db.execute("SELECT quantity FROM products WHERE id = 1").fetchone()["quantity"]
        assert qty == 6
        bill = db.execute("SELECT * FROM bills WHERE id = ?", (bill_id,)).fetchone()
        assert bill["subtotal"] == 400.0
        assert bill["discount"] == 20.0
        assert bill["tax"] == 19.0
        assert bill["total"] == 399.0

    # Bill preview & PDF
    res_preview = client.get(f"/bills/{bill_id}")
    assert res_preview.status_code == 200
    assert b"399.00" in res_preview.data

    res_pdf = client.get(f"/bills/{bill_id}/pdf")
    assert res_pdf.status_code == 200
    assert res_pdf.mimetype == "application/pdf"
    assert res_pdf.data.startswith(b"%PDF")


def test_reports_csv_and_backup(client):
    login(client, "admin", "admin123")
    client.post(
        "/billing/checkout",
        json={"customer_id": 1, "discount": 0, "tax_rate": 5, "items": [{"product_id": 1, "quantity": 2}]},
    )

    res_rep = client.get("/reports")
    assert res_rep.status_code == 200
    assert b"Test Rice" in res_rep.data

    res_csv = client.get("/reports/export")
    assert res_csv.status_code == 200
    assert "text/csv" in res_csv.mimetype
    assert b"Bill Number" in res_csv.data

    res_backup = client.get("/backup")
    assert res_backup.status_code == 200
    assert len(res_backup.data) > 0


def test_billing_creates_new_customer_from_name_and_phone(client, app):
    login(client, "admin", "admin123")

    # Invalid phone (< 10 digits) should be rejected
    bad_res = client.post(
        "/billing/checkout",
        json={
            "customer_name": "Neha Gupta",
            "customer_phone": "12345",
            "payment_mode": "Cash",
            "discount": 0,
            "tax_rate": 5,
            "items": [{"product_id": 1, "quantity": 1}],
        },
    )
    assert bad_res.status_code == 400
    assert "10 digits" in bad_res.get_json()["error"]

    res = client.post(
        "/billing/checkout",
        json={
            "customer_name": "Neha Gupta",
            "customer_phone": "9876543219",
            "payment_mode": "Cash",
            "discount": 0,
            "tax_rate": 5,
            "items": [{"product_id": 1, "quantity": 1}],
        },
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True

    res_preview = client.get(f"/bills/{data['bill_id']}")
    assert b"Neha Gupta" in res_preview.data
    assert b"9876543219" in res_preview.data


