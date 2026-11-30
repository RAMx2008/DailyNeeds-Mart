from flask import Blueprint, flash, redirect, render_template, request, url_for
from models import get_db
from routes import admin_required, login_required

products_bp = Blueprint("products", __name__)


@products_bp.route("/products")
@login_required
def list_products():
    db = get_db()
    q = request.args.get("q", "").strip()
    category_id = request.args.get("category_id", "").strip()
    low_stock_only = request.args.get("low_stock", "") == "1"

    sql = """
        SELECT p.*, c.name AS category_name
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.id
        WHERE p.is_active = 1
    """
    params = []

    if q:
        sql += " AND (p.name LIKE ? OR p.barcode LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%"])
    if category_id.isdigit():
        sql += " AND p.category_id = ?"
        params.append(int(category_id))
    if low_stock_only:
        sql += " AND p.quantity <= p.min_stock"

    sql += " ORDER BY p.name ASC"
    products = db.execute(sql, params).fetchall()
    categories = db.execute("SELECT * FROM categories ORDER BY name").fetchall()

    return render_template(
        "products.html",
        products=products,
        categories=categories,
        q=q,
        selected_category=category_id,
        low_stock_only=low_stock_only,
    )


def _parse_product_form(form):
    name = form.get("name", "").strip()
    category_id = form.get("category_id") or None
    barcode = form.get("barcode", "").strip() or None
    expiry_date = form.get("expiry_date", "").strip() or None

    try:
        purchase_price = float(form.get("purchase_price", 0) or 0)
        selling_price = float(form.get("selling_price", 0) or 0)
        quantity = int(form.get("quantity", 0) or 0)
        min_stock = int(form.get("min_stock", 5) or 5)
    except ValueError:
        return None, "Prices and quantities must be valid numbers."

    if not name:
        return None, "Product name is required."
    if purchase_price < 0 or selling_price < 0 or quantity < 0 or min_stock < 0:
        return None, "Prices, quantity, and minimum stock cannot be negative."

    return {
        "name": name,
        "category_id": int(category_id) if category_id and category_id.isdigit() else None,
        "purchase_price": purchase_price,
        "selling_price": selling_price,
        "quantity": quantity,
        "min_stock": min_stock,
        "barcode": barcode,
        "expiry_date": expiry_date,
    }, None


@products_bp.route("/products/add", methods=["GET", "POST"])
@admin_required
def add_product():
    db = get_db()
    categories = db.execute("SELECT * FROM categories ORDER BY name").fetchall()

    if request.method == "POST":
        data, err = _parse_product_form(request.form)
        if err:
            flash(err, "danger")
            return render_template("product_form.html", categories=categories, product=request.form)

        if data["barcode"]:
            dup = db.execute(
                "SELECT id FROM products WHERE barcode = ?", (data["barcode"],)
            ).fetchone()
            if dup:
                flash("A product with this barcode already exists.", "danger")
                return render_template("product_form.html", categories=categories, product=request.form)

        db.execute(
            """
            INSERT INTO products
            (name, category_id, purchase_price, selling_price, quantity, min_stock, barcode, expiry_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["name"],
                data["category_id"],
                data["purchase_price"],
                data["selling_price"],
                data["quantity"],
                data["min_stock"],
                data["barcode"],
                data["expiry_date"],
            ),
        )
        db.commit()
        flash(f"Product '{data['name']}' added.", "success")
        return redirect(url_for("products.list_products"))

    return render_template("product_form.html", categories=categories, product=None)


@products_bp.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_product(product_id):
    db = get_db()
    product = db.execute(
        "SELECT * FROM products WHERE id = ? AND is_active = 1", (product_id,)
    ).fetchone()
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("products.list_products"))

    categories = db.execute("SELECT * FROM categories ORDER BY name").fetchall()

    if request.method == "POST":
        data, err = _parse_product_form(request.form)
        if err:
            flash(err, "danger")
            return render_template("product_form.html", categories=categories, product=product)

        if data["barcode"]:
            dup = db.execute(
                "SELECT id FROM products WHERE barcode = ? AND id != ?",
                (data["barcode"], product_id),
            ).fetchone()
            if dup:
                flash("Another product already uses this barcode.", "danger")
                return render_template("product_form.html", categories=categories, product=product)

        db.execute(
            """
            UPDATE products
            SET name = ?, category_id = ?, purchase_price = ?, selling_price = ?,
                quantity = ?, min_stock = ?, barcode = ?, expiry_date = ?
            WHERE id = ?
            """,
            (
                data["name"],
                data["category_id"],
                data["purchase_price"],
                data["selling_price"],
                data["quantity"],
                data["min_stock"],
                data["barcode"],
                data["expiry_date"],
                product_id,
            ),
        )
        db.commit()
        flash(f"Product '{data['name']}' updated.", "success")
        return redirect(url_for("products.list_products"))

    return render_template("product_form.html", categories=categories, product=product)


@products_bp.route("/products/<int:product_id>/delete", methods=["POST"])
@admin_required
def delete_product(product_id):
    db = get_db()
    # Soft delete so historical bills remain intact
    db.execute("UPDATE products SET is_active = 0 WHERE id = ?", (product_id,))
    db.commit()
    flash("Product removed from active catalog.", "info")
    return redirect(url_for("products.list_products"))


@products_bp.route("/products/<int:product_id>/stock-in", methods=["POST"])
@login_required
def stock_in(product_id):
    db = get_db()
    try:
        added_qty = int(request.form.get("added_qty", 0))
    except ValueError:
        added_qty = 0

    if added_qty <= 0:
        flash("Stock-in quantity must be a positive integer.", "danger")
        return redirect(url_for("products.list_products"))

    product = db.execute(
        "SELECT id, name FROM products WHERE id = ? AND is_active = 1", (product_id,)
    ).fetchone()
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("products.list_products"))

    db.execute(
        "UPDATE products SET quantity = quantity + ? WHERE id = ?",
        (added_qty, product_id),
    )
    db.commit()
    flash(f"Added {added_qty} units to '{product['name']}'.", "success")
    return redirect(url_for("products.list_products"))


@products_bp.route("/categories/add", methods=["POST"])
@admin_required
def add_category():
    name = request.form.get("name", "").strip()
    if not name:
        flash("Category name cannot be empty.", "danger")
        return redirect(url_for("products.list_products"))

    db = get_db()
    existing = db.execute("SELECT id FROM categories WHERE name = ?", (name,)).fetchone()
    if existing:
        flash("Category already exists.", "warning")
    else:
        db.execute("INSERT INTO categories (name) VALUES (?)", (name,))
        db.commit()
        flash(f"Category '{name}' added.", "success")
    return redirect(url_for("products.list_products"))

