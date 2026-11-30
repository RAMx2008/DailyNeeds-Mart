from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from models import get_db
from routes import admin_required, login_required

customers_bp = Blueprint("customers", __name__)


@customers_bp.route("/customers", methods=["GET", "POST"])
@login_required
def list_customers():
    db = get_db()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()

        if not name:
            flash("Customer name is required.", "danger")
        else:
            db.execute(
                "INSERT INTO customers (name, phone, address) VALUES (?, ?, ?)",
                (name, phone, address),
            )
            db.commit()
            flash(f"Customer '{name}' added.", "success")
            return redirect(url_for("customers.list_customers"))

    customers = db.execute(
        """
        SELECT c.*,
               COUNT(b.id) AS total_bills,
               COALESCE(SUM(b.total), 0) AS total_spent
        FROM customers c
        LEFT JOIN bills b ON c.id = b.customer_id
        GROUP BY c.id
        ORDER BY c.name ASC
        """
    ).fetchall()
    return render_template("customers.html", customers=customers)


@customers_bp.route("/suppliers", methods=["GET", "POST"])
@admin_required
def list_suppliers():
    db = get_db()
    if request.method == "POST":
        action = request.form.get("action", "add_supplier")

        if action == "add_supplier":
            name = request.form.get("name", "").strip()
            phone = request.form.get("phone", "").strip()
            address = request.form.get("address", "").strip()
            if not name:
                flash("Supplier name is required.", "danger")
            else:
                db.execute(
                    "INSERT INTO suppliers (name, phone, address) VALUES (?, ?, ?)",
                    (name, phone, address),
                )
                db.commit()
                flash(f"Supplier '{name}' added.", "success")
                return redirect(url_for("customers.list_suppliers"))

        elif action == "record_purchase":
            supplier_id = request.form.get("supplier_id") or None
            product_id = request.form.get("product_id")
            notes = request.form.get("notes", "").strip()
            try:
                qty = int(request.form.get("quantity", 0))
                unit_cost = float(request.form.get("unit_cost", 0))
            except ValueError:
                qty, unit_cost = 0, -1

            if not product_id or qty <= 0 or unit_cost < 0:
                flash("Valid product, positive quantity, and non-negative cost are required.", "danger")
            else:
                total_cost = round(qty * unit_cost, 2)
                try:
                    db.execute("BEGIN")
                    db.execute(
                        """
                        INSERT INTO purchases (supplier_id, product_id, quantity, unit_cost, total_cost, notes, user_id)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            int(supplier_id) if supplier_id and supplier_id.isdigit() else None,
                            int(product_id),
                            qty,
                            unit_cost,
                            total_cost,
                            notes,
                            session.get("user_id"),
                        ),
                    )
                    db.execute(
                        "UPDATE products SET quantity = quantity + ?, purchase_price = ? WHERE id = ?",
                        (qty, unit_cost, int(product_id)),
                    )
                    db.commit()
                    flash(f"Purchase recorded and stock increased by {qty} units.", "success")
                    return redirect(url_for("customers.list_suppliers"))
                except Exception as exc:
                    db.rollback()
                    flash(f"Failed to record purchase: {exc}", "danger")

    suppliers = db.execute("SELECT * FROM suppliers ORDER BY name ASC").fetchall()
    products = db.execute(
        "SELECT id, name, quantity, purchase_price FROM products WHERE is_active = 1 ORDER BY name ASC"
    ).fetchall()
    purchases = db.execute(
        """
        SELECT pu.*, p.name AS product_name, COALESCE(s.name, 'Direct') AS supplier_name
        FROM purchases pu
        JOIN products p ON pu.product_id = p.id
        LEFT JOIN suppliers s ON pu.supplier_id = s.id
        ORDER BY pu.date_time DESC, pu.id DESC
        LIMIT 25
        """
    ).fetchall()
    return render_template(
        "suppliers.html",
        suppliers=suppliers,
        products=products,
        purchases=purchases,
    )

